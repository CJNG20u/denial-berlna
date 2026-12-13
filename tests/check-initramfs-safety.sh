#!/usr/bin/env bash
# Static safety checks for the diagnostic initramfs.
# Usage: tests/check-initramfs-safety.sh initramfs.cpio.gz
set -euo pipefail
CPIO=${1:?cpio.gz path}
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
(cd "$TMP" && gzip -dc "$CPIO" | cpio -idm --quiet --no-absolute-filenames)

fail=0
ok()  { echo "PASS  $*"; }
bad() { echo "FAIL  $*"; fail=1; }

[[ -x "$TMP/init" ]] && ok "/init present and executable" || bad "/init missing"
file "$TMP/bin/busybox" | grep -q 'ARM aarch64.*statically linked' && ok "busybox static aarch64" || bad "busybox not static aarch64"

# Scripts we ship must not touch storage, flash, reboot, or install anything.
for s in init bin/diag; do
	code=$(grep -vE '^\s*#' "$TMP/$s")
	if grep -nE '/dev/(block|sd[a-z]|mmcblk|ufs|nvme|mtd)|\bmkfs|\bmke2fs|\bfdisk|\bdd\b|\bflash|\bfastboot|\breboot\b' <<<"$code"; then
		bad "$s contains a storage/flash/reboot operation"
	else
		ok "$s: no storage/flash/reboot operations"
	fi
	# Only pseudo filesystems may be mounted
	if grep -oE 'mount -t [a-z]+' <<<"$code" | awk '{print $3}' | grep -vxE 'devtmpfs|proc|sysfs|devpts|tmpfs|configfs|pstore'; then
		bad "$s mounts a non-pseudo filesystem"
	else
		ok "$s: only pseudo filesystems mounted"
	fi
done
grep -q 'poweroff -f' "$TMP/init" && grep -B3 'poweroff -f' "$TMP/init" | grep -q QEMU_TEST \
	&& ok "poweroff only reachable in QEMU test mode" || bad "unguarded poweroff"

# Dangerous applets must be absent
for a in mkfs.ext2 mke2fs mkfs.vfat mkdosfs fdisk flash_eraseall flashcp nandwrite blkdiscard mkswap; do
	[[ -e "$TMP/sbin/$a" || -e "$TMP/bin/$a" || -e "$TMP/usr/sbin/$a" || -e "$TMP/usr/bin/$a" ]] \
		&& bad "applet $a present" || true
done
ok "destructive applets absent (checked)"
exit $fail
