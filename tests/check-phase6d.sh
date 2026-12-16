#!/usr/bin/env bash
# Phase 6D host checks. No boot target, payload, live DT, device or install.
# Uses a separate object tree ($OUT_DIR/phase6d-kbuild), never the 5H one.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="${DTSCHEMA_VENV:-$SRC_DIR/.venv}/bin:$PATH"
need python3 git cc cpp dtc dt-validate dt-doc-validate make ld.lld nm readelf sha256sum patch
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$REPO_ROOT"
d=kernel/phase6d
snapshot="$OUT_DIR/preserved-phase5h"
art="$snapshot/artifacts"
ko="$OUT_DIR/phase6d-kbuild"
image="$snapshot/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8

baseline() {
	(cd "$snapshot" && printf '%s  SHA256SUMS.baseline\n' \
		ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd | sha256sum -c --quiet -)
	(cd "$snapshot" && sha256sum --quiet -c SHA256SUMS.baseline)
	printf '%s  %s\n' f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1 "$image" |
		sha256sum -c --quiet -
	echo "PASS 5H manifest, all regular files and image SHA-256"
}
clean() {
	if ! "$@" >"$work/output" 2>&1 || [[ -s "$work/output" ]]; then
		cat "$work/output" >&2
		die "failed: $1"
	fi
}
baseline
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == "$pinned" ]] || die "expected the pinned Perpetua tree"
[[ $ko != "$OUT_DIR/kbuild" && $ko != "$snapshot"* ]] || die "refusing a 5H output path"
cmp "$art/config-berlna-stage1" "$OUT_DIR/kbuild/.config"

# Nothing in the bootable paths may reference the candidate.
if grep -rln 'phase6d\|berlna-display\|berlna-tianma' device scripts/*.sh kernel/patches kernel/configs; then
	die "6D candidate leaked into a bootable path"
fi

# 1. DT: the scratch base must equal the 5H control DTB byte for byte.
dts() {
	cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
		-I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna -I "$d" "$1" -o "$work/$2.pp"
	dtc -q -I dts -O dtb -o "$work/$2.dtb" "$work/$2.pp"
}
dts device/berlna/sm7325-motorola-berlna.dts base
dts "$d/candidate.dts" candidate
cmp "$work/base.dtb" "$art/sm7325-motorola-berlna.dtb"
echo "PASS scratch base equals the 5H control DTB"
python3 -I -B scripts/host/phase6d.py "$work/base.dtb" "$work/candidate.dtb"
clean dt-validate -s "$OUT_DIR/kbuild/Documentation/devicetree/bindings/processed-schema.json" \
	"$work/candidate.dtb"
mkdir -p "$work/bindings/display/panel"
cp "$d/bindings/display/panel/motorola,berlna-tianma-nt36672e.yaml" \
	"$KERNEL_SRC"/Documentation/devicetree/bindings/display/panel/{panel-common,panel-timing,display-timings}.yaml \
	"$work/bindings/display/panel/"
clean dt-doc-validate -u "$work/bindings" "$work/bindings"
clean dt-validate -s "$work/bindings" -l motorola,berlna-tianma "$work/candidate.dtb"
python3 -I -B - "$work" <<'PY'
import copy
import sys
from pathlib import Path
import dtschema
work = Path(sys.argv[1])
validator = dtschema.DTValidator([str(work / "bindings")])
tree, = validator.decode_dtb((work / "candidate.dtb").read_bytes())
ok = tree["soc@0"]["display-subsystem@ae00000"]["dsi@ae94000"]["panel@0"]
def errors(node):
    node = copy.deepcopy(node)
    node["$nodename"] = ["panel@0"]
    return [e.message for e in validator.iter_errors(node, compatible_match=True)]
def change(**props):
    node = copy.deepcopy(ok)
    for key, value in props.items():
        key = key.replace("_", "-")
        if value is None:
            del node[key]
        else:
            node[key] = value
    return node
assert not errors(ok), errors(ok)
pair = change(avdd_supply=[[3]], avee_supply=[[5]])
assert not errors(pair), errors(pair)
cases = {"no vddi": change(vddi_supply=None), "no reset": change(reset_gpios=None),
         "no port": change(port=None), "avdd alone": change(avdd_supply=[[3]]),
         "avee alone": change(avee_supply=[[3]]), "vc 1": change(reg=[[1]]),
         "backlight": change(backlight=[[4]]), "firmware": change(firmware_name=["x"])}
for name, node in cases.items():
    if not errors(node):
        sys.exit("binding accepted: " + name)
print(f"PASS panel binding, {len(cases)} invalid nodes rejected")
PY

# 2. Host C: pinned PHY/PLL math and the simulated handoff.
python3 -I -B scripts/host/phase6d.py phy "$KERNEL_SRC" >"$work/phy.h"
export ASAN_OPTIONS=detect_leaks=0
compiler=(cc -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
	-fno-sanitize-recover=all -I"$work" -I"$d")
"${compiler[@]}" -Wno-unused-function tests/phase6d-phy.c -o "$work/phy"
"$work/phy"
"${compiler[@]}" "$d/kms-sim.c" tests/phase6d.c -o "$work/sim"
"$work/sim"
# P8-1 review H2: the real panel driver source against a minimal API shim.
# Fault and reprobe paths must neither drop VDDI under inherited bias nor add
# a vote per attempt. The shim's empty headers and zero commands.h are scratch.
kinc="$work/panel-shim"
for h in linux/delay.h linux/gpio/consumer.h linux/mod_devicetable.h linux/module.h linux/mutex.h \
	linux/regulator/consumer.h drm/display/drm_dsc.h drm/display/drm_dsc_helper.h drm/drm_mipi_dsi.h \
	drm/drm_modes.h drm/drm_panel.h drm/drm_probe_helper.h; do
	mkdir -p "$kinc/$(dirname "$h")"
	: >"$kinc/$h"
done
printf '%s\n' 'static const struct packet on_table[TM_ON_COUNT] = { { .type = 0x29, .length = 2 } };' \
	'static const struct packet off_table[TM_OFF_COUNT] = { { .type = 0x05, .length = 1 } };' >"$kinc/commands.h"
cc -std=gnu11 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-parameter -O1 -g \
	-fsanitize=address,undefined -fno-sanitize-recover=all -I"$kinc" -I"$d" tests/phase6d-panel.c -o "$work/panel"
"$work/panel"

# 3. ARM64: upstream MSM with the config delta, in the separate tree only.
if [[ ! -f $ko/.config ]]; then
	mkdir -p "$ko"
	cat "$art/config-berlna-stage1" "$d/display.config" >"$ko/.config"
fi
make -s -C "$KERNEL_SRC" O="$ko" ARCH=arm64 LLVM=1 olddefconfig
while read -r line; do
	[[ $line == CONFIG_* || $line == "# CONFIG_"* ]] || continue
	grep -qxF "$line" "$ko/.config" || die "config delta not applied: $line"
done <"$d/display.config"
grep -qx 'CONFIG_DRM_SIMPLEDRM=y' "$ko/.config"
make -s -C "$KERNEL_SRC" O="$ko" ARCH=arm64 LLVM=1 -j"$(nproc)" modules_prepare \
	drivers/gpu/drm/msm/ 2>&1 | tee "$work/msm.log" |
	grep -v 'dpu_crtc.c:768:3: warning: add explicit braces' |
	grep -vx '1 warning generated.' | grep -E 'warning|error' && die "unexpected MSM build diagnostics"
# Only the known upstream W=1-free warning may appear, at most once.
(($(grep -c 'warning:' "$work/msm.log") <= 1))
for obj in msm_mdss msm_kms disp/dpu1/dpu_kms dsi/dsi_host dsi/dsi_manager dsi/phy/dsi_phy_7nm; do
	readelf -h "$ko/drivers/gpu/drm/msm/$obj.o" | grep -q 'Machine:.*AArch64'
done
echo "PASS DRM_MSM DPU/DSI/7nm PHY built for ARM64 in the separate tree"

# Panel driver: commands generated from the verified stock streams.
mkdir "$work/gen" "$work/module"
dtc -I dts -O dtb kernel/phase6c/fixture.dts -o "$work/gen/fixture.dtb"
python3 -I -B tests/test-phase6c.py "$OUT_DIR/firmware/effective/berlna-effective.dtb" \
	"$SRC_DIR/lineage-kernel-sm7325" "$KERNEL_SRC" "$work/gen" generate
cp "$d"/{Kbuild,tianma.h,panel-motorola-berlna-tianma.c} "$work/gen/commands.h" "$work/module/"
make -s -C "$ko" ARCH=arm64 LLVM=1 W=1 KCFLAGS=-Werror M="$work/module" \
	panel-motorola-berlna-tianma.o
obj="$work/module/panel-motorola-berlna-tianma.o"
readelf -h "$obj" | grep -q 'Machine:.*AArch64'
nm -u "$obj" | awk '{print $2}' >"$work/symbols"
for api in mipi_dsi_attach mipi_dsi_picture_parameter_set_multi drm_dsc_pps_payload_pack \
	regulator_get regulator_get_optional regulator_put gpiod_get_direction __devm_drm_panel_alloc drm_panel_add; do
	grep -qx "$api" "$work/symbols" || die "missing panel API $api"
done
if grep -E 'regulator_(set_voltage|set_load|force_disable|bulk)|regmap|spmi|ioremap|backlight|mipi_dsi_compression_mode' \
	"$work/symbols"; then
	die "unexpected rail, PMIC, backlight or command use in panel driver"
fi
# _dev_err/_dev_warn: define_dev_printk_level() in drivers/base/core.c exports them.
grep -vxE '__this_module|__stack_chk_fail|usleep_range_state|_dev_err|_dev_warn' "$work/symbols" |
	sed 's/.*/EXPORT_SYMBOL(_GPL)?\\(&\\)/' >"$work/exports"
missing=$(grep -vxFf <(grep -rhoEf "$work/exports" "$KERNEL_SRC/drivers" "$KERNEL_SRC/kernel" \
	"$KERNEL_SRC/lib" --include='*.c' | sed -E 's/EXPORT_SYMBOL(_GPL)?\((.*)\)/\2/' | sort -u) \
	<(grep -vxE '__this_module|__stack_chk_fail|usleep_range_state|_dev_err|_dev_warn' "$work/symbols") || true)
[[ -z $missing ]] || die "panel imports not exported: $missing"
echo "PASS isolated ARM64 panel driver, every import exported, no PMIC or backlight path"

# MDSS patch: applies to the pinned file and compiles with the tree's flags.
mkdir -p "$work/mdss/drivers/gpu/drm/msm"
git -C "$KERNEL_SRC" show "$pinned:drivers/gpu/drm/msm/msm_mdss.c" \
	>"$work/mdss/drivers/gpu/drm/msm/msm_mdss.c"
patch -s -d "$work/mdss" -p1 <"$d/0001-drm-msm-mdss-defer-sc7280-boot-display-reset.patch"
python3 -I - "$ko" "$KERNEL_SRC" "$work/mdss/drivers/gpu/drm/msm/msm_mdss.c" \
	"$work/msm_mdss.o" >"$work/mdss.sh" <<'PY'
import shlex, sys
ko, src, patched, out = sys.argv[1:]
cmd = open(ko + "/drivers/gpu/drm/msm/.msm_mdss.o.cmd").readline().split(":=", 1)[1].strip()
orig = src + "/drivers/gpu/drm/msm/msm_mdss.c"
assert cmd.count(orig) == 1 and cmd.count("-o drivers/gpu/drm/msm/msm_mdss.o") == 1
cmd = cmd.replace(orig, patched).replace("-o drivers/gpu/drm/msm/msm_mdss.o", "-o " + out)
cmd = cmd.replace("-Wp,-MMD,drivers/gpu/drm/msm/.msm_mdss.o.d", "")
print("cd " + shlex.quote(ko) + " && " + cmd + " -Werror")
PY
bash "$work/mdss.sh"
readelf -h "$work/msm_mdss.o" | grep -q 'Machine:.*AArch64'
cmp <(nm -u "$work/msm_mdss.o") <(nm -u "$ko/drivers/gpu/drm/msm/msm_mdss.o")
echo "PASS MDSS late-reset patch applies and compiles, same imports"

cmp "$art/config-berlna-stage1" "$OUT_DIR/kbuild/.config"
baseline
