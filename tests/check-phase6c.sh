#!/usr/bin/env bash
# Host-only. No boot target, live DT, device, transport or install step.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need python3 git dtc cc make ld.lld nm readelf
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$REPO_ROOT"
b=kernel/phase6b
c=kernel/phase6c
snapshot="$OUT_DIR/preserved-phase5h"
kbuild="$OUT_DIR/kbuild"
cmp "$snapshot/artifacts/config-berlna-stage1" "$kbuild/.config"
grep -qx '# CONFIG_DRM_MSM is not set' "$kbuild/.config"
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == 0c4e7e76fc3d54fdea38b6994f89443a24aa73b8 ]] ||
	die "expected the pinned Perpetua tree"
dtc -I dts -O dtb "$c/fixture.dts" -o "$work/fixture.dtb"
check=(python3 -I -B tests/test-phase6c.py "$OUT_DIR/firmware/effective/berlna-effective.dtb"
	"$SRC_DIR/lineage-kernel-sm7325" "$KERNEL_SRC" "$work")
"${check[@]}" generate
export ASAN_OPTIONS=detect_leaks=0
compiler=(cc -std=c11 -Wall -Werror -O1 -g -fsanitize=address,undefined
	-fno-sanitize-recover=all -I"$work" -I"$b" -I"$c" -Itests)
"${compiler[@]}" -Wextra "$b/pm7325b.c" "$c/panel.c" tests/phase6c.c -o "$work/trace"
"${compiler[@]}" tests/phase6c-pps.c -o "$work/pps"
"$work/pps"
"${check[@]}"

mkdir "$work/module"
cp "$b"/pm7325b.[ch] "$c"/{Kbuild,panel.[ch],linux-panel.c} "$work/commands.h" "$work/module/"
make -s -C "$kbuild" ARCH=arm64 LLVM=1 W=1 KCFLAGS=-Werror M="$work/module" berlna-panel-mock.o
obj="$work/module/berlna-panel-mock.o"
readelf -h "$obj" | grep 'Machine:.*AArch64'
nm -u "$obj" >"$work/symbols"
for api in __devm_drm_panel_alloc drm_mode_duplicate drm_mode_probed_add; do
	grep -q " $api$" "$work/symbols" || die "missing panel API $api"
done
if grep -E 'mipi_dsi_|drm_panel_add|driver_register|gpio|regulator_|backlight_|regmap_|spmi_|ioremap' "$work/symbols"; then
	die "unexpected transport, registration or hardware access"
fi
echo "PASS isolated ARM64 mock DRM panel, no registration or transport"
