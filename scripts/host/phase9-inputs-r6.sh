#!/usr/bin/env bash
# Build only the r6 inspector and initramfs; reuse the reviewed r5 DTBs/cmdline.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
umask 077

base=$(realpath -e "${1:?private r5 inputs directory}")
(cd "$base" && sha256sum -c --quiet SHA256SUMS)
for file in ufs.dtb payload.dtb cmdline; do
	[[ -f $base/$file ]] || die "missing pinned r5 input $file"
done

w=$(mktemp -d "$OUT_DIR/p9-inputs-r6.XXXXXXXX")
echo "$w"
cp "$base"/{ufs.dtb,payload.dtb,cmdline} "$w/"
python3 -I "$REPO_ROOT/tests/phase9-gpt.py" "$OUT_DIR/device-backup/partitions.txt" "$w/inspect-ufs"
if cmp -s "$base/inspect-ufs" "$w/inspect-ufs"; then
	die "r6 inspector unexpectedly matches the r5 binary"
else
	[[ $? == 1 ]] || die "could not compare r6 and r5 inspectors"
fi

archive="$OUT_DIR/phase8-initramfs/display-gpu-r4/initramfs-berlna-phase8.cpio.gz"
python3 -I "$REPO_ROOT/scripts/host/phase9-initrd.py" "$archive" \
	"$w/inspect-ufs" "$w/ramdisk.cpio.gz"
zcat "$w/ramdisk.cpio.gz" | cpio -i --quiet --to-stdout usr/bin/inspect-ufs |
	cmp - "$w/inspect-ufs"
zcat "$w/ramdisk.cpio.gz" | cpio -i --quiet --to-stdout usr/lib/berlna/rootfs-step |
	cmp - "$REPO_ROOT/kernel/phase9/discovery-step"
zcat "$w/ramdisk.cpio.gz" | cpio -it --quiet >"$w/list"
! grep -qx usr/bin/fetch-rootfs "$w/list" || die "unexpected root-transfer helper"

cmp "$w/ufs.dtb" "$base/ufs.dtb"
cmp "$w/payload.dtb" "$base/payload.dtb"
cmp "$w/cmdline" "$base/cmdline"
[[ $(fdtget -t s "$w/payload.dtb" /chosen bootargs) == "$(cat "$w/cmdline")" ]] ||
	die "payload bootargs differ from pinned command line"
[[ $(fdtget -t s "$w/payload.dtb" /soc@0/efuse@784000 status) == disabled ]] ||
	die "eFuse status changed"
[[ $(fdtget -t s "$w/payload.dtb" /soc@0/gpu@3d00000 status) == okay ]] ||
	die "GPU status changed"

(cd "$w" && sha256sum inspect-ufs ramdisk.cpio.gz ufs.dtb cmdline payload.dtb >SHA256SUMS &&
	sha256sum -c --quiet SHA256SUMS)
echo "PASS r6 inputs; r5 kernel/DTBs/cmdline reused; no Android wrapper produced"
