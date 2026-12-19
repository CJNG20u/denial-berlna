#!/usr/bin/env bash
# Build the Motorola edge 2021's boot image: the kernel, the early userspace,
# then the filesystem image/boot-tail packs with the kernel's modules, the
# firmware no partition holds and tail/. The phone has no init_boot
# partition, so the ramdisk image/init-boot packs rides in boot, behind the
# kernel. devices/boot/android-gki in linux-perpetua writes the image from the
# phone's own boot image (Android boot header v3); no device access.
# Usage: build-boot.sh RELEASE OUTPUT [INIT-BOOT-OPTIONS...]
#   RELEASE  a linux-perpetua-build release for berlna (linux-perpetua's
#            devices/README, "Build output")
# PHONEWAVE_VAULT names the vault, PHONEWAVE_KERNEL the linux-perpetua source.
# PHONEWAVE_RAMDISK, when set, is a published init_boot's legacy-lz4 ramdisk
# to use as it is instead of packing one with image/init-boot.
set -euo pipefail
release=${1:?usage: build-boot.sh RELEASE OUTPUT [INIT-BOOT-OPTIONS...]}
out=${2:?usage: build-boot.sh RELEASE OUTPUT [INIT-BOOT-OPTIONS...]}
shift 2
here=$(cd "$(dirname "$0")" && pwd)
top=$here/../../..
vault=${PHONEWAVE_VAULT:-/mnt/development/denial-os/device-vault}/berlna
kernel=${PHONEWAVE_KERNEL:-/mnt/development/denial-os/linux-perpetua}
# The phone's own boot image is the template of the header and AVB footer.
template=$vault/stock/boot.img
echo "84f6dcdc07acab446a9533057c5d8a0c2bcd275ee646da3282ecd77ca88eb50e  $template" | sha256sum -c --quiet
[ "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["device"])' "$release/manifest.json")" = berlna ] ||
  { echo "$release is not a berlna release" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
device=$work/device
mkdir "$device"
cp -a "$here/tail/." "$device/"
# Firmware no partition of the phone holds: the touch controller's, which
# the driver loads into it at every start (novatek/), and the loudspeaker
# amplifier's register list (aw882xx_spk_reg.bin, stock vendor/firmware).
# Without them touch and sound do not work: stop.
fw=$vault/firmware
[ -d "$fw/tail" ] || { echo "the device firmware is missing from $fw/tail" >&2; exit 1; }
(cd "$fw/tail" && sha256sum -c --quiet ../tail.sha256)
mkdir -p "$device/firmware"
cp -a "$fw/tail/." "$device/firmware/"

"$top/image/boot-tail" "$release" "$device" "$work/tail.erofs"
if [ -n "${PHONEWAVE_RAMDISK:-}" ]; then
  cp "$PHONEWAVE_RAMDISK" "$work/ramdisk.lz4"
else
  "$top/image/init-boot" "$work/ramdisk.lz4" --ramdisk "$@"
fi
mkdir -p "$(dirname "$out")"
"$kernel/devices/boot/android-gki" boot "$template" "$release/artifacts/Image" "$out" \
  --ramdisk "$work/ramdisk.lz4" --tail "$work/tail.erofs"
