#!/usr/bin/env bash
# Host only. Repack the preserved r4 with a one-shot KMS interlock.
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
[[ $# == 1 || ( $# == 2 && $2 == --gpio2 ) ]] || die "usage: $0 OUTPUT [--gpio2]"
out=$(realpath -m "${1:?new external output directory}")
[[ $out != "$REPO_ROOT" && $out != "$REPO_ROOT/"* && ! -e $out ]] || die "need a new external directory"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
archive=initramfs-berlna-phase8.cpio.gz
r4="$OUT_DIR/phase8-initramfs/display-r4/$archive"
printf '%s  %s\n' 0d7dc285f9d9a847479ec6e95a3dcf8f942bf5380d9cac573e0ef980635ea2c7 "$r4" | sha256sum --quiet -c -
mkdir "$work/root"
cd "$work/root"
# The emulation packer recreates the console device node without host mknod.
zcat "$r4" | cpio --quiet -id --no-absolute-filenames --nonmatching dev/console
mv usr/bin/berlna-kms-test usr/lib/berlna/kms-render
printf '%s  %s\n' 9f6516faa135fddb291db5293bdeda878a52c4c5f267c7cc1fdaf84ee9663e52 usr/lib/berlna/kms-render | sha256sum --quiet -c -
install -m 0755 "$REPO_ROOT/tools/kms-test/admit-adc" usr/bin/berlna-kms-test
if [[ ${2:-} == --gpio2 ]]; then
	echo "c8eba50f31ddb63867eaf6c8935263d1b7b32bde8e27176a3aa83a718beef6a8  usr/bin/berlna-kms-test" | sha256sum -c --quiet -
	patch -s --batch --fuzz=0 usr/bin/berlna-kms-test <"$REPO_ROOT/tools/kms-test/admit-gpio.patch"
fi
mkdir -m 700 "$out"
python3 -I "$REPO_ROOT/tools/rootfs-transfer/mkcpio.py" . "$out/$archive"
sha256sum init usr/bin/berlna-kms-test usr/lib/berlna/{kms-render,boot-watch} sbin/poweroff >"$out/MANIFEST"
cd "$out"
sha256sum "$archive" MANIFEST >SHA256SUMS
cat SHA256SUMS
