#!/usr/bin/env bash
# READ-ONLY backup of berlna boot-chain and bootloader partitions over ADB root.
#
# Runs on the phone ONLY: getprop, id, ls/readlink of /dev/block/by-name,
# blockdev --getsize64, sha256sum and cat of the allowlisted block devices,
# and cat of /sys/firmware/fdt (the FDT ABL passed to the running kernel).
# Nothing is written, created or changed on the phone (no temp files: data is
# streamed with `adb exec-out`). Device-unique and security-sensitive
# partitions are refused even if requested.
#
# Requires the human owner's approval for this specific read-only operation:
#   scripts/device-readonly-backup.sh --owner-approved-read-only
#
# Output: $OUT_DIR/device-backup (mode 0700, outside the repository). It holds
# proprietary firmware and device identifiers (getprop, live FDT): NEVER commit
# or upload it.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

[[ "${1:-}" == --owner-approved-read-only ]] || die "refusing: pass --owner-approved-read-only (owner approval for a read-only extraction)"
need adb sha256sum

BASES=(boot vendor_boot dtbo vbmeta vbmeta_system
       abl xbl xbl_config aop tz hyp devcfg keymaster cpucp qupfw shrm storsec uefisecapp prov)
# Never read: device-unique calibration/identity/keys, user data, anti-rollback/RPMB-adjacent state.
DENY='^(persist|prodpersist|modemst[12]|fsg_[ab]|fsc|devinfo|frp|utags|utagsBackup|cid|hw|carrier|ddr|uefivarstore|rtice|connsec|tzsc|ssd|apdp|metadata|misc|userdata|super|sd[a-z])$'

B="$OUT_DIR/device-backup"
umask 077
mkdir -p "$B/images"
chmod 700 "$B"

[[ "$(adb get-state 2>/dev/null)" == device ]] || die "no single authorized ADB device"
(( $(adb devices | tail -n +2 | grep -c 'device$') == 1 )) || die "exactly one ADB device required"
[[ "$(adb shell getprop ro.product.device | tr -d '\r')" == berlna ]] || die "not a berlna"
adb exec-out su -c id | grep -q 'uid=0(root)' || die "no root shell (su)"

adb shell getprop > "$B/getprop.txt"            # private: contains identifiers
adb exec-out su -c 'cd /dev/block/by-name && for p in *; do d=$(readlink -f "$p"); echo "$p $d $(blockdev --getsize64 "$d" 2>/dev/null)"; done' \
	> "$B/partitions.txt"
log "slot $(adb shell getprop ro.boot.slot_suffix | tr -d '\r'), $(wc -l < "$B/partitions.txt") partitions listed"

: > "$B/verification.txt"
fail=0
for base in "${BASES[@]}"; do
	for s in _a _b; do
		p="$base$s"
		[[ "$p" =~ $DENY || "$base" =~ $DENY ]] && die "denylisted partition $p"
		[[ "$p" =~ ^[a-z_]+$ ]] || die "odd partition name $p"
		read -r dsize dsha < <(adb exec-out su -c "d=/dev/block/by-name/$p; [ -b \$d ] || exit 3; echo \$(blockdev --getsize64 \$d) \$(sha256sum \$d | cut -d' ' -f1)" | tr -d '\r') \
			|| { echo "FAIL $p: not readable" | tee -a "$B/verification.txt"; fail=1; continue; }
		adb exec-out su -c "cat /dev/block/by-name/$p" > "$B/images/$p.img"
		hsize=$(stat -c %s "$B/images/$p.img")
		hsha=$(sha256sum "$B/images/$p.img" | cut -d' ' -f1)
		if [[ "$hsize" == "$dsize" && "$hsha" == "$dsha" ]]; then r=PASS; else r=FAIL; fail=1; fi
		echo "$r $p size=$hsize/$dsize sha256=$hsha" | tee -a "$B/verification.txt"
	done
done

adb exec-out su -c 'cat /sys/firmware/fdt' > "$B/images/live-abl-fdt.dtb"
dsha=$(adb exec-out su -c 'sha256sum /sys/firmware/fdt' | cut -c1-64)
[[ "$(sha256sum "$B/images/live-abl-fdt.dtb" | cut -c1-64)" == "$dsha" ]] && r=PASS || { r=FAIL; fail=1; }
echo "$r live-abl-fdt size=$(stat -c %s "$B/images/live-abl-fdt.dtb") sha256=$dsha" | tee -a "$B/verification.txt"

(cd "$B/images" && sha256sum -- * > ../SHA256SUMS.images)
log "$(grep -c ^PASS "$B/verification.txt") PASS, $(grep -c ^FAIL "$B/verification.txt" || true) FAIL -> $B"
exit $fail
