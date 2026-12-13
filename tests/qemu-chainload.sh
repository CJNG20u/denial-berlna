#!/usr/bin/env bash
# EMULATION test of the RAM-only chainload mechanism (QEMU "virt", generic
# arm64). QEMU direct-boots U-Boot the way ABL does: as the boot image
# "kernel", with the ramdisk (fake vendor ramdisk + our FIT, unaligned) as
# the initrd and the previous-stage FDT in x0.
#
# Proves: abl_fit locates/validates the payload, FIT hashes are enforced,
# the payload kernel + initramfs boot, and bad payloads fail closed.
# Does NOT prove anything about berlna hardware, Motorola ABL behaviour, or
# the snapdragon board code (memory map, LMB reservation from ABL's FDT).
#
# Usage: tests/qemu-chainload.sh <u-boot-qemu.bin> <chainload-qemu dir>
set -euo pipefail
UB=${1:?u-boot-qemu-chainload-test.bin}; PKG=${2:?chainload-qemu dir}
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
fail=0

run() { # name initrd [extra qemu args...]
	local name=$1 rd=$2; shift 2
	LD_LIBRARY_PATH="${DENIAL_TOOLS_LIBDIR:-}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
		timeout 240 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 2048 \
		-nographic -no-reboot -nic none -kernel "$UB" -initrd "$rd" "$@" \
		> "$TMP/$name.log" 2>&1 || true
	set -- "$name"
	cp "$TMP/$1.log" "${QEMU_CHAINLOAD_LOGDIR:-$TMP}/qemu-chainload-$1.log" 2>/dev/null || true
}
expect() { # name pattern description
	if grep -qE "$2" "$TMP/$1.log"; then echo "PASS  [$1] $3"; else echo "FAIL  [$1] $3"; fail=1; fi
}
expect_not() {
	if grep -qE "$2" "$TMP/$1.log"; then echo "FAIL  [$1] $3"; fail=1; else echo "PASS  [$1] $3"; fi
}

run good "$PKG/initrd-combined.bin"
expect good 'abl_fit: previous-bootloader splash_region: none' "previous-bootloader splash report runs (QEMU has none)"
expect good 'abl_fit: found "denial-berlna chainload payload v1" at offset 0x[0-9a-f]+' "payload located inside combined ramdisk"
expect good 'Hash\(es\) for Image 0 \(kernel-1\): sha256\+' "kernel hash verified"
expect good 'Hash\(es\) for Image 1 \(fdt-1\): sha256\+' "fdt hash verified"
expect good 'Hash\(es\) for Image 2 \(ramdisk-1\): sha256\+' "ramdisk hash verified"
expect good 'BERLNA-UBOOT: stage=booti' "reached booti"
expect good 'Starting kernel' "U-Boot handed over to Linux"
expect good 'BERLNA-DIAG: KERNEL-OK' "payload kernel reached userspace (KERNEL-OK)"
expect good 'Freeing initrd memory: 1[01][0-9][0-9]K' "kernel got the FIT initramfs, not the whole ABL ramdisk"
expect good 'BERLNA-DIAG: qemu-test-complete' "diagnostics completed"
expect_not good 'Kernel panic|chainload failed' "no panic, no chainload failure"

# Previous-bootloader FDT with the quirks of Motorola ABL's live FDT
# (dtc-invalid /chosen property names, ABL-rewritten splash_region).
run ablfdt "$PKG/initrd-combined.bin" -dtb "$PKG/prevbl-abl-like.dtb"
expect ablfdt 'abl_fit: previous-bootloader splash_region 0xb0000000\+0x100000' "splash_region read from an ABL-like FDT"
expect ablfdt 'abl_fit: found "denial-berlna chainload payload v1"' "payload located despite dtc-invalid /chosen property names"
expect ablfdt 'BERLNA-DIAG: KERNEL-OK' "payload kernel reached userspace"
expect_not ablfdt 'Kernel panic|chainload failed' "no panic, no chainload failure"

run wrongdesc "$PKG/initrd-wrongdesc.bin"
expect wrongdesc 'abl_fit: no FIT with description' "payload with another description rejected"
expect wrongdesc 'BERLNA-UBOOT: ERROR chainload failed' "failure path taken"
expect_not wrongdesc 'Starting kernel' "nothing executed"

run badhash "$PKG/initrd-badhash.bin"
expect badhash 'Bad hash' "corrupted kernel detected by FIT hash"
expect badhash 'BERLNA-UBOOT: ERROR chainload failed' "failure path taken"
expect_not badhash 'Starting kernel' "nothing executed"

exit $fail
