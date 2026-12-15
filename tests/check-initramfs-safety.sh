#!/usr/bin/env bash
# Static safety checks for the diagnostic initramfs.
# Usage: tests/check-initramfs-safety.sh initramfs.cpio.gz
source "$(dirname "$0")/../scripts/lib.sh"
source "$REPO_ROOT/scripts/busybox-applets.sh"
CPIO=$(realpath -e "${1:?cpio.gz path}")
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
(cd "$TMP" && gzip -dc "$CPIO" | cpio -idm --quiet --no-absolute-filenames)

fail=0
ok()  { echo "PASS  $*"; }
bad() { echo "FAIL  $*"; fail=1; }

[[ -f "$TMP/init" && -x "$TMP/init" ]] && ok "/init present and executable" || bad "/init missing"
[[ -f "$TMP/bin/diag" && -x "$TMP/bin/diag" ]] || bad "/bin/diag missing or not executable"
[[ -f "$TMP/bin/busybox" && -x "$TMP/bin/busybox" && ! -L "$TMP/bin/busybox" ]] || die "missing regular executable /bin/busybox"
applets=$(busybox_applets "$TMP/bin/busybox")
links=0
while IFS= read -r path; do
	if [[ "$(readlink "$TMP/$path")" == /bin/busybox ]]; then
		links=$((links + 1))
	else
		bad "/$path must be a symlink to /bin/busybox"
	fi
done <<<"$applets"
ok "static AArch64 BusyBox, required applets enabled, $links verified symlinks"

# Phase 6A accepts only the static diagnostic root. Check both directions:
# BusyBox must provide every required link, and nothing else may be added.
{
    printf '%s\0' bin/busybox bin/diag init etc/passwd etc/group etc/denial-berlna-release
    printf '%s\n' "$applets" | tr '\n' '\0'
} | LC_ALL=C sort -z | cmp -s - <(find "$TMP" ! -type d -printf '%P\0' | LC_ALL=C sort -z) \
    || bad "unexpected or missing files (modules and firmware unapproved)"
for path in init bin/diag etc/passwd etc/group etc/denial-berlna-release; do
    [[ -f "$TMP/$path" && ! -L "$TMP/$path" ]] || bad "expected a regular /$path"
done
cmp -s "$TMP/init" "$REPO_ROOT/initramfs/init" || bad "init differs from source"
cmp -s "$TMP/bin/diag" "$REPO_ROOT/initramfs/diag" || bad "diag differs from source"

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
if grep -E 'mount -t pstore' "$TMP/init" | grep -v -- '-o ro' >/dev/null; then bad "pstore mounted writable"; else ok "pstore mounted read-only"; fi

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

grep -q 'poweroff -f' "$TMP/init" && grep -B3 'poweroff -f' "$TMP/init" | grep QEMU_TEST >/dev/null \
	&& ok "poweroff only reachable in QEMU test mode" || bad "unguarded poweroff"

# Dangerous applets must be absent
for a in mkfs.ext2 mke2fs mkfs.vfat mkdosfs fdisk flash_eraseall flashcp nandwrite blkdiscard mkswap hwclock telnetd ftpd tftpd inetd rdate ntpd dd devmem; do
	for dir in sbin bin usr/sbin usr/bin; do
		if [[ -e "$TMP/$dir/$a" || -L "$TMP/$dir/$a" ]]; then
			bad "applet $a present in /$dir"
		fi
	done
done
ok "destructive and network-daemon applets absent (checked)"
exit $fail
