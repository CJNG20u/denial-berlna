# Phase 12: call audio, boot-29 (berlna)

Operation record for flashing boot-29 to `boot_b`. Follows
[phase-12-modem-boot28.md](phase-12-modem-boot28.md); everything not named here is
unchanged from boot-28.

## Problem

On boot-28, calls connect (VoLTE, both directions) but carry no speech. The kernel has no
voice-call support: `CONFIG_SND_SOC_QDSP6_Q6VOICE` is off, the device tree declares no
ADSP voice services, and the card has no `Voice Call` UCM verb, so `callaudio.service`
waits for one forever ("waiting for a sound card with a "Voice Call" UCM verb").

## Change

Kernel `devices-27-berlna` (linux-perpetua `2fbe60cd5`, base boot-28's `41da30afb`):

- `0045` ASoC: qdsp6: q6voice: a `SEN_MI2S_RX Voice Mixer` (CS-Voice, VoiceMMode1), as
  the driver has for `PRI_MI2S_RX`, `RX_CODEC_DMA_RX_0` and `TERT_TDM_RX_0`.
- `0046` berlna device tree: the ADSP voice services `q6mvm` (`APR_SVC_ADSP_MVM`, with
  `q6voicedai`), `q6cvs`, `q6cvp` under the existing `apr` node, the same nodes and
  protection domain as `sm8350.dtsi`; a `VoiceMMode1` DAI link, last in the card so the
  media PCMs keep their numbers (VoiceMMode1 is PCM 6); and
  `CONFIG_SND_SOC_QDSP6_Q6VOICE=m` in `devices/berlna/kernel.config`.
- Stock routes calls the same way (`vendor/etc/audio/sku_yupik/mixer_paths.xml`):
  `voicemmode1-call` = `RX_CDC_DMA_RX_0_Voice Mixer VoiceMMode1` +
  `VoiceMMode1_Tx Mixer TX_CDC_DMA_TX_3_MMode1`; `voicemmode1-call speaker` =
  `SEN_MI2S_RX_Voice Mixer VoiceMMode1` + the same TX.

UCM (`services/audio/ucm`, installed on the phone separately from the flash):
`Qualcomm/sm7325/berlna/VoiceCall.conf` and its `SectionUseCase` in
`conf.d/sm7325/Motorola-Edge-2021.conf`. Earpiece + AMIC3 and Speaker + AMIC1 as
stock's `voice-handset`/`voice-speaker`; `CallPCM hw:,6`; `PlaybackVolume`
`VoiceMMode1 Playback Volume`, `CaptureSwitch` `VoiceMMode1 Capture Switch`. Every other
control it names exists on the running card (checked with `amixer -c0 controls`).

**Verified on host:** build 0 warnings, `devices/check berlna` passes; module set equals
devices-26 plus `snd-q6voice.ko.zst`; decompiled DTB diff against boot-28's is the four
voice nodes, the link and renumbered phandles; the boot-29 tail differs from boot-28's
only in kernel files (modules, `modules.*`, `config`, `System.map`), all modem files
identical.

## Persistent effects

- Flash: `boot_b` only. The kernel change is audio-only: no new firmware, no new
  partition access. q6voice opens ADSP voice sessions only while callaudio holds the
  voice PCM during a call.
- UCM install (a separate persistent userdata write, its own step below): creates
  `/usr/share/alsa/ucm2/Qualcomm/sm7325/berlna/VoiceCall.conf` (new) and replaces
  `/usr/share/alsa/ucm2/conf.d/sm7325/Motorola-Edge-2021.conf` (adds the `Voice Call`
  `SectionUseCase`). Neither file belongs to a package. Before the install, the current
  `Motorola-Edge-2021.conf` is copied to `/root/ucm-backup-boot28/`. **Flashing boot-28
  back does not undo it**; restore it as below. On boot-28 the verb would appear on a
  card without the voice controls, and callaudio would fail to switch to it during a
  call (no speech, as now).

## Artifacts

| Item | Value |
|---|---|
| boot-29.img | `9ad95442fb78f6d0587f5fd6719d8964bffaf8ee6bcfbfd346f4fab28d7fbe49`, 100663296 bytes |
| Rollback boot-28.img | `61e4efbac24f144152b77b5da09b7c27e8b5a72df9e2865a6066812ef31210a0` (running now) |
| Older rollback boot-27.img | `ea896c6e69da41ca331893cd5148a63a36bb9b9b31ab89c04a21db00ce5a3e45` |

## Procedure

1. Preflight (read-only, over SSH): battery > 60 %, board cool (chg_therm <= 30.5 C),
   `uname -r` = `7.3.7-devices26-berlna`, no failed units, dmail `registered` and
   `connected`. Same USB-C cable that carries the USB network link. Host `fastboot`
   37.0.0p1 (android-tools).
2. Owner powers off from Denial's power menu and holds Volume Down + Power.
3. Host, all must hold: `fastboot devices` shows exactly one device, whose serial
   matches the one recorded privately in earlier fastboot sessions; `getvar product` =
   berlna; `securestate` = flashing_unlocked; `current-slot` = b; `slot-unbootable:b` =
   no; `partition-size:boot_b` = 0x6000000; `sha256sum boot-29.img` matches above.
4. `fastboot flash boot_b boot-29.img`; on `OKAY`/`Finished`, `fastboot reboot`.
5. Wait up to 3 min for SSH at 10.77.71.2. Check: `uname -r` =
   `7.3.7-devices27-berlna`; `snd_q6voice` loaded; the five voice controls present;
   media sound plays; modem as on boot-28 (dmail registered/connected, rmtfs `-r -P`,
   containment drop-ins present).
6. UCM install (owner-approved with this operation): back up
   `Motorola-Edge-2021.conf` to `/root/ucm-backup-boot28/`; install both files
   (mode 0644, root); `alsaucm -c 0 list _verbs` lists `HiFi` and `Voice Call`;
   restart `callaudio` in the user session; it takes `org.callaudio`.
7. Owner call: earpiece, speaker, mute; journal of callaudio ("holding hw:0,6").

## Abort and recovery

- Abort before step 4 on any mismatch in step 3, or if the battery or temperature is
  out of range. Nothing is written then.
- `fastboot flash` errors, hangs or is interrupted (completion uncertain): do not
  reboot. The bootloader does not depend on boot_b and stays in fastboot. Report, then
  with fresh owner approval flash boot-28 (or retry boot-29) to boot_b and verify by
  booting. Unexpected bootloader responses: stop and report.
- No SSH after 3 min, rescue screen, or boot loop: owner holds Power until it restarts,
  then Volume Down + Power to the bootloader (independent of boot_b), and flash boot-28
  back. **That rollback is a separate write needing its own owner approval.**
- Audio misbehaves after step 6 (no media sound, ADSP crash loop, callaudio failing):
  restore the UCM (its own owner approval): delete `VoiceCall.conf` **and** copy
  `/root/ucm-backup-boot28/Motorola-Edge-2021.conf` back, so no `SectionUseCase` points
  at a missing file; restart callaudio. If the ADSP still misbehaves, flash boot-28
  (separate approval).
- The modem paths and their containment procedure are unchanged from boot-28's record.

## Reviews

- Codex CLI (GPT-6), first pass on `9ad95442...be49`: **NOT READY**.
  - H1 "callaudio does not implement CallPCM": it reviewed `ref-denial` callaudio
    (`16bd32b`). The installed `callaudio 2026.12.16.r9-1` contains `CallPCM`; phonewave
    `3567e4b` `services/audio/callaudio/src/service.rs` (`hold_call`) opens and
    prepares it in both directions from the switch to the voice profile until the
    switch back (README "The verb may name a `CallPCM`").
  - H2 this record: persistence, both-file restore, full preflight. Addressed above.
  - M1 competing mute: the Mic device no longer sets `VoiceMMode1 Capture Switch`;
    q6voice starts unmuted and only callaudio changes it.
  - M2 microphone slots: on Linux both ADCs arrive on SWR_MIC0 (patch 0018, Phase 11d
    verified both microphones record); the comment now says so.

## Result (2026-12-21)

- Codex re-review #2: **READY TO REQUEST OWNER APPROVAL**; owner approved; preflight passed
  after cooling (chg-skin 21.1 C); flashed, `7.3.7-devices27-berlna` up in about 20 s,
  `snd_q6voice` loaded, VoiceMMode1 PCM 6, modem unchanged. UCM installed with the backup.
- Uplink works (the far side hears the phone). The CVD 2.4 / CVP API 2 voice session starts.
- Speakerphone: silent until a sound played to the loudspeaker. A route change during the
  call prepares the new back end only for a running front end, and callaudio only prepares
  VoiceMMode1. Fixed with `rootfs/etc/wireplumber/wireplumber.conf.d/61-berlna-call-sink-running.conf`
  (the Voice sinks never suspend, as Denial does for the Pixel 6); owner confirmed the far
  side on the loudspeaker.
- **Open: earpiece silent**, also outside calls (HiFi). WCD9370 EAR PA and the RX macro RX0
  path are on, but the HPHL PDM watchdog interrupt fires within a second of every start:
  the codec gets no PDM data from the SoundWire RX port.
