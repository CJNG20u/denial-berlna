#!/usr/bin/env bash
# Phase 6E host checks. No boot target, payload, live DT, device or install.
# Builds only in a scratch directory against the separate 6D object tree,
# never the 5H one. Private firmware is read, never copied into the repo.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="${DTSCHEMA_VENV:-$SRC_DIR/.venv}/bin:$PATH"
need python3 git cc cpp dtc dt-validate dt-doc-validate make ld.lld nm readelf sha256sum patch
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$REPO_ROOT"
d=kernel/phase6e
snapshot="$OUT_DIR/preserved-phase5h"
art="$snapshot/artifacts"
ko="$OUT_DIR/phase6d-kbuild"
image="$snapshot/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
lineage_device="$SRC_DIR/lineage-device-berlna"
device_pin=88e9c7a895e47e40700008c9f9a27530516d38fe
firmware="$OUT_DIR/phase5e-super/vendor_fs/firmware"
approved=novatek_ts-NT36675-21061805-603a-berlna.bin
drv=drivers/input/touchscreen/nt36536
binding=Documentation/devicetree/bindings/input/touchscreen/novatek,nvt-ts-spi.yaml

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
if grep -rlnE 'phase6e|berlna-touch|nt36675' device scripts/*.sh kernel/patches kernel/configs; then
	die "6E candidate leaked into a bootable path"
fi
# No firmware image in the repository, by name or by content.
if git ls-files | grep -iE '\.(bin|fw|img)$' | grep -iE 'novatek|nt366|touch'; then
	die "firmware file tracked"
fi
if [[ -d $firmware ]]; then
	sha256sum "$firmware"/*NT36675*.bin | awk '{print $1}' | sort >"$work/blobs"
	git ls-files -z | xargs -0 sha256sum 2>/dev/null | awk '{print $1}' | sort >"$work/tracked"
	[[ -z $(comm -12 "$work/blobs" "$work/tracked") ]] || die "a firmware image is tracked"
fi

# 1. Driver: the patch applies to the pinned driver and binding.
mkdir -p "$work/orig" "$work/tree"
git -C "$KERNEL_SRC" archive "$pinned" "$drv" "$binding" | tar -x -C "$work/orig"
cp -r "$work/orig/." "$work/tree/"
patch -s -d "$work/tree" -p1 <"$d/0001-input-nt36536-add-berlna-nt36675-variant.patch"
src="$work/tree/$drv"
# No flash path; the reset line is driven only where the variant allows it.
if grep -inE 'erase|flash_write|write_flash|program_flash' "$src"/*.c; then
	die "flash write path in the driver"
fi
grep -n 'gpiod_set_value[a-z_]*(ts->reset_gpio' "$src/nt36xxx.c" | while IFS=: read -r n _; do
	sed -n "$((n - 1))p" "$src/nt36xxx.c" | grep -q 'if (!ts->variant->reset_asis)' ||
		die "unguarded reset drive at nt36xxx.c:$n"
done
grep -q 'ts->variant->reset_asis ? GPIOD_ASIS : GPIOD_OUT_HIGH' "$src/nt36xxx.c"
echo "PASS patch applies to pinned Perpetua; SRAM-only download, reset never driven for NT36675"

# 2. Firmware provenance: Lineage selects it for Tianma, its digest is pinned.
git -C "$lineage_device" cat-file -e "$device_pin^{commit}"
git -C "$lineage_device" --no-replace-objects cat-file blob "$device_pin:init/load_touch.sh" \
	>"$work/load_touch.sh"
grep -qx "[[:space:]]*firmware_file=\"$approved\"" "$work/load_touch.sh" ||
	die "Lineage does not select $approved"
pinned_digest=$(python3 -I - "$src/nt36xxx.c" <<'PY'
import re, sys
s = open(sys.argv[1]).read()
body = re.search(r"nt36675_berlna_tm_sha256\[32\] = \{(.*?)\};", s, re.S).group(1)
print("".join("%02x" % int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})", body)))
PY
)
[[ $pinned_digest == d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538 ]]
grep -q "\"novatek/$approved\"" "$src/nt36xxx.c"
grep -q "firmware-name = \"novatek/$approved\";" "$d/berlna-touch.dtsi"
images=()
if [[ -f $firmware/$approved ]]; then
	printf '%s  %s\n' "$pinned_digest" "$firmware/$approved" | sha256sum -c --quiet -
	images=("$firmware"/*NT36675*.bin)
	echo "PASS private $approved matches the pinned SHA-256 (read only, not copied)"
else
	echo "SKIP private firmware absent: digest checked against the recorded value only"
fi

# 3. DT: base equals 5H, 6D candidate unchanged, touch delta exact.
dts() {
	cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
		-I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna -I kernel/phase6d \
		-I "$d" "$1" -o "$work/$2.pp"
	dtc -q -I dts -O dtb -o "$work/$2.dtb" "$work/$2.pp"
}
dts device/berlna/sm7325-motorola-berlna.dts base
dts kernel/phase6d/candidate.dts display
dts "$d/candidate.dts" candidate
cmp "$work/base.dtb" "$art/sm7325-motorola-berlna.dtb"
python3 -I -B scripts/host/phase6d.py "$work/base.dtb" "$work/display.dtb"
python3 -I -B scripts/host/phase6e.py "$work/display.dtb" "$work/candidate.dtb"
clean dt-validate -s "$OUT_DIR/kbuild/Documentation/devicetree/bindings/processed-schema.json" \
	"$work/candidate.dtb"
b="$work/bindings"
mkdir -p "$b/input/touchscreen" "$b/spi"
cp "$work/tree/$binding" "$KERNEL_SRC"/Documentation/devicetree/bindings/input/touchscreen/touchscreen.yaml \
	"$b/input/touchscreen/"
cp "$KERNEL_SRC/Documentation/devicetree/bindings/input/input.yaml" "$b/input/"
cp "$KERNEL_SRC"/Documentation/devicetree/bindings/spi/*peripheral-props.yaml "$b/spi/"
clean dt-doc-validate -u "$b" "$b"
clean dt-validate -s "$b" -l novatek,nt36675 "$work/candidate.dtb"
python3 -I -B - "$work" <<'PY'
import copy
import sys
from pathlib import Path
import dtschema
work = Path(sys.argv[1])
validator = dtschema.DTValidator([str(work / "bindings")])
tree, = validator.decode_dtb((work / "candidate.dtb").read_bytes())
ok = tree["soc@0"]["geniqup@ac0000"]["spi@a94000"]["touchscreen@0"]
def errors(node):
    node = copy.deepcopy(node)
    node["$nodename"] = ["touchscreen@0"]
    return [e.message for e in validator.iter_errors(node, compatible_match=True)]
def change(**props):
    node = copy.deepcopy(ok)
    for key, value in props.items():
        key = key.replace("_", "-").replace("--", ",")
        if value is None:
            del node[key]
        else:
            node[key] = value
    return node
assert not errors(ok), errors(ok)
cases = {"12 MHz": change(spi_max_frequency=[[12000000]]), "no panel": change(panel=None),
         "no size": change(touchscreen_size_x=None), "no irq": change(irq_gpios=None),
         "no reg": change(reg=None), "pen": change(novatek__pen_support=True),
         "supply": change(vdd_supply=[[3]]), "two firmwares": change(firmware_name=["a", "b"])}
for name, node in cases.items():
    if not errors(node):
        sys.exit("binding accepted: " + name)
print(f"PASS NT36675 binding, {len(cases)} invalid nodes rejected")
PY

# 4. Clocks and the 6D PHY timing question, from pinned sources.
python3 -I -B scripts/host/phase6e.py clock "$KERNEL_SRC"
python3 -I -B scripts/host/phase6e.py phy "$KERNEL_SRC"

# 5. Host C: the candidate decoder and extracted driver functions.
python3 -I -B scripts/host/phase6e.py extract "$src" "$SRC_DIR/lineage-kernel-sm7325" \
	"$work/orig/$drv" >"$work/extracted.h"
export ASAN_OPTIONS=detect_leaks=0
# Kernel C: unaligned u32 loads (Crc32) and shifts into bit 31 are defined
# there; every other sanitizer check stays on.
cc -std=c11 -Wall -Wextra -Werror -Wno-type-limits -O1 -g -fsanitize=address,undefined \
	-fno-sanitize=alignment,shift-base -fno-sanitize-recover=all -I"$work" -I"$src" \
	tests/phase6e.c -o "$work/touch"
"$work/touch" "${images[@]}"
if "$work/touch" orig-oob >"$work/oob" 2>&1 || ! grep -q 'heap-buffer-overflow' "$work/oob"; then
	die "expected the unpatched parser to overread"
fi
echo "PASS unpatched parser overreads the crafted header; the candidate refuses it"

# 6. ARM64: the patched driver in the separate tree, module linked.
for line in CONFIG_SPI_QCOM_GENI=m CONFIG_QCOM_GPI_DMA=y CONFIG_CRYPTO_LIB_SHA256=y \
	CONFIG_DRM_PANEL=y CONFIG_PINCTRL_SC7280=y CONFIG_QCOM_GENI_SE=y; do
	grep -qx "$line" "$ko/.config" || die "6D tree lacks $line"
done
grep -qx 'CONFIG_TOUCHSCREEN_NT36536_SPI=m' "$d/touch.config"
mkdir "$work/module"
cp "$src"/*.[ch] "$work/module/"
printf 'obj-m := nt36536_ts.o\nnt36536_ts-y := nt36xxx.o nt36xxx_fw_update.o\n' >"$work/module/Kbuild"
make -s -C "$ko" ARCH=arm64 LLVM=1 W=1 M="$work/module" nt36xxx.o nt36xxx_fw_update.o \
	>"$work/build.log" 2>&1 || { cat "$work/build.log"; die "driver build failed"; }
# Only the two W=1 warnings the unpatched driver already has.
grep 'warning:' "$work/build.log" | sed -E 's/.*warning: //' | sort >"$work/warnings"
printf '%s\n' "variable 'name' set but not used [-Wunused-but-set-variable]" \
	"variable 'pen_battery' set but not used [-Wunused-but-set-variable]" | sort |
	cmp -s - "$work/warnings" || { cat "$work/build.log"; die "new build diagnostics"; }
make -s -C "$ko" ARCH=arm64 LLVM=1 KBUILD_MODPOST_WARN=1 M="$work/module" modules \
	>"$work/link.log" 2>&1 || { cat "$work/link.log"; die "module link failed"; }
mod="$work/module/nt36536_ts.ko"
readelf -h "$mod" | grep -q 'Machine:.*AArch64'
strings "$mod" >"$work/strings"
grep -qxF 'alias=of:N*T*Cnovatek,nt36675-spi' "$work/strings" || die "NT36675 alias missing"
grep -qxF 'alias=of:N*T*Cnovatek,NVT-ts-spi' "$work/strings" || die "NT36536 alias missing"
nm -u "$mod" | awk '{print $2}' | sort -u >"$work/symbols"
for api in __spi_register_driver spi_sync spi_setup request_firmware release_firmware sha256 \
	devm_gpiod_get devm_gpiod_get_optional gpiod_to_irq input_mt_init_slots \
	touchscreen_parse_properties touchscreen_report_pos devm_drm_panel_add_follower \
	device_get_match_data; do
	grep -qx "$api" "$work/symbols" || die "missing driver API $api"
done
if grep -E 'regulator_|regmap|spmi|ioremap|backlight|mipi_dsi|pinctrl_select|gpiod_direction_output' \
	"$work/symbols"; then
	die "unexpected rail, PMIC, display or pin control in the touch driver"
fi
allow='__this_module|__stack_chk_fail|usleep_range_state|_dev_err|_dev_warn|_dev_info|__dynamic_pr_debug|__dynamic_dev_dbg|_printk|__fortify_panic|__ubsan_handle_.*|__kasan_.*|__asan_.*|__tsan_.*'
grep -vxE "$allow" "$work/symbols" | sed 's/.*/EXPORT_SYMBOL(_GPL)?\\(&\\)/' >"$work/exports"
missing=$(grep -vxFf <(grep -rhoEf "$work/exports" "$KERNEL_SRC/drivers" "$KERNEL_SRC/kernel" \
	"$KERNEL_SRC/lib" "$KERNEL_SRC/mm" "$KERNEL_SRC/fs" "$KERNEL_SRC/crypto" \
	"$KERNEL_SRC/arch/arm64" --include='*.c' |
	sed -E 's/EXPORT_SYMBOL(_GPL)?\((.*)\)/\2/' | sort -u) <(grep -vxE "$allow" "$work/symbols") || true)
[[ -z $missing ]] || die "driver imports not exported: $missing"
echo "PASS ARM64 nt36536_ts.ko: links, every import exported, no rail/PMIC/display path"

baseline
echo "PASS Phase 6E host checks"
