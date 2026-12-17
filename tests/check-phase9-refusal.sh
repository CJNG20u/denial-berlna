#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
fit=$(realpath -e "${1:?discovery FIT directory}")
(cd "$fit" && sha256sum -c --quiet SHA256SUMS)
ramdisk=("$fit"/ramdisk.cpio.*)
[[ ${#ramdisk[@]} == 1 && -f ${ramdisk[0]} ]] || die "expected one ramdisk"
log=$(mktemp)
trap 'rm -f "$log"' EXIT
timeout -k 3 90 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 \
    -nographic -no-reboot -nic none -kernel "$fit/Image" -initrd "${ramdisk[0]}" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1 loglevel=8 berlna.qemu_test=1 berlna.discovery=1' >"$log" 2>&1 ||
    { tail -10 "$log"; exit 1; }
grep -F 'P9-REFUSED' "$log"
grep -F 'qemu-test-complete' "$log"
if grep -E 'P9-INVENTORY|ROOTFS-SWITCH|Kernel panic' "$log"; then exit 1; fi
