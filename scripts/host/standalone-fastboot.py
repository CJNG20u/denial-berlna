"""R3, one private read-only ABL observation. No image transfer or mode change."""
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from phase9_target import require
spec = importlib.util.spec_from_file_location('r1', HERE/'standalone-backup.py')
r1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r1)
FB = '/usr/bin/fastboot'
PINS = {FB:'c51e6bf7a37f110bb1307abff7f8451168e467c2dd39b6427b397423105ab4eb',
        '/usr/bin/adb':'7c00d2324d3eae594abc51a1498e81c8432c2eba71c378c9a93ba7a186703deb'}
PROBES = ('has-slot:boot','partition-size:boot_a','partition-size:userdata',
          'slot-successful:a','slot-unbootable:a','slot-retry-count:a')


def one_usb(output, serial):
    rows = [x.split() for x in output.decode().splitlines() if x.strip()]
    require(len(rows) == 1 and len(rows[0]) == 3 and rows[0][:2] == [serial,'fastboot']
            and re.fullmatch(r'usb:[0-9.-]+',rows[0][2]), 'USB target')


def variables(raw):
    fields = {}
    chunks = {}
    require(0 < len(raw) < 262144, 'response length')
    for line in raw.decode().splitlines():
        text = line.removeprefix('(bootloader)').strip()
        require(not re.search(r'^(FAILED|fastboot: error|< waiting)',text,re.I),'transport failure')
        # Motorola splits long values across indexed records. Never
        # reinterpret a missing, duplicated or reordered fragment.
        if text.lower().startswith(('version-bootloader[','ro.build.fingerprint[')):
            part = re.fullmatch(r'(version-bootloader|ro\.build\.fingerprint)\[(0|[1-9][0-9]?)\]: (.+)',text)
            require(part is not None,'invalid fragment')
            key,index,value = part.groups()
            pieces = chunks.setdefault(key,[])
            require(key not in fields and int(index)==len(pieces),'fragment order')
            pieces.append(value)
            continue
        m = re.fullmatch(r'([\w.-]+(?::[\w.-]+)*):\s*(.+)',text)
        if m:
            key,value = m.groups()
            key = re.sub(r'^(slot-(?:successful|unbootable|retry-count)):_([ab])$',r'\1:\2',key.lower())
            require(key not in chunks,'mixed fragment formats')
            if key in fields and fields[key] != value:
                fields[key] = None
            else:
                fields[key] = value
    for key,parts in chunks.items():
        fields[key] = ''.join(parts)
    return fields


def assess(key, value, old):
    require(value is not None,'ambiguous value')
    expected = {'product':'berlna','serialno':old['ro.serialno'],'version-bootloader':old['ro.boot.bootloader'],
                'current-slot':'a','slot-count':'2','securestate':'flashing_unlocked',
                'is-userspace':'no','has-slot:boot':'yes','slot-successful:a':'yes',
                'slot-unbootable:a':'no','running-bl-slot':'a','sku':'XT2141-2',
                'unlocked':'yes','ro.build.fingerprint':old['ro.build.fingerprint']}
    if key in ('current-slot','running-bl-slot') and value == '_a':
        value = 'a'
    if key == 'running-bl-slot' and value == '_a/_a':
        value = 'a'
    if key in expected:
        require(value == expected[key], 'unexpected state')
    elif key == 'slot-retry-count:a':
        require(re.fullmatch('(?:0x)?0*[0-7]',value), 'retry count')
    elif key in ('partition-size:boot_a','partition-size:userdata'):
        require(re.fullmatch(r'(?:0[xX][a-fA-F0-9]+|[0-9]+)',value) and
                int(value,0) == (100663296 if key.endswith('boot_a') else 237371371520),'size')


def check_all(values,old):
    for key in ('product','serialno','version-bootloader','current-slot','slot-count','securestate'):
        require(key in values,'incomplete ABL response')
    for key in ('product','serialno','version-bootloader','current-slot','slot-count','securestate',
                'is-userspace','running-bl-slot','sku','unlocked','ro.build.fingerprint',*PROBES):
        if key in values:
            assess(key,values[key],old)


def query(directory,serial,key):
    require(key in ('all',*PROBES),'invalid query')
    result = subprocess.run([FB,'-s',serial,'getvar',key],stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=10)
    with (directory/(key.replace(':','_')+'.log')).open('xb') as f:
        f.write(result.stdout)
        f.flush()
        os.fsync(f.fileno())
    require(result.returncode == 0,'query failure')
    return variables(result.stdout)


def observation(old, directory):
    serial = old['ro.serialno']
    one_usb(r1.command([FB,'devices','-l']),serial)
    values = query(directory,serial,'all')
    check_all(values,old)
    for key in PROBES:
        if key not in values:
            fields = query(directory,serial,key)
            require(key in fields,'missing explicit variable')
            assess(key,fields[key],old)
    print('PASS reported unlocked slot A, boot slot health and both partition sizes.')
    if any(re.search('rollback|anti[-_.]?roll|hab[.-]csv',k) for k in values):
        print('Rollback-related fields require private review.')
    else:
        print('No rollback evidence identified in getvar all.')
    print('No proof of stored rollback indexes or persistent boot acceptance.')


def remaining(out, old, fresh=False):
    # The first session ended after getvar all. Never issue it here.
    from phase9_target import pinned
    captures = list(out.glob('private-r3-*'))
    require(len(captures)==1 and not captures[0].is_symlink(),'capture selection')
    source = captures[0]
    require(list(source.iterdir())==[source/'all.log'],'unexpected prior queries')
    fields = variables(pinned(source/'all.log',
                              'dc3690e7c9293d0a7cf863ed3778bde532cbcd21102220734cf4df3d1efb51f1'))
    check_all(fields,old)
    keys = ('has-slot:boot','partition-size:boot_a','partition-size:userdata')
    require(tuple(k for k in PROBES if k not in fields)==keys,'unexpected evidence gap')
    serial = old['ro.serialno']
    require(serial == old['ro.boot.serialno'],'baseline')
    directory = out/('private-r3c' if fresh else 'private-r3b')
    directory.mkdir(mode=0o700)
    one_usb(r1.command([FB,'devices','-l']),serial)
    if fresh:
        current = query(directory,serial,'all')
        check_all(current,old)
        for key in ('sku','ro.build.fingerprint','running-bl-slot',*PROBES[3:]):
            require(key in current,'missing session evidence')
        keys = tuple(k for k in keys if k not in current)
    for key in keys:
        answer = query(directory,serial,key)
        require(key in answer,'missing report')
        assess(key,answer[key],old)
    print('PASS boot slot support and both sizes. Rollback and persistent acceptance unresolved.')


def main():
    fresh = sys.argv[1:] == ['--owner-approved-r3c']
    continuation = fresh or sys.argv[1:] == ['--owner-approved-r3b']
    require(continuation or (sys.argv[1:] == ['--owner-approved-r3'] and sys.stdin.isatty()),
            'approval or tty')
    os.umask(0o077)
    require(not any(k in os.environ for k in ('ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS',
                                              'ANDROID_ADB_SERVER_PORT','ANDROID_SERIAL')),'override')
    for path,digest in PINS.items():
        require(hashlib.sha256(Path(path).read_bytes()).hexdigest()==digest,'host tool')
    out = HERE.parents[2]/'denial-berlna-out'
    require(out.is_dir() and not out.is_symlink(),'output')
    old = r1.props((out/'device-backup/getprop.txt').read_bytes())
    serial = old['ro.serialno']
    if continuation:
        return remaining(out,old,fresh)
    directory = Path(tempfile.mkdtemp(prefix='private-r3-',dir=out))
    adb = r1.transport(r1.command(['/usr/bin/adb','devices','-l']),serial)
    r1.identity(old,r1.props(r1.command(adb+['getprop'])),serial)
    r1.battery(r1.command(adb+['dumpsys battery']))
    print('Android checks passed. Waiting for owner confirmation of manual bootloader entry.',flush=True)
    started = time.monotonic()
    require(select.select([sys.stdin],[],[],180)[0] and sys.stdin.readline()=='READY\n'
            and time.monotonic()-started < 180,'manual transition')
    observation(old,directory)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        sys.exit('STOP R3 incomplete or inconsistent. No retry, reboot or image operation.')
