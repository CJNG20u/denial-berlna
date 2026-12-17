#!/usr/bin/env bash
# Reviewed discovery r4 only. Never builds an installation image.
source "$(dirname "$0")/../lib.sh"
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
assert_no_device_ops
umask 077
cd "$REPO_ROOT"
check_bootimg_tools
fit=$(realpath -e "${1:?private r4 FIT directory}")
review="$OUT_DIR/p9-discovery-r4-review"
pkg="$OUT_DIR/UNSAFE-chainload-phase9-discovery-r4"
[[ ! -e $pkg && ! -L $pkg ]] || die "package already exists"
tmp=$(mktemp -d "$OUT_DIR/p9-package.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/out"
cp "$review/REVIEW-RECORD" "$tmp/out/"
record=$tmp/out/REVIEW-RECORD
# Bind the signer, reviewed commit and scope as well as the eleven pins.
echo "777e533452d6d70f308b1d26fe9ab49a2fd67f1343d39f7a60a3e6bfaf4601bb  $record" | sha256sum -c --quiet -
pins=$REPO_ROOT/kernel/phase9/discovery-r4.sha256
(cd "$fit" && sha256sum -c --quiet "$pins")
mapfile -t expect < <(awk '{print $2 "=" $1}' "$pins")
while read -r key path hash; do
    case "$key" in
        uboot|ubootcf|control|ablfdt)
            echo "$hash  $OUT_DIR/$path" | sha256sum -c --quiet -
            expect+=("$key=$hash")
            if [[ $key == uboot ]]; then cp "$OUT_DIR/$path" "$tmp/uboot"; fi ;;
    esac
done <kernel/phase8/p8-g2.inputs
[[ ${#expect[@]} == 11 ]] || die "expected eleven pins"
cp "$fit/payload.itb" "$tmp/out/"
echo "e4e5d76273450b6bc3d6a5cdb5b5d10491c5555902c8d203733947a3da247191  $tmp/out/payload.itb" | sha256sum -c --quiet -
echo "0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620  $tmp/uboot" | sha256sum -c --quiet -
[[ -f $review/REVIEW-RECORD.sig ]] || die "missing owner signature"
cp "$review/REVIEW-RECORD.sig" "$record.sig"
python3 -I -B scripts/host/review-record.py "$record" --repo "$REPO_ROOT" \
    --allowed-signers "$HOME/.ssh/denial-allowed-signers" "${expect[@]}"
img=chainload-phase9-discovery-r4-UNSAFE.img
baseline="$OUT_DIR/milestone-boot17/package/chainload-phase8-p8-g2-UNSAFE.img"
echo "cfaf1cfd281dff0d36fa7af5dc9a89a271e53ac9d4c3c4edc12c7f852861e718  $baseline" | sha256sum -c --quiet -
[[ $(stat -c %s "$tmp/out/payload.itb") == 28683921 ]] || die "FIT length differs from boot 17"
run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
    --kernel "$tmp/uboot" --ramdisk "$tmp/out/payload.itb" --cmdline "" \
    --os_version 13.0.0 --os_patch_level 2024-05 -o "$tmp/out/$img"
python3 -I -S tests/check-bootimg-v3.py boot "$tmp/out/$img" "$tmp/uboot" "$tmp/out/payload.itb"
[[ $(stat -c %s "$tmp/out/$img") == 29609984 ]] || die "wrapper length differs from boot 17"
# Compare the header page and all 225 pages of padded diagnostic U-Boot.
cmp -n 925696 "$baseline" "$tmp/out/$img"
run_bootimg_tool unpack_bootimg --boot_img "$tmp/out/$img" --out "$tmp/unpack" >"$tmp/header"
grep -q 'boot image header version: 3' "$tmp/header"
cmp "$tmp/unpack/kernel" "$tmp/uboot"
cmp "$tmp/unpack/ramdisk" "$tmp/out/payload.itb"
echo 'RAM diagnostic only. Never flash. Fresh owner authorization required for boot.' >"$tmp/out/DO-NOT-FLASH.txt"
(cd "$tmp/out" && sha256sum "$img" payload.itb REVIEW-RECORD REVIEW-RECORD.sig >SHA256SUMS && sha256sum -c --quiet SHA256SUMS)
mv -T "$tmp/out" "$pkg"
cat "$pkg/SHA256SUMS"
