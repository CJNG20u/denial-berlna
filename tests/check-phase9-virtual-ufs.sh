#!/usr/bin/env bash
# Same kernel Image as the discovery candidate. Only QEMU gets the PCI module.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
build=$(realpath -e "${1:?discovery build}")
inputs=$(realpath -e "${2:?review inputs}")
(cd "$build" && sha256sum -c --quiet SHA256SUMS)
(cd "$inputs" && sha256sum -c --quiet SHA256SUMS)
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
export ARCH=arm64 LLVM=1
make -s -C "$build/src" O="$build/obj" CONFIG_SCSI_UFSHCD_PCI=m drivers/ufs/host/ufshcd-pci.ko
cmp "$build/obj/arch/arm64/boot/Image" "$build/UNREVIEWED-Image"
python3 -I tests/phase9-gpt.py "$OUT_DIR/device-backup/partitions.txt" "$w/disks" --qemu-fixtures
cd "$w"
mkdir -p init/{bin,dev,proc,sys}
zcat "$inputs/ramdisk.cpio.gz" | (cd init && cpio -id --quiet bin/busybox)
ln -s busybox init/bin/sh
cp "$inputs/inspect-ufs" disks/pci-inspect init/
cp "$build/obj/drivers/ufs/host/ufshcd-pci.ko" init/pci.ko
install -m755 "$REPO_ROOT/emulation/phase9/ufs-init" init/init
(cd init && find . | cpio -o --quiet -H newc | gzip -1 >../init.gz)
args=()
for disk in a b c d e f; do
    args+=(-drive "file=disks/$disk,format=raw,if=none,id=$disk"
           -device "ufs-lu,drive=$disk,bus=ufs0,lun=$((${#args[@]} / 4))")
done
log=$w/virtual-ufs.log
timeout -k 5 100 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -nic none \
    -nographic -no-reboot -kernel "$build/UNREVIEWED-Image" -initrd init.gz \
    -device ufs,id=ufs0 "${args[@]}" -append 'console=ttyAMA0 rdinit=/init panic=-1' >"$log" 2>&1 ||
    { tail -15 "$log"; exit 1; }
grep -E '^P9|dual-GPT' "$log" || tail -15 "$log"
grep -q '^P9-VIRTUAL-UFS PASS' "$log"
grep -q '^P9 PCI REFUSED' "$log"
grep -q "^lun=a stage=transport index=0" "$log"
if grep -E 'START_STOP failed|WARNING:|BUG:|I/O error|Kernel panic' "$log"; then
    die "UFS or shutdown failure"
fi
grep -q 'Power down' "$log"
