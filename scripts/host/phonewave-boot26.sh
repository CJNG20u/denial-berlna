#!/usr/bin/env bash
# Host only. Repack the reviewed #25 CPIO into the exact #24 v3 envelope.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
export SOURCE_DATE_EPOCH=1765584000
export LC_ALL=C TZ=UTC
old=$OUT_DIR/phonewave-berlna/UNSAFE-adapted-boot-d3d0361f
base=$OUT_DIR/UNSAFE-chainload-phase9-discovery-r6
fit=$OUT_DIR/p9-fit-r6.hDdp2OoJ
dest=${1:-$OUT_DIR/phonewave-berlna/UNSAFE-boot26}
[[ ! -e $dest && ! -L $dest ]] || die "preserve existing package"
dest=$(realpath -m "$dest")
[[ $dest != "$REPO_ROOT" && $dest != "$REPO_ROOT/"* ]] || die "private output only"
need zstd python3 dtc sha256sum cmp
pin() { printf '%s  %s\n' "$1" "$2" | sha256sum --quiet -c -; }
pin be4521d76370c52657967177521e385faf6f31cfa33561af8ffaa1998f813b79 "$old/SHA256SUMS"
pin 623659ef2a395f28ce5671dd8aec6fd0d14783f4de58b7ecc0b5bde9f6a9dfe0 "$old/monitor/SHA256SUMS"
(cd "$old" && sha256sum --quiet -c SHA256SUMS && cd monitor && sha256sum --quiet -c SHA256SUMS)
wrapper=$base/chainload-phase9-discovery-r6-UNSAFE.img
pin e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072 "$wrapper"
(cd "$fit" && sha256sum --quiet -c "$REPO_ROOT/kernel/phase9/discovery-r6.sha256")
declare -A part
while read -r key file hash; do
    case $key in
        uboot|ubootcf|control|ablfdt)
            pin "$hash" "$OUT_DIR/$file"
            part[$key]=$OUT_DIR/$file ;;
    esac
done < "$REPO_ROOT/kernel/phase8/p8-g2.inputs"
check=$REPO_ROOT/tests/check-bootimg-v3.py
python3 -I -B "$check" boot "$wrapper" "${part[uboot]}" "$fit/payload.itb"
python3 -I -B "$REPO_ROOT/tests/check-phonewave-bootimg.py" "$old/phonewave-berlna-boot-UNSAFE.img" \
    "${part[uboot]}" "$old/payload.itb" "$old/tail.erofs"
mkdir -m 700 "$dest"
cd "$dest"
cp "$old"/{kernel.gz,payload.dtb,cmdline,DO-NOT-FLASH.txt} .
cmp kernel.gz "$fit/kernel.gz"
mkdir monitor
cp "$old"/monitor/{SHA256SUMS,monitor.py,acm-log.py,phase9_events.py} monitor/
# Reuse #25 FIT metadata. Compression is internal to the Linux initramfs.
sed -n '/^\/dts-v1\/;$/,/^};$/p' "$REPO_ROOT/scripts/host/phonewave-berlna-boot.sh" |
    sed 's/ramdisk.cpio.lz4/ramdisk.cpio.zst/' >payload.its
zstd -q -12 -T1 --zstd=wlog=21 -c <"$old/ramdisk.cpio" >frame.zst
zstd -q -dc frame.zst | cmp - "$old/ramdisk.cpio"
# Retain the FIT data property alignment. Linux accepts trailing NULs after
# a compressed member, as used for #19 and #24.
python3 -I -B - "$old" "$fit" <<'PY'
import sys
from pathlib import Path
old, fit = map(Path, sys.argv[1:])
size = (old/'ramdisk.cpio.lz4').stat().st_size + (fit/'payload.itb').stat().st_size - (old/'payload.itb').stat().st_size
frame = Path('frame.zst').read_bytes()
pad = size - len(frame)
if not 0 <= pad <= 65536:
    sys.exit('unexpected Zstd frame size')
Path('ramdisk.cpio.zst').write_bytes(frame + bytes(pad))
print('frame', len(frame), 'NUL padding', pad)
PY
"$OUT_DIR/uboot-berlna-diag/tools/mkimage" -f payload.its payload.itb >mkimage.log
image=phonewave-berlna-boot26-UNSAFE.img
python3 -I -B - "$REPO_ROOT/scripts/firmware" "$wrapper" "$fit" "$image" \
    "${part[ablfdt]}" "${part[control]}" payload.dtb <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from memory_contract import Fdt, Region, check_no_overlap, parse_fit, reserved_from_fdt, verify_fit_hashes
wrapper, fit, image = map(Path, sys.argv[2:5])
data = wrapper.read_bytes()
old = (fit/'payload.itb').read_bytes()
new = Path('payload.itb').read_bytes()
if len(new) != len(old) or data.count(old) != 1:
    sys.exit('FIT geometry mismatch')
# Model only: the ABL dump used by memory_contract predates the r6 boot.
# Use the actual combined initrd extent observed on #19 and #24.
combined = Region('modeled-initrd', 0xae2f4000, 0x1af59d + len(new))
if combined.end != 0xafffe42e:
    sys.exit('unexpected combined initrd size')
for path in sys.argv[5:]:
    reservations = reserved_from_fdt(Fdt(Path(path).read_bytes()))
    check_no_overlap(combined, [r for r in reservations if r.enabled], 'observed layout')
tree = Fdt(new)
items = parse_fit(tree)
verify_fit_hashes(tree, items)
if tree.string('/', 'description') != Fdt(old).string('/', 'description'):
    sys.exit('U-Boot FIT selector mismatch')
for name, file in [('kernel-1','kernel.gz'), ('fdt-1','payload.dtb'), ('ramdisk-1','ramdisk.cpio.zst')]:
    if items[name].data != Path(file).read_bytes():
        sys.exit('FIT mismatch: ' + name)
print('FIT offset', hex(data.index(old)), 'length', len(new))
image.write_bytes(data.replace(old, new, 1))
PY
python3 -I -B "$check" boot "$image" "${part[uboot]}" payload.itb
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" \
    --abl-fdt "${part[ablfdt]}" --control-dtb "${part[control]}" \
    --payload-dtb payload.dtb --uboot "${part[uboot]}" --kernel "$fit/Image" \
    --fit payload.itb --initramfs ramdisk.cpio.zst --uboot-config "${part[ubootcf]}" \
    --runtime-reloc-guard >contract.log
[[ $(tail -1 contract.log) == 'contract: GUARDED' ]] || die "memory contract"
(cd monitor && sha256sum --quiet -c SHA256SUMS)
sha256sum "$image" payload.itb payload.its kernel.gz payload.dtb cmdline frame.zst \
    ramdisk.cpio.zst monitor/* contract.log mkimage.log DO-NOT-FLASH.txt >SHA256SUMS
sha256sum --quiet -c SHA256SUMS
sha256sum SHA256SUMS "$image" payload.itb ramdisk.cpio.zst
