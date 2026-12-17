#!/usr/bin/env bash
# Host-only dedicated RAM installer/repair image candidate. No signing,
# approval record, packaging authorization or device operation.
source "$(dirname "$0")/../lib.sh"
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
assert_no_device_ops
umask 077
build=$(realpath -e "${1:?physical kernel build directory}")
inst=$(realpath -e "${2:?installer build directory}")
gate=$(realpath -e "${3:?64-hex gate token file}")
[[ -f $gate && ! -L $gate && $(stat -c %s "$gate") == 64 ]]
token=$(cat "$gate")
[[ ${#token} == 64 && -z $(printf '%s' "$token" | tr -d '0-9a-f') ]]
(cd "$build" && sha256sum -c --quiet SHA256SUMS)
(cd "$inst" && sha256sum -c --quiet SHA256SUMS)
grep -a -q "$token" "$build/UNREVIEWED-Image"
grep -a -q "$token" "$inst/standalone-install-aarch64"
grep -a -q "$token" "$inst/thermal-witness-aarch64"
fit=("$OUT_DIR"/p9-fit-r6.*)
[[ ${#fit[@]} == 1 ]]
fit=${fit[0]}
(cd "$fit" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256" &&
    echo 'a170a847204c8af63a0e54acb456ae31dedacfb8373d50f7aaffa30319ac9cf9  archive.cpio' | sha256sum -c --quiet - &&
    echo '580ecbb58b759411f2d729cbc70097fd2006d0cd5122412612f39865dcddf6e9  payload.its' | sha256sum -c --quiet -)
declare -A part
while read -r key file hash; do
    case $key in
        uboot|ubootcf|control|ablfdt)
            echo "$hash  $OUT_DIR/$file" | sha256sum -c --quiet -
            part[$key]=$OUT_DIR/$file ;;
    esac
done <"$REPO_ROOT/kernel/phase8/p8-g2.inputs"
check_bootimg_tools
pkg="$OUT_DIR/UNSAFE-standalone-installer"
[[ ! -e $pkg && ! -L $pkg ]] || die "candidate package exists; preserve it"
w=$(mktemp -d "$OUT_DIR/standalone-installer-image.XXXXXXXX")
echo "$w"
trap 'rm -rf "$w"' EXIT
cd "$w"
mkdir -p include
printf '#define BERLNA_PHYSICAL_GATE_TOKEN "%s"\n' "$token" >include/physical-gate.h
cp "$fit"/{payload.dtb,cmdline,payload.its} .
sed -i 's/berlna\.discovery=1$/berlna.installer=1/' cmdline
printf ' berlna.physical_gate=%s' "$token" >>cmdline
fdtput -t s payload.dtb /chosen bootargs "$(cat cmdline)"
[[ $(fdtget -ts payload.dtb /chosen bootargs) == "$(cat cmdline)" ]]
[[ $(fdtget payload.dtb /soc@0/ufshc@1d84000 status) == okay ]]
[[ $(fdtget payload.dtb /soc@0/phy@1d87000 status) == okay ]]
cp "$build/UNREVIEWED-Image" Image
gzip -9nc Image >kernel.gz
python3 -I -B - "$REPO_ROOT" "$OUT_DIR" <<'PY'
import sys
from pathlib import Path
repo, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / 'scripts/host'))
import phase9_target as t
from standalone_binding import r2_binding
ref = t.pinned(out / 'device-backup/partitions.txt', t.REFERENCE)
cap = t.pinned(out / 'milestone-boot24/acm.log', t.CAPTURE)
guid = t.observation(cap)
boot = r2_binding(out, guid)
Path('target.h').write_text(
    'static const unsigned char expected_uuid[16] = {' +
    ','.join(map(str, guid)) + '};\n'
    'static const unsigned char boot_uuid[16] = {' +
    ','.join(map(str, boot)) + '};\n')
with Path('inventory.h').open('w') as f:
    print('static const struct entry reference[] = {', file=f)
    import re
    for line in ref.decode('ascii').splitlines():
        name, node, size = line.split()
        disk, index = re.fullmatch(r'/dev/block/sd([a-f])([0-9]*)', node).groups()
        print(f"""{{'{disk}', {int(index or 0)}, "{name}", {int(size)}ULL}},""", file=f)
    print('};', file=f)
PY
aarch64-linux-gnu-gcc -I . -DINSTALL_BIND -static -Wall -Wextra -Werror -Os -s \
    "$REPO_ROOT/tools/standalone/target.c" -o target
python3 -I -B - "$fit" "$REPO_ROOT" "$inst" <<'PACK'
from pathlib import Path
import sys
fit, repo, inst = map(Path, sys.argv[1:])
data = (fit / 'archive.cpio').read_bytes()
changes = {
    b'init': (repo / 'tools/standalone/installer-init').read_bytes(),
    b'usr/bin/inspect-ufs': Path('target').read_bytes(),
}
add = {
    b'usr/bin/install': (inst / 'standalone-install-aarch64').read_bytes(),
    b'usr/bin/thermal-witness': (inst / 'thermal-witness-aarch64').read_bytes(),
}
pos = 0
out = bytearray()
seen = set()
def pad():
    out.extend(bytes(-len(out) % 4))

def emit(name, mode, body):
    global out
    nb = name + b'\0'
    hdr = '070701' + ''.join('%08X' % v for v in (
        5000 + len(seen), mode, 0, 0, 1, 0, len(body), 0, 0, 0, 0,
        len(nb), 0))
    out.extend(hdr.encode())
    seen.add(name)
    out.extend(nb); pad(); out.extend(body); pad()

while True:
    h = bytearray(data[pos:pos+110])
    if h[:6] != b'070701':
        sys.exit('invalid newc')
    length, namesize = (int(h[k:k+8], 16) for k in (54, 94))
    name = data[pos+110:pos+109+namesize]
    start = (pos+110+namesize+3) & ~3
    end = (start+length+3) & ~3
    if name == b'TRAILER!!!':
        if changes:
            sys.exit('archive replacement missing')
        for n in sorted(add):
            emit(n, 0o100755, add[n])
        out.extend(data[pos:end])
        pos = end
        break
    if name in changes:
        body = changes.pop(name)
        h[54:62] = f'{len(body):08x}'.encode()
        out.extend(h + data[pos+110:start] + body)
        out.extend(bytes(-len(out) % 4))
        seen.add(name)
    elif name in add:
        emit(name, 0o100755, add[name])
        del add[name]
    else:
        out.extend(data[pos:end])
    pos = end
if changes or any(data[pos:]):
    sys.exit('unexpected archive tail')
out.extend(bytes(-len(out) % 512))
Path('archive.cpio').write_bytes(out)
PACK
zstd -q -6 -T1 --zstd=wlog=21 -c <archive.cpio >ramdisk.cpio.zst
zstd -q -dc ramdisk.cpio.zst | cmp - archive.cpio
cpio -i --quiet --to-stdout usr/bin/install <archive.cpio | cmp - "$inst/standalone-install-aarch64"
cpio -i --quiet --to-stdout usr/bin/thermal-witness <archive.cpio | cmp - "$inst/thermal-witness-aarch64"
cpio -i --quiet --to-stdout init <archive.cpio | cmp - "$REPO_ROOT/tools/standalone/installer-init"
sh -n "$REPO_ROOT/tools/standalone/installer-init"
"$OUT_DIR/uboot-berlna-diag/tools/mkimage" -f payload.its payload.itb >mkimage.log
python3 -I -B - "$REPO_ROOT/scripts/firmware" <<'VERIFY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from memory_contract import Fdt, parse_fit, verify_fit_hashes
dt = Fdt(Path('payload.itb').read_bytes())
items = parse_fit(dt)
verify_fit_hashes(dt, items)
for key, path in [('kernel-1', 'kernel.gz'), ('fdt-1', 'payload.dtb'),
                  ('ramdisk-1', 'ramdisk.cpio.zst')]:
    if items[key].data != Path(path).read_bytes():
        sys.exit('FIT bytes differ: ' + key)
VERIFY
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" \
    --abl-fdt "${part[ablfdt]}" --control-dtb "${part[control]}" \
    --payload-dtb payload.dtb --uboot "${part[uboot]}" --kernel Image \
    --fit payload.itb --initramfs ramdisk.cpio.zst --uboot-config "${part[ubootcf]}" \
    --runtime-reloc-guard >contract.log 2>&1 || { tail -12 contract.log; exit 1; }
tail -1 contract.log
cp "${part[uboot]}" uboot
run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
    --kernel uboot --ramdisk payload.itb --cmdline "" \
    --os_version 13.0.0 --os_patch_level 2024-05 -o installer.img
python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py" boot installer.img uboot payload.itb
mkdir "$pkg-tmp.$$"
out="$pkg-tmp.$$"
cp installer.img payload.itb payload.dtb kernel.gz cmdline ramdisk.cpio.zst \
    archive.cpio include/physical-gate.h contract.log "$out/"
cp "$REPO_ROOT/tools/standalone/installer-init" "$out/installer-init"
printf '%s\n' \
    'RAM-only unapproved installer candidate. Never flash or boot without explicit approval.' \
    'Bounded userdata writes only; requires owner approval for one exact fastboot boot.' \
    >"$out/DO-NOT-FLASH.txt"
(cd "$out" && sha256sum installer.img payload.itb payload.dtb kernel.gz cmdline \
    ramdisk.cpio.zst archive.cpio physical-gate.h contract.log installer-init \
    DO-NOT-FLASH.txt >SHA256SUMS && sha256sum -c --quiet SHA256SUMS)
mv -Tn "$out" "$pkg"
[[ ! -e $out ]]
cat "$pkg/SHA256SUMS"
echo "PASS host-only dedicated RAM installer/repair image candidate; unapproved, no boot"
