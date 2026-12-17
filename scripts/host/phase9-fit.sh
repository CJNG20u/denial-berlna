#!/usr/bin/env bash
# Host review only. No Android wrapper, no device or permanent installer.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
build=$(realpath -e "${1:?discovery build}")
inputs=$(realpath -e "${2:?discovery inputs}")
(cd "$build" && sha256sum -c --quiet SHA256SUMS)
(cd "$inputs" && sha256sum -c --quiet SHA256SUMS)
cd "$REPO_ROOT"
tests/check-phase9-rescue.sh
declare -A part
while read -r key file hash; do
    case $key in
        uboot|ubootcf|control|ablfdt)
            echo "$hash  $OUT_DIR/$file" | sha256sum -c --quiet -
            part[$key]=$OUT_DIR/$file ;;
    esac
done <kernel/phase8/p8-g2.inputs
template=$OUT_DIR/milestone-boot17/package/payload.its
echo "52c1e97eb36409f159345688e48cd7cc383f7dffa3aac37398e1dc70cb084e31  $template" | sha256sum -c --quiet -
w=$(mktemp -d "$OUT_DIR/p9-fit.XXXXXXXX")
echo "$w"
cd "$w"
cp "$inputs"/{payload.dtb,ramdisk.cpio.gz,cmdline,ufs.dtb} .
cp "$build/UNREVIEWED-Image" Image
[[ $(fdtget -ts payload.dtb /chosen bootargs) == "$(cat cmdline)" ]]
[[ $(cat cmdline) == *' berlna.discovery=1' && $(cat cmdline) != *berlna.rootfs* ]]
cp ufs.dtb check.dtb
fdtput -ts check.dtb /chosen bootargs "$(cat cmdline)"
cmp check.dtb payload.dtb
gzip -9nc Image >kernel.gz
gzip -dc kernel.gz | cmp - Image
sed -e 's/berlna phase 8 P8-1/berlna phase 9 discovery/' \
    -e 's/initramfs-berlna-phase8/initramfs-berlna-phase9/' "$template" >payload.its
"$OUT_DIR/uboot-berlna-diag/tools/mkimage" -f payload.its payload.itb >mkimage.log
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" \
    --abl-fdt "${part[ablfdt]}" --control-dtb "${part[control]}" \
    --payload-dtb payload.dtb --uboot "${part[uboot]}" --kernel Image \
    --fit payload.itb --initramfs ramdisk.cpio.gz --uboot-config "${part[ubootcf]}" \
    --runtime-reloc-guard >contract.log 2>&1 || { tail -12 contract.log; exit 1; }
grep -E '^(PASS|GUARDED|FAIL)' contract.log | tail -5
sha256sum Image ufs.dtb cmdline payload.dtb ramdisk.cpio.gz kernel.gz payload.itb >SHA256SUMS
cat SHA256SUMS
