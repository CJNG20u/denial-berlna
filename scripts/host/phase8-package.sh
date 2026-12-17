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
#         - the payload DTB's storage, GPU and eFuse nodes;
#         - the derived payload.dtb, kernel.gz and payload.itb SHA-256 equal
#           the "derived" pins in p8-1.inputs (P8-1 review: derived digests
#           were printed but never enforced).
#       It writes NO boot image and keeps nothing: it prints the digests a
#       reviewer should expect and deletes the directory. P8_INPUTS may name
#       another pin file, in validate mode only: the gate's own tests, and
#       kernel/phase8/p8-1t.inputs (P8-1T, thermal layer; packet §9).
#
#   Command line: kernel/phase8/p8-1.cmdline, unless the pin file has a line
#       "cmdline NAME SHA256" naming kernel/phase8/NAME (pinned by the SHA-256
#       of its newline-stripped text, the same value as the review record's
#       "cmdline" key). P8-1T-ADSP must name p8-1t-adsp.cmdline, which may
#       only append its two read-only diagnostic tokens to p8-1.cmdline.
#
#   P8-G1 must name p8-g1.cmdline: p8-1t-adsp.cmdline plus exactly the USB
#       network, RAM root and a 1800 s root wait (the only variant with them).
#   P8-T1 is P8-G1 with the touch-diagnostic kernel Image (0006): the same
#       cmdline, DTB and initramfs pins.
#   P8_VARIANT=p8-1 (default), p8-1t, p8-1t-adc, p8-1t-gpio, p8-1t-adsp, p8-g1, p8-t1, p8-t2 or p8-g2 selects the pin file for both modes:
#       kernel/phase8/p8-1.inputs or kernel/phase8/p8-1t.inputs (thermal layer
#       and DSI refgen; packet sections 9 and 10). The package directory and image
#       name carry the variant, so packaging P8-1T never touches the P8-1
#       package of the sixth boot. Any other value is refused.
#
#   phase8-package.sh package RUN REVIEW_RECORD
#       The same, then the v3 boot image in $OUT_DIR/UNSAFE-chainload-phase8-VARIANT.
#       Refused unless scripts/host/review-record.py accepts REVIEW_RECORD
#       (outside the repository): exactly one "sha256 KEY HEX" line per input,
#       the cmdline and the three derived outputs, each equal to what was just
#       computed; "independent-review: approved"; reviewer and signer lines;
#       and REVIEW_RECORD.sig, an OpenSSH signature by that signer listed in
#       $P8_ALLOWED_SIGNERS (owner-held, outside the repository). Packaging is
#       not approval to boot: `fastboot boot` still needs the owner's written
#       approval (AGENTS.md §1).
source "$(dirname "$0")/../lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need sha256sum fdtput fdtget dtc gzip python3 cmp
mode=${1:-} run=${2:-}
[[ $mode == validate || $mode == package ]] && [[ -n $run && $run != */* ]] ||
	die "usage: $0 validate RUN | package RUN REVIEW_RECORD"
d="$REPO_ROOT/kernel/phase8"
variant=${P8_VARIANT:-p8-1}
[[ $variant == p8-1 || $variant == p8-1t || $variant == p8-1t-adc || $variant == p8-1t-gpio || $variant == p8-1t-adsp || $variant == p8-g1 || $variant == p8-t1 || $variant == p8-t2 || $variant == p8-g2 ]] ||
	die "P8_VARIANT must be p8-1 or p8-1t or p8-1t-adc or p8-1t-gpio or p8-1t-adsp or p8-g1 or p8-t1 or p8-t2 or p8-g2"
inputs="$d/$variant.inputs"
if [[ -n ${P8_INPUTS:-} ]]; then
	[[ $mode == validate ]] || die "P8_INPUTS is for validate only; package uses P8_VARIANT (p8-1 or p8-1t or p8-1t-adc or p8-1t-gpio or p8-1t-adsp)"
	[[ -z ${P8_VARIANT:-} ]] || die "P8_INPUTS and P8_VARIANT are exclusive"
	inputs=$P8_INPUTS
fi
[[ -f $inputs ]] || die "no pin file $(basename "$inputs")"
echo "variant $variant: pins $(basename "$inputs")"
base=$(cat "$d/p8-1.cmdline")
cmdfile=p8-1.cmdline cmdpin=
while read -r key rel sha; do
	[[ $key == cmdline ]] || continue
	[[ -z $cmdpin ]] || die "more than one cmdline line in $(basename "$inputs")"
	[[ $rel =~ ^p8-(1[a-z0-9-]*|g1)\.cmdline$ && $sha =~ ^[0-9a-f]{64}$ ]] || die "malformed cmdline pin"
	cmdfile=$rel cmdpin=$sha
done <"$inputs"
cmdline=$(cat "$d/$cmdfile") || die "missing $cmdfile"
cmd_sha=$(printf '%s' "$cmdline" | sha256sum | cut -d' ' -f1)
[[ -z $cmdpin || $cmd_sha == "$cmdpin" ]] || die "$cmdfile differs from its pin"
adsp_extra='dyndbg="func _pmic_arb_read_apid_map +p" log_buf_len=1M'
g1_extra='berlna.usbnet=1 berlna.rootfs=1 berlna.rootfs_wait=1800'
if [[ $variant == p8-1t-adsp ]]; then
	[[ $cmdfile == p8-1t-adsp.cmdline ]] || die "P8-1T-ADSP pins must name p8-1t-adsp.cmdline"
fi
# P8-T1 (touch diagnostics) is G1 with another kernel Image: same cmdline.
if [[ $variant == p8-g1 || $variant == p8-t1 || $variant == p8-t2 || $variant == p8-g2 ]]; then
	[[ $cmdfile == p8-g1.cmdline ]] || die "P8-G1 and P8-T1 pins must name p8-g1.cmdline"
fi
if [[ $cmdfile == p8-1t-adsp.cmdline ]]; then
	# Named by the P8-1T-ADSP pins, or by a validate-only P8_INPUTS dry run.
	[[ $variant == p8-1t-adsp || ( -n ${P8_INPUTS:-} && $mode == validate ) ]] ||
		die "only P8-1T-ADSP may name another command line"
	[[ $cmdline == "$base $adsp_extra" ]] || die "p8-1t-adsp.cmdline must be p8-1.cmdline plus exactly: $adsp_extra"
elif [[ $cmdfile == p8-g1.cmdline ]]; then
	[[ $variant == p8-g1 || $variant == p8-t1 || $variant == p8-t2 || $variant == p8-g2 || ( -n ${P8_INPUTS:-} && $mode == validate ) ]] ||
		die "only P8-G1 and P8-T1 may name p8-g1.cmdline"
	[[ $cmdline == "$base $adsp_extra $g1_extra" ]] ||
		die "p8-g1.cmdline must be p8-1t-adsp.cmdline plus exactly: $g1_extra"
elif [[ $cmdfile != p8-1.cmdline ]]; then
	die "only P8-1T-ADSP may name another command line"
fi
[[ $cmdline == *msm.separate_gpu_kms=1* && $cmdline == *panic_on_oops=1* && $cmdline == *panic=45* ]] ||
	die "the P8-1 command line lost a required token"
[[ $cmdfile == p8-g1.cmdline || ( $cmdline != *berlna.usbnet* && $cmdline != *berlna.rootfs* ) ]] ||
	die "P8-1 carries no USB network and no RAM root"
echo "cmdline $cmdfile sha256 $cmd_sha"
declare -A path want derived
while read -r key rel sha; do
	[[ -z $key || $key == \#* || $key == cmdline ]] && continue
	if [[ $key == derived ]]; then
		derived[$rel]=$sha
		continue
	fi
	path[$key]="$OUT_DIR/${rel/RUN/$run}"
	want[$key]=$sha
done <"$inputs"
for key in image dtb initrd uboot ubootcf control ablfdt; do
	[[ -f ${path[$key]} && ! -L ${path[$key]} ]] || die "missing input $key: ${path[$key]}"
	[[ $(sha256sum "${path[$key]}" | cut -d' ' -f1) == "${want[$key]}" ]] || die "input $key differs from $(basename "$inputs")"
done
echo "PASS inputs: 7 files match kernel/phase8/$(basename "$inputs"); cmdline sha256 $cmd_sha"
if [[ $mode == package ]]; then
	rec=${3:?REVIEW_RECORD}
	rec=$(realpath -e "$rec")
	[[ $rec != "$(realpath "$REPO_ROOT")"/* ]] || die "the review record must live outside the repository"
	[[ -n ${P8_ALLOWED_SIGNERS:-} ]] || die "set P8_ALLOWED_SIGNERS to the owner's allowed-signers file"
	need ssh-keygen
	# Checked in full below, once the derived digests are known.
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
[[ $(fdtget -t s "$w/payload.dtb" /chosen bootargs) == "$cmdline" ]] || die "bootargs round trip"
[[ $(wc -l <"$w/dtb.diff") == 1 && $(cat "$w/dtb.diff") == '> 		bootargs = "'"${cmdline//\"/\\\"}"'";' ]] ||
	{ cat "$w/dtb.diff"; die "the payload DTB differs from the reviewed DTB by more than bootargs"; }
status() { fdtget -t s "$w/payload.dtb" "$1" status 2>/dev/null || echo okay; }
for n in /soc@0/gpu@3d00000 /soc@0/ufshc@1d84000 /soc@0/efuse@784000; do
	# status() reads a missing node as okay; require the node first (G2 r1 review note).
	fdtget "$w/payload.dtb" "$n" compatible >/dev/null 2>&1 || die "payload DTB has no $n"
	# P8-G2 only: the GPU (its DTB delta is checked by phase8-gpu-dtb.py in the run).
	[[ $variant == p8-g2 && $n == /soc@0/gpu@3d00000 ]] && continue
	[[ $(status "$n") == disabled ]] || die "payload DTB enables $n"
done
gpu=disabled
[[ $variant == p8-g2 ]] && gpu=okay
[[ $(status /soc@0/gpu@3d00000) == "$gpu" ]] || die "payload DTB: GPU is not $gpu"
# Touch (SPI13) only for P8-G1, whose pinned cmdline only P8-G1 may name.
spi13=disabled
[[ $cmdfile == p8-g1.cmdline ]] && spi13=okay
[[ $(status /soc@0/geniqup@ac0000/spi@a94000) == "$spi13" ]] || die "payload DTB: SPI13 is not $spi13"
size=$(stat -c %s "$w/payload.dtb")
((size <= 2 * 1024 * 1024)) || die "payload DTB exceeds U-Boot's FDT buffer"
echo "PASS payload DTB: reviewed DTB + bootargs only; GPU $gpu; UFS, eFuse disabled; SPI13 $spi13; framebuffer on"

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
declare -A got
for f in payload.dtb kernel.gz payload.itb; do
	got[$f]=$(sha256sum "$w/$f" | cut -d' ' -f1)
	echo "EXPECT $f ${got[$f]}"
done
for f in payload.dtb kernel.gz payload.itb; do
	[[ -n ${derived[$f]:-} ]] || die "no derived pin for $f in $(basename "$inputs")"
	[[ ${got[$f]} == "${derived[$f]}" ]] || die "derived $f differs from its pin ${derived[$f]}"
done
((${#derived[@]} == 3)) || die "unexpected derived pins: ${!derived[*]}"
echo "PASS derived digests: payload.dtb, kernel.gz and payload.itb equal their pins"

[[ $mode == package ]] || { echo "PASS validate: nothing written; no boot image exists"; exit 0; }

# ---- review record: exact digests and the owner's signature ---------------
expect=("cmdline=$cmd_sha")
for key in image dtb initrd uboot ubootcf control ablfdt; do expect+=("$key=${want[$key]}"); done
for f in payload.dtb kernel.gz payload.itb; do expect+=("$f=${got[$f]}"); done
python3 -I -B "$REPO_ROOT/scripts/host/review-record.py" "$rec" --allowed-signers "$P8_ALLOWED_SIGNERS" \
	--repo "$REPO_ROOT" "${expect[@]}" || die "the review record does not authorize these exact outputs"

# ---- package (only after the review record above) -----------------------
source "$REPO_ROOT/scripts/mkbootimg-toolchain.sh"
check_bootimg_tools
pkg="$OUT_DIR/UNSAFE-chainload-phase8-$variant"
img="chainload-phase8-$variant-UNSAFE.img"
[[ ! -e $pkg && ! -e $pkg.partial ]] || die "$pkg or $pkg.partial exists; move it aside first"
mkdir -m 700 "$pkg.partial"
cp "$w/payload.dtb" "$w/payload.itb" "$w/payload.its" "$pkg.partial/"
run_bootimg_tool mkbootimg --header_version 3 --pagesize 4096 --base 0x00000000 \
	--kernel "${path[uboot]}" --ramdisk "$w/payload.itb" --cmdline "" \
	--os_version 13.0.0 --os_patch_level 2024-05 -o "$pkg.partial/$img"
python3 -I -S "$REPO_ROOT/tests/check-bootimg-v3.py" boot "$pkg.partial/$img" \
	"${path[uboot]}" "$w/payload.itb"
run_bootimg_tool unpack_bootimg --boot_img "$pkg.partial/$img" --out "$w/unpack" >"$w/unpack.txt"
grep -q 'boot image header version: 3' "$w/unpack.txt" || die "not a v3 header"
cmp -s "$w/unpack/kernel" "${path[uboot]}" && cmp -s "$w/unpack/ramdisk" "$w/payload.itb" || die "round trip"
cp "$rec" "$pkg.partial/REVIEW-RECORD"
cat >"$pkg.partial/DO-NOT-FLASH.txt" <<EOF
Phase 8 $variant RAM-only image ($([[ $cmdfile == p8-g1.cmdline ]] && echo "native display, touch, stock ADSP and
PMIC GLINK, RAM root over USB only after the G1 thermal admission" || echo "native display, no touch, no RAM root");
pins kernel/phase8/$variant.inputs).
Never flash it. fastboot boot needs the owner's written approval of that one
operation, after the review recorded in REVIEW-RECORD. See
docs/phase-8-first-graphical-boot.md.
EOF
(cd "$pkg.partial" && sha256sum "$img" payload.itb payload.dtb >SHA256SUMS)
mv "$pkg.partial" "$pkg"
chmod -R go-rwx "$pkg"
cat "$pkg/SHA256SUMS"
