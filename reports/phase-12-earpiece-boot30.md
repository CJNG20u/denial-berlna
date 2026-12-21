# Phase 12: earpiece, boot-30 (berlna)

Operation record for flashing boot-30 to `boot_b`. Follows
[phase-12-voice-boot29.md](phase-12-voice-boot29.md), whose procedure, gates and
recovery it reuses with boot-30 as the candidate and boot-29 as the rollback.

## Problem

On boot-29 the earpiece is silent, also outside calls (HiFi): the WCD9370 EAR PA
(`ANA_EAR` 0x80), the RX macro RX0 path (clock on, 48 kHz, unmuted, 0 dB, input RX0) and
the PCM all run, but the HPHL PDM watchdog interrupt fires within a second of every
earpiece start. `DIGITAL_PDM_WD_CTL0` reads 0x03 while playing.

## Change

Kernel `devices-28-berlna` (linux-perpetua `8c016feab`, on boot-29's `2fbe60cd5`),
patch `0047`: `wcd937x_codec_enable_ear_pa` arms the PDM watchdog with mask 0x17,
value 0x13 (HOLD_OFF, BIT(4)) and clears it under 0x17, as the same driver's HPHL PA
already does ("Watchdog on with HOLD_OFF (BIT(4)), as downstream") and as downstream's
EAR PA does (`techpack/audio/asoc/codecs/wcd937x/wcd937x.c`,
`wcd937x_codec_enable_ear_pa`: `PDM_WD_CTL0, 0x17, 0x13`).

**Verified on host:** build 0 warnings, `devices/check berlna` passes; module set and
DTB identical to devices-27; the boot-30 tail has boot-29's file set and differs only in
kernel files (modules, `modules.*`, `System.map`).

## Persistent effects

`boot_b` only. No firmware, partition, userdata or configuration change; the UCM and
WirePlumber files installed for boot-29 stay as they are.

## Artifacts

| Item | Value |
|---|---|
| boot-30.img | `d4049c7b276ed6012580450cc14c7ecd2320dd13eb949ef8e8d07bb20a0e56ee`, 100663296 bytes |
| Rollback boot-29.img | `9ad95442fb78f6d0587f5fd6719d8964bffaf8ee6bcfbfd346f4fab28d7fbe49` (running now) |
| Older rollback boot-28.img | `61e4efbac24f144152b77b5da09b7c27e8b5a72df9e2865a6066812ef31210a0` |

## Procedure

As boot-29's record, steps 1-5, with `uname -r` = `7.3.7-devices27-berlna` before and
`7.3.7-devices28-berlna` after, and `sha256sum boot-30.img` matching above. Then: a first
short, quiet earpiece beep (about -20 dBFS, 1 s) with the handset held away from the ear;
stop on unexpected noise, distortion, excessive output or heating. Only then normal-level
beeps at the ear and a call on the earpiece. The HPHL PDM watchdog count in
`/proc/interrupts` should not rise during earpiece playback (supporting evidence only; the
owner hearing it is the test).

## Reviews

- Codex CLI (GPT-6) on `d4049c7b...56ee`: **READY TO REQUEST OWNER APPROVAL**. Medium:
  HOLD_OFF's electrical behaviour under sustained PDM loss is inaccessible offline; the
  value matches the driver's HPHL PA and downstream's EAR PA. Low: start acoustic testing
  short, quiet and away from the ear (added above).

## Abort and recovery

As boot-29's record, with boot-29 as the rollback image (each rollback a separate
owner-approved write). If the earpiece misbehaves (noise, loud pop), stop playback and
report; flashing boot-29 back restores the previous behaviour.

## Result (2026-12-21)

- Flashed after cooling (chg-skin 20.4 C; an ath11k transmit queue stuck since 15:05 had
  failed every suspend for an hour and kept the phone warm; `nmcli radio wifi off/on`
  cleared it). `7.3.7-devices28-berlna` up, `PDM_WD_CTL0` reads 0x13 while playing.
- The watchdog still fired and the earpiece stayed silent: 0047 alone was not the fix
  (kept; it matches the HPHL PA and downstream). Cause: the WCD's own SoundWire data
  ports were never enabled. The codec's DP1 (HPH_L) channel enable read 0 while the
  master's ports ran; upstream enables slave ports through the `HPHL Switch` /
  `CLSH PA Switch` controls, as alsa-ucm-conf's wcd937x/wcd938x headphone sequences do.
- UCM fix (no reflash): HiFi and Voice Call `Earpiece` enable `HPHL Switch` (DP1, the
  PDM) and `CLSH PA Switch` (DP2, class-H control). With them: DP1/DP2 enabled, no
  watchdog interrupt, owner heard earpiece beeps; calls on the earpiece audible, crackle
  and distortion gone once the class-H port was on.
- Call volume set to 2 of 7 (callaudio `Volume`, -15 dB) at the owner's request.
  A single-mic ECNS TX topology (0x00010F71) tried for the far side's echo sounded worse
  and was reverted to `NONE`.
- Owner, next call: no echo for the far side any more (call volume 2 of 7, class-H port on,
  TX topology `NONE`). No echo canceller needed for now.
