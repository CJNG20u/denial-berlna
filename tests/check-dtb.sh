#!/usr/bin/env bash
# Assert safety-relevant properties of the compiled berlna stage-1 DTB.
# Usage: tests/check-dtb.sh path/to/sm7325-motorola-berlna.dtb
set -euo pipefail
DTB=${1:?dtb path}
command -v dtc >/dev/null || { echo "dtc missing"; exit 2; }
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
expect_prop / compatible '"motorola,berlna", "qcom,sm7325"'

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

# Regulators: exactly three, each pinned (min == max) to the downstream boot voltage
declare -A WANT=([vreg_l2b_3p07]=3072000 [vreg_l1c_1p8]=1800000 [vreg_l10c_0p88]=880000)
mapfile -t regs < <(awk -F'\t' '$2=="regulator-name" {gsub(/"/,"",$3); print $1"\t"$3}' "$INFO")
[[ ${#regs[@]} -eq 3 ]] && ok "regulator count = 3" || bad "regulator count = ${#regs[@]} (expected 3)"
for r in "${regs[@]}"; do
	p=${r%%$'\t'*}; n=${r##*$'\t'}
	mn=$(prop "$p" regulator-min-microvolt); mx=$(prop "$p" regulator-max-microvolt)
	mn=$((${mn//[<> ]/})); mx=$((${mx//[<> ]/}))
	if [[ -n "${WANT[$n]:-}" && $mn -eq ${WANT[$n]} && $mx -eq ${WANT[$n]} ]]; then
		ok "$n pinned at $mn uV"
	else
		bad "$n min=$mn max=$mx (expected ${WANT[$n]:-<unknown regulator>})"
	fi
	[[ -z "$(prop "$p" regulator-always-on)" ]] || bad "$n must not be always-on"
done

# Every downstream firmware carveout covered by an enabled reserved region
python3 -I "$HERE/check-reserved-memory.py" "$DTB" --quiet && ok "downstream carveouts covered" || bad "reserved-memory coverage"

exit $fail
