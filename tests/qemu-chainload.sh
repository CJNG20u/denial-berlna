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
# Usage: tests/qemu-chainload.sh <u-boot-qemu.bin> <chainload-qemu dir> <initramfs.cpio.gz>
set -euo pipefail
UB=${1:?u-boot-qemu-chainload-test.bin}; PKG=${2:?chainload-qemu dir}
RD=${3:?initramfs.cpio.gz}
initramfs_bytes=$(stat -c %s "$RD")
filler_bytes=$(stat -c %s "$PKG/vendor-ramdisk-filler.bin")
fit_bytes=$(stat -c %s "$PKG/payload.itb")
fit_offset=$(printf '0x%x' "$filler_bytes")
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
fail=0

run() { # name initrd [extra qemu args...]
	local name=$1 rd=$2; shift 2
	LD_LIBRARY_PATH="${DENIAL_TOOLS_LIBDIR:-}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
		timeout 240 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 2048 \
		-nographic -no-reboot -nic none -kernel "$UB" -initrd "$rd" "$@" \
		> "$TMP/$name.log" 2>&1 || {
			local status=$?
			cat "$TMP/$name.log" >&2
			echo "FAIL  [$name] QEMU exited with status $status" >&2
			fail=1
		}
	if [[ -n "${QEMU_CHAINLOAD_LOGDIR:-}" ]]; then
		cp "$TMP/$name.log" "$QEMU_CHAINLOAD_LOGDIR/qemu-chainload-$name.log"
	fi
}
expect() { # name pattern description
	if grep -qE "$2" "$TMP/$1.log"; then echo "PASS  [$1] $3"; else echo "FAIL  [$1] $3"; fail=1; fi
}
expect_not() {
	if grep -qE "$2" "$TMP/$1.log"; then echo "FAIL  [$1] $3"; fail=1; else echo "PASS  [$1] $3"; fi
}

run good "$PKG/initrd-combined.bin"
expect good 'abl_fit: previous-bootloader splash_region: none' "previous-bootloader splash report runs (QEMU has none)"
expect good "abl_fit: found \"denial-berlna chainload payload v1\" at offset $fit_offset, $fit_bytes bytes" "payload located at the expected unaligned offset"
if python3 -I -S - "$TMP/good.log" "$filler_bytes" "$fit_bytes" <<'PYTHON'
import re
import sys
from pathlib import Path

log = Path(sys.argv[1]).read_text()
filler_size, fit_size = map(int, sys.argv[2:])
source = re.search(r"previous-bootloader initrd (0x[0-9a-f]+)\.\.(0x[0-9a-f]+)", log)
copy = re.search(r"copied to (0x[0-9a-f]+)", log)
if not source or not copy:
    sys.exit("missing FIT memory ranges")
start, end = (int(address, 16) for address in source.groups())
dest = int(copy[1], 16)
ram_start, ram_end = 0x40000000, 0xc0000000
if not (ram_start <= start < end <= ram_end and end - start == filler_size + fit_size
        and (start + filler_size) % 8 and not dest % (2 * 1024 * 1024)
        and ram_start <= dest < dest + fit_size <= ram_end
        and (dest >= end or dest + fit_size <= start)):
    sys.exit("FIT source or copy violates QEMU RAM, alignment or overlap constraints")
PYTHON
then
	echo "PASS  [good] FIT copied to aligned, disjoint QEMU RAM"
else
	echo "FAIL  [good] invalid FIT placement"
	fail=1
fi
expect good 'Hash\(es\) for Image 0 \(kernel-1\): sha256\+' "kernel hash verified"
expect good 'Hash\(es\) for Image 1 \(fdt-1\): sha256\+' "fdt hash verified"
expect good 'Hash\(es\) for Image 2 \(ramdisk-1\): sha256\+' "ramdisk hash verified"
expect good 'BERLNA-UBOOT: stage=booti' "reached booti"
expect good 'Starting kernel' "U-Boot handed over to Linux"
expect good 'BERLNA-DIAG: KERNEL-OK' "payload kernel reached userspace (KERNEL-OK)"
# Check the exact U-Boot load range and allow Linux to free only complete pages.
range=$(sed -nE 's/.*Loading Ramdisk to ([0-9a-f]+), end ([0-9a-f]+).* OK.*/\1 \2/p' "$TMP/good.log")
freed_kib=$(sed -nE 's/.*Freeing initrd memory: ([0-9]+)K.*/\1/p' "$TMP/good.log")
if [[ "$range" =~ ^([0-9a-f]+)\ ([0-9a-f]+)$ && "$freed_kib" =~ ^[0-9]+$ ]] &&
	((16#${range#* } - 16#${range% *} == initramfs_bytes &&
	  freed_kib * 1024 <= initramfs_bytes && freed_kib * 1024 > initramfs_bytes - 2 * 65536)); then
	echo "PASS  [good] kernel freed the FIT initramfs region"
else
	echo "FAIL  [good] load range '$range', freed '$freed_kib' KiB (FIT initramfs is $initramfs_bytes bytes)"
	fail=1
fi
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

run truncated "$PKG/initrd-truncated.bin"
expect truncated 'abl_fit: no FIT with description' "truncated FIT extent rejected"
expect truncated 'BERLNA-UBOOT: ERROR chainload failed' "failure path taken"
expect_not truncated 'Starting kernel' "nothing executed"

exit $fail
