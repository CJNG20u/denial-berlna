#!/usr/bin/env bash
# Generic emulation test: boot the built arm64 kernel + diagnostic initramfs on
# QEMU's 'virt' machine. This only proves the kernel and initramfs userspace
# work on generic arm64. It says NOTHING about berlna hardware compatibility
# (no berlna DTB, no Qualcomm peripherals are involved).
# Usage: tests/qemu-initramfs.sh Image initramfs.cpio.gz
set -euo pipefail
IMG=${1:?Image}; RD=${2:?initramfs}
LOG=$(mktemp); trap 'rm -f "$LOG"' EXIT

fail=0
LD_LIBRARY_PATH="${DENIAL_TOOLS_LIBDIR:-}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
	timeout 180 qemu-system-aarch64 \
	-M virt -cpu max -smp 2 -m 1024 \
	-nographic -no-reboot -nic none \
	-kernel "$IMG" -initrd "$RD" \
	-append "console=ttyAMA0 berlna.qemu_test=1 panic=-1" \
	> "$LOG" 2>&1 || { echo "FAIL  QEMU exited with status $?"; fail=1; }
cat "$LOG"

for m in "BERLNA-DIAG: init-start" "BERLNA-DIAG: pseudo-fs-mounted" \
         "BERLNA-DIAG: qemu-test-mode" "BERLNA-DIAG: KERNEL-OK" "BERLNA-DIAG: USB-SKIPPED" "BERLNA-DIAG: DIAG-SUMMARY" \
         "=== denial-berlna diag ===" "BERLNA-DIAG: qemu-test-complete"; do
	if grep -qF "$m" "$LOG"; then echo "PASS  marker: $m"; else echo "FAIL  marker: $m"; fail=1; fi
done
grep -qE 'Kernel panic' "$LOG" && { echo "FAIL  kernel panic"; fail=1; }
exit $fail
