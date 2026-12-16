#!/usr/bin/env bash
# Pinned per-variant command line of scripts/host/phase8-package.sh.
# HOST ONLY: validate mode only; no boot image, review record or device.
#
#   tests/check-phase8-package-cmdline.sh ADSP_RUN ADSP_INITRAMFS_DIR
#
# ADSP_RUN is a passing PHASE8_ADSP=1 run (a dirty-tree run is fine here);
# ADSP_INITRAMFS_DIR (under $OUT_DIR/phase8-initramfs) an --adsp repack. The
# pins are written to a scratch P8_INPUTS file, never to kernel/phase8.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need sha256sum fdtget
run=${1:?ADSP run} ird=${2:?ADSP initramfs dir}
rd="$OUT_DIR/phase8-runs/$run"
ird=$(realpath "$ird")
[[ $ird == "$OUT_DIR/phase8-initramfs/"* ]] || die "initramfs must be under $OUT_DIR/phase8-initramfs"
pkg="$REPO_ROOT/scripts/host/phase8-package.sh"
d="$REPO_ROOT/kernel/phase8"
w=$(mktemp -d "${TMPDIR:-/tmp}/p8cmd.XXXXXX")
trap 'rm -rf -- "$w"' EXIT
sha() { sha256sum "$1" | cut -d' ' -f1; }
csha=$(printf '%s' "$(cat "$d/p8-1t-adsp.cmdline")" | sha256sum | cut -d' ' -f1)
{
	echo "# HOST TEST ONLY"
	echo "image   phase8-runs/RUN/UNREVIEWED-Image $(sha "$rd/UNREVIEWED-Image")"
	echo "dtb     phase8-runs/RUN/UNREVIEWED-display-thermal-adsp.dtb $(sha "$rd/UNREVIEWED-display-thermal-adsp.dtb")"
	echo "initrd  ${ird#"$OUT_DIR/"}/initramfs-berlna-phase8.cpio.gz $(sha "$ird/initramfs-berlna-phase8.cpio.gz")"
	grep -E '^(uboot|ubootcf|control|ablfdt) ' "$d/p8-1t-gpio.inputs"
} >"$w/base"
cp "$w/base" "$w/nocmd"
{ cat "$w/base"; echo "cmdline p8-1t-adsp.cmdline $csha"; } >"$w/adsp"

refused() { # NAME TEXT INPUTS
	if P8_INPUTS=$3 "$pkg" validate "$run" >"$w/out" 2>&1; then cat "$w/out"; die "$1: accepted"; fi
	grep -qF -- "$2" "$w/out" || { tail -5 "$w/out"; die "$1: refused for another reason"; }
	echo "PASS refused: $1"
}
# Derive the pins once, then require the full validate to pass with them.
refused "ADSP pins without derived digests" "no derived pin for payload.dtb" "$w/adsp"
grep '^EXPECT ' "$w/out" | awk '{printf "derived %s %s\n", $2, $3}' >>"$w/adsp"
P8_INPUTS=$w/adsp "$pkg" validate "$run" >"$w/ok" 2>&1 || { cat "$w/ok"; die "ADSP validate"; }
grep -qx "cmdline p8-1t-adsp.cmdline sha256 $csha" "$w/ok" || die "cmdline line"
grep -q '^PASS derived digests' "$w/ok" || die "derived digests"
echo "PASS validate: p8-1t-adsp.cmdline pinned, bootargs round trip with quoted dyndbg, derived digests enforced"

sed "s/^cmdline .*/cmdline p8-1t-adsp.cmdline $(printf %064d 0)/" "$w/adsp" >"$w/badsha"
refused "wrong cmdline pin" "p8-1t-adsp.cmdline differs from its pin" "$w/badsha"
{ cat "$w/adsp"; echo "cmdline p8-1t-adsp.cmdline $csha"; } >"$w/twice"
refused "two cmdline lines" "more than one cmdline line" "$w/twice"
sed "s|^cmdline .*|cmdline ../p8-1t-adsp.cmdline $csha|" "$w/adsp" >"$w/path"
refused "cmdline outside kernel/phase8" "malformed cmdline pin" "$w/path"
sed "s|^cmdline .*|cmdline p8-1t-absent.cmdline $csha|" "$w/adsp" >"$w/absent"
refused "missing cmdline file" "missing p8-1t-absent.cmdline" "$w/absent"
# The same artefacts without the cmdline line get p8-1.cmdline, so the
# derived payload pins (bootargs) no longer match.
grep -v '^cmdline ' "$w/adsp" >"$w/nocmd"
refused "ADSP derived pins with the default cmdline" "payload.dtb differs" "$w/nocmd"
if P8_VARIANT=p8-1t-adsp "$pkg" validate "$run" >"$w/out" 2>&1; then
	[[ -f $d/p8-1t-adsp.inputs ]] || die "validated without a pin file"
	echo "PASS P8_VARIANT=p8-1t-adsp validates against kernel/phase8/p8-1t-adsp.inputs"
else
	grep -qE "p8-1t-adsp.inputs|differs" "$w/out" || { tail -5 "$w/out"; die "variant refusal reason"; }
	echo "PASS P8_VARIANT=p8-1t-adsp refused (no pins for this run yet)"
fi
echo "PASS pinned per-variant command line; nothing written"
