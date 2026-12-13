# Recovery & Brick-Prevention Plan

**No recovery or flashing command has been run. This document is a plan only.**

## 1. Known recovery resources

| Resource | Status | Notes |
|---|---|---|
| Exact stock firmware `T1RM33.1-110-17-8-2` RETUS (XT2141-2) | **Not obtained.** Official: Motorola Software Fix/RSA only (owner account + Windows). lolinet removed berlna (5-year retention, README checked 2026-12-13) | A copy from any source can be verified against the phone's `ro.boot.vbmeta.digest` (`docs/firmware-analysis.md`) |
| **Installed firmware, read-only extraction (Phase 3.6)** | 38 partitions (both slots: boot chain + bootloader chain) and the live ABL FDT, each verified against the phone's size + SHA-256; private, mode 0700 | Slot A vbmeta/vbmeta_system/vendor_boot/dtbo are **verified exact stock** (digest == phone). `boot_a` is Magisk-patched; **stock slot-A boot is missing** (see §8) |
| Older RETUS package `T1RMS33.1-110-17-8` (owner-supplied, third-party mirror) | **Analysis firmware only (Phase 3.5).** Correctly signed and internally consistent, but its vbmeta digest does **not** match the phone, and its bootloader (2024-04-18) is **older** than the phone's (2024-05-29) | Used for DT, ABL and memory-map analysis. **Not verified for recovery.** Never flash its `bootloader.img` or `gpt.bin` |
| Motorola Software Fix / Rescue and Smart Assistant (RSA) | Official Windows tool that downloads matching firmware by device | Availability for this SKU **unverified**. Needs a Windows host or VM |
| LineageOS for berlna (official) | Maintained, lineage-24.0 | Alternative recovery path, but it overwrites partitions |
| Bootloader fastboot mode | Present, unlocked | Primary recovery interface as long as ABL is intact |
| Blankflash / EDL (Qualcomm 9008) | lolinet's index still links a `2021/berlna/blankflash/` directory, but it returns 404 (moved out under the retention policy). Nothing obtained or verified | **No berlna blankflash available.** Treat hard-brick recovery as unavailable |
| `fastboot boot` (RAM boot) | Expected on unlocked Moto ABLs | **Unverified on this unit.** Testing it counts as a device operation and needs approval. The chainload (`bootloader/`) depends on it |

## 2. Partitions that must never be modified

Bootloader/firmware chain: `xbl_*`, `xbl_config_*`, `abl_*`, `tz_*`, `hyp_*`, `aop_*`, `devcfg_*`,
`keymaster_*`, `cpucp_*`, `qupfw_*`, `shrm_*`, `uefisecapp_*`, `storsec_*`, `ddr`, `prov_*`.
Device-unique data (irreplaceable, holds IMEI/calibration/keys): `persist`, `prodpersist`, `modemst1`,
`modemst2`, `fsg_*`, `fsc`, `utags`, `utagsBackup`, `hw`, `cid`, `devinfo`, `frp`, `carrier`,
`uefivarstore`, `rtice`, `kpan`, `logfs`. Also never touch the GPT/partition tables (`sda`–`sdf` whole disks).

The only partitions a future, approved experiment might touch: `boot_b`/`vendor_boot_b`/`dtbo_b` (inactive slot) and,
much later, `userdata`. **RAM boot (`fastboot boot`) is preferred because it writes no partition.** It is *not* risk-free: a booted kernel can still damage hardware through wrong regulator settings or write storage if storage drivers are enabled. See `boot-blockers.md` P3.

## 3. Anti-rollback

- AVB rollback indexes exist in vbmeta. Stock `T1RMS33.1-110-17-8` uses **34** for vbmeta and vbmeta_system, equal to the phone's `ro.boot.hab.csv` (34). The installed build's index and the RPMB-stored values aren't readable without fastboot. LineageOS sets 37: flashing it would raise the stored index if the bootloader were locked.
- With the bootloader unlocked, AVB rollback-index enforcement on boot images is relaxed. Downgrading **bootloader
  firmware** (xbl/abl/tz) to an older Moto release, however, can trip Qualcomm/Moto anti-rollback and hard-brick.
  **Rule: never flash any firmware package older than `T1RM33.1-110-17-8-2` / bootloader `MBM-3.0-…-240529`.**
  The analysed `T1RMS33.1-110-17-8` package (bootloader `…-240418`, `abl.elf` ARB 0x01, `BOOTLOADER_ANTI_ROLLBACK_VER_SUM=009`) **is** older, so its `bootloader.img` must not be flashed.
- Exact anti-rollback fuse behaviour for berlna: **unknown**.

## 4. Brick scenarios

| Scenario | Cause | Recoverable? |
|---|---|---|
| Kernel panic on RAM boot | Bad DT/kernel | Yes: `panic=30` reboots into the untouched stock slot after 30 s. The panic log survives in ramoops (RAM) for the next boot |
| U-Boot can't find or verify the payload | Packaging error, ABL ramdisk layout differs | Yes: fail-closed, USB ACM console, reset after 300 s idle → stock boot |
| U-Boot panic (e.g. bogus ABL memory map) | ABL behaviour (boot-blockers P6) | Yes: `PANIC_HANG` is off, so U-Boot resets → stock boot |
| Hang with black screen (U-Boot or Linux) | Driver fault, NoC error, secure fault | Probably: the watchdog is firmware-owned (P7). Force a reset with a long Power (+ Volume Down) press. Unverified on this unit |
| Firmware crash-dump ("download"/9008-style) mode after a fault | SDI/watchdog bite with dump mode on | Production Moto units usually have dump mode off; Linux leaves it off (`qcom_scm.download_mode` defaults to 0). If it does happen, a long power press normally exits. Unverified |
| Stuck at bootloader after flashing boot/vendor_boot | Bad image written | Yes, via fastboot reflash of the backed-up/stock image |
| Wrong regulator voltage in DT | Electrical damage to a peripheral | **Possibly permanent.** Mitigate by copying values from downstream and enabling regulators minimally |
| Wiped `persist`/`modemst*`/`fsg` | Accidental erase | **Permanent loss** of IMEI/calibration unless backed up (backup needs root/EDL) |
| Flashed older bootloader / wrong SKU firmware | Anti-rollback / mismatch | Likely hard brick; no confirmed blankflash |
| Relocking bootloader with non-stock images | User error | Can brick. **Never relock** |

## 5. Recovery from a failed temporary (RAM) boot

Nothing in the chainload path writes storage, slots, the bootloader environment,
eFuses or PMIC SDAM (`docs/stage1-audit.md`, `bootloader/README.md`). After **any**
failure, the phone's next boot is therefore the unchanged stock boot:

1. **USB ACM shows up** (`/dev/ttyACM*`, 1d6b:0104): Linux is up. Collect `/run/diag.txt`, then hold Power to reset.
2. **U-Boot ACM console shows up:** the payload wasn't found or verified. It resets on its own after 300 s idle.
3. **Nothing on USB, black screen:** wait 60 s. A kernel panic reboots after 30 s. Then force a reset with a long Power (+ Volume Down) press.
4. **Stock Android boots afterwards:** recovery is complete. Logs from the failed boot may be in ramoops. Android's `/sys/fs/pstore` needs root to read, so they will usually be read on the next Linux boot instead.
5. **Fastboot mode** stays reachable with Power + Volume Down from power-off, as long as ABL is intact. Nothing here modifies ABL.

**Not guaranteed:** none of this has been observed on this unit. Key timings,
the watchdog and dump-mode behaviour, and ABL's reaction to a U-Boot "kernel" are all
unverified. RAM boot is **not** risk-free (`boot-blockers.md` P3).

## 6. If the bootloader becomes inaccessible

If ABL or fastboot became unusable (not expected from a RAM boot, which writes
nothing, but possible after any partition write, a firmware fault or a hardware
fault):
- With no confirmed berlna blankflash/EDL package, there is **no known
  owner-side recovery**. Motorola service would be the only path.
- Hence the rules: no partition writes, never relock, never flash older bootloader-chain firmware, never flash another SKU's firmware.

## 7. Recovery readiness checklist (all must be ✅ before any experimental boot)

| # | Item | Status |
|---|---|---|
| 1 | Independent review (Codex CLI + one human) of `bootloader/`, `device/berlna/`, `kernel/configs/`, `initramfs/` recorded in `reports/` | ❌ pending |
| 2 | Exact stock firmware XT2141-2 RETUS `T1RM33.1-110-17-8-2` obtained, **official source preferred**; vbmeta digest matched against the phone's `ro.boot.vbmeta.digest`; checksums recorded privately | 🟡 **partial (Phase 3.6).** Extracted slot-A vbmeta chain matches the phone's digest; vendor_boot_a/dtbo_a verified. **Missing:** stock `boot_a`, super (system/vendor/product), radio/dsp/bluetooth/logo |
| 3 | Firmware inspected on the host: boot, vendor_boot, dtbo, vbmeta, stock DTB/DTBO, cmdline, msm/board IDs, carveouts compared with `tests/check-reserved-memory.py` | ✅ **done on the installed firmware (Phase 3.6, `scripts/verify-device-backup.sh`)**; earlier on `T1RMS33.1-110-17-8` (`scripts/analyze-firmware.sh`, `docs/firmware-analysis.md`): carveouts identical, USB rails/keys match, one discrepancy fixed (`lpass_audiocc`). Re-run on the exact build when obtained |
| 4 | Bootloader compatibility: firmware's bootloader version == installed `MBM-3.0-berlna_global-…-240529`; no older bootloader-chain image ever flashed (anti-rollback) | 🟡 slot-A bootloader chain (240529, == `ro.boot.bootloader`) backed up and verified against the device; signatures not independently checkable. Slot B holds an **older** chain (231104): **never switch to slot B** |
| 5 | Motorola Software Fix/RSA confirmed to offer this SKU and build for the phone (owner action on Windows) | ❌ owner action |
| 6 | Fastboot mode entered manually by the owner (Power + Volume Down) and seen in `fastboot devices` on the host | ❌ needs an approved reboot |
| 7 | `fastboot getvar all` reviewed privately (serial redacted): slot, unlocked, anti-rollback | ❌ needs 6 |
| 8 | Forced-reset key combination and timing confirmed on this unit | ❌ owner action |
| 9 | Battery > 60 %, known-good USB cable, host `android-tools` version recorded | ❌ |
| 10 | Owner data backed up (spare device, but confirm) | ❌ owner |
| 11 | Written plan: the exact single command (`fastboot boot chainload-boot-UNSAFE.img`), the image's SHA-256, the expected outputs, the abort and recovery steps (§5) | ✅ drafted (`reports/phase-3.5-firmware-analysis.md` §9); needs review |
| 12 | Explicit approval of that single command by the human owner | ❌ |

Until every item is ✅, the status remains **NOT READY** for device experiments.

**Analysis firmware vs recovery firmware.** A package is *useful for hardware
analysis* if it is the right model and board generation; `T1RMS33.1-110-17-8`
is. It is *verified as suitable for recovery* only if its vbmeta digest equals
the phone's `ro.boot.vbmeta.digest` **and** its bootloader is not older than the
installed one. A model and region match is never enough on its own.

## 8. Recovery inventory after Phase 3.6

Have (private, verified against the phone):
- Slot A, exact stock T1RM33.1-110-17-8-2: vbmeta, vbmeta_system, vendor_boot, dtbo, and the bootloader chain (abl, xbl, xbl_config, aop, tz, hyp, devcfg, keymaster, cpucp, qupfw, shrm, storsec, uefisecapp, prov).
- Slot A `boot`, current state: Magisk-patched slot-B kernel. This restores the current working state, **not** stock.
- Slot B, complete older stock boot chain (T1RM33.1-110-17, rollback 28) and its bootloader chain (231104).

Missing for a complete recovery:
1. **Stock `boot` for T1RM33.1-110-17-8-2.** Magisk kept no backup. It must come from Motorola Software Fix or the matching OTA, and be verified against the boot descriptor in the extracted `vbmeta_a`.
2. **super** (system, system_ext, product, vendor): not extracted (15 GiB). Verifiable against the vbmeta hashtree root digests.
3. **radio/modem, dsp, bluetooth, logo** firmware partitions: not extracted.
4. **Device-unique data** (persist, prodpersist, modemst1/2, fsg, fsc, utags, hw, cid, devinfo, frp): not extracted by design. A backup needs a separate owner decision, and it must never leave the host.
5. **A berlna blankflash/EDL programmer**: none available.

Rules: never switch to slot B (older bootloader chain); never flash any image older than the installed 240529 bootloader chain.

