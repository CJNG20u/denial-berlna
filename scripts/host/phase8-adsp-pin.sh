#!/usr/bin/env bash
# P8-1T-ADSP pinning. HOST ONLY: no device, no boot image, no signing.
#
#   scripts/host/phase8-adsp-pin.sh RUN
#
# RUN is a clean (committed tree, not "-dirty") passing run directory of
#   PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh
# Requires tests/fixtures/adsp-17-8-2.sha256 (scripts/host/adsp-firmware.py pin)
# and the owner's private copy in $OUT_DIR/firmware-adsp/17-8-2
# (docs/phase-8-adsp-firmware.md). It then:
#   1. builds $OUT_DIR/phase8-initramfs/display-adsp-r1 with the exact
#      17-8-2 image (phase8-adc-initramfs.sh --adsp 17-8-2);
#   2. writes kernel/phase8/p8-1t-adsp.inputs: Image, ADSP DTB, initramfs,
#      the unchanged 5H U-Boot/config/control DTB and ABL FDT pins, and the
#      p8-1t-adsp.cmdline pin;
#   3. runs phase8-package.sh validate to derive payload.dtb, kernel.gz and
#      payload.itb, appends them, and validates again with every pin enforced.
# Never overwrites an existing pin file or initramfs directory.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
need sha256sum python3
run=${1:?usage: $0 RUN}
[[ $run != */* && $run == *-thermal-adsp ]] || die "RUN must be a clean ...-thermal-adsp run directory name"
rd="$OUT_DIR/phase8-runs/$run"
grep -qx 'verdict=PASS' "$rd/RESULT" || die "run did not pass"
grep -q '^PASS Phase 8 host checks$' "$rd/runner.log" || die "run log lacks the final PASS"
(cd "$rd" && sha256sum --quiet -c SHA256SUMS) || die "run evidence changed"
release=17-8-2
fw="$OUT_DIR/firmware-adsp/$release"
python3 -I -B "$REPO_ROOT/scripts/host/adsp-firmware.py" check --release "$release" "$fw"
d="$REPO_ROOT/kernel/phase8"
inputs="$d/p8-1t-adsp.inputs"
[[ ! -e $inputs ]] || die "$inputs exists; pins are never overwritten"
ird="$OUT_DIR/phase8-initramfs/display-adsp-r1"
"$REPO_ROOT/scripts/host/phase8-adc-initramfs.sh" "$ird" --adsp "$release" "$fw"
sha() { sha256sum "$1" | cut -d' ' -f1; }
head=$(grep -m1 '^repo_head=' "$rd/INPUTS" | cut -d= -f2)
{
	echo "# P8-1T-ADSP r1 candidate, pending independent review."
	echo "# PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh at ${head:0:7}"
	echo "# $run"
	echo "# masked digest $(cut -d' ' -f1 "$rd/image-buildid-masked.sha256")"
	echo "# scripts/host/phase8-adc-initramfs.sh OUT --adsp $release, stock ADSP of the installed build, evidence-only."
	echo "image   phase8-runs/RUN/UNREVIEWED-Image                    $(sha "$rd/UNREVIEWED-Image")"
	echo "dtb     phase8-runs/RUN/UNREVIEWED-display-thermal-adsp.dtb $(sha "$rd/UNREVIEWED-display-thermal-adsp.dtb")"
	echo "initrd  phase8-initramfs/display-adsp-r1/initramfs-berlna-phase8.cpio.gz $(sha "$ird/initramfs-berlna-phase8.cpio.gz")"
	echo "# Unchanged from the fifth (5H) boot: diagnostic U-Boot, its config and control DTB."
	grep -E '^(uboot|ubootcf|control) ' "$d/p8-1t-gpio.inputs"
	echo "# Private live ABL FDT (Phase 3.6 capture), for the placement contract only."
	grep -E '^ablfdt ' "$d/p8-1t-gpio.inputs"
	echo "# Command line: p8-1.cmdline plus the read-only arbiter table dump and a 1 MiB log buffer."
	echo "cmdline p8-1t-adsp.cmdline $(printf '%s' "$(cat "$d/p8-1t-adsp.cmdline")" | sha256sum | cut -d' ' -f1)"
} >"$inputs.partial"
mv "$inputs.partial" "$inputs"
out=$(P8_VARIANT=p8-1t-adsp "$REPO_ROOT/scripts/host/phase8-package.sh" validate "$run" 2>&1) && die "validated without derived pins"
grep -q "no derived pin for payload.dtb" <<<"$out" || { echo "$out"; rm -f "$inputs"; die "validate failed before derivation"; }
{
	echo "# Derived outputs of \`phase8-package.sh validate RUN\`, enforced there and by the signed review record."
	grep '^EXPECT ' <<<"$out" | awk '{printf "derived %s %s\n", $2, $3}'
} >>"$inputs"
P8_VARIANT=p8-1t-adsp "$REPO_ROOT/scripts/host/phase8-package.sh" validate "$run" || { rm -f "$inputs"; die "final validate"; }
echo "PASS pinned kernel/phase8/p8-1t-adsp.inputs; no review record, package or device operation"
