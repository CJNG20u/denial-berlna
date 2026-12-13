# Upstream Research

All SHAs were captured on 2026-12-13 with `gh api` / `git ls-remote`. Re-verify them before relying on them.

## 1. Denial ecosystem ("DenialOS" / Denial Mobile)

There is **no distribution named "DenialOS"**. The project is **Denial**, from the `denialwm` GitHub
organization: a Flutter-native Wayland compositor/shell (Rust + Smithay). **Denial Mobile** is its
touch-first phone shell, shipped as a ready-to-flash Arch Linux ARM image.

| Repo | Default branch | Head SHA / note | Role |
|---|---|---|---|
| [denialwm/denial](https://github.com/denialwm/denial) | main | pushed 2026-12-12 | Compositor/shell, GPL-3.0-or-later (per site), "public beta", x86-64 + ARM64 |
| [denialwm/linux-perpetua](https://github.com/denialwm/linux-perpetua) | `perpetua/v7.3` | `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8` (2026-12-12), Linux **7.3.7** | Shared mainline-tracking kernel for all Denial phones ("Linux Perpetua") |
| [denialwm/droidloom](https://github.com/denialwm/droidloom) | main | pushed 2026-12-12 | Android-app layer (AOSP 17 userspace in namespaces + private binderfs) |
| [denialwm/phonewave](https://github.com/denialwm/phonewave) | main | pushed 2026-12-12 | Device services (modem/kernel ↔ apps) |
| [denialwm/denial-apps](https://github.com/denialwm/denial-apps) | main | — | Mobile/desktop apps |
| [denialwm/teto](https://github.com/denialwm/teto) | droidloom | — | ARM64→x86_64 translation (not relevant on ARM64) |

GitHub reports no SPDX license for several repos (`licenseInfo: null`). Verify each repo's LICENSE file
before reusing code. Linux Perpetua is a kernel fork, so it is GPL-2.0 (top-level Makefile SPDX header).

Sources: <https://denialwm.org/mobile/>, <https://denialwm.org/droidloom/>,
<https://manual.denialwm.org/docs/install-on-a-phone/>, Phoronix coverage
<https://www.phoronix.com/news/Denial-WM-Compositor>.

**Supported devices (denialwm.org/mobile, 2026-12-13):** RedMagic 11 Pro, OnePlus 12R, Motorola Edge 70,
OnePlus Nord CE 2 5G, Redmi Note 11 Pro+ 5G, Xiaomi 17, Motorola Edge 40 Pro, Nothing Phone (2), Pixel 6,
Pixel 5a, plus four tablets. **No SM7325 device and no berlna.** The port request template states:
"Devices need published kernel source and an unlockable bootloader" and recommends "Snapdragon 7 Gen 1 or
newer". The maintainer brings up ports on hardware they hold.

## 2. Mainline Linux (torvalds/linux)

`master` at `e1a93c1918306748a44cba93fdb3acc0cbfc2c68` (2026-12-13).

| File | Latest commit touching it | Notes |
|---|---|---|
| `arch/arm64/boot/dts/qcom/kodiak.dtsi` | `0848803d3508` (2026-10-15) | SC7280 base, renamed to *kodiak* in `dd6edcd7d3e4` (2025-10-30) |
| `arch/arm64/boot/dts/qcom/sm7325.dtsi` | `dd6edcd7d3e4` | 17-line wrapper over kodiak |
| `sm7325-nothing-spacewar.dts` | `5be53952fda8` (2026-08-02) | Nothing Phone (1). Series by Danila Tikhonov, applied Oct 2024 |
| `sm7325-motorola-dubai*.dts[i]` | `12975c0f09c5` (2026-05-06) | **Motorola Edge 30**, by Val Packett. Closest sibling to berlna |
| `sm7325-xiaomi-taoyao.dts`, `sm7325-xiaomi-lisa.dts` | — | Other SM7325 phones |
| `drivers/gpu/drm/msm/adreno/a6xx_catalog.c` | — | chip id `0x06030500` (SC7280-class Adreno; uses `a660_sqe.fw`, `a660_gmu.bin`) |
| `drivers/gpu/drm/msm/disp/dpu1/catalog/dpu_7_2_sc7280.h` | — | DPU for SM7325 display |
| `drivers/gpu/drm/panel/panel-novatek-nt36672e.c` | — | NT36672E panel driver, but its only mode is **1080×2408** (different panel/init sequence) |
| `drivers/input/touchscreen/novatek-nvt-ts.c` | `4dd10fbbeb9c` | **I²C only**, NT11205 + NT36672A. berlna touch is **SPI** → not usable as-is |
| `drivers/video/backlight/qcom-wled.c` | `2ffcac916578` | WLED4/5 (pm8150l, pm6150l…). **No `pm7325b` compatible**; WLED5 compatibility is likely but **unverified** |
| `sound/soc/codecs/wcd937x.c` | — | WCD937x codec present in mainline |
| `sound/soc/codecs/aw88261.c`, `aw88399.c`, `aw88081.c` | — | Awinic amps; mapping to berlna's "aw882xx" part **unknown** |

### Motorola Edge 30 (dubai) as template, verified contents

From `sm7325-motorola-dubai-common.dtsi`:

- PMICs: pm7325, **pm7250b** (charger, SID 8/9), pm8350c, pmk8350. berlna has **pm7325b + pmr735a + 2× pm8008** instead, so the PMIC includes differ.
- `pmic-glink` with a USB-C connector, FSA4480 SBU mux on i2c4, DWC3 USB (HS PHY).
- WCN6750 PMU + `qcom,wcn6750-bt`, `remoteproc_wpss` → **same Wi-Fi/BT combo as berlna**.
- remoteprocs adsp/cdsp/mpss/wpss with firmware at `qcom/sm7325/motorola/dubai/*.mbn`.
- GPU enabled with `a660_zap.mbn`; IPA with `yupik_ipa_fws.mbn`; venus `vpu20_1v.mbn`.
- Display: **`simple-framebuffer` only** (1080×2400). No DSI panel driver yet.
- Touch: Goodix GT9916 on SPI13. berlna also uses **SPI13** for touch, but with a Novatek chip.
- UFS, ramoops, gpio-keys.
- **No `qcom,msm-id` / `qcom,board-id`** properties in the dubai DTS. How Motorola's ABL selects a DTB for
  mainline boots is an **open question** (see `boot-feasibility.md`).

postmarketOS wiki has a page for this device:
<https://wiki.postmarketos.org/wiki/Motorola_Edge_30_(motorola-dubai)>. It notes mainline is usable and an
`sc7280-mainline` kernel fork exists. The pmaports deviceinfo **was not retrievable** in this session.

## 3. Linux Perpetua vs mainline

Perpetua `perpetua/v7.3` contains the same SM7325 DTS set as mainline (`sm7325-motorola-dubai*`,
`sm7325-nothing-spacewar`, `sm7325-xiaomi-taoyao`; `lisa` was not listed) plus mobile config fragments:
`arch/arm64/configs/{mobile,qcom,sm7225,sm7250,sm8550,...}.config`. There is **no `sm7325.config`** and
no berlna DTS. `mobile.config` enables `ANDROID_BINDER_IPC`, `ANDROID_BINDERFS`, `USER_NS`, `NTSYNC`,
`USB_CONFIGFS`. `qcom.config` enables `ARCH_QCOM`, `QCOM_PMIC_GLINK`, `UCSI_PMIC_GLINK`, `SCSI_UFS_QCOM`,
`I2C_QCOM_GENI`, and more.

## 4. Motorola official downstream kernel

- [MotorolaMobilityLLC/kernel-msm](https://github.com/MotorolaMobilityLLC/kernel-msm), tag
  **`MMI-T1RM33.1-110-17-8-2`** → `42d38240ab5a91ad4bca47fe344aad2148ac7f0a`. This is the **exact running build** and the
  authoritative reference for panel init sequences, GPIOs, regulators, and the touch protocol. GPL-2.0.
  It is published by Motorola, so the source obligation is met, but vendor DT and techpack repos may be split. **A**: the companion
  display/audio/camera techpacks are in separate MotorolaMobilityLLC repos (not yet enumerated).

## 5. LineageOS

| Repo | Branch | Head |
|---|---|---|
| [android_kernel_motorola_sm7325](https://github.com/LineageOS/android_kernel_motorola_sm7325) | lineage-24.0 | `78ec2cb07da62f0828ee33b28d98ed8a7d40d43c`, Linux **5.4.302** |
| [android_device_motorola_berlna](https://github.com/LineageOS/android_device_motorola_berlna) | lineage-24.0 | `88e9c7a895e47e40700008c9f9a27530516d38fe` |
| [android_device_motorola_sm7325-common](https://github.com/LineageOS/android_device_motorola_sm7325-common) | lineage-24.0 | — |

Downstream DTS (reference only) at `arch/arm64/boot/dts/vendor/qcom/`:
`berlna-sde-display.dtsi` (includes `berlin-sde-display.dtsi`; panel `dsi_nt36672e_fhd_plus_144_video`, WLED
via pm7325b, LCDB), `yupik-berlna-touchscreen.dtsi` (Novatek SPI on QUP SE13), `yupik-berlna-audio-overlay.dtsi`
(wcd937x + aw882xx @0x34), `yupik-berlna-charger-overlay.dtsi`, `yupik-berlna-sensor-overlay.dtsi`,
`camera/yupik-camera-sensor-mot-berlna-overlay.dtsi`, `yupik-berlna-evb-overlay.dts`
(`qcom,msm-id = <475 0x10000>`, `qcom,board-id = <0x41 0x9100>`).

berlna is officially supported by LineageOS (wiki: <https://wiki.lineageos.org/devices/berlna/>). That makes the
Android side a well-maintained reference, and LineageOS is a recovery option.

## 6. Existing native Linux ports for berlna

**None found.** Checked: torvalds/linux and linux-perpetua DTS directories (no berlna/berlin), Denial device
list, GitHub repo search "berlna" (only Android trees, TWRP, and this repo), and a web search for postmarketOS
berlna (no device page found). **A**: an unlisted pmaports MR may exist. Search pmaports directly before starting.

## 7. Other SM7325 / SC7280-class devices with mainline support

Nothing Phone (1), Motorola Edge 30, Xiaomi 12 Lite (taoyao), Xiaomi Civi (lisa); QCM6490 phones
(Fairphone 5, SHIFT otter); QCS6490 boards (RB3 Gen2, Radxa Dragon Q6A, RubikPi 3); SC7280 Chromebooks
(herobrine family). The Fairphone 5 in particular has a mature mainline audio/modem/GPU stack on the same SoC family.
