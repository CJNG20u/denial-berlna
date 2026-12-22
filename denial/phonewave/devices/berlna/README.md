# Motorola edge 2021 (berlna)

Proposed by [denial-berlna](https://github.com/CJNG20u/denial-berlna); not yet
upstream in Phonewave. Every file here is host-validated only. Nothing has
run on the phone.

| Part | State |
|---|---|
| Kernel | linux-perpetua `perpetua/v7.3` with the denial-berlna DTS and patches; the Perpetua-format device is `kernel/perpetua-device/` there |
| Boot chain | The bootloader takes a version 3 boot image with `vendor_boot` and has no `init_boot`. Perpetua's `devices/boot` has no version 3 writer; the reviewed U-Boot chainloader carries the Phonewave early userspace and boot tail (`scripts/host/phonewave-berlna-boot.sh`, host-only) |
| Display | MSM DPU/DSI with the Tianma panel driver from denial-berlna 6D (not in Perpetua) |
| GPU | Adreno 642L (chip 0x06030500, Mesa's A635 family). The zap firmware comes from the stock modem partition in the upstream device descriptor (`boot/tail/stock-firmware.conf`); the private adapted tail carries the device's own firmware directly. The kernel needs `msm.separate_gpu_kms=1`: `deniald --device` is the display card and `--render-device` the GPU's render node |
| Touch | Novatek NT36675 (denial-berlna 6E/6E.1) |
| Storage | Not enabled. Installing to `userdata` erases Android's data and needs the owner's approval after recovery readiness |
| Wi-Fi, Bluetooth, audio, modem, sensors, camera, charging | Not started. See the denial-berlna hardware roadmap |

`rootfs/usr/share/berlna/outputs.conf` uses scale 2 (200%, the owner's choice; 395 ppi). That
value is an **Assumption** until the panel's size is measured on the device.
`boot/tail/denial/outputs.conf` is the same panel selection for Phonewave's boot
tail.

## Host-only adapted Phonewave boot image

`scripts/host/phonewave-berlna-boot.sh` builds the private, unapproved candidate
under `$OUT_DIR/phonewave-berlna/UNSAFE-adapted-boot/`. It reuses the reviewed r6
kernel Image, payload DTB and U-Boot chainloader; takes the published Phonewave
early userspace from `init_boot.img`; adds the private device firmware both to
that ramdisk (for the unchanged kernel's probe-time requests) and to the official
`image/boot-tail` erofs filesystem; and appends the erofs tail after the version
3 wrapper's ramdisk. The packaged tail deliberately omits `stock-firmware.conf`:
its modem `image/` bind would hide the private ADSP files in the same target
directory. `stock-firmware.conf` remains here for the stock-partition layout.
The adapted ramdisk also carries `tools/phonewave/phonewave-watch` and the
reviewed `tools/boot-watch` helpers behind one added init hook line, keeping
the Phase 9 thermal markers, kernel watch and `/sbin/poweroff` emergency wrapper
functional with the official Phonewave early userspace; see
[`reports/phonewave-berlna-readiness-review.md`](../../../../reports/phonewave-berlna-readiness-review.md).

The script performs no device operation, signing, flashing or boot authorization.
A physical RAM-only boot still requires independent review and fresh written
owner approval for one exact artifact and operation.
