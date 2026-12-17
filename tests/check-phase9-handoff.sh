#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need qemu-system-aarch64 aarch64-linux-gnu-gcc mkfs.ext4 cpio gzip timeout
umask 077
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
src=$REPO_ROOT/emulation/phase9
image=$OUT_DIR/phase7-emu-kernel/Image
echo "8ba9329c5774c6cf5a6b33c9a8cbb28c7935d877140d027ace48c21fda1ecbf3  $image" | sha256sum -c -
mkdir -p init/{bin,dev,sys,proc,store,new} disk/{stable,home} root/{bin,home}
zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" |
    (cd init && cpio -id --quiet bin/busybox)
ln -s busybox init/bin/sh
install -m755 "$src/init" init/init
cp init/bin/busybox root/bin
cat >root/finish <<'FINISH'
[ "$(/bin/busybox cat /home/data)" = retained ] && /bin/busybox echo 'P9 DISK ROOT'
/bin/busybox poweroff -f
FINISH
archive() { (cd init && find . | cpio -o --quiet -H newc | gzip -1); }
mkfs.ext4 -q -F -d root disk/stable/root.img 16M
(cd disk/stable && sha256sum root.img) >init/root.pin
touch init/second-stage
archive >disk/stable/second.gz
rm init/second-stage
cp "$image" disk/stable/Image
(cd disk/stable && sha256sum Image second.gz) >init/pins
aarch64-linux-gnu-gcc -static -Os -s -Wall -Wextra -Werror "$src/load.c" -o init/load
mkdir init/rescue
cp disk/stable/{Image,second.gz,root.img} init/rescue/
archive >first.gz
echo retained >disk/home/data
echo broken >disk/active
boot() {
    timeout -k 3 60 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1024 \
        -nic none -nographic -no-reboot -kernel "$image" -initrd first.gz \
        -drive "file=$1,format=raw,if=virtio" \
        -append "console=ttyAMA0 rdinit=/init panic=-1 quiet p9.rescue=$2" >console 2>&1 ||
        { tail -25 console; exit 1; }
    grep -F "P9 $3" console || { tail -25 console; exit 1; }
}
mkfs.ext4 -q -F -d disk store.img 128M
boot store.img 0 RESCUE
boot store.img 1 REPAIRED
e2fsck -fn store.img
boot store.img 0 'DISK ROOT'
grep -F 'P9 SECOND KERNEL' console
echo stable >disk/active
mv disk/stable/root.img original.img
mkfs.ext4 -q -F -d disk missing.img 128M
boot missing.img 0 ROOT-DAMAGED
boot missing.img 1 REPAIRED
grep -F 'P9 ROOT RESTORED' console
e2fsck -fn missing.img
boot missing.img 0 'DISK ROOT'
grep -F 'P9 SECOND KERNEL' console
mv original.img disk/stable/root.img
echo bad >>disk/stable/second.gz
mkfs.ext4 -q -F -d disk bad.img 128M
boot bad.img 0 DAMAGED
boot bad.img 1 REPAIRED
e2fsck -fn bad.img
boot bad.img 0 'DISK ROOT'
rm disk/stable/Image disk/active
mkfs.ext4 -q -F -d disk lost.img 128M
boot lost.img 1 REPAIRED
e2fsck -fn lost.img
boot lost.img 0 'DISK ROOT'
ln -s ../home/data disk/stable/Image
mkfs.ext4 -q -F -d disk unsafe.img 128M
sha256sum unsafe.img >unsafe.pin
boot unsafe.img 1 INVALID
sha256sum -c unsafe.pin
[[ $(debugfs -R 'cat /home/data' unsafe.img 2>/dev/null) == retained ]]
# Install from the independent seed into an empty release directory.
mkdir -p fresh/stable fresh/home
echo retained >fresh/home/data
mkfs.ext4 -q -F -d fresh fresh.img 128M
boot fresh.img 0 RESCUE
boot fresh.img 1 REPAIRED
e2fsck -fn fresh.img
boot fresh.img 0 'DISK ROOT'
grep -F 'P9 SECOND KERNEL' console
