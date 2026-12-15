# Hardware Compatibility Matrix (mainline / Linux Perpetua target)

**Verified** entries cover only observations in the [5H physical report](../reports/phase-5h-physical-boot.md).
See the [Phase 6 comparison](phase-6-plan.md) for source revisions and open dependencies.
Other capabilities remain assumptions until tested on berlna.

Classes: **VS** verified supported · **PS** potentially supported · **RD** requires development ·
**U** unsupported · **?** unknown.

| Component | berlna hardware (evidence: hardware-audit.md) | Mainline status / evidence | Class |
|---|---|---|---|
| CPU | 4×A78 + 4×A55, SM7325 | `kodiak.dtsi`/`sm7325.dtsi`, CPUfreq and PSCI idle registered, CPUs 0–7 online | VS |
| RAM | 8 GB LPDDR | 7,458,660 kB MemTotal | VS |
| GPU | Adreno 642L | `a6xx_catalog.c` chip `0x06030500` (SC7280 class); dubai enables `&gpu`. Needs **Moto-signed zap shader** from device firmware | PS |
| Console | Firmware framebuffer | simpledrm and fbcon active | VS |
| Display | NT36672E LCD 1080×2460 @144 Hz, DSI0, video mode | Native DPU 7.2 and DSI untested. Panel: mainline `panel-novatek-nt36672e` supports only a 1080×2408 mode → new panel variant/init sequence needed. | RD |
| Backlight | PM7325B WLED + LCDB bias | `qcom-wled` lacks a `pm7325b` compatible. LCDB has no mainline driver found | RD |
| Touchscreen | Novatek TDDI, SPI (QUP SE13) | Perpetua NT36536 SPI candidate includes NT36675 tables. Board match unverified | RD |
| USB ACM | DWC3 gadget | Interactive shell on ttyGS0 | VS |
| USB role switching | DWC3 `a600000`, Type-C via pmic_glink UCSI | `dwc3-qcom`, `ucsi_glink`. Dubai uses `qcom,sm7325-pmic-glink` | PS |
| Internal storage | UFS `1d84000` | `ufs-qcom` + kodiak UFS PHY; enabled on dubai, intentionally disabled on berlna | PS |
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
