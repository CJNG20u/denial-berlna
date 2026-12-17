"""Generate private headers and a replacement r6 ramdisk for host qualification."""
import hashlib
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase9_target as target
from standalone_binding import r2_binding

out, fit, root, template = map(Path, sys.argv[1:5])
mode = sys.argv[5]
target.require(mode in ('installed', 'qualtrial'), 'mode')
source = Path(__file__).resolve().parents[2]/'tools/standalone'
capture = target.pinned(out/'milestone-boot24/acm.log', target.CAPTURE)
reference = target.pinned(out/'device-backup/partitions.txt', target.REFERENCE)
target.verify(capture, target.pinned(template, target.TEMPLATE), reference)
guid = target.observation(capture)
with Path('target.h').open('x') as header:
    for key, value in [('expected_uuid',guid), ('boot_uuid',r2_binding(out,guid))]:
        print('static const unsigned char '+key+'[16] = {'+','.join(map(str,value))+'};', file=header)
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
target.require(pin[1] == 'c84c134e5f74b931e5204dab4a6c9472288b4213eb8ebdff04ed1c8b68815a77', 'trial release')
template_boot, = [(l,i,s,e) for l,i,n,s,e,g in target.template_entries(target.pinned(template, target.TEMPLATE))
                  if n == 'boot_a']
target.require(template_boot == (3,19,163552,188127), 'boot template')
payload = 'timeout -s KILL 10 /usr/bin/inspect-ufs >/run/target || stop binding'
if mode == 'qualtrial':
    manifest = target.pinned(out/'device-backup/SHA256SUMS.images',
                             'e45283154252b8f78c3aaeb04b82f76ab10114168d81b9161056993051ab4f64')
    digest, = re.findall(rb'^([a-f0-9]{64})  boot_a.img$', manifest, re.M)
    with (out/'device-backup/images/boot_a.img').open('rb') as f:
        target.require(hashlib.file_digest(f,'sha256').hexdigest() == digest.decode(), 'boot archive')
    payload = (source/'qualify').read_text().replace('@BOOT@', digest.decode())
init = (source/'init').read_text()
if mode == 'qualtrial':
    point = 'marker "P10 VERIFIED RAM handoff"'
    target.require(init.count(point) == 1, 'handoff location')
    init = init.replace(point, (source/'qualification-guard').read_text() + point)
Path('init').write_text(init.replace('@ROOT@', pin[1]).replace(
    '@SOURCE@', payload).replace('berlna.installed=1', 'berlna.' + mode + '=1'))
# Preserve the hardware DT and command-line length. Change exactly the mode token.
dtb = (fit/'payload.dtb').read_bytes()
old, new = b'berlna.discovery=1', ('berlna.'+mode+'=1').encode()
target.require(dtb.count(old) == 1 and len(new) == len(old), 'mode')
Path('payload.dtb').write_bytes(dtb.replace(old, new))
Path('cmdline').write_bytes((fit/'cmdline').read_bytes().replace(old, new))
