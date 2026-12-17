"""Single approved, read-only recovery capture via existing Android access.
Does not start a privileged daemon, install anything or modify phone storage.
Never copy the private outputs into the project or off the trusted host.
"""
import hashlib
import os
from pathlib import Path
import re
import selectors
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from phase9_target import pinned, require, REFERENCE

NAMES = ('hw persist prodpersist modemst1 modemst2 fsg_a fsg_b fsc utags utagsBackup '
         'cid devinfo frp carrier uefivarstore rtice kpan logfs modem_a dsp_a bluetooth_a logo_a super').split()
TOTAL = 16732524544
EXPECTED = {'ro.product.device':'berlna', 'ro.boot.hardware.sku':'XT2141-2',
            'ro.boot.slot_suffix':'_a', 'ro.build.display.id':'T1RM33.1-110-17-8-2',
            'ro.boot.flash.locked':'0', 'ro.boot.verifiedbootstate':'orange',
            'sys.boot_completed':'1'}
PRIVATE = 'ro.boot.serialno ro.serialno ro.boot.vbmeta.digest ro.boot.bootloader ro.build.fingerprint ro.boot.hab.csv'.split()


def plan(reference):
    rows = {n:(p, int(s)) for n,p,s in (row.split() for row in reference.decode('ascii').splitlines())}
    result = [(n,*rows[n]) for n in NAMES]
    require(len(set(NAMES)) == len(set(p for n,p,s in result)) == 23 and
            all(re.fullmatch(r'/dev/block/sd[a-f][1-9][0-9]?', p) and s > 0 for n,p,s in result)
            and sum(s for n,p,s in result) == TOTAL, 'capture plan')
    return result


def props(data):
    return dict(re.findall(r'^\[([^]]+)\]: \[(.*)\]$', data.decode(), re.M))


def identity(old, now, serial):
    require(old['ro.serialno'] == serial == old['ro.boot.serialno'] and
            all(now.get(k) == v for k,v in EXPECTED.items()) and
            all(old.get(k) and now.get(k) == old[k] for k in PRIVATE), 'device mismatch')


def battery(data):
    require(not re.search(rb'updates\s+stopped|simulat|overrid|mock', data, re.I), 'stale battery')
    pairs = re.findall(rb'^[ \t]*(health|level|scale|temperature): (.*)$', data, re.M)
    require(len(pairs) == 4 and all(re.fullmatch(rb'[0-9]+', v) for k,v in pairs), 'battery fields')
    fields = dict(pairs)
    require(fields[b'health'] == b'2' and fields[b'scale'] == b'100' and
            60 < int(fields[b'level']) <= 100 and 100 <= int(fields[b'temperature']) < 400,
            'battery gate')


def transport(data, serial):
    rows = data.decode().splitlines()
    require(len(rows) >= 2 and rows[0].strip() == 'List of devices attached', 'adb list')
    row, = [line.split() for line in rows[1:] if line.strip()]
    require(row[:2] == [serial,'device'] and any(x.startswith('usb:') for x in row), 'USB identity')
    number, = [x[13:] for x in row if x.startswith('transport_id:')]
    require(re.fullmatch('[1-9][0-9]*', number), 'transport')
    return ['/usr/bin/adb','-t',number,'shell','-T']


def command(args):
    return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True, timeout=10).stdout


def receive(argv, dest, size, safety, idle=15):
    remaining = size
    digest = hashlib.sha256()
    safety()
    with dest.open('xb') as output, selectors.DefaultSelector() as poll, subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
        try:
            poll.register(child.stdout, selectors.EVENT_READ)
            last = time.monotonic()
            while True:
                safety()
                require(time.monotonic()-last < idle, 'transfer stalled')
                if not poll.select(2):
                    continue
                last = time.monotonic()
                chunk = os.read(child.stdout.fileno(), min(1048576,remaining+1))
                if not chunk:
                    break
                remaining -= len(chunk)
                require(remaining >= 0, 'long capture')
                digest.update(chunk)
                output.write(chunk)
            require(child.wait(timeout=5) == 0 and not remaining, 'short or failed capture')
            output.flush()
            os.fsync(output.fileno())
        finally:
            if child.poll() is None:
                child.kill()
    with dest.open('rb') as f:
        readback = hashlib.sha256()
        while chunk := f.read(1<<20):
            safety()
            readback.update(chunk)
        require(readback.digest() == digest.digest(), 'host readback')
    safety()
    return digest.hexdigest()


def capture(out, baseline, entries):
    require(not any(k in os.environ for k in ('ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS',
                                              'ANDROID_ADB_SERVER_PORT','ANDROID_SERIAL')), 'adb override')
    started = time.monotonic()
    def deadline():
        require(time.monotonic()-started < 1800, 'capture deadline')
    def checked(args):
        deadline()
        result = command(args)
        deadline()
        return result
    serial = baseline['ro.serialno']
    adb = transport(checked(['/usr/bin/adb','devices','-l']), serial)
    def check():
        identity(baseline,props(checked(adb+['getprop'])),serial)
        battery(checked(adb+['dumpsys battery']))
    check()
    require(checked(adb+["su -c 'id -u'"]).strip() == b'0', 'existing privilege unavailable')
    directory = Path(tempfile.mkdtemp(dir=out, prefix='private-recovery-'))
    next_check = started
    def safety():
        nonlocal next_check
        now = time.monotonic()
        deadline()
        if now >= next_check:
            battery(checked(adb+['dumpsys battery']))
            next_check = now+10
    with (directory/'INCOMPLETE').open('x') as log:
        for name, node, size in entries:
            check()
            safety()
            guard = (f'test -b {node} && test "$(readlink -f /dev/block/by-name/{name})" = {node} '
                     f'&& test "$(blockdev --getsize64 {node})" = {size} && ')
            def read(action):
                return adb+['su -c '+shlex.quote(guard+action+' '+node)]
            image = directory/(name+'.img')
            digest = receive(read('cat'), image, size, safety)
            evidence = directory/(name+'.check')
            receive(read('sha256sum'), evidence, 64+2+len(node)+1, safety, idle=180)
            require(evidence.read_bytes() == f'{digest}  {node}\n'.encode(), 'independent digest mismatch')
            log.write(f'{digest}  {image.name}\n')
            log.flush()
            os.fsync(log.fileno())
            print('Verified', name, flush=True)
        check()
    deadline()
    (directory/'INCOMPLETE').rename(directory/'SHA256SUMS')
    fd = os.open(directory,os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    print('PASS private recovery capture, 23 verified images. No installation authority.')


def main():
    os.umask(0o077)
    out = HERE.parents[2]/'denial-berlna-out'
    require(out.is_dir() and not out.is_symlink(), 'private output')
    backup = out/'device-backup'
    entries = plan(pinned(backup/'partitions.txt',REFERENCE))
    if sys.argv[1:] == ['--offline']:
        print('Offline plan:',len(entries),TOTAL,'bytes')
        return
    require(sys.argv[1:] == ['--owner-approved-read-only-recovery-23'], 'approval flag')
    require(shutil.disk_usage(out).free > TOTAL + (2<<30), 'host capacity')
    capture(out,props((backup/'getprop.txt').read_bytes()),entries)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        sys.exit('STOP recovery capture refused or incomplete. No automatic retry.')
