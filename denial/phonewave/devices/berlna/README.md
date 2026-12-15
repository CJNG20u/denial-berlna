# Motorola edge 2021 (berlna)

Proposed by [denial-berlna](https://github.com/CJNG20u/denial-berlna); not yet
upstream in Phonewave. Every file here is host-validated only. Nothing has
run on the phone.

| Part | State |
|---|---|
| Kernel | linux-perpetua `perpetua/v7.3` with the denial-berlna DTS and patches; the Perpetua-format device is `kernel/perpetua-device/` there |
| Boot chain | The bootloader takes a version 3 boot image with `vendor_boot` and has no `init_boot`. Perpetua's `devices/boot` has no version 3 writer, so there is no `boot/build-boot.sh` yet |
| Display | MSM DPU/DSI with the Tianma panel driver from denial-berlna 6D (not in Perpetua) |
| GPU | Adreno 642L (chip 0x06030500, Mesa's A635 family). The zap firmware comes from the stock modem partition (`boot/tail/stock-firmware.conf`). The kernel needs `msm.separate_gpu_kms=1`: `deniald --device` is the display card and `--render-device` the GPU's render node |
| Touch | Novatek NT36675 (denial-berlna 6E/6E.1) |
| Storage | Not enabled. Installing to `userdata` erases Android's data and needs the owner's approval after recovery readiness |
| Wi-Fi, Bluetooth, audio, modem, sensors, camera, charging | Not started. See the denial-berlna hardware roadmap |

`rootfs/usr/share/berlna/outputs.conf` uses scale 2.75 for about 395 ppi. That
value is an **Assumption** until the panel's size is measured on the device.
