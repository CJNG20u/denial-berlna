#!/usr/bin/env bash
# Build the stage-1 diagnostic initramfs: static aarch64 BusyBox + initramfs/init.
# Host-only. Output: $OUT_DIR/artifacts/initramfs-berlna-stage1.cpio.gz
source "$(dirname "$0")/lib.sh"
assert_no_device_ops

CROSS_COMPILE="${CROSS_COMPILE:-aarch64-linux-gnu-}"
need "${CROSS_COMPILE}gcc" make cpio gzip tar bzip2 find sort sha256sum

ART="$OUT_DIR/artifacts"; LOGS="$OUT_DIR/logs"
BB_URL=$(lock_get busybox url); BB_SHA=$(lock_get busybox sha)
BB_TAR="$SRC_DIR/dl/$(basename "$BB_URL")"
BB_VER=$(basename "$BB_URL" .tar.bz2)
BB_BUILD="$OUT_DIR/$BB_VER"
STAGE="$OUT_DIR/initramfs-root"
mkdir -p "$ART" "$LOGS"

[[ -f "$BB_TAR" ]] || die "missing $BB_TAR: run scripts/fetch-sources.sh busybox"
echo "$BB_SHA  $BB_TAR" | sha256sum -c --quiet - || die "BusyBox tarball checksum mismatch"

# --- BusyBox (static) --------------------------------------------------------
# Applets removed from the BusyBox defconfig. Changing this list forces a rebuild.
#  - storage/flash/RTC writers: never needed in a diagnostic shell
#  - network daemons that give shells or file transfer: no network shell
BB_DROP='HWCLOCK|FSCK|MKFS[A-Z0-9_]*|MKE2FS|MKDOSFS|FDISK|FLASH[A-Z_]*|NANDWRITE|NANDDUMP|UBI[A-Z_]*|BLKDISCARD|SWAPON|SWAPOFF|MKSWAP|TELNETD|FTPD|TFTPD|INETD|RDATE|NTPD'
BB_POLICY=$(printf '%s' "$BB_DROP" | sha256sum | cut -c1-16)
if [[ ! -x "$BB_BUILD/busybox" ]] || [[ "$(cat "$BB_BUILD/.denial-policy" 2>/dev/null)" != "$BB_POLICY" ]]; then
	log "building $BB_VER (static, ${CROSS_COMPILE%-})"
	rm -rf "$BB_BUILD"; tar -C "$OUT_DIR" -xjf "$BB_TAR"
	# Subshell with set -e: inside "{ ...; } || die" errexit is ignored, which
	# once hid a failed make (CI run 49175814839).
	(
		set -euo pipefail
		make -C "$BB_BUILD" ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE" defconfig
		cfg="$BB_BUILD/.config"
		sed -i -E 's/^# CONFIG_STATIC is not set/CONFIG_STATIC=y/' "$cfg"
		# 'tc' does not build against current kernel headers (CBQ removed upstream).
		sed -i -E 's/^CONFIG_TC=y/# CONFIG_TC is not set/' "$cfg"
		# BusyBox 1.37 enables x86 SHA-NI code paths on non-x86 targets; disable.
		sed -i -E 's/^CONFIG_(SHA1|SHA256)_HWACCEL=y/# CONFIG_\1_HWACCEL is not set/' "$cfg"
		# Not needed in a diagnostic shell; avoid surprises.
		sed -i -E "s/^CONFIG_(FEATURE_)?($BB_DROP)=y/# CONFIG_\\1\\2 is not set/" "$cfg"
		yes "" | make -C "$BB_BUILD" ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE" oldconfig >/dev/null
		make -C "$BB_BUILD" ARCH=arm64 CROSS_COMPILE="$CROSS_COMPILE" -j"$(nproc)"
		test -x "$BB_BUILD/busybox"
		echo "$BB_POLICY" > "$BB_BUILD/.denial-policy"
	) > "$LOGS/busybox-build.log" 2>&1 || { grep -nE 'error|Error|\*\*\*' "$LOGS/busybox-build.log" | head -20; tail -40 "$LOGS/busybox-build.log"; die "BusyBox build failed"; }
fi
# Check ELF properties, not file(1) wording ("statically linked" vs "static-pie linked").
bb_elf="$BB_BUILD/busybox"
readelf -h "$bb_elf" | grep -qE 'Machine:[[:space:]]+AArch64' || die "busybox is not an aarch64 binary"
! readelf -lW "$bb_elf" | grep -q 'INTERP' || die "busybox has a program interpreter (not static)"
! readelf -dW "$bb_elf" 2>/dev/null | grep -q '(NEEDED)' || die "busybox needs shared libraries (not static)"

# Destructive applets that must never be present
for a in mkfs.ext2 mke2fs mkdosfs mkfs.vfat fdisk flash_eraseall flashcp nandwrite blkdiscard mkswap hwclock telnetd ftpd tftpd inetd rdate ntpd; do
	"$BB_BUILD/busybox" --list | grep -qx "$a" && die "unsafe applet '$a' enabled in BusyBox"
done

# --- Assemble root -----------------------------------------------------------
log "assembling initramfs root"
rm -rf "$STAGE"
mkdir -p "$STAGE"/{bin,sbin,usr/bin,usr/sbin,dev,proc,sys,run,tmp,etc,root}
install -m 0755 "$BB_BUILD/busybox" "$STAGE/bin/busybox"
for applet in $("$BB_BUILD/busybox" --list-full); do
	[[ -e "$STAGE/$applet" ]] || ln -s /bin/busybox "$STAGE/$applet"
done
install -m 0755 "$REPO_ROOT/initramfs/init" "$STAGE/init"
install -m 0755 "$REPO_ROOT/initramfs/diag" "$STAGE/bin/diag"
echo "root:x:0:0:root:/root:/bin/sh" > "$STAGE/etc/passwd"
echo "root:x:0:" > "$STAGE/etc/group"
printf 'denial-berlna stage-1 diagnostic initramfs\nbusybox=%s\n' "$BB_VER" > "$STAGE/etc/denial-berlna-release"

# --- Reproducible cpio -------------------------------------------------------
OUT_CPIO="$ART/initramfs-berlna-stage1.cpio.gz"
find "$STAGE" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
(cd "$STAGE" && find . -mindepth 1 -print0 | sort -z \
	| cpio --null --create --format=newc --owner=0:0 --reproducible --quiet) \
	| gzip -9 -n > "$OUT_CPIO"

(cd "$ART" && sha256sum initramfs-berlna-stage1.cpio.gz > SHA256SUMS.initramfs)
{
	echo "busybox=$BB_VER sha256=$BB_SHA"
	echo "cross_gcc=$(${CROSS_COMPILE}gcc --version | head -1)"
	echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
	echo "files=$(cd "$STAGE" && find . -mindepth 1 | wc -l)"
} > "$ART/build-info-initramfs.txt"
log "initramfs: $(ls -l "$OUT_CPIO" | awk '{print $5}') bytes, $(cat "$ART/SHA256SUMS.initramfs")"
