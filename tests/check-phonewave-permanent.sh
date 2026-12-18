#!/usr/bin/env bash
# Offline capture comparison, diskless ext4 control and bounded write tests.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
pkg=$(realpath -e "${1:?private candidate directory}")
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
for name in boot_a installer; do
    (cd "$pkg/$name" && sha256sum --quiet -c SHA256SUMS)
done
python3 -IB - "$REPO_ROOT" "$OUT_DIR" <<'PYTEST'
from pathlib import Path
import sys
repo, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo/'scripts/host'))
import phase9_target as t
from standalone_binding import r2_binding
before = t.pinned(out/'milestone-boot24/acm.log', t.CAPTURE)
after = t.pinned(out/'milestone-boot27/acm.log', '698c4e9e009772cf31a1c0fe41e4b91f6a3d9d528b0aaaeb411e99145cd8ae54')
t.compare_observation(before, after)
r2_binding(out, t.observation(after))
assert b'phone-init: rescue: No system installed' in after and b"Can't find ext4 filesystem" not in after
for bad in (after + after, after.replace(b'4096 1 31229952', b'4096 0 31229952'),
            after.replace(b'463615960', b'463615961')):
    try:
        t.compare_observation(before, bad)
    except ValueError:
        continue
    raise AssertionError('accepted inconsistent mapping')
print('PASS #24/#27 mapping, R2 GUIDs, reject duplicates, writable disk and wrong size')
PYTEST
for t in standalone-window install-window install-core install-end-to-end; do
    cc -Wall -Wextra -Werror -O2 -fsanitize=undefined -I tools/standalone "tests/$t.c" \
        tools/standalone/{install-core,sha256}.c -o "$w/$t"
    "$w/$t"
done
cc -Wall -Wextra -Werror -O2 -DTARGET_TEST -I "$pkg/boot_a" tools/standalone/target.c -o "$w/target"
"$w/target"
cd "$w"
q=$OUT_DIR/phonewave-berlna/UNSAFE-boot27
kernel=$OUT_DIR/p9-fit-r6.hDdp2OoJ/Image
echo "a7ec77225ed9e43e4d033f11bd3aa85b0382adef32277cf1e2c340a37a61ea51  $kernel" | sha256sum --quiet -c -
mkdir -p root/{bin,dev,proc,newroot}
(cd root && zstd -qdc "$q/frame.zst" | cpio --quiet -id bin/busybox)
echo 'b2cc0531f9ac891b3d53d2f574764ae04a3143cd7b7f58a1e918d369938ae516  root/bin/busybox' | sha256sum --quiet -c -
cat >root/init <<'INIT'
#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
echo BEGIN-SILENT
mount -t ext4 -o ro /dev/ram0 /newroot || echo EXPECTED-REFUSAL
echo BEGIN-LOUD
mount -t ext4 -o ro,loud /dev/ram0 /newroot || echo EXPECTED-REFUSAL
echo END-LOUD
poweroff -f
INIT
chmod 755 root/init
(cd root && find . | cpio -o --quiet -H newc) >test.cpio
timeout 20 qemu-system-aarch64 -machine virt -cpu cortex-a72 -m 1024 -smp 2 \
    -nodefaults -display none -nic none -monitor none -serial stdio -no-reboot \
    -kernel "$kernel" -initrd test.cpio -append 'rdinit=/init console=ttyAMA0 loglevel=8 panic=-1' >log
grep -E 'BEGIN-|END-LOUD|EXPECTED-REFUSAL|find ext4' log
[[ $(grep -c EXPECTED-REFUSAL log) == 2 ]]
[[ $(sed -n '/BEGIN-SILENT/,/BEGIN-LOUD/p' log | grep -c 'find ext4') == 0 ]]
[[ $(sed -n '/BEGIN-LOUD/,/END-LOUD/p' log | grep -c 'find ext4') == 1 ]]
echo "PASS #27 BusyBox and kernel suppress ext4 diagnostic unless loud"

# Test only the installed mount function with one read-only ext4 and a blank RAM disk.
# This fixture cannot establish GPT identity, UFS write isolation or ABL behavior.
store=$OUT_DIR/phonewave-berlna/permanent-host/userdata.ext4
image=$pkg/boot_a/boot_a.img
[[ -f $store && ! -L $store && -f $image && ! -L $image ]]
gzip -dc "$pkg/boot_a/kernel.gz" >Image
echo '2456f643f5d0bffda6ca90b0b61699603591884e6cfdb81cf9bcdb1779a03c7d  Image' | sha256sum -c --quiet -
sed 's/^int main(void)/int production_main(void)/' "$REPO_ROOT/tools/standalone/target.c" >fixture.c
cat >>fixture.c <<'C'
int main(void)
{
    int blank = open("/dev/ram0", O_RDONLY), data = open("/dev/vda", O_RDONLY);
    return blank < 0 || data < 0 || !phonewave_root(blank) || phonewave_root(data);
}
C
aarch64-linux-gnu-gcc -static -Os -s -Wall -Werror -DINSTALL_BIND -DPHONEWAVE_ROOT \
    -I"$pkg/boot_a" -I"$REPO_ROOT/tools/standalone" fixture.c \
    "$REPO_ROOT/tools/standalone/sha256.c" -o root/test
mkdir root/sys root/run
python3 -IB - "$pkg/boot_a/ramdisk.cpio.zst" <<'CPIO'
import pathlib, subprocess, sys
p = subprocess.run(['zstd','-qdc',sys.argv[1]],capture_output=True)
assert p.stdout.startswith(b'070701')
subprocess.run(['cpio','-idu','--quiet','init','lib/firmware*','usr/lib/berlna/*'],input=p.stdout,cwd='root',check=True)
CPIO
mv root/init packed-init
cat >root/init <<'INIT'
#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
stop() { echo "STOP $*"; poweroff -f; }
INIT
sed -n '/^\/bin\/bindroot /,/^for udc /{ /^for udc /d; s@^/bin/bindroot @/test @; p; }' packed-init >>root/init
cat >>root/init <<'INIT'
[ -f /newroot/usr/lib/phonewave-system/root ] &&
    [ -x /newroot/usr/lib/systemd/systemd ] &&
    [ -d /newroot/usr/lib/modules/$(uname -r)/firmware ] && echo PASS-ROOT
poweroff -f
INIT
chmod 755 root/init
(cd root && find . | cpio -o --quiet -H newc) >fixture.cpio
timeout 24 qemu-system-aarch64 -machine virt -cpu cortex-a72 -m 1024 -smp 2 \
    -nodefaults -display none -nic none -monitor none -serial stdio -no-reboot \
    -kernel Image -initrd fixture.cpio -append 'rdinit=/init console=ttyAMA0 loglevel=8 panic=-1' \
    -drive "if=none,id=r,format=raw,readonly=on,file=$store" -device virtio-blk-device,drive=r >fixture.log
grep -q '^PASS-ROOT' fixture.log || { tail -15 fixture.log | sed -E 's/[0-9a-f-]{36}/PRIVATE/g'; exit 1; }
echo 'PASS blank refused, official ext4 and FIT firmware mounted without boot_a in ARM64 QEMU'
