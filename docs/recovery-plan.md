# Recovery & Brick-Prevention Plan

**No recovery or flashing command has been run. This document is a plan only.**

## 1. Known recovery resources

| Resource | Status | Notes |
|---|---|---|
| Exact stock firmware `T1RM33.1-110-17-8-2` RETUS (XT2141-2) | Listed on third-party mirror addrom.com (Google Drive) | Not official. Must verify against Motorola's own tool output. **Not downloaded** |
| Motorola Software Fix / Rescue and Smart Assistant (RSA) | Official Windows tool that downloads matching firmware by device | Availability for this SKU **unverified**. Needs a Windows host or VM |
| LineageOS for berlna (official) | Maintained, lineage-24.0 | Alternative recovery path, but it overwrites partitions |
| Bootloader fastboot mode | Present, unlocked | Primary recovery interface as long as ABL is intact |
| Blankflash / EDL (Qualcomm 9008) | Model-specific Motorola blankflash packages exist for some devices | **No berlna blankflash confirmed.** Treat hard-brick recovery as unavailable |
| `fastboot boot` (RAM boot) | Expected on unlocked Moto ABLs | **Unverified on this unit.** Testing it counts as a device operation and needs approval |

## 2. Partitions that must never be modified

Bootloader/firmware chain: `xbl_*`, `xbl_config_*`, `abl_*`, `tz_*`, `hyp_*`, `aop_*`, `devcfg_*`,
`keymaster_*`, `cpucp_*`, `qupfw_*`, `shrm_*`, `uefisecapp_*`, `storsec_*`, `ddr`, `prov_*`.
Device-unique data (irreplaceable, holds IMEI/calibration/keys): `persist`, `prodpersist`, `modemst1`,
`modemst2`, `fsg_*`, `fsc`, `utags`, `utagsBackup`, `hw`, `cid`, `devinfo`, `frp`, `carrier`,
`uefivarstore`, `rtice`, `kpan`, `logfs`. Also never touch the GPT/partition tables (`sda`–`sdf` whole disks).

The only partitions a future, approved experiment might touch: `boot_b`/`vendor_boot_b`/`dtbo_b` (inactive slot) and,
much later, `userdata`. **RAM boot (`fastboot boot`) is preferred because it writes no partition.** It is *not* risk-free: a booted kernel can still damage hardware through wrong regulator settings or write storage if storage drivers are enabled. See `boot-blockers.md` P3.

## 3. Anti-rollback

- AVB rollback indexes exist in vbmeta (LineageOS sets `BOARD_AVB_ROLLBACK_INDEX := 37`). The stock value isn't known.
- With the bootloader unlocked, AVB rollback-index enforcement on boot images is relaxed. Downgrading **bootloader
  firmware** (xbl/abl/tz) to an older Moto release, however, can trip Qualcomm/Moto anti-rollback and hard-brick.
  **Rule: never flash any firmware package older than `T1RM33.1-110-17-8-2` / bootloader `MBM-3.0-…-240529`.**
- Exact anti-rollback fuse behaviour for berlna: **unknown**.

## 4. Brick scenarios

| Scenario | Cause | Recoverable? |
|---|---|---|
| Kernel panic / black screen on RAM boot | Bad DT/kernel | Yes. Hold power to force reboot into the flashed stock slot |
| Stuck at bootloader after flashing boot/vendor_boot | Bad image written | Yes, via fastboot reflash of the backed-up/stock image |
| Wrong regulator voltage in DT | Electrical damage to a peripheral | **Possibly permanent.** Mitigate by copying values from downstream and enabling regulators minimally |
| Wiped `persist`/`modemst*`/`fsg` | Accidental erase | **Permanent loss** of IMEI/calibration unless backed up (backup needs root/EDL) |
| Flashed older bootloader / wrong SKU firmware | Anti-rollback / mismatch | Likely hard brick; no confirmed blankflash |
| Relocking bootloader with non-stock images | User error | Can brick. **Never relock** |

## 5. Recovery readiness checklist (all must be ✅ before any experimental boot)

- [ ] Independent review (Codex CLI + one human) of `boot-feasibility.md` open questions §2.1–2.3 is recorded in `reports/`
- [ ] Exact stock firmware for XT2141-2 RETUS `T1RM33.1-110-17-8-2` obtained from an official or verifiable source, with checksums recorded privately
- [ ] Firmware package inspected: contains boot, vendor_boot, dtbo, vbmeta, and super images for this build
- [ ] Known-good copies of current `boot_a`, `vendor_boot_a`, `dtbo_a`, `vbmeta_a` obtained (from the stock package; on-device dump requires root, which needs separate approval)
- [ ] Fastboot mode reached manually by the human with the power+volume-down key combination, and confirmed to work with the host's `fastboot devices` (this requires a reboot and an approved operation)
- [ ] `fastboot getvar all` reviewed privately (redact serial) for `slot-count`, `current-slot`, `unlocked`, anti-rollback values
- [ ] Battery > 60 %, stable USB cable, host `android-tools` version recorded
- [ ] Android user data the owner cares about is backed up (the device is a spare, but confirm)
- [ ] Written plan for the exact single command to be run, its target, and the rollback command
- [ ] Explicit approval of that single command by the human owner

Until every box is checked, the status remains **NOT READY** for device experiments.
