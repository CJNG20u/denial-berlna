# Phase 5A progress — first-boot preparation and recovery strategy

Baseline: `0f630db` (Phase 4.6, CI green). **No device operation was executed.**
This phase is host-only: strategy analysis, stock-boot search, an independent
review of the temporary image, kernel/initramfs hardening, tests and documents.

## Checkpoint 1 — prior evidence used

| Evidence | Where |
|---|---|
| Installed build, boot state, slot A Magisk, slot B stock | `reports/phase-3.6-installed-firmware.md`, `docs/firmware-analysis.md` |
| Official 17-12 package, fully verified offline | `reports/phase-4.6-progress.md` |
| Placement contract and runtime guards | `docs/abl-memory-contract.md` |
| First-boot gate and procedure | `docs/first-boot-checklist.md`, `docs/first-boot-procedure.md` |
| Backup inventory (38 partitions, both slots) | `scripts/firmware/check_backup.py` on the private tree |

## Checkpoint 2 — recovery strategy comparison

Full analysis: [docs/recovery-strategy.md](../docs/recovery-strategy.md).

**Recommendation: Strategy A — retain `T1RM33.1-110-17-8-2`; keep the verified
17-12 package as an emergency upgrade.**

| Factor | A (retain) | B (upgrade first) |
|---|---|---|
| Irreversible bootloader/GPT flash before the trial | none | yes |
| Data / root | kept | may be wiped / root lost |
| Return to the exact current state | yes, from the backup | impossible (rollback 37 blocks 34) |
| ABL memory-map evidence | valid | stale until re-captured |
| Recovery set for the running build | partial (boot chain + boot images; no super/modem/DSP/BT/logo) | complete for 17-12 |
| Recovery if the device cannot boot at all | 17-12 package (upgrade under pressure) | 17-12 package (same build) |

The dominant risk is performing the most dangerous operation (bootloader +
GPT write, no blankflash) *before* it is needed. A keeps the working Android,
the exact-current boot backup and the captured ABL evidence, and still has a
last-resort upgrade path. B only becomes sensible after a successful first
boot, as a separate decision with re-capture and re-review.

Anti-rollback: A stays at 34; B moves to 37 permanently. Magisk: A keeps the
patched boot (backed up); B removes root. Bootloader: A keeps ABL
`f3f80e80a08-240529`; B installs `daf8cbfd1-240717`. Recovery limits in both:
no verified blankflash, HAB trust unverified offline, Software Fix behaviour on
an unlocked/Magisk device untested.

## Checkpoint 3 — exact stock boot image

New tool `scripts/firmware/match_stock_image.py` tests a candidate against the
salted SHA-256 in an installed vbmeta descriptor. `vbmeta_a` commits to
`boot` size 54,415,360 B and digest `3ab78f08…`.

| Candidate | `vbmeta_a` (installed) | `vbmeta_b` (older slot) |
|---|---|---|
| official 17-12 `boot.img` | no | no |
| third-party 17-8 `boot.img` | no | no |
| captured `boot_a` (Magisk) | no | no |
| captured `boot_b` (stock 17-8) | no | **yes** |

The positive control (slot B) validates the method. **The exact installed-build
boot is not recoverable offline**: the descriptor is a one-way commitment and
no available image matches. Remaining sources are an OTA or factory package for
`T1RM33.1-110-17-8-2`, or an authorized service flash; any future candidate can
be verified with the same tool.

The backup does contain the **current Magisk-patched `boot_a`** and the stock
`boot_b`, so the current boot state is restorable even without the stock image.

## Checkpoint 4 — independent review of the temporary image

| Aspect | Finding | Status |
|---|---|---|
| Boot image format | header v3, page 4096, header 1580, empty cmdline; U-Boot in the kernel slot, FIT in the ramdisk; sections page-aligned | Verified (host) |
| ABL compatibility | magic, `text_offset=0x80000`, `flags=0xa` match the stock kernel; v3 accepted by the bootloader is still unproven | Parity verified; acceptance open (P6) |
| U-Boot relocation | contract `GUARDED`; patch 0004 rejects a window outside one bank or overlapping ABL's FDT/initrd, through `INITCALL` → `hang()` | Verified (host); hardware open |
| Memory safety | banks, carveouts, initrd, splash, LMB allocations, kernel and DTB placement, FIT bounds, 26 tests | Verified for the captured map |
| USB diagnostics | `dr_mode = peripheral` makes `dwc3-qcom` force the VBUS override (`UTMI_OTG_VBUS_VALID`), so enumeration does **not** depend on the unported charger/typec stack; PHY driver and RPMh supplies enabled | Verified in source and DT |
| Watchdog | Linux has no bound watchdog (DT node `reserved`); U-Boot resets after 300 s of console inactivity (`bootretry=300`, `CONFIG_RESET_TO_RETRY`, `bootdelay=-2`); a pre-console hang needs a forced restart | Source verified; hardware open |
| Crash evidence | `ramoops@ae000000+0xc0000` (record 254 KiB, console 256 KiB, pmsg 256 KiB); markers go to `/dev/kmsg` and `/dev/pmsg0`; pstore mounted read-only | Verified |
| Hang diagnosis | cmdline now carries `initcall_debug` so the last initcall before a hang stays in the ramoops console; `panic_on_oops=1` turns an oops into a 30 s reset instead of a half-dead kernel | Verified (host) |
| Persistent storage | no UFS/MMC/SCSI-storage/USB-storage drivers; storage DT nodes disabled; U-Boot has no storage commands; init never mounts a block device | Verified (host) |

Three first-boot hazards were found and fixed in this phase:

1. **USB gadget mass-storage function** was still built into the kernel. It is
   the only built-in kernel function that can export a block device to a host,
   and it has no role in a diagnostic boot. `CONFIG_USB_CONFIGFS_MASS_STORAGE` is now off
   and denied by the storage gate.
2. **`/dev/mem`** existed. `CONFIG_STRICT_DEVMEM` still allows device-memory
   writes, so a diagnostic root shell could poke SoC MMIO. `CONFIG_DEVMEM` is
   now off and denied.
3. **`dd`** was available in the shell, the easiest way to write raw device
   memory. It is removed from the initramfs applets, and the safety test now
   asserts `dd` and `devmem` are absent.

## Checkpoint 5 — first-boot diagnostic image

The stage-1 image is the minimal first-boot image: static BusyBox initramfs,
USB ACM serial as the only interface, read-only diagnostics, pstore/ramoops,
no display, GPU, touchscreen, Wi-Fi or internal storage. It needs only the USB
peripheral path and DRAM.

Markers, in order: `KERNEL-OK`, `USB-OK`/`USB-FAIL`, `USB-CONFIGURED`,
`SHELL-READY`, `DIAG-SUMMARY errors=<n>`. The init never reboots on its own;
the only `poweroff` is reachable in QEMU test mode.

## Checkpoint 6 — owner procedure

[docs/first-boot-procedure.md](../docs/first-boot-procedure.md) now records the
milestones, design timeouts, abort conditions, the three return cases (U-Boot
inactivity reset, Linux shutdown, forced restart) and the read-only Android
verification. It contains no runnable command line and grants no authorization.

## Offline vs hardware

**Resolved offline:** artifact contents and identity; memory placement for the
captured map; storage-driver absence; U-Boot timeout and reset logic; kernel
cmdline and panic policy; USB controller mode, PHY driver and VBUS override;
ramoops/pstore layout.

**Requires hardware:** ABL acceptance of the image (P6); ABL's actual load
addresses; whether the firmware watchdog fires (P7); USB enumeration and
timing; forced-restart behaviour; Android's post-reset state; thermal
behaviour; PMIC side effects.

## Tests and CI

Local: `tests/phase4-regressions.py` (9), `tests/test-memory-contract.py` (26,
including the artifact integration class), `tests/test-recovery-audit.py` (12),
`tests/test-stock-image.py` (4), `tests/check-kernel-storage.sh`,
`tests/check-initramfs-safety.sh`, `scripts/validate-build.sh` and
`scripts/validate-chainload.sh` (61 checks, including all 25 QEMU
assertions). CI runs the same suites and both builds.

The first-boot image after the hardening: `Image` 47,155,712 B, initramfs
1,112,676 B, U-Boot 920,371 B, FIT 18,529,200 B, header-v3 image 19,456,000 B.
The kernel command line is now defined once (`scripts/lib.sh`,
`BERLNA_CMDLINE`) and used by both packaging and validation, so the two cannot
drift again.

## GO/NO-GO

| Decision | Status | Basis |
|---|---|---|
| Phase 5A host work | **GO** | All host checks pass; three hazards removed; strategy and procedure documented. |
| Recovery strategy | **A recommended, owner must choose** | Lowest risk: no irreversible flash before the trial. |
| Recovery readiness | **NO-GO to execute** | No blankflash, no exact stock boot, one-way upgrade if the package is used. |
| First temporary boot | **NO-GO** | Needs the owner's written authorization for one operation, a strategy decision, and the closed checklist. |
| Phase 5 hardware bring-up | **NO-GO** | Depends on the first boot. |

## Owner decisions required

1. **Strategy**: A (retain 17-8-2, recommended) or B (upgrade to 17-12 first).
2. **Emergency target**: accept that using the 17-12 package is a one-way
   upgrade (rollback 34 → 37) with possible data loss.
3. **First-boot authorization**: the exact private image and SHA-256, one
   RAM-only boot, the abort plan and the forced-restart method.
4. **Diagnostic scope**: confirm USB ACM plus the read-only `diag` report is
   the entire interface, with no shell actions beyond that.
