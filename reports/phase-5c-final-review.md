# Phase 5C — final independent safety review

Baseline: `1647d98` (Phase 5B, CI green). **No ADB, fastboot, flash, reboot,
partition write, firmware upgrade or Motorola Rescue was executed.** This phase
is a host-side re-derivation of the safety case, not a restatement of it.

## Verdict

| Decision | Result |
|---|---|
| Single temporary RAM-only boot | **GO, conditional** on the owner's written authorization and the preconditions in §9 |
| Recovery execution (any flash, including the 17-12 package) | **NO-GO** |
| Persistent install / Phase 5 hardware bring-up | **NO-GO** |

The operation writes no persistent state by design; the residual risks are
hardware-only and cannot be reduced further offline. Recovery readiness itself
is still **NO-GO**: that is a separate gate, and the owner's acceptance of risk
is not evidence of recovery capability.

## 1. Independent image audit

The Phase 5B report pinned `64d010b5…4f38`. That hash **was correct for the
pre-review artifact**: I recomputed it and it matched. The review then found a
defect (§6), fixed it, and rebuilt. The current artifact is:

| Artifact | Size | SHA-256 |
|---|---:|---|
| `chainload-boot-UNSAFE.img` | 19,456,000 | `ed6300fdf6d54926b5d6c650e121c9ec2ce69b6d146f4ed570978b215116bbba` |
| `payload.itb` | — | `6d10bfa10a1ae99f1b300f5591d7d3774947732af6661ac4e4bf297c298df498` |
| `initramfs-berlna-stage1.cpio.gz` | 1,113,075 | `1caeab919bd4fde5cffcf1b70df8287408938ab02ab6d4ea5ff6f7845b1da1ef` |
| `Image` | 47,155,712 | `ec121c109d5ca37f604ff5e3ae2353f4ce64ede006dacc52db72b8f501c07cfc` |
| `u-boot-berlna.bin` | 920,371 | `ee646469ad4d5aacd19379e0ae41c429384d65c9779f3e4fea40a363d08c7186` |

Independently verified from the bytes, not from the build logs:

- header v3, page 4096, header size 1580, empty cmdline, page-aligned file;
- kernel slot is byte-identical to `u-boot-berlna.bin`, ramdisk slot to the FIT;
- no AVB footer (it is a RAM-only image, not a flashed one);
- the U-Boot arm64 header has magic `0x644d5241`, `text_offset=0x80000`,
  `flags=0xa`, and `image_size` covers the file;
- FIT description is `denial-berlna chainload payload v1`; the kernel, DTB and
  ramdisk payloads are byte-identical to their sources and their SHA-256 nodes
  match;
- the payload DTB is exactly the kernel DTB plus `/chosen/bootargs`; its
  `/memory` is a zero-sized placeholder that U-Boot fills.

## 2. U-Boot audit

- Symbols `board_check_relocation` and `do_abl_fit` are present; the guard's
  error strings for malformed banks, overlapping banks, an empty/outside/
  overlapping relocation window, and failed ABL reservations are compiled in.
- Required config present: `CMD_ABL_FIT`, `SAVE_PREV_BL_FDT_ADDR`,
  `ENV_IS_NOWHERE`, `BOOT_RETRY`, `RESET_TO_RETRY`, `POSITION_INDEPENDENT`,
  `LINUX_KERNEL_IMAGE_HEADER`, `ARCH_FIXUP_FDT_MEMORY`, gadget + ACM.
- The forbidden-option set (storage, network, flash, env-store, hardware-write)
  is empty in the effective config.
- Environment: `bootdelay=-2`, `bootretry=300`,
  `bootcmd=run berlna_boot; run berlna_fail`, `bootargs` unset.
- The control DTB embedded in the binary has a zero-sized `/memory`, 27
  reserved-memory regions and storage nodes disabled.
- **`/memory` fixup verified:** `arch_fixup_fdt()` passes `gd->dram[]`, and
  `qcom_configure_dram()` fills those three banks, so Linux receives three
  `/memory` entries and **not** one region spanning the 73 MiB hole. This was a
  plausible silent-corruption path and it is correctly handled.

## 3. Kernel audit

- No UFS/MMC/SCSI-UFS/USB-storage/UAS/NVMe/ATA/MTD drivers; gadget mass storage
  and `/dev/mem` are off. QFPROM is not built in (the secure QFPROM driver is a
  module that the initramfs does not ship); SPMI-SDAM, RMTFS and pstore-block
  are off.
- `CONFIG_MODULES=y` but the initramfs ships no modules; `CONFIG_KEXEC=y` and
  `VIRTIO_BLK=y` are inert without a device/backend (the DT has no virtio
  nodes, QEMU runs `-nic none` and no drives).
- `CONFIG_CMDLINE=""`, `INITRAMFS_SOURCE=""`, KASLR on (handled by `booti`).
- The Image header places anywhere (`text_offset=0`, flags bit 3); `booti`
  keeps it at the 2 MiB-aligned `kernel_addr_r`, and the contract checks that
  the placement cannot leave the buffer.

## 4. Device tree audit

- Enabled: CPU/clock/regulator/PMIC infrastructure, UART, keys, thermal, SCM,
  SMEM/SMP2P, LLCC, the USB3 peripheral controller and its PHY, pstore/ramoops.
- Disabled: UFS, both MMC controllers, USB2 host, GPU, display subsystem, all
  remoteproc nodes (so the GLINK children do not probe), and the watchdog node
  is `reserved` (the driver does not bind).
- No `pmic-glink` node; `dr_mode = peripheral` with the DWC3 VBUS override, so
  enumeration does not depend on the charger/typec stack.
- SMEM/SMP2P/LLCC/SCM are normal shared-memory and cache drivers; they do not
  write storage or fuses. This is a wider hardware interaction than "USB only",
  and the procedure now says so.

## 5. Memory and relocation

- Contract on the captured ABL map: **GUARDED**, with the ABL FDT address as
  the single offline unknown; the runtime guard covers it.
- The model's relocation window and allocations remain unchanged; the new
  initramfs/FIT change only the ramdisk/FIT sizes and still pass.
- Residual: ABL's *initial* load address for the U-Boot image is outside the
  contract (EXTERNAL). If ABL placed U-Boot over its own FDT/initrd, the
  corruption happens before U-Boot runs and cannot be guarded.

## 6. Defect found and fixed: markers were invisible on hardware

The init wrote every `BERLNA-DIAG:` marker only to `/dev/kmsg` and
`/dev/pmsg0`. On this phone there is **no kernel console** (no `console=`, no
`/chosen/stdout-path`, no display), so the host would have seen an empty ACM
port: `KERNEL-OK`, `USB-OK`, `USB-CONFIGURED`, `SHELL-READY` and
`DIAG-SUMMARY` would never appear. The QEMU test missed it because QEMU's DT
provides a console that prints kmsg.

Fix in `initramfs/init`:

- markers are appended to `/run/markers`;
- `/run` is mounted before the first marker;
- the shell starts only after the host **enumerates** the gadget;
- on enumeration the init replays the marker history to `ttyGS0`, sets a
  `usb-ready` flag, and mirrors later markers live;
- the operator presses Enter once if the terminal is blank, and can run
  `cat /run/markers` or `dmesg | grep BERLNA-DIAG` at any time.

The image was rebuilt and every test re-run; the new hash is in §1. This is the
only host-side defect found.

## 7. Recovery package and backups

Re-verified unchanged: the 17-12 package passes every check (manifest, AVB,
hashtrees, GPT, boot chain; HAB still unverifiable offline), every package
SHA-256 matches the Phase 4.6 record, and all 39 backup files match both
SHA-256 records. The active vbmeta chain still matches the device digest from
Phase 5B.

## 8. Strategy A

Strategy A remains the lower-risk choice. It keeps the working Android, the
exact current boot backup, Magisk and the captured ABL evidence, and performs
no irreversible bootloader/GPT write before a RAM-only test. Its weakness is
that if the device ever cannot boot Android, the only firmware path is the
one-way 17-12 upgrade or service. Strategy B would pay that cost and invalidate
the ABL evidence *before* the test, without making the test itself safer.

## 9. Conditions for the GO

1. Owner's written authorization for **one** RAM-only boot of the image in §1.
2. Owner accepts the residual hardware risk, including no blankflash and the
   one-way 17-12 recovery path.
3. Battery above the agreed threshold (99 % at Phase 5B), host logger running,
   ModemManager stopped, private log path.
4. Forced-restart method agreed (Power held ~30 s per Verizon's device page;
   Motorola's generic page says 10–20 s).
5. Abort on rejection, silence past the windows, wrong USB identity, repeated
   resets, heat, or any block device appearing.
6. After any return, Android is verified read-only; no troubleshooting flash.

## 10. Technical evidence vs owner risk acceptance

**Technical evidence:** the image contains no storage or raw-memory path; U-Boot
has no storage command; the initramfs never mounts a block device; the memory
contract and runtime guards cover the captured map; USB is peripheral-mode with
the VBUS override; the only host-side defect found is fixed and re-tested.

**Not proven:** ABL acceptance of the image, ABL's load addresses, the firmware
watchdog, USB enumeration timing, forced restart, PMIC/firmware side effects,
and the absence of a blankflash. The USB gadget **script** path (configfs
setup, marker replay, shell start) is also not exercised by QEMU, which has no
UDC; it is verified by source/DT inspection only. If the port is blank after
enumeration, the procedure says to press Enter and run `cat /run/markers`.
These require hardware and cannot be resolved by more host work.

**Owner acceptance is not evidence.** It is the authority to proceed despite
those unknowns; it does not make recovery readiness true.

## 11. Brick analysis

| Path | Likelihood | Effect | Mitigation |
|---|---|---|---|
| ABL rejects the image | possible | none; device returns to Android | stop, no retry |
| U-Boot relocation overlap | low (guarded) | hang before boot | forced restart |
| Linux panic/oops | possible | reset after 30 s | `panic=30 panic_on_oops=1` |
| Linux hard hang | possible | no auto-reset | forced restart |
| Firmware watchdog reset | unknown | reset to Android | none needed if ABL boots |
| PMIC/regulator side effect | low | reset re-initializes | audited DTS, battery 99 % |
| Bootloader/GPT damage | **not caused by this operation** | potentially unrecoverable | no write is issued; no blankflash exists |

The only paths that could permanently brick the device are those that would
require a bootloader/GPT write, and this operation issues none.
