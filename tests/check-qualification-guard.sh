#!/usr/bin/env bash
# Use the actual ARM64 BusyBox applets, an isolated tree and synthetic sensors.
set -euo pipefail
umask 077
repo=$(realpath "$(dirname "$0")/..")
fit=$(realpath "$1")
root=$(realpath "$2")
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
cpio -id --quiet bin/busybox <"$fit/archive.cpio"
mkdir -p new/{usr/lib/berlna,etc/systemd/system/berlna-session-guard.service.d}
cp "$root/root/usr/lib/berlna/session-guard" new/usr/lib/berlna/
sed -e "s@/new/@$w/new/@g" -e 's@-c /dev/ttyGS0@-c /dev/null@' "$repo/tools/standalone/qualification-guard" >install
stop() { echo "stop $1"; exit 1; }
sed() { qemu-aarch64-static bin/busybox sed "$@"; }
sha256sum() { qemu-aarch64-static bin/busybox sha256sum "$@"; }
chmod() { qemu-aarch64-static bin/busybox chmod "$@"; }
source ./install
bash -n "$dst"
grep -qx 'Environment=BERLNA_SESSION_MAX_SEC=90' "$unit"
# Substitute only local test sources and notification. Keep all sensor limits.
command sed -e "s@/sys/@$w/sys/@g;s@/dev/kmsg@$w/kmsg@g;s@/dev/ttyGS0@$w/tty@g" \
    -e 's/^systemd-notify --ready/true/' -e 's/systemd-notify WATCHDOG=1/exit 0/' "$dst" >fixture
i=0
for name in xo quiet sdm-skin chg-skin pm7325 qcom-battmgr-bat gpuss0 gpuss1; do
    zone=sys/class/thermal/thermal_zone$((i++))
    mkdir -p "$zone"
    [[ $name == qcom-battmgr-bat ]] || name+=-thermal
    echo "$name" >"$zone/type"
    echo enabled >"$zone/mode"
    echo 37000 >"$zone/temp"
done
bash fixture >log
grep -q '^P10 GUARD running ' tty
grep -q 'gpuss1-thermal=37000' tty
echo 80000 >"$zone/temp"
if bash fixture >log; then exit 1; fi
grep -q 'STOP gpuss1-thermal unsafe' log
echo 37000 >"$zone/temp"
command sed "s@$w/tty@/dev/full@g" fixture >fault
if bash fault >log 2>&1; then exit 1; fi
grep -q 'STOP telemetry' log
echo 'PASS pinned guard instrumentation, eight zones, hot GPU and output failure'
command sed 's/elapsed=$((SECONDS - start))/elapsed=90/' fixture >limit
bash limit >log
grep -qx 'P10 GUARD limit' tty
echo 'PASS simulated trial deadline'
