#!/usr/bin/env bash
# Host-only private ext4 release. No block device, mount or firmware redistribution.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
umask 077
need fakeroot mkfs.ext4 debugfs e2fsck cpio
src=$OUT_DIR/milestone-boot17/rootfs/rootfs.tar.gz
fit=("$OUT_DIR"/p9-fit-r6.*)
[[ ${#fit[@]} == 1 ]] || die "ambiguous FIT"
archive=${fit[0]}/archive.cpio
echo "6cea47662c27d42aebc5ae5f55af7039aacae7267b4b4586a6a668892a806e97  $src" | sha256sum -c --quiet -
echo "a170a847204c8af63a0e54acb456ae31dedacfb8373d50f7aaffa30319ac9cf9  $archive" | sha256sum -c --quiet -
w=$(mktemp -d "$OUT_DIR/standalone-root.XXXXXXXX")
echo "$w"
cd "$w"
mkdir seed
(cd seed && cpio -id --quiet 'lib/firmware/*' usr/lib/berlna/session-guard-g1 usr/lib/berlna/session-g2.conf <"$archive")
fakeroot -- bash -euo pipefail -s -- "$src" <<'BUILD'
umask 022
mkdir root
tar --numeric-owner --same-owner --same-permissions -xzf "$1" -C root
units=root/etc/systemd/system
rm "$units/serial-getty@ttyGS0.service.d/autologin.conf" \
    "$units/getty.target.wants/serial-getty@ttyGS0.service"
ln -s /dev/null "$units/serial-getty@ttyGS0.service"
# Lock any empty credential, including the previous diagnostic root login.
for file in root/etc/shadow root/etc/shadow-; do
    sed -i -E 's/^([^:]+)::/\1:!:/;s/^root:[^:]*:/root:!:/' "$file"
    chmod 600 "$file"
done
install -m755 seed/usr/lib/berlna/session-guard-g1 root/usr/lib/berlna/session-guard
install -m644 seed/usr/lib/berlna/session-g2.conf root/etc/denial/session.conf
mkdir -p root/usr/lib/firmware
cp -a seed/lib/firmware/. root/usr/lib/firmware/
chown -R 0:0 root/usr/lib/firmware
for file in usr/bin/deniald usr/bin/denial-session usr/lib/systemd/systemd usr/lib/berlna/session-guard; do
    test -x "root/$file"
done
grep -q gpuss1-thermal root/usr/lib/berlna/session-guard
grep -q qcom-battmgr-bat root/usr/lib/berlna/session-guard
test -d root/usr/lib/firmware/novatek
test -s root/usr/lib/firmware/qcom/a660_sqe.fw
test -s root/usr/lib/firmware/qcom/sm7325/motorola/berlna/adsp.mdt
test ! -s root/etc/machine-id
printf 'berlna-standalone-trial-1\n' >root/etc/denial-release
mkfs.ext4 -q -F -b 4096 -m 0 -L DENIAL_ROOT -d root root.img 2304M
BUILD
chmod 600 root.img
e2fsck -fn root.img >fsck.log 2>&1
for file in usr/lib/berlna/session-guard usr/bin/deniald usr/lib/systemd/systemd etc/denial/session.conf; do
    debugfs -R "cat /$file" root.img 2>/dev/null | cmp - "root/$file"
done
debugfs -R 'stat /usr/bin/deniald' root.img 2>/dev/null | grep -Eq 'User: +0 +Group: +0 '
sha256sum root.img >root.pin
cat root.pin
echo "PASS private trial root with boot 17 session, eight-zone guard and no serial autologin"
