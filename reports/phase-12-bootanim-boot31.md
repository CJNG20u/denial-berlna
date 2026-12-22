# Phase 12: boot animation, boot-31 (berlna)

Operation record for flashing boot-31 to `boot_b`. Follows
[phase-12-earpiece-boot30.md](phase-12-earpiece-boot30.md) and reuses the procedure,
gates and recovery of [phase-12-voice-boot29.md](phase-12-voice-boot29.md), with boot-31
as the candidate and boot-30 (running now) as the rollback.

## Change

The owner asked for a Denial boot splash. Denial's upstream now ships one: phonewave
`image/fastboot/boot-animation.c` (phonewave `0e793453f0e4`, MIT), a static program the
early userspace starts first. It draws the animated Denial logo on `/dev/fb0` (the
bootloader's framebuffer, then the display driver's) until a DRM master holds the
display, then leaves; SIGTERM from the rescue stops it, and after two minutes without
Denial it ends by itself and gives the text console back.

boot-31 is boot-30 with that program in the ramdisk and two additions to its `init` (16
lines with comments)
(`denial/phonewave/devices/berlna/boot/ramdisk/`): start it after the init's output moves
to `/dev/kmsg`; at the top of `rescue()`, before fastboot draws, send it SIGTERM and wait
at most 2 s (20 x 100 ms, until it is gone or a zombie), then SIGKILL it without waiting,
so a process stuck in the display driver cannot hold the rescue back. Upstream waits
without a bound. One berlna change to the C source: `attach()` also requires
`line_length >= (xres + xoffset) * bytes per pixel`, as rows are drawn from `xoffset` on.
Upstream's other new init code (boot-update trials, `phonewave-boot`) is not taken.

**Source review:** all 874 lines of upstream's source read (875 with the berlna change). System access: `/dev/fb0` (read/write, pixel
writes, `FBIOBLANK` unblank, palette probe `FBIOGETCMAP`/`FBIOPUTCMAP` to detect a DRM
master), `/sys/class/vtconsole/vtcon*/name` and `bind` (framebuffer console off while it draws, back
on when it leaves without a DRM master), the FIFO `/run/boot-animation` (mode 0666, a
request to end; removed when done), its diagnostics through the inherited stderr
(`/dev/kmsg`). No exec, network, other files or persistent writes.

**Best effort, accepted (review M1):** it treats palette errors other than `EBUSY` and
`ENODEV` as "no DRM master" and may draw; it gives the console back only when it can tell
no DRM master holds the display, and exits without that on an allocation failure; after a
DRM master holds the display it leaves the console off, as intended under Denial. So a
blank screen or a hidden console is possible during boot; SSH over USB and the bootloader
do not depend on it.

**Verified on the phone:** the stop logic, run with the ramdisk's own busybox: a child
that exits on SIGTERM is gone after ~100 ms; one that ignores it is killed after 2.1 s
(nominally 2 s plus scheduling) and the shell goes on. A process in an uninterruptible
driver sleep was not simulated: the init no longer waits for it, but it may not die at once.

**Verified on host:** built with upstream's flags (`aarch64-linux-gnu-gcc -static -O2
-Wall -Wextra -Werror ... -lm`), no warnings. boot-30 vs boot-31: kernel identical
(sha256 prefix `fab56cdd2b4bbf04`); ramdisk differs only by `bin/boot-animation` and
`init` (extracted trees compared); boot tail (modules, firmware, units) identical in
contents, files, modes and sizes. The erofs bytes differ only in rebuild metadata
(checksum, UUID); the tail starts 479232 bytes later (larger ramdisk), and the embedded
AVB hash footer is regenerated consistently (as for every boot image built here).

**Verified on the phone (boot-30):** the binary run under Denial exits 0 after ~256 ms
(DRM master held), removes its FIFO and leaves the framebuffer console bound.

The installed denial-session (phonewave-system 2026.12.17) predates the request that
plays the animation's end, so on this system it ends when Denial takes the display
(a 0.25 s polling threshold, not a guaranteed deadline), without the end sequence.

## Persistent effects

`boot_b` only. Kernel, modules, firmware, rootfs and configuration unchanged.

## Artifacts

| Item | Value |
|---|---|
| boot-31.img | `5fc1a0480b5999b767854bf9d736257d29570773f56bb5e8c9d728d33bed9a38`, 100663296 bytes |
| boot-animation (static aarch64) | `2ebb50236c3264101c7de36c006e50bd3d2be544af072b8f2d00f845b415160d`, from source `1bd83d70...09b1` |
| ramdisk (boot-31) | `~/denial-berlna-out/p12-boot31/ramdisk.lz4` |
| Rollback boot-30.img | `d4049c7b276ed6012580450cc14c7ecd2320dd13eb949ef8e8d07bb20a0e56ee` (running now) |
| Older rollback boot-29.img | `9ad95442fb78f6d0587f5fd6719d8964bffaf8ee6bcfbfd346f4fab28d7fbe49` |

## Procedure

As boot-29's record, steps 1-5, with `uname -r` = `7.3.7-devices28-berlna` both before
and after, and `sha256sum boot-31.img` matching above. Then check: the owner sees the
logo animation during boot; Denial's lock screen appears; `journalctl -b -k` has no
`boot-animation:` error; `/sys/class/vtconsole/vtcon1/bind` reads 0 under Denial (the
console stays off once a DRM master holds the display); no failed units; calls, data,
SMS as before.

## Abort and recovery

As boot-29's record, with boot-30 as the rollback:

- `fastboot flash` errors, hangs or is interrupted (completion uncertain): do not
  reboot; the bootloader does not depend on boot_b and stays in fastboot. Report, then
  with fresh owner approval flash boot-30 (or retry boot-31) and verify by booting.
- No SSH after 3 min, rescue screen, boot loop, or a display that stays wrong: the
  primary path is the **hardware bootloader**: owner holds Power until it restarts, then
  Volume Down + Power (independent of boot_b), and flash boot-30 to boot_b. **That
  rollback is a separate write needing its own owner approval.**
- SSH over USB, if it comes up, is for diagnosis only: the running system mounts
  boot_b's tail at /usr/lib/modules, so boot_b is not rewritten from it.

## Reviews

- Codex CLI (GPT-6), first candidate `c920c0fb...f4ed`: **NOT READY**
  (`~/denial-berlna-out/codex-review-bootanim-boot31.txt`). High: H1 the rescue waited for
  the animation without a bound; H2 the recovery named SSH and the rescue rather than the
  hardware bootloader. Medium: M1 console hand-back best effort; M2 stride check without
  `xoffset`. Low: record precision. Image comparison passed.
- Rebuilt with the bounded stop, the stride check and this record's corrections.
  Codex CLI (GPT-6) re-review on `5fc1a048...9a38`: **READY TO REQUEST OWNER APPROVAL**
  (`codex-review-bootanim-boot31-r2.txt`): H1, H2, M2 resolved, M1 accepted, L1
  substantially resolved (wording fixed here). No new blocking findings. Residual risk:
  display hand-off failure or a hidden console during boot; no hard-brick mechanism found.
  No operation authorized by the review.

## Result (2026-12-21)

Owner approved boot-31 `5fc1a048...9a38`. Preflight at 20:0x: one fastboot device, serial
match, product berlna, flashing_unlocked, current-slot b, slot-unbootable:b no,
boot_b 0x6000000, image hash match; battery 92 %, chg-skin 25.7 C (after cooling from
34 C off the charger). `fastboot flash boot_b` OKAY (4.3 s), reboot; SSH after ~15 s.

- `uname -r` 7.3.7-devices28-berlna; `boot_b` sha256 `5fc1a048...`; no failed units.
- No `boot-animation:` error in the kernel log; /run/boot-animation gone; framebuffer
  console unbound under Denial (vtcon1 bind 0), as designed.
- `berlna-update --health`: all checks pass (dmail, VoLTE, data, callaudio, Voice Call
  profile, berlna files, hold). Call volume still 2 after the reboot (callaudio 0001).
- Owner: Motorola logo, then about a second of kernel console text, then the Denial
  logo animation, then Denial. The text is the kernel's console output before the init
  starts the animation.
