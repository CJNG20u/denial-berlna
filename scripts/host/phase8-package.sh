#!/usr/bin/env bash
# Phase 8 packaging workflow for P8-1. HOST ONLY. Never flashes, never talks to
# a device.
#
#   phase8-package.sh validate RUN
#       Checks every input in kernel/phase8/p8-1.inputs by SHA-256 (RUN is the
#       phase8-runs directory name). In a temporary directory it then builds
#       the payload DTB (the display DTB plus kernel/phase8/p8-1.cmdline as
#       /chosen/bootargs; nothing else may differ), the gzipped kernel and
#       the FIT, exactly as package-chainload.sh does for 5H. It then checks:
#         - U-Boot's extraction limits;
#         - the FIT hashes;
#         - the ABL memory placement contract against the live ABL FDT;
#         - the payload DTB's storage, GPU and eFuse nodes.
#       It writes NO boot image and keeps nothing: it prints the digests a
#       reviewer should expect and deletes the directory.
#
#   phase8-package.sh package RUN REVIEW_RECORD
#       The same, then the v3 boot image in $OUT_DIR/UNSAFE-chainload-phase8-p8-1.
#       Refused unless REVIEW_RECORD (outside the repository) names every
#       input SHA-256 of p8-1.inputs, the cmdline SHA-256, a reviewer and
#       "independent-review: approved". Packaging is not approval to boot:
#       `fastboot boot` still needs the owner's written approval (AGENTS.md §1).
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need sha256sum fdtput fdtget dtc gzip python3 cmp
mode=${1:-} run=${2:-}
[[ $mode == validate || $mode == package ]] && [[ -n $run && $run != */* ]] ||
	die "usage: $0 validate RUN | package RUN REVIEW_RECORD"
d="$REPO_ROOT/kernel/phase8"
cmdline=$(cat "$d/p8-1.cmdline")
[[ $cmdline == *msm.separate_gpu_kms=1* && $cmdline == *panic_on_oops=1* && $cmdline == *panic=45* ]] ||
	die "the P8-1 command line lost a required token"
[[ $cmdline != *berlna.usbnet* && $cmdline != *berlna.rootfs* ]] || die "P8-1 carries no USB network and no RAM root"
cmd_sha=$(printf '%s' "$cmdline" | sha256sum | cut -d' ' -f1)
declare -A path want
while read -r key rel sha; do
	[[ -z $key || $key == \#* ]] && continue
	path[$key]="$OUT_DIR/${rel/RUN/$run}"
	want[$key]=$sha
done <"$d/p8-1.inputs"
for key in image dtb initrd uboot ubootcf control ablfdt; do
	[[ -f ${path[$key]} && ! -L ${path[$key]} ]] || die "missing input $key: ${path[$key]}"
	[[ $(sha256sum "${path[$key]}" | cut -d' ' -f1) == "${want[$key]}" ]] || die "input $key differs from p8-1.inputs"
done
echo "PASS inputs: 7 files match kernel/phase8/p8-1.inputs; cmdline sha256 $cmd_sha"
if [[ $mode == package ]]; then
	rec=${3:?REVIEW_RECORD}
	rec=$(realpath -e "$rec")
	[[ $rec != "$(realpath "$REPO_ROOT")"/* ]] || die "the review record must live outside the repository"
	grep -qx 'independent-review: approved' "$rec" || die "the review record does not approve packaging"
	grep -qE '^reviewer: .{3,}' "$rec" || die "the review record names no reviewer"
	for key in "${!want[@]}"; do grep -q "${want[$key]}" "$rec" || die "the review record does not name $key"; done
	grep -q "$cmd_sha" "$rec" || die "the review record does not name the command line"
fi

mkimage="$OUT_DIR/uboot-berlna-diag/tools/mkimage"
[[ -x $mkimage ]] || die "mkimage missing ($mkimage)"
FIT_DESC="denial-berlna chainload payload v1"
grep -qxF "berlna_desc=$FIT_DESC" "$REPO_ROOT/bootloader/configs/denial-berlna-diag.env" || die "FIT description"
w=$(mktemp -d "${TMPDIR:-/tmp}/p8pkg.XXXXXX")
trap 'rm -rf -- "$w"' EXIT

# Payload DTB: the reviewed display DTB plus bootargs, and nothing else.
cp "${path[dtb]}" "$w/payload.dtb"
fdtput -t s "$w/payload.dtb" /chosen bootargs "$cmdline"
[[ $(fdtget -t s "$w/payload.dtb" /chosen/framebuffer@e1000000 status) == okay ]] || die "boot framebuffer not enabled"
diff <(dtc -q -I dtb -O dts "${path[dtb]}") <(dtc -q -I dtb -O dts "$w/payload.dtb") | grep '^[<>]' >"$w/dtb.diff" || true
[[ $(wc -l <"$w/dtb.diff") == 1 && $(cat "$w/dtb.diff") == '> 		bootargs = "'"$cmdline"'";' ]] ||
	{ cat "$w/dtb.diff"; die "the payload DTB differs from the reviewed DTB by more than bootargs"; }
status() { fdtget -t s "$w/payload.dtb" "$1" status 2>/dev/null || echo okay; }
for n in /soc@0/gpu@3d00000 /soc@0/ufshc@1d84000 /soc@0/efuse@784000 /soc@0/geniqup@ac0000/spi@a94000; do
	[[ $(status "$n") == disabled ]] || die "payload DTB enables $n"
done
size=$(stat -c %s "$w/payload.dtb")
((size <= 2 * 1024 * 1024)) || die "payload DTB exceeds U-Boot's FDT buffer"
echo "PASS payload DTB: reviewed DTB + bootargs only; GPU, UFS, eFuse, SPI13 disabled; framebuffer on"

# Kernel: deterministic gzip, round-trip, U-Boot extraction limits (as 5H).
gzip -9 -n -c "${path[image]}" >"$w/kernel.gz"
gzip -dc "$w/kernel.gz" | cmp - "${path[image]}" || die "Image.gz round trip"
limit=$(sed -n 's/^CONFIG_SYS_XIMG_LEN=//p' "${path[ubootcf]}")
ksize=$(stat -c %s "${path[image]}") rsize=$(stat -c %s "${path[initrd]}")
((ksize > 0 && ksize <= limit && ksize <= 128 * 1024 * 1024)) || die "kernel exceeds U-Boot extraction capacity"
((rsize > 0 && rsize <= 128 * 1024 * 1024)) || die "initramfs exceeds extraction capacity"
release=$(grep -a -o -m1 'Linux version [A-Za-z0-9._+~-]*' "${path[image]}" | head -1 | cut -d' ' -f3)
[[ $release =~ ^[A-Za-z0-9._+~-]+$ ]] || die "kernel release not found"
echo "PASS kernel: $ksize bytes (limit $((limit))), release $release; initramfs $rsize bytes"

# FIT, as package-chainload.sh make_fit(); fixed timestamp.
ln -s "${path[initrd]}" "$w/ramdisk.cpio.gz"
cat >"$w/payload.its" <<EOF
/dts-v1/;
/ {
	description = "$FIT_DESC";
	images {
		kernel-1 {
			description = "Linux $release";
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
			description = "initramfs-berlna-phase8";
			data = /incbin/("ramdisk.cpio.gz");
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
			description = "berlna phase 8 P8-1";
			kernel = "kernel-1";
			fdt = "fdt-1";
			ramdisk = "ramdisk-1";
		};
	};
};
EOF
(cd "$w" && SOURCE_DATE_EPOCH=$SOURCE_DATE_EPOCH "$mkimage" -f payload.its payload.itb >mkimage.txt) || die "mkimage"
[[ $(fdtget -t s "$w/payload.itb" / description) == "$FIT_DESC" ]] || die "FIT description"
python3 -I - "$REPO_ROOT/scripts/firmware" "$w" <<'PY' || die "FIT contents"
import sys
sys.path.insert(0, sys.argv[1])
from memory_contract import Fdt, read_regular_file, parse_fit, verify_fit_hashes
from pathlib import Path
w = Path(sys.argv[2])
fit = Fdt(read_regular_file(w / "payload.itb"))
images = parse_fit(fit)
verify_fit_hashes(fit, images)
for key, name in (("kernel-1", "kernel.gz"), ("fdt-1", "payload.dtb"), ("ramdisk-1", "ramdisk.cpio.gz")):
    assert images[key].data == (w / name).resolve().read_bytes(), key
print("PASS FIT: three SHA-256 hashes verify; each image equals its input")
PY
python3 -I -B "$REPO_ROOT/scripts/firmware/memory_contract.py" --abl-fdt "${path[ablfdt]}" \
	--control-dtb "${path[control]}" --payload-dtb "$w/payload.dtb" --uboot "${path[uboot]}" \
	--kernel "${path[image]}" --fit "$w/payload.itb" --initramfs "${path[initrd]}" \
	--uboot-config "${path[ubootcf]}" --runtime-reloc-guard >"$w/contract.txt" 2>&1
rc=$?
grep -E '^(PASS|GUARDED|FAIL|RESULT|VERDICT)' "$w/contract.txt" | tail -8
((rc == 0)) || { cat "$w/contract.txt"; die "memory placement contract (rc=$rc)"; }
echo "PASS placement contract (as for 5H: ABL's own load address stays runtime-guarded)"
echo "EXPECT payload.dtb $(sha256sum "$w/payload.dtb" | cut -d' ' -f1)"
echo "EXPECT kernel.gz   $(sha256sum "$w/kernel.gz" | cut -d' ' -f1)"
echo "EXPECT payload.itb $(sha256sum "$w/payload.itb" | cut -d' ' -f1)"

[[ $mode == package ]] || { echo "PASS validate: nothing written; no boot image exists"; exit 0; }

# ---- package (only after the review record above) -----------------------
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
check_bootimg_tools
pkg="$OUT_DIR/UNSAFE-chainload-phase8-p8-1"
[[ ! -e $pkg ]] || die "$pkg exists; move it aside first"
mkdir -m 700 "$pkg.partial"
cp "$w/payload.dtb" "$w/payload.itb" "$w/payload.its" "$pkg.partial/"
run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
	--kernel "${path[uboot]}" --ramdisk "$w/payload.itb" --cmdline "" \
	--os_version 13.0.0 --os_patch_level 2024-05 -o "$pkg.partial/chainload-phase8-p8-1-UNSAFE.img"
python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py" boot "$pkg.partial/chainload-phase8-p8-1-UNSAFE.img" \
	"${path[uboot]}" "$w/payload.itb"
run_bootimg_tool unpack_bootimg --boot_img "$pkg.partial/chainload-phase8-p8-1-UNSAFE.img" --out "$w/unpack" >"$w/unpack.txt"
grep -q 'boot image header version: 3' "$w/unpack.txt" || die "not a v3 header"
cmp -s "$w/unpack/kernel" "${path[uboot]}" && cmp -s "$w/unpack/ramdisk" "$w/payload.itb" || die "round trip"
cp "$rec" "$pkg.partial/REVIEW-RECORD"
cat >"$pkg.partial/DO-NOT-FLASH.txt" <<EOF
Phase 8 P8-1 RAM-only diagnostic image (native display, no touch, no RAM root).
Never flash it. fastboot boot needs the owner's written approval of that one
operation, after the review recorded in REVIEW-RECORD. See
docs/phase-8-first-graphical-boot.md.
EOF
(cd "$pkg.partial" && sha256sum chainload-phase8-p8-1-UNSAFE.img payload.itb payload.dtb >SHA256SUMS)
mv "$pkg.partial" "$pkg"
chmod -R go-rwx "$pkg"
cat "$pkg/SHA256SUMS"
