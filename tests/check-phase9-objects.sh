#!/usr/bin/env bash
# Compile selected objects only, without generating a bootable kernel.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
need git clang ld.lld make
pin=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
cfg=$OUT_DIR/phase8-runs/20261217T012611Z-1e6f22d1e95c-thermal-glink-gpu/config-phase8
echo "252fd684ed11f0844b00b22ae08f99522e79d1d5646c543bf82b038160eff482  $cfg" | sha256sum -c --quiet -
w=$(mktemp -d "$OUT_DIR/p9-objects.XXXXXXXX")
trap 'rm -rf "$w"' EXIT
cd "$w"
cc -Wall -Wextra -Werror "$REPO_ROOT/tests/phase9-discovery.c" -o policy-test
./policy-test
git -C "$KERNEL_SRC" archive "$pin" | tar -x
patch -s -p1 --fuzz=0 <"$REPO_ROOT/kernel/phase9/discovery.patch"
cp "$REPO_ROOT/kernel/phase9/discovery.h" drivers/ufs/core/
cp "$cfg" .config
drivers=(SCSI_UFSHCD SCSI_UFSHCD_PLATFORM SCSI_UFS_QCOM PHY_QCOM_QMP_UFS)
exclude=(SCSI_UFS_BSG SCSI_UFS_CRYPTO RPMB BLK_DEV_BSG CHR_DEV_SG DEVMEM KEXEC KEXEC_FILE)
for symbol in "${drivers[@]}"; do scripts/config -e "$symbol"; done
for symbol in "${exclude[@]}"; do scripts/config -d "$symbol"; done
export ARCH=arm64 LLVM=1
make -s olddefconfig
for symbol in "${drivers[@]}" EXT4_FS BLK_DEV_SD EFI_PARTITION; do
    grep -qx "CONFIG_$symbol=y" .config || die "missing $symbol"
done
for symbol in "${exclude[@]}"; do
    if grep -Eq "^CONFIG_$symbol=[ym]" .config; then die "unexpected $symbol"; fi
done
make -s -j8 drivers/ufs/ drivers/phy/qualcomm/phy-qcom-qmp-ufs.o drivers/scsi/sd.o
for obj in drivers/ufs/{core/ufshcd,host/ufshcd-pltfrm,host/ufs-qcom} \
           drivers/phy/qualcomm/phy-qcom-qmp-ufs drivers/scsi/sd; do
    [[ -s $obj.o ]] || die "missing $obj.o"
done
echo 'PASS ARM64 UFS host, platform, core, PHY and SCSI disk objects only'
