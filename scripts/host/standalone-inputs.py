"""Generate private headers and a replacement r6 ramdisk for host qualification."""
import hashlib
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase9_target as target

out, fit, root, template = map(Path, sys.argv[1:])
source = Path(__file__).resolve().parents[2]/'tools/standalone'
capture = target.pinned(out/'milestone-boot24/acm.log', target.CAPTURE)
reference = target.pinned(out/'device-backup/partitions.txt', target.REFERENCE)
target.verify(capture, target.pinned(template, target.TEMPLATE), reference)
guid = target.observation(capture)
Path('target.h').write_text('static const unsigned char expected_uuid[16] = {' +
                            ','.join(map(str, guid))+'};\n')
with Path('inventory.h').open('x') as f:
    print('static const struct entry reference[] = {', file=f)
    for line in reference.decode('ascii').splitlines():
        name, node, size = line.split()
        disk, index = re.fullmatch(r'/dev/block/sd([a-f])([0-9]*)', node).groups()
        print(f"""{{'{disk}', {int(index or 0)}, "{name}", {int(size)}ULL}},""", file=f)
    print('};', file=f)

pin = re.fullmatch(r'([a-f0-9]{64})  root.img\n', (root/'root.pin').read_text())
target.require(pin is not None, 'bad root pin')
with (root/'root.img').open('rb') as f:
    target.require(hashlib.file_digest(f, 'sha256').hexdigest() == pin[1], 'root hash')
Path('init').write_text((source/'init').read_text().replace('@ROOT@', pin[1]))
# Preserve the hardware DT and command-line length. Change exactly the mode token.
dtb = (fit/'payload.dtb').read_bytes()
old, new = b'berlna.discovery=1', b'berlna.installed=1'
target.require(dtb.count(old) == 1 and len(new) == len(old), 'mode')
Path('payload.dtb').write_bytes(dtb.replace(old, new))
Path('cmdline').write_bytes((fit/'cmdline').read_bytes().replace(old, new))
