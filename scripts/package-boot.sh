#!/usr/bin/env bash
# Package berlna stage-1 artifacts in the Android boot image header-v3 layout
# used by berlna (BOARD_BOOT_HEADER_VERSION=3, pagesize 4096, base 0, DTB in
# vendor_boot), as defined by LineageOS android_device_motorola_sm7325-common
# BoardConfigCommon.mk.
#
# ┌──────────────────────────────────────────────────────────────────────────┐
# │ OUTPUT IS UNSAFE AND UNREVIEWED. NOT FOR FLASHING OR fastboot boot.      │
# │ With header v3, ABL takes the DTB from the vendor_boot PARTITION. A      │
# │ RAM-booted boot.img alone would start this mainline kernel with the      │
# │ stock downstream DTB, which is incompatible. The only DTB route is       │
# │ writing vendor_boot, which is forbidden without independent review and   │
# │ explicit owner approval. See docs/boot-blockers.md.                      │
# └──────────────────────────────────────────────────────────────────────────┘
#
# SUPERSEDED (Phase 3) by scripts/package-chainload.sh, which needs no
# vendor_boot. Kept only so the vendor_boot route stays inspectable.
#
# The images are produced so reviewers can inspect the layout
# (unpack_bootimg round-trip) and so the blocker analysis is concrete.
source "$(dirname "$0")/lib.sh"
assert_no_device_ops
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
need cpio gzip sha256sum fdtput fdtget cmp

[[ "${1:-}" == "--i-understand-this-is-unsafe" ]] \
	|| die "refusing: pass --i-understand-this-is-unsafe (output is for host-side inspection only)"

check_bootimg_tools
ART="$OUT_DIR/artifacts"
PKG="$OUT_DIR/UNSAFE-unreviewed-packaging"
mkdir -p "$PKG"
for f in Image "$DTB_NAME.dtb" initramfs-berlna-stage1.cpio.gz; do
	[[ -f "$ART/$f" ]] || die "missing $ART/$f: build the kernel and initramfs first"
done

# Kernel command line. ABL appends its own androidboot.* arguments.
#  clk_ignore_unused/pd_ignore_unused: keep ABL's display clocks/GDSCs on for simple-framebuffer
#  console=tty0: framebuffer console (no UART pads known)
CMDLINE="console=tty0 loglevel=7 rdinit=/init clk_ignore_unused pd_ignore_unused panic=30"

# Empty vendor ramdisk (valid newc archive with only the trailer)
EMPTY="$PKG/vendor-ramdisk-empty.cpio"
: | cpio --create --format=newc --quiet > "$EMPTY"

COMMON=(--header_version 3 --pagesize 4096 --base 0x00000000)

run_bootimg_tool mkbootimg "${COMMON[@]}" \
	--kernel "$ART/Image" \
	--ramdisk "$ART/initramfs-berlna-stage1.cpio.gz" \
	--cmdline "$CMDLINE" \
	--os_version 13.0.0 --os_patch_level 2024-05 \
	-o "$PKG/boot-UNSAFE.img"

# Packaging-only DTB copy with the downstream base DTB's selection IDs
# (yupik.dtsi:31 msm-id <475 0x10000>, yupik-moto-base.dts:18 board-id <0 0>).
PKG_DTB="$PKG/$DTB_NAME-abl-ids.dtb"
cp "$ART/$DTB_NAME.dtb" "$PKG_DTB"
# The unsigned type expects decimal input with Ubuntu Noble's fdtput.
fdtput -t u "$PKG_DTB" / qcom,msm-id 475 65536
fdtput -t u "$PKG_DTB" / qcom,board-id 0 0
[[ "$(fdtget -t u "$PKG_DTB" / qcom,msm-id)" == "475 65536" ]] || die "msm-id injection failed"

run_bootimg_tool mkbootimg "${COMMON[@]}" \
	--vendor_boot "$PKG/vendor_boot-UNSAFE.img" \
	--vendor_ramdisk "$EMPTY" \
	--vendor_cmdline "" \
	--dtb "$PKG_DTB"

[[ "$(fdtget -t u "$PKG_DTB" / qcom,board-id)" == "0 0" ]] || die "board-id injection failed"
check=(python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py")
"${check[@]}" boot "$PKG/boot-UNSAFE.img" "$ART/Image" "$ART/initramfs-berlna-stage1.cpio.gz"
"${check[@]}" vendor_boot "$PKG/vendor_boot-UNSAFE.img" "$EMPTY" "$PKG_DTB"

# Round-trip validation
for img in boot-UNSAFE.img vendor_boot-UNSAFE.img; do
	rm -rf "$PKG/unpack-$img"
	run_bootimg_tool unpack_bootimg --boot_img "$PKG/$img" --out "$PKG/unpack-$img" > "$PKG/unpack-$img.txt"
done
grep -q 'boot image header version: 3' "$PKG/unpack-boot-UNSAFE.img.txt" || die "boot.img header is not v3"
grep -q 'vendor boot image header version: 3' "$PKG/unpack-vendor_boot-UNSAFE.img.txt" || die "vendor_boot header is not v3"
cmp -s "$PKG/unpack-boot-UNSAFE.img/kernel" "$ART/Image" || die "kernel round-trip mismatch"
cmp -s "$PKG/unpack-boot-UNSAFE.img/ramdisk" "$ART/initramfs-berlna-stage1.cpio.gz" || die "ramdisk round-trip mismatch"
cmp -s "$PKG/unpack-vendor_boot-UNSAFE.img/vendor_ramdisk" "$EMPTY" || die "vendor ramdisk round-trip mismatch"
cmp -s "$PKG/unpack-vendor_boot-UNSAFE.img/dtb" "$PKG_DTB" || die "dtb round-trip mismatch"

cat > "$PKG/DO-NOT-FLASH.txt" <<'EOF'
UNSAFE / UNREVIEWED host-side packaging output from denial-berlna.
Do not flash these images or pass them to fastboot boot.
Blockers: docs/boot-blockers.md. Approval rules: AGENTS.md.
EOF
(cd "$PKG" && sha256sum boot-UNSAFE.img vendor_boot-UNSAFE.img > SHA256SUMS)
log "packaged (UNSAFE, inspection only):"; (cd "$PKG" && ls -l boot-UNSAFE.img vendor_boot-UNSAFE.img && cat SHA256SUMS) >&2
