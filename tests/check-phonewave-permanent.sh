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
