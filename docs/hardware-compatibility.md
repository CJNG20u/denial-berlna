# Hardware Compatibility Matrix (mainline / Linux Perpetua target)

Status is about **this target (berlna on mainline)**, not about the SoC in general. Nothing has been booted, so
no component is "Verified supported **on berlna**". The highest status used is *Potentially supported*,
meaning a mainline driver exists **and** a same-SoC device uses it.

Classes: **VS** verified supported · **PS** potentially supported · **RD** requires development ·
**U** unsupported · **?** unknown.

| Component | berlna hardware (evidence: hardware-audit.md) | Mainline status / evidence | Class |
|---|---|---|---|
| CPU | 4×A78 + 4×A55, SM7325 | `kodiak.dtsi`/`sm7325.dtsi`, CPUfreq via EPSS. Used by Nothing Phone 1 and Edge 30 | PS |
| RAM | 8 GB LPDDR | Memory node and reserved-memory must match berlna's downstream map | RD (DT data only) |
| GPU | Adreno 642L | `a6xx_catalog.c` chip `0x06030500` (SC7280 class); dubai enables `&gpu`. Needs **Moto-signed zap shader** from device firmware | PS |
| Display | NT36672E LCD 1080×2460 @144 Hz, DSI0, video mode | DPU 7.2 + DSI: PS. Panel: mainline `panel-novatek-nt36672e` supports only a 1080×2408 mode → new panel variant/init sequence needed. `simple-framebuffer` usable as interim **if ABL leaves the display on (unverified)** | RD |
| Backlight | PM7325B WLED + LCDB bias | `qcom-wled` lacks a `pm7325b` compatible. LCDB has no mainline driver found | RD |
| Touchscreen | Novatek TDDI, SPI (QUP SE13) | Mainline `novatek-nvt-ts` is I²C only (NT11205/NT36672A) | RD |
| USB | DWC3 `a600000`, Type-C via pmic_glink UCSI | `dwc3-qcom`, `ucsi_glink`. Dubai uses `qcom,sm7325-pmic-glink` | PS |
| Internal storage | UFS `1d84000` | `ufs-qcom` + kodiak UFS PHY; enabled on dubai | PS |
| Wi-Fi | WCN6750 (WPSS) | `ath11k_ahb` WCN6750 + `remoteproc_wpss`; dubai/spacewar enable it. Needs board data/calibration from device | PS |
| Bluetooth | WCN6750 | `hci_qca` `qcom,wcn6750-bt`; enabled on dubai | PS |
| Audio | WCD937x + LPASS macros + AW882xx amp | WCD937x driver exists. Kodiak audio (AudioReach/q6) is used on FP5/RB3Gen2. Awinic part not identified; machine driver/topology needed | RD |
| Battery | 5000 mAh class Li-ion, fuel gauge in ADSP | `qcom_battmgr` over pmic_glink | PS |
| Charging (wired) | ADSP pmic_glink | `qcom_battmgr`. Moto `mmi` charger extensions not upstream | PS |
| Charging (wireless) | `wireless` power supply present | No evidence of mainline support | ? |
| Thermal | 86 zones; tsens, PMIC temp alarms | `tsens`, `qcom-spmi-temp-alarm`. Board thermal zones need DT | RD |
| Suspend/resume | — | SC7280-family s2idle works on Chromebooks/FP5. Not verified on Moto ABL/TZ | ? |
| Cellular data | MPSS + IPA | `qcom_q6v5_pas` mpss, `ipa` (`yupik_ipa_fws`), rmnet, ModemManager/QRTR. Works on FP5 (same family). Needs signed modem firmware from device | PS |
| Voice calls | MPSS + audio routing | Requires q6voice/AudioReach call path plus working audio. Not on any listed SM7325 phone | RD |
| SMS | MPSS (QMI) | Follows cellular data via ModemManager | PS (depends on modem) |
| Cameras | S5KHM2, OV32B40, S5K4H7, OV02B1B via CAMSS/CCI; 2× PM8008 | CAMSS for SC7280 exists. No mainline drivers for these sensors identified; libcamera support absent | RD / U (short term) |
| Sensors | ICM-4x6xx, MMC5603x, STK3A5x, ICP-101xx behind ADSP **SSC** | Requires SSC/`libssc`-style userspace (hexagonrpcd + iio-sensor-proxy); used on some SDM845/SM8x50 ports. Not verified on SM7325 | RD |
| Fingerprint | Egis, SPI | No mainline/libfprint driver identified | U |
| NFC | ST21NFC | `st-nci` I²C driver exists upstream | PS |
| Haptics | AW8695 (I²C) / PM7325B vibrator | No mainline AW8695 driver identified. `qcom,pm8xxx-vib`-style variant unverified | RD |
| GPS | Modem GNSS | QMI location via modem (gnss-share / ModemManager). Not verified on SM7325 | ? |
| SAR sensor | SX937x | `sx9324`/`sx9360` exist. SX937x not identified | ? |

## Notes

- "PS" components still need correct regulators, pinctrl, reserved-memory, and the device's own signed
  firmware. Different OEM signing means dubai firmware can't be used.
- No numeric success estimates are given, by design.
