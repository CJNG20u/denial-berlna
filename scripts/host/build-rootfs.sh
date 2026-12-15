#!/usr/bin/env bash
# Phase 7: build the minimal graphical Denial Mobile root filesystem from
# userspace/denial-minimal.lock, running the official packages' ARM64 install
# scriptlets and hooks under QEMU user mode (owner-approved, 2026-12-15).
#
# ISOLATION. Everything runs in an unprivileged user namespace (subordinate
# IDs, no host root) with its own mount, PID, IPC, UTS and an EMPTY network
# namespace: no network at all. Inside it, /home, /tmp, /run/user and /root
# are covered with empty tmpfs, so neither the repository, the private
# firmware copies, SSH keys nor any credential is visible. Only the package
# cache, the keyrings and the target are bind-mounted under /mnt. /dev holds
# only null, zero, full, random and urandom. Scriptlets run chrooted in the
# target, through the host's qemu-aarch64 binfmt handler.
#
#   build-rootfs.sh build OUTDIR [OVERLAY...]
#                                    OUTDIR/{pkg,keys} prepared by the runner;
#                                    each OVERLAY directory is copied over the
#                                    installed root as root:root, in order
#   build-rootfs.sh clean OUTDIR     remove OUTDIR/root (owned by subordinate IDs)
#
# Signatures: pacman -U checks every package's .sig (LocalFileSigLevel =
# Required) against a keyring holding only the ALARM keys and the Denial key.
set -euo pipefail
cmd=${1:?build|clean} out=$(realpath "${2:?OUTDIR}")
repo=$(cd "$(dirname "$0")/../.." && pwd)
[[ -n ${INSIDE:-} ]] || case $out in "$repo"|"$repo"/*) echo "build-rootfs: OUTDIR inside the repository" >&2; exit 1 ;; esac

if [[ $cmd == clean ]]; then
	exec unshare --map-auto --map-root-user rm -rf -- "$out/root" "$out/gnupg"
fi
[[ $cmd == build && -z ${INSIDE:-} ]] || [[ -n ${INSIDE:-} ]] || exit 2

if [[ -z ${INSIDE:-} ]]; then
	[[ -d $out/pkg && -d $out/keys/kr && -f $out/keys/denial-repo-key.asc ]] ||
		{ echo "build-rootfs: missing $out/pkg or keys" >&2; exit 1; }
	[[ ! -e $out/root ]] || { echo "build-rootfs: $out/root exists; clean first" >&2; exit 1; }
	mkdir -p "$out/root" "$out/log"
	rm -rf "$out/overlay"; mkdir -p "$out/overlay"
	for o in "${@:3}"; do cp -a "$o/." "$out/overlay/"; done
	cp "$0" "$out/log/build-rootfs.sh"
	exec env -i PATH=/usr/bin:/bin LANG=C.UTF-8 INSIDE=1 \
		unshare --map-auto --map-root-user --mount --pid --fork --mount-proc \
		--net --ipc --uts bash "$out/log/build-rootfs.sh" build "$out"
fi

# ---- inside the namespace ----------------------------------------------
mount --make-rprivate /

m=$(mktemp -d /run/rootfs.XXXXXX 2>/dev/null || echo /mnt)
mount -t tmpfs -o mode=0755 tmpfs "$m"
for d in pkg keys root log overlay; do mkdir "$m/$d"; mount --bind "$out/$d" "$m/$d"; done
mount -o remount,bind,ro "$m/pkg"; mount -o remount,bind,ro "$m/keys"; mount -o remount,bind,ro "$m/overlay"
# Hide everything personal or private.
for hide in /home /tmp /root /run/user; do
	[[ -d $hide ]] && mount -t tmpfs -o mode=0700 tmpfs "$hide"
done
ip link show 2>/dev/null | grep -q 'state UP' && { echo "network visible" >&2; exit 1; }
root=$m/root
mkdir -p "$root"/{dev,proc,sys,run,tmp,etc/pacman.d/hooks,var/lib/pacman,var/cache/pacman/pkg}
mount -t tmpfs -o mode=0755 tmpfs "$root/dev"
for n in null zero full random urandom; do
	touch "$root/dev/$n"; mount --bind "/dev/$n" "$root/dev/$n"
done
ln -s /proc/self/fd "$root/dev/fd"
mount -t proc proc "$root/proc"
mount -t tmpfs -o mode=0755 tmpfs "$root/run"
mount -t tmpfs tmpfs "$root/tmp"

# A keyring of exactly the ALARM keys and the Denial key.
gnupg=$m/gnupg
mkdir -m 700 "$gnupg"
pacman-key --gpgdir "$gnupg" --init >/dev/null 2>&1
pacman-key --gpgdir "$gnupg" --populate-from "$m/keys/kr/usr/share/pacman/keyrings" --populate archlinuxarm >/dev/null 2>&1
pacman-key --gpgdir "$gnupg" --add "$m/keys/denial-repo-key.asc" >/dev/null 2>&1
pacman-key --gpgdir "$gnupg" --lsign-key AE4108FA5E91E26BE0EE331E0F5B3AD16E023091 >/dev/null 2>&1

cat >"$m/pacman.conf" <<EOF
[options]
Architecture = aarch64
SigLevel = Required DatabaseOptional
LocalFileSigLevel = Required
DisableSandbox
NoExtract = usr/share/help/* usr/share/doc/* usr/share/gtk-doc/*
EOF
mapfile -t pkgs < <(ls "$m"/pkg/*.pkg.tar.* | grep -v '\.sig$')
echo "installing ${#pkgs[@]} packages (no network, scriptlets under qemu-aarch64)"
pacman -r "$root" --config "$m/pacman.conf" --gpgdir "$gnupg" --cachedir "$root/var/cache/pacman/pkg" \
	--hookdir "$root/etc/pacman.d/hooks" --logfile "$m/log/pacman.log" \
	--noconfirm --noprogressbar -U "${pkgs[@]}" >"$m/log/pacman.out" 2>&1 || {
	tail -40 "$m/log/pacman.out"; exit 1; }
# The phone's own pacman reads its database back (and runs at all).
chroot "$root" /usr/bin/pacman -Q >"$m/log/installed.txt"
chroot "$root" /usr/bin/uname -m >"$m/log/arch.txt"
umount "$root/dev/"{null,zero,full,random,urandom} "$root/dev" "$root/proc" "$root/run" "$root/tmp"
rm -rf "$root/var/cache/pacman/pkg"/* "$root/dev/fd"
# Overlays: files only, owned by root, modes kept; then a fresh machine id.
tar -C "$m/overlay" --owner=0 --group=0 -cf - . | tar -C "$root" -xpf - --no-same-owner
chown -R 0:0 "$root/etc/denial" "$root/etc/systemd/system" 2>/dev/null || true
: >"$root/etc/machine-id"
find "$m/overlay" -type f -o -type l | sed "s#^$m/overlay##" | sort >"$m/log/overlay.txt"
echo "installed $(wc -l <"$m/log/installed.txt") packages; chroot arch $(cat "$m/log/arch.txt")"
