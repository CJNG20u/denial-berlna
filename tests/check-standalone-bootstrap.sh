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
timeout -k 3 75 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -no-reboot -nographic -nic none \
    -kernel "$base/Image" -initrd "$candidate/ramdisk.cpio.zst" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1 berlna.installed=1' >"$w/log" 2>&1 ||
    { tail -10 "$w/log"; exit 1; }
grep -F 'DENIAL STOP admission' "$w/log"
if grep -E 'Kernel panic|SHELL-READY|P9-INVENTORY|: (not found|Permission denied)' "$w/log"; then exit 1; fi
echo "PASS no-media bootstrap refusal without interactive fallback"
