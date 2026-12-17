#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
build=$(realpath -e "${1:?QEMU-only object directory}")
(cd "$build" && sha256sum -c --quiet SHA256SUMS)
base=("$OUT_DIR"/p9-fit-r6.*)
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
mkdir -p init/{bin,proc,sys,dev}
(cd init && cpio -id --quiet bin/busybox <"$base/archive.cpio" && ln -s busybox bin/sh)
cp "$build/obj/drivers/ufs/host/ufshcd-pci.ko" init/pci.ko
aarch64-linux-gnu-gcc -static -Wall -Werror -Os -s "$REPO_ROOT/tests/standalone-ufs.c" -o init/check
cat >init/init <<'INIT'
#!/bin/sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
insmod /pci.ko
sleep 4
/check
echo "P10 STATUS $?"
poweroff -f
INIT
chmod 755 init/init
(cd init && find . | cpio -o --quiet -H newc) >guest.cpio
args=()
for n in 0 4; do
    truncate -s 253361127424 "disk$n"
    args+=(-drive "file=disk$n,format=raw,if=none,id=d$n"
           -device "ufs-lu,drive=d$n,bus=ufs0,lun=$n")
done
timeout -k 3 95 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -nic none -nographic -no-reboot \
    -kernel "$build/obj/arch/arm64/boot/Image" -initrd guest.cpio -device ufs,id=ufs0 "${args[@]}" \
    -append 'console=ttyAMA0 rdinit=/init panic=-1' >log 2>&1 || { tail -16 log; exit 1; }
grep -E 'P10|Data Protect|Write Protect|WARNING:|BUG:|Power down' log
grep -q 'P10 STATUS 0' log && grep -q 'P10 FLUSH' log && grep -q 'Power down' log || exit 1
! grep -E 'WARNING:|BUG:|Kernel panic' log || exit 1
python3 -I - <<'PY'
for lun in (0,4):
    with open(f'disk{lun}', 'rb') as f:
        for block in (0,1,3903743,3903744,61855738,61855739,61855743):
            f.seek(block*4096)
            assert f.read(4096) == bytes([90 if lun==4 and block in (3903744,61855738) else 0])*4096
print('PASS virtual UFS post-shutdown readback on both LUNs')
PY
