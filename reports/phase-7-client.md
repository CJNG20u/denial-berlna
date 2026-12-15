# Phase 7 GTK sizing and repeated launches

**Verified locally** against `957749a` plus the test changes here. All
runs used the same prebuilt 306-package ARM64 archive (SHA-256
`5c9407cc2776a5873a95c05badd9999fd87d5e125d49a0c11d712b50d5a01baa`),
the official Denial Mobile compositor, Bochs scanout and Mesa llvmpipe
in QEMU. The panel stayed at 1080×2460, portrait, 2.75×. The original
303-package root and hardware overlays were unchanged.

## Two different ways to clip an entry dialog

**Verified control.** At the default mobile app scale the Wayland trace
reported a preferred scale of 495/120 and bounds of 262×565 logical pixels.
Zenity requested 300×252 excluding its shadows. Neither disabling fractional
scale negotiation for the GTK client nor changing its padding made the
content fit. The exploratory run passed its original 37 checks, but later
screenshots sometimes showed the home screen despite a Wayland buffer
attachment. That result alone cannot establish visible application launch.

**Verified source.** Denial seeds a 1.5× application multiplier in
[settings.rs](https://github.com/denialwm/denial/blob/bff99b71668d78f6d4c0665a8b4d825640a3cf39/compositor/src/bin/deniald/settings.rs)
and applies it per connection in
[app_scale.rs](https://github.com/denialwm/denial/blob/bff99b71668d78f6d4c0665a8b4d825640a3cf39/compositor/src/bin/deniald/wayland_frontend/app_scale.rs)
(main, bff99b71668d78f6d4c0665a8b4d825640a3cf39).

**Verified intermediate run.** A minimal settings file in the disposable
guest set apps.scale to 1.0 and the display idle timeout to 900 seconds.
The preferred scale became 330/120 and the bounds grew to 393×847.
All six recorded geometries fit those bounds. The screenshots still
showed cropped buttons and the focus outline touched both panel edges.
The new pixel check detects this second failure. Geometry checks alone
would have missed it.

**Verified memory in that run.** Before the first launch deniald RSS was
511,276 KiB. After the first exit it was 653,584 KiB, after the sixth
652,852 KiB and after 30 seconds idle 652,536 KiB. The compositor
kept its PID and returned to 120 open descriptors after each exit.
The first cycle included the software keyboard. Later cycles repeated
launch and termination only. The observed increase did not repeat at
the same rate. Its cause and longer-term behavior remain unresolved.

## Reproduction

Run `PHASE7_ONLY=graphics PHASE7_SOAK=1 tests/check-rootfs-transfer.sh`
with the [Phase 7 prerequisites](phase-7-graphics.md). Omit PHASE7_SOAK
for one interactive cycle. The optional run samples guest MemAvailable,
deniald RSS, anonymous RSS and open descriptors in samples.csv. The
failure test deliberately terminates the compositor only after sampling.
Use `python3 -I -B tests/test-graphical-geometry.py` for offline fixtures.

## Portrait fixture

**Verified change.** The GTK test process now uses its own XDG_CONFIG_HOME
with a minimum window height of 800 logical pixels. Wayland recorded a
300×800 content rectangle. The runner checks both the content bounds
and the focused entry's blue outline in each screenshot. It taps midway
between the top and bottom borders, instead of assuming a fixed row.
The [entry screenshot](phase-7-screens/portrait-client.png) shows both
action labels. The [keyboard screenshot](phase-7-screens/portrait-keyboard.png)
shows the input panel. GTK reported surrounding text "s" after the key tap.

**Limitations.** These checks depend on the pinned GTK theme and client.
A different focus color or layout can invalidate the pixel test. Only
Zenity received the CSS override. The test's seeded Denial settings also
bypass the creation of a fresh default document, so this measures a
configured user session. Other apps, physical touch and Adreno remain
unverified. The first portrait run terminated with status 143 during
cycle two. No cause was established from the logs.

## Final portrait run

**Verified** with the six-cycle command above. All 46 checks passed.
deniald was active at 86 s and the first sampled home frame appeared
at 120 s from QEMU launch. All six launches passed the geometry and
visible-edge checks. The same compositor process survived to 278 s,
including the idle sample. After deliberate termination, systemd
restarted it, a Wayland socket appeared and the VM powered down cleanly.

| Sample | Guest available KiB | deniald RSS KiB | Anonymous RSS KiB | Open descriptors |
|---|---:|---:|---:|---:|
| Before launch | 1,506,044 | 515,280 | 389,236 | 120 |
| Exit 1 | 1,405,688 | 633,212 | 506,140 | 120 |
| Exit 2 | 1,353,212 | 683,148 | 556,076 | 120 |
| Exit 3 | 1,352,216 | 682,700 | 555,628 | 120 |
| Exit 4 | 1,344,432 | 683,460 | 556,388 | 120 |
| Exit 5 | 1,359,544 | 682,752 | 555,680 | 120 |
| Exit 6 | 1,350,904 | 682,396 | 555,324 | 120 |
| Idle 30 s | 1,351,032 | 682,596 | 555,524 | 120 |

**Verified observation.** Exit samples 2–6 span 1,064 KiB of RSS.
Idle RSS remained 167,316 KiB above baseline. This short test cannot
distinguish caching from a leak. No physical performance claim follows.

**Verified evidence.** Six offline geometry tests passed. The 105
private files under `$OUT_DIR/phase7-client.xujJ2Dnk` passed
`sha256sum -c --quiet SHA256SUMS`. Subdirectory suffixes 7XPwQumi,
78bexkCP, Ji9gYr3W and PuDUVFCE identify the control, intermediate,
interrupted and final runs respectively.
