#!/usr/bin/env bash
# Phase 6F host checks: Adreno 642L candidate. HOST ONLY: no device, boot
# target, flashing or firmware. The 5H snapshot is only read and hash-checked,
# before and after. Builds go to a fresh private scratch tree.
#
#   SOURCES   pinned Perpetua facts the candidate relies on, and the code paths
#             behind findings F1 (unknown fuse), F2 (no fuse) and F3 (no zap)
#   STOCK     the private effective stock DT agrees (chip, IRQs, GMU, PAS,
#             ZAP carve-out, fuse cell, every power-level bin)
#   DT        candidate = 5H board + GPU delta; invariants; unsafe mutations;
#             upstream schema
#   BUILD     5H config + kernel/phase6f/gpu.config resolves and links a full
#             ARM64 Image; GPU, GPUCC, PAS and zap loader are built in, KMS is
#             not, and no firmware is embedded
#
# EVIDENCE: transcripts, configs, input hashes and tool versions are kept in
# $OUT_DIR/phase6f-runs/<UTC>-<commit>/ (private; never commit; cite
# SHA256SUMS). Set PHASE6F_SKIP_BUILD=1 to skip the Image build.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
export PATH="$TOOLS_PREFIX/usr/bin:${DTSCHEMA_VENV:-$SRC_DIR/.venv}/bin:$PATH"
need python3 git cpp dtc dt-validate make clang ld.lld nm sha256sum
work=$(mktemp -d "${TMPDIR:-/tmp}/phase6f.XXXXXXXX")
work=$(realpath "$work")
cd "$REPO_ROOT"
head=$(git rev-parse HEAD)
dirty=$(git status --porcelain --untracked-files=no | wc -l)
untracked=$(git status --porcelain -- kernel/phase6f scripts/host/phase6f.py tests/check-phase6f.sh |
	grep -c '^??' || true)
runs=$(realpath -m "$OUT_DIR/phase6f-runs")
[[ $runs != "$(realpath "$REPO_ROOT")"/* ]] || die "evidence directory inside the repository"
evidence="$runs/$(date -u +%Y%m%dT%H%M%SZ)-${head:0:12}$( ((dirty + untracked)) && echo -dirty)"
mkdir -p -m 700 "$runs"
mkdir -m 700 "$evidence"
keep_evidence() {
	local rc=$?
	trap - EXIT
	set +e
	exec >&3 2>&4
	wait "$teepid" 2>/dev/null
	cp -p "$work"/logs/* "$evidence"/ 2>/dev/null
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
logs="$work/logs"
exec > >(tee "$logs/runner.log") 2>&1
teepid=$!
trap keep_evidence EXIT
trap 'exit 1' HUP INT TERM

d=kernel/phase6f
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
snapshot="$OUT_DIR/preserved-phase5h"
art="$snapshot/artifacts"
image="$snapshot/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
stock="$OUT_DIR/device-backup/analysis/dt_a/berlna-effective.dtb"
py="python3 -I -B scripts/host/phase6f.py"

baseline() {
	(cd "$snapshot" && printf '%s  SHA256SUMS.baseline\n' \
		ce6b14ddaa0b2bc73ec394daf16956edf034517465ab7ab4df5b7bc43dde2cbd | sha256sum -c --quiet -)
	(cd "$snapshot" && sha256sum --quiet -c SHA256SUMS.baseline)
	printf '%s  %s\n' f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1 "$image" |
		sha256sum -c --quiet -
	echo "PASS 5H manifest, all regular files and image SHA-256"
}
{
	echo "repo_head=$head"
	echo "repo_tracked_changes=$dirty"
	echo "phase6f_untracked=$untracked"
	echo "perpetua_pinned=$pinned"
	echo "perpetua_head=$(git -C "$KERNEL_SRC" rev-parse HEAD)"
	echo "phase6f_skip_build=${PHASE6F_SKIP_BUILD:-0}"
	for x in "$d"/* scripts/host/phase6f.py scripts/host/gpu-firmware.py scripts/host/phase6a.py scripts/host/phase6e1.py \
		device/berlna/sm7325-motorola-berlna.dts "$0"; do
		echo "sha256 $(sha256sum "$x" | cut -d' ' -f1) $x"
	done
	echo "sha256 $(sha256sum "$art/config-berlna-stage1" | cut -d' ' -f1) 5H config-berlna-stage1"
	echo "sha256 $(sha256sum "$stock" | cut -d' ' -f1) private stock DTB"
	for tool in clang ld.lld make dtc dt-validate python3; do
		echo "tool $tool: $("$tool" --version 2>&1 | head -1)"
	done
} >"$logs/INPUTS"
baseline
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == "$pinned" ]] || die "expected the pinned Perpetua tree"
for protected in "$OUT_DIR" "$KERNEL_SRC" "$REPO_ROOT"; do
	[[ $work != "$(realpath "$protected")/"* ]] || die "use a separate TMPDIR for scratch builds"
done
[[ -f $stock ]] || die "the private stock DTB is required"

# Nothing bootable references 6F; no GPU firmware is tracked.
if grep -rlnE 'phase6f|berlna-gpu|separate_gpu_kms' device scripts/*.sh kernel/patches kernel/configs; then
	die "6F candidate leaked into a bootable path"
fi
if git ls-files | grep -iE '\.(mbn|mdt|b[0-9]{2}|fw)$|a6[0-9]{2}_(zap|sqe|gmu)'; then
	die "GPU firmware tracked"
fi
# The display and touch candidates keep the GPU off (audit L10).
grep -q 'GPU, touch and storage stay disabled' kernel/phase6d/berlna-display.dtsi
if grep -nE '&gpu|&gmu|separate_gpu' kernel/phase6d/*.dts* kernel/phase6e/*.dts*; then
	die "a display or touch candidate touches the GPU"
fi

# 1. SOURCES and STOCK.
for f in drivers/gpu/drm/msm/adreno/a6xx_catalog.c drivers/gpu/drm/msm/adreno/a6xx_gpu.c \
	drivers/gpu/drm/msm/adreno/adreno_gpu.c arch/arm64/boot/dts/qcom/kodiak.dtsi; do
	git -C "$KERNEL_SRC" show "$pinned:$f" >"$work/${f##*/}"
done
$py sources "$work"/{a6xx_catalog.c,a6xx_gpu.c,adreno_gpu.c,kodiak.dtsi}
$py stock "$stock"
# The device's own signed GPU firmware (private copy from the official
# T1RMS33.1-110-17-12 package; see reports/phase-6f-progress.md).
fwdir="$OUT_DIR/phase6f-firmware/image"
if [[ -d $fwdir ]]; then
	python3 -I -B scripts/host/gpu-firmware.py zap "$fwdir"
	python3 -I -B scripts/host/gpu-firmware.py microcode "$fwdir"
else
	echo "SKIP stock GPU firmware: no private copy at \$OUT_DIR/phase6f-firmware"
fi

# 2. DT: the scratch base equals the 5H control DTB byte for byte.
dts() {
	cpp -nostdinc -undef -D__DTS__ -x assembler-with-cpp -I "$KERNEL_SRC/include" \
		-I "$KERNEL_SRC/arch/arm64/boot/dts/qcom" -I device/berlna -I "$d" "$1" -o "$work/$2.pp"
	dtc -q -I dts -O dtb -o "$work/$2.dtb" "$work/$2.pp"
}
dts device/berlna/sm7325-motorola-berlna.dts base
dts "$d/candidate.dts" candidate
cmp "$work/base.dtb" "$art/sm7325-motorola-berlna.dtb"
echo "PASS scratch base equals the 5H control DTB"
$py speedbins "$work/base.dtb"
$py dt "$work/base.dtb" "$work/candidate.dtb"
$py cmdline "$d/cmdline.require"
# F6 proposal (not a candidate): compile option B, check both options.
dts "$d/proposal.dts" proposal
for f in drivers/nvmem/qfprom.c drivers/nvmem/core.c drivers/thermal/qcom/tsens.c \
	drivers/thermal/qcom/tsens-v2.c drivers/thermal/qcom/Kconfig; do
	git -C "$KERNEL_SRC" show "$pinned:$f" >"$work/$(echo "$f" | tr / _)"
done
$py efuse "$work"/drivers_nvmem_qfprom.c "$work"/drivers_nvmem_core.c "$work"/drivers_thermal_qcom_tsens.c \
	"$work"/drivers_thermal_qcom_tsens-v2.c "$work"/drivers_thermal_qcom_Kconfig "$work/candidate.dtb" "$work/proposal.dtb"
schema="$OUT_DIR/kbuild/Documentation/devicetree/bindings/processed-schema.json"
dt-validate -s "$schema" "$work/base.dtb" >"$logs/schema-base" 2>&1
dt-validate -s "$schema" "$work/candidate.dtb" >"$logs/schema-candidate" 2>&1
# The candidate may not add a schema diagnostic to the board's.
if ! diff <(sed 's/^[^:]*: //' "$logs/schema-base" | sort) \
	<(sed 's/^[^:]*: //' "$logs/schema-candidate" | sort) >"$logs/schema-delta"; then
	cat "$logs/schema-delta"
	die "the candidate adds schema diagnostics"
fi
# Negative control: the schema in use does check the Adreno binding.
printf '#include "candidate.dts"\n&gpu { interconnect-names = "bogus"; };\n' >"$work/bad.dts"
dts "$work/bad.dts" bad
# dt-validate reports schema errors on stderr but exits 0: judge its output.
dt-validate -s "$schema" "$work/bad.dtb" >"$logs/schema-bad" 2>&1
if ! grep -q "gfx-mem' was expected" "$logs/schema-bad"; then
	die "the schema did not reject a malformed GPU node"
fi
cp "$work/candidate.dtb" "$logs/candidate.dtb"
echo "PASS upstream schema: the candidate adds no diagnostic ($(wc -l <"$logs/schema-base") inherited)"

# 3. BUILD: a full ARM64 Image from a private archive of the pinned commit.
if [[ ${PHASE6F_SKIP_BUILD:-0} == 1 ]]; then
	echo "SKIP ARM64 Image build (PHASE6F_SKIP_BUILD=1)"
else
	src="$work/src" obj="$work/kbuild"
	mkdir "$src" "$obj"
	git -C "$KERNEL_SRC" archive "$pinned" | tar -x -C "$src"
	# Exactly what scripts/build-kernel.sh puts on the clean tree for 5H.
	for p in kernel/patches/*.patch; do
		git -C "$src" apply "$REPO_ROOT/$p" || die "5H patch does not apply: $p"
	done
	cp device/berlna/sm7325-motorola-berlna.dts "$src/arch/arm64/boot/dts/qcom/"
	cp bootloader/include/berlna_diag.h bootloader/include/berlna_fb.h "$src/include/linux/"
	ARCH=arm64 "$src/scripts/kconfig/merge_config.sh" -m -O "$obj" \
		"$art/config-berlna-stage1" "$d/gpu.config" >"$logs/merge" 2>&1 ||
		{ cat "$logs/merge"; die "merge failed"; }
	make -s -C "$src" O="$obj" ARCH=arm64 LLVM=1 olddefconfig >"$logs/olddefconfig" 2>&1 ||
		{ cat "$logs/olddefconfig"; die "olddefconfig failed"; }
	cp "$obj/.config" "$logs/config-phase6f"
	python3 -I - "$obj/.config" "$d/gpu.config" <<'PYCONFIG' || die "config did not resolve"
import re, sys
def config(path):
    out = {}
    for line in open(path):
        m = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line.strip())
        if m:
            out[m[1] or m[3]] = m[2] if m[1] else "n"
    return out
have = config(sys.argv[1])
want = config(sys.argv[2])
want.update({"CONFIG_DRM_MSM_KMS": "n", "CONFIG_QCOM_SCM": "y", "CONFIG_ARM_SMMU_QCOM": "y",
             "CONFIG_PM_OPP": "y", "CONFIG_INTERCONNECT_QCOM_SC7280": "y", "CONFIG_MODULES": "y"})
bad = {k: (v, have.get(k, "n")) for k, v in want.items() if have.get(k, "n") != v}
if bad:
    sys.exit(f"unresolved: {bad}")
PYCONFIG
	python3 -I -B scripts/host/phase6e1.py production-config "$obj/.config"
	# Only the declared delta: every other option equals 5H.
	python3 -I - "$art/config-berlna-stage1" "$obj/.config" >"$logs/config-delta" <<'PYDELTA' ||
import re, sys
def config(path):
    out = {}
    for line in open(path):
        m = re.fullmatch(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set", line.strip())
        if m:
            out[m[1] or m[3]] = m[2] if m[1] else "n"
    return out
a, b = map(config, sys.argv[1:])
for k in sorted(set(a) | set(b)):
    if a.get(k, "n") != b.get(k, "n"):
        print(f"{k} {a.get(k, 'n')} -> {b.get(k, 'n')}")
PYDELTA
		die "config delta"
	# The whole resolved delta, option by option: GPU core and its selects.
	expected='CONFIG_DRM_EXEC n -> y
CONFIG_DRM_GPUVM n -> y
CONFIG_DRM_MSM n -> y
CONFIG_DRM_MSM_GPU_STATE n -> y
CONFIG_DRM_SCHED n -> y
CONFIG_QCOM_MDT_LOADER m -> y
CONFIG_QCOM_UBWC_CONFIG m -> y
CONFIG_SC_GPUCC_7280 m -> y'
	[[ $(cat "$logs/config-delta") == "$expected" ]] ||
		{ diff <(echo "$expected") "$logs/config-delta"; die "unexpected config delta"; }
	echo "PASS config: $(wc -l <"$logs/config-delta") resolved changes over 5H, GPU only"
	# F6 option A: the proposal fragment resolves TSENS, and the storage gate
	# flags exactly the eFuse driver (the reviewed exception it would need).
	pobj="$work/kbuild-f6"
	mkdir "$pobj"
	ARCH=arm64 "$src/scripts/kconfig/merge_config.sh" -m -O "$pobj" "$art/config-berlna-stage1" \
		"$d/gpu.config" "$d/proposal-efuse-readonly.config" >"$logs/merge-f6" 2>&1 || die "F6 merge"
	make -s -C "$src" O="$pobj" ARCH=arm64 LLVM=1 olddefconfig >"$logs/olddefconfig-f6" 2>&1 || die "F6 olddefconfig"
	grep -qx 'CONFIG_QCOM_TSENS=y' "$pobj/.config" && grep -qx 'CONFIG_NVMEM_QCOM_QFPROM=y' "$pobj/.config" ||
		die "F6 option A does not resolve TSENS"
	gate=$(tests/check-kernel-storage.sh "$pobj/.config" 2>&1 || true)
	[[ $gate == "FAIL enabled storage or persistent-state option: CONFIG_NVMEM_QCOM_QFPROM=y" ]] ||
		{ echo "$gate"; die "F6: unexpected storage-gate result"; }
	echo "PASS F6 option A: TSENS resolves =y; the storage gate flags only CONFIG_NVMEM_QCOM_QFPROM (needs a reviewed exception)"
	SECONDS=0
	make -C "$src" O="$obj" ARCH=arm64 LLVM=1 -j"$(nproc)" Image >"$logs/build-Image" 2>&1 ||
		{ tail -60 "$logs/build-Image"; die "Image build failed"; }
	if grep -E 'error:|(drivers/gpu/drm/msm|gpucc-sc7280|drivers/firmware/qcom).*warning:' \
		"$logs/build-Image"; then
		die "diagnostics in the GPU path"
	fi
	map="$obj/System.map"
	for sym in a6xx_gpu_init a6xx_gmu_resume adreno_zap_shader_load qcom_pas_is_available \
		qcom_mdt_load gpu_cc_sc7280_driver msm_gpu_probe; do
		grep -qE " [tTdDbBrR] $sym$" "$map" || die "missing built-in $sym"
	done
	if grep -qE ' [tT] (dpu_kms_init|msm_dsi_host_init)$' "$map"; then die "KMS built in"; fi
	sha256sum "$obj/arch/arm64/boot/Image" | sed "s#$obj/##" >"$logs/image.sha256"
	echo "PASS ARM64 Image ($(du -h "$obj/arch/arm64/boot/Image" | cut -f1), ${SECONDS}s): GPU, GPUCC," \
		"PAS and zap loader built in, no KMS, no firmware; not packaged"
fi

baseline
echo "PASS Phase 6F host checks"
