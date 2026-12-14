#!/usr/bin/env bash
# Assert safety-relevant properties of the compiled berlna stage-1 DTB.
# Usage: tests/check-dtb.sh path/to/sm7325-motorola-berlna.dtb
set -euo pipefail
DTB=${1:?dtb path}
source "$(dirname "$0")/../scripts/lib.sh"
need dtc fdtget python3
HERE=$(cd "$(dirname "$0")" && pwd)
INFO=$(mktemp); trap 'rm -f "$INFO"' EXIT
dtc -I dtb -O dts -q "$DTB" | python3 -I "$HERE/dtbinfo.py" > "$INFO"

fail=0
ok()   { echo "PASS  $*"; }
bad()  { echo "FAIL  $*"; fail=1; }
prop() { awk -F'\t' -v p="$1" -v k="$2" '$1==p && $2==k {print $3}' "$INFO"; }
# node path by unit-address suffix, e.g. "ufshc@1d84000"
node() { awk -F'\t' -v n="$1" '$2=="__node__" && $1 ~ ("/" n "$") {print $1; exit}' "$INFO"; }

expect_prop() { # path prop expected
	local v; v=$(prop "$1" "$2")
	[[ "$v" == "$3" ]] && ok "$1 $2 = $3" || bad "$1 $2 = '$v' (expected $3)"
}
expect_status() { # node-suffix expected(okay|disabled)
	local p v; p=$(node "$1")
	[[ -n "$p" ]] || { bad "node $1 not found"; return; }
	v=$(prop "$p" status); v=${v//\"/}
	[[ -z "$v" ]] && v=okay
	[[ "$v" == "$2" ]] && ok "$1 status=$v" || bad "$1 status=$v (expected $2)"
}

expect_prop / model '"Motorola Edge (2021)"'
# Compare the complete DT string list, including order and both NUL terminators.
compatible=$(fdtget -t bx "$DTB" / compatible)
if python3 -I -c '
import sys
value = bytes(int(byte, 16) for byte in sys.argv[1].split())
sys.exit(value != b"motorola,berlna\0qcom,sm7325\0")
' "$compatible"; then
	ok "/ compatible = motorola,berlna, qcom,sm7325"
else
	bad "/ compatible must contain exactly motorola,berlna followed by qcom,sm7325"
fi

# Hardware that must stay OFF in stage 1
for n in ufshc@1d84000 gpu@3d00000 remoteproc@4080000 remoteproc@3700000 \
         remoteproc@8a00000 remoteproc@a300000 wifi@17a10040 display-subsystem@ae00000 \
         phy@88e8000 rmtfs@9c900000; do
	expect_status "$n" disabled
done
# Phase 3 audit: unverified display handoff and persistent-state paths stay OFF
for n in framebuffer@e1000000 efuse@784000 reboot-mode clock-controller@3300000; do
	expect_status "$n" disabled
done
# The APSS watchdog is firmware-owned on this platform (kodiak.dtsi); Linux must not drive it.
expect_status watchdog@17c10000 reserved

# Hardware that must be ON
expect_status usb@a600000 okay
expect_status phy@88e3000 okay
expect_prop "$(node usb@a600000)" dr_mode '"peripheral"'
expect_prop "$(node usb@a600000)" maximum-speed '"high-speed"'

# Reserved memory taken from downstream berlna sources
for r in cdsp-secure-heap@81800000 cvp@86200000 camera@8ad00000 ipa-gsi@8b710000 \
         mmi-debug@adf90000 ramoops@ae000000 removed@c0000000 splash@e1000000; do
	p=$(node "$r"); [[ -n "$p" ]] && ok "reserved $r" || bad "reserved $r missing"
done

# ramoops must match the stock berlna DT (yupik-moto-extra-overlay.dtsi):
# record 0x3f800 rounds down to 0x20000 in the kernel, giving two 0x20000 dmesg
# zones plus 0x40000 console and 0x40000 pmsg; ECC/mem-type stay off/default.
rr=$(node ramoops@ae000000)
if [[ -n "$rr" ]]; then
	[[ "$(fdtget -t s "$DTB" "$rr" compatible 2>/dev/null)" == "ramoops" ]] \
		&& ok "ramoops compatible" || bad "ramoops compatible"
	[[ "$(fdtget -t x "$DTB" "$rr" reg 2>/dev/null)" == "0 ae000000 0 c0000" ]] \
		&& ok "ramoops reg = 0xae000000+0xc0000" || bad "ramoops reg mismatch"
	grep -qxF no-map <<<"$(fdtget -p "$DTB" "$rr")" \
		&& ok "ramoops no-map" || bad "ramoops must be no-map"
	for pair in console-size:40000 pmsg-size:40000 record-size:3f800; do
		k=${pair%%:*}; want=${pair#*:}
		got=$(fdtget -t x "$DTB" "$rr" "$k" 2>/dev/null || true)
		[[ "$got" == "$want" ]] && ok "ramoops $k = 0x$want" \
			|| bad "ramoops $k = '$got' (expected 0x$want)"
	done
	rr_props=$(fdtget -p "$DTB" "$rr")
	for k in ecc-size mem-type flags max-reason ftrace-size; do
		if grep -qxF "$k" <<<"$rr_props"; then
			bad "ramoops must not set $k"
		else
			ok "ramoops $k unset"
		fi
	done
fi

# Regulators: exactly three, each pinned (min == max) to the downstream boot voltage
declare -A WANT=([vreg_l2b_3p07]=3072000 [vreg_l1c_1p8]=1800000 [vreg_l10c_0p88]=880000)
reg_list=$(awk -F'\t' '$2=="regulator-name" {gsub(/"/,"",$3); print $1"\t"$3}' "$INFO")
regs=()
[[ -z "$reg_list" ]] || mapfile -t regs <<<"$reg_list"
declare -A seen=()
[[ ${#regs[@]} -eq 3 ]] && ok "regulator count = 3" || bad "regulator count = ${#regs[@]} (expected 3)"
for r in "${regs[@]}"; do
	p=${r%%$'\t'*}; n=${r##*$'\t'}
	mn=$(fdtget -t u "$DTB" "$p" regulator-min-microvolt)
	mx=$(fdtget -t u "$DTB" "$p" regulator-max-microvolt)
	if [[ -n "$n" && -n "${WANT[$n]:-}" && -z "${seen[$n]:-}" && $mn == "${WANT[$n]}" && $mx == "${WANT[$n]}" ]]; then
		seen[$n]=1
		ok "$n pinned at $mn uV"
	else
		bad "$n min=$mn max=$mx (expected ${WANT[${n:-unknown}]:-<unknown regulator>})"
	fi
	properties=$(fdtget -p "$DTB" "$p")
	grep -qxF regulator-always-on <<<"$properties" && bad "$n must not be always-on"
done

# Keep the three rails on their verified PMIC IDs and bound to the HS PHY.
expect_prop /soc@0/rsc@18200000/regulators-0 compatible '"qcom,pm7325-rpmh-regulators"'
expect_prop /soc@0/rsc@18200000/regulators-0 qcom,pmic-id '"b"'
expect_prop /soc@0/rsc@18200000/regulators-1 compatible '"qcom,pm8350c-rpmh-regulators"'
expect_prop /soc@0/rsc@18200000/regulators-1 qcom,pmic-id '"c"'
hsphy=$(node phy@88e3000)
for pair in vdda33:/soc@0/rsc@18200000/regulators-0/ldo2 vdda18:/soc@0/rsc@18200000/regulators-1/ldo1 vdda-pll:/soc@0/rsc@18200000/regulators-1/ldo10; do
	supply=${pair%%:*}
	rail=${pair#*:}
	want=$(fdtget -t u "$DTB" "$rail" phandle)
	got=$(fdtget -t u "$DTB" "$hsphy" "$supply-supply")
	if [[ "$want" =~ ^[1-9][0-9]*$ && "$got" == "$want" ]]; then
		ok "$supply-supply points to $rail"
	else
		bad "$supply-supply must point to $rail"
	fi
done

# Phase 5H: firmware-owned TLMM pins and GCC clocks must never be touched.
# Motorola's pinctrl-yupik.c reserves GPIOs 32, 33, 48-51 and 56-59.
tlmm=$(node pinctrl@f100000)
got=$(fdtget -t u "$DTB" "$tlmm" gpio-reserved-ranges 2>/dev/null || true)
[[ "$got" == "32 2 48 4 56 4" ]] && ok "TLMM gpio-reserved-ranges = <32 2>, <48 4>, <56 4>" \
	|| bad "TLMM gpio-reserved-ranges = '$got' (expected 32 2 48 4 56 4)"
# GCC_{CFG_NOC_LPASS,MSS_*,QSPI_*,SEC_CTRL_CLK_SRC,WPSS_*} (qcom,gcc-sc7280.h),
# the list every mainline SM7325 Android phone protects; none is registered by
# Motorola's gcc-yupik.c.
gcc=$(node clock-controller@100000)
got=$(fdtget -t u "$DTB" "$gcc" protected-clocks 2>/dev/null | tr ' ' '\n' | sort -n | tr '\n' ' ')
want="166 167 168 169 171 172 173 174 175 180 181 182 184 "
[[ "$got" == "$want" ]] && ok "GCC protected-clocks = the 13 firmware-owned clocks" \
	|| bad "GCC protected-clocks = '$got' (expected $want)"

# Every downstream firmware carveout covered by an enabled reserved region
python3 -I "$HERE/check-reserved-memory.py" "$DTB" --quiet && ok "downstream carveouts covered" || bad "reserved-memory coverage"

exit $fail
