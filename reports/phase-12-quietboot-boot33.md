# Phase 12: quiet boot console, boot-33 (berlna)

Operation record for flashing boot-33 to `boot_b`. Follows
[phase-12-quietboot-boot32.md](phase-12-quietboot-boot32.md) and reuses the procedure,
gates and recovery of [phase-12-bootanim-boot31.md](phase-12-bootanim-boot31.md), with
boot-33 as the candidate and boot-31 as the rollback (boot-32, running now, works except
for the display regression this removes; it is not a rollback target).

## Problem

boot-31: a second of kernel text (`loglevel=7` on the framebuffer console) before the
animation. boot-32 hid the kernel text but deferred the framebuffer console's takeover,
which then happened 2.4 ms after the kernel ran `/init` (which starts the animation first): the animation found no
console to turn off, fbcon stayed on the screen and systemd's status lines drew over
the animation (owner: "the whole linux terminal", the animation "making lines").

## Change

Kernel `devices-30-berlna` (linux-perpetua `fd7bc375d`, on boot-32's `3ca482126`), patch
`0049`. Against boot-31's kernel (devices-28) the net change is:

- `bootargs`: `loglevel=7` -> `loglevel=3`, plus `vt.global_cursor_default=0` (no blinking
  cursor on the console) and `systemd.show_status=error` (systemd writes status to the
  console only for failures). `console=tty0` stays.
- `# CONFIG_LOGO is not set` (no Linux logo on the console).
- Deferred takeover is **off** again (as in boot-31 and in Denial's phones): with a successful
  initial display probe, fbcon binds synchronously while the built-in display drivers
  register, before the kernel runs `/init`, so the
  animation finds it and turns it off. boot-31's log: fbcon 3.620 s, `/init` 3.634 s.

Expected on screen: Motorola logo; fbcon clears to black when it binds (no text at
`loglevel=3` unless a critical message, no cursor); the Denial animation from `/init` on;
Denial.

**Diagnosability (as boot-32's record):** only kernel messages of priority 0-2 reach the
screen; ordinary errors (47 harmless ones per normal boot) go to the log only. systemd
shows failures on the console only while it is bound, which the animation prevents until
Denial. The rescue, the journal and SSH help only conditionally: a failure before
userspace may never reach the persistent journal, and the rescue shows its own reason,
not the suppressed kernel messages.

**Verified on host:** build 0 warnings; `devices/check berlna` passes; `.config` differs
from devices-28 only in `CONFIG_LOGO` and its dependents; the decompiled DTB differs only
in the `bootargs` line; module set identical by name. boot-33 vs boot-31: ramdisk
identical; kernel is the devices-30 `Image`; tail file set identical, non-module files
differing only in `config`, `modules.builtin.modinfo` (release) and `System.map`.

## Persistent effects

Replacement of `boot_b` only (its kernel, embedded module filesystem and AVB metadata). No firmware, partition, userdata or configuration change.

## Artifacts

| Item | Value |
|---|---|
| boot-33.img | `bdad4c9517fbcb7bfa09406733152046d24bc4d3be0211f17d96d279f0677f82`, 100663296 bytes |
| Running boot-32.img | `55821404e3858f2ed4f361085686f3abe8bf1fa6c4ad17d3a5b86ef867c2c7ea` |
| Rollback boot-31.img | `5fc1a0480b5999b767854bf9d736257d29570773f56bb5e8c9d728d33bed9a38` |

## Procedure

As boot-31's record, with `uname -r` = `7.3.7-devices29-berlna` before and
`7.3.7-devices30-berlna` after, and `sha256sum boot-33.img` matching above. Then: the
owner watches the boot; kernel log shows `Console: switching to colour frame buffer
device` before `Run /init`; `/sys/class/vtconsole/vtcon1/bind` reads 0 under Denial;
`/proc/cmdline` has the new arguments; `berlna-update --health` passes; no failed units.

## Abort and recovery

As boot-31's record, with boot-31 as the rollback: an uncertain `fastboot
flash` stays in the bootloader for a reflash with fresh approval; no SSH after 3 min, a
rescue screen, a boot loop or a wrong display goes back through the hardware bootloader
(Power, then Volume Down + Power) and a separately approved flash. SSH is for diagnosis
only.

## Reviews

- Codex CLI (GPT-6) on `bdad4c95...77f82`: **READY TO REQUEST OWNER APPROVAL**
  (`~/denial-berlna-out/codex-review-quietboot-boot33.txt`). Verified the fbcon path
  (msm_kms -> DRM fbdev client -> register_framebuffer -> fbcon takeover, synchronous with
  deferral off; `/init` after async init), the boot arguments, artifact identity
  (ramdisk identical across boot-31/32/33, kernels and DTBs match releases, AVB hashes).
  No critical or high findings. M1 (conditional diagnostics) and L1/L2 (record precision,
  boot-31 as sole rollback) corrected above; M2 (a late framebuffer registration or failed
  unbind remains possible, best effort as on boot-31) accepted. No operation authorized.

## Result (2026-12-21)

Owner approved boot-33 `bdad4c95...77f82`. Preflight passed (one device, serial match,
berlna, flashing_unlocked, slot b bootable, boot_b 0x6000000, image hash; chg-skin
28.6 C, battery 94 %). Flash OKAY (4.3 s); SSH after ~20 s.

- `7.3.7-devices30-berlna`, `boot_b` = boot-33, cmdline has `loglevel=3`,
  `vt.global_cursor_default=0`, `systemd.show_status=error`.
- fbcon took the screen at 3.320 s, before `/init` at 3.332 s; under Denial vtcon1
  (frame buffer) bind=0, so the animation unbound it.
- `berlna-update --health` all pass, no failed units, call volume 2.
- **Owner: "beautiful it worked"**: Motorola logo, then the Denial animation, no text.
