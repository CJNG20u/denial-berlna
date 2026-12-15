#!/usr/bin/env bash
# Phase 6F GPU diagnostics, host validation. HOST ONLY: no device or firmware.
#
#   BUILD      msm-gpu-diag against the pinned Perpetua UAPI, -Werror, for the
#              host and for static aarch64
#   CROSS-CHECK every PM4 type-7 header (opcodes 0..127, counts 0..0x3fff)
#              equals the pinned kernel's own PKT7() macro
#   EMULATED   the aarch64 binary's selftest under QEMU user mode
#   HOST GPU   syncobj timeline checks on this host's render node when one
#              exists (another driver: proves the generic DRM path only);
#              info and submit must refuse a non-msm node
#   STATIC     the device report script is read-only and POSIX sh
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need cc aarch64-linux-gnu-gcc qemu-aarch64-static git sed
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$REPO_ROOT"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
src=tools/gpu-diag/msm-gpu-diag.c
mkdir -p "$work/include/drm"
for f in drm.h drm_mode.h msm_drm.h; do
	# What headers_install does to these files.
	git -C "$KERNEL_SRC" show "$pinned:include/uapi/drm/$f" |
		sed -E 's/\b(__user|__force|__iomem)\b//g' >"$work/include/drm/$f"
done
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -I"$work/include")
cc "${flags[@]}" "$src" -o "$work/diag-host"
aarch64-linux-gnu-gcc "${flags[@]}" -static "$src" -o "$work/diag-arm64"
file "$work/diag-arm64" | grep -q 'ARM aarch64.*statically linked' || die "not a static aarch64 binary"
echo "PASS build: host and static aarch64, -Werror, pinned UAPI"

# Cross-check against the kernel's PM4_PARITY() and PKT7().
git -C "$KERNEL_SRC" show "$pinned:drivers/gpu/drm/msm/adreno/adreno_gpu.h" >"$work/adreno_gpu.h"
{
	echo '#define main diag_main'
	echo "#include \"$REPO_ROOT/$src\""
	echo '#undef main'
	echo 'typedef uint32_t u32;'
	sed -n '/^static inline u32 PM4_PARITY(u32 val)/,/^}/p' "$work/adreno_gpu.h"
	sed -n '/^#define PKT7(opcode, cnt)/,/PM4_PARITY(opcode) << 23))/p' "$work/adreno_gpu.h"
	cat <<'C'
int main(void)
{
	unsigned long n = 0;
	for (uint32_t op = 0; op < 128; op++)
		for (uint32_t cnt = 0; cnt <= 0x3fff; cnt++, n++)
			if (pkt7(op, cnt) != (uint32_t)PKT7(op, cnt)) {
				printf("mismatch op=%u cnt=%u\n", op, cnt);
				return 1;
			}
	printf("PASS PM4 cross-check: %lu type-7 headers equal the kernel's PKT7()\n", n);
	return 0;
}
C
} >"$work/xcheck.c"
grep -q 'define PKT7' "$work/xcheck.c" || die "PKT7 not found in the pinned kernel"
# PKT7() uses CP_TYPE7_PKT from the generated pm4 header: check its value.
git -C "$KERNEL_SRC" show "$pinned:drivers/gpu/drm/msm/registers/adreno/adreno_pm4.xml" |
	grep -q '<value name="CP_TYPE7_PKT" value="0x70000000"/>' || die "CP_TYPE7_PKT"
for op in 'CP_NOP" value="0x10"' 'CP_WAIT_MEM_WRITES" value="0x12"' 'CP_MEM_WRITE" value="0x3d"'; do
	git -C "$KERNEL_SRC" show "$pinned:drivers/gpu/drm/msm/registers/adreno/adreno_pm4.xml" |
		grep -q "<value name=\"$op/>" || die "opcode $op"
done
cc "${flags[@]}" -Wno-unused-function "$work/xcheck.c" -o "$work/xcheck"
"$work/xcheck"

qemu-aarch64-static "$work/diag-arm64" selftest >"$work/selftest" || { cat "$work/selftest"; die "selftest"; }
tail -1 "$work/selftest" | grep -qx 'result=PASS selftest'
echo "PASS emulated: aarch64 selftest under QEMU user mode"

node=$(ls /dev/dri/renderD* 2>/dev/null | head -1 || true)
if [[ -n $node ]]; then
	set +e
	"$work/diag-host" syncobj "$node" >"$work/syncobj"; rc=$?
	"$work/diag-host" info "$node" >"$work/info"; irc=$?
	"$work/diag-host" submit "$node" >"$work/submit"; src_rc=$?
	set -e
	drv=$(sed -n 's/^driver=//p' "$work/info")
	if [[ $drv == msm ]]; then die "unexpected msm node on the build host"; fi
	[[ $irc == 2 && $src_rc == 2 ]] || die "info/submit did not refuse the $drv node"
	case $rc in
	0) echo "PASS host GPU ($drv): timeline syncobj create, ETIME, signal, query, wait, transfer" ;;
	2) echo "SKIP host GPU ($drv): $(tail -1 "$work/syncobj")" ;;
	*) cat "$work/syncobj"; die "syncobj checks failed on $drv" ;;
	esac
	echo "PASS refusal: info and submit decline the non-msm $drv node"
else
	echo "SKIP host GPU: no render node on this host"
fi

sh -n tools/gpu-diag/gpu-bringup-report.sh
if grep -nE '(>|tee)[^|&]*(/sys/|/proc/sys|/dev/(block|sd|mmc))|modprobe|insmod|echo [0-9a-z]+ *> */sys|fastboot|dd |mount ' \
	tools/gpu-diag/gpu-bringup-report.sh; then
	die "the report script writes to the system"
fi
echo "PASS device report script: POSIX sh, read-only"
echo "PASS GPU diagnostics host checks"
