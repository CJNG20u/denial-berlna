"""Build private host-only candidates. No device or network access."""
import hashlib
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

repo = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(repo/'scripts/host'), str(repo/'scripts/firmware')]
import phase9_target as t
from standalone_binding import r2_binding
from memory_contract import Fdt, parse_fit, verify_fit_hashes

out = repo.parent/'denial-berlna-out'
pw = out/'phonewave-berlna'
base = pw/'UNSAFE-boot27'
old = out/'UNSAFE-standalone-installer'
config = repo/'denial/phonewave/devices/berlna/boot/tail'
src = repo/'tools/standalone'


def run(*args, data=None):
    return sp.check_output(args, input=data)


def pin(path, sha):
    t.require(path.is_file() and not path.is_symlink() and
              hashlib.sha256(path.read_bytes()).hexdigest() == sha, path.name)


def headers(store):
    first = t.pinned(out/'milestone-boot24/acm.log', t.CAPTURE)
    last = t.pinned(out/'milestone-boot27/acm.log', '698c4e9e009772cf31a1c0fe41e4b91f6a3d9d528b0aaaeb411e99145cd8ae54')
    t.compare_observation(first, last)
    guid = t.observation(last)
    with store.open('rb') as f:
        f.seek(1024+104)
        root = f.read(16)
    with open('target.h', 'w') as f:
        for key, value in [('expected_uuid', guid), ('boot_uuid', r2_binding(out, guid)), ('root_uuid', root)]:
            print('static const unsigned char '+key+'[16] = {'+','.join(map(str, value))+'};', file=f)
    with open('inventory.h', 'w') as f:
        print('static const struct entry reference[] = {', file=f)
        for line in t.pinned(out/'device-backup/partitions.txt', t.REFERENCE).decode().splitlines():
            name, node, size = line.split()
            disk, idx = re.fullmatch(r'/dev/block/sd([a-f])([0-9]*)', node).groups()
            print(f"""{{'{disk}', {int(idx or 0)}, "{name}", {int(size)}ULL}},""", file=f)
        print('};', file=f)


def archive(raw, changes):
    """Rewrite a newc archive. A renamed entry may move to another directory;
    the kernel's initramfs unpacker silently drops a file whose parent
    directory has not been created yet, so such entries are emitted right
    after their parent and the final order is verified."""
    pos, buf = 0, bytearray()
    seen, held, order = {''}, {}, []

    def emit(h, name, body):
        h[54:62] = f'{len(body):08x}'.encode()
        h[94:102] = f'{len(name)+1:08x}'.encode()
        buf.extend(h + name.encode() + bytes(1))
        buf.extend(bytes(-len(buf)%4))
        buf.extend(body)
        buf.extend(bytes(-len(buf)%4))
        order.append(name)
        seen.add(name)
        for child in held.pop(name, []):
            emit(*child)

    while True:
        h = bytearray(raw[pos:pos+110])
        t.require(h[:6] == b'070701', 'newc')
        length, size = (int(h[i:i+8], 16) for i in (54, 94))
        name = raw[pos+110:pos+109+size].decode()
        start = (pos+110+size+3) & ~3
        body = raw[start:start+length]
        pos = (start+length+3) & ~3
        if name in changes:
            edit = changes.pop(name)
            if edit is None:
                continue
            body = edit(body) if callable(edit) else edit
            name = {'bin/fastboot': 'bin/bindroot',
                    'bin/key-held': 'usr/lib/berlna/phone.conf',
                    'usr/lib/berlna/phonewave-watch': 'usr/lib/berlna/outputs.conf'}.get(name, name)
            if name == 'init':
                run('sh', '-n', data=body)
        parent = name.rsplit('/', 1)[0] if '/' in name else ''
        if name != 'TRAILER!!!' and parent not in seen:
            held.setdefault(parent, []).append((h, name, body))
            continue
        emit(h, name, body)
        if name == 'TRAILER!!!':
            break
    t.require(not changes and not held and not any(raw[pos:]), 'cpio inputs')
    t.require(cpio_order_ok(order), 'cpio entry precedes its directory')
    return bytes(buf) + bytes(-len(buf)%512)


def cpio_order_ok(names):
    seen = {''}
    for name in names:
        if name != 'TRAILER!!!' and (name.rsplit('/', 1)[0] if '/' in name else '') not in seen:
            return False
        seen.add(name)
    return True


def installed_init(body):
    start = body.index(b'export PATH=')
    end = body.index(b'# UFS LUNs attach')
    setup = body[start:end].replace(b'/usr/lib/berlna/phonewave-watch >/dev/null 2>&1 &\n', b'')
    t.require(b'phonewave-watch' not in setup, 'RAM watcher')
    return b'#!/bin/busybox sh\n' + setup + (repo/'tools/phonewave/installed-init').read_bytes()


def package(folder, kernel, installer, parts, dtb=None, drop=()):
    folder.mkdir()
    os.chdir(folder)
    cc = ['aarch64-linux-gnu-gcc', '-I.', '-static', '-s', '-Wall', '-Wextra', '-Werror', '-Os', '-DINSTALL_BIND']
    headers(pw/'permanent-host/userdata.ext4')
    if installer:
        Path('physical-gate.h').write_bytes((old/'physical-gate.h').read_bytes())
        run(*cc, '-DPHONEWAVE_INSTALL', src/'install.c', src/'install-core.c', src/'sha256.c', '-o', 'install')
        run(*cc, src/'thermal-witness.c', '-o', 'guard')
        raw = archive((old/'archive.cpio').read_bytes(), {'usr/bin/install': Path('install').read_bytes(),
                      'init': (src/'installer-init').read_bytes(), 'usr/bin/thermal-witness': Path('guard').read_bytes()})
    else:
        run(*cc, '-DPHONEWAVE_ROOT', src/'target.c', '-o', 'bindroot')
        raw = archive(run('zstd', '-qdc', base/'frame.zst'), {'init': installed_init,
                      'bin/fastboot': Path('bindroot').read_bytes(), 'bin/key-held': (config/'phone.conf').read_bytes(),
                      'usr/lib/berlna/phonewave-watch': (config/'denial/outputs.conf').read_bytes(),
                      **{name: None for name in drop}})
    frame = run('zstd', '-q', '-19', '-T1', '--zstd=wlog=21', '-c', data=raw)
    t.require(run('zstd', '-qdc', data=frame) == raw, 'frame')
    Path('kernel.gz').write_bytes(run('gzip', '-9nc', kernel))
    Path('payload.dtb').write_bytes(dtb or ((old if installer else base)/'payload.dtb').read_bytes())
    Path('payload.its').write_bytes((pw/'UNSAFE-boot26/payload.its').read_bytes())
    rd = Path('ramdisk.cpio.zst')
    for pad in (0, None):
        if pad is None:
            pad = 28683921 - len(fit)
            t.require(pad >= 0, f'FIT exceeds envelope by {-pad}')
        rd.write_bytes(frame + bytes(pad))
        run(out/'uboot-berlna-diag/tools/mkimage', '-f', 'payload.its', 'payload.itb')
        fit = Path('payload.itb').read_bytes()
    tree = Fdt(fit)
    items = parse_fit(tree)
    verify_fit_hashes(tree, items)
    for key, name in [('kernel-1','kernel.gz'), ('fdt-1','payload.dtb'), ('ramdisk-1',rd)]:
        t.require(items[key].data == Path(name).read_bytes(), key)
    original = (base/'phonewave-berlna-boot27-UNSAFE.img').read_bytes()
    t.require(len(fit) == 28683921 and len(original) == 29609984 and
              original.index((base/'payload.itb').read_bytes()) == 0xe2000, 'geometry')
    payload = original[:0xe2000] + fit + original[0xe2000+len(fit):]
    image = Path(folder.name+'.img')
    image.write_bytes(payload)
    run(sys.executable, '-IB', repo/'tests/check-bootimg-v3.py', 'boot', image, parts['uboot'], 'payload.itb')
    log = run(sys.executable, '-IB', repo/'scripts/firmware/memory_contract.py',
              '--abl-fdt', parts['ablfdt'], '--control-dtb', parts['control'], '--payload-dtb', 'payload.dtb',
              '--uboot', parts['uboot'], '--kernel', kernel, '--fit', 'payload.itb', '--initramfs', rd,
              '--uboot-config', parts['ubootcf'], '--runtime-reloc-guard')
    t.require(log.rstrip().endswith(b'contract: GUARDED'), 'memory contract')
    Path('contract.log').write_bytes(log)
    Path('SHA256SUMS').write_bytes(run('sha256sum', *sorted(Path('.').iterdir())))
    print(image, image.stat().st_size, hashlib.sha256(image.read_bytes()).hexdigest(), 'padding', pad, flush=True)


if __name__ == '__main__':
    os.umask(0o077)
    os.environ['SOURCE_DATE_EPOCH'] = '1765584000'
    installed, physical = [Path(x).resolve()/'UNREVIEWED-Image' for x in sys.argv[1:]]
    pin(installed, '2456f643f5d0bffda6ca90b0b61699603591884e6cfdb81cf9bcdb1779a03c7d')
    pin(physical, 'dbbb25a396336a400dfc98f823c05a404e5aea575db3727e6d9fba4d084f3395')
    pin(base/'SHA256SUMS', '87b3878bcceefbf45ad78f0cb3a1a7967f9e0fd474127acb264da96dbbd6970c')
    pin(old/'SHA256SUMS', 'a1f1079993004c9caf9eed033c24166fa7a12f6074b4df3ff28786af9ca6d8f4')
    for source in (base, old):
        sp.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=source, check=True)
    pin(pw/'UNSAFE-boot26/payload.its', '76f829d0d91e267999c6ac0065480d873e74c82ba63948e370081a5f030c7b8b')
    parts = {}
    for line in (repo/'kernel/phase8/p8-g2.inputs').read_text().splitlines():
        fields = line.split()
        if fields and fields[0] in ('uboot','control','ablfdt','ubootcf'):
            key, name, sha = fields
            parts[key] = out/name
            pin(out/name, sha)
    run(sys.executable, '-IB', repo/'scripts/host/standalone_install.py', pw/'permanent-host', '--phonewave', '--check-only')
    dest = Path(tempfile.mkdtemp(prefix='UNREVIEWED-', dir=pw/'permanent-host'))
    print(dest.name, flush=True)
    package(dest/'boot_a', installed, False, parts)
    package(dest/'installer', physical, True, parts)
