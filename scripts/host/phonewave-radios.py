"""Build a private host-only boot_a candidate with Wi-Fi and Bluetooth.
No device or network access.

  phonewave-radios.py KERNEL_OBJ [DTS]

KERNEL_OBJ is the radio kernel's build directory (arch/arm64/boot/Image).
The DTB is kernel/phase10/radios.dts with the installed DTB's bootargs. The
initramfs is boot_a's, with installed-init's radio firmware links, and
without dropbear, which boot_a never runs: the kernel's built-in radio
drivers need its room inside the fixed FIT envelope.
"""
import importlib.util
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('permanent', here/'phonewave-permanent.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
t = p.t

KERNEL_SRC = p.repo.parent/'denial-berlna-src/linux-perpetua'
KERNEL_SRC_HEAD = '0c4e7e76fc3d54fdea38b6994f89443a24aa73b8'
INCLUDES = ['device/berlna', 'kernel/phase6d', 'kernel/phase6e', 'kernel/phase6f',
            'kernel/phase8', 'kernel/phase9', 'kernel/phase10']


def radio_dtb(work, dts='kernel/phase10/radios.dts'):
    t.require(sp.check_output(['git', '-C', KERNEL_SRC, 'rev-parse', 'HEAD'], text=True).strip()
              == KERNEL_SRC_HEAD, 'DT source tree')
    args = ['cpp', '-nostdinc', '-undef', '-D__DTS__', '-x', 'assembler-with-cpp',
            '-I', KERNEL_SRC/'include', '-I', KERNEL_SRC/'arch/arm64/boot/dts/qcom']
    for inc in INCLUDES:
        args += ['-I', p.repo/inc]
    source = p.run(*args, p.repo/dts)
    dtb = work/'radios.dtb'
    sp.run(['dtc', '-q', '-I', 'dts', '-O', 'dtb', '-o', dtb], input=source, check=True)
    bootargs = p.run('fdtget', '-ts', p.base/'payload.dtb', '/chosen', 'bootargs').decode().rstrip('\n')
    sp.run(['fdtput', '-ts', dtb, '/chosen', 'bootargs', bootargs], check=True)
    t.require(p.run('fdtget', '-ts', dtb, '/chosen', 'bootargs').decode().rstrip('\n') == bootargs, 'bootargs')
    return dtb.read_bytes()


if __name__ == '__main__':
    os.umask(0o077)
    os.environ['SOURCE_DATE_EPOCH'] = '1765584000'
    kernel = Path(sys.argv[1]).resolve()/'arch/arm64/boot/Image'
    t.require(kernel.is_file(), 'kernel Image')
    p.pin(p.base/'SHA256SUMS', '87b3878bcceefbf45ad78f0cb3a1a7967f9e0fd474127acb264da96dbbd6970c')
    sp.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=p.base, check=True)
    p.pin(p.pw/'UNSAFE-boot26/payload.its', '76f829d0d91e267999c6ac0065480d873e74c82ba63948e370081a5f030c7b8b')
    parts = {}
    for line in (p.repo/'kernel/phase8/p8-g2.inputs').read_text().splitlines():
        fields = line.split()
        if fields and fields[0] in ('uboot', 'control', 'ablfdt', 'ubootcf'):
            key, name, sha = fields
            parts[key] = p.out/name
            p.pin(p.out/name, sha)
    dest = Path(tempfile.mkdtemp(prefix='UNREVIEWED-radios-', dir=p.pw/'permanent-host'))
    print(dest.name, flush=True)
    dtb = radio_dtb(dest, *sys.argv[2:3])
    p.package(dest/'boot_a', kernel, False, parts, dtb=dtb, drop=('bin/dropbearmulti', 'etc/dropbear'))
