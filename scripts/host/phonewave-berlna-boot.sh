#!/usr/bin/env bash
# Host-only adapted Phonewave boot image for berlna. No device operation,
# signing, flash or boot authorization. Reuses the reviewed r6 kernel Image,
# payload DTB and U-Boot chainloader; packs the official Phonewave early
# userspace extracted from the published init_boot.img with the private
# firmware our unchanged built-in drivers need and the reviewed boot-watch /
# poweroff monitoring hook, and the official image/boot-tail erofs filesystem
# after the v3 wrapper's ramdisk.
#
# Usage: phonewave-berlna-boot.sh [OUTPUT_DIR]
# Requires a clean official Phonewave checkout at 3567e4b (PHONEWAVE_CHECKOUT),
# the official denial-mobile-2026.12.06.zip, lz4hc-capable mkfs.erofs
# (MKFS_EROFS), fdtget/fdtput/dtc, and the pinned r6/U-Boot private inputs.
source "$(dirname "$0")/../lib.sh"
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
assert_no_device_ops
umask 077
set -euo pipefail
[[ $# -le 1 ]] || die "usage: $0 [OUTPUT_DIR]"
out=${1:-$OUT_DIR/phonewave-berlna/UNSAFE-adapted-boot}
[[ ! -e $out && ! -L $out ]] || die "package already exists; preserve it: $out"

phonewave=${PHONEWAVE_CHECKOUT:-}
if [[ -z $phonewave ]]; then
	for candidate in "$OUT_DIR/phonewave-berlna/phonewave" /tmp/opencode/phonewave; do
		[[ -d $candidate/.git ]] && { phonewave=$candidate; break; }
	done
fi
[[ -d $phonewave/.git ]] || die "set PHONEWAVE_CHECKOUT to official Phonewave at 3567e4b"
[[ $(git -C "$phonewave" rev-parse HEAD) == 3567e4bcae33fe2800d54d5134149ae4e415e43b ]] ||
	die "Phonewave checkout is not at 3567e4b"
[[ -z $(git -C "$phonewave" status --porcelain --untracked-files=all) ]] ||
	die "Phonewave checkout has local changes"
echo '006a360416dcb6be2724e656ff94a15a08fdbd93dad92cba7d1ef2fb757fea2f  '"$phonewave/image/boot-tail" |
	sha256sum -c --quiet -

need unzip lz4 cpio python3 sha256sum stat od cmp
need fdtget fdtput dtc diff
check_bootimg_tools
zip=${PHONEWAVE_ZIP:-$OUT_DIR/phonewave-berlna/denial-mobile-2026.12.06.zip}
userdata=${PHONEWAVE_USERDATA:-$OUT_DIR/phonewave-berlna/extracted/denial-mobile-2026.12.06/userdata.img}
mkfs_erofs=${MKFS_EROFS:-}
if [[ -z $mkfs_erofs ]]; then
	if [[ -x $OUT_DIR/phonewave-berlna/tools/mkfs.erofs ]]; then
		mkfs_erofs=$OUT_DIR/phonewave-berlna/tools/mkfs.erofs
	else
		mkfs_erofs=$(command -v mkfs.erofs || true)
	fi
fi
[[ -n $mkfs_erofs && -x $mkfs_erofs ]] || die "set MKFS_EROFS to erofs-utils with lz4hc"
"$mkfs_erofs" --help 2>&1 | grep 'lz4hc' >/dev/null || die "$mkfs_erofs lacks lz4hc"
mkimage=${MKIMAGE:-$OUT_DIR/uboot-berlna-diag/tools/mkimage}
[[ -x $mkimage ]] || die "missing mkimage at $mkimage (set MKIMAGE)"

# Official universal image package: verify the zip and the small members we
# extract. The zip digest binds userdata.img and its pinned SHA256SUMS line.
echo '1df32991690296a087b768eefa43de86d39f7f921c34ef14196f2928a92c6666  '"$zip" |
	sha256sum -c --quiet -
[[ $(stat -c %s "$zip") == 2383250847 ]] || die "official zip length differs"
[[ -f $userdata && ! -L $userdata ]] || die "missing extracted userdata.img at $userdata"
echo 'c9a5368b9e3b1740e5b93e4878605f78b714ffd6c7bf9c147867b10f3f35cd30  '"$userdata" |
	sha256sum -c --quiet -

# Reviewed r6 inputs and chainloader platform pins.
fit=("$OUT_DIR"/p9-fit-r6.*)
[[ ${#fit[@]} == 1 && -d ${fit[0]} ]] || die "expected one p9-fit-r6 directory"
fit=${fit[0]}
(cd "$fit" && sha256sum -c --quiet "$REPO_ROOT/kernel/phase9/discovery-r6.sha256" &&
	echo 'a170a847204c8af63a0e54acb456ae31dedacfb8373d50f7aaffa30319ac9cf9  archive.cpio' |
		sha256sum -c --quiet -)
build=$OUT_DIR/p9-discovery.ipakspZT
echo 'd20662813bed762071a6984975b6c9db8594cf47266c1d9607dfaa1db9122101  '"$build/obj/.config" |
	sha256sum -c --quiet -
echo '92583219cad0e2a806fcc00d86017a139ea10f25dac16ec5b10a07f53cc23545  '"$build/obj/System.map" |
	sha256sum -c --quiet -
declare -A part
while read -r key file hash; do
	case $key in
	uboot|ubootcf|control|ablfdt)
		echo "$hash  $OUT_DIR/$file" | sha256sum -c --quiet -
		part[$key]=$OUT_DIR/$file ;;
	esac
done <"$REPO_ROOT/kernel/phase8/p8-g2.inputs"
[[ ${#part[@]} == 4 ]] || die "missing chainloader input pins"

work=$(mktemp -d "$OUT_DIR/phonewave-berlna-build.XXXXXXXX")
echo "$work"
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir official
unzip -q "$zip" 'denial-mobile-2026.12.06/init_boot.img' \
	'denial-mobile-2026.12.06/SHA256SUMS' 'denial-mobile-2026.12.06/flash.sh' -d official
off=official/denial-mobile-2026.12.06
echo '50162a4f241dfe6987f0fdf1e45c2ab685f835d1891f4791cfb2f2be4a04fff9  '"$off/init_boot.img" |
	sha256sum -c --quiet -
echo 'afe658757fd9962924b655aeb55294bca04577e3db3c6adb35a3e73c28ac9987  '"$off/SHA256SUMS" |
	sha256sum -c --quiet -
echo '18e3b769aa1a8a9e791e7b960e325069ff9db1d74af98b6ec288a007816019f2  '"$off/flash.sh" |
	sha256sum -c --quiet -
grep -qx 'c9a5368b9e3b1740e5b93e4878605f78b714ffd6c7bf9c147867b10f3f35cd30  userdata.img' "$off/SHA256SUMS"

# Offline sparse-image and partition-fit check for the universal userdata.
echo 'aab9b2abe3e31b021bcff1fb25419f758ac7f25bb38522d04e7e753e62258469  '"$OUT_DIR/device-backup/partitions.txt" |
	sha256sum -c --quiet -
python3 -I -B - "$userdata" "$OUT_DIR/device-backup/partitions.txt" >official-userdata.txt <<'PY'
import collections
import struct
import sys
from pathlib import Path
image, partitions = map(Path, sys.argv[1:])
size = image.stat().st_size
with image.open("rb") as f:
    header = f.read(28)
    magic, major, minor, file_hdr, chunk_hdr, block, blocks, chunks, checksum = \
        struct.unpack("<I4H4I", header)
    if (magic, major, minor, file_hdr, chunk_hdr, block) != (0xed26ff3a, 1, 0, 28, 12, 4096):
        raise SystemExit("not an Android sparse v1 image with 4096-byte blocks")
    types = collections.Counter()
    raw_bytes = 0
    max_raw = 0
    out_blocks = 0
    pos = file_hdr
    for _ in range(chunks):
        if f.tell() != pos:
            raise SystemExit("sparse chunk position mismatch")
        chunk_type, reserved, chunk_blocks, total = struct.unpack("<2H2I", f.read(12))
        data = total - 12
        if chunk_type == 0xcac1:
            if data != chunk_blocks * block:
                raise SystemExit("bad raw chunk size")
            raw_bytes += data
            max_raw = max(max_raw, data)
        elif chunk_type == 0xcac2:
            if data != 4:
                raise SystemExit("bad fill chunk size")
        elif chunk_type == 0xcac3:
            if data != 0:
                raise SystemExit("bad don't-care chunk size")
        elif chunk_type == 0xcac4:
            if data != 4:
                raise SystemExit("bad crc32 chunk size")
        else:
            raise SystemExit(f"unknown sparse chunk type {chunk_type:#x}")
        f.seek(data, 1)
        out_blocks += chunk_blocks
        pos += total
        types[chunk_type] += 1
    if out_blocks != blocks or pos != size or f.read(1):
        raise SystemExit("sparse image length or block count mismatch")
logical = blocks * block
part_line = next((line.split() for line in partitions.read_text().splitlines()
                  if line.split() and line.split()[0] == "userdata"), None)
if not part_line or len(part_line) != 3:
    raise SystemExit("no userdata partition entry")
part_size = int(part_line[2])
if logical > part_size:
    raise SystemExit("sparse image is larger than userdata")
if max_raw > (1 << 30):
    raise SystemExit("raw chunk exceeds Phonewave rescue max-download-size")
print("official package: denial-mobile-2026.12.06.zip")
print("universal userdata.img is an Android sparse v1 4096-byte-block image")
print(f"file bytes: {size}")
print(f"logical bytes: {logical} <= userdata partition {part_size}")
print(f"chunks: {chunks} raw={types[0xcac1]} fill={types[0xcac2]} "
      f"dont-care={types[0xcac3]} crc32={types[0xcac4]}")
print(f"raw payload bytes: {raw_bytes}; largest raw chunk: {max_raw} "
      "(Phonewave rescue max-download-size is 1073741824)")
print("host/Motorola fastboot sparse transfer remains a physical check")
PY
cat official-userdata.txt

# Official early userspace: take the published init_boot.img's ramdisk, add
# the private firmware the unchanged built-in drivers request at probe time,
# and repack it exactly as image/init-boot does for a no-init_boot phone.
run_bootimg_tool unpack_bootimg --boot_img "$off/init_boot.img" --out init_unpack \
	>"$work/init_boot-unpack.txt"
grep -q '^boot image header version: 4$' "$work/init_boot-unpack.txt" ||
	die "official init_boot header version changed"
echo '9b9800b5f1855e7a982bc2991917899c158e4b2c7ce2b5503d153191b1649cda  '"$work/init_unpack/ramdisk" |
	sha256sum -c --quiet -
lz4 -d "$work/init_unpack/ramdisk" "$work/official.cpio" >/dev/null
echo '1385d3ab937aab5d5caf94f3cf85fe5847388f8f5b7d55b5debe23cdebd0246b  '"$work/official.cpio" |
	sha256sum -c --quiet -
mkdir -p "$work/ramroot" "$work/fwsrc"
(cd "$work/ramroot" && cpio -id --quiet <"$work/official.cpio")
(cd "$work/fwsrc" && cpio -id --quiet 'lib/firmware/*' <"$fit/archive.cpio")
[[ $(find "$work/fwsrc/lib/firmware" -type f | wc -l) == 45 ]] ||
	die "r6 archive firmware count differs"
(cd "$work/ramroot" && sha256sum -c --quiet <<'EOF'
d7770b7d566519c2b40de2ea3fd33c41e8b05ae85d0e077927eb96f5f57acbbe  init
b2cc0531f9ac891b3d53d2f574764ae04a3143cd7b7f58a1e918d369938ae516  bin/busybox
059e4eb0f34dfb27f198e6baca49b7511433fb5900e09dbd8a083ccedeb0c1b9  bin/dropbearmulti
cda2f1ca236fba5a777ea4aed8f4166b16de894342582ce9f7765fe40a5e460d  bin/fastboot
ab6b23166e58a08175028c535ff0da5e2463143e0f1153ae39c883da50948855  bin/key-held
61a768c294ea5062147ce0333d8fbf7ed408895644f8e04a99f9b3a6f525e78e  etc/shadow
EOF
)
mkdir -p "$work/ramroot/lib"
cp -a "$work/fwsrc/lib/firmware" "$work/ramroot/lib/"
# Minimal monitoring hook: reuse the reviewed boot-watch and poweroff helper;
# start the bridge from the otherwise unchanged published init. The bridge
# and boot-watch only read procfs/sysfs and write RAM, /dev/kmsg and ttyGS0.
echo 'cc583d808fd352a8826372ef8298fb564d83920e90348e6ac0dd6fea4b2e74c0  '"$REPO_ROOT/tools/phonewave/phonewave-watch" |
	sha256sum -c --quiet -
echo 'fa7cd68d3d9f233546d583722ea83ed1f23a42d8cd186747ff17ac3c617064c1  '"$REPO_ROOT/tools/boot-watch/boot-watch" |
	sha256sum -c --quiet -
echo '33cbfe3aae46cad5f946fa91720e44397694593548cdfd29b81f6be45fb3d24e  '"$REPO_ROOT/tools/boot-watch/poweroff" |
	sha256sum -c --quiet -
cp "$work/ramroot/init" "$work/official-init"
install -d -m 0755 "$work/ramroot/usr/lib/berlna" "$work/ramroot/sbin"
install -m 0755 "$REPO_ROOT/tools/phonewave/phonewave-watch" \
	"$work/ramroot/usr/lib/berlna/phonewave-watch"
install -m 0644 "$REPO_ROOT/tools/boot-watch/boot-watch" \
	"$work/ramroot/usr/lib/berlna/boot-watch"
install -m 0755 "$REPO_ROOT/tools/boot-watch/poweroff" "$work/ramroot/sbin/poweroff"
python3 -I -B - "$work/ramroot/init" <<'PATCH'
import sys
from pathlib import Path
path = Path(sys.argv[1])
body = path.read_text()
old = "exec </dev/null >>/dev/kmsg 2>&1\n"
new = old + "/usr/lib/berlna/phonewave-watch >/dev/null 2>&1 &\n"
if body.count(old) != 1:
    raise SystemExit("unexpected published init layout")
path.write_text(body.replace(old, new))
PATCH
find "$work/ramroot" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
(cd "$work/ramroot" && find . | LC_ALL=C sort |
	cpio -o -H newc -R 0:0 --reproducible --quiet) >"$work/ramdisk.cpio"
mkdir -p "$work/verify_ramdisk"
(cd "$work/verify_ramdisk" && cpio -id --quiet <"$work/ramdisk.cpio")
(cd "$work/verify_ramdisk" && sha256sum -c --quiet <<'EOF'
b2cc0531f9ac891b3d53d2f574764ae04a3143cd7b7f58a1e918d369938ae516  bin/busybox
059e4eb0f34dfb27f198e6baca49b7511433fb5900e09dbd8a083ccedeb0c1b9  bin/dropbearmulti
cda2f1ca236fba5a777ea4aed8f4166b16de894342582ce9f7765fe40a5e460d  bin/fastboot
ab6b23166e58a08175028c535ff0da5e2463143e0f1153ae39c883da50948855  bin/key-held
61a768c294ea5062147ce0333d8fbf7ed408895644f8e04a99f9b3a6f525e78e  etc/shadow
fa7cd68d3d9f233546d583722ea83ed1f23a42d8cd186747ff17ac3c617064c1  usr/lib/berlna/boot-watch
cc583d808fd352a8826372ef8298fb564d83920e90348e6ac0dd6fea4b2e74c0  usr/lib/berlna/phonewave-watch
33cbfe3aae46cad5f946fa91720e44397694593548cdfd29b81f6be45fb3d24e  sbin/poweroff
EOF
)
cmp "$work/verify_ramdisk/usr/lib/berlna/boot-watch" "$REPO_ROOT/tools/boot-watch/boot-watch"
cmp "$work/verify_ramdisk/sbin/poweroff" "$REPO_ROOT/tools/boot-watch/poweroff"
[[ -f $work/verify_ramdisk/sbin/poweroff && ! -L $work/verify_ramdisk/sbin/poweroff ]]
diff -u "$work/official-init" "$work/verify_ramdisk/init" >"$work/init.diff" || true
[[ $(grep -c '^+[^+]' "$work/init.diff") == 1 &&
	"$(grep '^+[^+]' "$work/init.diff")" == '+/usr/lib/berlna/phonewave-watch >/dev/null 2>&1 &' &&
	$(grep -c '^-[^-]' "$work/init.diff") == 0 ]] || { cat "$work/init.diff"; die "init delta"; }
for script in usr/lib/berlna/phonewave-watch; do
	code=$(grep -vE '^\s*#' "$work/verify_ramdisk/$script")
	if grep -nE '/dev/(block|sd[a-z]|mmcblk|ufs|nvme|mtd)|\bmkfs|\bmke2fs|\bfdisk|\bdd\b|\bflash|\bfastboot|\breboot\b|\bpoweroff\b|\bmount\b' <<<"$code"; then
		die "$script contains a storage, flash, reboot, poweroff or mount operation"
	fi
	if grep -nE '>>? *"?/(sys|proc)' <<<"$code"; then
		die "$script writes to sysfs or procfs"
	fi
done
sh -n "$work/verify_ramdisk/usr/lib/berlna/phonewave-watch"
diff -qr "$work/fwsrc/lib/firmware" "$work/verify_ramdisk/lib/firmware" >/dev/null
lz4 -q -l -12 --favor-decSpeed "$work/ramdisk.cpio" "$work/ramdisk.cpio.lz4"
lz4 -dc "$work/ramdisk.cpio.lz4" | cmp - "$work/ramdisk.cpio"

# Kernel command line: the reviewed r6 DTB changes only /chosen/bootargs.
CMD='rdinit=/init loglevel=8 printk.devkmsg=on clk_ignore_unused pd_ignore_unused panic=45 panic_on_oops=1 console=tty0 fbcon=font=TER16x32 msm.separate_gpu_kms=1 log_buf_len=1M'
printf '%s' "$CMD" >"$work/cmdline"
cp "$fit/kernel.gz" "$work/kernel.gz"
cp "$fit/payload.dtb" "$work/payload.dtb"
fdtput -t s "$work/payload.dtb" /chosen bootargs "$CMD"
[[ $(fdtget -ts "$work/payload.dtb" /chosen bootargs) == "$CMD" ]] || die "bootargs round trip"
[[ $(fdtget "$work/payload.dtb" /chosen/framebuffer@e1000000 status) == okay ]] ||
	die "payload framebuffer node is not okay"
[[ $(fdtget -ts "$work/payload.dtb" / compatible) == motorola,berlna\ qcom,sm7325 ]] ||
	die "payload compatible changed"
[[ -n $(fdtget -ts "$work/payload.dtb" / model) ]] || die "payload model missing"
dtc -q -I dtb -O dts "$fit/payload.dtb" -o old.dts
dtc -q -I dtb -O dts "$work/payload.dtb" -o new.dts
diff -u old.dts new.dts >dtb.diff || true
python3 -I -B - <<'PY'
from pathlib import Path
lines = [line for line in Path('dtb.diff').read_text().splitlines()
         if line.startswith(('+', '-')) and not line.startswith(('+++', '---'))]
if len(lines) != 2 or not all('bootargs =' in line for line in lines):
    raise SystemExit('payload DTB differs beyond /chosen/bootargs')
PY
grep -q '^CONFIG_EROFS_FS_ZIP=y$' "$build/obj/.config" || die "kernel lacks EROFS compression"
grep -q '^CONFIG_LZ4_DECOMPRESS=y$' "$build/obj/.config" || die "kernel lacks LZ4 decompression"
grep -q '^CONFIG_RD_LZ4=y$' "$build/obj/.config" || die "kernel lacks LZ4 initramfs"
grep -q '^CONFIG_USB_CONFIGFS_ECM=y$' "$build/obj/.config" || die "kernel lacks ECM gadget"
grep -q '^CONFIG_EFI_PARTITION=y$' "$build/obj/.config" || die "kernel lacks GPT PARTNAME"

# Boot tail: official image/boot-tail with the repo device config and the
# private firmware. stock-firmware.conf is deliberately not staged: its modem
# image/ bind would hide the private ADSP files in the same target directory.
REL=7.3.7-berlna-stage1
mkdir -p "$work/release/artifacts" "$work/release/modules-root/lib/modules/$REL"
printf '{"release": "%s"}\n' "$REL" >"$work/release/manifest.json"
cp "$build/obj/.config" "$work/release/artifacts/kernel.config"
cp "$build/obj/System.map" "$work/release/artifacts/System.map"
mkdir -p "$work/device"
cp -a "$REPO_ROOT/denial/phonewave/devices/berlna/boot/tail/." "$work/device/"
rm -f "$work/device/stock-firmware.conf" "$work/device/stock-firmware.sha256"
mkdir -p "$work/device/firmware"
cp -a "$work/fwsrc/lib/firmware/." "$work/device/firmware/"
find "$work/release" "$work/device" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
mkdir -p "$work/bin"
ln -s "$mkfs_erofs" "$work/bin/mkfs.erofs"
PATH="$work/bin:$PATH" "$phonewave/image/boot-tail" "$work/release" "$work/device" \
	"$work/tail.erofs"
[[ $(($(stat -c %s "$work/tail.erofs") % 4096)) == 0 ]] || die "erofs tail not page padded"
[[ $(od -An -tx1 -N4 -j1024 "$work/tail.erofs" | tr -d ' \n') == e2e1f5e0 ]] ||
	die "erofs superblock magic missing"
if [[ -x $OUT_DIR/phonewave-berlna/tools/fsck.erofs ]]; then
	"$OUT_DIR/phonewave-berlna/tools/fsck.erofs" "$work/tail.erofs" >"$work/fsck.log" 2>&1 ||
		{ tail -10 "$work/fsck.log"; die "erofs tail failed fsck"; }
	printf 'PASS fsck.erofs: %s bytes\n' "$(stat -c %s "$work/tail.erofs")" >>"$work/fsck.log"
fi

# FIT payload: same root description U-Boot matches, same kernel/DTB, the
# adapted early userspace ramdisk.
cat >"$work/payload.its" <<'EOF'
/dts-v1/;
/ {
	description = "denial-berlna chainload payload v1";
	images {
		kernel-1 {
			description = "Linux 7.3.7-berlna-stage1";
			data = /incbin/("kernel.gz");
			type = "kernel_noload";
			arch = "arm64";
			os = "linux";
			compression = "gzip";
			load = <0>;
			entry = <0>;
			hash-1 { algo = "sha256"; };
		};
		fdt-1 {
			description = "payload DTB";
			data = /incbin/("payload.dtb");
			type = "flat_dt";
			arch = "arm64";
			compression = "none";
			hash-1 { algo = "sha256"; };
		};
		ramdisk-1 {
			description = "initramfs-berlna-phonewave";
			data = /incbin/("ramdisk.cpio.lz4");
			type = "ramdisk";
			arch = "arm64";
			os = "linux";
			compression = "none";
			hash-1 { algo = "sha256"; };
		};
	};
	configurations {
		default = "conf-1";
		conf-1 {
			description = "berlna phonewave early userspace";
			kernel = "kernel-1";
			fdt = "fdt-1";
			ramdisk = "ramdisk-1";
		};
	};
};
EOF
"$mkimage" -f "$work/payload.its" "$work/payload.itb" >"$work/mkimage.log"
python3 -I -B - "$REPO_ROOT/scripts/firmware" <<'VERIFY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from memory_contract import Fdt, parse_fit, verify_fit_hashes
dt = Fdt(Path('payload.itb').read_bytes())
items = parse_fit(dt)
verify_fit_hashes(dt, items)
for key, path in [('kernel-1', 'kernel.gz'), ('fdt-1', 'payload.dtb'),
                  ('ramdisk-1', 'ramdisk.cpio.lz4')]:
    if items[key].data != Path(path).read_bytes():
        sys.exit('FIT bytes differ: ' + key)
if dt.string('/', 'description') != 'denial-berlna chainload payload v1':
    sys.exit('FIT root description changed')
VERIFY
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" \
	--abl-fdt "${part[ablfdt]}" --control-dtb "${part[control]}" \
	--payload-dtb "$work/payload.dtb" --uboot "${part[uboot]}" \
	--kernel "$fit/Image" --fit "$work/payload.itb" \
	--initramfs "$work/ramdisk.cpio.lz4" --uboot-config "${part[ubootcf]}" \
	--runtime-reloc-guard >"$work/contract.log" 2>&1 ||
	{ tail -12 "$work/contract.log"; exit 1; }
[[ $(tail -1 "$work/contract.log") == 'contract: GUARDED' ]] ||
	{ tail -5 "$work/contract.log"; die "unexpected memory contract result"; }

# Android v3 wrapper: U-Boot in the kernel slot, FIT in the ramdisk slot, the
# erofs tail immediately after the ramdisk pages.
run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
	--kernel "${part[uboot]}" --ramdisk "$work/payload.itb" --cmdline "" \
	--os_version 13.0.0 --os_patch_level 2024-05 -o "$work/wrapper.img"
python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py" boot "$work/wrapper.img" \
	"${part[uboot]}" "$work/payload.itb"
run_bootimg_tool unpack_bootimg --boot_img "$work/wrapper.img" --out "$work/unpack" \
	>"$work/wrapper-unpack.txt"
grep -q '^boot image header version: 3$' "$work/wrapper-unpack.txt" || die "wrapper header version"
cmp "$work/unpack/kernel" "${part[uboot]}"
cmp "$work/unpack/ramdisk" "$work/payload.itb"
cat "$work/wrapper.img" "$work/tail.erofs" >"$work/phonewave-berlna-boot-UNSAFE.img"
python3 -I -S "$REPO_ROOT/tests/check-phonewave-bootimg.py" \
	"$work/phonewave-berlna-boot-UNSAFE.img" "${part[uboot]}" \
	"$work/payload.itb" "$work/tail.erofs"

mkdir -p "$work/out/hook"
cp "$work/phonewave-berlna-boot-UNSAFE.img" "$work/payload.itb" "$work/payload.dtb" \
	"$work/cmdline" "$work/kernel.gz" "$work/ramdisk.cpio.lz4" "$work/ramdisk.cpio" \
	"$work/tail.erofs" "$work/contract.log" "$work/official-userdata.txt" \
	"$off/SHA256SUMS" "$off/flash.sh" "$work/out/"
[[ ! -f $work/fsck.log ]] || cp "$work/fsck.log" "$work/out/"
cp "$work/verify_ramdisk/init" "$work/out/hook/phonewave-init"
cp "$work/verify_ramdisk/usr/lib/berlna/phonewave-watch" \
	"$work/verify_ramdisk/usr/lib/berlna/boot-watch" \
	"$work/verify_ramdisk/sbin/poweroff" "$work/out/hook/"
python3 -I -B "$REPO_ROOT/scripts/host/phonewave_monitor.py" "$work/out/monitor"
(cd "$work/out/monitor" && sha256sum -c --quiet SHA256SUMS)
printf '%s\n' \
	'UNREVIEWED host candidate for Phonewave early-userspace RAM-only qualification.' \
	'Never flash. Do not pass to fastboot boot without independent review, fresh' \
	'written owner approval for this exact artifact and operation, and the documented' \
	'recovery/monitor controls.' \
	'This package authorizes no device access, boot, flash, slot change or write.' \
	>"$work/out/DO-NOT-FLASH.txt"
(cd "$work/out" && find . -type f ! -name SHA256SUMS -printf '%P\n' | LC_ALL=C sort |
	xargs sha256sum >SHA256SUMS && sha256sum -c --quiet SHA256SUMS)
mv -Tn "$work/out" "$out"
[[ ! -e $work/out && -d $out ]] || die "package destination appeared concurrently"
cat "$out/SHA256SUMS"
echo "PASS host-only adapted Phonewave boot candidate; unapproved, no boot"
