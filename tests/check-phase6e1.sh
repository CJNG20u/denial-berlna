#!/usr/bin/env bash
# Phase 6E.1 checks: driver lifecycle remediation. HOST ONLY: no device, no
# boot target, no flashing, no firmware beyond SYNTHETIC fixtures. All
# builds go to a fresh private temporary directory; the 5H kbuild and
# snapshot are only read and hash-verified, before and after.
#
#   KERNEL RUNTIME   two instrumented arm64 test kernels (KASAN, lockdep, debug
#                    objects, slab/page fault injection) run the KUnit suite
#                    against the real driver in QEMU, twice: 6E.1 must pass
#                    clean, 6E (0001 only) must be caught (KASAN UAF).
#   USERSPACE SIM    the shared report decoder on the host (ASan/UBSan).
#   STATIC/HOST      patches, production module, built-in config, firmware
#                    packaging with synthetic fixtures, shared-rail rules.
#
# Set PHASE6E1_SKIP_KUNIT=1 to skip the QEMU runs (they take minutes).
#
# PHASE6E1_TOUCHDIAG=1 (P8-T1): the FIXED driver also carries
# kernel/phase8/0006 (download diagnostics) and the tests 0008. The FIXED
# kernel then runs the lifecycle suite unchanged (0006 must not regress it)
# and, in a second QEMU boot, the nt36675_touchdiag suite. The LEGACY
# negative control is skipped: it carries neither patch.
#
# EVIDENCE (review R1): whatever the outcome, the transcripts, build logs,
# inputs' SHA-256 and tool versions are kept in a private, timestamped
# directory, $OUT_DIR/phase6e1-runs/, outside the repository. Its RESULT
# file holds the exit status. Never commit it; cite its SHA256SUMS digest.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need python3 git cc cpp dtc make clang ld.lld nm readelf sha256sum patch qemu-system-aarch64 cpio
work=$(mktemp -d "${TMPDIR:-/tmp}/phase6e1.XXXXXXXX")
work=$(realpath "$work")
cd "$REPO_ROOT"
head=$(git rev-parse HEAD)
dirty=$(git status --porcelain --untracked-files=no | wc -l)
runs=$(realpath -m "$OUT_DIR/phase6e1-runs")
[[ $runs != "$(realpath "$REPO_ROOT")"/* ]] || die "evidence directory inside the repository"
evidence="$runs/$(date -u +%Y%m%dT%H%M%SZ)-${head:0:12}$(dirty_suffix $((dirty)))"
mkdir -p -m 700 "$runs"
mkdir -m 700 "$evidence"
# Keep the evidence, then remove the scratch tree, on every exit path.
keep_evidence() {
	local rc=$?
	trap - EXIT
	set +e
	exec >&3 2>&4
	wait "$teepid" 2>/dev/null
	cp -p "$work"/logs/* "$evidence"/ 2>/dev/null
	cp -p "$work/fixtures" "$work/link.log" "$evidence"/ 2>/dev/null
	printf 'rc=%s\nverdict=%s\nfinished=%s\n' "$rc" \
		"$( ((rc)) && echo FAIL || echo PASS)" "$(date -u +%FT%TZ)" >"$evidence/RESULT"
	(cd "$evidence" && find . -maxdepth 1 -type f ! -name SHA256SUMS -printf '%P\n' |
		LC_ALL=C sort | xargs -r sha256sum >SHA256SUMS)
	chmod -R go-rwx "$evidence"
	echo "Evidence: $evidence (rc=$rc, SHA256SUMS $(sha256sum "$evidence/SHA256SUMS" | cut -c1-16))"
	rm -rf -- "$work"
	exit "$rc"
}
exec 3>&1 4>&2
mkdir "$work/logs"
exec > >(tee "$work/logs/runner.log") 2>&1
teepid=$!
trap keep_evidence EXIT
trap 'exit 1' HUP INT TERM
d6e=kernel/phase6e
d=kernel/phase6e1
snapshot="$OUT_DIR/preserved-phase5h"
image="$snapshot/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
ko="$work/module-kbuild"
logs="$work/logs"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
drv=drivers/input/touchscreen/nt36536
binding=Documentation/devicetree/bindings/input/touchscreen/novatek,nvt-ts-spi.yaml
p1="$d6e/0001-input-nt36536-add-berlna-nt36675-variant.patch"
p2="$d/0002-input-nt36536-lifecycle-hardening.patch"
p3="$d/0003-input-nt36536-kunit-lifecycle-tests.patch"
touchdiag=${PHASE6E1_TOUCHDIAG:-0}
[[ $touchdiag == 0 || $touchdiag == 1 ]] || die "PHASE6E1_TOUCHDIAG must be 0 or 1"
p6=kernel/phase8/0006-berlna-nt36675-touch-diag.patch
p8=kernel/phase8/0008-nt36536-kunit-touchdiag-tests.patch
# PHASE6E1_TOUCHCRC=1 (P8-T2, needs TOUCHDIAG): the FIXED driver also
# carries 0009 (golden CRCs from the image header) and the tests 0010 (the
# emulated NT36675 hardware CRC check, one more touchdiag case).
touchcrc=${PHASE6E1_TOUCHCRC:-0}
[[ $touchcrc == 0 || $touchcrc == 1 ]] || die "PHASE6E1_TOUCHCRC must be 0 or 1"
((!touchcrc || touchdiag)) || die "PHASE6E1_TOUCHCRC requires PHASE6E1_TOUCHDIAG=1"
p9=kernel/phase8/0009-berlna-nt36675-header-golden-crc.patch
p10=kernel/phase8/0010-nt36536-kunit-hw-crc-model.patch
fixcrc=() testcrc=()
((touchcrc)) && fixcrc=("$p9") testcrc=("$p10")
diagmode=TOUCHDIAG
((touchcrc)) && diagmode=TOUCHCRC
production=d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538

baseline() {
	(cd "$snapshot" && printf '%s  SHA256SUMS.baseline\n' \
		ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd | sha256sum -c --quiet -)
	(cd "$snapshot" && sha256sum --quiet -c SHA256SUMS.baseline)
	printf '%s  %s\n' f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1 "$image" |
		sha256sum -c --quiet -
	echo "PASS 5H manifest, all regular files and image SHA-256"
}
# Reproducibility: everything this run depends on, by hash or version.
{
	echo "repo_head=$head"
	echo "repo_tracked_changes=$dirty"
	echo "perpetua_pinned=$pinned"
	echo "perpetua_head=$(git -C "$KERNEL_SRC" rev-parse HEAD)"
	echo "phase6e1_skip_kunit=${PHASE6E1_SKIP_KUNIT:-0}"
	echo "phase6e1_touchdiag=$touchdiag"
	echo "phase6e1_touchcrc=$touchcrc"
	for x in "$p1" "$p2" "$p3" "$p6" "$p8" "$p9" "$p10" "$d/kunit.config" "$d/touch-builtin.config" \
		kernel/phase6d/display.config scripts/host/phase6e1.py \
		scripts/host/touch-firmware-pack.py tests/phase6e1.c tests/test-phase6e1.py "$0"; do
		echo "sha256 $(sha256sum "$x" | cut -d' ' -f1) $x"
	done
	echo "sha256 $(sha256sum "$snapshot/artifacts/config-berlna-stage1" | cut -d' ' -f1) 5H config-berlna-stage1"
	for tool in clang ld.lld make qemu-system-aarch64 dtc python3 cc; do
		echo "tool $tool: $("$tool" --version 2>&1 | head -1)"
	done
} >"$logs/INPUTS"
baseline
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == "$pinned" ]] || die "expected the pinned Perpetua tree"
for protected in "$OUT_DIR" "$KERNEL_SRC" "$REPO_ROOT"; do
	[[ $work != "$(realpath "$protected")/"* ]] || die "use a separate TMPDIR for scratch builds"
done

# Nothing bootable references 6E or 6E.1; no firmware image is tracked.
if grep -rlnE 'phase6e|berlna-touch|nt36675|nvt-kunit' device scripts/*.sh kernel/patches kernel/configs; then
	die "touch candidate leaked into a bootable path"
fi
if git ls-files | grep -iE '\.(bin|fw|img|cpio)$' | grep -iE 'novatek|nt366|touch|kunit'; then
	die "firmware or archive tracked"
fi

# 1. Patches: 0001+0002 (driver), +0003 (tests); 0001+0003 (the 6E driver
#    under the same tests). Applied to the pinned upstream driver.
tree() { # name patches...
	local t="$work/$1"; shift
	mkdir -p "$t"
	git -C "$KERNEL_SRC" archive "$pinned" "$drv" "$binding" | tar -x -C "$t"
	for p; do patch -s --batch --fuzz=0 -d "$t" -p1 <"$p" || die "$p does not apply"; done
}
if ((touchdiag)); then
	tree fixed "$p1" "$p2" "$p6" "${fixcrc[@]}"
	tree tested "$p1" "$p2" "$p6" "${fixcrc[@]}" "$p3" "$p8" "${testcrc[@]}"
	grep -E '^\+\+\+ ' "$p10" | grep -vE '/nt36xxx_kunit\.c$' && die "0010 touches more than the tests"
	grep -E '^\+\+\+ ' "$p9" | grep -vE '/nt36xxx(\.c|_fw_update\.c|\.h)$' && die "0009 touches more than the driver"
	grep -E '^\+\+\+ ' "$p8" | grep -vE '/nt36xxx_kunit\.(c|dtso)$' && die "0008 touches more than the tests"
	grep -E '^\+\+\+ ' "$p6" | grep -vE '/nt36xxx(_fw_update\.c|\.h)$' && die "0006 touches more than the download path"
else
	tree fixed "$p1" "$p2"
	tree tested "$p1" "$p2" "$p3"
fi
tree legacy "$p1" "$p3"
tree e6 "$p1"
f="$work/fixed/$drv"
# The test patch leaves both drivers exactly as they are.
for x in nt36xxx.c nt36xxx.h nt36xxx_fw_update.c nt36xxx_report.h nt36xxx_mem_map.h; do
	cmp -s "$work/tested/$drv/$x" "$f/$x" || die "0003 changed $x"
	cmp -s "$work/legacy/$drv/$x" "$work/e6/$drv/$x" || die "0003 changed 6E $x"
done
if ((touchdiag)); then
	# The tested test files are the 6E test files plus 0008, nothing else.
	cp -a "$work/legacy" "$work/legacy-0008"
	for p in "$p8" "${testcrc[@]}"; do
		patch -s --batch --fuzz=0 -d "$work/legacy-0008" -p1 <"$p" || die "$p does not apply"
	done
	for x in nt36xxx_kunit.c nt36xxx_kunit.dtso; do
		cmp -s "$work/tested/$drv/$x" "$work/legacy-0008/$drv/$x" || die "test file $x differs"
	done
else
	cmp -s "$work/tested/$drv/nt36xxx_kunit.c" "$work/legacy/$drv/nt36xxx_kunit.c"
fi
# R3: the test option is never on by default (not even KUNIT_ALL_TESTS),
# and only the KUnit fragment may enable it or KUnit itself.
python3 -I - "$work/tested/$drv/Kconfig" <<'PYKCONFIG' || die "R3: KUnit option has a default"
import re, sys
s = open(sys.argv[1]).read()
block = re.search(r"config TOUCHSCREEN_NT36536_KUNIT_TEST\n(.*?)\n\s*help\n", s, re.S)[1]
assert not re.search(r"^\s*default\b", block, re.M) and "KUNIT_ALL_TESTS" not in block
PYKCONFIG
if git ls-files -- kernel device | grep -vx "$d/kunit.config" |
	xargs -r grep -lE '^CONFIG_(TOUCHSCREEN_NT36536_KUNIT_TEST|KUNIT|FAULT_INJECTION)=[ym]'; then
	die "R3: a test option is enabled outside the KUnit fragment"
fi
# 0003 adds test files and Kconfig/Makefile entries only.
if grep -E '^\+\+\+ ' "$p3" | grep -vE 'nt36xxx_kunit\.(c|dtso)$|/Kconfig$|/Makefile$'; then
	die "0003 touches driver code"
fi

# Static remediation invariants of the 6E.1 driver.
if grep -inE 'erase|flash_write|write_flash|program_flash' "$f"/*.c; then die "flash path"; fi
grep -q 'pen_switch_lock' "$f"/*.[ch] && die "L4: pen_switch_lock still present"
grep -qE '^#define NVT_ID_ATTEMPTS[[:space:]]+3$' "$f/nt36xxx.h" || die "R2: bounded identification"
grep -qE '^static (bool|uint8_t) (bTouchIsAwake|recovery_cnt)' "$f/nt36xxx.c" && die "L3: lifecycle globals"
python3 -I - "$f/nt36xxx.c" "$f/nt36xxx_fw_update.c" <<'PY' || die "M1/L2 structure"
import re, sys
s, fw = (open(path).read() for path in sys.argv[1:])
# Match the actual receiver, regardless of indentation or line wrapping.
def code(text):
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
s, fw = code(s), code(fw)
drives = re.findall(r"\bgpiod_(?:set_value\w*|direction_output\w*)\s*\(", s + fw)
guarded = re.findall(r"if\s*\(\s*!(\w+)->variant->reset_asis\s*\)\s*"
                     r"gpiod_set_value_cansleep\(\1->reset_gpio,\s*0\);", s)
assert len(drives) == len(guarded) == 1, (drives, guarded)
assert re.search(r"->reset_asis\s*\?\s*GPIOD_ASIS\s*:\s*GPIOD_OUT_HIGH", s)
assert re.search(r"nt36675_variant = \{.*?\.reset_asis = true,", s, re.S)
# The per-download parser map is the sole manually owned allocation.
assert not re.search(r"\b(?:kfree|kvfree|devm_kfree)\s*\(", s)
assert re.findall(r"\bkfree\s*\(([^)]*)\)", fw) == ["bin_map"]
assert "bin_map = kcalloc(" in fw and "devm_" not in fw
def body(sig):
    i = s.index(sig); j = s.index("\n{", i); depth = 0
    for k in range(j + 1, len(s)):
        depth += {"{": 1, "}": -1}.get(s[k], 0)
        if depth == 0:
            return s[j:k + 1]
probe = body("static int32_t nvt_ts_probe(")
for ptr, size in (("data", "sizeof(*data)"), ("data->xbuf", "NVT_XBUF_LEN"),
                  ("data->rbuf", "NVT_READ_LEN"), ("data->fwbuf", "NVT_XBUF_LEN")):
    allocation = f"{ptr} = devm_kzalloc(dev, {size}, GFP_KERNEL);"
    assert probe.index(allocation) < probe.index("nvt_release_claim")
assert re.search(r"devm_request_threaded_irq\([^;]*?\bIRQF_ONESHOT\s*\|\s*IRQF_NO_AUTOEN\s*,", probe)
# M1: no SPI, reset, sleep or firmware in probe; follower errors returned.
for bad in ("CTP_SPI_", "nvt_eng_reset", "nvt_bootloader_reset", "msleep", "wait_event",
            "nvt_update_firmware", "nvt_ts_check_chip_ver_trim"):
    assert bad not in probe, bad
assert re.search(r"ret = devm_drm_panel_add_follower\(.*?\);\s*if \(ret\)\s*return dev_err_probe", probe, re.S)
assert probe.index("devm_drm_panel_add_follower") < probe.index("nvt_quiesce")
# L2: one frame read per interrupt, recovery on that frame.
assert "nvt_handle_frame();" in body("static irqreturn_t nvt_ts_work_func(")
irq = body("static void nvt_handle_frame(")
assert irq.count("CTP_SPI_READ(") == 1, irq.count("CTP_SPI_READ(")
assert "nvt_wdt_fw_recovery(point_data)" in irq and "nvt_fw_recovery(point_data)" in irq
# L5: a failed recovery download disables the interrupt from the thread.
assert "nvt_irq_disable_nosync" in irq
print("PASS static: devres-only state, no probe SPI/busy-wait, one frame read per IRQ")
PY
echo "PASS 0002 and 0003 apply to pinned Perpetua on 0001; 0003 is test-only"

# 2. USERSPACE SIMULATION: the report decoder, 6E.1 against 6E (L1).
export ASAN_OPTIONS=detect_leaks=0
for t in fixed legacy; do
	def=; [[ $t == legacy ]] && def=-DNVT_6E
	cc -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
		$def -I"$work/$t/$drv" tests/phase6e1.c -o "$work/decode-$t"
	"$work/decode-$t"
done
cc -std=c11 -O1 -I"$work/legacy/$drv" tests/phase6e1.c -o "$work/decode-x"
"$work/decode-x" >/dev/null 2>&1 && die "the 6E decoder passed the 6E.1 edge rule"
echo "PASS userspace decoder simulation: stock edge clamped (6E.1), dropped (6E)"

# 3. Build from a private archive of the exact commit. Each variant gets
# its own driver sources and O= directory. Nothing in a persistent tree is
# replaced, even on failure, interruption or a subsequent --skip run.
src="$work/src"
mkdir "$src" "$ko"
git -C "$KERNEL_SRC" archive "$pinned" | tar -x -C "$src"
cp "$work/fixed/$binding" "$src/$binding"
cp -r "$f/." "$src/$drv/"
build() {
	local source=$1 output=$2 log=$3
	shift 3
	make -s -C "$source" O="$output" ARCH=arm64 LLVM=1 -j"$(nproc)" "$@" >"$logs/$log" 2>&1 ||
		{ tail -60 "$logs/$log"; die "build failed ($log)"; }
	if grep -Ei 'warning:|error:' "$logs/$log"; then die "build diagnostics ($log)"; fi
}
# Merge by symbol so olddefconfig sees each choice once. Validate both
# enabled and disabled options against the resulting .config.
check_config() {
	python3 -I - "$@" <<'PYCONFIG'
import re, sys
def config(path):
    result = {}
    with open(path) as stream:
        for line in stream:
            m = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line.strip())
            if m:
                result[m[1] or m[3]] = m[2] if m[1] else "n"
    return result
actual = config(sys.argv[1])
for path in sys.argv[2:]:
    for key, want in config(path).items():
        if actual.get(key, "n") != want:
            sys.exit(f"{key} expected {want}, got {actual.get(key)}")
PYCONFIG
}
configure() {
	local obj=$1
	shift
	ARCH=arm64 "$src/scripts/kconfig/merge_config.sh" -m -O "$obj" \
		"$snapshot/artifacts/config-berlna-stage1" kernel/phase6d/display.config "$@" \
		>"$logs/merge-${obj##*/}" 2>&1 || { cat "$logs/merge-${obj##*/}"; die "merge failed"; }
	build "$src" "$obj" "config-${obj##*/}" olddefconfig
	check_config "$obj/.config" kernel/phase6d/display.config "$@"
}
configure "$ko"
python3 -I -B scripts/host/phase6e1.py production-config "$ko/.config"
build "$src" "$ko" prepare-module modules_prepare
mkdir "$work/module"
cp "$f"/*.[ch] "$work/module/"
printf 'obj-m := nt36536_ts.o\nnt36536_ts-y := nt36xxx.o nt36xxx_fw_update.o\n' >"$work/module/Kbuild"
build "$src" "$ko" build-module W=1 KCFLAGS=-Werror M="$work/module" nt36xxx.o nt36xxx_fw_update.o
make -s -C "$ko" ARCH=arm64 LLVM=1 KBUILD_MODPOST_WARN=1 M="$work/module" modules \
	>"$work/link.log" 2>&1 || { cat "$work/link.log"; die "module link failed"; }
mod="$work/module/nt36536_ts.ko"
readelf -h "$mod" | grep 'Machine:.*AArch64'
nm "$mod" | grep -i kunit && die "test hook in the production module"
nm -u "$mod" | awk '{print $2}' | sort -u >"$work/symbols"
for api in devm_drm_panel_add_follower devm_request_threaded_irq devm_alloc_workqueue_noprof \
	__devm_add_action cancel_work_sync dev_err_probe disable_irq_nosync sha256 request_firmware; do
	grep -qx "$api" "$work/symbols" || die "missing driver API $api"
done
grep -qx kfree "$work/symbols" || die "missing parser map release"
for gone in free_irq destroy_workqueue request_threaded_irq input_free_device; do
	grep -qx "$gone" "$work/symbols" && die "manual lifetime call $gone remains"
done
if grep -E 'regulator_|regmap|spmi|ioremap|backlight|mipi_dsi|pinctrl_select|gpiod_direction_output' \
	"$work/symbols"; then
	die "rail, PMIC, display or pin control in the touch driver"
fi
# modules_prepare has no Module.symvers. Check imports against the pinned
# source, including the generated dev_printk exports in drivers/base/core.c.
grep -rhoE --include='*.c' --include='*.S' 'EXPORT_SYMBOL(_GPL)?\([a-zA-Z0-9_]+\)' \
	"$src"/{drivers,kernel,lib,mm,fs,crypto,arch/arm64} |
	cut -d'(' -f2 | cut -d')' -f1 >"$work/exports"
sed -nE 's/^define_dev_printk_level\(([^,]+),.*/\1/p' "$src/drivers/base/core.c" >>"$work/exports"
sort -u -o "$work/exports" "$work/exports"
missing=$(comm -23 "$work/symbols" "$work/exports")
[[ -z $missing ]] || die "unexported imports: $missing"
echo "PASS ARM64 production module: W=1 clean, source exports checked, no test hooks"

# Built-in configuration (M2): the fragment over the 6D configuration,
# resolved and the touch stack compiled built-in, in its own tree.
bk="$work/builtin-kbuild"
mkdir "$bk"
configure "$bk" "$d/touch-builtin.config"
python3 -I -B scripts/host/phase6e1.py production-config "$bk/.config"
build "$src" "$bk" prepare-builtin prepare
build "$src" "$bk" builtin "$drv/" drivers/spi/ drivers/dma/qcom/
for o in "$drv/built-in.a" drivers/spi/spi-geni-qcom.o drivers/dma/qcom/gpi.o; do
	[[ -s $bk/$o ]] || die "missing built-in object $o"
done
nm "$bk/$drv"/*.o >"$work/builtin-symbols"
grep -qE ' [tT] nvt_ts_probe$' "$work/builtin-symbols" || die "probe not built in"
grep -qi kunit "$work/builtin-symbols" && die "test hook in the built-in object"
echo "PASS built-in configuration: touch, GENI SPI and GPI DMA resolve =y and compile built in"

# 4. Private firmware packaging, SYNTHETIC fixtures only.
fx="$work/fixture-data"
python3 -I -B scripts/host/phase6e1.py fixtures "$fx" >"$work/fixtures"
cat "$work/fixtures"
grep -q "$production" "$work/fixtures" && die "a fixture equals the production image"
grep -q "^PINNED = \"$production\"$" scripts/host/touch-firmware-pack.py || die "packer digest"
python3 -I - "$f/nt36xxx.c" "$production" <<'PY' || die "driver digest differs from the packer"
import re, sys
s = open(sys.argv[1]).read()
body = re.search(r"nt36675_berlna_tm_sha256\[32\] = \{(.*?)\};", s, re.S).group(1)
assert "".join("%02x" % int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})", body)) == sys.argv[2]
PY
pk="python3 -I -B scripts/host/touch-firmware-pack.py"
a="$fx/novatek/nvt-kunit-a.bin"
h=$(sha256sum "$a" | cut -d' ' -f1)
mkdir "$work/pack"
$pk pack "$a" "$work/pack/fw.cpio" --fixture "$h"
$pk verify "$work/pack/fw.cpio" --fixture "$h"
grep -qx 'kind: SYNTHETIC TEST FIXTURE' "$work/pack/fw.cpio.manifest"
(cd "$work/pack" && mkdir x && cd x && cpio -idm --quiet <../fw.cpio &&
	[[ $(stat -c %a lib/firmware/novatek/novatek_ts-NT36675-21061805-603a-berlna.bin) == 444 ]] &&
	cmp -s lib/firmware/novatek/novatek_ts-NT36675-21061805-603a-berlna.bin "$a")
$pk pack "$a" "$work/pack/again.cpio" --fixture "$h" >/dev/null
cmp -s "$work/pack/fw.cpio" "$work/pack/again.cpio" || die "packing is not deterministic"
refuse() { # why args...
	local why=$1; shift
	if $pk "$@" >"$work/refuse" 2>&1 || ! grep -q 'REFUSED' "$work/refuse"; then
		cat "$work/refuse"; die "packer accepted: $why"
	fi
}
ln -s "$a" "$work/pack/link.bin"
cp "$a" "$work/pack/big.bin"; head -c 2000000 /dev/zero >>"$work/pack/big.bin"
cp "$work/pack/fw.cpio" "$work/pack/bad.cpio"
python3 -I - "$work/pack/bad.cpio" <<'PYCORRUPT'
from pathlib import Path
import sys
path = Path(sys.argv[1])
data = bytearray(path.read_bytes())
data[1000] ^= 1
path.write_bytes(data)
PYCORRUPT
refuse "overwrite" pack "$a" "$work/pack/fw.cpio" --fixture "$h"
refuse "wrong digest" pack "$a" "$work/pack/w.cpio" --fixture "$(printf '0%.0s' {1..64})"
refuse "fixture in production mode" pack "$a" "$work/pack/p.cpio"
refuse "production digest as fixture" pack "$a" "$work/pack/q.cpio" --fixture "$production"
refuse "symlink input" pack "$work/pack/link.bin" "$work/pack/l.cpio" --fixture "$h"
refuse "oversize input" pack "$work/pack/big.bin" "$work/pack/b.cpio" --fixture "$h"
refuse "output in the repository" pack "$a" "$REPO_ROOT/reports/x.cpio" --fixture "$h"
refuse "input in the repository" pack "$REPO_ROOT/README.md" "$work/pack/r.cpio" --fixture "$h"
refuse "corrupted archive" verify "$work/pack/bad.cpio" --fixture "$h"
[[ ! -e $REPO_ROOT/reports/x.cpio ]] || die "archive written into the repository"
echo "PASS firmware packaging with synthetic fixtures: deterministic, hash-verified, 9 refusals"

# 5. Shared rails (M4): the 6E candidate DT keeps L10C/L6B ownership rules.
cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
	-I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna -I kernel/phase6d \
	-I "$d6e" "$d6e/candidate.dts" -o "$work/candidate.pp"
dtc -q -I dts -O dtb -o "$work/candidate.dtb" "$work/candidate.pp"
python3 -I -B scripts/host/phase6e1.py rails "$work/candidate.dtb"

# 6. KERNEL RUNTIME: the KUnit lifecycle suite in an instrumented kernel.
if [[ ${PHASE6E1_SKIP_KUNIT:-0} == 1 ]]; then
	echo "SKIP KUnit runtime (PHASE6E1_SKIP_KUNIT=1)"
else
	runs="tested:FIXED legacy:LEGACY"
	((touchdiag)) && runs=tested:FIXED
	for run in $runs; do
		mode=${run#*:}
		kb="$work/kunit-$mode"
		tree="$work/${run%%:*}"
		mkdir "$kb"
		# Hard-link only immutable upstream files. The driver (including
		# test Kconfig/Makefile) is already installed before allnoconfig.
		cp -al --update=none "$src/." "$tree/"
		cp "$d/kunit.config" "$kb/frag.config"
		printf 'CONFIG_EXTRA_FIRMWARE_DIR="%s"\n' "$fx" >>"$kb/frag.config"
		# P8-T1: the larger synthetic image for the touchdiag suite.
		((touchdiag)) && sed -i 's#^CONFIG_EXTRA_FIRMWARE="\(.*\)"$#CONFIG_EXTRA_FIRMWARE="\1 novatek/nvt-kunit-big.bin"#' "$kb/frag.config"
		echo "Building isolated KUnit kernel ($mode)"
		build "$tree" "$kb" "config-$mode" KCONFIG_ALLCONFIG="$kb/frag.config" allnoconfig
		check_config "$kb/.config" "$kb/frag.config"
		# Negative control: the guard refuses the test kernel's own config.
		python3 -I -B scripts/host/phase6e1.py production-config "$kb/.config" >/dev/null 2>&1 &&
			die "production-config accepted a KUnit configuration"
		cp "$kb/.config" "$logs/kunit-$mode.config"
		build "$tree" "$kb" "build-$mode" Image
		timeout 2400 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 2048 -nographic -no-reboot \
			-nic none -kernel "$kb/arch/arm64/boot/Image" -append "console=ttyAMA0 \
kunit.filter_glob=nt36675_lifecycle kunit_shutdown=poweroff panic=-1 kasan_multi_shot" \
			>"$logs/kunit-$mode.log" 2>&1 || { tail -40 "$logs/kunit-$mode.log"; die "QEMU failed ($mode)"; }
		python3 -I -B tests/test-phase6e1.py "$logs/kunit-$mode.log" "$mode" ||
			{ grep -E 'FAILED|not ok|BUG:|WARNING:|Expected |actual |allocation faults|panic' "$logs/kunit-$mode.log"; die "KTAP failure"; }
		if ((touchdiag)) && [[ $mode == FIXED ]]; then
			timeout 2400 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 2048 -nographic -no-reboot \
				-nic none -kernel "$kb/arch/arm64/boot/Image" -append "console=ttyAMA0 \
kunit.filter_glob=nt36675_touchdiag kunit_shutdown=poweroff panic=-1 kasan_multi_shot" \
				>"$logs/kunit-TOUCHDIAG.log" 2>&1 || { tail -40 "$logs/kunit-TOUCHDIAG.log"; die "QEMU failed (TOUCHDIAG)"; }
			python3 -I -B tests/test-phase6e1.py "$logs/kunit-TOUCHDIAG.log" "$diagmode" ||
				{ grep -E 'FAILED|not ok|BUG:|WARNING:|Expected |actual |BERLNA-TOUCH|panic' "$logs/kunit-TOUCHDIAG.log"; die "KTAP failure ($diagmode)"; }
			grep -c 'BERLNA-TOUCH verify part=' "$logs/kunit-TOUCHDIAG.log" | sed 's/^/readback lines: /'
			if ((touchcrc)); then
				# 0009 on the fixture: the header CRCs are the big-endian ones.
				grep -q 'BERLNA-TOUCH golden part=0 header=0x6DC1A8D2 computed-be=0x6DC1A8D2 match' "$logs/kunit-TOUCHDIAG.log" &&
					grep -q 'BERLNA-TOUCH golden part=1 header=0x227A15C8 computed-be=0x227A15C8 match' "$logs/kunit-TOUCHDIAG.log" ||
					die "0009 golden lines missing ($diagmode)"
				grep -q 'BERLNA-TOUCH golden .* differ' "$logs/kunit-TOUCHDIAG.log" && die "golden CRC differs ($diagmode)"
				echo "PASS 0009 golden CRC lines: header = big-endian computation"
			fi
		fi
	done
	echo "PASS production-config guard refused every KUnit configuration ($runs)"
fi

baseline
echo "PASS Phase 6E.1 host checks"
