#!/usr/bin/env bash
# Private pre-review inputs only. No Android boot image is produced.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
umask 077
w=$(mktemp -d "$OUT_DIR/p9-inputs.XXXXXXXX")
echo "$w"
tests/check-phase9-ufs.sh "$w/ufs.dtb"
python3 -I tests/phase9-gpt.py "$OUT_DIR/device-backup/partitions.txt" "$w/inspect-ufs"
base=$OUT_DIR/phase8-initramfs/display-gpu-r4/initramfs-berlna-phase8.cpio.gz
python3 -I scripts/host/phase9-initrd.py "$base" "$w/inspect-ufs" "$w/ramdisk.cpio.gz"
zcat "$w/ramdisk.cpio.gz" | cpio -i --quiet --to-stdout usr/bin/inspect-ufs | cmp - "$w/inspect-ufs"
zcat "$w/ramdisk.cpio.gz" | cpio -i --quiet --to-stdout usr/lib/berlna/rootfs-step | cmp - kernel/phase9/discovery-step
zcat "$w/ramdisk.cpio.gz" | cpio -it --quiet >"$w/list"
! grep -qx usr/bin/fetch-rootfs "$w/list" || die "unexpected root transfer"
cmd=$(cat kernel/phase8/p8-g1.cmdline)
[[ $(printf %s "$cmd" | sha256sum | cut -d' ' -f1) == f9d8d8dbe088a91bcdb16e5dceacfa997cb68325ca9aa667f0a6bc629fb79680 ]]
cmd="${cmd%% berlna.usbnet=*} berlna.discovery=1"
printf %s "$cmd" >"$w/cmdline"
cp "$w/ufs.dtb" "$w/payload.dtb"
fdtput -t s "$w/payload.dtb" /chosen bootargs "$cmd"
[[ $(fdtget "$w/payload.dtb" /soc@0/efuse@784000 status) == disabled ]]
[[ $(fdtget "$w/payload.dtb" /soc@0/gpu@3d00000 status) == okay ]]
(cd "$w" && sha256sum inspect-ufs ramdisk.cpio.gz ufs.dtb cmdline payload.dtb >SHA256SUMS && cat SHA256SUMS)
