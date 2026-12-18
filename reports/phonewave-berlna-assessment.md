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

## Host adaptation package (2026-12-17, host-only)

> **Superseded 2026-12-18:** this section records the initial candidate
> (`25aa91a5…`); the current candidate adds the minimal ramdisk monitor hook
> and is documented with current artifact hashes and the proposed RAM-only
> operation in [`phonewave-berlna-readiness-review.md`](phonewave-berlna-readiness-review.md).
> The initial package is preserved under `UNSAFE-adapted-boot-3203059/`.

**Verified (host only; no device access, boot, flash or write).** Added the
device tail config (`denial/phonewave/devices/berlna/boot/tail/phone.conf`,
`denial/outputs.conf`), `scripts/host/phonewave-berlna-boot.sh`, and
`tests/check-phonewave-bootimg.py`. The script built the private package
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/` from the
hash-checked official zip, the published `init_boot.img` early userspace, the
pinned r6 kernel/DTB/archive inputs, the pinned U-Boot chainloader, and the
official Phonewave `3567e4b` `image/boot-tail`.

| Artifact (private package) | Bytes | SHA-256 |
|---|---:|---|
| `phonewave-berlna-boot-UNSAFE.img` | 46,309,376 | `25aa91a58457436e16685d293c435af37f567cbcd715ad86f8ac12d731c6459b` |
| `payload.itb` | 31,131,985 | `7a332898757be745eddeb2cca1cea873ced19dc4f9c97824bf97e4f9005020c7` |
| `payload.dtb` | 134,628 | `c73ebc9f8ebd518ac29b812d40ee2ddcba475d4a64ee5c6a6faea23d598faae8` |
| `ramdisk.cpio.lz4` | 12,873,743 | `f6ee3d150a0e4d8491b06ae57c17180007d823920934dad99ee08477b6642b96` |
| `ramdisk.cpio` | 23,260,160 | `ee25806e99d89b74f4ee09fc9d442998c3a7b11a623d468b9764fcf742564c23` |
| `tail.erofs` | 14,249,984 | `cfa44c8f924aecf8fd9cb71c4994283bc7a563f8f71205a8f2cd0e47a9ce4c04` |
| `contract.log` | — | `590ab17676e82e0b27f23e28844539909d01a528b40ef591bed997010db0bc3b` |

The official `denial-mobile-2026.12.06.zip` digest matches the previous
assessment. `userdata.img` is Android sparse v1, 4096-byte blocks, 235 chunks
(123 raw, 112 fill), 4,779,158,752 file bytes, 7,631,536,128 logical bytes
(fits the 237,371,371,520-byte `userdata` partition); largest raw chunk is
67,108,864 bytes. Official `init_boot.img` `50162a4f...` has a legacy-LZ4
ramdisk `9b9800b5...`; its published `init` (`d7770b7d...`) carries the v2 tail
4 KiB-alignment fix relative to the clone's checked-in `image/initramfs/init`
(`4464e07f...`). Its static ARM64 BusyBox, Dropbear, rescue fastboot and
key-held binaries are unchanged; the only ramdisk additions are the 45 private
firmware files at `/lib/firmware` from the pinned r6 archive (identical to
`standalone-root.Xidt43UR/root/lib/firmware`).

**Verified checks.** `payload.dtb` differs from the reviewed r6 DTB only in
`/chosen/bootargs`; `msm.separate_gpu_kms=1` is kept and diagnostic markers are
removed. Kernel (`a7ec7722...`), `kernel.gz` (`382a1a70...`) and U-Boot
(`0f403ed2...`) bytes are unchanged. The memory contract passes as `GUARDED`
(same runtime relocation guard). The v3 wrapper places U-Boot in the kernel
slot, `payload.itb` in the ramdisk slot, and the page-aligned erofs tail at
`0x1e93000`, the exact offset the official early userspace `tail_offset`
computes; total is 46,309,376 bytes, below the 96 MiB boot partition.
`fsck.erofs` succeeds; the extracted tail has `phone.conf`,
`denial/outputs.conf`, `config`, `System.map` and all 45 firmware files under
`firmware/`, and omits `stock-firmware.conf` (its modem `image/` bind would hide
the private ADSP files in the same directory). QEMU `virt` with the adapted
ramdisk reached the published early userspace, logged
`phone-init: rescue: No denial or userdata partition`, and registered
FunctionFS with fastboot descriptors read (`qemu-rescue-final.log`).

**Assumptions / physical checks remaining.** A RAM-only `fastboot boot` image
is not written to the `boot` partition, so the early userspace's `modules()`
will not find the appended tail from the stock boot partition (rescue runs
before `modules()`, and the private firmware is in the initramfs for probe-time
requests). Motorola ABL accepting the extra bytes after the v3 ramdisk, Linux
`/dev/fb0` rescue drawing, the USB ECM link and the rescue fastboot/SSH
interface have not been physically verified. The U-Boot payload DTB carries no
`androidboot.slot_suffix`, so rescue fastboot cannot resolve `boot`/`init_boot`
slots in this RAM-only path; `userdata`/`denial` are unsuffixed and unaffected
(there is no `denial` partition on this unit). `userdata.img` sparse transfer by
host/Motorola fastboot remains unverified on this unit. No independent review,
physical RAM-only boot approval, flash or write exists yet.
