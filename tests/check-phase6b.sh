#!/usr/bin/env bash
# Offline only. Uses an already prepared build tree and never builds a boot target.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="${DTSCHEMA_VENV:-$SRC_DIR/.venv}/bin:$PATH"
need cc
[[ $# == 0 || ($# == 1 && $1 == --model-only) ]] || die "usage: $0 [--model-only]"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
src="$REPO_ROOT/kernel/phase6b"
kbuild="$OUT_DIR/kbuild"
snapshot="$OUT_DIR/preserved-phase5h"
art="$snapshot/artifacts"
mkdir "$work/module"
cp "$src"/{Kbuild,pm7325b.[ch],linux.c} "$work/module/"

# UBSan plus ASan. No heap allocation in this test and no ptrace for LSan.
cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined \
	-fno-sanitize-recover=all -I"$src" "$src/pm7325b.c" "$REPO_ROOT/tests/phase6b.c" -o "$work/test"
ASAN_OPTIONS=detect_leaks=0 "$work/test"

if [[ ${1:-} == --model-only ]]; then
	exit 0
fi
need dtc dt-doc-validate dt-validate make ld.lld readelf nm python3 sha256sum
(cd "$snapshot" && printf '%s  SHA256SUMS.baseline\n' \
	ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd | sha256sum -c -)
(cd "$snapshot" && sha256sum --quiet -c SHA256SUMS.baseline)
echo "PASS pinned 5H manifest and all regular files"

# Refuse a stale configuration. Kbuild writes the external object only to scratch.
cmp "$art/config-berlna-stage1" "$kbuild/.config"
make -s -C "$kbuild" ARCH=arm64 LLVM=1 W=1 KCFLAGS=-Werror \
	M="$work/module" berlna-pm6-mock.o
obj="$work/module/berlna-pm6-mock.o"
readelf -h "$obj" | grep 'Machine:.*AArch64'
nm -u "$obj" >"$work/symbols"
for api in devm_regulator_register devm_backlight_device_register; do
	grep -q "$api" "$work/symbols" || die "missing Linux API: $api"
done
if grep -E 'regmap_|spmi_|iowrite|ioremap|regulator_(set_voltage|enable|disable)$' "$work/symbols"; then
	die "unexpected hardware access in mock object"
fi
echo "PASS ARM64 regulator/backlight object against prepared 5H config"

cp -r "$src/bindings" "$work/"
cp "$KERNEL_SRC/Documentation/devicetree/bindings/regulator/regulator.yaml" "$work/bindings/regulator/"
# dt-schema may emit findings with exit status 0. Require clean output.
clean() {
	if ! "$@" >"$work/output" 2>&1 || [[ -s "$work/output" ]]; then
		cat "$work/output" >&2
		die "failed: $1"
	fi
}
clean dt-doc-validate -u "$work/bindings" "$work/bindings"
clean dtc -I dts -O dtb "$src/fixture.dts" -o "$work/base.dtb"
validate=(dt-validate -s "$work/bindings" -l pm7325b)
clean "${validate[@]}" "$work/base.dtb"
# The dt-validate CLI suppresses required-property findings on disabled
# nodes. Use the validator directly so disabled fixtures must also be complete.
python3 -I -B - "$work" <<'PY'
from pathlib import Path
import copy
import dtschema
import sys

work = Path(sys.argv[1])
validator = dtschema.DTValidator([str(work / 'bindings')])
tree, = validator.decode_dtb((work / 'base.dtb').read_bytes())
w = 'backlight@fb00'
b = 'regulator@fd00'


def findings(name, node):
    node['$nodename'] = [name]
    errors = [e.message for e in validator.iter_errors(node, compatible_match=True)]
    # The cell schema restricts both bases. Also pin their order like linux.c.
    if name == w and node.get('reg') != [[0xfb00], [0xfc00]]:
        errors.append('WLED register order')
    return errors


for name in (b, w):
    errors = findings(name, tree[name])
    if errors:
        sys.exit(str(errors))
cases = [
    (w, 'reg', [[0xd800], [0xfc00]]), (w, 'reg', [[0xfc00], [0xfb00]]),
    (b, 'reg', [[0xfb00]]), (b, 'interrupts', [[3, 0xfd, 0, 1]]),
    (w, 'interrupts', [[3, 0xfb, 5, 3]]),
    (w, 'status', ['okay']), (b, 'status', ['okay']),
    (w, 'qcom,ovp-millivolt', 26500), (w, 'qcom,current-boost-limit', 1400),
    (w, 'qcom,current-limit-microamp', [27500]), (w, 'qcom,enabled-strings', [0, 1, 3]),
    (w, 'max-brightness', 4096), (w, 'default-brightness', 2048),
    (b, 'qcom,power-up-delay-ms', [4]), (b, 'qcom,power-down-delay-ms', [0]),
    (b, 'lab/regulator-min-microvolt', [[4400000]]),
    (b, 'ibb/regulator-max-microvolt', [[6100000]]),
    (b, 'ibb/regulator-always-on', True), (b, 'ibb', None), (b, 'lab', None),
    (w, 'qcom,ovp-millivolt', None), (b, 'status', None),
]
for name, path, value in cases:
    changed = copy.deepcopy(tree[name])
    target = changed
    *parents, key = path.split('/')
    for parent in parents:
        target = target[parent]
    if value is None:
        del target[key]
    else:
        target[key] = value
    if not findings(name, changed):
        sys.exit(f"accepted unsafe fixture change: {name}/{path}")
print(f"PASS fixture and {len(cases)} rejected mutations")
PY

control="$art/$DTB_NAME.dtb"
payload="$snapshot/UNSAFE-chainload-diag-5h/$DTB_NAME-payload.dtb"
clean dt-validate -s "$kbuild/Documentation/devicetree/bindings/processed-schema.json" \
	"$control" "$payload"
python3 -I -B - "$REPO_ROOT" "$control" "$payload" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path(sys.argv[1]) / 'scripts/host'))
import phase6a as gate
for index, name in enumerate(sys.argv[2:]):
    nodes = gate.flatten(gate.Fdt(gate.read_regular_file(Path(name))).root)
    gate.check_tree(nodes, bool(index))
    if any(b'pm7325b-lcdb' in n.get('compatible', b'') or
           b'pm7325b-wled' in n.get('compatible', b'') for n in nodes.values()):
        sys.exit("mock node leaked into 5H")
    # No new rail consumer in either tree, even one that votes the same voltage.
    rail = nodes[gate.SOC + "rsc@18200000/regulators-1/ldo10"]["phandle"]
    consumers = [(node, key) for node, props in nodes.items() for key, val in props.items()
                 if key.endswith("-supply") and val == rail]
    if consumers != [(gate.SOC + "phy@88e3000", "vdda-pll-supply")]:
        sys.exit("L10C ownership changed")
print("PASS both 5H trees, L10C exclusively assigned to USB PHY")
PY
