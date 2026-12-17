#!/usr/bin/env bash
# Host-only. QEMU gets regular files created here, no host block devices.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need qemu-system-aarch64 mkfs.ext4 debugfs e2fsck cpio sha256sum timeout
umask 077
w=$(mktemp -d "$OUT_DIR/berlna-p9.XXXXXXXX")
trap 'rm -rf "$w"' EXIT
cd "$w"
mkdir -p init/{dev,proc,sys,store,src,new,bin,sbin} media
zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" |
    (cd init && cpio -id --quiet bin/busybox)
cp "$REPO_ROOT/tests/phase9-init" init/init
chmod +x init/init
cp "$REPO_ROOT/tools/persistent-root/releases" init/
ln -s busybox init/bin/sh
sed -i '2i/bin/busybox --install -s /bin' init/init
kernel=$OUT_DIR/phase7-emu-kernel/Image
kp=8ba9329c5774c6cf5a6b33c9a8cbb28c7935d877140d027ace48c21fda1ecbf3
rp=6cea47662c27d42aebc5ae5f55af7039aacae7267b4b4586a6a668892a806e97
cp "$kernel" media/Image
cp "$OUT_DIR/milestone-boot17/rootfs/rootfs.tar.gz" media/
echo "$kp  media/Image" | sha256sum -c -
echo "$rp  media/rootfs.tar.gz" | sha256sum -c -
make_media() {
    echo "$rp $kp" >init/pins
    (cd init && find . | cpio --quiet -o -H newc | gzip -1 >../init.gz)
    mkfs.ext4 -q -F -d media "$1" 1G
}
boot() {
    local mode=$1 expected=$2 disk=${3:-} args=()
    if [[ -n $disk ]]; then
        args=(-drive "file=$disk,format=raw,if=virtio,readonly=on")
    fi
    timeout -k 3 300 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536         -nographic -no-reboot -nic none -kernel "$kernel" -initrd init.gz         -drive file=store.img,format=raw,if=virtio "${args[@]}"         -append "console=ttyAMA0 rdinit=/init panic=-1 quiet p9=$mode" >console 2>&1 ||
        { tail -20 console; exit 1; }
    grep -F "P9 $expected" console || { tail -20 console; exit 1; }
}
mkfs.ext4 -q -F store.img 4G
make_media first.img
boot boot RESCUE-selection
boot bad REFUSED first.img
boot install STAGED first.img
original=$(awk '/P9 STAGED/{print $NF}' console | tr -d '\r')
debugfs -R "dump /$original/Image installed" store.img 2>/dev/null
echo "$kp  installed" | sha256sum -c -
kernel=$w/installed
boot boot FIRST
boot boot PERSISTED
# Add an identifiable update to the test distribution.
gzip -dc media/rootfs.tar.gz >next.tar
mkdir etc
echo updated >etc/p9-release
tar -rf next.tar etc/p9-release
gzip -1 <next.tar >next.gz
mv next.gz media/rootfs.tar.gz
rp=$(sha256sum media/rootfs.tar.gz | cut -d' ' -f1)
make_media second.img
boot update STAGED second.img
candidate=$(awk '/P9 STAGED/{print $NF}' console | tr -d '\r')
[[ $original != "$candidate" ]]
boot crash UNCONFIRMED
grep -F "P9 SELECT $candidate" console
boot boot PERSISTED
grep -F "P9 SELECT $original" console
boot retry RETRY
boot confirm CONFIRMED
boot boot PERSISTED
grep -F "P9 SELECT $candidate" console
grep -F "P9 UPDATED" console
boot clean CLEAN
LC_ALL=C e2fsck -fn store.img 2>&1 | tee check.log
if grep -Ei 'wrong|warning|fix\?|clear\?|errors|inconsistent' check.log; then
    die "unclean filesystem after guest unmount"
fi
