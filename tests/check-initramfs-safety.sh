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
if readelf -h "$TMP/bin/busybox" | grep -qE 'Machine:[[:space:]]+AArch64' \
	&& ! readelf -lW "$TMP/bin/busybox" | grep -q INTERP \
	&& ! readelf -dW "$TMP/bin/busybox" 2>/dev/null | grep -q '(NEEDED)'; then
	ok "busybox static aarch64"
else
	bad "busybox not static aarch64"
fi

# Scripts we ship must not touch storage, flash, reboot, or install anything.
for s in init bin/diag; do
	code=$(grep -vE '^\s*#' "$TMP/$s")
	if grep -nE '/dev/(block|sd[a-z]|mmcblk|ufs|nvme|mtd)|\bmkfs|\bmke2fs|\bfdisk|\bdd\b|\bflash|\bfastboot|\breboot($|[^-a-z_])' <<<"$code"; then
		bad "$s contains a storage/flash/reboot operation"
	else
		ok "$s: no storage/flash/reboot operations"
	fi
	# Only pseudo filesystems may be mounted
	if grep -oE 'mount -t [a-z]+' <<<"$code" | awk '{print $3}' | grep -vxE 'devtmpfs|proc|sysfs|devpts|tmpfs|configfs|debugfs|pstore'; then
		bad "$s mounts a non-pseudo filesystem"
	else
		ok "$s: only pseudo filesystems mounted"
	fi
done
# pstore must be mounted read-only (never erase previous-boot records).
if grep -E 'mount -t pstore' "$TMP/init" | grep -qv -- '-o ro'; then bad "pstore mounted writable"; else ok "pstore mounted read-only"; fi

# No network shell, ever: no telnetd, no nc -e, no shell bound to a socket.
code=$(grep -vE '^\s*#' "$TMP/init" "$TMP/bin/diag")
if grep -nE '\btelnetd\b|\bnc\b.*-e|\bsshd\b|\bdropbear\b|\binetd\b' <<<"$code"; then
	bad "a network shell or daemon is started"
else
	ok "no network shell (telnetd/nc -e/sshd/inetd absent from scripts)"
fi
# USB networking is opt-in: setup_usbnet only runs behind berlna.usbnet=1.
if grep -q 'cmdline_has berlna.usbnet=1 && USBNET=1' "$TMP/init" \
   && [[ $(grep -cE '^\s*[^#]*setup_usbnet\b' "$TMP/init") -eq 2 ]] \
   && grep -qE 'if \[ -n "\$USBNET" \]; then setup_usbnet' "$TMP/init"; then
	ok "USB networking only with berlna.usbnet=1"
else
	bad "USB networking not gated by berlna.usbnet=1"
fi
# Kernel-OK and USB status are reported separately.
for m in 'KERNEL-OK' 'USB-OK' 'USB-FAIL' 'USB-CONFIGURED' 'SHELL-READY' 'DIAG-SUMMARY'; do
	grep -q "marker \"$m" "$TMP/init" && ok "marker $m present" || bad "marker $m missing"
done

grep -q 'poweroff -f' "$TMP/init" && grep -B3 'poweroff -f' "$TMP/init" | grep -q QEMU_TEST \
	&& ok "poweroff only reachable in QEMU test mode" || bad "unguarded poweroff"

# Dangerous applets must be absent
for a in mkfs.ext2 mke2fs mkfs.vfat mkdosfs fdisk flash_eraseall flashcp nandwrite blkdiscard mkswap hwclock telnetd ftpd tftpd inetd rdate ntpd; do
	[[ -e "$TMP/sbin/$a" || -e "$TMP/bin/$a" || -e "$TMP/usr/sbin/$a" || -e "$TMP/usr/bin/$a" ]] \
		&& bad "applet $a present" || true
done
ok "destructive and network-daemon applets absent (checked)"
exit $fail
