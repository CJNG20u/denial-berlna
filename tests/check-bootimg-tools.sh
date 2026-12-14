#!/usr/bin/env bash
# Validate the host packaging dependencies without building Linux or U-Boot.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
need cpio gzip dtc fdtget fdtput cmp qemu-system-aarch64 timeout

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dump_qemu_virt_dtb "$tmp/virt.dtb"
fdtget -l "$tmp/virt.dtb" / >/dev/null
printf 'synthetic kernel\n' > "$tmp/kernel"
: | cpio --create --format=newc --quiet > "$tmp/vendor-ramdisk"
gzip -n -c "$tmp/vendor-ramdisk" > "$tmp/ramdisk"
printf '/dts-v1/; / { compatible = "denial,packaging-smoke-test"; };\n' |
	dtc -I dts -O dtb -o "$tmp/test.dtb" -
fdtput -t s "$tmp/test.dtb" / model smoke-test
[[ "$(fdtget -t s "$tmp/test.dtb" / model)" == smoke-test ]] || die "libfdt smoke test failed"

# Exercise the production packager on tiny inputs, including the Qualcomm ID
# injection and the pinned tools' pack/unpack round trips.
mkdir -p "$tmp/out/artifacts"
cp "$tmp/kernel" "$tmp/out/artifacts/Image"
cp "$tmp/ramdisk" "$tmp/out/artifacts/initramfs-berlna-stage1.cpio.gz"
cp "$tmp/test.dtb" "$tmp/out/artifacts/$DTB_NAME.dtb"
SRC_DIR="$SRC_DIR" OUT_DIR="$tmp/out" "$REPO_ROOT/scripts/package-boot.sh" --i-understand-this-is-unsafe

boot="$tmp/out/UNSAFE-unreviewed-packaging/boot-UNSAFE.img"
check=(python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py")

python3 -I -S - "$boot" <<'PY'
import sys
from pathlib import Path
image = Path(sys.argv[1])
data = bytearray(image.read_bytes())
data[1580] = 1  # inside the zero-padded part of page one
image.write_bytes(data)
PY
if "${check[@]}" boot "$boot" "$tmp/kernel" "$tmp/ramdisk"; then
	die "boot v3 layout validator accepted nonzero padding"
fi
log "boot and vendor_boot v3 smoke tests passed"
