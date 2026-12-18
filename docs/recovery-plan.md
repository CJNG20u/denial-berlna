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
| `fastboot boot` (RAM boot) | **Observed on this unit in boots #18–21.** The owner used the path for temporary trials; #18 needed Power-key recovery. Boot #19 returned after an unrecognized storage event; #20 returned after `P9-REFUSED`, and #21 after `table-location` refusal. This demonstrates acceptance/handoff for those exact wrappers only; it does not guarantee a future return or establish full recovery. Each trial remains a device operation requiring exact independent review and owner approval. |

## 2. Partitions that must never be modified

Bootloader/firmware chain: `xbl_*`, `xbl_config_*`, `abl_*`, `tz_*`, `hyp_*`, `aop_*`, `devcfg_*`,
`keymaster_*`, `cpucp_*`, `qupfw_*`, `shrm_*`, `uefisecapp_*`, `storsec_*`, `ddr`, `prov_*`.
Device-unique data (irreplaceable, holds IMEI/calibration/keys): `persist`, `prodpersist`, `modemst1`,
`modemst2`, `fsg_*`, `fsc`, `utags`, `utagsBackup`, `hw`, `cid`, `devinfo`, `frp`, `carrier`,
`uefivarstore`, `rtice`, `kpan`, `logfs`. Also never touch the GPT/partition tables (`sda`–`sdf` whole disks).

The current host-only installation proposal is a Denial bootstrap on `boot_a`
and persistent Linux storage on `userdata`, preserving the other 75
partitions. This is a design target, not write authorization. **RAM-only boot
is a separate temporary diagnostic class and writes no partition by design.**
It is not risk-free: UFS/controller initialization may have side effects, and
a booted kernel can damage hardware or write storage if a policy/driver fails.
See `boot-blockers.md` P3 and [Phase 9 UFS investigation](phase-9-ufs.md).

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
| Kernel panic on RAM boot | Bad DT/kernel | **Historical/generic only:** the Phase 5 procedure used `panic=30`; do not apply that timing to Phase 9. Use the exact pinned artifact and operation record. Automatic reset/PSCI behavior is not a guaranteed recovery path. |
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

The Phase 4 procedure is historical. Physical boots #18–22 returned to
Android; #18 required owner power-key recovery after U-Boot fatal 56. Boot
#19's monitor requested return after an **unrecognized storage event**; no
inventory or refusal marker arrived. Boot #20 returned after `P9-REFUSED`,
and #21 after the `table-location` refusal. Boot #22 returned after
`P9-REFUSED` at `stage=entry index=3`: both entry arrays on the first
enumerated LUN had passed mirror/CRC checks before an entry validator
refused. No complete inventory or userdata offset was emitted. The reports
record slot A and unchanged vbmeta after each return. Boot #22 returned
after a monitored ACM reboot request and post-return ADB checks. No Linux
thermal sample arrived before its immediate refusal return. These results
**evidence** prior return behavior but do not guarantee the next return, prove
no UFS/controller side effects, or establish full restoration. See the
[Phase 9 boot #22 operation record](../reports/phase-9-boot22-operation.md).

**Full restore and permanent storage/bootloader modifications remain
NO-GO.** This remains separate from Phase 9 RAM-only diagnostics. Boot #23
used its one conditional approval for the exact r6 wrapper and is complete;
the monitor failed to start, offline replay rejected inventory acceptance,
and the owner recovered with the Power key. See the
[`recovery-readiness.md` §9](recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-23)
and [boot #23 result](../reports/phase-9-boot23.md). The approval is spent.
Prior boot approvals do not transfer. Neither the marker nor return satisfies
full recovery readiness or authorizes a write.

**Not guaranteed:** the prior boots observed a return, but key timings,
watchdog and dump-mode behavior, and ABL's reaction to a U-Boot "kernel" are
not guaranteed on the next trial. RAM boot is **not** risk-free
(`boot-blockers.md` P3).

## 6. If the bootloader becomes inaccessible

If ABL or fastboot became unusable (not expected from a RAM boot, which writes
nothing, but possible after any partition write, a firmware fault or a hardware
fault):
- With no confirmed berlna blankflash/EDL package, there is **no known
  owner-side recovery**. Motorola service would be the only path.
- Hence the rules: no partition writes, never relock, never flash older bootloader-chain firmware, never flash another SKU's firmware.

## 7. Recovery readiness checklist for full recovery and modifying operations

All items below remain required before a recovery, permanent install, or other
persistent modifying operation. This list does not apply wholesale to a
RAM-only diagnostic, which has the separate Phase 9 gate in
`recovery-readiness.md` §9. RAM-only trials still require an exact operation
plan, independent operation review, approval-scoped current preflight, and
explicit owner approval. A conditional approval may be used without a
duplicate request when it names the exact target/artifact/operation and
directs proceeding once its readiness conditions pass.

| # | Item | Status |
|---|---|---|
| 1 | Independent review (Codex CLI, or the authorized Kimi K3.1 Pro fallback when Codex is unavailable, plus one human) of `bootloader/`, `device/berlna/`, `kernel/configs/`, `initramfs/` recorded in `reports/` | ❌ pending for the full recovery scope |
| 2 | Exact stock firmware XT2141-2 RETUS `T1RM33.1-110-17-8-2` obtained, **official source preferred**; vbmeta digest matched against the phone's `ro.boot.vbmeta.digest`; checksums recorded privately | 🟡 **partial (Phase 3.6).** Extracted slot-A vbmeta chain matches the phone's digest; vendor_boot_a/dtbo_a verified. [R1](../reports/standalone-recovery-capture.md) captured super and active modem, DSP, Bluetooth and logo. Exact stock `boot_a` remains missing. |
| 3 | Firmware inspected on the host: boot, vendor_boot, dtbo, vbmeta, stock DTB/DTBO, cmdline, msm/board IDs, carveouts compared with `tests/check-reserved-memory.py` | ✅ **done on the installed firmware (Phase 3.6, `scripts/verify-device-backup.sh`)**; earlier on `T1RMS33.1-110-17-8` (`scripts/analyze-firmware.sh`, `docs/firmware-analysis.md`): carveouts identical, USB rails/keys match, one discrepancy fixed (`lpass_audiocc`). Re-run on the exact build when obtained |
| 4 | Bootloader compatibility: firmware's bootloader version == installed `MBM-3.0-berlna_global-…-240529`; no older bootloader-chain image ever flashed (anti-rollback) | 🟡 slot-A bootloader chain (240529, == `ro.boot.bootloader`) backed up and verified against the device; signatures not independently checkable. Slot B holds an **older** chain (231104): **never switch to slot B** |
| 5 | Motorola Software Fix/RSA confirmed to offer this SKU and build for the phone (owner action on Windows) | 🟡 Software Fix selected [17-12](../reports/phase-4.6-progress.md). Exact installed 17-8-2 still missing. |
| 6 | Fastboot mode entered manually by the owner (Power + Volume Down) and seen in `fastboot devices` on the host | ✅ manual entry and single matching target in [boot #24](../reports/phase-9-boot24.md). Recheck identity before any new operation. |
| 7 | `fastboot getvar all` reviewed privately (serial redacted): slot, unlocked, anti-rollback | ❌ #24 checked identity and product only. [R3 and R3c](../reports/standalone-r3.md) confirmed healthy slot A, unlocked state, boot slot support and both target sizes. Stored rollback indexes remain inaccessible. |
| 8 | Forced-reset key combination and timing confirmed on this unit | ✅ **functional evidence.** Hold Power until power-cycle worked in boots 1–3 (Phase 5D `hardware_reset`, 5F and later) and owner Power-key recovery after #18, #23 and #26; manual bootloader entry with Power + Volume Down worked in R3/R3c and #24/#26/#27. Exact hold duration in seconds was not measured; operator holds until restart. |
| 2a | Standalone scope disposition (2026-12-18) | The owner accepts loss of Android/Magisk/userdata and does not require restoring `T1RM33.1-110-17-8-2`. Missing exact 17-8-2 stock boot is therefore **not a brick-prevention blocker** for standalone Denial. Official `T1RMS33.1-110-17-12` is a verified one-way emergency Android-restore alternative (rollback 34→37; flashes GPT/bootloader; no blankflash; may erase userdata/carrier/ddr; untested on unlocked/Magisk unit; no offline OEM HAB trust). See [staged operation](../reports/phonewave-permanent-operation.md). |
| 9 | Battery > 60 %, known-good USB cable, host `android-tools` version recorded | 🟡 R4 passed at 99%, android-tools 37.0.0.p1-1. Reconfirm cable and battery for the actual operation. |
| 10 | Owner data backed up (spare device, but confirm) | 🟡 Owner accepts loss of userdata. R1 verified the 18 device-specific recovery images. No user file backup claimed. |
| 11 | Written plan: operation, image SHA-256, expected outputs, abort and recovery | 🟡 [Standalone procedure](standalone-installation.md) and [host qualification](../reports/standalone-installation.md). No qualified physical release or approved command. |
| 12 | Explicit approval of that single command by the human owner | ❌ |

**Standalone-scope distinction (2026-12-18).** Restoring the previous
`T1RM33.1-110-17-8-2` Android build is not required by the owner, who accepts
loss of Android, Magisk and userdata and accepts the missing exact stock
boot. Items whose only purpose is exact previous-Android restoration are not
brick-prevention blockers for standalone Denial. The verified official
17-12 package remains an optional one-way emergency Android restore with the
limitations above. Genuine brick-prevention requirements remain: preserve
bootloader, GPT, slot metadata, `vbmeta*`, calibration/modem firmware and all
non-target partitions; use the reviewed fail-closed confinement; obtain
explicit approval for each destructive stage; keep the owner present with
the physically demonstrated Power-key forced reset and manual Power+Volume
Down bootloader entry. See [the staged operation and stage 1 request](../reports/phonewave-permanent-operation.md).

Until every item applicable to the chosen scope is ✅, the relevant modifying
operation remains **NOT READY**. This does not close the separate RAM-only
review gate or authorize a temporary boot.

**Analysis firmware vs recovery firmware.** A package is *useful for hardware
analysis* if it is the right model and board generation; `T1RMS33.1-110-17-8`
is. It is *verified as suitable for recovery* only if its vbmeta digest equals
the phone's `ro.boot.vbmeta.digest` **and** its bootloader is not older than the
installed one. A model and region match is never enough on its own.

## 8. Recovery inventory after R1

Have (private, verified against the phone):
- Slot A, exact stock T1RM33.1-110-17-8-2: vbmeta, vbmeta_system, vendor_boot, dtbo, and the bootloader chain (abl, xbl, xbl_config, aop, tz, hyp, devcfg, keymaster, cpucp, qupfw, shrm, storsec, uefisecapp, prov).
- Slot A `boot`, current state: Magisk-patched slot-B kernel. This preserves the observed patched image. Restore remains untested.
- Slot B, complete older stock boot chain (T1RM33.1-110-17, rollback 28) and its bootloader chain (231104).

- [R1](../reports/standalone-recovery-capture.md) verified 23 additional
  images including the 18 device-specific partitions in §2, active modem,
  DSP, Bluetooth and logo, and the full installed super. Private retention
  only. Android was running during acquisition. Restore remains untested.

Missing for a complete recovery:
1. **Stock `boot` for T1RM33.1-110-17-8-2.** Magisk kept no backup. It must come from Motorola Software Fix or the matching OTA, and be verified against the boot descriptor in the extracted `vbmeta_a`.
2. **A berlna blankflash/EDL programmer**: none available.

Rules: never switch to slot B (older bootloader chain); never flash any image older than the installed 240529 bootloader chain.

## 9. Phase 9 temporary RAM-only diagnostic scope

The Phase 4 checklist/procedure described earlier artifacts and must not be
used as the boot #23 plan. The [boot #23 operation record](../reports/phase-9-boot23-operation.md)
is the current r6 scope. The boot #22 record remains the historical result
for r5.

**Status:** boot #22's one-time approval was used and is spent. The owner has
separately conditionally approved one r6 boot #23 using the exact artifact
hash in its operation record. This approval does not authorize retries,
permanent installation, partition changes, or unrelated device commands.

No agent may perform device preflight unless the owner's written approval
explicitly covers those read-only operations. Full recovery readiness remains
NO-GO and must be satisfied separately before any modifying operation.

