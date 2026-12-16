#!/usr/bin/env bash
# P8_VARIANT gate of scripts/host/phase8-package.sh. HOST ONLY: no device, and
# no boot image is ever produced. Every `package` call here must be refused
# before writing; the sixth-boot P8-1 package must stay byte-identical.
#
#   tests/check-phase8-package-variant.sh P8_1_RUN P8_1T_RUN
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need ssh-keygen sha256sum
r1=${1:?P8-1 run} r1t=${2:?P8-1T run}
pkg="$REPO_ROOT/scripts/host/phase8-package.sh"
p81="$OUT_DIR/UNSAFE-chainload-phase8-p8-1"
p81t="$OUT_DIR/UNSAFE-chainload-phase8-p8-1t"
[[ ! -e $p81t ]] || die "$p81t exists; this test must start without a P8-1T package"
before=$( [[ -d $p81 ]] && (cd "$p81" && sha256sum * | sha256sum) )
w=$(mktemp -d "${TMPDIR:-/tmp}/p8var.XXXXXX")
trap 'rm -rf -- "$w"' EXIT

refused() { # NAME EXPECTED-TEXT CMD...
	local name=$1 text=$2
	shift 2
	if "$@" >"$w/out" 2>&1; then cat "$w/out"; die "$name: accepted"; fi
	grep -qF -- "$text" "$w/out" || { cat "$w/out"; die "$name: refused for another reason"; }
	[[ ! -e $p81t && ! -e $p81t.partial ]] || die "$name: wrote $p81t"
	echo "PASS refused: $name"
}

P8_VARIANT=p8-1 "$pkg" validate "$r1" >"$w/v1" 2>&1 || { cat "$w/v1"; die "P8-1 validate"; }
grep -q '^variant p8-1: pins p8-1.inputs$' "$w/v1" || die "P8-1 default pins"
"$pkg" validate "$r1" >"$w/v0" 2>&1 && grep -q '^variant p8-1: pins p8-1.inputs$' "$w/v0" || die "default is not p8-1"
P8_VARIANT=p8-1t "$pkg" validate "$r1t" >"$w/v1t" 2>&1 || { cat "$w/v1t"; die "P8-1T validate"; }
grep -q '^variant p8-1t: pins p8-1t.inputs$' "$w/v1t" || die "P8-1T pins"
grep -q '^PASS derived digests' "$w/v1t" || die "P8-1T derived digests"
echo "PASS validate: default and P8_VARIANT=p8-1 use p8-1.inputs; p8-1t uses p8-1t.inputs"

refused "unknown variant" "P8_VARIANT must be p8-1 or p8-1t" env P8_VARIANT=p8-2 "$pkg" validate "$r1t"
refused "P8_INPUTS in package mode" "P8_INPUTS is for validate only" \
	env P8_INPUTS="$REPO_ROOT/kernel/phase8/p8-1t.inputs" "$pkg" package "$r1t" /dev/null
refused "P8_INPUTS with P8_VARIANT" "exclusive" \
	env P8_INPUTS="$REPO_ROOT/kernel/phase8/p8-1t.inputs" P8_VARIANT=p8-1t "$pkg" validate "$r1t"
refused "P8-1T pins on the P8-1 run" "input image differs from p8-1t.inputs" \
	env P8_VARIANT=p8-1t "$pkg" validate "$r1"

# A correctly signed record for the P8-1 digests (throwaway key and signers
# file, never the owner's) must not authorize P8-1T.
ssh-keygen -q -t ed25519 -N "" -C test -f "$w/key"
echo "test@p8var $(cat "$w/key.pub")" >"$w/allowed"
chmod 600 "$w/allowed"
{
	echo "independent-review: approved"
	echo "reviewer: test reviewer"
	echo "signer: test@p8var"
	grep -E '^(image|dtb|initrd|uboot|ubootcf|control|ablfdt) ' "$REPO_ROOT/kernel/phase8/p8-1.inputs" |
		awk '{print "sha256", $1, $3}'
	grep -E '^derived ' "$REPO_ROOT/kernel/phase8/p8-1.inputs" | awk '{print "sha256", $2, $3}'
	echo "sha256 cmdline $(printf '%s' "$(cat "$REPO_ROOT/kernel/phase8/p8-1.cmdline")" | sha256sum | cut -d' ' -f1)"
} >"$w/record"
ssh-keygen -q -Y sign -f "$w/key" -n denial-berlna-p8-1-review "$w/record"
refused "P8-1 record for P8-1T" "does not authorize these exact outputs" \
	env P8_VARIANT=p8-1t P8_ALLOWED_SIGNERS="$w/allowed" "$pkg" package "$r1t" "$w/record"

after=$( [[ -d $p81 ]] && (cd "$p81" && sha256sum * | sha256sum) )
[[ $before == "$after" ]] || die "the P8-1 package changed"
echo "PASS P8_VARIANT gate: nothing written; P8-1 package unchanged"
