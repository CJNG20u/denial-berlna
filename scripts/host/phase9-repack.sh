#!/usr/bin/env bash
# Host-only discovery r3 or r5. Match the last successful FIT length by changing
# the initramfs. No U-Boot guard modifications.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
cd "$REPO_ROOT"
base=$(realpath -e "${1:?private r2 FIT directory}")
(cd "$base" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r2.sha256")
tests/check-phase9-rescue.sh
declare -A part
while read -r key file hash; do
    case $key in
        uboot|ubootcf|control|ablfdt)
            echo "$hash  $OUT_DIR/$file" | sha256sum -c --quiet -
            part[$key]=$OUT_DIR/$file ;;
    esac
done <kernel/phase8/p8-g2.inputs
rev=r3
archive=$base/ramdisk.cpio.gz
if [[ $# == 2 ]]; then
    rev=r5
    inputs=$(realpath -e "$2")
    (cd "$inputs" && sha256sum -c --quiet SHA256SUMS)
    for file in ufs.dtb payload.dtb cmdline; do cmp "$inputs/$file" "$base/$file"; done
    archive=$inputs/ramdisk.cpio.gz
elif [[ $# != 1 ]]; then
    die "expected r2 FIT directory and optional updated discovery inputs"
fi
w=$(mktemp -d "$OUT_DIR/p9-fit-$rev.XXXXXXXX")
echo "$w"
cd "$w"
cp "$base"/{Image,kernel.gz,ufs.dtb,payload.dtb,cmdline} .
target=$(stat -c %s "$OUT_DIR/milestone-boot17/package/payload.itb")
old=$(stat -c %s "$base/payload.itb")
size=$(stat -c %s "$base/ramdisk.cpio.gz")
[[ $old == 29063597 && $target == 28683921 ]] || die "unexpected FIT geometry"
zcat "$archive" >archive.cpio
zstd -q -5 -T1 --zstd=wlog=21 -c <archive.cpio >frame.zst
zstd -q -dc frame.zst | cmp - archive.cpio
# Linux init/initramfs.c accepts NULs after a compressed archive.
python3 -I - "$((size + target - old))" <<'PY'
from pathlib import Path
import sys
frame = Path("frame.zst").read_bytes()
pad = int(sys.argv[1]) - len(frame)
if not 0 <= pad <= 65536:
    sys.exit("unexpected frame size")
print("frame bytes", len(frame), "NUL bytes", pad)
Path("ramdisk.cpio.zst").write_bytes(frame + bytes(pad))
PY
echo "68d823f63dbe2a205c1d4657fe6daf820783d4d0b69f0824964dea3c0ec27dd8  $base/payload.its" | sha256sum -c --quiet -
sed 's/ramdisk.cpio.gz/ramdisk.cpio.zst/' "$base/payload.its" >payload.its
"$OUT_DIR/uboot-berlna-diag/tools/mkimage" -f payload.its payload.itb >mkimage.log
[[ $(stat -c %s payload.itb) == "$target" ]] || die "FIT length differs"
python3 -I -B - "$REPO_ROOT/scripts/firmware" "$base" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from memory_contract import Fdt, parse_fit, verify_fit_hashes
def images(path):
    fdt = Fdt(path.read_bytes())
    items = parse_fit(fdt)
    verify_fit_hashes(fdt, items)
    return items
a = images(Path(sys.argv[2])/"payload.itb")
b = images(Path("payload.itb"))
for key, name in (("kernel-1", "kernel.gz"), ("fdt-1", "payload.dtb")):
    if a[key].data != b[key].data or b[key].data != Path(name).read_bytes():
        sys.exit("unexpected change: "+key)
if b["ramdisk-1"].data != Path("ramdisk.cpio.zst").read_bytes():
    sys.exit("initramfs mismatch")
PY
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" \
    --abl-fdt "${part[ablfdt]}" --control-dtb "${part[control]}" \
    --payload-dtb payload.dtb --uboot "${part[uboot]}" --kernel Image \
    --fit payload.itb --initramfs ramdisk.cpio.zst --uboot-config "${part[ubootcf]}" \
    --runtime-reloc-guard >contract.log 2>&1 || { tail -12 contract.log; exit 1; }
tail -1 contract.log
sha256sum Image ufs.dtb cmdline payload.dtb ramdisk.cpio.zst kernel.gz payload.itb >SHA256SUMS
cat SHA256SUMS
