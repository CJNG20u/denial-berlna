#!/usr/bin/env bash
# P8-1T-ADSP host checks. HOST ONLY: no device, no build of the Image.
#   1. the read-only GPIO2 watch (0002 + 0004) against a fake SPMI byte array
#   2. check-phase8.sh refuses ADSP combined with the refused GPIO2 write
#   3. the saved-log ownership and watch parser on synthetic and saved logs
#   4. the verifier against mutations, and each pinned release in $OUT_DIR/firmware-adsp
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
d=kernel/phase8
echo "286cf64c77792e31135073ef72bff8ded9fcabee348b682e59d427e7f5e646d5  $d/berlna-adc-diag.h" | sha256sum --quiet -c -
cp "$d/berlna-adc-diag.h" "$work/"
patch -s --batch --fuzz=0 -d "$work" -p1 <"$d/0004-berlna-gpio2-watch.patch"
grep -q 'spmi_ext_register_write\|berlna_gpio2_unbias' "$work/berlna-adc-diag.h" &&
	die "the ADSP watch contains an SPMI write"
cc -std=c11 -Wall -Wextra -Werror -I"$work" tests/phase8-adsp-watch.c -o "$work/watch"
"$work/watch"
# The write variant and the watch are exclusive (also refused by check-phase8.sh).
# PHASE8_GATE_ONLY=1 stops check-phase8.sh right after variant selection.
for bad in "PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_GPIO2=1 PHASE8_ADSP=1" "PHASE8_ADSP=1" \
	"PHASE8_THERMAL=1 PHASE8_ADSP=1" "PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=2"; do
	env $bad PHASE8_GATE_ONLY=1 tests/check-phase8.sh >/dev/null 2>&1 && die "check-phase8.sh accepted: $bad"
done
[[ $(PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 PHASE8_GATE_ONLY=1 tests/check-phase8.sh | tail -1) == \
	variant=-thermal-adsp ]] || die "the ADSP variant is not selectable"
echo "PASS 4 invalid ADSP variant selections refused, the valid one selected"
python3 -I -B tests/check-phase8-adsp-log.py
python3 -I -B tests/check-adsp-firmware.py
# Every pinned release present in the private store must still verify.
store=$OUT_DIR/firmware-adsp
for pins in tests/fixtures/adsp-*.sha256; do
	release=${pins#tests/fixtures/adsp-}; release=${release%.sha256}
	if [[ -d $store/$release ]]; then
		python3 -I -B scripts/host/adsp-firmware.py check --release "$release" "$store/$release" | grep '^PASS pins'
	else
		echo "SKIP private ADSP $release image absent"
	fi
done
echo "PASS P8-1T-ADSP host checks"
