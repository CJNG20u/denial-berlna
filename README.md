# Denial for the Motorola edge 2021 (berlna)

A native Linux port of [Denial Mobile](https://denialwm.org/mobile/) to the
**Motorola edge (2021), model XT2141-2** (codename **berlna**, Snapdragon
778G / SM7325), on a mainline [Linux Perpetua](https://github.com/denialwm/linux-perpetua)
kernel. You can use it as a daily phone: calls, texts, mobile data, GPS,
the fingerprint reader and the camera work, with the Play Store for Android
apps.

**[⬇ Download and install: release v1.1](https://github.com/CJNG20u/denial-berlna/releases/tag/edge2021-v1.1)**

This project isn't affiliated with Motorola, Qualcomm or the Denial
project.

> **⚠ Use at your own risk.** Installing this erases your phone and replaces
> its software. This is a community port provided **as is, without any
> warranty**. The author is **not responsible** for bricked or damaged
> phones, lost data, or any other problem that results from installing or
> using it. If you aren't comfortable with that, don't install it.

## Supported phone

| | Supported |
|---|---|
| Phone | **Motorola edge (2021)**, codename **berlna** |
| Model number | **XT2141-2** (US retail, unlocked: `berlna_global`, channel `retus`) |
| Android build before installing | **Android 13, T1RM33.1-110-17-8-2** |
| Bootloader | **unlocked** (Motorola's official unlock) |
| Tested network | Verizon (US): data, VoLTE calls and SMS |

**Not supported:** the XT2141-1 or any other model number, the Motorola
edge 20 / edge (2022) / edge+, locked bootloaders, and other Android builds.
(T1RMS33.1-110-17-12 is accepted by the installer but not tested.) Check
your model and build in Settings > About phone before installing. The
[release page](https://github.com/CJNG20u/denial-berlna/releases/tag/edge2021-v1.1)
explains how.

## Install

Everything is on the [release page](https://github.com/CJNG20u/denial-berlna/releases/tag/edge2021-v1.1):
download the 12 files and Google's platform-tools, and run `install.bat` on
Windows (or `./install.sh` on Linux or macOS) twice. It takes about 15
minutes and **erases the phone**. The installer checks the phone and the
files before writing anything.

The installer writes only Denial's boot image and the system (about 6.8 GB).
The root grows to fill the storage at first start. The phone keeps its own
Motorola firmware, which is read from its own partitions at every start.
None of it is copied into this repository or the release.

### After installing: get the latest fixes

The phone updates itself with Denial's packages through `sudo berlna-update`.
Fixes made since the release need one extra step, once. Open Terminal on the
phone, with Wi-Fi or mobile data on, and run:

```
curl -fsSL https://raw.githubusercontent.com/CJNG20u/denial-berlna/main/denial/phonewave/devices/berlna/rootfs-extras/update/get-fixes | sudo sh
sudo berlna-update
```

Type your PIN when asked, and `y` to update. The first run builds the phone's
calls-and-texts service with its fixes, which takes about 15 minutes; leave
the phone plugged in to a charger.

Fixed since v1.1: `berlna-update` now builds on a freshly installed phone,
and the GPS fix follows Denial's newer calls-and-texts service (2026-12-22).

## What works

| Area | Status |
|---|---|
| Display, touch, GPU acceleration (Adreno 642L) | ✅ Works |
| Calls: earpiece, loudspeaker, microphone, no echo | ✅ Works (VoLTE) |
| SMS, receiving and sending | ✅ Works |
| Mobile data (4G) | ✅ Works |
| GPS | ✅ Works, first fix about 11 s after start-up |
| Wi-Fi | ✅ Works |
| Bluetooth | ✅ Works (Bluetooth audio not tested) |
| Fingerprint reader | ✅ Works (unlock) |
| Cameras | ✅ Main and depth cameras work · ❌ ultrawide and front cameras need drivers |
| Flashlight, vibration, sensors | ✅ Works |
| Notification and ringtone sounds | ✅ Works (berlna's own sounds) |
| Lock screen | ✅ PIN and fingerprint, with flashlight and camera shortcuts |
| USB file sharing (MTP) | ✅ Works |
| Suspend and wake-up for calls and texts | ✅ Works |
| Play Store and Android apps (Droidloom) | ✅ Works |
| Updates | ✅ `sudo berlna-update` keeps the phone's fixes across Denial updates |
| NFC | ❌ Off (it breaks suspend; needs a fix) |
| Alarms that wake the phone from sleep | ❓ Not verified yet |
| Wired headset | ❓ Not tested |

## For developers

- **Build the release yourself:**
  [`denial/phonewave/devices/berlna/image/build-image`](denial/phonewave/devices/berlna/image/build-image)
  (the system) and
  [`boot/build-boot.sh`](denial/phonewave/devices/berlna/boot/build-boot.sh)
  (the boot image). The berlna changes are in
  [`image/berlna-layer`](denial/phonewave/devices/berlna/image/berlna-layer).
- **Installer:** [`denial/phonewave/devices/berlna/release/`](denial/phonewave/devices/berlna/release/).
- **Kernel patches:** [`kernel/perpetua/`](kernel/perpetua/).
- **Patched services:** dmail (modem) and callaudio in
  [`denial/phonewave/services/`](denial/phonewave/services/).
- **Device files:** sounds, lock screen, USB and updates in
  [`denial/phonewave/devices/berlna/`](denial/phonewave/devices/berlna/).
- **Building and handoff:** [docs/BUILDING.md](docs/BUILDING.md).
- **How the release was built, reviewed and installed:**
  [reports/phase-13-prerelease-install.md](reports/phase-13-prerelease-install.md).

## History

The port began as read-only research on 2026-12-13: no native Linux for
berlna existed. Then came a RAM-only first boot, then the display, touch
and GPU (boot #17), then persistent installation, then the modem, calls
and GPS. Earlier phase reports and research documents are in
[`reports/`](reports/) and [`docs/`](docs/). The
[progress log](reports/phase-4-progress.md) covers every boot. Some early
documents describe the project's research stage and its safety rules at
the time. They are kept as a record.

## Rules for contributors and AI agents

See [AGENTS.md](AGENTS.md). In short: no device modification without the
owner's approval of each operation, no agent approves its own risky
operations, and no personal identifiers or proprietary firmware in the
repo.

## License

Referenced upstream projects keep their own licenses (Linux: GPL-2.0;
Denial: see upstream). The berlna notification and ringtone sounds are
generated by [`make-sounds.py`](denial/phonewave/devices/berlna/rootfs-extras/sounds/make-sounds.py)
and are public domain.
