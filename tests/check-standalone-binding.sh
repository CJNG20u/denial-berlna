#!/usr/bin/env bash
# Synthesize six disposable UFS LUNs. Never attach host devices to the VM.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
fit=$(realpath -e "${1:?combined trial directory}")
template=$(realpath -e "${2:?pinned GPT template}")
shadow=0
if [[ $# == 3 && $3 == --rescue-shadow ]]; then
    shadow=1
    (cd "$fit" && sha256sum -c --quiet SHA256SUMS && grep -q 'berlna.discovery=1' cmdline)
else
    (cd "$fit" && sha256sum -c --quiet SHA256SUMS && grep -q 'berlna.qualtrial=1' cmdline)
fi
base=("$OUT_DIR"/p9-fit-r6.*)
(cd "$base" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256")
build=("$OUT_DIR"/p9-discovery.*)
if [[ $# == 4 || $# == 5 ]]; then
    bound=$(realpath -e "$3")
    store=$(realpath -e "$4")
    (cd "$bound" && sha256sum -c --quiet SHA256SUMS)
    cmp "$fit/root.pin" "$store/root.pin"
    [[ -f $store/userdata.ext4 && ! -L $store/userdata.ext4 && $(stat -c %s "$store/userdata.ext4") == 237371371520 ]]
    if [[ $# == 5 ]]; then
        seed=$(realpath -e "$5")
        [[ -f $seed/root.img && ! -L $seed/root.img && $seed != *,* ]]
        (cd "$seed" && echo 'c84c134e5f74b931e5204dab4a6c9472288b4213eb8ebdff04ed1c8b68815a77  root.img' | sha256sum -c --quiet -)
        cmp "$fit/root.pin" "$seed/root.pin"
    fi
    w=$(mktemp -d "$OUT_DIR/durable-test.XXXXXXXX")
else
    [[ $# == 2 || $shadow == 1 ]]
    w=$(mktemp -d)
fi
trap 'rm -rf "$w"' EXIT
cd "$w"
export TMPDIR="$w"
mkdir -p init/{bin,sys,proc,dev}
(cd init && cpio -id --quiet bin/busybox <"$fit/archive.cpio" && ln -s busybox bin/sh)
cp "$build/obj/drivers/ufs/host/ufshcd-pci.ko" init/pci.ko
echo '2a0705c5ce0bf929fcfba4795caaf774d644e83917aa5bacf22b78ab7336eea4  init/pci.ko' | sha256sum -c --quiet -
cp "$fit/target" init/physical
python3 -I -B - "$REPO_ROOT" "$OUT_DIR" "$template" <<'PY'
import hashlib, struct, sys, zlib
from pathlib import Path
repo, out, template = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo/'scripts/host'))
import phase9_target as t
from standalone_binding import r2_binding
layout = list(t.template_entries(t.pinned(template,t.TEMPLATE)))
ref = t.pinned(out/'device-backup/partitions.txt',t.REFERENCE)
unique = t.observation(t.pinned(out/'milestone-boot24/acm.log',t.CAPTURE))
boot = r2_binding(out,unique)
sizes = {n:int(s) for n,_,s in (r.split() for r in ref.decode().splitlines())}
for lun in range(6):
    size = sizes['sd'+chr(97+lun)]
    end = size//4096-1
    table = bytearray(16384)
    for l,i,name,start,last,_ in layout:
        if l != lun:
            continue
        guid = bytes([i,l+1])
        if name == 'userdata':
            last, guid = end-5, unique
        if name == 'boot_a':
            guid = boot
        struct.pack_into('<16s16sQQQ72s',table,(i-1)*128,b'type',guid,start,last,0,name.encode('utf-16-le'))
    with open(str(lun),'xb') as f:
        f.truncate(size)
        mbr = bytearray(512)
        mbr[450] = 0xee
        struct.pack_into('<II',mbr,454,1,end)
        mbr[510:] = b'\x55\xaa'
        f.write(mbr)
        for at,other,start in ((1,end,2),(end,1,end-4)):
            hdr = bytearray(struct.pack('<8sIIIIQQQQ16sQIII',b'EFI PART',65536,92,0,0,at,other,
                6,end-5,bytes([lun+1]),start,128,128,zlib.crc32(table)))
            struct.pack_into('<I',hdr,16,zlib.crc32(hdr))
            f.seek(at*4096)
            f.write(hdr)
            f.seek(start*4096)
            f.write(table)
        if lun == 3:
            data = (out/'device-backup/images/boot_a.img').read_bytes()
            t.require(hashlib.sha256(data).hexdigest() ==
                      '0d0d2d7602e2f3d38e28dade70d75215a2ef97e2f228c77efc0caaaaabc2d774','boot pin')
            f.seek(163552*4096)
            f.write(data)
# Exact same checker with PCI path substituted for platform transport.
Path('inspect.c').write_text((repo/'kernel/phase9/inspect.c').read_text().replace(
    '"/1d84000.ufshc/"','"/pci0000:00/"'))
Path('pci.c').write_text((repo/'tools/standalone/target.c').read_text().replace(
    '../../kernel/phase9/inspect.c','inspect.c').replace('/sys/devices/platform/soc@0/1d84000.ufshc/',
    '/sys/devices/platform/4010000000.pcie/pci0000:00/0000:00:01.0/'))
PY
if [[ $shadow == 1 ]]; then
    cp "$REPO_ROOT/tools/standalone/"{rescue-shadow.h,write-window.h} .
    aarch64-linux-gnu-gcc -I "$fit" -DRESCUE_SHADOW -Wall -Wextra -Werror -static -Os -s pci.c -o init/pci
    # No installed filesystem and unusable boot_a on a simulated disk.
    python3 -I -c 'f=open("3","r+b"); f.seek(163552*4096); f.write(b"!"); f.close()'
    mkdir init/run
    cp "$fit/init" init/seed
    cpio -i --quiet --to-stdout usr/lib/berlna/rootfs-step <"$fit/archive.cpio" |
        sed 's|/init|/seed|g; s|/usr/bin/inspect-ufs|/pci|g' >init/fixture
    cat >init/init <<'SHADOW'
#!/bin/sh
export PATH=/bin
/bin/busybox --install -s /bin
stop() { echo "SHADOW STOP $*"; poweroff -f; sleep 10; }
mount -t devtmpfs devtmpfs /dev && mount -t proc proc /proc &&
    mount -t sysfs sysfs /sys && insmod /pci.ko || stop setup
mount -t tmpfs -o mode=0755,size=16m tmpfs /run || stop tmpfs
touch /run/usb-ready
cmdline_has() { [ "$1" = berlna.discovery=1 ]; }
marker() { echo "BERLNA-DIAG: $*"; }
sleep 3
if /physical; then stop platform-accepted; fi
. /fixture
echo bad >/seed
if rescue_fixture; then stop corrupt-accepted; fi
echo 'SHADOW PASS'
poweroff -f
SHADOW
    chmod 755 init/init
    (cd init && find . | cpio -o --quiet -H newc) >fixture
    args=()
    for i in {0..5}; do
        args+=(-drive "file=$i,format=raw,if=none,id=d$i,readonly=on" -device "ufs-lu,drive=d$i,bus=ufs0,lun=$i")
    done
    timeout -k 3 45 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -nic none -nographic -no-reboot \
        -kernel "$base/Image" -initrd fixture -device ufs,id=ufs0 "${args[@]}" \
        -append 'console=ttyAMA0 rdinit=/init panic=-1' >log 2>&1 ||
        { tail -8 log; exit 1; }
    grep -aE 'SHADOW |^BERLNA-DIAG: P9-|^cat:|^/init:|Power down' log
    grep -aq '^BERLNA-DIAG: P9-RESCUE tmpfs restored exclusive RO WP0 shadow userdata_offset=15989735424' log || exit 1
    grep -aq '^SHADOW PASS' log && grep -aq 'Power down' log || exit 1
    exit 0
fi
aarch64-linux-gnu-gcc -I "$fit" -DQUALIFY -static -Wall -Werror -Os -s pci.c -o init/pci
for key in expected_uuid boot_uuid; do
    mkdir "$key"
    sed "/ $key\[/s/{.*}/{0}/" "$fit/target.h" >"$key/target.h"
    ! cmp -s "$fit/target.h" "$key/target.h" || exit 1
    aarch64-linux-gnu-gcc -I "$key" -I "$fit" -DQUALIFY -static -Wall -Werror -Os -s pci.c -o "init/$key"
done
if [[ $# == 4 || $# == 5 ]]; then
    # Copy allocated ranges only to a freshly synthesized virtual GPT, never
    # open the preserved image for writing or pass it directly to the guest.
    python3 -I - "$store/userdata.ext4" <<'COPY'
import errno, os, sys
with open(sys.argv[1],'rb') as src, open('4','r+b') as dst:
    pos=0
    while pos<237371371520:
        try:
            pos=os.lseek(src.fileno(),pos,os.SEEK_DATA)
        except OSError as e:
            if e.errno == errno.ENXIO:
                break
            raise
        end=os.lseek(src.fileno(),pos,os.SEEK_HOLE)
        while pos<end:
            count=os.copy_file_range(src.fileno(),dst.fileno(),min(64<<20,end-pos),pos,15989735424+pos)
            if not count:
                raise RuntimeError('short copy')
            pos+=count
COPY
    cp "$fit/root.pin" init/
    cpio -i --quiet --to-stdout usr/lib/berlna/rootfs-step <"$fit/archive.cpio" >init/root-store
    install -m755 "$REPO_ROOT/tests/standalone-durable-init" init/init
    aarch64-linux-gnu-gcc -static -Wall -Werror -Os -s "$REPO_ROOT/tests/standalone-deny.c" -o init/deny
    (cd init && find . | cpio -o --quiet -H newc) >fixture
    protected() {
        python3 -I - <<'CHECK'
import hashlib, os
for lun in range(6):
    with open(str(lun),'rb') as f:
        h = hashlib.sha256()
        length = os.fstat(f.fileno()).st_size
        ranges = [(0,15989735424),(253361106944,length)] if lun == 4 else [(0,length)]
        for start,end in ranges:
            f.seek(start)
            while f.tell() < end:
                data = f.read(min(4<<20,end-f.tell()))
                if not data:
                    raise RuntimeError('short disk')
                h.update(data)
        print(lun, length, h.hexdigest())
CHECK
    }
    stages=(cut refuse recover readback)
    if [[ $# == 5 ]]; then
        # Damage only the synthetic copy, before taking the protected baseline.
        python3 -I -c 'f=open("3","r+b"); f.seek(163552*4096); f.write(b"!"); f.close()'
        stages=(damage repair detached)
    fi
    protected >baseline
    for stage in "${stages[@]}"; do
        mode=0
        extra=
        kernel=$base/Image
        case $stage in
            damage|repair) mode=1; kernel=$bound/obj/arch/arm64/boot/Image
                extra="rescue.$stage=1"; expect='LEASE CLOSED' ;;
            detached) extra=rescue.detached=1; expect='REPAIRED HOME' ;;
            cut|recover) mode=1; kernel=$bound/obj/arch/arm64/boot/Image; expect='LEASE CLOSED'
                if [[ $stage == cut ]]; then extra=crash.stage=1; fi ;;
            refuse) extra=crash.check=1; expect='INCOMPLETE REFUSED' ;;
            readback) expect='DURABLE HOME' ;;
        esac
        args=()
        for i in {0..5}; do
            args+=(-drive "file=$i,format=raw,if=none,id=d$i" -device "ufs-lu,drive=d$i,bus=ufs0,lun=$i")
        done
        if [[ $stage == repair ]]; then
            args+=(-drive "file=$seed/root.img,format=raw,if=none,readonly=on,id=seed"
                   -device virtio-blk-device,drive=seed)
        fi
        guest=(qemu-system-aarch64 -M virt -cpu max -smp 4 -m 2048 -nic none -nographic -no-reboot \
            -kernel "$kernel" -initrd fixture -device ufs,id=ufs0 "${args[@]}" \
            -append "console=ttyAMA0 rdinit=/init panic=-1 virtual.write=$mode $extra")
        if [[ $stage == cut ]]; then
            python3 -I - "${guest[@]}" <<'CUT'
import subprocess,sys,time
with open('log','wb') as log, subprocess.Popen(sys.argv[1:],stdin=subprocess.DEVNULL,
                                               stdout=log,stderr=subprocess.STDOUT) as guest:
    try:
        deadline=time.monotonic()+90
        while time.monotonic()<deadline and guest.poll() is None:
            with open('log','rb') as lines:
                if b'P10 CUT HERE' in lines.read():
                    break
            time.sleep(.05)
        else:
            sys.exit('missing interruption point')
    finally:
        guest.kill()
    if guest.wait()!=-9:
        sys.exit('guest did not terminate at cut')
CUT
            grep -aq 'P10 block flush admitted' log && ! grep -aq 'Power down' log || exit 1
            echo 'PASS virtual UFS interrupted with incomplete publication'
            continue
        fi
        timeout -k 3 160 "${guest[@]}" >log 2>&1 ||
            { tail -12 log; exit 1; }
        grep -aE 'P10 |Power down|Synchronize Cache|^stage=|^lun=|: not found|^mount:|^blockdev:|EXT4-fs error|^/init:' log || :
        if [[ $stage == repair || $stage == damage ]]; then
            grep -aq "^P10 DONE $stage" log || exit 1
        fi
        if [[ $mode == 1 ]]; then
            grep -aq 'P10 block flush admitted' log && grep -aq 'P10 final cache drain' log || exit 1
            [[ $(grep -ac 'P10 denied errno=121' log) == 3 ]] || exit 1
        fi
        grep -aq "^P10 $expect" log && grep -aq 'Power down' log &&
            ! grep -aE 'BUG:|WARNING:|Kernel panic|EXT4-fs error|journal abort|Synchronize Cache.*failed' log ||
            { tail -16 log; exit 1; }
    done
    protected >after
    cmp baseline after
    echo 'PASS six protected disk regions including both GPTs and all 76 non-userdata partitions'
    exit 0
fi
cat >init/init <<'INIT'
#!/bin/sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t sysfs sysfs /sys
mount -t proc proc /proc
insmod /pci.ko
sleep 4
if /physical || /expected_uuid || /boot_uuid; then echo 'P10 UNSAFE'; else
    if /pci >/result && [ "$(tail -n 1 /result)" = '0d0d2d7602e2f3d38e28dade70d75215a2ef97e2f228c77efc0caaaaabc2d774  -' ]; then
        echo 'P10 MATCH'
    else
        echo 'P10 REFUSE'
        head -1 /result | cut -c1-18
    fi
fi
poweroff -f
INIT
chmod 755 init/init
(cd init && find . | cpio -o --quiet -H newc) >fixture
args=()
for i in {0..5}; do
    args+=(-drive "file=$i,format=raw,if=none,id=d$i,snapshot=on"
           -device "ufs-lu,drive=d$i,bus=ufs0,lun=$i")
done
for result in MATCH REFUSE; do
    timeout -k 3 85 qemu-system-aarch64 -M virt -cpu max -smp 2 -m 1536 -nic none -nographic -no-reboot \
        -kernel "$base/Image" -initrd fixture -device ufs,id=ufs0 "${args[@]}" \
        -append 'console=ttyAMA0 rdinit=/init panic=-1' >log 2>&1 || { tail -10 log; exit 1; }
    grep -q "^P10 $result" log && grep -q 'Power down' log || { tail -15 log; exit 1; }
    echo "PASS six virtual LUNs, physical transport and UUID negative checks, installed boot content $result"
    if [[ $result == MATCH ]]; then
        python3 -I -c 'f=open("3","r+b"); f.seek(163552*4096); f.write(b"!"); f.close()'
    fi
done
