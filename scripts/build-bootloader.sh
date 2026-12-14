#!/usr/bin/env bash
# Build U-Boot for chainloading through Motorola ABL on berlna, plus an
# emulation variant (qemu_arm64) that runs the same payload-locating logic
# under QEMU. Host-only. Never touches a device.
#
# Usage: scripts/build-bootloader.sh [berlna|qemu|all]   (default: all)
#
# Needs the kernel DTB from scripts/build-kernel.sh: it is embedded as U-Boot's
# control devicetree so U-Boot and Linux see identical /reserved-memory.
#
# Env: SRC_DIR, OUT_DIR, JOBS
source "$(dirname "$0")/lib.sh"
assert_no_device_ops
need make gcc aarch64-linux-gnu-gcc python3 git bison flex sha256sum cmp

JOBS="${JOBS:-$(nproc)}"
UB_SRC="$SRC_DIR/u-boot"
ART="$OUT_DIR/artifacts"
LOGS="$OUT_DIR/logs"
mkdir -p "$ART" "$LOGS"
targets=("${1:-all}")
[[ "${targets[0]}" == all ]] && targets=(berlna berlna-diag qemu)

# U-Boot's default-env step pipes through `xxd -i`; use our shim if absent.
command -v xxd >/dev/null || export PATH="$PATH:$REPO_ROOT/scripts/host-shims"

[[ -d "$UB_SRC/.git" ]] || die "U-Boot source missing: run scripts/fetch-sources.sh u-boot"
want_sha=$(lock_get u-boot sha)
have_sha=$(git -C "$UB_SRC" rev-parse HEAD)
[[ "$want_sha" == "$have_sha" ]] || die "U-Boot tree at $have_sha, lock wants $want_sha"

DTB="$ART/$DTB_NAME.dtb"
[[ -f "$DTB" ]] || die "missing $DTB: run scripts/build-kernel.sh first"

# --- 1. Clean tree + repository patches -------------------------------------
log "resetting U-Boot tree to $have_sha and applying bootloader/patches"
git -C "$UB_SRC" reset -q --hard "$have_sha"
git -C "$UB_SRC" clean -qfdx
shopt -s nullglob
for p in "$REPO_ROOT"/bootloader/patches/*.patch; do
	log "  patch $(basename "$p")"
	git -C "$UB_SRC" apply --check "$p" || die "patch does not apply: $p"
	git -C "$UB_SRC" apply "$p"
done
# Repo-owned helpers (host-tested; copied into the U-Boot tree like the env).
cp "$REPO_ROOT/bootloader/include/berlna_fb.h" "$UB_SRC/arch/arm/mach-snapdragon/berlna_fb.h"
cp "$REPO_ROOT/bootloader/include/berlna_diag.h" "$UB_SRC/include/berlna_diag.h"
# Phase 5G: the load-address allocator shared by the berlna board and the QEMU harness.
cp "$REPO_ROOT/bootloader/include/berlna_lmb.h" "$UB_SRC/include/berlna_lmb.h"
# No SCM suffix in the version string, so the build is reproducible.
: > "$UB_SRC/.scmversion"

diag_patches_applied=0
apply_diag_patches() {
	shopt -s nullglob
	local p
	for p in "$REPO_ROOT"/bootloader/patches/diag/*.patch; do
		log "  diag patch $(basename "$p")"
		git -C "$UB_SRC" apply --check "$p" || die "diag patch does not apply: $p"
		git -C "$UB_SRC" apply "$p"
	done
	for p in "$REPO_ROOT"/bootloader/patches/diag/*.patch; do
		git -C "$UB_SRC" apply --reverse --check "$p" \
			|| die "diag patch did not apply cleanly: $p"
	done
	diag_patches_applied=1
}
revert_diag_patches() {
	shopt -s nullglob
	local p
	for p in $(printf '%s\n' "$REPO_ROOT"/bootloader/patches/diag/*.patch | sort -r); do
		log "  revert diag patch $(basename "$p")"
		git -C "$UB_SRC" apply -R "$p" || die "diag patch does not revert: $p"
	done
	diag_patches_applied=0
	for p in "$REPO_ROOT"/bootloader/patches/diag/*.patch; do
		git -C "$UB_SRC" apply --check "$p" \
			|| die "diag patches left changes behind: $p"
	done
}
cleanup_diag_patches() {
	if [[ "${diag_patches_applied:-0}" == 1 ]]; then
		revert_diag_patches || true
	fi
}
trap cleanup_diag_patches EXIT

UMAKE=(make -C "$UB_SRC" CROSS_COMPILE=aarch64-linux-gnu- -j"$JOBS")

# check_fragment <fragment> <.config> <logfile>: every line must have survived.
check_fragment() {
	local frag=$1 cfg=$2 out=$3 bad=0 line opt
	while IFS= read -r line; do
		[[ "$line" =~ ^CONFIG_ ]] || [[ "$line" =~ ^#\ CONFIG_.*\ is\ not\ set ]] || continue
		grep -qxF "$line" "$cfg" && continue
		opt=$(sed -E 's/^# //; s/[= ].*//' <<<"$line")
		# "is not set" is also satisfied when the symbol is hidden by a disabled parent.
		if [[ "$line" == "# "* ]] && ! grep -qE "^$opt=" "$cfg"; then continue; fi
		echo "  fragment: $line   →   .config: $(grep -E "(^|# )$opt[= ]" "$cfg" || echo '<absent>')"
		bad=1
	done < "$frag" > "$out"
	((bad == 0)) || { cat "$out"; die "U-Boot config fragment $frag not fully applied"; }
}

# build_variant <name> <defconfig> <fragment> <envfile> [EXT_DTB] [EXTRA_FRAGMENT]
build_variant() {
	local name=$1 defconfig=$2 frag=$3 envfile=$4 ext_dtb=${5:-} extra_frag=${6:-}
	local O="$OUT_DIR/uboot-$name" envname="denial-berlna-$name.env"
	local frags=("$frag")
	[[ -n "$extra_frag" ]] && frags+=("$extra_frag")
	rm -rf "$O"; mkdir -p "$O"
	cp "$envfile" "$UB_SRC/board/qualcomm/$envname"

	log "[$name] configuring: $defconfig + $(basename "$frag")${extra_frag:+ + $(basename "$extra_frag")}"
	(
		trap 'status=$?; if ((status)); then tail -40 "$LOGS/uboot-$name-config.log" >&3; fi' EXIT
		"${UMAKE[@]}" O="$O" "$defconfig"
		"$UB_SRC/scripts/kconfig/merge_config.sh" -m -O "$O" "$O/.config" "${frags[@]}"
		# Point the default environment at this variant's env file.
		sed -i "s|^CONFIG_ENV_DEFAULT_ENV_TEXT_FILE=.*|CONFIG_ENV_DEFAULT_ENV_TEXT_FILE=\"board/qualcomm/$envname\"|" "$O/.config"
		"${UMAKE[@]}" O="$O" olddefconfig
	) 3>&2 > "$LOGS/uboot-$name-config.log" 2>&1

	{
		cat "$frag"
		if [[ -n "$extra_frag" ]]; then
			cat "$extra_frag"
		fi
	} | grep -v '^CONFIG_ENV_DEFAULT_ENV_TEXT_FILE=' > "$O/fragment.check"
	check_fragment "$O/fragment.check" "$O/.config" "$LOGS/uboot-$name-config-mismatch.txt"

	log "[$name] building (log: $LOGS/uboot-$name-build.log)"
	local extra=()
	[[ -n "$ext_dtb" ]] && extra=(EXT_DTB="$ext_dtb")
	"${UMAKE[@]}" O="$O" "${extra[@]}" > "$LOGS/uboot-$name-build.log" 2>&1 \
		|| { tail -40 "$LOGS/uboot-$name-build.log"; die "[$name] build failed"; }
	grep -iE '(^|[^a-z])(warning|error):' "$LOGS/uboot-$name-build.log" > "$LOGS/uboot-$name-build-warnings.txt" || true
}

artifacts=()
finish_berlna_variant() {
	local name=$1
	local O="$OUT_DIR/uboot-$name"
	local nodtb total dtbsz off
	# u-boot.bin = u-boot-nodtb.bin + (padding) + control DTB. The control DTB
	# must be byte-identical to the kernel DTB we validated.
	nodtb=$(stat -c %s "$O/u-boot-nodtb.bin")
	total=$(stat -c %s "$O/u-boot.bin")
	dtbsz=$(stat -c %s "$DTB")
	off=$((total - dtbsz))
	((off >= nodtb && off - nodtb < 8)) || die "[$name] unexpected u-boot.bin layout (nodtb=$nodtb total=$total dtb=$dtbsz)"
	tail -c "$dtbsz" "$O/u-boot.bin" > "$O/control-check.dtb"
	cmp -s "$O/control-check.dtb" "$DTB" || die "[$name] embedded control DTB differs from $DTB"
	# ABL loads it as a Linux arm64 Image: header magic "ARM\x64" at 0x38.
	[[ "$(dd if="$O/u-boot.bin" bs=1 skip=56 count=4 status=none | od -An -tx1 | tr -d ' ')" == 41524d64 ]] \
		|| die "[$name] u-boot.bin lacks the arm64 Image header (LINUX_KERNEL_IMAGE_HEADER)"
	cp "$O/u-boot.bin" "$ART/u-boot-$name.bin"
	cp "$O/.config" "$ART/config-u-boot-$name"
	artifacts+=("u-boot-$name.bin" "config-u-boot-$name")
}

for t in "${targets[@]}"; do
	case "$t" in
	berlna)
		build_variant berlna qcom_defconfig "$REPO_ROOT/bootloader/configs/berlna.config" \
			"$REPO_ROOT/bootloader/configs/denial-berlna.env" "$DTB"
		finish_berlna_variant berlna
		;;
	berlna-diag)
		apply_diag_patches
		build_variant berlna-diag qcom_defconfig "$REPO_ROOT/bootloader/configs/berlna.config" \
			"$REPO_ROOT/bootloader/configs/denial-berlna-diag.env" "$DTB" \
			"$REPO_ROOT/bootloader/configs/berlna-diag.config"
		revert_diag_patches
		finish_berlna_variant berlna-diag
		;;
	qemu)
		# Emulation variant: same patches, same berlna_boot script; generic
		# QEMU hardware; failure path powers off instead of starting USB ACM.
		# Emulation-only harness patches go on top here, after any berlna
		# build, so they can never end up in the berlna image.
		for p in "$REPO_ROOT"/bootloader/patches/emulation/*.patch; do
			log "  emulation patch $(basename "$p")"
			git -C "$UB_SRC" apply --check "$p" || die "patch does not apply: $p"
			git -C "$UB_SRC" apply "$p"
		done
		awk '
			/^berlna_fail=/ { print "berlna_fail=echo BERLNA-UBOOT: ERROR chainload failed; poweroff"; skip=1; next }
			skip && /^[ \t]/ { next }
			{ skip=0; print }
		' "$REPO_ROOT/bootloader/configs/denial-berlna.env" > "$OUT_DIR/denial-berlna-qemu.env"
		# No fixed load addresses: emulation patch 0002 makes qemu-arm's
		# board_late_init() allocate them with the same <berlna_lmb.h> code and
		# real lib/lmb.c as the Snapdragon board (Phase 5G).
		if grep -qE '^(loadaddr|kernel_addr_r|fdt_addr_r|ramdisk_addr_r)=' "$OUT_DIR/denial-berlna-qemu.env"; then
			die "QEMU env must not set load addresses; board_late_init allocates them"
		fi
		build_variant qemu qemu_arm64_defconfig "$REPO_ROOT/bootloader/configs/qemu-chainload-test.config" \
			"$OUT_DIR/denial-berlna-qemu.env"
		cp "$OUT_DIR/uboot-qemu/u-boot.bin" "$ART/u-boot-qemu-chainload-test.bin"
		artifacts+=(u-boot-qemu-chainload-test.bin)
		;;
	*) die "unknown target $t" ;;
	esac
done

# --- Provenance ----------------------------------------------------------------
{
	echo "u_boot_tree=$(lock_get u-boot url)"
	echo "u_boot_ref=$(lock_get u-boot ref)"
	echo "u_boot_sha=$have_sha"
	echo "patches=$(cd "$REPO_ROOT/bootloader/patches" && sha256sum *.patch | sha256sum | cut -d' ' -f1)"
	echo "repo_sha=$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || echo unknown)$(git -C "$REPO_ROOT" diff --quiet 2>/dev/null || echo -dirty)"
	version=$(aarch64-linux-gnu-gcc --version)
	printf 'cross_gcc=%s\n' "${version%%$'\n'*}"
	echo "control_dtb=$DTB_NAME.dtb sha256=$(sha256sum "$DTB" | cut -d' ' -f1)"
	echo "berlna_fb_header=$(sha256sum "$REPO_ROOT/bootloader/include/berlna_fb.h" | cut -d' ' -f1)"
	echo "berlna_diag_header=$(sha256sum "$REPO_ROOT/bootloader/include/berlna_diag.h" | cut -d' ' -f1)"
	echo "berlna_lmb_header=$(sha256sum "$REPO_ROOT/bootloader/include/berlna_lmb.h" | cut -d' ' -f1)"
	if compgen -G "$REPO_ROOT/bootloader/patches/diag/*.patch" >/dev/null; then
		echo "diag_patches=$(cd "$REPO_ROOT/bootloader/patches/diag" && sha256sum *.patch | sha256sum | cut -d' ' -f1)"
	fi
	echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
	if [[ -f "$OUT_DIR/uboot-berlna/u-boot.bin" ]]; then
		version=$(strings "$OUT_DIR/uboot-berlna/u-boot.bin" | awk '/^U-Boot 20/ && !found {print; found=1}')
		printf 'u_boot_version=%s\n' "$version"
	fi
} > "$ART/build-info-uboot.txt"

(cd "$ART" && sha256sum "${artifacts[@]}" > SHA256SUMS.uboot)
log "artifacts:"; (cd "$ART" && cat SHA256SUMS.uboot) >&2
log "build warnings: $(cat "$LOGS"/uboot-*-build-warnings.txt 2>/dev/null | wc -l)"
