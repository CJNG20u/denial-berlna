# First temporary boot — owner-operated procedure

**Historical Phase 4/5 procedure; not the Phase 9 r5 plan.** Its generic
artifact, `panic=30` failure timing, and milestones do not apply to boot #22.
Use the [Phase 9 boot #22 operation record](../reports/phase-9-boot22-operation.md)
and [current recovery-readiness scope](recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-22).

**Status: historical plan only; no authorization.** The owner must close the
[checklist](first-boot-checklist.md), choose a
[recovery strategy](recovery-strategy.md) and then authorize **one** named
operation on this device in writing. Nothing here may be executed by an agent.
This document deliberately contains no runnable command line.

The executable, owner-operated version of this plan is
[the first-boot runbook](first-boot-runbook.md).

## Preconditions

| Condition | Evidence required |
|---|---|
| Device identity | XT2141-2 RETUS, build recorded in the session, bootloader unlocked, battery above the owner's agreed threshold |
| Artifact | the exact private `chainload-boot-UNSAFE.img`, SHA-256 recorded and matched against a fresh build of the same commit |
| Host checks | `scripts/validate-chainload.sh` green, including all QEMU assertions and the memory contract |
| Recovery | owner's chosen strategy recorded; 17-12 package hash and location recorded; forced-restart method agreed |
| Scope | one RAM-only boot attempt; no flash, no slot change, no erase, no firmware update |

## The single operation

One RAM-only boot of the private header-v3 image through the device's
bootloader (`fastboot boot`-class operation). It writes no partition. The
image carries U-Boot as the "kernel" and the FIT as the "ramdisk"; U-Boot
locates the FIT in RAM, verifies its hashes, extracts kernel/DTB/initramfs and
hands over to Linux.

## Expected milestones

Times are design limits, not measurements. Nothing has been observed on this
phone.

| # | Window | Expected evidence | If absent |
|---|---|---|---|
| 0 | 0–5 s | Host sees the device in the bootloader and accepts the image | Rejection: stop. Do not retry or substitute an image |
| 1 | 0–60 s | **U-Boot stage.** USB ACM console may enumerate. If the chainload fails inside U-Boot, the `BERLNA-UBOOT: ERROR` message appears and U-Boot waits at its console | No console and no reset: treat as a U-Boot hang; forced restart |
| 2 | up to 300 s after a U-Boot failure | **Automatic reset.** With no console input, U-Boot resets (`bootretry=300`, `CONFIG_RESET_TO_RETRY`) and Android boots | No reset by ~6 min: forced restart |
| 3 | 0–30 s after handover | **Linux stage.** USB re-enumerates as the Linux gadget, not the U-Boot gadget; `KERNEL-OK` appears on the ACM console | No gadget: the kernel may be up without USB, or handover failed |
| 4 | up to 120 s | `USB-OK`, then `USB-CONFIGURED` when the host enumerates | `USB-WAITING` after 120 s means Linux is up but the host never enumerated |
| 5 | after enumeration | The init replays the marker history, then `SHELL-READY`; the shell prompt appears; `cat /run/markers` and `cat /run/diag.txt` show the stages and report | A blank terminal after enumeration: press Enter once, then `cat /run/markers` |
| 6 | steady state | The device stays in the diagnostic shell; it never reboots on its own | — |

Distinguish the two USB appearances: U-Boot's gadget and Linux's gadget use
different identities. Record which one enumerated and when.

## Abort conditions

Stop interacting and return the device to Android if any of these occur:

- the image is rejected by the bootloader;
- no `KERNEL-OK` and no U-Boot console within 60 s (possible hang);
- the USB identity is not the expected one;
- repeated resets, abnormal heat, smell, or any sound from the device;
- any block device, UFS/SCSI/MMC device or storage interface appears in the
  diagnostic shell (must be impossible by configuration; treat as a stop);
- the shell exposes anything beyond the agreed read-only diagnostics.

Do not troubleshoot experimentally on the phone. Record symptoms privately.

## Return to Android

Three cases, in order of preference:

1. **U-Boot is alive** (console present): wait for the 300 s inactivity reset,
   or use the owner's agreed console action to reset. Android then boots.
2. **Linux is alive**: the owner may shut the device down or reset it using the
   agreed physical control. The initramfs never reboots on its own.
3. **Hang before the console** (U-Boot relocation check, or a Linux hang): use
   the **forced restart**. Verizon's device page for the MOTOROLA EDGE 5G UW
   documents holding the Power button until the device power-cycles
   (approximately 30 s) when it is unresponsive; Motorola's generic support
   page says 10–20 s. Both are documentation, not measurements on this unit.
   No software command is involved. [Verizon restart page](https://www.verizon.com/support/knowledge-base-239782/)
   · [Motorola force-reboot page](https://en-us.support.motorola.com/app/answers/detail/a_id/166967)

After any return, verify Android **read-only** and privately:

- it boots to the expected build `T1RM33.1-110-17-8-2` (or 17-12 if the owner
  upgraded under strategy B);
- the active slot is unchanged;
- Magisk/root state is as expected (strategy A) or stock (strategy B);
- battery, charging, Wi-Fi, calls and USB behave normally;
- no unexpected reset reason or crash appears in Android's own logs.

If the normal path is unavailable, stop and use the owner's recorded escalation
(Motorola support or authorized service). Do not attempt a flash as
troubleshooting.

## Why each failure mode is expected to be recoverable

| Failure | Behaviour | Recovery |
|---|---|---|
| Image rejected by the bootloader | Nothing runs; device stays in the bootloader or returns to Android | Reset |
| U-Boot cannot find/verify the FIT | Error on the console; U-Boot CLI | 300 s inactivity reset |
| U-Boot memory check fails | `hang()` before relocation, no console | Forced restart |
| Linux panics or oopses | `panic=30 panic_on_oops=1` reboots after 30 s (if PSCI reset works) | Automatic |
| Linux hangs in an initcall | `initcall_debug` leaves the last initcall in ramoops | Forced restart, then read pstore on the next boot |
| Linux runs but USB never enumerates | No diagnostics, device otherwise idle | Forced restart |
| Linux hangs hard | No Linux watchdog driver is bound (the DT node is firmware-reserved) | Forced restart |

The 300 s reset is verified in the U-Boot source (`bootretry=300`,
`CONFIG_BOOT_RETRY_TIME`, `CONFIG_RESET_TO_RETRY`, `bootdelay=-2`); its
behaviour on this firmware is **not** observed. A forced restart is likewise
unverified on this unit.

## Host monitoring

Use [host monitoring](host-monitoring.md): stop ModemManager, run
`scripts/host/acm-log.py` with `--reconnect` and a private log path, and
identify each stage by USB ID (`18d1:4ee0` U-Boot, `1d6b:0104` Linux).

## Open uncertainties

Resolved offline: artifact contents, memory placement, storage-driver absence,
U-Boot timeout logic, kernel cmdline and panic policy, USB controller mode and
PHY driver presence.

Requires hardware: ABL acceptance of the image, ABL's load addresses, whether
the firmware watchdog fires, USB enumeration and timing, forced-restart
behaviour, Android's post-reset state, and thermal behaviour.
