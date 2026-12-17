"""Storage-independent RAM entry. No GPT, installed image, or phone identifiers."""
import hashlib
from pathlib import Path
import subprocess
import sys

out,root,src = map(Path,sys.argv[1:])
dt = out/'milestone-boot17/package/payload.dtb'
if hashlib.sha256(dt.read_bytes()).hexdigest() != '2048c9ef4136a3712bd2ada4dfee0c9d4b96e6b15cc018c10069aff96fdf168f':
    sys.exit('escape hardware DT mismatch')
pin = 'c84c134e5f74b931e5204dab4a6c9472288b4213eb8ebdff04ed1c8b68815a77'
with (root/'root.img').open('rb') as f:
    if (root/'root.pin').read_text() != pin+'  root.img\n' or hashlib.file_digest(f,'sha256').hexdigest()!=pin:
        sys.exit('escape release mismatch')
cmd = subprocess.check_output(['fdtget','-ts',dt,'/chosen','bootargs']).decode().strip()
old = 'berlna.usbnet=1 berlna.rootfs=1 berlna.rootfs_wait=1800'
if not cmd.endswith(old):
    sys.exit('unexpected boot arguments')
cmd = cmd.removesuffix(old)+'berlna.emergency=1'
Path('cmdline').write_text(cmd)
Path('payload.dtb').write_bytes(dt.read_bytes())
subprocess.run(['fdtput','-t','s','payload.dtb','/chosen','bootargs',cmd],check=True)
for node in ('ufshc@1d84000','phy@1d87000'):
    if subprocess.check_output(['fdtget','payload.dtb','/soc@0/'+node,'status'])!=b'disabled\n':
        sys.exit('UFS not disabled')
blob = bytearray(Path('payload.dtb').read_bytes())
if not 133000 < len(blob) <= 134720:
    sys.exit('DT size')
blob[4:8] = (134720).to_bytes(4,'big')
Path('payload.dtb').write_bytes(blob.ljust(134720,b'\0'))
payload = (src/'qualify').read_text()
payload = payload[payload.index('# The r6 USB functions'):]
init = (src/'init').read_text().replace('berlna.installed=1','berlna.emergency=1').replace(
    'until [ -b /dev/sdf ] && g1_admit;', 'until g1_admit;').replace(
    '@ROOT@',pin).replace('@SOURCE@', '''[ ! -e /sys/class/block/sda ] || stop unexpected-disk
marker "P10 UFS disabled"
''' + payload)
if any(token in init for token in ('inspect-ufs','/dev/sd','@BOOT@','@ROOT@','@SOURCE@')):
    sys.exit('unexpected storage or unresolved dependency')
Path('init').write_text(init)
Path('target').write_text('#!/bin/sh\nexit 1\n')
