#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
umask 077
root=$(realpath -e "${1:?private root directory}")
[[ -f $root/root.img && ! -L $root/root.img && $(stat -c %s "$root/root.img") == 2415919104 ]]
(cd "$root" && grep -Ex '[a-f0-9]{64}  root.img' root.pin && [[ $(wc -l <root.pin) == 1 ]] && sha256sum -c root.pin)
full=
if [[ $# == 2 ]]; then
    full=$(realpath -e "$2")
    [[ -f $full/userdata.ext4 && ! -L $full/userdata.ext4 && $(stat -c %s "$full/userdata.ext4") == 237371371520 ]]
    cmp "$root/root.pin" "$full/root.pin"
fi
w=$(mktemp -d "$OUT_DIR/standalone-guest.XXXXXXXX")
echo "$w"
cd "$w"
image=$OUT_DIR/phase7-emu-kernel/Image
echo "8ba9329c5774c6cf5a6b33c9a8cbb28c7935d877140d027ace48c21fda1ecbf3  $image" | sha256sum -c -
mkdir -p init/{dev,proc,sys,bin,run,new,store} disk/{stable,home}
zcat "$OUT_DIR/preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz" | (cd init && cpio -id --quiet bin/busybox)
ln -s busybox init/bin/sh
cp "$root/root.pin" "$REPO_ROOT/tools/standalone/root-store" init/
install -m755 "$REPO_ROOT/emulation/phase9/standalone-init" init/init
(cd init && find . | cpio -o --quiet -H newc) >bootstrap.cpio
if [[ -z $full ]]; then
    echo previous >disk/home/retained
    echo stable >disk/active
    echo corrupted >disk/stable/root.img
    mkfs.ext4 -q -F -d disk store.img 6G
else
    ln -s "$full/userdata.ext4" store.img
fi
boot() {
    local log=$1 expect=$2 seed=${3:-} mode=0
    local -a drives=()
    local protection=on fulltest=0
    if [[ -n $full ]]; then fulltest=1; [[ -z $seed ]]; fi
    if [[ -n $seed ]]; then
        mode=1
        protection=off
        drives+=(-drive "file=$seed,format=raw,if=virtio,readonly=on")
    fi
    timeout -k 5 600 qemu-system-aarch64 -M virt -cpu max -smp 4 -m 2048 -nic none -nographic -no-reboot \
        -kernel "$image" -initrd bootstrap.cpio -drive "file=store.img,format=raw,if=virtio,readonly=$protection" "${drives[@]}" \
        -append "console=ttyAMA0 rdinit=/init panic=-1 p10.rescue=$mode p10.full=$fulltest systemd.unit=fixture.service systemd.show_status=1" >"$log" 2>&1 ||
        { tail -18 "$log"; exit 1; }
    grep -F "P10 $expect" "$log" || { tail -18 "$log"; exit 1; }
    if [[ $expect == 'SYSTEMD DISK ROOT' ]]; then grep -F 'P10 USER HOME' "$log"; grep -F 'P10 LOOP RELEASED' "$log"; fi
    if [[ -n $full ]]; then grep -F 'P10 FULL STORE' "$log"; return; fi
    [[ $(debugfs -R 'cat /home/retained' store.img 2>/dev/null) == previous ]]
}
if [[ -n $full ]]; then
    boot full.log 'SYSTEMD DISK ROOT'
    e2fsck -fn store.img >final.log 2>&1
    echo "PASS read-only full-capacity store with installer detached"
    exit 0
fi
boot refused.log RESCUE
truncate -s 4096 bad.img
boot invalid.log BAD-SEED bad.img
[[ $(debugfs -R 'cat /stable/root.img' store.img 2>/dev/null) == corrupted ]]
boot repair.log RESTORED "$root/root.img"
e2fsck -fn store.img >check.log 2>&1
boot independent.log 'SYSTEMD DISK ROOT'
e2fsck -fn store.img >final.log 2>&1
echo "PASS external-seed rescue, retained home, ARM64 systemd with seed detached"
