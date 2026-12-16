#!/usr/bin/env bash
# P8-1T-ADSP pinning. HOST ONLY: no device, no boot image, no signing.
#
#   scripts/host/phase8-adsp-pin.sh RUN REV
#
# REV is the candidate revision (r1, r2, ...).
# RUN is a clean (committed tree, not "-dirty") passing run directory of
#   PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh
# Requires tests/fixtures/adsp-17-8-2.sha256 (scripts/host/adsp-firmware.py pin)
# and the owner's private copy in $OUT_DIR/firmware-adsp/17-8-2
# (docs/phase-8-adsp-firmware.md). It then:
#   1. builds a NEW $OUT_DIR/phase8-initramfs/display-adsp-REV with the exact
#      17-8-2 image (phase8-adc-initramfs.sh --adsp 17-8-2);
#   2. writes kernel/phase8/p8-1t-adsp.inputs: Image, ADSP DTB, initramfs,
#      the unchanged 5H U-Boot/config/control DTB and ABL FDT pins, and the
#      p8-1t-adsp.cmdline pin;
#   3. runs phase8-package.sh validate to derive payload.dtb, kernel.gz and
#      payload.itb, appends them, and validates again with every pin enforced.
# Never overwrites an initramfs directory or any earlier output. An existing
# pin file is replaced only if it is committed and names an earlier revision
# (Git keeps it); on any failure it is restored.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
need sha256sum python3
run=${1:?usage: $0 RUN REV} rev=${2:?usage: $0 RUN REV}
[[ $rev =~ ^r([1-9][0-9]?)$ ]] || die "REV must be r1, r2, ..."
revn=${BASH_REMATCH[1]}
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
restore=:
if [[ -e $inputs ]]; then
	old=$(sed -n '1s/^# P8-1T-ADSP r\([0-9]*\) candidate.*/\1/p' "$inputs")
	[[ -n $old ]] && ((old < revn)) || die "$inputs is not an earlier revision; pins are never overwritten"
	git -C "$REPO_ROOT" diff --quiet HEAD -- "$inputs" || die "$inputs has uncommitted changes"
	restore='git -C "$REPO_ROOT" checkout -q HEAD -- "$inputs"'
fi
ird="$OUT_DIR/phase8-initramfs/display-adsp-$rev"
[[ ! -e $ird ]] || die "$ird exists; earlier initramfs directories are never replaced"
"$REPO_ROOT/scripts/host/phase8-adc-initramfs.sh" "$ird" --adsp "$release" "$fw"
sha() { sha256sum "$1" | cut -d' ' -f1; }
head=$(grep -m1 '^repo_head=' "$rd/INPUTS" | cut -d= -f2)
{
	echo "# P8-1T-ADSP $rev candidate, pending independent review."
	echo "# PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh at ${head:0:7}"
	echo "# $run"
	echo "# masked digest $(cut -d' ' -f1 "$rd/image-buildid-masked.sha256")"
	echo "# scripts/host/phase8-adc-initramfs.sh OUT --adsp $release, stock ADSP of the installed build, evidence-only."
	echo "image   phase8-runs/RUN/UNREVIEWED-Image                    $(sha "$rd/UNREVIEWED-Image")"
	echo "dtb     phase8-runs/RUN/UNREVIEWED-display-thermal-adsp.dtb $(sha "$rd/UNREVIEWED-display-thermal-adsp.dtb")"
	echo "initrd  phase8-initramfs/display-adsp-$rev/initramfs-berlna-phase8.cpio.gz $(sha "$ird/initramfs-berlna-phase8.cpio.gz")"
	echo "# Unchanged from the fifth (5H) boot: diagnostic U-Boot, its config and control DTB."
	grep -E '^(uboot|ubootcf|control) ' "$d/p8-1t-gpio.inputs"
	echo "# Private live ABL FDT (Phase 3.6 capture), for the placement contract only."
	grep -E '^ablfdt ' "$d/p8-1t-gpio.inputs"
	echo "# Command line: p8-1.cmdline plus the read-only arbiter table dump and a 1 MiB log buffer."
	echo "cmdline p8-1t-adsp.cmdline $(printf '%s' "$(cat "$d/p8-1t-adsp.cmdline")" | sha256sum | cut -d' ' -f1)"
} >"$inputs.partial"
mv "$inputs.partial" "$inputs"
out=$(P8_VARIANT=p8-1t-adsp "$REPO_ROOT/scripts/host/phase8-package.sh" validate "$run" 2>&1) && die "validated without derived pins"
grep -q "no derived pin for payload.dtb" <<<"$out" || { echo "$out"; rm -f "$inputs"; eval "$restore"; die "validate failed before derivation"; }
{
	echo "# Derived outputs of \`phase8-package.sh validate RUN\`, enforced there and by the signed review record."
	grep '^EXPECT ' <<<"$out" | awk '{printf "derived %s %s\n", $2, $3}'
} >>"$inputs"
P8_VARIANT=p8-1t-adsp "$REPO_ROOT/scripts/host/phase8-package.sh" validate "$run" || { rm -f "$inputs"; eval "$restore"; die "final validate"; }
echo "PASS pinned kernel/phase8/p8-1t-adsp.inputs; no review record, package or device operation"
