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
# 0005: manual start only. It applies to the pinned PAS driver, changes only
# that file, and only clears auto_boot and sets recovery_disabled for the
# berlna ADSP compatible, before rproc_add().
p5=$d/0005-berlna-adsp-manual-start.patch
[[ $(grep -c '^+++ ' "$p5") == 1 ]] && grep -qx '+++ b/drivers/remoteproc/qcom_q6v5_pas.c' "$p5" || die "0005 touches another file"
[[ $(grep -E '^\+[^+]' "$p5" | grep -vE '^\+\s*(/?\*|\*/)' | sed 's/^+[[:space:]]*//') == \
	$'if (of_device_is_compatible(pdev->dev.of_node, "qcom,sc7280-adsp-pas")) {\nrproc->auto_boot = false;\nrproc->recovery_disabled = true;\ndev_info(&pdev->dev, "BERLNA-ADSP manual start only: auto_boot=0 recovery=disabled\\n");\n}' ]] ||
	die "0005 adds more than the manual-start assignments"
grep -qE '^-' <(grep -v '^--- ' "$p5") && die "0005 removes lines"
if [[ -d $KERNEL_SRC/.git ]]; then
	git -C "$KERNEL_SRC" archive 0c4e7e76fc3d54fdea38b6994f89443a24aa73b8 drivers/remoteproc/qcom_q6v5_pas.c | tar -x -C "$work"
	echo "69572506aacdd14372128184f06cdef5fa2a958c6c7f83e600ad650214d84295  $work/drivers/remoteproc/qcom_q6v5_pas.c" |
		sha256sum --quiet -c -
	patch -s --batch --fuzz=0 -d "$work" -p1 <"$p5"
	python3 -I - "$work/drivers/remoteproc/qcom_q6v5_pas.c" <<'PY5' || die "0005 placement"
import re, sys
src = open(sys.argv[1]).read()
probe = src[src.index("static int qcom_pas_probe("):]
probe = probe[:probe.index("\n}\n")]
a = probe.index("rproc->auto_boot = desc->auto_boot;")
b = probe.index("rproc->auto_boot = false;")
c = probe.index("rproc_add(rproc)")
assert a < b < c, "manual-start assignments must follow the table value and precede rproc_add"
assert src.count("rproc->auto_boot = false") == probe.count("rproc->auto_boot = false") == 1
assert src.count("recovery_disabled = true") == probe.count("recovery_disabled = true") == 1
PY5
	echo "PASS 0005: pinned PAS base, one file, auto_boot cleared and recovery disabled before rproc_add"
else
	echo "PASS 0005 static scope (pinned kernel checkout absent: placement not rechecked)"
fi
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
