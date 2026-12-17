"""R2 preflight only. No mount, reboot, block writes, or partition dumps."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import struct
import sys
import tempfile
import uuid
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import phase9_target as t
from phase9_target import require
spec = importlib.util.spec_from_file_location('r1', HERE/'standalone-backup.py')
r1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r1)

# Fixed Android reference nodes. Any renumbering aborts before raw reads.
TARGETS = {
    'userdata': ('sde',4,27,253361127424,3903744,61855738),
    'boot_a': ('sdd',3,19,1258291200,163552,188127),
}
BOOT = '0d0d2d7602e2f3d38e28dade70d75215a2ef97e2f228c77efc0caaaaabc2d774'


def mapping(label, value):
    disk,lun,index,size,first,last = TARGETS[label]
    name = f'{disk}{index}'
    node,path,number,start,sectors,capacity,block = value.decode('ascii').split()
    require(node == '/dev/block/'+name and
            re.fullmatch(r'/sys/devices/platform/(?:soc|soc@0)/1d84000\.ufshc/host(\d+)/'
                         rf'target\1:0:0/\1:0:0:{lun}/block/{disk}/{name}',path), 'transport')
    require(tuple(map(int,(number,start,sectors,capacity,block))) ==
            (index,first*8,(last-first+1)*8,size//512,4096), 'geometry')


def primary(label, raw, baseline):
    disk,lun,index,size,first,last = TARGETS[label]
    require(len(raw)==24576,'header transfer')
    h = bytearray(raw[4096:4096+92])
    sig,rev,n,crc,res,current,other,low,high,device,at,count,width,checksum = struct.unpack(
        '<8sIIIIQQQQ16sQIII',h)
    h[16:20] = bytes(4)
    require((sig,rev,n,res,current,other,width)==(b'EFI PART',65536,92,0,1,size//4096-1,128)
            and zlib.crc32(h)==crc and device!=bytes(16) and 6<=low<=first<=last<=high<other-4
            and 2<=at<=5 and index<=count<=128 and at*4096+count*128<=24576,'GPT header')
    table = raw[at*4096:at*4096+count*128]
    require(zlib.crc32(table)==checksum,'GPT array')
    ids = set()
    ranges = []
    found = None
    for i,(kind,guid,start,end,attrs,name) in enumerate(struct.iter_unpack('<16s16sQQQ72s',table),1):
        if kind == bytes(16):
            continue
        require(guid!=bytes(16) and guid!=device and guid not in ids and low<=start<=end<=high and
                all(start>b or end<a for a,b in ranges),'duplicate or overlap')
        ids.add(guid)
        ranges.append((start,end))
        if name==label.encode('utf-16-le').ljust(72,b'\0'):
            require(found is None and (i,start,end)==(index,first,last),'target extent')
            found = guid
    require(found is not None and (found==baseline)==(label=='userdata'),'target UUID')
    return found


def preflight(out):
    backup = out/'device-backup'
    baseline = t.observation(t.pinned(out/'milestone-boot24/acm.log',t.CAPTURE))
    old = r1.props((backup/'getprop.txt').read_bytes())
    require(not any(k in os.environ for k in ('ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS',
                                              'ANDROID_ADB_SERVER_PORT','ANDROID_SERIAL')), 'adb override')
    serial = old['ro.serialno']
    adb = r1.transport(r1.command(['/usr/bin/adb','devices','-l']),serial)
    def check():
        r1.identity(old,r1.props(r1.command(adb+['getprop'])),serial)
        r1.battery(r1.command(adb+['dumpsys battery']))
    def read(cmd):
        return r1.command(adb+['su -c '+shlex.quote(cmd)])
    check()
    require(read('id -u').strip()==b'0','existing access')
    records = {}
    for label,(disk,lun,index,size,first,last) in TARGETS.items():
        link = '/dev/block/by-name/'+label
        node = '/dev/block/'+disk+str(index)
        parent = '/dev/block/'+disk
        probe = (f'readlink -f {link} && cd -P /sys/class/block/{disk}{index} && pwd && '
                 'cat partition start size ../size ../queue/logical_block_size')
        guard = (f'test -b {parent} && test -b {node} && test "$(readlink -f {link})" = {node} && '
                 f'test "$(blockdev --getsize64 {parent})" = {size} && '
                 f'test "$(blockdev --getsize64 {node})" = {(last-first+1)*4096} && ')
        mapping(label,read(probe))
        raw = read(guard+f'head -c 24576 {parent}')
        guid = primary(label,raw,baseline)
        if label=='boot_a':
            require(read(guard+'sha256sum '+node)==f'{BOOT}  {node}\n'.encode(),'boot content')
        mapping(label,read(probe))
        check()
        records[label] = dict(lun=lun,index=index,first=first,last=last,
                              uuid=str(uuid.UUID(bytes_le=guid)),primary=hashlib.sha256(raw).hexdigest())
    directory = Path(tempfile.mkdtemp(prefix='private-r2-',dir=out))
    with (directory/'identity.json').open('x') as f:
        json.dump(records,f,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    print('PASS primary GPT and live transport evidence, boot digest and userdata UUID. No write authority.')


if __name__ == '__main__':
    os.umask(0o077)
    try:
        require(sys.argv[1:]==['--owner-approved-r2'],'approval')
        out = HERE.parents[2]/'denial-berlna-out'
        require(out.is_dir() and not out.is_symlink(),'output directory')
        preflight(out)
    except Exception:
        sys.exit('STOP R2 refused or incomplete. No retry.')
