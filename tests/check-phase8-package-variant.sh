#!/usr/bin/env bash
# P8_VARIANT gate of scripts/host/phase8-package.sh. HOST ONLY: no device, and
# no boot image is ever produced: every `package` call here must be refused.
#
#   tests/check-phase8-package-variant.sh P8_1_RUN P8_1T_RUN [P8_1T_ADSP_RUN]
#
# Isolation (P8-1T-ADSP r1 independent review): phase8-package.sh runs with
# OUT_DIR set to a private scratch tree that holds copies of the pinned inputs
# (it refuses symlinks) and of mkimage. Nothing is written to the real
# $OUT_DIR. Every earlier package there (UNSAFE-chainload-phase8-*) is hashed
# before and after and must be unchanged, and no new one may appear. The
# scratch tree is seeded with a fake existing package and a fake .partial
# directory, which must also survive every refused call unchanged.
#
# Signed wrong-variant records (throwaway key and signers file in the scratch
# tree, never the owner's) must not authorize another variant:
#   P8-1 record -> P8-1T; P8-1T record -> P8-1;
#   with an ADSP run: the r1 ADSP record -> the current ADSP pins, and the
#   P8-1T-GPIO record -> P8-1T-ADSP.
# Not exercised: a record for the exact outputs (it would pass the record gate
# and reach mkbootimg; that is real packaging and is not authorized here).
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need ssh-keygen sha256sum git
r1=${1:?P8-1 run} r1t=${2:?P8-1T run} radsp=${3:-}
pkg="$REPO_ROOT/scripts/host/phase8-package.sh"
d="$REPO_ROOT/kernel/phase8"
real=$OUT_DIR
w=$(mktemp -d "${TMPDIR:-/tmp}/p8var.XXXXXX")
trap 'rm -rf -- "$w"' EXIT
iso=$w/out
mkdir -m 700 "$iso"

# Fingerprint of every package tree in an output directory (names, modes, bytes).
packages() {
	(cd "$1" && for p in UNSAFE-chainload-phase8-*; do
		[[ -e $p ]] || continue
		find "$p" -printf '%p %y %m %s\n'
		find "$p" -type f -exec sha256sum {} +
	done | LC_ALL=C sort | sha256sum)
}
real_before=$(packages "$real")
real_list=$(ls -d "$real"/UNSAFE-chainload-phase8-* 2>/dev/null | LC_ALL=C sort)

# Copy the inputs of one pin file for one run into the isolated tree.
stage() { # PINS RUN
	local key rel sha
	while read -r key rel sha; do
		[[ $key =~ ^(image|dtb|initrd|uboot|ubootcf|control|ablfdt)$ ]] || continue
		rel=${rel/RUN/$2}
		[[ -f $iso/$rel ]] && continue
		mkdir -p "$(dirname "$iso/$rel")"
		cp --reflink=auto "$real/$rel" "$iso/$rel"
	done <"$1"
}
stage "$d/p8-1.inputs" "$r1"
stage "$d/p8-1t.inputs" "$r1t"
[[ -z $radsp ]] || stage "$d/p8-1t-adsp.inputs" "$radsp"
mkdir -p "$iso/uboot-berlna-diag/tools"
cp "$real/uboot-berlna-diag/tools/mkimage" "$iso/uboot-berlna-diag/tools/"
# Fake earlier packages: one complete, one interrupted.
for v in p8-1 p8-1t-adsp.partial; do
	mkdir -m 700 "$iso/UNSAFE-chainload-phase8-$v"
	echo "existing $v, not a boot image" >"$iso/UNSAFE-chainload-phase8-$v/marker"
done
iso_before=$(packages "$iso")
iso_list=$(ls -d "$iso"/UNSAFE-chainload-phase8-* | LC_ALL=C sort)

P() { OUT_DIR=$iso "$pkg" "$@"; }
unchanged() { # NAME
	[[ $(ls -d "$iso"/UNSAFE-chainload-phase8-* | LC_ALL=C sort) == "$iso_list" ]] ||
		die "$1: a package directory appeared in the isolated tree"
	[[ $(packages "$iso") == "$iso_before" ]] || die "$1: an existing isolated package changed"
	[[ $(packages "$real") == "$real_before" ]] || die "$1: a real package changed"
	[[ $(ls -d "$real"/UNSAFE-chainload-phase8-* 2>/dev/null | LC_ALL=C sort) == "$real_list" ]] ||
		die "$1: a package directory appeared in the real output directory"
}
refused() { # NAME EXPECTED-TEXT CMD...
	local name=$1 text=$2
	shift 2
	if "$@" >"$w/log" 2>&1; then cat "$w/log"; die "$name: accepted"; fi
	grep -qF -- "$text" "$w/log" || { cat "$w/log"; die "$name: refused for another reason"; }
	unchanged "$name"
	echo "PASS refused: $name"
}

P validate "$r1" >"$w/v0" 2>&1 && grep -q '^variant p8-1: pins p8-1.inputs$' "$w/v0" || { cat "$w/v0"; die "default is not p8-1"; }
P8_VARIANT=p8-1 P validate "$r1" >"$w/v1" 2>&1 || { cat "$w/v1"; die "P8-1 validate"; }
grep -q '^variant p8-1: pins p8-1.inputs$' "$w/v1" || die "P8-1 pins"
P8_VARIANT=p8-1t P validate "$r1t" >"$w/v1t" 2>&1 || { cat "$w/v1t"; die "P8-1T validate"; }
grep -q '^variant p8-1t: pins p8-1t.inputs$' "$w/v1t" && grep -q '^PASS derived digests' "$w/v1t" || die "P8-1T pins"
if [[ -n $radsp ]]; then
	P8_VARIANT=p8-1t-adsp P validate "$radsp" >"$w/va" 2>&1 || { cat "$w/va"; die "P8-1T-ADSP validate"; }
	grep -q '^PASS derived digests' "$w/va" || die "P8-1T-ADSP derived digests"
fi
unchanged "validate"
echo "PASS validate in the isolated tree: default and p8-1 use p8-1.inputs; p8-1t${radsp:+ and p8-1t-adsp} reproduce their pins"

refused "unknown variant" "P8_VARIANT must be p8-1 or p8-1t" env P8_VARIANT=p8-2 OUT_DIR="$iso" "$pkg" validate "$r1t"
refused "P8_INPUTS in package mode" "P8_INPUTS is for validate only" \
	env P8_INPUTS="$d/p8-1t.inputs" OUT_DIR="$iso" "$pkg" package "$r1t" /dev/null
refused "P8_INPUTS with P8_VARIANT" "exclusive" \
	env P8_INPUTS="$d/p8-1t.inputs" P8_VARIANT=p8-1t OUT_DIR="$iso" "$pkg" validate "$r1t"
refused "P8-1T pins on the P8-1 run" "input image differs from p8-1t.inputs" \
	env P8_VARIANT=p8-1t OUT_DIR="$iso" "$pkg" validate "$r1"
if [[ -n $radsp ]]; then
	refused "ADSP pins on the P8-1T run" "input image differs from p8-1t-adsp.inputs" \
		env P8_VARIANT=p8-1t-adsp OUT_DIR="$iso" "$pkg" validate "$r1t"
fi

# Throwaway signer, never the owner's.
ssh-keygen -q -t ed25519 -N "" -C test -f "$w/key"
echo "test@p8var $(cat "$w/key.pub")" >"$w/allowed"
chmod 600 "$w/allowed"
record() { # PINS-FILE OUT ; a correctly signed record for exactly those pins
	local pins=$1 out=$2 cmdfile
	cmdfile=$(awk '$1 == "cmdline" {print $2}' "$pins")
	{
		echo "independent-review: approved"
		echo "reviewer: test reviewer"
		echo "signer: test@p8var"
		grep -E '^(image|dtb|initrd|uboot|ubootcf|control|ablfdt) ' "$pins" | awk '{print "sha256", $1, $3}'
		grep -E '^derived ' "$pins" | awk '{print "sha256", $2, $3}'
		echo "sha256 cmdline $(printf '%s' "$(cat "$d/${cmdfile:-p8-1.cmdline}")" | sha256sum | cut -d' ' -f1)"
	} >"$out"
	ssh-keygen -q -Y sign -f "$w/key" -n denial-berlna-p8-1-review "$out"
	[[ -f $out.sig ]] || die "test record not signed"
}
signed() { # NAME VARIANT RUN RECORD
	refused "$1" "does not authorize these exact outputs" \
		env P8_VARIANT="$2" P8_ALLOWED_SIGNERS="$w/allowed" OUT_DIR="$iso" "$pkg" package "$3" "$4"
}
record "$d/p8-1.inputs" "$w/rec-p8-1"
signed "P8-1 record for P8-1T" p8-1t "$r1t" "$w/rec-p8-1"
record "$d/p8-1t.inputs" "$w/rec-p8-1t"
signed "P8-1T record for P8-1" p8-1 "$r1" "$w/rec-p8-1t"
if [[ -n $radsp ]]; then
	# The r1 ADSP pins as committed before r2 (59197a0), with their own cmdline.
	git -C "$REPO_ROOT" show 59197a0:kernel/phase8/p8-1t-adsp.inputs >"$w/adsp-r1.inputs"
	grep -q '^initrd .*display-adsp-r1/' "$w/adsp-r1.inputs" || die "r1 ADSP pins"
	cmp -s "$w/adsp-r1.inputs" "$d/p8-1t-adsp.inputs" && die "current ADSP pins are still r1"
	record "$w/adsp-r1.inputs" "$w/rec-adsp-r1"
	signed "ADSP r1 record for the current ADSP pins" p8-1t-adsp "$radsp" "$w/rec-adsp-r1"
	record "$d/p8-1t-gpio.inputs" "$w/rec-gpio"
	signed "P8-1T-GPIO record for P8-1T-ADSP" p8-1t-adsp "$radsp" "$w/rec-gpio"
fi
unchanged "final"
echo "PASS P8_VARIANT gate: isolated OUT_DIR; nothing written there or in the real output directory;" \
	"seeded and real packages unchanged ($(wc -l <<<"$real_list") real package directories)"
