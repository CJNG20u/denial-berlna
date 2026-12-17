#!/usr/bin/env bash
# Boot the phone kernel and dedicated ramdisk on an empty QEMU virt.
# No virtio disk, USB passthrough, network or simulated writable transport.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
candidate=$(realpath -e "${1:?private standalone FIT directory}")
base=("$OUT_DIR"/p9-fit-r6.*)
[[ ${#base[@]} == 1 ]]
(cd "$base" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256")
(cd "$candidate" && sha256sum -c --quiet SHA256SUMS)
cmp "$base/kernel.gz" "$candidate/kernel.gz"
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cc -Wall -Wextra -Werror -O2 -fsanitize=undefined "$REPO_ROOT/tests/standalone-window.c" -o "$w/window"
"$w/window"
mode=$(grep -oE 'berlna\.(installed|emergency)=1' "$candidate/cmdline")
[[ $mode == berlna.installed=1 || $mode == berlna.emergency=1 ]]
if [[ $mode == berlna.emergency=1 ]]; then
    for node in ufshc@1d84000 phy@1d87000; do
        [[ $(fdtget "$candidate/payload.dtb" "/soc@0/$node" status) == disabled ]]
    done
    ! grep -Eq '/dev/sd|inspect-ufs' "$candidate/init" || exit 1
    [[ $(cpio -i --quiet --to-stdout usr/bin/inspect-ufs <"$candidate/archive.cpio") == $'#!/bin/sh\nexit 1' ]]
fi
timeout -k 3 75 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -no-reboot -nographic -nic none \
    -kernel "$base/Image" -initrd "$candidate/ramdisk.cpio.zst" \
    -append "console=ttyAMA0 rdinit=/init panic=-1 $mode" >"$w/log" 2>&1 ||
    { tail -10 "$w/log"; exit 1; }
grep -F 'DENIAL STOP admission' "$w/log"
if grep -E 'Kernel panic|SHELL-READY|P9-INVENTORY|: (not found|Permission denied)' "$w/log"; then exit 1; fi
echo "PASS no-media bootstrap refusal without interactive fallback"
