#!/usr/bin/env bash
# Host only. Reuse the exact #24 v3 prefix, U-Boot and padding after signed review.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
fit=$(realpath -e "${1:?private rescue FIT directory}")
cd "$REPO_ROOT"
pins=kernel/phase9/rescue-gate.pins
report=reports/standalone-rescue-review.md
review=$OUT_DIR/rescue-review
pkg=$OUT_DIR/UNSAFE-rescue-shadow
[[ ! -e $pkg && ! -L $pkg ]] || die "package exists"
w=$(mktemp -d "$OUT_DIR/rescue-package.XXXXXXXX")
trap 'rm -rf "$w"' EXIT
mkdir "$w/out"
out=$w/out
record=$out/REVIEW-RECORD
for name in REVIEW-RECORD REVIEW-RECORD.sig; do
    [[ -f $review/$name && ! -L $review/$name ]] || die "missing regular owner record or signature"
    cp "$review/$name" "$out/"
done
cp "$report" "$out/REVIEW-REPORT"
sources=(AGENTS.md scripts/lib.sh scripts/host/{phase9-review-pins.py,review-record.py,rescue-package.sh,rescue_monitor.py,monitor.py,phase9_events.py,acm-log.py,standalone-fit.sh}
         tools/standalone/{target.c,rescue-shadow.h,write-window.h,rescue-step} kernel/phase9/{inspect.c,discovery-r6.sha256}
         tests/{check-bootimg-v3.py,check-standalone-binding.sh,test-phase9-monitor.py} reports/standalone-rescue.md)
args=()
for src in "${sources[@]}"; do args+=(--source-path "$src"); done
python3 -I -B scripts/host/phase9-review-pins.py "$pins" "$record" "$out/REVIEW-REPORT" \
    --repo "$REPO_ROOT" --pin-path "$pins" --report-path "$report" "${args[@]}"
source_id=$(awk '$1=="source" {print $2}' "$pins")
grep -Fxq "Reviewed commit $source_id" "$record"
grep -Fxq "Reviewed commit $source_id" "$out/REVIEW-REPORT"
grep -Fxq 'Verdict: GO for host packaging only.' "$out/REVIEW-REPORT"
grep -Fxq 'reviewer: Codex CLI' "$record"
grep -Fxq 'Scope: host packaging only. No phone operation.' "$record"
base=$OUT_DIR/UNSAFE-chainload-phase9-discovery-r6/chainload-phase9-discovery-r6-UNSAFE.img
cp "$base" "$w/r6"
cp "$fit/payload.itb" "$out/payload.itb"
python3 -I -B scripts/host/rescue_monitor.py "$out/monitor"
ram=e2f6975c57b56b0191179642f07d7717de301348cfad618da05f1e06cd55d9de
r6=e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072
payload=1307e7b53372038109fdfddbb781766c4de5c752d163686982616b2878bfb2b4
bundle=fe24c410a53945bb2395d1a4797e7b132c0fc26a4101b630a9491cab8da336e5
echo "$r6  $w/r6" | sha256sum -c --quiet -
echo "$payload  $out/payload.itb" | sha256sum -c --quiet -
echo "$bundle  $out/monitor/SHA256SUMS" | sha256sum -c --quiet -
(cd "$out/monitor" && sha256sum -c --quiet SHA256SUMS)
python3 -I -B scripts/host/review-record.py "$record" --repo "$REPO_ROOT" \
    --allowed-signers "$HOME/.ssh/denial-allowed-signers" r6="$r6" payload.itb="$payload" monitor="$bundle" wrapper="$ram" >/dev/null
python3 -I -B - "$w" <<'WRAP'
import struct, sys
from pathlib import Path
w = Path(sys.argv[1])
base = (w/'r6').read_bytes()
payload = (w/'out/payload.itb').read_bytes()
kernel, length = struct.unpack_from('<II',base,8)
if len(payload)!=length or length!=28683921 or len(base)!=29609984:
    sys.exit('geometry')
(w/'uboot').write_bytes(base[4096:4096+kernel])
with (w/'out/UNSAFE-rescue.img').open('xb') as f:
    f.write(base[:925696])
    f.write(payload)
    f.write(base[925696+length:])
WRAP
echo "$ram  $out/UNSAFE-rescue.img" | sha256sum -c --quiet -
python3 -I -S tests/check-bootimg-v3.py boot "$out/UNSAFE-rescue.img" "$w/uboot" "$out/payload.itb"
echo 'Temporary RAM only. Never flash. No device approval.' >"$out/DO-NOT-FLASH.txt"
(cd "$out" && sha256sum UNSAFE-rescue.img payload.itb DO-NOT-FLASH.txt REVIEW-* monitor/* >SHA256SUMS &&
    sha256sum -c --quiet SHA256SUMS)
mv -Tn "$out" "$pkg"
[[ ! -e $out ]] || die "package destination appeared"
echo "Host only, no phone approval. SHA256 $ram"
