#!/usr/bin/env bash
# Build the berlna stage-1 kernel (Image, Image.gz) and DTB from pinned Linux Perpetua.
# Host-only. Never touches a device.
#
# Env: SRC_DIR, OUT_DIR, JOBS, DTSCHEMA_VENV (path to a venv with dtschema; optional)
source "$(dirname "$0")/lib.sh"
assert_no_device_ops
need make clang ld.lld bc flex bison perl git sha256sum

JOBS="${JOBS:-$(nproc)}"
KO="$OUT_DIR/kbuild"
ART="$OUT_DIR/artifacts"
LOGS="$OUT_DIR/logs"
mkdir -p "$KO" "$ART" "$LOGS"

[[ -d "$KERNEL_SRC/.git" ]] || die "kernel source missing: run scripts/fetch-sources.sh"
want_sha=$(lock_get linux-perpetua sha)
have_sha=$(git -C "$KERNEL_SRC" rev-parse HEAD)
[[ "$want_sha" == "$have_sha" ]] || die "kernel tree at $have_sha, lock wants $want_sha"

# --- 1. Apply repository patches + DTS onto a clean tree -------------------
log "resetting kernel tree to $have_sha and applying patches"
git -C "$KERNEL_SRC" reset -q --hard "$have_sha"
git -C "$KERNEL_SRC" clean -qfd -- arch/arm64/boot/dts/qcom include/linux/berlna_diag.h include/linux/berlna_fb.h \
	include/linux/berlna_breadcrumb.h arch/arm64/kernel/berlna_breadcrumb.c
shopt -s nullglob
for p in "$REPO_ROOT"/kernel/patches/*.patch; do
	log "  patch $(basename "$p")"
	git -C "$KERNEL_SRC" apply --check "$p" || die "patch does not apply: $p"
	git -C "$KERNEL_SRC" apply "$p"
done
cp "$REPO_ROOT/device/berlna/$DTB_NAME.dts" "$KERNEL_SRC/arch/arm64/boot/dts/qcom/"
# Phase 5H: the six-band code table and range helpers shared with U-Boot,
# used by the breadcrumb patch (kernel/patches/0003-*).
cp "$REPO_ROOT/bootloader/include/berlna_diag.h" "$REPO_ROOT/bootloader/include/berlna_fb.h" \
	"$KERNEL_SRC/include/linux/"
grep -q "$DTB_NAME.dtb" "$KERNEL_SRC/arch/arm64/boot/dts/qcom/Makefile" \
	|| die "DTB not registered in dts Makefile (kernel/patches missing?)"

MAKE=(make -C "$KERNEL_SRC" O="$KO" ARCH=arm64 LLVM=1 -j"$JOBS")

# --- 2. Configure ------------------------------------------------------------
log "configuring: defconfig + mobile.config + qcom.config + berlna-stage1.config"
(
	trap 'status=$?; if ((status)); then tail -40 "$LOGS/kernel-config.log" >&3; fi' EXIT
	"${MAKE[@]}" defconfig
	"$KERNEL_SRC/scripts/kconfig/merge_config.sh" -m -O "$KO" "$KO/.config" \
		"$KERNEL_SRC/arch/arm64/configs/mobile.config" \
		"$KERNEL_SRC/arch/arm64/configs/qcom.config" \
		"$REPO_ROOT/kernel/configs/berlna-stage1.config"
	"${MAKE[@]}" olddefconfig
) 3>&2 > "$LOGS/kernel-config.log" 2>&1

# Every option in our fragment must have survived olddefconfig.
bad=0
while IFS= read -r line; do
	[[ "$line" =~ ^CONFIG_ ]] || [[ "$line" =~ ^#\ CONFIG_.*\ is\ not\ set ]] || continue
	if ! grep -qxF "$line" "$KO/.config"; then
		opt=$(sed -E 's/^# //; s/[= ].*//' <<<"$line")
		# "is not set" is also satisfied when the symbol is hidden by a disabled parent.
		if [[ "$line" == "# "* ]] && ! grep -qE "^$opt=" "$KO/.config"; then continue; fi
		echo "  fragment: $line   →   .config: $(grep -E "(^|# )$opt[= ]" "$KO/.config" || echo '<absent>')"
		bad=1
	fi
done < "$REPO_ROOT/kernel/configs/berlna-stage1.config" > "$LOGS/kernel-config-mismatch.txt"
if ((bad)); then
	cat "$LOGS/kernel-config-mismatch.txt"
	die "kernel config fragment not fully applied (see above)"
fi
"$REPO_ROOT/tests/check-kernel-storage.sh" "$KO/.config"
cp "$KO/.config" "$ART/config-berlna-stage1"

# --- 3. Build ----------------------------------------------------------------
log "building Image, Image.gz and qcom/$DTB_NAME.dtb with $JOBS jobs (log: $LOGS/kernel-build.log)"
"${MAKE[@]}" Image Image.gz "qcom/$DTB_NAME.dtb" > "$LOGS/kernel-build.log" 2>&1 \
	|| { tail -60 "$LOGS/kernel-build.log"; die "kernel build failed"; }
grep -iE '(^|[^a-z])(warning|error):' "$LOGS/kernel-build.log" > "$LOGS/kernel-build-warnings.txt" || true

cp "$KO/arch/arm64/boot/Image" "$KO/arch/arm64/boot/Image.gz" "$ART/"
cp "$KO/arch/arm64/boot/dts/qcom/$DTB_NAME.dtb" "$ART/"

# --- 4. Record provenance ----------------------------------------------------
{
	echo "kernel_tree=$(lock_get linux-perpetua url)"
	echo "kernel_sha=$have_sha"
	echo "kernel_release=$(cat "$KO/include/config/kernel.release")"
	echo "repo_sha=$(git -C "$REPO_ROOT" rev-parse HEAD 2>/dev/null || echo unknown)$(git -C "$REPO_ROOT" diff --quiet 2>/dev/null || echo -dirty)"
	version=$(clang --version)
	printf 'clang=%s\n' "${version%%$'\n'*}"
	version=$(ld.lld --version)
	printf 'lld=%s\n' "${version%%$'\n'*}"
	echo "SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH"
	echo "config_sha256=$(sha256sum "$KO/.config" | cut -d' ' -f1)"
} > "$ART/build-info-kernel.txt"

(cd "$ART" && sha256sum Image Image.gz "$DTB_NAME.dtb" config-berlna-stage1 > SHA256SUMS.kernel)
log "artifacts:"; (cd "$ART" && ls -l Image Image.gz "$DTB_NAME.dtb" && cat SHA256SUMS.kernel) >&2
log "build warnings: $(wc -l < "$LOGS/kernel-build-warnings.txt") (see $LOGS/kernel-build-warnings.txt)"
