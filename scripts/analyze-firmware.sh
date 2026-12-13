#!/usr/bin/env bash
# Static, host-only analysis of an extracted Motorola berlna stock firmware
# package. Read-only on the firmware directory. Writes only to
# $OUT_DIR/firmware (outside the repository; never commit it). Nothing
# extracted from the firmware is executed: images are parsed with
# unpack_bootimg, mkdtboimg, dtc/fdtoverlay, avbtool and the Python helpers
# in scripts/firmware/.
#
# Usage: scripts/analyze-firmware.sh <firmware-dir> [<private device getprop capture>]
# The optional getprop capture is only used to compare the vbmeta digest and
# size; the digest value itself is never printed.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

FW=${1:?usage: $0 <firmware-dir> [getprop.txt]}
GETPROP=${2:-}
[[ -d "$FW" ]] || die "no such directory: $FW"
W="$OUT_DIR/firmware"
ART="$OUT_DIR/artifacts"
mkdir -p "$W"
chmod 700 "$W"
for t in unpack_bootimg mkdtboimg avbtool dtc fdtget fdtoverlay python3; do need "$t"; done
PY=(python3 -I -B)
H="$REPO_ROOT/scripts/firmware"
SUM="$W/analysis-summary.txt"
: > "$SUM"
log() { echo "$*" | tee -a "$SUM"; }

log "== inventory (sha256 in $W/SHA256SUMS.firmware)"
(cd -- "$FW" && find . -maxdepth 1 -type f -printf '%f\n' | LC_ALL=C sort | xargs -d '\n' sha256sum --) > "$W/SHA256SUMS.firmware"
log "files: $(wc -l < "$W/SHA256SUMS.firmware")"

log "== flashfile.xml MD5 manifest (read only; no step is executed)"
"${PY[@]}" - "$FW" <<'EOF' | tee -a "$SUM"
import hashlib, re, sys, os
fw = sys.argv[1]
x = open(os.path.join(fw, "flashfile.xml")).read()
bad = n = 0
for md5, fn in re.findall(r'MD5="([0-9a-f]+)" filename="([^"]+)"', x):
    h = hashlib.md5()
    with open(os.path.join(fw, os.path.basename(fn)), "rb") as f:
        for c in iter(lambda: f.read(1 << 22), b""):
            h.update(c)
    n += 1
    if h.hexdigest() != md5:
        bad += 1
        print("FAIL  md5", fn)
print(("PASS" if not bad else "FAIL") + f"  {n} flashfile.xml MD5 entries, {bad} mismatches")
print("INFO  flashfile operations:", sorted(set(re.findall(r'operation="([a-z_]+)"', x))))
print("INFO  phone_model", re.search(r'phone_model model="([^"]+)"', x).group(1),
      "| software_version", re.search(r'software_version version="([^"]+)"', x).group(1))
EOF

log "== AVB"
DEVARGS=()
if [[ -n "$GETPROP" ]]; then
	dgf="$W/.device-vbmeta-digest"
	umask 077
	grep -oP '^\[ro\.boot\.vbmeta\.digest\]: \[\K[0-9a-f]+' "$GETPROP" > "$dgf" || true
	dsz=$(grep -oP '^\[ro\.boot\.vbmeta\.size\]: \[\K[0-9]+' "$GETPROP" || true)
	[[ -s "$dgf" ]] && DEVARGS+=(--device-digest-file "$dgf")
	[[ -n "$dsz" ]] && DEVARGS+=(--device-size "$dsz")
fi
"${PY[@]}" "$H/avb_verify.py" "$FW" "${DEVARGS[@]}" | tee -a "$SUM" || log "FAIL  avb_verify reported a failure"
avbtool info_image --image "$FW/vbmeta.img" > "$W/avb-vbmeta.txt"
avbtool info_image --image "$FW/vbmeta_system.img" > "$W/avb-vbmeta_system.txt"
log "INFO  avbtool calculate_vbmeta_digest: $(cd -- "$FW" && avbtool calculate_vbmeta_digest --image vbmeta.img --hash_algorithm sha256)"

log "== boot images"
rm -rf "$W/boot" "$W/vendor_boot" "$W/dtb" "$W/dtbo" "$W/effective" "$W/bootloader"
unpack_bootimg --boot_img "$FW/boot.img" --out "$W/boot" > "$W/boot-info.txt"
unpack_bootimg --boot_img "$FW/vendor_boot.img" --out "$W/vendor_boot" > "$W/vendor_boot-info.txt"
grep -E 'header version|os version|os patch' "$W/boot-info.txt" | sed 's/^/INFO  boot: /' | tee -a "$SUM"
grep -E 'header version|page size|dtb size|vendor ramdisk size' "$W/vendor_boot-info.txt" | sed 's/^/INFO  vendor_boot: /' | tee -a "$SUM"
"${PY[@]}" - "$W/boot/kernel" <<'EOF' | tee -a "$SUM"
import struct, sys
c0, c1, to, isz, fl = struct.unpack("<LLQQQ", open(sys.argv[1], "rb").read(32))
print(f"INFO  stock kernel arm64 Image header: text_offset=0x{to:x} image_size=0x{isz:x} flags=0x{fl:x}")
EOF

log "== devicetrees"
"${PY[@]}" "$H/moto_unpack.py" dtbs "$W/vendor_boot/dtb" "$W/dtb" vendor_boot | tee -a "$SUM"
mkdir -p "$W/dtbo"
mkdtboimg dump "$FW/dtbo.img" -o "$W/dtbo/dtbo-dump.txt" -b "$W/dtbo/dtbo" > /dev/null
base="" ovl=""
for f in "$W"/dtb/vendor_boot-*.dtb; do
	m=$(fdtget "$f" / model 2>/dev/null || echo "-")
	log "INFO  $(basename "$f"): model='$m' msm-id=$(fdtget -tx "$f" / qcom,msm-id 2>/dev/null || echo -) board-id=$(fdtget -tx "$f" / qcom,board-id 2>/dev/null || echo -)"
	[[ "$m" == *Yupik* ]] && base="$f"
done
for f in "$W"/dtbo/dtbo.*; do
	[[ "$f" == *.txt ]] && continue
	c=$(fdtget "$f" / compatible 2>/dev/null || true)
	if [[ "$c" == *qcom,yupik-Berlna* ]]; then
		ovl="$f"
		log "PASS  berlna DTBO entry $(basename "$f"): $c board-id=$(fdtget -tx "$f" / qcom,board-id) msm-id=$(fdtget -tx "$f" / qcom,msm-id)"
	fi
done
[[ -n "$base" && -n "$ovl" ]] || die "Yupik base DTB or berlna DTBO entry not found"
mkdir -p "$W/effective"
fdtoverlay -i "$base" -o "$W/effective/berlna-effective.dtb" "$ovl"
dtc -q -I dtb -O dts -o "$W/effective/berlna-effective.dts" "$W/effective/berlna-effective.dtb"
log "PASS  effective DT = $(basename "$base") + $(basename "$ovl") -> $W/effective/berlna-effective.dts"

log "== stock DT vs ours ($ART/$DTB_NAME.dtb)"
"${PY[@]}" "$H/dt_compare.py" "$W/effective/berlna-effective.dtb" "$ART/$DTB_NAME.dtb" "$REPO_ROOT" | tee -a "$SUM" \
	|| log "FAIL  dt_compare reported a difference"

log "== bootloader.img (static only)"
"${PY[@]}" "$H/moto_unpack.py" bootloader "$FW/bootloader.img" "$W/bootloader" > "$W/bootloader-contents.txt"
log "INFO  components: $(awk '{print $1}' "$W/bootloader-contents.txt" | grep -v LONELY | tr '\n' ' ')"
"${PY[@]}" "$H/moto_unpack.py" abl "$W/bootloader/abl.elf" "$W/bootloader/abl-fv.bin" | tee -a "$SUM"
strings -n 5 "$W/bootloader/abl-fv.bin" > "$W/bootloader/abl-strings.txt"
for f in abl-fv.bin xbl.elf xbl_config.elf aop.mbn; do
	log "INFO  $f versions: $(strings -n 8 "$W/bootloader/$f" | grep -oE 'MBM-[0-9.]+-[a-z_]+-[0-9a-f]+-[0-9]{6}|QC_IMAGE_VERSION_STRING=[^ ]+' | sort -u | tr '\n' ' ')"
done
for s in 'Fastboot boot command is not available in locked device' 'UpdateBootParamsSizeAndCmdLine: Failed to find vendor_boot image' \
	'Not Enough space left to load kernel image' 'Patched kernel detected' 'Splash memory region after updating' \
	'Failed to boot Linux, falling back to fastboot' 'Ramdisk Load Address'; do
	grep -qF "$s" "$W/bootloader/abl-strings.txt" && log "INFO  ABL string present: \"$s\"" || log "INFO  ABL string ABSENT: \"$s\""
done
strings -n 4 "$W/bootloader/xbl.elf" | grep -E '^0x[0-9A-F]{8}, 0x[0-9A-F]{8}, "' > "$W/uefiplat-memorymap.txt" || true
grep -E '"(Kernel|Display Reserved|HYP RESERVED|Guest VM|PIL Reserved|DXE Heap|ABOOT FV|UEFI FD)"' "$W/uefiplat-memorymap.txt" \
	| sed 's/^/INFO  uefiplat.cfg: /' | tee -a "$SUM"
grep -aoE '<PanelDescription>[^<]+' "$W/bootloader/xbl.elf" | sed 's/<PanelDescription>/INFO  XBL panel: /' | sort -u | tee -a "$SUM"

log "== done: $SUM"
grep -q '^FAIL' "$SUM" && exit 1 || exit 0
