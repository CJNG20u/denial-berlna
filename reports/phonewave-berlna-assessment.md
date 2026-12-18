# Phonewave compatibility assessment for berlna

**Scope:** host-only assessment of official Denial Phonewave at commit
`3567e4bcae33fe2800d54d5134149ae4e415e43b` and the current
manual `install-on-a-phone`; no device operation, boot or write. The
custom UFS installer at `21f25ef` remains preserved as fallback.

## Official Phonewave installation

- `denial-mobile-2026.12.06.zip` (2,383,250,847 bytes, SHA-256
  `1df32991690296a087b768eefa43de86d39f7f921c34ef14196f2928a92c6666`)
  contains one universal `userdata.img`, shared `init_boot.img`,
  `flash.sh` and `SHA256SUMS`.
- The builder creates a content-sized ext4 filesystem with
  `mkfs.ext4 -i 8192` then `img2simg`; `fstab` carries
  `x-systemd.growfs`, so the installed system grows to the whole
  userdata partition on first boot. The sparse image is much smaller
  and faster to flash than writing 237 GB of logical zeros.
- `image/init-boot` + `image/initramfs/init` provide common early
  userspace, rescue, SSH and a userspace fastboot (`image/fastboot/fastboot.c`).
  It discovers the first ext4 partition with
  `/usr/lib/phonewave-system/root` (`denial` then `userdata`), and
  enters rescue on volume key, `/etc/phone-rescue`, missing modules or
  missing required stock firmware.
- The rescue fastboot serves FunctionFS, advertises
  `getvar denial-install`, and writes only `denial`/`userdata` and the
  booted slot's `boot`/`init_boot` with raw or Android sparse chunks.
- Each device supplies its own boot image with kernel, early userspace
  ramdisk and a board tail (`image/boot-tail`: kernel modules,
  firmware, `phone.conf`, stock-firmware bindings, kernel units).
  No `berlna` device directory exists yet; `roadstr` and `rtwo` are the
  Motorola examples.

## Compatibility with the working berlna stack

- **Chainloader/DTB:** Phonewave's normal boot image cannot replace our
  chainloader on berlna because Motorola ABL supplies the stock
  `vendor_boot` DTB rather than our custom `motorola,berlna` SM7325 DTB.
  Reuse the validated U-Boot + FIT wrapper: keep our working kernel
  Image and DTB, and replace the FIT ramdisk with Phonewave early
  userspace. The kernel supports gzip/LZ4/ZSTD ramdisks; the DTB's first
  compatible is `motorola,berlna`, matching Phonewave's codename logic.
- **Boot tail:** The universal image intentionally has no vendor
  firmware and real `/usr/lib/modules`. Phonewave's early userspace
  mounts an erofs tail after the boot image's ramdisk and expects board
  modules/firmware/`phone.conf`. Our kernel has the required display,
  touch, GPU, TSENS and UFS drivers built in (only the test
  `ufshcd-pci.ko` is loadable), so the adaptation is mainly packing our
  verified private berlna firmware and tail config, plus appending the
  erofs tail after the chainloader ramdisk/FIT where `tail_offset` can
  find it (or extending the early userspace tail lookup).
- **Device metadata/services:** Add `devices/berlna/device.toml` and
  board `boot/tail` (firmware + `phone.conf`/stock-firmware mapping).
  Hardware support already proven in our kernel remains; any missing
  Phonewave service is incremental and not a kernel rebuild.
- **Partitions:** Early userspace locates partitions by `PARTNAME`
  through sysfs (`userdata`), avoiding fixed disk letters. The universal
  image fits the 237,371,371,520-byte userdata partition and grows on
  first boot.

## Can Motorola fastboot eliminate the custom UFS installer?

- **For the installation write, likely yes.** The unlocked Motorola
  bootloader already exposes standard fastboot and R3c verified
  `partition-size:userdata = 237371371520` and `boot_a =
  100663296`. A bootloader command `fastboot flash userdata
  userdata.img` targets only the GPT `userdata` partition and does not
  use our Linux UFS filter, arming ioctl, thermal witness or userspace
  installer. `fastboot flash boot boot.img` similarly writes only the
  active boot slot. This would eliminate the custom UFS installer from
  installation and recovery.
- **Unverified on this unit:** Motorola fastboot's handling of the
  large sparse `userdata.img` and any vendor `max-download-size`/sparse
  restrictions has not been observed (R3/R3c were read-only). This
  requires explicit physical approval and a fallback. If the bootloader
  refuses, the Phonewave early-userspace rescue fastboot can write
  `userdata.img` over its own FunctionFS path (`pwrite` + sparse
  decoder), though that is a Linux UFS write without our custom
  confinement and needs an independent thermal/owner gate.
- **Thermal/protected partitions:** Bootloader fastboot has no Linux
  thermal guard, so preserve preflight battery/charger/XO limits, owner
  present with Power recovery and abort rules; the sparse official image
  writes far less data than a full 237 GB logical rewrite. Flashing only
  `userdata` leaves super, metadata, boot_b, vbmeta, firmware and
  calibration untouched. Persistent `boot_a` loading remains a separate
  later approval; first qualification can use the proven RAM
  `fastboot boot` chainloader.

## Comparison and selected path

| Path | Work/review burden | Installation duration | Status |
|---|---|---|---|
| Custom UFS installer (`21f25ef`) | High: custom filter/installer/thermal path, two independent NO-GO reviews still open | 10–40 min write + 10–20 min readback for 237 GB | Preserved fallback, not approved |
| Official Phonewave adapted | Add `devices/berlna` + tail firmware, repack chainloader FIT with common early userspace; bootloader fastboot flashes universal sparse image | Sparse content-sized image; minutes, then growfs on first boot | **Shortest viable path** |

**Decision:** prefer the official Phonewave path on berlna, keeping our
validated kernel, DTB and U-Boot chainloader. First host-side work:
create `devices/berlna` metadata/tail using the private firmware already
in hand, pack the chainloader FIT with Phonewave early userspace/rescue,
and validate the boot image/tail layout without rebuilding the kernel.
First physical request will be one explicitly approved bootloader
fastboot `flash userdata` of the official universal image plus a
RAM-boot chainloader qualification (or, if bootloader sparse flash is
rejected, fall back to the preserved custom installer with separate
approval). No physical activation or write is authorized by this note.
