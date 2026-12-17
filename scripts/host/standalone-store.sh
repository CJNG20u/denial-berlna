#!/usr/bin/env bash
# Build ONLY a new sparse host file. Never accept a destination or device node.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
root=$(realpath -e "${1:?private root directory}")
fit=$(realpath -e "${2:?private standalone FIT directory}")
template=$(realpath -e "${3:?Software Fix 17-12 gpt.bin}")
[[ -f $root/root.img && ! -L $root/root.img && $(stat -c %s "$root/root.img") == 2415919104 ]]
(cd "$fit" && sha256sum -c --quiet SHA256SUMS)
cmp "$fit/root.pin" "$root/root.pin"
(cd "$root" && [[ $(wc -l <root.pin) == 1 ]] && grep -Ex '[0-9a-f]{64}  root.img' root.pin && sha256sum -c root.pin)
python3 -I -B "$REPO_ROOT/scripts/host/phase9_target.py" "$OUT_DIR/milestone-boot24/acm.log" \
    "$template" "$OUT_DIR/device-backup/partitions.txt"
w=$(mktemp -d "$OUT_DIR/standalone-store.XXXXXXXX")
echo "$w"
cd "$w"
mkdir -p seed/{home,stable}
cp --reflink=auto --sparse=always "$root/root.img" seed/stable/root.img
echo stable >seed/active
# Exact boot #24 partition, in 4096-byte blocks. No GPT, boot image or other LUN.
blocks=$((61855738 - 3903744 + 1))
[[ $((blocks*4096)) == 237371371520 ]]
fakeroot -- bash -eu -c '
    chown -R 0:0 seed
    chmod 755 seed seed/home
    mkfs.ext4 -q -F -L DENIAL_STORE -m 0 -b 4096 -i 65536 -d seed userdata.ext4 "$1"
' bash "$blocks"
[[ $(stat -c %s userdata.ext4) == 237371371520 ]]
e2fsck -fn userdata.ext4 >fsck.log 2>&1
[[ $(debugfs -R 'cat /active' userdata.ext4 2>/dev/null) == stable ]]
debugfs -R 'cat /stable/root.img' userdata.ext4 2>/dev/null | cmp - "$root/root.img"
debugfs -R 'stat /home' userdata.ext4 2>/dev/null | grep -Eq 'User: +0 +Group: +0 '
cp "$fit"/{root.pin,SHA256SUMS} .
mv SHA256SUMS fit.pins
sha256sum userdata.ext4 root.pin fit.pins >SHA256SUMS
head -1 SHA256SUMS
echo "PASS exact-capacity private host store only. No device authorization."
