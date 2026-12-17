#!/usr/bin/env bash
# Standalone host build. Produces review inputs only, never a boot image.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
export PATH="$TOOLS_PREFIX/usr/bin:$SRC_DIR/.venv/bin:$PATH"
export ARCH=arm64 LLVM=1 KBUILD_BUILD_USER=berlna KBUILD_BUILD_HOST=offline
export KBUILD_BUILD_TIMESTAMP='2026-12-17 00:00:00 UTC'
umask 077
cd "$REPO_ROOT"
base="$OUT_DIR/phase8-runs/20261217T012611Z-1e6f22d1e95c-thermal-glink-gpu"
echo "252fd684ed11f0844b00b22ae08f99522e79d1d5646c543bf82b038160eff482  $base/config-phase8" | sha256sum -c -
work=$(mktemp -d "$OUT_DIR/p9-discovery.XXXXXXXX")
echo "$work"
src=$work/src
obj=$work/obj
mkdir "$src" "$obj" "$work/gen"
pin=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
git -C "$KERNEL_SRC" archive "$pin" | tar -x -C "$src"
for p in kernel/patches/*.patch; do git -C "$src" apply "$REPO_ROOT/$p"; done
cp device/berlna/sm7325-motorola-berlna.dts "$src/arch/arm64/boot/dts/qcom/"
cp bootloader/include/berlna_{diag,fb}.h "$src/include/linux/"
for p in kernel/phase6{d/0001,e/0001,e1/0002}-*.patch kernel/phase8/{0006,0007,0009,0001,0002}-*.patch; do
    patch -s --batch --fuzz=0 -d "$src" -p1 <"$p"
done
cp kernel/phase8/berlna-adc-diag.h "$src/drivers/iio/adc/"
patch -s --batch --fuzz=0 -d "$src/drivers/iio/adc" -p1 <kernel/phase8/0004-berlna-gpio2-watch.patch
patch -s --batch --fuzz=0 -d "$src" -p1 <kernel/phase9/discovery.patch
cp kernel/phase9/discovery.h "$src/drivers/ufs/core/"
dtc -I dts -O dtb kernel/phase6c/fixture.dts -o "$work/gen/fixture.dtb"
python3 -I -B tests/test-phase6c.py "$OUT_DIR/firmware/effective/berlna-effective.dtb" \
    "$SRC_DIR/lineage-kernel-sm7325" "$KERNEL_SRC" "$work/gen" generate >"$work/panel.log"
echo "4cedf8a07bb41ffe318d8df773255fa652001f9ba5667f8ff33712ac9e2e5dca  $work/gen/commands.h" | sha256sum -c -
pd=$src/drivers/gpu/drm/panel
cp kernel/phase6d/{panel-motorola-berlna-tianma.c,tianma.h} "$work/gen/commands.h" "$pd/"
cat kernel/phase8/panel.Kconfig >>"$pd/Kconfig"
echo 'obj-$(CONFIG_DRM_PANEL_MOTOROLA_BERLNA_TIANMA) += panel-motorola-berlna-tianma.o' >>"$pd/Makefile"
cp "$base/config-phase8" "$obj/.config"
enable=(SCSI_UFSHCD SCSI_UFSHCD_PLATFORM SCSI_UFS_QCOM PHY_QCOM_QMP_UFS)
disable=(SCSI_UFS_BSG SCSI_UFS_CRYPTO RPMB BLK_DEV_BSG CHR_DEV_SG DEVMEM KEXEC KEXEC_FILE)
for s in "${enable[@]}"; do "$src/scripts/config" --file "$obj/.config" -e "$s"; done
for s in "${disable[@]}"; do "$src/scripts/config" --file "$obj/.config" -d "$s"; done
make -s -C "$src" O="$obj" olddefconfig
for s in "${enable[@]}" DRM_MSM SC_GPUCC_7280 QCOM_TSENS DRM_PANEL_MOTOROLA_BERLNA_TIANMA BLK_DEV_SD EFI_PARTITION; do
    grep -qx "CONFIG_$s=y" "$obj/.config" || die "missing $s"
done
for s in "${disable[@]}"; do
    if grep -Eq "^CONFIG_$s=[ym]" "$obj/.config"; then die "unexpected $s"; fi
done
"$src/scripts/diffconfig" "$base/config-phase8" "$obj/.config" >"$work/config.delta"
make -C "$src" O="$obj" -j"$(nproc)" Image >"$work/build.log" 2>&1 || { tail -20 "$work/build.log"; exit 1; }
cp "$obj/arch/arm64/boot/Image" "$work/UNREVIEWED-Image"
(cd "$work" && sha256sum UNREVIEWED-Image obj/.config >SHA256SUMS && cat SHA256SUMS)
