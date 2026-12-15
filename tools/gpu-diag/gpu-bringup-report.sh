#!/bin/sh
# Phase 6F GPU bring-up report, for a FUTURE owner-approved diagnostic boot only.
# Nothing in this repository runs it. It is read-only: it never writes sysfs,
# debugfs, firmware, partitions or module parameters, and never loads a module.
#
#   gpu-bringup-report.sh [OUTDIR]       (default /run/gpu-report)
#
# Sections: command line, kernel messages for the GPU path, firmware presence
# and digests, DRM nodes, devcoredumps, msm-gpu-diag (info, syncobj, submit),
# and Mesa's renderer when Mesa is installed, so software fallback is visible.
# The submit step runs only after info passes.
set -u
out=${1:-/run/gpu-report}
mkdir -p "$out" || exit 1
diag=${MSM_GPU_DIAG:-msm-gpu-diag}
fw=qcom/sm7325/motorola/berlna
note() { printf '%s\n' "$*" | tee -a "$out/summary"; }
: >"$out/summary"

note "== kernel"
uname -a >"$out/uname" 2>&1
tr ' ' '\n' </proc/cmdline >"$out/cmdline"
for t in msm.separate_gpu_kms=1 clk_ignore_unused pd_ignore_unused; do
	grep -qx "$t" "$out/cmdline" && note "cmdline $t: present" || note "cmdline $t: MISSING"
done

note "== kernel messages (msm, adreno, gmu, zap, smmu, gpucc, opp, interconnect)"
dmesg 2>/dev/null | grep -iE 'msm|adreno|a6xx|gmu|zap|smmu|3da0000|gpucc|gpu_cc|opp|icc|interconnect|-110|devfreq|speed-bin' \
	>"$out/dmesg-gpu" || true
note "lines: $(wc -l <"$out/dmesg-gpu")"
grep -iE 'error|fail|timeout|-110|fault|hang|recover' "$out/dmesg-gpu" | head -20 | tee -a "$out/summary"

note "== firmware"
for f in /usr/lib/firmware/qcom/a660_sqe.fw /usr/lib/firmware/qcom/a660_gmu.bin \
	/usr/lib/firmware/$fw/a660_zap.mdt /usr/lib/firmware/$fw/a660_zap.b00 \
	/usr/lib/firmware/$fw/a660_zap.b01 /usr/lib/firmware/$fw/a660_zap.b02; do
	if [ -r "$f" ]; then note "$(sha256sum "$f")"; else note "absent: $f"; fi
done

note "== DRM"
ls -l /dev/dri >"$out/dev-dri" 2>&1
for c in /sys/class/drm/*; do
	[ -e "$c/device/driver" ] && printf '%s %s\n' "${c##*/}" "$(basename "$(readlink "$c/device/driver")")"
done >"$out/drm-drivers" 2>&1
cat "$out/drm-drivers" | tee -a "$out/summary"
ls /sys/class/devcoredump 2>/dev/null | sed 's/^/devcoredump: /' | tee -a "$out/summary"

note "== msm-gpu-diag"
if command -v "$diag" >/dev/null 2>&1; then
	"$diag" info >"$out/diag-info" 2>&1
	info=$?
	"$diag" syncobj >"$out/diag-syncobj" 2>&1
	tail -1 "$out/diag-info" "$out/diag-syncobj" | tee -a "$out/summary"
	if [ "$info" -eq 0 ]; then
		"$diag" submit >"$out/diag-submit" 2>&1
		tail -1 "$out/diag-submit" | tee -a "$out/summary"
	else
		note "submit: not attempted (info did not pass)"
	fi
else
	note "msm-gpu-diag: not installed"
fi

note "== Mesa"
if command -v eglinfo >/dev/null 2>&1; then
	eglinfo -B -p surfaceless >"$out/eglinfo" 2>&1
	grep -iE 'renderer|vendor|version' "$out/eglinfo" | head -8 | tee -a "$out/summary"
	if grep -qiE 'llvmpipe|softpipe|software' "$out/eglinfo"; then
		note "MESA: SOFTWARE RENDERER - not GPU acceleration"
	fi
else
	note "eglinfo: not installed"
fi
note "report: $out"
