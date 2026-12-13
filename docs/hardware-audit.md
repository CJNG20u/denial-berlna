# Hardware & Host Audit — Motorola Edge (2021) `berlna`

Collected on 2026-12-13 using **read-only** ADB as the unprivileged `shell` user (uid 2000).
Nothing was written to the device, and it wasn't rebooted.
Raw output is kept outside this repository. Serial numbers, IMEI, MAC addresses, the vbmeta digest, and
the Motorola build GUID are intentionally omitted.

Legend: **V** = verified on this unit (command shown) · **V-src** = verified from source code at a
pinned commit · **A** = assumption / inference · **X** = inaccessible without root.

---

## 1. Development host

| Item | Value | Status |
|---|---|---|
| OS | Omarchy (Arch Linux), kernel 7.2.x | V |
| CPU | AMD Ryzen 7 PRO 8840U, 16 threads, x86_64 | V |
| RAM | 29 GiB + 59 GiB swap | V |
| Free storage | ~389 GiB on `/home` | V |
| adb / fastboot | 1.0.41 / 37.0.0p1 (`android-tools 37.0.0.p1-1`) | V |
| git / gh | 2.56.0 / 2.102.1, authenticated as repo owner (scopes: repo, workflow) | V |
| clang / LLVM | 23.1.3, with an AArch64 backend (`clang -print-targets`) | V |
| gcc (host) | 16.2.1 | V |
| Present | make, bison, flex, python3, cpio, lz4, gzip, xz, pahole, openssl, perl, rsync, mkbootimg, qemu-aarch64-static | V |
| **Missing** | `lld` (ld.lld), `bc`, `dtc`, `aarch64-linux-gnu-gcc` | V |

**Needed before kernel builds (not installed, approval required):** `lld` and `bc` are required for an
`LLVM=1` arm64 kernel build. `dtc` is useful for standalone DT checks (the kernel ships its own `scripts/dtc`).
`aarch64-linux-gnu-gcc` is optional if building with `LLVM=1`.
Suggested: `sudo pacman -S lld bc dtc` (and optionally `aarch64-linux-gnu-gcc`).

**ADB connectivity:** one device in state `device`, `product:berlna_global model:motorola_edge__2021_ device:berlna`. **V**

---

## 2. Device identity

| Property | Value | Source | Status |
|---|---|---|---|
| Model | motorola edge (2021) | `ro.product.model` | V |
| Codename / board | berlna | `ro.product.device`, `ro.boot.hab.product` | V |
| Hardware SKU | **XT2141-2** | `ro.boot.hardware.sku` | V |
| Product name | berlna_global | `ro.product.name` | V |
| Carrier / channel | retus (US retail) | `ro.carrier` | V |
| HW revision | pvt2 (`0xC200`) | `ro.boot.revision`, `ro.vendor.hw.hwrev` | V |
| Radio region | NA | `ro.vendor.hw.radio` | V |
| RAM / storage (marketed) | 8 GB / 256 GB | `ro.vendor.hw.ram`, `ro.vendor.hw.storage` | V |
| MemTotal (kernel) | 7 559 800 kB | `/proc/meminfo` | V |
| Single SIM | dualsim=false | `ro.vendor.hw.dualsim` | V |
| NFC | ST (ST21NFC) | `ro.vendor.hw.nfc`, loaded `st21nfc` module | V |

## 3. Firmware & software

| Property | Value | Status |
|---|---|---|
| Android | 13 (SDK 33), first API level 30 (launched on Android 11) | V |
| Build | `T1RM33.1-110-17-8-2`, incremental `bc18e6-311a5`, user/release-keys | V |
| Fingerprint | `motorola/berlna_global/berlna:13/T1RM33.1-110-17-8-2/bc18e6-311a5:user/release-keys` | V |
| Security patch | 2024-05-01 (system and vendor) | V |
| Vendor (Treble) | VNDK 30, vendor fingerprint reports Android 11 | V |
| Bootloader | `MBM-3.0-berlna_global-f3f80e80a08-240529` | V |
| Baseband | `M7325_HI43_45.1293.01.106R BERLNA_PVT2_NA_CUST` | V |
| Kernel | `5.4.210-moto-00344-g2e01fa058580`, SMP PREEMPT, built 2023-11-04 | V |
| Kernel compiler | Android clang 11.0.2 (r383902b1), LTO + CFI + SCS | V (`/proc/config.gz`) |
| Matching kernel source tag | `MMI-T1RM33.1-110-17-8-2` in MotorolaMobilityLLC/kernel-msm (`42d38240ab5a…`) | V-src |

## 4. SoC, CPU, GPU

| Item | Value | Evidence | Status |
|---|---|---|---|
| SoC | Qualcomm SM7325, `soc_id` **475**, revision 1.0 | `ro.soc.model`, `/sys/devices/soc0/soc_id` | V |
| Qualcomm codenames | machine `YUPIK`, chip_name `SM_KODIAK`, family 0x76 | `/sys/devices/soc0/*` | V |
| Board platform | lahaina | `ro.board.platform` | V |
| CPU | 4× Cortex-A55 (0xd05) @ 1.8048 GHz + 4× Cortex-A78 (0xd41), max 2.4 GHz | `/proc/cpuinfo`, `cpuinfo_max_freq` | V |
| ISA features | fp asimd aes pmull sha1 sha2 crc32 atomics fphp asimdhp asimdrdm lrcpc dcpop asimddp | `/proc/cpuinfo` | V |
| GPU | **Adreno 642L** (`Adreno642Lv1`), max 550 MHz, OpenGL ES 3.2 | `/sys/class/kgsl/kgsl-3d0/gpu_model`, SurfaceFlinger | V |
| GPU driver (stock) | Downstream KGSL (`CONFIG_QCOM_KGSL=y`); `CONFIG_DRM_MSM` **not set** | kernel config | V |
| Platform type | `hw_platform=IDP` as reported by the SoC info driver | soc0 | V |

The 2.4 GHz prime-core maximum matches SM7325 (778G) rather than SM7325-AE (778G+, 2.5 GHz). **A**: the
upstream `sm7325.dtsi` (written for the 778G+ Nothing Phone 1) is expected to work, but OPP tables may need
checking.

## 5. Boot chain & partitions

| Item | Value | Status |
|---|---|---|
| A/B | Yes (`ro.build.ab_update=true`), active slot `_a` | V |
| Dynamic partitions | Yes (`ro.boot.dynamic_partitions=true`), single `super` | V |
| Virtual A/B | No `ro.virtual_ab.*` property present | V (absence) |
| Boot image header | **v3** (`BOARD_BOOT_HEADER_VERSION := 3`) | V-src (LineageOS sm7325-common) |
| Partitions present | `boot_a/b`, `vendor_boot_a/b`, `dtbo_a/b`, `vbmeta_a/b`, `vbmeta_system_a/b`. **No** `recovery`, **no** `init_boot` | V (`/dev/block/by-name`) |
| Recovery | recovery-as-boot (`BOARD_USES_RECOVERY_AS_BOOT := true`) | V-src |
| DTB location | in `vendor_boot` (header v3 + `BOARD_INCLUDE_DTB_IN_BOOTIMG`), plus a separate `dtbo` | V-src |
| DT selection | `ro.boot.dtb_idx=2`, `ro.boot.dtbo_idx=5` | V |
| Kernel page size | 4096; kernel base 0x0; ramdisk LZ4 | V-src |
| Partition sizes | boot 96 MiB, vendor_boot 96 MiB, dtbo 24 MiB, super 15 854 469 120 B | V-src (BoardConfig); exact on-device sizes **X** |
| Storage device | UFS at `1d84000.ufshc`, LUNs sda–sdf | V |
| AVB | v1.0, `device_state=unlocked`, verifiedbootstate **orange**, `flash.locked=0` | V |
| Encryption | FBE + metadata encryption (`dm-default-key`) | V |
| Filesystems | `/data` f2fs; system/vendor/product/metadata ext4 | V |
| Kernel cmdline | `/proc/cmdline` → Permission denied | **X** |
| Live DT | `/proc/device-tree/*` properties → Permission denied | **X** |

Full by-name list (83 entries) includes critical, non-A/B partitions that must never be touched:
`persist`, `prodpersist`, `modemst1`, `modemst2`, `fsg_a/b`, `fsc`, `utags`, `utagsBackup`, `hw`,
`cid`, `devinfo`, `frp`, `ddr`, `keymaster_*`, `storsec_*`, `uefivarstore`, `cpucp_*`, `xbl*`, `abl*`,
`tz*`, `hyp*`, `aop*`, `devcfg*`, `qupfw*`, `shrm*`. See `recovery-plan.md`.

## 6. Peripherals

| Component | Identification | Evidence | Status |
|---|---|---|---|
| Display | **Novatek NT36672E** LCD, 1080×2460, video mode, 144/120/90/60/50/48 Hz, ~398 dpi | `dumpsys display`; downstream `berlna-sde-display.dtsi` (`dsi_nt36672e_fhd_plus_144_video`) | V + V-src |
| Display controller | Qualcomm MDSS/SDE (`ae00000.qcom,mdss_mdp`), DSI0 (`ae94000`) | platform devices, `/sys/class/drm/card0-DSI-1` | V |
| Panel vendor string | downstream touch node: `panel-supplier = "tm"` (Tianma) | V-src; on-device `panelName` **X** |
| Backlight | PM7325B **WLED** (`c440000…pm7325b@3:qcom,wled@d800`) + **LCDB** for panel bias | platform devices + downstream DTS | V |
| Touchscreen | **Novatek TDDI over SPI** (QUP SE13, `novatek,NVT-ts-spi`, reset GPIO 105, IRQ GPIO 81); input name `NVTCapacitiveTouchScreen`; module `nova_0flash_mmi` | `getevent -p`; downstream DTS | V |
| Wi-Fi | **WCN6750** (`17a10040.qcom,wcn6750`, WPSS remoteproc `qcom,wpss@8a00000`); stock driver qca_cld3 (`qca_cld3_qca6750.ko`) | platform devices, LineageOS module alias | V |
| Bluetooth | WCN6750 (`soc:bt_wcn6750`) | platform devices | V |
| FM radio | `radio_i2c_rtc6226_qca` | loaded modules | V |
| Modem | Integrated Qualcomm modem (MPSS remoteproc, `smp2p-modem`), baseband above; data via IPA (`1e00000.qcom,ipa`) + rmnet. Marketing name "X53" is from SoC specs, not measured | platform devices, `/sys/class/net` | V (X53 name: A) |
| Audio codec | **WCD937x** (downstream machine DTS uses `wcd937x_codec`); Bolero LPASS macros (rx/tx/va/wsa) | downstream audio overlay; modules | V-src + V |
| Speaker amp | **Awinic AW882xx** smart PA, I²C 0x34 (exact part number **X**) | downstream DTS, module `aw882xx_k504` | V-src |
| Haptics | Awinic **AW8695** (module); PM7325B vibrator node also present | modules, platform devices | V |
| USB | DWC3 at `a600000.dwc3`, Type-C via **pmic_glink UCSI** and `altmode`; USB-C SBU mux **unknown** | platform devices | V |
| Storage | UFS (`1d84000.ufshc`), 256 GB; UFS version/vendor **X** (sysfs descriptors denied) | V / X |
| Battery | Li-ion, design/full charge 5 178 000 µAh, Vmax 4.48 V; model string "…MOTOROLA_BERLIN_5000MAH…" | `/sys/class/power_supply/*/uevent` | V |
| Charging | Via ADSP **pmic_glink** battery charger (`qcom,battery_charger`, `mmi,qti-glink-charger`), USB + **wireless** (`wireless` power supply) | power_supply, platform devices | V |
| PMICs | PMK8350 (SID0), PM7325 (SID1), PM8350C (SID2), PM7325B (SID3), PMR735A (SID4), 2× **PM8008** camera PMICs on I²C (`984000.i2c`) | platform devices | V |
| Thermal | 86 thermal zones exposed | `/sys/class/thermal` | V |
| Cameras | 5 logical camera IDs. Sensor modules: **Samsung S5KHM2** (108 MP, Qtech), **OmniVision OV32B40** (32 MP front, Qtech), **Samsung S5K4H7** (8 MP, Qtech), **OmniVision OV02B1B** (2 MP depth, Sunwin). 2 CCI buses, 4 sensors, 2 actuators | `/vendor/lib64/camera/com.qti.sensormodule.*`, `dumpsys media.camera` | V |
| Camera flash | PM8350C flash LED | platform devices | V |
| Sensors (via ADSP SSC) | TDK **ICM-4x6xx** accel/gyro, MEMSIC **MMC5603x** magnetometer, Sensortek **STK3A5x** light/proximity, TDK **ICP-101xx** pressure | `dumpsys sensorservice` | V |
| SAR / capsense | Semtech **SX937x** (5 channels) | module + input devices | V |
| Fingerprint | **Egis** (`ets_fps_mmi`, `uinput-egis`), side-mounted (power key) | modules, input | V |
| Keys | `qpnp_pon` (power), `gpio-keys` (volume) | `getevent -p` | V |
| Headset | 3.5 mm jack present (`Headset Jack`, `Button Jack` inputs) | `getevent -p` | V |
| Debug UART | DT exposes GENI UARTs; physical test pads **unknown** | — | A |

## 7. Root requirement analysis

Root (or a booted custom kernel) would be needed for: `/proc/cmdline`, live DT (`/proc/device-tree`),
`dmesg`, panel identity sysfs (`panelName`, `panelId`), I²C/SPI device names, `/vendor/firmware*`
listings, UFS descriptors, ALSA card details, and exact partition sizes.

**None of these block host-side kernel development.** Equivalent data exists in the downstream kernel
source at the exact matching tag and in the LineageOS device trees. Root is therefore **not required** for
the next phase. Obtaining a readable dump of firmware partitions (for redistribution-free, local-only
firmware loading) will eventually need either root or reading the stock firmware package. See `recovery-plan.md`.

## 8. Reproduction (read-only commands)

```sh
adb devices -l                                     # redact the serial before sharing
adb shell getprop                                  # keep raw output private; grep the keys above
adb shell uname -a
adb shell cat /proc/cpuinfo /proc/meminfo
adb exec-out cat /proc/config.gz | zcat > kconfig  # world-readable on this build
adb shell ls -l /dev/block/by-name/
adb shell 'for f in family machine soc_id revision chip_name; do echo $f=$(cat /sys/devices/soc0/$f); done'
adb shell cat /sys/class/kgsl/kgsl-3d0/gpu_model
adb shell 'getevent -p' | grep -E 'add device|name:'
adb shell cat /proc/modules
adb shell 'ls /sys/bus/platform/devices'
adb shell 'cat /sys/class/power_supply/*/uevent'
adb shell dumpsys display | grep DisplayDeviceInfo
adb shell dumpsys sensorservice
adb shell 'ls /vendor/lib64/camera | grep sensormodule'
```

> Warning: `/sys/devices/soc0/serial_number` and `getprop` contain unique identifiers. Never paste their raw output.
