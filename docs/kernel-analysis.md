# Kernel Analysis

## 1. Stock kernel (verified from `/proc/config.gz` on the device)

`5.4.210-moto-00344-g2e01fa058580`, Android clang 11.0.2, `CONFIG_LTO_CLANG=y`, `CONFIG_CFI_CLANG=y`,
`CONFIG_SHADOW_CALL_STACK=y`, `CONFIG_QGKI=y` (Qualcomm "GKI-ish" build with `CONFIG_GKI_HIDDEN_*`),
`CONFIG_ARCH_LAHAINA/SHIMA/YUPIK=y`, `CONFIG_ARM64_VA_BITS=39`, 4K pages,
`CONFIG_CMDLINE="cgroup_disable=pressure"` with `CMDLINE_EXTEND`.

### Options relevant to a GNU/Linux userspace

| Option | Stock | Needed by | Consequence |
|---|---|---|---|
| `CONFIG_FHANDLE` | **not set** | systemd (hard requirement) | systemd can't run |
| `CONFIG_USER_NS` | **not set** | Droidloom (namespaces), Flatpak, bubblewrap | Android-app layer blocked |
| `CONFIG_DRM_MSM` | **not set** | Mesa freedreno/turnip, mainline KMS | No open GPU stack. Display is the downstream SDE `msm_drm.ko` module |
| `CONFIG_QCOM_KGSL` | y | Proprietary Adreno blobs only | Only Android/libhybris-style graphics |
| `CONFIG_VT`, `CONFIG_FB`, `DRM_FBDEV_EMULATION` | not set | Text console | No local console |
| `CONFIG_AUTOFS_FS` | not set | systemd automount | Degraded |
| `CONFIG_NF_TABLES` | not set | Modern firewall (nftables) | iptables-legacy only |
| `CONFIG_USB_CONFIGFS_RNDIS/ECM` | not set (`NCM`, `F_FS` = y) | USB networking | NCM is usable |
| `CONFIG_ANDROID_BINDER_IPC`, `BINDERFS` | y | Droidloom | OK |
| `CONFIG_CGROUPS`, `BPF_SYSCALL`, `CGROUP_BPF`, `SECCOMP` | y | systemd | OK |
| `CONFIG_SQUASHFS`, `BTRFS_FS` | not set | Some image formats | ext4/f2fs only |

Also: `CONFIG_DEVTMPFS` **not set** (Android's ueventd fills `/dev`; systemd/udev expect devtmpfs),
`CONFIG_MODULE_SIG` not set, `CONFIG_MODVERSIONS=y`.

Because these options are built-in and the stock kernel is built with LTO+CFI and `MODVERSIONS`, they can't
be added as modules. Adding them means **rebuilding the downstream kernel** from the `MMI-T1RM33.1-110-17-8-2` tag, along with every
vendor module (display, audio, camera, Wi-Fi techpacks). That still leaves a Linux 5.4 kernel without
`DRM_MSM`/freedreno, `linux-drm-syncobj` for msm, or upstream DPU.

## 2. Mainline / Linux Perpetua target

- **Base DT:** `kodiak.dtsi` → `sm7325.dtsi` → new `sm7325-motorola-berlna.dts`, structured after
  `sm7325-motorola-dubai-common.dtsi` (`12975c0f09c5`).
- **Main differences from dubai that need new DT work** (from downstream sources):
  - PMIC set: berlna has PM7325B (SID 3, WLED + LCDB + vibrator), PMR735A (SID 4), and 2× PM8008 (camera LDOs on I²C);
    dubai has PM7250B. Regulator tables must be re-derived from downstream `yupik-berlna-overlay.dtsi` and the Moto common DTS.
  - Panel: LCD NT36672E 1080×2460 @ up to 144 Hz (dubai is an OLED at 1080×2400). Needs a panel driver/mode with
    berlna's init sequence, plus WLED and LCDB (`qcom,lcdb-pm7325b`) support.
  - Touch: Novatek SPI (dubai: Goodix SPI). Perpetua has a [candidate SPI driver](phase-6-plan.md) requiring board validation.
  - Audio: WCD937x + Awinic AW882xx amp (dubai: different amp; not analyzed).
  - Board-specific GPIOs (touch reset 105 / IRQ 81 verified from downstream), reserved-memory map (must be
    copied from downstream, because a wrong carveout can cause a remoteproc crash or hang at boot).
- **Firmware** must be loaded from the device's own partitions or a local copy, never committed. It is signed
  per OEM, so the dubai firmware paths are naming references only.

## 3. Minimum config for a first diagnostic boot (Strategy C, stage 1)

Built into the kernel (`=y`), no modules required to reach a USB shell:
`ARCH_QCOM`, `PINCTRL_SC7280` (kodiak TLMM), `QCOM_GENI_SE`, `SERIAL_QCOM_GENI(_CONSOLE)`,
`SCSI_UFS_QCOM` + `PHY_QCOM_QMP_UFS` (optional for stage 1), `USB_DWC3_QCOM`, `PHY_QCOM_QUSB2/SNPS_FEMTO_V2`,
`USB_CONFIGFS_NCM`, `USB_CONFIGFS_ACM`, `QCOM_RPMH`, `QCOM_RPMHPD`, `QCOM_COMMAND_DB`, `CLK_SC7280_GCC`,
`INTERCONNECT_QCOM_SC7280`, `REGULATOR_QCOM_RPMH`, `FB_SIMPLE`/`DRM_SIMPLEDRM` (to reuse the bootloader
framebuffer), `PSTORE_RAM` (read logs after a crash), `DEVTMPFS`, `BLK_DEV_INITRD`, `FHANDLE`.

> Whether ABL leaves the display powered and a usable framebuffer at a fixed address is **unverified**.
> The address must be taken from downstream `cont_splash` / `framebuffer_mem` reserved-memory, not guessed.

## 4. Build approach (host)

`make ARCH=arm64 LLVM=1 defconfig mobile.config qcom.config <berlna.config>` → `Image.gz` + DTB, packaged as
a **header-v3** boot image plus `vendor_boot` carrying the DTB (see `boot-feasibility.md`). Requires `lld` and
`bc` on the host (not installed yet).
