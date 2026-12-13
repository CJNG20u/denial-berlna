# berlna stage-1 DTS: hardware value cross-check

Downstream = LineageOS `android_kernel_motorola_sm7325` @ `78ec2cb07da6`, `arch/arm64/boot/dts/vendor/qcom/`
(Motorola's yupik DTS as shipped for berlna; ABL selects base `yupik-moto-base.dtb` (dtb_idx 2) plus a berlna overlay).
Mainline = `kodiak.dtsi` / `sm7325-motorola-dubai-common.dtsi` in linux-perpetua @ `0c4e7e76fc3d`.

| Item | berlna DTS value | Downstream evidence | Mainline/dubai | Status |
|---|---|---|---|---|
| msm-id | vendor_boot packaging copy only (not used by the chainload): `<475 0x10000>` | `yupik.dtsi:31` (`<475 0x10000>, <515 0x10000>`); device `soc_id=475` | dubai: none | Verified value; ABL acceptance **unverified** |
| board-id | vendor_boot packaging copy only (not used by the chainload): `<0 0>` | `yupik-moto-base.dts:18`; **stock firmware: base DTB `<0 0>`, berlna DTBO `<0x41 0x9100>` (entry 4 in the package, 5 in installed slot A, 14 in slot B: the index is build-specific; content identical)** | dubai: none | Verified value; ABL acceptance **unverified** |
| Splash FB | `0xe1000000`, 1080×2460 | `cont_splash_region` `yupik.dtsi:510`; 1080×2460 from `dumpsys display` | dubai: same address, 1080×2400 | Address **verified from firmware** (uefiplat.cfg "Display Reserved" 0xE1000000+0x2400000; stock `splash_region`), 1080×2460 **verified** (stock panel `mipi_mot_vid_tianma_1080p_dsc_678`, XBL panel table); **pixel format/stride still assumed** a8r8g8b8 → node **disabled** |
| ramoops | `0xae000000`/`0xc0000` | `yupik-moto-extra-overlay.dtsi:28-35` | dubai: identical | Verified (2 sources) |
| MMI debug | `0xadf90000`/`0x70000` | wdog_cpuctx `0xadf90000+0x2e000`, mmi_annotate `0xadfcf800+0x800`, tzlog `0xadfd0000+0x30000` | — | Verified (merged span) |
| cdsp secure heap | `0x81800000`/`0x1e00000` no-map | `yupik.dtsi` | absent in kodiak | Verified, added |
| CVP | `0x86200000`/`0x500000` | `pil_cvp_mem` | absent | Verified, added |
| Camera | `0x8ad00000`/`0x500000` | `pil_camera_mem` | absent | Verified, added |
| IPA FW + GPU zap | inherited | `pil_ipa_fw_mem` `0x8b700000`/`0x10000`, `pil_gpu_micro_code_mem` `0x8b71a000`/`0x2000` | kodiak: identical | Verified (2 sources) |
| IPA GSI | `0x8b710000`/`0xa000` | `pil_ipa_gsi_mem` | absent | Verified, added |
| XBL UEFI log | `0x80880000`/`0x14000` (override) | `reserved_xbl_uefi` | kodiak `0x80884000`/`0x10000` | Verified, widened to downstream |
| removed | `0xc0000000`/`0x5100000` | `removed_mem` | dubai: identical | Verified (2 sources) |
| hyp/xbl/aop/cmd_db/smem/cpucp/wlan/adsp/cdsp/video/mpss/wpss | inherited | same base/size in downstream | kodiak | Verified equal or kodiak superset |
| rmtfs | **disabled** | downstream allocates dynamically (`qcom,rmtfs_sharedmem`) | kodiak fixed `0x9c900000` | Deliberate: avoid SCM assign with no modem |
| L2B (USB 3.1 V) | 3.072 V fixed | range 2.700–3.544, init 3.072 (`yupik-regulators.dtsi:92-98`) | — | Verified |
| L1C (USB 1.8 V) | 1.800 V fixed | range 1.800–1.980, init 1.800 (`:552-558`) | — | Verified |
| L10C (USB core) | 0.880 V fixed | range 0.720–1.050, init 0.880 (`:747-749`); HS PHY `qcom,vdd-voltage-level = <0 880000 880000>` (`yupik-usb.dtsi:99`) | — | Verified |
| HS PHY supplies | vdda-pll=L10C, vdda18=L1C, vdda33=L2B | `yupik-usb.dtsi:96-98` | dubai uses equivalent labels | Verified |
| USB mode | HS only, SS/DP PHY disabled | `yupik-berlin-common-overlay.dtsi:30-47` | dubai: same | Verified (2 sources) |
| Vol up | `pm7325_gpios 6`, active-low, pull-up | `yupik-moto-common-overlay-base.dtsi:29-37`, `yupik-pmic-overlay.dtsi:11-14` | dubai: identical | Verified (2 sources) |
| Power / Vol down | PON KPDPWR / RESIN | downstream `pmk8350.dtsi` pon_hlos | dubai: same | Verified |
| CPU OPPs | from EPSS cpufreq-hw LUT | firmware-programmed (no DT table) | kodiak | Inherited; max 2.4 GHz per device sysfs |
| Interrupts, clocks, GDSCs, interconnects | inherited | SoC-level | kodiak | Inherited from SoC DTSI |

## Deliberately disabled (unresolved values)

UFS (`reset-gpios`, vcc/vccq ranges known, but **no storage access in stage 1**), DSI panel + WLED/LCDB,
GPU (needs device zap shader), all remoteprocs, Wi-Fi/BT, audio, touch (SPI13), charger/pmic_glink, PM8008
camera PMICs, PM7325B (no mainline dtsi), PMR735A and PM8350C regulators other than L1C/L10C, NFC, haptics.

## Not verified at all

- Whether ABL keeps the panel lit and the splash buffer at `0xe1000000` after handing over to a non-Android kernel.
- Production board-id seen by ABL, and the DTBO overlay behaviour with a mainline base DTB.

## Phase 3 additions

| Item | Value in our DTB | Downstream source | Status |
|---|---|---|---|
| QFPROM `efuse@784000` | disabled | n/a (mainline node; GPU speed-bin only) | Disabled: fuse write path |
| `/reboot-mode` (PMK8350 SDAM) | disabled | Moto `pmk8350_sdam_2` `extra_restart_reason@a0` (`yupik-moto-extra-overlay.dtsi`) | Disabled: persistent boot-mode byte, encodings unverified |
| APSS watchdog `watchdog@17c10000` | `reserved` (from kodiak) | downstream `qcom,msm-watchdog` driven by the Android kernel | Linux doesn't drive it |
| Fixed carveouts | 25 enabled regions | 26 downstream carveouts | All covered (`tests/check-reserved-memory.py`) |

## Phase 3.5: checked against stock firmware `T1RMS33.1-110-17-8`

Source: vendor_boot Yupik DTB + `dtbo.img` entry 4 (`qcom,yupik-Berlna`; byte-identical to installed slot A's entry 5, Phase 3.6),
analysed with `scripts/analyze-firmware.sh`. One build older than the phone.

| Item | Stock firmware | Ours | Status |
|---|---|---|---|
| Fixed carveouts | 26 | table of 26 (+ 1 mainline extra) | **Identical**, all covered |
| USB PHY rails | L10C 0.88 V, L1C 1.8 V, L2B 3.072 V (init) | same, pinned | **Match** |
| Volume keys / power | PM7325 GPIO6 active-low; PON KPDPWR/RESIN | same | **Match** |
| LPASS audio clock controller | absent (ADSP-owned) | was enabled from kodiak | **Disabled** in Phase 3.5 |
| UFS reset | TLMM 175 active-low; VCC L7B 2.4–3.544 V, VCCQ L9B 1.2–1.304 V | UFS disabled | Verified for a later stage |
| Touchscreen | Novatek `NVT-ts-spi` @ `spi@a94000`, IRQ 81, reset 105, 9.6 MHz | — | Recorded |
| GPU | Adreno 642L, chipid 0x06030500 | disabled | Recorded |
| Panel | NT36672E Tianma 6.78", 1080×2460, video mode, DSC, 24 bpp | — | Recorded |

