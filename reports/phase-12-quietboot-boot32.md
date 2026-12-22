# Phase 12: quiet boot console, boot-32 (berlna)

Operation record for flashing boot-32 to `boot_b`. Follows
[phase-12-bootanim-boot31.md](phase-12-bootanim-boot31.md) and reuses the procedure,
gates and recovery of [phase-12-voice-boot29.md](phase-12-voice-boot29.md) as amended
there, with boot-32 as the candidate and boot-31 (running now) as the rollback.

## Problem

On boot-31 the owner sees the Motorola logo, then about a second of kernel console text,
then the Denial boot animation. The device tree's `bootargs` print every kernel message
on the framebuffer console (`loglevel=7 console=tty0`), and the console takes the screen
from the bootloader's image as soon as it binds, before the early userspace starts the
animation. The kernel also shows the Linux boot logo (`CONFIG_LOGO=y`).

## Change

Kernel `devices-29-berlna` (linux-perpetua `3ca482126`, on boot-31's `8c016feab`),
patch `0048`:

- `sm7325-motorola-berlna.dts` `bootargs`: `loglevel=7` -> `loglevel=3`: only critical,
  alert and emergency messages (priorities 0-2) reach the screen; **ordinary errors
  (priority 3) do not**. The log buffer and journal keep every message; `console=tty0`
  stays. Chosen over `loglevel=4` on evidence: boot-31's normal boot logs 47 kernel
  messages at error level or worse (0 critical), all known and harmless (smem DRAM info,
  WLED short IRQ, erofs probes of other partitions, Bluetooth, dwc3, va_macro, DPU without
  GPU), four of them at ~3.3 s before the animation starts; at `loglevel=4` they would
  bring the text back.
- `devices/berlna/kernel.config`: `CONFIG_FRAMEBUFFER_CONSOLE_DEFERRED_TAKEOVER=y` (the
  framebuffer console replaces the dummy console only when text is printed, leaving the
  bootloader's image in place until then) and `# CONFIG_LOGO is not set`.

Deferred takeover only changes when fbcon binds. **Accepted residual (review M2):** fbcon
may not exist yet when the animation starts, so its unbind finds nothing; if anything
later prints to the console (a systemd status line for a slow or failed unit, a
critical kernel message), fbcon takes over and its text can show over the animation, and
it then stays bound under Denial (as on boot-30, harmless). Cosmetic; deferral cannot
guarantee the Motorola image survives the display driver's start either. The rescue's
fastboot draws its own screen.

**Verified on host:** build 0 warnings; `devices/check berlna` passes; `.config` differs
from devices-28 only in those options (and `LOGO`'s dependent symbols); the decompiled
DTB differs only in the `bootargs` line; module set identical by name. boot-32 vs boot-31:
ramdisk identical (the boot-31 ramdisk); kernel is the devices-29 `Image`; the tail has
the same file set, its non-module files differ only in `config`, `modules.builtin.modinfo`
(release string) and `System.map` (logo symbols gone); modules differ by release
(vermagic), as for every kernel build.

## Persistent effects

`boot_b` only. No firmware, partition, userdata or configuration change.

## Artifacts

| Item | Value |
|---|---|
| boot-32.img | `55821404e3858f2ed4f361085686f3abe8bf1fa6c4ad17d3a5b86ef867c2c7ea`, 100663296 bytes |
| Rollback boot-31.img | `5fc1a0480b5999b767854bf9d736257d29570773f56bb5e8c9d728d33bed9a38` (running now) |
| Older rollback boot-30.img | `d4049c7b276ed6012580450cc14c7ecd2320dd13eb949ef8e8d07bb20a0e56ee` |

## Procedure

As boot-31's record, with `uname -r` = `7.3.7-devices28-berlna` before and
`7.3.7-devices29-berlna` after, and `sha256sum boot-32.img` matching above. Then: the
owner watches the boot (expected: Motorola logo, then the Denial animation, no text);
`cat /proc/cmdline` shows `loglevel=3`; `berlna-update --health` passes; no failed units.

## Abort and recovery

As boot-31's record, with boot-31 as the rollback: an uncertain `fastboot flash` stays in
the bootloader for a reflash with fresh approval; no SSH after 3 min, a rescue screen, a
boot loop or a wrong display goes back through the hardware bootloader (Power, then
Volume Down + Power) and a separately approved flash of boot-31. SSH is for diagnosis
only. **Diagnosability (review M1):** with `loglevel=3` a failed boot may show no kernel
error on the screen (only priorities 0-2). The rescue screen, the journal of the next good
boot (or `boot-31` rolled back), and SSH over USB if it comes up still show them; for
on-screen errors, `loglevel=4` is the alternative (a new image and review).

## Reviews

- Codex CLI (GPT-6) on `55821404...c2c7ea`: **READY TO REQUEST OWNER APPROVAL**
  (`~/denial-berlna-out/codex-review-quietboot-boot32.txt`). No critical or high
  findings; image comparison passes (ramdisk identical to boot-31's, kernel and DTB equal
  to the devices-29 release, DTB differs by one byte `7`->`3`, modules differ only in
  `.modinfo` release and build-id). Medium M1: the record said errors stay visible at
  `loglevel=3`; they do not (corrected above; owner to accept). Medium M2: deferred
  takeover can race the animation's console unbind (accepted above as cosmetic). No
  operation authorized by the review.

## Result (2026-12-21)

Owner approved boot-32 `55821404...c2c7ea`. Preflight passed (one device, serial match,
berlna, flashing_unlocked, slot b bootable, boot_b 0x6000000, image hash; chg-skin
25.4 C, battery 93 %). Flash OKAY (4.3 s); SSH after ~30 s.

- `7.3.7-devices29-berlna`, `boot_b` = boot-32, `loglevel=3`, no failed units,
  `berlna-update --health` all pass, call volume 2.
- **Display: worse than boot-31.** The owner saw console text throughout and the animation
  broken up by lines. Kernel log: fbcon deferred at 3.240 s, `/init` ran at 3.252 s (the
  animation starts first thing), fbcon took over at 3.255 s, after the animation had
  looked for a framebuffer console to unbind and found none (review M2, observed on the
  first boot). The console then stayed bound (vtcon1 bind 1) and systemd's status lines
  (`ShowStatus=yes`, no `quiet`) drew over the animation. On boot-31 fbcon bound at
  3.620 s, before `/init` at 3.634 s, so the animation unbound it.
- Shutdown before this flash had hung on `berlna-mtp.service` (umtprd never exited after
  SIGTERM, following a USB read error); `TimeoutStopSec=5` added to the unit.

Next: boot-33 drops deferred takeover (fbcon binds before `/init`, as on boot-31) and keeps
`loglevel=3` and no logo, with `vt.global_cursor_default=0` and `systemd.show_status=error`.
