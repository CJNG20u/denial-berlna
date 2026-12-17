#!/usr/bin/env bash
# Run the exact read-only ACM query with the preserved r6 shell against fake sysfs.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
fit=("$OUT_DIR"/p9-fit-r6.*)
(cd "${fit[0]}" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256")
image=$OUT_DIR/phase7-emu-kernel/Image
echo "8ba9329c5774c6cf5a6b33c9a8cbb28c7935d877140d027ace48c21fda1ecbf3  $image" | sha256sum -c -
mkdir ram
cd ram
# The FIT adds NUL padding after the single zstd frame.
head -c 10395154 "${fit[0]}/ramdisk.cpio.zst" | zstd -dc >../archive
echo "a170a847204c8af63a0e54acb456ae31dedacfb8373d50f7aaffa30319ac9cf9  ../archive" | sha256sum -c -
cpio --quiet -id bin/busybox <../archive
ln -s busybox bin/sh
ln -s busybox bin/cat
disk=sys/devices/platform/soc@0/1d84000.ufshc/host0/target0:0:0/0:0:0:4/block/sdb
bat=sys/class/power_supply/qcom-battmgr-bat
mkdir -p sys/class/block "$disk"/{queue,sdb27} "$bat" dev
ln -s "/$disk/sdb27" sys/class/block/sdb27
echo Charging >"$bat/status"
echo 494845952 >"$disk/size"
echo 4096 >"$disk/queue/logical_block_size"
echo 1 >"$disk/ro"
echo 31229952 >"$disk/sdb27/start"
echo 463615960 >"$disk/sdb27/size"
echo 1 >"$disk/sdb27/ro"
echo 65:11 >"$disk/sdb27/dev"
printf '%s\n' MAJOR=65 MINOR=11 DEVNAME=sdb27 DEVTYPE=partition PARTN=27 PARTNAME=userdata \
    PARTUUID=11111111-2222-3333-4444-555555555555 >"$disk/sdb27/uevent"
printf '%s\n' '#!/bin/sh' 'export PATH=/bin' >init
python3 -I -B -c 'import sys; sys.path.insert(0,sys.argv[1]); import monitor; print(monitor.PROBE)' "$REPO_ROOT/scripts/host" >>init
echo '/bin/busybox poweroff -f' >>init
chmod +x init
find . | cpio --quiet -o -H newc >../probe.cpio
cd ..
timeout -k 3 40 qemu-system-aarch64 -M virt -cpu max -m 768 -nic none -nographic -no-reboot \
    -kernel "$image" -initrd probe.cpio -append 'console=ttyAMA0 rdinit=/init quiet panic=-1' >console 2>&1
python3 -I -B - "$REPO_ROOT/scripts/host" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import monitor
lines = open('console').read().splitlines()
assert 'P9BAT Charging' in lines and 'P9END' in lines, lines[-6:]
assert [monitor.mapping(line) for line in lines if line.startswith('P9MAP ')] == ['4'], lines[-6:]
print('PASS r6 BusyBox sysfs query, remapped disk letter, UFS LUN and userdata geometry')
PY
