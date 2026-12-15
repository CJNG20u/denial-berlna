#!/usr/bin/env bash
# Mutate a verified build copy to demonstrate that board-specific guards fail.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need fdtput
original=${1:?path to compiled berlna DTB}
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
copy="$scratch/board.dtb"

reject() {
	local expected=$1
	if "$REPO_ROOT/tests/check-dtb.sh" "$copy" > "$scratch/check.log" 2>&1; then
		die "DTB unexpectedly accepted: $expected"
	fi
	grep -F "$expected" "$scratch/check.log" || die "DTB failed without the expected diagnostic: $expected"
}

cp "$original" "$copy"
# A preserved input is read-only. Only the private scratch copy may be mutated.
chmod u+w "$copy"
fdtput -t u "$copy" /soc@0/rsc@18200000/regulators-0/ldo2 regulator-min-microvolt 3180000
reject 'FAIL  vreg_l2b_3p07 min=3180000'
cp "$original" "$copy"
fdtput -t u "$copy" /soc@0/phy@88e3000 vdda33-supply 0
reject 'FAIL  vdda33-supply must point to'
cp "$original" "$copy"
fdtput -t s "$copy" /soc@0/ufshc@1d84000 status okay
reject 'FAIL  ufshc@1d84000 status=okay (expected disabled)'
cp "$original" "$copy"
fdtput -t u "$copy" /reserved-memory/ramoops@ae000000 record-size 0x20000
reject 'FAIL  ramoops record-size'
cp "$original" "$copy"
fdtput -t u "$copy" /reserved-memory/ramoops@ae000000 ecc-size 16
reject 'FAIL  ramoops must not set ecc-size'
cp "$original" "$copy"
fdtput -d "$copy" /reserved-memory/ramoops@ae000000 no-map
reject 'FAIL  ramoops must be no-map'
cp "$original" "$copy"
fdtput -d "$copy" /soc@0/pinctrl@f100000 gpio-reserved-ranges
reject 'FAIL  TLMM gpio-reserved-ranges'
cp "$original" "$copy"
fdtput -t u "$copy" /soc@0/clock-controller@100000 protected-clocks 166 167 168
reject 'FAIL  GCC protected-clocks'
