#!/usr/bin/env bash
# Package the RAM-only chainload: U-Boot as the "kernel" of an Android boot
# image (header v3), with the real kernel + DTB + initramfs carried in the
# boot image's ramdisk as a FIT that U-Boot finds with `abl_fit`.
#
# Nothing here writes vendor_boot, dtbo or any other partition. ABL still
# takes its own DTB from the stock vendor_boot; U-Boot ignores it (except
# for the memory map and the initrd range) and boots Linux with our DTB.
#
# Usage:
#   scripts/package-chainload.sh --qemu-test
#       Emulation payload for tests/qemu-chainload.sh (QEMU virt DTB).
#   scripts/package-chainload.sh --i-understand-this-is-unsafe
#       berlna boot image. UNREVIEWED; NOT approved for fastboot boot.
#   scripts/package-chainload.sh --i-understand-this-is-unsafe-diag
#       Legacy Phase 5E diagnostic image path in UNSAFE-chainload-diag/.
#       Also UNREVIEWED and NOT approved for fastboot boot.
#   scripts/package-chainload.sh --i-understand-this-is-unsafe-diag-5f
#       Legacy Phase 5F path. Refused: that image was physically booted and is
#       preserved (it carries the inverted lmb_alloc() check).
#   scripts/package-chainload.sh --i-understand-this-is-unsafe-diag-5g
#       Legacy Phase 5G path. Refused: that image ran on the fourth boot and is
#       preserved.
#   scripts/package-chainload.sh --i-understand-this-is-unsafe-diag-5h
#       Phase 5H diagnostic image in UNSAFE-chainload-diag-5h/: diagnostic
#       U-Boot (state beacons) + a payload whose DTB enables the simple-
#       framebuffer console and whose command line is BERLNA_DIAG_CMDLINE
#       (scripts/lib.sh: on-screen log, Linux breadcrumbs, panic=45).
#       Keeps the Phase 5E/5F/5G images untouched. UNREVIEWED; NOT approved.
#
# ┌──────────────────────────────────────────────────────────────────────────┐
# │ The berlna output is for HOST-SIDE INSPECTION ONLY. Running it on the    │
# │ phone (even `fastboot boot`, which writes nothing) needs independent     │
# │ review and the owner's explicit approval of that one operation.         │
# │ See AGENTS.md, docs/boot-blockers.md, docs/recovery-plan.md.             │
# └──────────────────────────────────────────────────────────────────────────┘
source "$(dirname "$0")/lib.sh"
assert_no_device_ops
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
need sha256sum fdtput fdtget cmp dtc python3 gzip realpath

MODE="${1:-}"
OUT_DIR=$(realpath -m "$OUT_DIR")
if [[ "$MODE" == "--i-understand-this-is-unsafe-diag" ]]; then
	die "the Phase 5E diagnostic image path is preserved; use --i-understand-this-is-unsafe-diag-5h"
fi
if [[ "$MODE" == "--i-understand-this-is-unsafe-diag-5f" || "$MODE" == "--i-understand-this-is-unsafe-diag-5g" ]]; then
	die "the ${MODE##*-diag-} diagnostic image path is preserved; use --i-understand-this-is-unsafe-diag-5h"
fi
ART="$OUT_DIR/artifacts"
MKIMAGE="$OUT_DIR/uboot-berlna/tools/mkimage"
[[ -x "$MKIMAGE" ]] || MKIMAGE="$OUT_DIR/uboot-qemu/tools/mkimage"
[[ -x "$MKIMAGE" ]] || die "mkimage missing: run scripts/build-bootloader.sh first"

# Must equal berlna_desc in bootloader/configs/denial-berlna.env.
FIT_DESC="denial-berlna chainload payload v1"
grep -qxF "berlna_desc=$FIT_DESC" "$REPO_ROOT/bootloader/configs/denial-berlna.env" \
	|| die "FIT description out of sync with bootloader/configs/denial-berlna.env"
if [[ "$MODE" == "--i-understand-this-is-unsafe-diag-5h" ]]; then
	grep -qxF "berlna_desc=$FIT_DESC" "$REPO_ROOT/bootloader/configs/denial-berlna-diag.env" \
		|| die "FIT description out of sync with bootloader/configs/denial-berlna-diag.env"
fi

# make_fit <dtb> <out.itb>: kernel Image.gz + DTB + initramfs, SHA-256 per image.
make_fit() (
	local dtb=$1 out=$2 work release
	work=$(mktemp -d)
	trap 'rm -rf "$work"' EXIT
	release=$(cat "$OUT_DIR/kbuild/include/config/kernel.release")
	[[ "$release" =~ ^[A-Za-z0-9._+~-]+$ ]] || die "invalid kernel release in FIT description"
	local dtb_size
	dtb_size=$(stat -c %s "$dtb")
	((dtb_size > 0 && dtb_size <= 2 * 1024 * 1024)) || die "DTB exceeds U-Boot FDT buffer"
	ln -s "$ART/Image.gz" "$work/kernel.gz"
	ln -s "$ART/initramfs-berlna-stage1.cpio.gz" "$work/ramdisk.cpio.gz"
	ln -s "$dtb" "$work/payload.dtb"
	cd "$work"
	# mkimage runs dtc through a shell. Pass fixed filenames and use relative
	# incbin paths, so host directory names do not enter the command or DTS.
	cat > payload.its <<-EOF
	/dts-v1/;
	/ {
		description = "$FIT_DESC";
		#address-cells = <1>;
		images {
			kernel-1 {
				description = "Linux $release";
				data = /incbin/("kernel.gz");
				type = "kernel_noload";
				arch = "arm64";
				os = "linux";
				compression = "gzip";
				load = <0>;
				entry = <0>;
				hash-1 { algo = "sha256"; };
			};
			fdt-1 {
				description = "payload DTB";
				data = /incbin/("payload.dtb");
				type = "flat_dt";
				arch = "arm64";
				compression = "none";
				hash-1 { algo = "sha256"; };
			};
			ramdisk-1 {
				description = "initramfs-berlna-stage1";
				data = /incbin/("ramdisk.cpio.gz");
				type = "ramdisk";
				arch = "arm64";
				os = "linux";
				compression = "none";
				hash-1 { algo = "sha256"; };
			};
		};
		configurations {
			default = "conf-1";
			conf-1 {
				description = "berlna stage-1";
				kernel = "kernel-1";
				fdt = "fdt-1";
				ramdisk = "ramdisk-1";
			};
		};
	};
	EOF
	"$MKIMAGE" -f payload.its payload.itb > "${out%.itb}.mkimage.txt" || die "mkimage failed for $out"
	[[ "$(fdtget -t s payload.itb / description)" == "$FIT_DESC" ]] || die "FIT description check failed"
	cp payload.its "${out%.itb}.its"
	mv payload.itb "$out"
)

for f in Image Image.gz "$DTB_NAME.dtb" initramfs-berlna-stage1.cpio.gz; do
	[[ -f "$ART/$f" ]] || die "missing $ART/$f: build kernel and initramfs first"
done

# The Qualcomm board allocates 128 MiB kernel/ramdisk and 2 MiB FDT buffers.
# imxtract also caps decompression at CONFIG_SYS_XIMG_LEN (both variants).
case "$MODE" in
	--qemu-test) cfg="$OUT_DIR/uboot-qemu/.config" ;;
	--i-understand-this-is-unsafe) cfg="$ART/config-u-boot-berlna" ;;
	--i-understand-this-is-unsafe-diag-5h) cfg="$ART/config-u-boot-berlna-diag" ;;
	*) die "usage: $0 --qemu-test | --i-understand-this-is-unsafe | --i-understand-this-is-unsafe-diag-5h" ;;
esac
ximg_limit=$(sed -n 's/^CONFIG_SYS_XIMG_LEN=//p' "$cfg")
[[ "$ximg_limit" =~ ^0x[0-9a-fA-F]+$ ]] || die "invalid U-Boot extraction limit"
kernel_size=$(stat -c %s "$ART/Image")
ramdisk_size=$(stat -c %s "$ART/initramfs-berlna-stage1.cpio.gz")
((kernel_size > 0 && kernel_size <= ximg_limit && kernel_size <= 128 * 1024 * 1024)) \
	|| die "kernel exceeds U-Boot extraction capacity"
((ramdisk_size > 0 && ramdisk_size <= 128 * 1024 * 1024)) || die "initramfs exceeds extraction capacity"
gzip -dc "$ART/Image.gz" | cmp - "$ART/Image" || die "Image.gz does not match the validated Image"

case "$MODE" in
--qemu-test)
	need qemu-system-aarch64 timeout
	PKG="$OUT_DIR/chainload-qemu"
	rm -rf "$PKG"; mkdir -p "$PKG"
	[[ -f "$ART/u-boot-qemu-chainload-test.bin" ]] || die "run scripts/build-bootloader.sh qemu first"
	# QEMU virt DTB for exactly the machine tests/qemu-chainload.sh starts.
	dump_qemu_virt_dtb "$PKG/virt.dtb" \
		|| die "qemu dumpdtb failed"
	nodes=$(fdtget -l "$PKG/virt.dtb" /)
	if ! grep -qxF chosen <<<"$nodes"; then fdtput -c "$PKG/virt.dtb" /chosen; fi
	# QEMU puts fresh random seeds in /chosen each run; drop them for reproducibility.
	properties=$(fdtget -p "$PKG/virt.dtb" /chosen)
	for p in rng-seed kaslr-seed; do
		if grep -qxF "$p" <<<"$properties"; then fdtput -d "$PKG/virt.dtb" /chosen "$p"; fi
	done
	fdtput -t s "$PKG/virt.dtb" /chosen bootargs "console=ttyAMA0 berlna.qemu_test=1 panic=-1"
	# Re-serialise: fdtput -d leaves the deleted bytes in the blob's free space.
	dtc -q -I dtb -O dtb -o "$PKG/virt.norm.dtb" "$PKG/virt.dtb"
	mv "$PKG/virt.norm.dtb" "$PKG/virt.dtb"
	make_fit "$PKG/virt.dtb" "$PKG/payload.itb"
	# Previous-bootloader FDT mimicking quirks of Motorola ABL's live FDT
	# (Phase 3.6, /sys/firmware/fdt): /chosen/mmi,bl_sigs property names that
	# dtc rejects, and a /reserved-memory/splash_region rewritten by ABL. QEMU
	# adds the 64-bit linux,initrd-start/end cells itself. Used with -dtb.
	dtc -q -I dtb -O dts -o "$PKG/prevbl-abl-like.dts" "$PKG/virt.dtb"
	cat >> "$PKG/prevbl-abl-like.dts" <<-'DTS'
		/ {
			reserved-memory {
				#address-cells = <2>;
				#size-cells = <2>;
				ranges;
				splash_region {
					reg = <0x0 0xb0000000 0x0 0x100000>;
				};
			};
			chosen {
				mmi,bl_sigs {
				};
			};
		};
		DTS
	dtc -q -I dts -O dtb -o "$PKG/prevbl-abl-like.dtb" "$PKG/prevbl-abl-like.dts"
	fdtput -t s "$PKG/prevbl-abl-like.dtb" /chosen/mmi,bl_sigs 'sig=<abl;quirk:1>' x
	! dtc -q -I dtb -O dts -o /dev/null "$PKG/prevbl-abl-like.dtb" 2>/dev/null \
		|| die "prevbl-abl-like.dtb lost its dtc-invalid property name"
	# Emulate ABL's header-v3 ramdisk concatenation: vendor ramdisk first
	# (here an odd-sized deterministic filler, so the FIT is unaligned), then
	# the boot image ramdisk (our FIT).
	python3 -c 'import sys,hashlib
size = 3000001
for offset in range(0, size, 32):
    block = hashlib.sha256(b"vendor-ramdisk-filler-%d" % (offset // 32)).digest()
    sys.stdout.buffer.write(block[:size - offset])' > "$PKG/vendor-ramdisk-filler.bin"
	cat "$PKG/vendor-ramdisk-filler.bin" "$PKG/payload.itb" > "$PKG/initrd-combined.bin"
	# Keep the FIT header but truncate its body to test the advertised extent.
	{
		cat "$PKG/vendor-ramdisk-filler.bin"
		head -c 64 "$PKG/payload.itb"
	} > "$PKG/initrd-truncated.bin"

	# Negative cases: wrong description, and a corrupted image hash.
	cp "$PKG/payload.itb" "$PKG/payload-wrongdesc.itb"
	fdtput -t s "$PKG/payload-wrongdesc.itb" / description "some other payload"
	cat "$PKG/vendor-ramdisk-filler.bin" "$PKG/payload-wrongdesc.itb" > "$PKG/initrd-wrongdesc.bin"
	cp "$PKG/payload.itb" "$PKG/payload-badhash.itb"
	python3 - "$PKG/payload-badhash.itb" <<-'EOF'
	import sys
	p = sys.argv[1]; b = bytearray(open(p, "rb").read())
	# Flip one byte in the middle of the file (inside the kernel data).
	b[len(b) // 2] ^= 0xFF
	open(p, "wb").write(b)
	EOF
	cat "$PKG/vendor-ramdisk-filler.bin" "$PKG/payload-badhash.itb" > "$PKG/initrd-badhash.bin"
	(cd "$PKG" && sha256sum payload.itb initrd-combined.bin > SHA256SUMS)
	log "emulation payload ready in $PKG"
	;;

--i-understand-this-is-unsafe|--i-understand-this-is-unsafe-diag-5h)
	if [[ "$MODE" == *-diag-5h ]]; then
		UBIN="$ART/u-boot-berlna-diag.bin"
		PKG="$OUT_DIR/UNSAFE-chainload-diag-5h"
		IMG_NAME="chainload-diag-5h-UNSAFE.img"
		BUILD_TARGET="berlna-diag"
		VARIANT="Phase 5H diagnostic: U-Boot state beacons, on-screen Linux console, Linux breadcrumbs"
		CMDLINE="$BERLNA_DIAG_CMDLINE"
		FB_CONSOLE=1
	else
		UBIN="$ART/u-boot-berlna.bin"
		PKG="$OUT_DIR/UNSAFE-chainload"
		IMG_NAME="chainload-boot-UNSAFE.img"
		BUILD_TARGET="berlna"
		VARIANT="production chainload"
		CMDLINE="$BERLNA_CMDLINE"
		FB_CONSOLE=0
	fi
	check_bootimg_tools
	# Package into a scratch directory first. An existing image is replaced
	# only if the new one is byte-identical or a copy of the old one is
	# preserved under $OUT_DIR/preserved-*/ (images that ran on the phone are
	# evidence).
	FINAL_PKG="$PKG"
	PKG="$FINAL_PKG.partial"
	rm -rf "$PKG"; mkdir -p "$PKG"
	[[ -f "$UBIN" ]] || die "run scripts/build-bootloader.sh $BUILD_TARGET first"

	# Payload DTB: the validated kernel DTB plus the kernel command line in
	# /chosen/bootargs (U-Boot's "bootargs" is unset, so this is kept).
	# No qcom,msm-id/board-id: ABL never sees this DTB.
	# The command lines are defined once in scripts/lib.sh (BERLNA_CMDLINE,
	# BERLNA_DIAG_CMDLINE).
	cp "$ART/$DTB_NAME.dtb" "$PKG/$DTB_NAME-payload.dtb"
	fdtput -t s "$PKG/$DTB_NAME-payload.dtb" /chosen bootargs "$CMDLINE"
	if ((FB_CONSOLE)); then
		# Diagnostic only: hand the bootloader's splash frame to simpledrm.
		# The node is the one the U-Boot beacons already validated on the
		# phone (1080x2460, stride 4320, inside no-map splash@e1000000).
		fdtput -t s "$PKG/$DTB_NAME-payload.dtb" /chosen/framebuffer@e1000000 status okay
	fi
	make_fit "$PKG/$DTB_NAME-payload.dtb" "$PKG/payload.itb"

	# Header v3 boot image, as berlna's ABL expects (BoardConfigCommon.mk:
	# BOARD_BOOT_HEADER_VERSION 3, pagesize 4096, base 0). os_version and
	# patch level mirror the installed stock build (13, 2024-05).
	run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
		--kernel "$UBIN" \
		--ramdisk "$PKG/payload.itb" \
		--cmdline "" \
		--os_version 13.0.0 --os_patch_level 2024-05 \
		-o "$PKG/$IMG_NAME"

	python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py" boot "$PKG/$IMG_NAME" \
		"$UBIN" "$PKG/payload.itb"
	rm -rf "$PKG/unpack"
	run_bootimg_tool unpack_bootimg --boot_img "$PKG/$IMG_NAME" --out "$PKG/unpack" > "$PKG/unpack.txt"
	grep -q 'boot image header version: 3' "$PKG/unpack.txt" || die "boot image header is not v3"
	cmp -s "$PKG/unpack/kernel" "$UBIN" || die "kernel (U-Boot) round-trip mismatch"
	cmp -s "$PKG/unpack/ramdisk" "$PKG/payload.itb" || die "ramdisk (FIT) round-trip mismatch"

	cat > "$PKG/DO-NOT-FLASH.txt" <<-EOF
	UNSAFE / UNREVIEWED host-side packaging output from denial-berlna.
	$IMG_NAME ($VARIANT) = U-Boot (kernel slot) + FIT payload (ramdisk slot).
	Never flash it. Do not pass it to fastboot boot until it has been
	independently reviewed AND the owner has explicitly approved that single
	operation. Recovery prerequisites: docs/recovery-plan.md.
	EOF
	(cd "$PKG" && sha256sum "$IMG_NAME" payload.itb "$DTB_NAME-payload.dtb" > SHA256SUMS)
	if [[ -f "$FINAL_PKG/$IMG_NAME" ]] && ! cmp -s "$FINAL_PKG/$IMG_NAME" "$PKG/$IMG_NAME"; then
		old_sha=$(sha256sum "$FINAL_PKG/$IMG_NAME" | cut -d' ' -f1)
		kept=0
		while IFS= read -r -d '' f; do
			[[ "$(sha256sum "$f" | cut -d' ' -f1)" == "$old_sha" ]] && { kept=1; break; }
		done < <(find "$OUT_DIR" -path "$OUT_DIR/preserved-*" -type f -name '*.img' -print0 2>/dev/null)
		if ((kept == 0)); then
			rm -rf "$PKG"
			die "$FINAL_PKG/$IMG_NAME ($old_sha) differs from the new image and has no preserved copy under $OUT_DIR/preserved-*/; copy it there first"
		fi
	fi
	rm -rf "$FINAL_PKG"
	mv "$PKG" "$FINAL_PKG"
	PKG="$FINAL_PKG"
	log "packaged (UNSAFE, inspection only):"; (cd "$PKG" && ls -l ./*.img ./*.itb && cat SHA256SUMS) >&2
	;;
esac
