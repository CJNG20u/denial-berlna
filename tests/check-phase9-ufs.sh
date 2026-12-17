#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == 0c4e7e76fc3d54fdea38b6994f89443a24aa73b8 ]]
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
compile() {
    cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
        -I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna \
        -I kernel/phase6d -I kernel/phase6e -I kernel/phase6f -I kernel/phase8 "$1" |
        dtc -q -I dts -O dtb -o "$w/$2"
}
compile kernel/phase8/display-touch-thermal-glink-gpu.dts g2
echo "e336d9e41bd08a2715ab74f136add7ff49340ef99e9d1debbbeba2812181a17c  $w/g2" | sha256sum -c -
compile kernel/phase9/ufs-host-test.dts ufs
hc=/soc@0/ufshc@1d84000
phy=/soc@0/phy@1d87000
for node in "$hc" "$phy"; do
    [[ $(fdtget "$w/g2" "$node" status) == disabled ]]
    [[ $(fdtget "$w/ufs" "$node" status) == okay ]]
done
dtc -q -I dtb -O dts "$w/ufs" >"$w/tree"
# Resolve the provider by regulator name, independent of phandle numbering.
rail() {
    local value
    value=$(awk -v name="\"$3\";" '$1=="regulator-name" {match_name=$3==name}
        match_name && $1=="phandle" {print $3; match_name=0}' "$w/tree")
    [[ $value == "$(printf '<0x%02x>;' "$(fdtget -tu "$w/ufs" "$1" "$2-supply")")" ]]
}
rail "$hc" vcc vreg_l7b_2p952
rail "$hc" vccq vreg_l9b_1p2
rail "$phy" vdda-phy vreg_l10c_0p88
rail "$phy" vdda-pll vreg_l6b_1p2
[[ $(fdtget -tu "$w/ufs" "$hc" reset-gpios) == "$(fdtget -tu "$w/ufs" /soc@0/pinctrl@f100000 phandle) 175 1" ]]
if [[ $# == 1 ]]; then
    [[ ! -e $1 ]] || die "output exists"
    cp "$w/ufs" "$1"
fi
echo "PASS isolated UFS host/PHY, four supplies and reset"
