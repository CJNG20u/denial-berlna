#!/usr/bin/env bash
# Phase 8 thermal layer (packet §5 option T1), targeted host checks. HOST ONLY:
# no device, boot image, FIT or flashing. The 5H snapshot is only hash-checked.
# The full kernel build of this layer is tests/check-phase8.sh with
# PHASE8_THERMAL=1; this runner needs no kernel build.
#
#   DT      display + thermal and display-touch + thermal from the unchanged
#           board; the display DTB still equals the pinned P8-1 DTB; delta,
#           stock channel cross-check, trip limits, 25 unsafe mutations each
#           (scripts/host/phase8-thermal.py); schema adds no diagnostic
#   SCALE   the pinned qcom-vadc-common.c (ADC7 100K_PU) on the host: monotonic,
#           25 °C at half scale, ADC-TM5 gen2 thresholds round-trip
#   ADC7    adc7_do_conversion from the pinned tree, with the Phase 8 timeout
#           patch, and from the stock Lineage kernel, on one mocked PMIC:
#           patched equals stock (501 ms, -ETIMEDOUT, EOC, fault) in 6 cases
#   SOURCE  the pinned paths the safeguards rely on: critical trip -> hardware
#           protection power-off with the forced delay; cpufreq cooling on the
#           policy CPU; ADC7 and ADC-TM5 gen2 compatibles; the stage-1 init
#           ignores BusyBox poweroff's signal (why the delay is needed)
#   CONFIG  thermal.config enables exactly the ADC7, ADC-TM5 and the delay
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:${DTSCHEMA_VENV:-$SRC_DIR/.venv}/bin:$PATH"
need python3 git cc cpp dtc dt-validate sha256sum
work=$(mktemp -d "${TMPDIR:-/tmp}/p8therm.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$REPO_ROOT"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
snapshot="$OUT_DIR/preserved-phase5h"
image="$snapshot/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
stock="$OUT_DIR/firmware/effective/berlna-effective.dtb"
d=kernel/phase8
baseline() {
	(cd "$snapshot" && printf '%s  SHA256SUMS.baseline\n' \
		ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd | sha256sum -c --quiet -)
	(cd "$snapshot" && sha256sum --quiet -c SHA256SUMS.baseline)
	printf '%s  %s\n' f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1 "$image" |
		sha256sum -c --quiet -
	echo "PASS 5H manifest, all regular files and image SHA-256"
}
src() { git -C "$KERNEL_SRC" show "$pinned:$1"; }
baseline
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == "$pinned" ]] || die "expected the pinned Perpetua tree"
[[ -f $stock ]] || die "the private stock DTB is required"

# 1. DT.
dts() {
	cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
		-I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna -I kernel/phase6d -I kernel/phase6e \
		-I "$d" "$1" -o "$work/$2.pp"
	dtc -q -I dts -O dtb -o "$work/$2.dtb" "$work/$2.pp"
}
dts device/berlna/sm7325-motorola-berlna.dts base
dts kernel/phase6d/candidate.dts display
dts kernel/phase6e/candidate.dts display-touch
dts "$d/display-thermal.dts" display-thermal
dts "$d/display-touch-thermal.dts" display-touch-thermal
want=$(awk '$1 == "dtb" {print $3}' "$d/p8-1.inputs")
[[ $(sha256sum "$work/display.dtb" | cut -d' ' -f1) == "$want" ]] || die "the display DTB no longer equals the P8-1 pin"
echo "PASS the display DTB still equals the P8-1 pin (${want:0:16}…): the thermal layer is additive"
python3 -I -B scripts/host/phase8-thermal.py "$work/display.dtb" "$work/display-thermal.dtb" "$stock"
python3 -I -B scripts/host/phase8-thermal.py "$work/display-touch.dtb" "$work/display-touch-thermal.dtb" "$stock"
schema="$OUT_DIR/kbuild/Documentation/devicetree/bindings/processed-schema.json"
for dtb in display display-touch display-thermal display-touch-thermal; do
	dt-validate -s "$schema" "$work/$dtb.dtb" 2>&1 | sed 's/^[^:]*: //' | sort >"$work/schema-$dtb"
done
for v in display display-touch; do
	if comm -13 "$work/schema-$v" "$work/schema-$v-thermal" | grep .; then
		die "$v-thermal adds a schema diagnostic"
	fi
done
echo "PASS upstream schema: the thermal layer adds no diagnostic to either DTB"

# 2. SCALE: the pinned conversion, compiled for the host. Only the C file and
# its own header are real; the other <linux/...> includes are empty stubs.
mkdir -p "$work/scale/linux/iio/adc"
src drivers/iio/adc/qcom-vadc-common.c >"$work/scale/qcom-vadc-common.c"
src include/linux/iio/adc/qcom-vadc-common.h >"$work/scale/linux/iio/adc/qcom-vadc-common.h"
for h in $(grep -ohE '^#include <linux/[^>]+>' "$work/scale/qcom-vadc-common.c" \
	"$work/scale/linux/iio/adc/qcom-vadc-common.h" | sed 's/.*<//; s/>//' | sort -u); do
	[[ -e $work/scale/$h ]] || { mkdir -p "$work/scale/$(dirname "$h")"; : >"$work/scale/$h"; }
done
# Extract the Motorola release's table, interpolator and thermistor conversion.
motorola=$SRC_DIR/moto-kernel-msm
mmi=78c86034c0606de627dd3592d889543749703f4d
git -C "$motorola" show "$mmi:drivers/iio/adc/qcom-vadc-common.c" >"$work/mmi.c"
git -C "$motorola" show "$mmi:drivers/iio/adc/qcom-vadc-common.h" >"$work/mmi.h"
python3 -I - "$work" >"$work/scale/motorola-scale.h" <<'PY' || die "Motorola ADC7 extraction"
from pathlib import Path
import re, sys
root = Path(sys.argv[1])
s = (root / "mmi.c").read_text()
h = (root / "mmi.h").read_text()
for key in ("R_PU_100K", "RATIO_MAX_ADC7"):
    value = re.search(r"^#define\s+" + key + r"\s+(\w+)", h, re.M)[1]
    print(f'_Static_assert({key} == {value}, "{key} mismatch");')
print("struct vadc_prescale_ratio;")
for decl, end in (("static const struct vadc_map_pt adcmap7_100k[]", "\n};"),
                  ("static int qcom_vadc_map_voltage_temp(", "\n}"),
                  ("static int qcom_vadc7_scale_hw_calib_therm(", "\n}")):
    start = s.rindex(decl)
    body = s[start:s.index(end, start)+len(end)]
    for name in ("adcmap7_100k", "qcom_vadc_map_voltage_temp", "qcom_vadc7_scale_hw_calib_therm"):
        body = body.replace(name, "mmi_" + name)
    print(body)
PY
cc -std=gnu11 -O1 -Wall -Werror -Wno-unused-function -fsanitize=undefined,address \
	-I "$work/scale" -o "$work/scale-test" tests/phase8-thermal-scale.c || die "scale test build"
"$work/scale-test" || die "scale test"

# 2b. ADC7 conversion (seventh-boot finding): the pinned, patched and stock
# adc7_do_conversion, extracted unedited, against one mocked PMIC
# (tests/phase8-adc7-conversion.c). The patch must apply exactly.
lineage=$SRC_DIR/lineage-kernel-sm7325
lineage_pinned=78ec2cb07da62f0828ee33b28d98ed8a7d40d43c
adcpatch=$(echo "$d"/0001-iio-adc-qcom-spmi-adc5-*.patch)
mkdir -p "$work/adc7/a/drivers/iio/adc"
src drivers/iio/adc/qcom-spmi-adc5.c >"$work/adc7/a/drivers/iio/adc/qcom-spmi-adc5.c"
cp -r "$work/adc7/a" "$work/adc7/b"
patch -s --batch --fuzz=0 -d "$work/adc7/b" -p1 <"$adcpatch" || die "ADC7 patch does not apply to the pinned driver"
git -C "$lineage" show "$lineage_pinned:drivers/iio/adc/qcom-spmi-adc5.c" >"$work/adc7/stock.c"
python3 -I - "$work/adc7/a/drivers/iio/adc/qcom-spmi-adc5.c" "$work/adc7/b/drivers/iio/adc/qcom-spmi-adc5.c" \
	"$work/adc7/stock.c" >"$work/adc7/adc7-extracted.c" <<'PY' || die "ADC7 extraction"
import re, sys
for name, path in zip(("pinned", "patched", "stock"), sys.argv[1:]):
    s = open(path).read()
    defs = re.findall(r"^#define (ADC7_CONV_TIMEOUT(?:_MS)?)\s+(.+)$", s, re.M)
    assert defs, path
    start = s.index("static int adc7_do_conversion(")
    body = s[start:s.index("\n}\n", start) + 3]
    for k, v in defs:
        print(f"#define {k} {v}")
    print(body.replace("adc7_do_conversion(", f"{name}_adc7_do_conversion(", 1))
    for k, _ in defs:
        print(f"#undef {k}")
PY
cc -std=gnu11 -O1 -Wall -Werror -Wno-unused-function -Wno-unused-but-set-variable -fsanitize=undefined,address \
	-I "$work/adc7" -o "$work/adc7-test" tests/phase8-adc7-conversion.c || die "ADC7 test build"
"$work/adc7-test" || die "ADC7 conversion test"

# 3. SOURCE: the safeguards' paths in the pinned tree.
src drivers/thermal/thermal_core.c >"$work/thermal_core.c"
src kernel/reboot.c >"$work/reboot.c"
grep -q 'int poweroff_delay_ms = CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS;' "$work/thermal_core.c" &&
	grep -q '__hw_protection_trigger(msg, poweroff_delay_ms, action);' "$work/thermal_core.c" &&
	grep -q 'tz->ops.critical(tz);' "$work/thermal_core.c" || die "critical trip path changed"
python3 -I - "$work/reboot.c" <<'PY' || die "hardware protection path changed"
import sys
s = open(sys.argv[1]).read()
f = s[s.index("void __hw_protection_trigger("):]
f = f[:f.index("\n}\n")]
assert f.index("hw_failure_emergency_schedule(action, ms_until_forced);") < f.index("orderly_poweroff(true);")
g = s[s.index("static void hw_failure_emergency_schedule("):]
assert "if (action_delay_ms <= 0)\n\t\treturn;" in g[:g.index("\n}\n")]
h = s[s.index("static void hw_failure_emergency_action_func("):]
h = h[:h.index("\n}\n")]
assert "kernel_power_off();" in h and "emergency_restart();" in h
assert "static enum hw_protection_action hw_protection_action = HWPROT_ACT_SHUTDOWN;" in s
PY
echo "PASS critical trip -> __hw_protection_trigger: forced kernel_power_off after the configured delay (0 disables it)"
grep -qE '^\s*trap\b' initramfs/init && die "the stage-1 init now traps signals: re-check the power-off path"
grep -q 'hw_protection' "$d/p8-1.cmdline" && die "the cmdline changes the hardware protection action"
echo "PASS stage-1 init has no signal trap (BusyBox poweroff's SIGUSR2 to PID 1 is ignored), so the delay is required"
# grep -c reads all input: grep -q exits early and, under pipefail, git show's
# SIGPIPE then failed these checks intermittently (P8-1T-ADSP r2 host run).
src drivers/cpufreq/qcom-cpufreq-hw.c | grep -c 'CPUFREQ_IS_COOLING_DEV' >/dev/null || die "cpufreq-hw is no cooling device"
src drivers/cpufreq/cpufreq.c | grep -c 'policy->cdev = of_cpufreq_cooling_register(policy);' >/dev/null || die "cpufreq cooling"
src drivers/thermal/cpufreq_cooling.c | grep -c 'struct device_node \*np = of_get_cpu_node(policy->cpu, NULL);' >/dev/null ||
	die "cooling device node is not the policy CPU"
src drivers/thermal/qcom/qcom-spmi-adc-tm5.c | grep -c '"qcom,spmi-adc-tm5-gen2"' >/dev/null || die "ADC-TM5 gen2 compatible"
src drivers/iio/adc/qcom-spmi-adc5.c | grep -c '"qcom,spmi-adc7"' >/dev/null || die "ADC7 compatible"
echo "PASS cpufreq cooling binds the policy CPU (cpu0, cpu4, cpu7); ADC7 and ADC-TM5 gen2 drivers match the DT"

# 4. CONFIG fragment: exactly four lines, nothing that reads a fuse.
grep -E '^CONFIG_' "$d/thermal.config" | sort >"$work/thermal.config"
printf '%s\n' CONFIG_QCOM_SPMI_ADC5=y CONFIG_QCOM_SPMI_ADC_TM5=y CONFIG_QCOM_VADC_COMMON=y \
	CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS=5000 | sort | diff - "$work/thermal.config" ||
	die "thermal.config differs from the reviewed four lines"
echo "PASS thermal.config: ADC7, ADC-TM5 gen2, VADC common built in; forced power-off delay 5000 ms; no QFPROM or TSENS"
baseline
echo "PASS Phase 8 thermal host checks"
