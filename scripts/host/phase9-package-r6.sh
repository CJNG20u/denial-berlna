#!/usr/bin/env bash
# Package only the independently reviewed and owner-signed discovery r6.
# This produces a RAM-only diagnostic wrapper; it never installs or boots it.
source "$(dirname "$0")/../lib.sh"
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
assert_no_device_ops
umask 077
cd "$REPO_ROOT"

fit=$(realpath -e "${1:?private r6 FIT directory}")
pins="$REPO_ROOT/kernel/phase9/discovery-r6.sha256"
(cd "$fit" && sha256sum -c --quiet "$pins")

review="$OUT_DIR/p9-discovery-r6-review"
record="$review/REVIEW-RECORD"
signature="$record.sig"
review_report="$REPO_ROOT/reports/phase-9-r6-package-review.md"
gate_pins="$REPO_ROOT/kernel/phase9/discovery-r6-gate.pins"
pkg="$OUT_DIR/UNSAFE-chainload-phase9-discovery-r6"
[[ ! -e $pkg && ! -L $pkg ]] || die "r6 package already exists; preserve it and stop"
[[ -f $record && ! -L $record && -f $signature && ! -L $signature ]] ||
	die "missing regular owner record or signature"
[[ -f $review_report ]] || die "missing committed independent r6 package review"

tmp=$(mktemp -d "$OUT_DIR/p9-package-r6.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/out"
mkdir "$tmp/out/monitor"
cp "$record" "$tmp/out/REVIEW-RECORD"
cp "$signature" "$tmp/out/REVIEW-RECORD.sig"
cp "$review_report" "$tmp/out/REVIEW-REPORT"

# Hash the exact copies later verified and packaged.
python3 -I -B scripts/host/phase9-review-pins.py \
	"$gate_pins" "$tmp/out/REVIEW-RECORD" "$tmp/out/REVIEW-REPORT" \
	--repo "$REPO_ROOT" \
	--pin-path kernel/phase9/discovery-r6-gate.pins \
	--report-path reports/phase-9-r6-package-review.md \
	--source-path AGENTS.md \
	--source-path kernel/phase9/inspect.c \
	--source-path kernel/phase9/discovery-r6.sha256 \
	--source-path kernel/phase8/p8-g2.inputs \
	--source-path scripts/lib.sh \
	--source-path scripts/mkbootimg-toolchain.sh \
	--source-path scripts/sources.lock \
	--source-path scripts/mkbootimg.sha256 \
	--source-path scripts/host/phase9-inputs-r6.sh \
	--source-path scripts/host/phase9-repack-r6.sh \
	--source-path scripts/host/phase9-package-r6.sh \
	--source-path scripts/host/phase9-review-pins.py \
	--source-path scripts/host/review-record.py \
	--source-path scripts/host/phase9_events.py \
	--source-path tests/phase9-gpt.py \
	--source-path tests/check-bootimg-v3.py \
	--source-path tests/test-phase9-review-pins.py \
	--source-path tests/test-review-record.py \
	--source-path tests/phase4-regressions.py \
	--source-path reports/phase-9-r6-independent-review.md \
	--source-path reports/phase-9-r6-review-packet.md \
	--source-path reports/phase-9-r6-package-review-packet.md \
	--source-path scripts/README.md

source_commit=$(awk '$1 == "source" { print $2 }' "$gate_pins")
[[ $source_commit =~ ^[0-9a-f]{40}$ ]] || die "invalid reviewed source commit pin"
grep -Fqx "reviewer: Kimi K3.1 Pro" "$tmp/out/REVIEW-RECORD" ||
	die "owner record does not name the reviewed Kimi reviewer"
grep -Fqx "Reviewed commit $source_commit" "$tmp/out/REVIEW-RECORD" ||
	die "owner record does not bind to the reviewed source commit"
grep -Fqx "Reviewer: Kimi K3.1 Pro (separate model-specific OpenCode agent session)" \
	"$tmp/out/REVIEW-REPORT" || die "review report identity mismatch"
grep -Fqx "Reviewed commit: $source_commit" "$tmp/out/REVIEW-REPORT" ||
	die "review report commit mismatch"
grep -Fqx "Verdict: GO for host packaging only." "$tmp/out/REVIEW-REPORT" ||
	die "review report does not grant host-packaging GO"

declare -a expect
uboot_sha=
while read -r hash file; do
	expect+=("$file=$hash")
done <"$pins"
while read -r key path hash; do
	case "$key" in
	uboot|ubootcf|control|ablfdt)
		echo "$hash  $OUT_DIR/$path" | sha256sum -c --quiet -
		expect+=("$key=$hash")
		if [[ $key == uboot ]]; then
			cp "$OUT_DIR/$path" "$tmp/uboot"
			uboot_sha=$hash
		fi ;;
	esac
done <kernel/phase8/p8-g2.inputs
[[ ${#expect[@]} == 11 ]] || die "expected eleven reviewed digests"
[[ $uboot_sha =~ ^[0-9a-f]{64}$ ]] || die "missing pinned U-Boot"
echo "$uboot_sha  $tmp/uboot" | sha256sum -c --quiet -

python3 -I -B scripts/host/review-record.py "$tmp/out/REVIEW-RECORD" \
	--repo "$REPO_ROOT" \
	--allowed-signers "${P8_ALLOWED_SIGNERS:-$HOME/.ssh/denial-allowed-signers}" \
	"${expect[@]}" || die "owner signature or exact reviewed digests refused"

# Preserve the independently reviewed boot #20 monitor and classifier.
monitor="$OUT_DIR/p9-monitor-20"
[[ -d $monitor ]] || die "missing preserved boot #20 monitor"
(cd "$monitor" && sha256sum -c --quiet SHA256SUMS)
echo "e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871  $monitor/monitor.py" |
	sha256sum -c --quiet -
echo "e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708  $REPO_ROOT/scripts/host/phase9_events.py" |
	sha256sum -c --quiet -
cp "$monitor/monitor.py" "$tmp/out/monitor/"
cp "$monitor/phase9_events.py" "$tmp/out/monitor/"
echo "e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871  $tmp/out/monitor/monitor.py" |
	sha256sum -c --quiet -
echo "e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708  $tmp/out/monitor/phase9_events.py" |
	sha256sum -c --quiet -
(cd "$tmp/out/monitor" && sha256sum monitor.py phase9_events.py >SHA256SUMS &&
	sha256sum -c --quiet SHA256SUMS)
check_bootimg_tools
cp "$fit/payload.itb" "$tmp/out/payload.itb"
echo "3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6  $tmp/out/payload.itb" |
	sha256sum -c --quiet -
baseline="$OUT_DIR/milestone-boot17/package/chainload-phase8-p8-g2-UNSAFE.img"
cp "$baseline" "$tmp/baseline.img"
echo "cfaf1cfd281dff0d36fa7af5dc9a89a271e53ac9d4c3c4edc12c7f852861e718  $tmp/baseline.img" |
	sha256sum -c --quiet -
[[ $(stat -c %s "$tmp/out/payload.itb") == 28683921 ]] || die "FIT length differs from boot 17"

run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
	--kernel "$tmp/uboot" --ramdisk "$tmp/out/payload.itb" --cmdline "" \
	--os_version 13.0.0 --os_patch_level 2024-05 \
	-o "$tmp/out/chainload-phase9-discovery-r6-UNSAFE.img"
python3 -I -S tests/check-bootimg-v3.py boot \
	"$tmp/out/chainload-phase9-discovery-r6-UNSAFE.img" "$tmp/uboot" "$tmp/out/payload.itb"
[[ $(stat -c %s "$tmp/out/chainload-phase9-discovery-r6-UNSAFE.img") == 29609984 ]] ||
	die "wrapper length differs from boot 17"

cmp -n 925696 "$tmp/baseline.img" "$tmp/out/chainload-phase9-discovery-r6-UNSAFE.img"
run_bootimg_tool unpack_bootimg \
	--boot_img "$tmp/out/chainload-phase9-discovery-r6-UNSAFE.img" \
	--out "$tmp/unpack" >"$tmp/header"
grep -q 'boot image header version: 3' "$tmp/header"
cmp "$tmp/unpack/kernel" "$tmp/uboot"
cmp "$tmp/unpack/ramdisk" "$tmp/out/payload.itb"

printf '%s\n' \
	'RAM diagnostic only. Never flash.' \
	'Fresh written owner approval is required for one exact fastboot boot operation.' \
	'This package does not authorize device access, boot, partition writes or installation.' \
	>"$tmp/out/DO-NOT-FLASH.txt"
(cd "$tmp/out" && sha256sum chainload-phase9-discovery-r6-UNSAFE.img \
	payload.itb REVIEW-RECORD REVIEW-RECORD.sig REVIEW-REPORT DO-NOT-FLASH.txt \
	monitor/monitor.py monitor/phase9_events.py monitor/SHA256SUMS >SHA256SUMS &&
	sha256sum -c --quiet SHA256SUMS)
mv -Tn -- "$tmp/out" "$pkg"
[[ ! -e $tmp/out && -d $pkg ]] ||
	die "package destination appeared concurrently; no output replaced"
cat "$pkg/SHA256SUMS"
