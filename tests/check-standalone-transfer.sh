#!/usr/bin/env bash
# QEMU guestfwd serves one pinned release through a private pipe, no host listener.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
fit=$(realpath -e "${1:?private qualtrial directory}")
root=$(realpath -e "${2:?private release directory}")
(cd "$fit" && sha256sum -c --quiet SHA256SUMS && grep -q 'berlna.qualtrial=1' cmdline)
base=("$OUT_DIR"/p9-fit-r6.*)
(cd "$base" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256")
[[ -f $root/root.img && ! -L $root/root.img ]]
echo "c84c134e5f74b931e5204dab4a6c9472288b4213eb8ebdff04ed1c8b68815a77  $root/root.img" | sha256sum -c --quiet -
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
ln -s "$root/root.img" image
mkdir -p init/{dev,proc,sys,new,store,run,bin}
(cd init && cpio -id --quiet bin/busybox <"$fit/archive.cpio" && ln -s busybox bin/sh)
cp "$fit/root.pin" init/
cpio -i --quiet --to-stdout usr/lib/berlna/rootfs-step <"$fit/archive.cpio" >init/root-store
cat >serve <<'PY'
#!/usr/bin/python3 -I
import shutil, sys
assert sys.stdin.buffer.readline(512).split()[:2] == [b'GET', b'/root.img']
while sys.stdin.buffer.readline(512).strip():
    pass
with open('image', 'rb') as f:
    sys.stdout.buffer.write(b'HTTP/1.0 200 OK\r\nContent-Length: 2415919104\r\n\r\n')
    shutil.copyfileobj(f, sys.stdout.buffer, 256*1024)
PY
chmod 700 serve
cat >init/init <<'INIT'
#!/bin/sh
export PATH=/bin
/bin/busybox --install -s /bin
stop() { echo "P10 STOP $*"; poweroff -f; sleep 10; }
mount -t devtmpfs devtmpfs /dev && mount -t proc proc /proc &&
    mount -t sysfs sysfs /sys || stop mounts
. /root-store
ip link set eth0 up && ip addr add 172.16.42.1/24 dev eth0 || stop link
INIT
sed -n '/^\[ "$(awk .*MemAvailable/,/^    mv .*stop length/p' "$fit/init" >>init/init
grep -q 'stop length' init/init
cat >>init/init <<'INIT'
echo 'P10 TRANSFER'
verify_release && mount_release || stop release
echo 'P10 EXTERNAL ROOT'
INIT
sed -n '/^# Exercise the real guard/,$p' "$REPO_ROOT/emulation/phase9/standalone-init" >>init/init
chmod 755 init/init
(cd init && find . | cpio -o --quiet -H newc) >guest
timeout -k 5 265 qemu-system-aarch64 -M virt -cpu max -smp 4 -m 5120 -nographic -no-reboot \
    -kernel "$base/Image" -initrd guest -device virtio-net-device,netdev=link \
    -netdev "user,id=link,net=172.16.42.0/24,host=172.16.42.4,restrict=on,guestfwd=tcp:172.16.42.2:8080-cmd:$w/serve" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1 systemd.unit=fixture.service systemd.show_status=1' >log 2>&1 ||
    { grep -a 'P10 ' log || :; tail -15 log; exit 1; }
for marker in 'TRANSFER' 'EXTERNAL ROOT' 'SYSTEMD DISK ROOT' 'USER HOME' 'LOOP RELEASED'; do
    grep -aF "P10 $marker" log || { tail -15 log; exit 1; }
done
grep -a 'Power down' log
