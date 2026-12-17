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
mkdir -p init/{bin,dev,sys,proc,store} disk/{stable,home,bin}
zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" |
    (cd init && cpio -id --quiet bin/busybox)
ln -s busybox init/bin/sh
install -m755 "$src/init" init/init
cp init/bin/busybox disk/bin
cat >disk/finish <<'FINISH'
/bin/busybox echo 'P9 DISK ROOT'
/bin/busybox poweroff -f
FINISH
archive() { (cd init && find . | cpio -o --quiet -H newc | gzip -1); }
touch init/second-stage
archive >disk/stable/second.gz
rm init/second-stage
cp "$image" disk/stable/Image
(cd disk/stable && sha256sum Image second.gz) >init/pins
aarch64-linux-gnu-gcc -static -Os -s -Wall -Wextra -Werror "$src/load.c" -o init/load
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
echo bad >>disk/stable/second.gz
mkfs.ext4 -q -F -d disk bad.img 128M
boot bad.img 0 DAMAGED
boot bad.img 1 DAMAGED
