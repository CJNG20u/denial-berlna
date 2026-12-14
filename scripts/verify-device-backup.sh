#!/usr/bin/env bash
# Host-only verification and analysis of a backup made by
# scripts/device-readonly-backup.sh. Never talks to the phone.
#
#   scripts/verify-device-backup.sh [<stock firmware package dir>]
#
# Checks: checksums; each slot's AVB chain (signatures, descriptors, vbmeta
# digest vs the phone's ro.boot.vbmeta.digest, which is never printed);
# Magisk's record of the image it patched; installed DT (vendor_boot base +
# berlna DTBO) vs ours; live ABL FDT (/memory, initrd, splash_region,
# reserved-memory) vs ours; ABL/bootloader versions; optional comparison with
# a downloaded stock package. Output: $OUT_DIR/device-backup/analysis.
set -euo pipefail
source "$(dirname "$0")/lib.sh"
assert_no_device_ops

PKGDIR=${1:-}
B="$OUT_DIR/device-backup"
I="$B/images"
W="$B/analysis"
H="$REPO_ROOT/scripts/firmware"
PY=(python3 -I -B)
OURDTB="$OUT_DIR/artifacts/$DTB_NAME.dtb"
[[ -d "$I" ]] || die "no backup in $B (run scripts/device-readonly-backup.sh first)"
[[ -f "$OURDTB" ]] || die "build the kernel DTB first"
need unpack_bootimg mkdtboimg fdtget fdtoverlay dtc avbtool
umask 077
mkdir -p "$W"
SUM="$W/summary.txt"
: > "$SUM"
say() { echo "$*" | tee -a "$SUM"; }

say "== checksums"
"${PY[@]}" "$H/check_backup.py" "$B" | tee -a "$SUM"

GP="$B/getprop.txt"
dgf="$W/.device-vbmeta-digest"
grep -oP '^\[ro\.boot\.vbmeta\.digest\]: \[\K[0-9a-f]+' "$GP" > "$dgf"
dsz=$(grep -oP '^\[ro\.boot\.vbmeta\.size\]: \[\K[0-9]+' "$GP")
active=$(grep -oP '^\[ro\.boot\.slot_suffix\]: \[_\K[ab]' "$GP")
say "INFO  active slot: $active; build $(grep -oP '^\[ro\.build\.id\]: \[\K[^]]+' "$GP"); bootloader $(grep -oP '^\[ro\.boot\.bootloader\]: \[\K[^]]+' "$GP")"

slotdir() { # name slot bootslot
	local d="$W/$1"
	rm -rf "$d" || return
	mkdir -p "$d" || return
	for f in vbmeta vbmeta_system vendor_boot dtbo; do ln -s "$I/${f}_$2.img" "$d/$f.img" || return; done
	ln -s "$I/boot_$3.img" "$d/boot.img" || return
	echo "$d"
}
for s in a b; do
	say "== AVB slot $s"
	slot_path=$(slotdir "avb_$s" "$s" "$s")
	avb_log="$W/avb-$s.txt"
	avb_status=0
	"${PY[@]}" "$H/avb_verify.py" "$slot_path" --device-digest-file "$dgf" --device-size "$dsz" > "$avb_log" || avb_status=$?
	sed "s/^/[AVB $s] /" "$avb_log" | tee -a "$SUM"
	if ((avb_status)); then
		avb_failures=$(awk '/^FAIL/ {count++} END {print count+0}' "$avb_log")
		if [[ "$s" != "$active" || "$avb_failures" != 1 ]] ||
			! grep -q '^FAIL  boot:' "$avb_log"; then
			say "FAIL  unexpected AVB verification failure on slot $s (exit $avb_status)"
		fi
	fi
	if [[ "$s" == "$active" ]]; then
		grep -q '^MATCH  vbmeta digest vs' "$avb_log" || say "FAIL  active vbmeta digest mismatch"
		grep -q '^MATCH  vbmeta size:' "$avb_log" || say "FAIL  active vbmeta size mismatch"
	fi
	avbtool info_image --image "$I/vbmeta_$s.img" | grep -E 'boot.fingerprint|boot.security_patch' | sed "s/^ */INFO  slot $s /" | tee -a "$SUM"
done

say "== Magisk"
for s in a b; do
	rm -rf "$W/boot_$s"
	unpack_bootimg --boot_img "$I/boot_$s.img" --out "$W/boot_$s" > "$W/boot_$s-info.txt"
	"${PY[@]}" - "$W/boot_$s/ramdisk" "$s" <<-'EOF' | tee -a "$SUM"
	import gzip, sys
	raw = open(sys.argv[1], 'rb').read()
	try:
	    d = gzip.decompress(raw)
	except OSError:
	    print(f"INFO  boot_{sys.argv[2]} ramdisk not gzip; not inspected"); sys.exit()
	o, rec = 0, None
	while o + 110 <= len(d) and d[o:o + 6] in (b'070701', b'070702'):
	    f = [int(d[o + 6 + 8 * i:o + 14 + 8 * i], 16) for i in range(13)]
	    nsz, fsz = f[11], f[6]
	    name = d[o + 110:o + 110 + nsz - 1].decode()
	    o = (o + 110 + nsz + 3) & ~3
	    data = d[o:o + fsz]
	    o = (o + fsz + 3) & ~3
	    if name == 'TRAILER!!!':
	        break
	    if name == '.backup/.magisk':
	        rec = dict(l.split('=', 1) for l in data.decode().splitlines() if '=' in l)
	if rec:
	    print(f"INFO  boot_{sys.argv[2]} is Magisk-patched; original image SHA1={rec.get('SHA1')}")
	else:
	    print(f"INFO  boot_{sys.argv[2]} has no Magisk record (unpatched)")
	EOF
done
orig=$(grep -oP 'Magisk-patched; original image SHA1=\K[0-9a-f]+' "$SUM" | head -1 || true)
if [[ -n "$orig" ]]; then
	hit=""
	for f in "$I"/boot_*.img ${PKGDIR:+"$PKGDIR/boot.img"}; do
		[[ "$(sha1sum "$f" | cut -c1-40)" == "$orig" ]] && hit="$hit $(basename "$f")"
	done
	say "INFO  image matching Magisk's original SHA1:${hit:- none}"
fi

say "== installed devicetree (slot $active)"
d="$W/dt_$active"
rm -rf "$d"; mkdir -p "$d"
unpack_bootimg --boot_img "$I/vendor_boot_$active.img" --out "$d/vb" > "$d/vendor_boot-info.txt"
"${PY[@]}" "$H/moto_unpack.py" dtbs "$d/vb/dtb" "$d" vendor_boot > /dev/null
mkdtboimg dump "$I/dtbo_$active.img" -o "$d/dtbo-dump.txt" -b "$d/dtbo" > /dev/null
base="" ovl=""
for f in "$d"/vendor_boot-*.dtb; do [[ "$(fdtget "$f" / model 2>/dev/null)" == *Yupik* ]] && base=$f; done
for f in "$d"/dtbo.*; do [[ "$(fdtget "$f" / compatible 2>/dev/null)" == *yupik-Berlna* ]] && ovl=$f; done
[[ -n "$base" && -n "$ovl" ]] || die "berlna base/overlay not found"
say "INFO  berlna DTBO is entry $(basename "$ovl" | cut -d. -f2) of $(grep -c 'dt_table_entry\[' "$d/dtbo-dump.txt") (index is build-specific), board-id $(fdtget -tx "$ovl" / qcom,board-id)"
fdtoverlay -i "$base" -o "$d/berlna-effective.dtb" "$ovl"
"${PY[@]}" "$H/dt_compare.py" "$d/berlna-effective.dtb" "$OURDTB" "$REPO_ROOT" | tee "$W/installed-dt.txt" \
	|| say "FAIL  installed DT comparison failed"
sed -nE '/^(PASS|FAIL)/s/^/[installed DT] /p' "$W/installed-dt.txt" >> "$SUM"
if [[ -n "$PKGDIR" && -d "$OUT_DIR/firmware/effective" ]]; then
	cmp -s "$d/berlna-effective.dtb" "$OUT_DIR/firmware/effective/berlna-effective.dtb" \
		&& say "INFO  installed effective DT is byte-identical to the analysed package's" \
		|| say "INFO  installed effective DT DIFFERS from the analysed package's"
fi

say "== live ABL FDT (/sys/firmware/fdt)"
F="$I/live-abl-fdt.dtb"
live_status=0
"${PY[@]}" "$H/dt_compare.py" "$F" "$OURDTB" "$REPO_ROOT" > "$W/live-dt.txt" || live_status=$?
if ((live_status > 1)); then say "FAIL  live FDT comparison could not run"; fi
for check in 'stock fixed' 'every stock' splash; do
	grep -E "^(PASS|FAIL)  $check" "$W/live-dt.txt" | sed 's/^/[live FDT] /' | tee -a "$SUM" \
		|| say "FAIL  missing live FDT check: $check"
done
"${PY[@]}" - "$F" <<-'EOF' | tee -a "$SUM"
import struct, subprocess, sys
f = sys.argv[1]
def get(node, prop):
    return subprocess.run(['fdtget', '-tx', f, node, prop], capture_output=True, text=True).stdout.split()
ac = int(get('/', '#address-cells')[0], 16)
sc = int(get('/', '#size-cells')[0], 16)
c = [int(x, 16) for x in get('/memory', 'reg')]
step = ac + sc
banks = []
for i in range(0, len(c), step):
    a = 0
    for x in c[i:i + ac]: a = (a << 32) | x
    s = 0
    for x in c[i + ac:i + step]: s = (s << 32) | x
    banks.append((a, s))
print(f"INFO  /memory: {len(banks)} banks, #address-cells={ac} #size-cells={sc}, {'sorted' if banks == sorted(banks) else 'UNSORTED'}: "
      + ', '.join(f'0x{a:x}+0x{s:x}' for a, s in banks) + f"; total {sum(s for _, s in banks) / 2**30:.2f} GiB")
def num(prop):
    v = [int(x, 16) for x in get('/chosen', prop)]
    r = 0
    for x in v: r = (r << 32) | x
    return r, len(v)
(s0, n0), (e0, n1) = num('linux,initrd-start'), num('linux,initrd-end')
print(f"INFO  /chosen initrd 0x{s0:x}..0x{e0:x} ({e0 - s0} bytes, {n0}-cell values)")
sr = [int(x, 16) for x in get('/reserved-memory/splash_region', 'reg')]
print(f"INFO  live splash_region (after ABL rewrite): 0x{(sr[0] << 32) | sr[1]:x}+0x{(sr[2] << 32) | sr[3]:x}")
r = subprocess.run(['dtc', '-q', '-I', 'dtb', '-O', 'dts', '-o', '/dev/null', f], capture_output=True)
print("INFO  live FDT " + ("passes" if r.returncode == 0 else "FAILS") + " dtc's strict checks (U-Boot only needs libfdt)")
EOF
vr=$(stat -c %s "$W/dt_$active/vb/vendor_ramdisk")
br=$(stat -c %s "$W/boot_$active/ramdisk")
say "INFO  vendor ramdisk $vr + boot ramdisk $br = $((vr + br)) bytes (compare with the initrd range above: header-v3 concatenation)"

say "== bootloader chain"
for s in a b; do
	"${PY[@]}" "$H/moto_unpack.py" abl "$I/abl_$s.img" "$W/abl_$s-fv.bin" > /dev/null
	say "INFO  slot $s: ABL $(strings -n 8 "$W/abl_$s-fv.bin" | grep -oE 'MBM-[0-9.]+-[a-z_]+-[0-9a-f]+-[0-9]{6}' | sort -u | tr '\n' ' ')XBL $(strings -n 8 "$I/xbl_$s.img" | grep -oE 'MBM-[0-9.]+-[a-z_]+-[0-9a-f]+-[0-9]{6}' | sort -u | tr '\n' ' ')"
done
grep -q "$(strings -n 8 "$W/abl_$active-fv.bin" | grep -oE 'MBM-[0-9.]+-[a-z_]+-[0-9a-f]+-[0-9]{6}' | head -1)" "$GP" \
	&& say "PASS  active-slot ABL version == ro.boot.bootloader" || say "FAIL  active-slot ABL version != ro.boot.bootloader"
if [[ -n "$PKGDIR" && -f "$OUT_DIR/firmware/uefiplat-memorymap.txt" ]]; then
	strings -n 4 "$I/xbl_$active.img" | grep -E '^0x[0-9A-F]{8}, 0x[0-9A-F]{8}, "' > "$W/uefiplat-$active.txt" || true
	cmp -s "$W/uefiplat-$active.txt" "$OUT_DIR/firmware/uefiplat-memorymap.txt" \
		&& say "INFO  installed XBL uefiplat.cfg memory map == analysed package's" \
		|| say "INFO  installed XBL uefiplat.cfg memory map DIFFERS from the package's"
fi
# A scoped exception applies only to the active slot's boot descriptor and
# only after the ramdisk inspection finds a Magisk patch record.
if grep -q "^FAIL  boot:" "$W/avb-$active.txt"; then
	if grep -q "boot_$active is Magisk-patched" "$SUM"; then
		say "INFO  active boot AVB mismatch with a recorded Magisk patch"
	else
		say "FAIL  active boot descriptor mismatch without a Magisk record"
	fi
fi
fails=$(awk '/^FAIL|^\[(installed DT|live FDT)\] FAIL/ {count++} END {print count+0}' "$SUM")
say "== done: $SUM ($fails unexpected failures)"
(( fails == 0 ))
