"""R2 host fixtures only. No ADB."""
from pathlib import Path
import runpy
import struct
import zlib

r = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/host/standalone-identity.py'))
assert __debug__ and __import__('sys').flags.isolated
baseline = b'U'*16


def reject(fn,*args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('accepted invalid R2 evidence')


for name,(disk,lun,index,size,first,last) in r['TARGETS'].items():
    path = (f'/dev/block/{disk}{index} /sys/devices/platform/soc/1d84000.ufshc/host0/'
            f'target0:0:0/0:0:0:{lun}/block/{disk}/{disk}{index} '
            f'{index} {first*8} {(last-first+1)*8} {size//512} 4096').encode()
    r['mapping'](name,path)
    reject(r['mapping'],name,path.replace(b'target0',b'target2'))
    reject(r['mapping'],name,path.replace(b'4096',b'512'))
    guid = baseline if name=='userdata' else b'B'*16
    def fixture(uid=guid,delta=0):
        table = bytearray(16384)
        struct.pack_into('<16s16sQQQ72s',table,128*(index-1),b'type',uid,first+delta,last,
                         0,name.encode('utf-16-le'))
        end = size//4096-1
        hdr = bytearray(struct.pack('<8sIIIIQQQQ16sQIII',b'EFI PART',65536,92,0,0,1,end,6,
                                    end-5,b'disk',2,128,128,zlib.crc32(table)))
        struct.pack_into('<I',hdr,16,zlib.crc32(hdr))
        return bytes(4096)+hdr.ljust(4096,b'\0')+table
    raw = fixture()
    assert r['primary'](name,raw,baseline)==guid
    for bad in (raw[:-1],raw[:-1]+b'x',fixture(bytes(16)),fixture(delta=1),
                fixture(b'B'*16 if name=='userdata' else baseline)):
        reject(r['primary'],name,bad,baseline)
print('PASS R2 LUN mapping, CRC, geometry, private identity and refusal cases')
