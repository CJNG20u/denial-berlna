#!/usr/bin/env bash
# Phase 6H: the berlna device in linux-perpetua's own format
# (kernel/perpetua-device/), resolved by Perpetua's devices/config. HOST
# ONLY: configuration only; nothing is built, packaged or booted.
#
#   devices/config berlna   defconfig + mobile + qcom + sm7325 + berlna; it
#                           fails if Kconfig drops any value a fragment asks for
#   storage gate            tests/check-kernel-storage.sh on the result
#   built in                display, GPU, touch, USB console, watchdog
#   Droidloom               the kernel options Denial's barbet port gives it
#   5H agreement            the options the 5H boot depends on keep 5H values
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
unset KCONFIG_CONFIG KBUILD_OUTPUT KCONFIG_ALLCONFIG
export PATH="$TOOLS_PREFIX/usr/bin:$PATH"
need git make clang ld.lld awk
work=$(mktemp -d "${TMPDIR:-/tmp}/perpetua-device.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cd "$REPO_ROOT"
pinned=0c4e7e76fc3d54fdea38b6994f89443a24aa73b8
[[ $(git -C "$KERNEL_SRC" rev-parse HEAD) == "$pinned" ]] || die "expected the pinned Perpetua tree"
src="$work/src" obj="$work/obj"
mkdir "$src"
git -C "$KERNEL_SRC" archive "$pinned" | tar -x -C "$src"
for p in kernel/patches/*.patch; do git -C "$src" apply "$REPO_ROOT/$p"; done
cp device/berlna/sm7325-motorola-berlna.dts "$src/arch/arm64/boot/dts/qcom/"
cp -r kernel/perpetua-device/. "$src/"
[[ $(cd "$src" && sh devices/config --fragments berlna | tr '\n' ' ') == \
	"arch/arm64/configs/defconfig arch/arm64/configs/mobile.config arch/arm64/configs/qcom.config arch/arm64/configs/sm7325.config devices/berlna/kernel.config " ]] ||
	die "unexpected fragment order"
(cd "$src" && ARCH=arm64 LLVM=1 sh devices/config berlna "$obj") >"$work/config.log" 2>&1 ||
	{ grep -v -e "^WARNING: Value requested" -e "^Requested value" -e "^Actual value" "$work/config.log" | tail -30; die "devices/config berlna failed"; }
echo "PASS devices/config berlna: every fragment value survives Kconfig"
tests/check-kernel-storage.sh "$obj/.config"
echo "PASS storage gate on the Perpetua-format configuration"

value() { sed -n "s/^CONFIG_$1=//p" "$obj/.config"; }
for o in SC_GCC_7280 PINCTRL_SC7280 INTERCONNECT_QCOM_SC7280 QCOM_RPMHPD SC_DISPCC_7280 \
	DRM_MSM DRM_MSM_DPU DRM_MSM_DSI DRM_MSM_DSI_7NM_PHY DRM_SIMPLEDRM SC_GPUCC_7280 \
	SPI_QCOM_GENI QCOM_GPI_DMA TOUCHSCREEN_NT36536_SPI USB_DWC3_QCOM USB_CONFIGFS_ACM \
	USB_CONFIGFS_NCM QCOM_WDT ARM64_FDT_HANDOFF THERMAL_OF DEVFREQ_THERMAL; do
	[[ $(value "$o") == y ]] || die "$o is $(value "$o"), expected built in"
done
echo "PASS built in: clocks, pinctrl, display, GPUCC, touch, USB console, watchdog"
# What droidloom-doctor (droidloom fbf986d5, runtime/droidloom-doctor) checks,
# as configuration: binder(fs); user, PID, mount, IPC, UTS, network and
# cgroup namespaces; cgroup v2 memory and pids; seccomp filters; veth and
# nftables; dma-buf, sync_file and dma-buf heaps; proc, sysfs and tmpfs.
# Then Denial's own: Landlock (pacman 7), zram, NTSYNC, IKCONFIG_PROC (the
# doctor reads /proc/config.gz).
for o in ANDROID_BINDER_IPC ANDROID_BINDERFS NAMESPACES USER_NS PID_NS IPC_NS UTS_NS NET_NS \
	CGROUPS MEMCG CGROUP_PIDS SECCOMP SECCOMP_FILTER VETH NF_TABLES DMA_SHARED_BUFFER \
	SYNC_FILE DMABUF_HEAPS DMABUF_HEAPS_SYSTEM PROC_FS SYSFS TMPFS \
	SECURITY_LANDLOCK ZRAM NTSYNC IKCONFIG_PROC; do
	v=$(value "$o")
	[[ $v == y ]] || die "Droidloom/Denial: $o is ${v:-unset}"
done
echo "PASS droidloom-doctor kernel checks as configuration, plus Landlock, zram, NTSYNC and /proc/config.gz"
# The options 5H's working boot depends on keep their 5H value.
fivecfg="$OUT_DIR/preserved-phase5h/artifacts/config-berlna-stage1"
for o in ARM64_FDT_HANDOFF QCOM_WDT SC_GCC_7280 PINCTRL_SC7280 PHY_QCOM_USB_SNPS_FEMTO_V2 \
	USB_DWC3_QCOM USB_CONFIGFS_ACM DRM_SIMPLEDRM ARM_SMMU_QCOM QCOM_RPMHPD; do
	a=$(sed -n "s/^CONFIG_$o=//p" "$fivecfg")
	[[ $(value "$o") == "$a" ]] || die "$o: 5H $a, Perpetua-format $(value "$o")"
done
echo "PASS 5H agreement: handoff, watchdog, clocks, USB console and simpledrm keep their 5H values"
echo "INFO $(grep -c '=m$' "$obj/.config") modules, $(grep -c '=y$' "$obj/.config") built-in options (defconfig-based; not built)"
echo "PASS Perpetua-format berlna device checks"
