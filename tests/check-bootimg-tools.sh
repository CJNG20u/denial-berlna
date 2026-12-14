#!/usr/bin/env bash
# Validate the host packaging dependencies without building Linux or U-Boot.
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
need cpio gzip dtc fdtget fdtput cmp qemu-system-aarch64
check_bootimg_tools
qemu-system-aarch64 --version >/dev/null

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf 'synthetic kernel\n' > "$tmp/kernel"
: | cpio --create --format=newc --quiet > "$tmp/vendor-ramdisk"
gzip -n -c "$tmp/vendor-ramdisk" > "$tmp/ramdisk"
printf '/dts-v1/; / { compatible = "denial,packaging-smoke-test"; };\n' |
	dtc -I dts -O dtb -o "$tmp/test.dtb" -
fdtput -t s "$tmp/test.dtb" / model smoke-test
[[ "$(fdtget -t s "$tmp/test.dtb" / model)" == smoke-test ]] || die "libfdt smoke test failed"

run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0 \
	--kernel "$tmp/kernel" --ramdisk "$tmp/ramdisk" -o "$tmp/boot.img"
run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0 \
	--vendor_ramdisk "$tmp/vendor-ramdisk" --dtb "$tmp/test.dtb" --vendor_boot "$tmp/vendor_boot.img"
check=(python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py")
"${check[@]}" boot "$tmp/boot.img" "$tmp/kernel" "$tmp/ramdisk"
"${check[@]}" vendor_boot "$tmp/vendor_boot.img" "$tmp/vendor-ramdisk" "$tmp/test.dtb"

run_bootimg_tool unpack_bootimg --boot_img "$tmp/boot.img" --out "$tmp/boot"
run_bootimg_tool unpack_bootimg --boot_img "$tmp/vendor_boot.img" --out "$tmp/vendor_boot"
cmp "$tmp/kernel" "$tmp/boot/kernel"
cmp "$tmp/ramdisk" "$tmp/boot/ramdisk"
cmp "$tmp/vendor-ramdisk" "$tmp/vendor_boot/vendor_ramdisk"
cmp "$tmp/test.dtb" "$tmp/vendor_boot/dtb"

python3 -I -S - "$tmp/boot.img" <<'PY'
import sys
from pathlib import Path
image = Path(sys.argv[1])
data = bytearray(image.read_bytes())
data[1580] = 1  # inside the zero-padded part of page one
image.write_bytes(data)
PY
if "${check[@]}" boot "$tmp/boot.img" "$tmp/kernel" "$tmp/ramdisk"; then
	die "boot v3 layout validator accepted nonzero padding"
fi
log "boot and vendor_boot v3 smoke tests passed"
