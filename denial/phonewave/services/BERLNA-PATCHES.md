# Patched phonewave services on berlna

The phone runs two phonewave packages built from phonewave `3567e4b` with
the patches beside this file. A Denial update would replace them with
unpatched builds, so `devices/berlna/rootfs/etc/pacman.d/berlna-hold.conf`
holds both (`IgnorePkg`); `/etc/pacman.conf` includes it from `[options]`,
on the line after `Include = /etc/pacman.d/phonewave-noextract.conf`.

| Package | Patches | What they fix |
|---|---|---|
| dmail | `modem/dmail/0001`–`0004` | IMS bearer on the IMS-APN profile; SMS over IMS (Verizon has no CS domain), IMS first; GPS starts from the last fix |
| callaudio | `audio/callaudio/0001` | call volume kept across boots |

## Build

From the service's directory at phonewave `3567e4b` (or a newer upstream,
after rebasing the patches):

    git am <this repo>/denial/phonewave/services/<group>/<service>/*.patch
    make && make check
    make install DESTDIR=<rootfs>

dmail's tests: 173 pass with 0001–0004. On the phone the builds were made
natively (aarch64) with rustup's stable toolchain.

## Also on the phone, not packaged

- `devices/berlna/rootfs/etc/systemd/system/dmail.service.d/berlna-stop-before-rmtfs.conf`:
  dmail stops before rmtfs/tqftpserv; power-off no longer waits ~8.5 s.
- `devices/berlna/rootfs/etc/wireplumber/wireplumber.conf.d/61-berlna-call-sink-running.conf`:
  call sinks keep running, so speakerphone has audio.
- `services/audio/ucm/ucm2/Qualcomm/sm7325/berlna/{HiFi,VoiceCall}.conf` and
  `conf.d/sm7325/Motorola-Edge-2021.conf`: the Voice Call verb; the earpiece's
  WCD SoundWire ports (`HPHL Switch`, `CLSH PA Switch`).
- State, owner data, not to ship in an image: `/var/lib/dmail/last-position`,
  `~xphone/.local/state/callaudio/volume`.

`berlna-update` (devices/berlna/rootfs-extras/update/) does this. By hand:
before taking an update of either package, rebuild it on the new upstream
with the patches, install, then test calls (earpiece, speaker), SMS, data and
a GPS fix.

## On the phone (dev system)

rustup's stable toolchain (/root/.rustup, /root/.cargo, ~640 MB) stays for
these rebuilds; the patched sources are /root/dmail-build and
/root/callaudio-build (build output removed). cmake was removed on 2026-12-21
(x265 compat library already built). Leave all of these out of the final image.
