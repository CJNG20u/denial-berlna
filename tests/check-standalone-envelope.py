"""Compare accepted temporary and archived persistent boot formats, without packaging."""
import hashlib
from pathlib import Path
import struct
import sys

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(repo/'scripts/firmware'))
from avb_verify import footer, parse_vbmeta, descriptors
from memory_contract import Fdt, parse_fit, verify_fit_hashes


def check(test, reason):
    if not test:
        raise ValueError(reason)


def read(path, digest):
    check(path.is_file() and not path.is_symlink(), 'regular file')
    data = path.read_bytes()
    check(hashlib.sha256(data).hexdigest() == digest, 'digest')
    return data


def layout(data):
    magic,kernel,ramdisk,version,header,*rest = struct.unpack_from('<8s9I',data)
    check(magic == b'ANDROID!' and header == 1580 and rest == [0,0,0,0,3] and
          not any(data[44:4096]), 'Android v3 header')
    offset = 4096 + ((kernel+4095)//4096)*4096
    extent = offset + ((ramdisk+4095)//4096)*4096
    check(kernel and ramdisk and extent <= len(data) and not any(data[4096+kernel:offset])
          and not any(data[offset+ramdisk:extent]), 'section bounds')
    return offset,ramdisk,extent,version


out = repo.parent/'denial-berlna-out'
original = out/'device-backup/images/boot_a.img'
stock = read(original,'0d0d2d7602e2f3d38e28dade70d75215a2ef97e2f228c77efc0caaaaabc2d774')
_,_,used,old_os = layout(stock)
length,offset,size = footer(original)
check(used == length and used <= offset and offset+size <= len(stock)-64 and
      len(stock) == 100663296, 'installed footer')
v = parse_vbmeta(stock[offset:offset+size])
# The patched image retains an unsigned, stale hash descriptor. Never use it
# as a stock pin. Require the recorded discrepancy to be explicitly accounted for.
boot, = [d for d in descriptors(v['desc']) if d[:2] == ('hash','boot')]
check(v['alg'] == 0 and boot[2] == 54411264 < length and
      hashlib.sha256(boot[3]+stock[:boot[2]]).digest() != boot[4], 'patched descriptor changed')
print('Archived patched boot footer: unsigned metadata, stale embedded boot digest')
ram = out/'UNSAFE-chainload-phase9-discovery-r6/chainload-phase9-discovery-r6-UNSAFE.img'
accepted = read(ram,'e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072')
start,n,end,ram_os = layout(accepted)
check((start,n,end) == (925696,28683921,len(accepted)) and footer(ram) is None and
      hashlib.sha256(accepted[start:start+n]).hexdigest() ==
      '3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6','r6')
check(len(sys.argv)==3,'supply external and installed trial directories')
for root,digest in zip(map(Path,sys.argv[1:]),(
        'bed1282eba0f087db0b88df9ee30d7b839c39e3e4e37dcc715e4a294a9776e88',
        'b1b2e429ecea319b3e9c3ed664448b30082a1a234a69d07d5d4ec68bdcde30de')):
    body = read(root/'payload.itb',digest)
    tree = Fdt(body)
    verify_fit_hashes(tree, parse_fit(tree))
    check(len(body)==n and end < len(stock)-64,'payload geometry')
print('PASS both FITs match r6 section length and hashes. V3 headers, OS fields equal:',old_os==ram_os)
print('Installed AVB footer present, r6 absent. Persistent ABL entry remains unverified.')
