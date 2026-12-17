#!/usr/bin/env bash
# One-shot authenticated 4 KiB write over disposable virtual PCI UFS only.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
bound=$(realpath -e "${1:?bound QEMU object directory}")
template=$(realpath -e "${2:?pinned GPT template}")
(cd "$bound" && sha256sum -c --quiet SHA256SUMS)
base=("$OUT_DIR"/p9-fit-r6.*)
(cd "$base" && sha256sum -c --quiet "SHA256SUMS")
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
cd "$w"
export TMPDIR="$w"
mkdir -p init/{bin,sys,proc,dev}
(cd init && cpio -id --quiet bin/busybox <"$base/archive.cpio" && ln -s busybox bin/sh)
cp "$bound/obj/drivers/ufs/host/ufshcd-pci.ko" init/pci.ko
aarch64-linux-gnu-gcc -static -Wall -Wextra -Werror -Os -s \
    "$REPO_ROOT/tests/standalone-window-write.c" -o init/check
python3 -I -B - "$REPO_ROOT" "$OUT_DIR" "$template" <<'PY'
import struct, sys, zlib
from pathlib import Path
repo, out, template = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo/'scripts/host'))
import phase9_target as t
from standalone_binding import r2_binding
layout = list(t.template_entries(t.pinned(template, t.TEMPLATE)))
ref = t.pinned(out/'device-backup/partitions.txt', t.REFERENCE)
unique = t.observation(t.pinned(out/'milestone-boot24/acm.log', t.CAPTURE))
boot = r2_binding(out, unique)
sizes = {n: int(s) for n, _, s in (r.split() for r in ref.decode().splitlines())}
for lun in range(6):
    size = sizes['sd' + chr(97 + lun)]
    end = size // 4096 - 1
    table = bytearray(16384)
    for l, i, name, start, last, _ in layout:
        if l != lun:
            continue
        guid = bytes([i, l + 1])
        if name == 'userdata':
            last, guid = end - 5, unique
        if name == 'boot_a':
            guid = boot
        struct.pack_into('<16s16sQQQ72s', table, (i - 1) * 128,
                         b'type', guid, start, last, 0, name.encode('utf-16-le'))
    with open(str(lun), 'xb') as f:
        f.truncate(size)
        mbr = bytearray(512)
        mbr[450] = 0xee
        struct.pack_into('<II', mbr, 454, 1, end)
        mbr[510:] = b'\x55\xaa'
        f.write(mbr)
        for at, other, start in ((1, end, 2), (end, 1, end - 4)):
            hdr = bytearray(struct.pack('<8sIIIIQQQQ16sQIII', b'EFI PART', 65536,
                92, 0, 0, at, other, 6, end - 5, bytes([lun + 1]), start,
                128, 128, zlib.crc32(table)))
            struct.pack_into('<I', hdr, 16, zlib.crc32(hdr))
            f.seek(at * 4096)
            f.write(hdr)
            f.seek(start * 4096)
            f.write(table)
PY
cat >init/init <<'INIT'
#!/bin/sh
export PATH=/bin
/bin/busybox --install -s /bin
stop() { echo "P10 STOP $*"; poweroff -f; sleep 5; }
mount -t devtmpfs devtmpfs /dev && mount -t proc proc /proc &&
    mount -t sysfs sysfs /sys && insmod /pci.ko || stop setup
tries=0
while :; do
    target=
    for node in /sys/class/block/sd?27; do
        [ -e "$node" ] || continue
        case "$(readlink -f "$node")" in
            *:0:0:4/block/sd?/sd?27)
                [ -z "$target" ] || stop duplicate
                [ -b "/dev/${node##*/}" ] && target=$node ;;
        esac
    done
    [ -n "$target" ] && break
    tries=$((tries + 1)); [ "$tries" -lt 20 ] || stop wait; sleep 1
done
sleep 1
dev=/dev/${target##*/}
disk=$(dirname "$(readlink -f "$target")")
set -- /sys/module/*/parameters/qemu_thermal
[ "$#" = 1 ] && thermal=$1 || stop thermal-param
set -- /sys/module/*/parameters/qemu_window
[ "$#" = 1 ] && window=$1 || stop window-param
mode=full
case " $(cat /proc/cmdline) " in
    *" window.test=stale "*) mode=stale ;;
    *" window.test=wrong "*) mode=wrong ;;
esac
/check "$dev" "$disk/diskseq" "$thermal" "$window" 3903744 "$mode"
status=$?
echo "P10 STATUS $status"
poweroff -f
INIT
chmod 755 init/init
(cd init && find . | cpio -o --quiet -H newc) >guest.cpio
protected() {
    python3 -I - <<'CHECK'
import hashlib, os
for lun in range(6):
    with open(str(lun), 'rb') as f:
        h = hashlib.sha256()
        length = os.fstat(f.fileno()).st_size
        ranges = [(0, 15989735424), (253361106944, length)] if lun == 4 else [(0, length)]
        for start, end in ranges:
            f.seek(start)
            while f.tell() < end:
                data = f.read(min(4 << 20, end - f.tell()))
                if not data:
                    raise RuntimeError('short disk')
                h.update(data)
        print(lun, length, h.hexdigest())
CHECK
}
grep -q 'test_revoke();' "$bound/src/drivers/ufs/core/ufshcd.c"
protected >baseline
args=()
for i in {0..5}; do
    args+=(-drive "file=$i,format=raw,if=none,id=d$i" -device "ufs-lu,drive=d$i,bus=ufs0,lun=$i")
done
run() {
    local mode=$1 marker=$2
    local cmd='console=ttyAMA0 rdinit=/init panic=-1'
    [[ $mode == full ]] || cmd+=" window.test=$mode"
    timeout -k 3 90 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -nic none \
        -nographic -no-reboot -kernel "$bound/obj/arch/arm64/boot/Image" \
        -initrd guest.cpio -device ufs,id=ufs0 "${args[@]}" \
        -append "$cmd" >"log.$mode" 2>&1 ||
        { tail -16 "log.$mode"; exit 1; }
    grep -aE 'P10 |Power down|Data Protect|Write Protect' "log.$mode" || :
    grep -aq "$marker" "log.$mode" && grep -aq 'P10 STATUS 0' "log.$mode" &&
        grep -aq 'Power down' "log.$mode" &&
        grep -aq 'P10 window write denied' "log.$mode" &&
        ! grep -aE 'BUG:|WARNING:|Kernel panic|I/O error' "log.$mode" ||
        { tail -20 "log.$mode"; exit 1; }
    if [[ $mode != full ]] && grep -aq 'P10 window write admitted' "log.$mode"; then
        echo "unexpected admitted write in $mode mode"; exit 1
    fi
    protected >"protected.$mode"
    cmp baseline "protected.$mode"
    python3 -I - "$mode" <<'ZERO'
import sys
with open('4', 'rb') as f:
    f.seek(3903744 * 4096)
    target = f.read(4096)
if sys.argv[1] == 'full':
    assert target == bytes(range(256)) * 16
else:
    assert target == bytes(4096)
ZERO
}
# A stale thermal witness and a one-bit payload change must each consume and deny.
run stale 'P10 stale denied'
run wrong 'P10 wrong denied'
run full 'P10 window readback ok'
grep -aq 'P10 window write admitted' log.full &&
    grep -aq 'P10 window flush admitted' log.full &&
    grep -aq 'P10 window write denied' log.full &&
    grep -aq 'P10 window fsync ok' log.full ||
    { tail -20 log.full; exit 1; }
python3 -I - <<'PY'
with open('4', 'rb') as f:
    for block, value in ((3903743, bytes(4096)), (3903745, bytes(4096))):
        f.seek(block * 4096)
        assert f.read(4096) == value, block
print('PASS authenticated 4 KiB write, stale/wrong/retry/adjacent denial, flush, readback and protected regions')
PY
