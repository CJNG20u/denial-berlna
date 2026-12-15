# Phase 7 graphical integration in QEMU

See [the follow-up client test](phase-7-client.md) for the portrait GTK fixture and repeated memory measurements.

**Verified locally** on main at `9a6bd0b` plus this change. All timings
below are wall time under ARM64 TCG, with a 4 GiB guest. The two roots
answer different questions.

## What started after switch_root

**Verified** with `PHASE7_ONLY=phone tests/check-rootfs-transfer.sh`.
The existing 303-package root passed SHA-256, extraction and handoff.
Packing took 36 s. The probe completed 130 s from VM launch, including
40 s of observation. D-Bus, logind, the diagnostic home and cmp worked.
The guest reported 1,731 MiB used and 2,197 MiB available. The launcher
timed out on its configured Qualcomm display path and restarted once.
A running service during this retry would be a misleading readiness check.

**Verified** by comparing the two installed package lists and SHA-256 of
the binaries. The prebuilt 306-package emulation root uses Arch Mesa
26.3.1, its implicit layers and vulkan-swrast, plus llvm-libs, libedit
and lm_sensors. The other root uses the three Denial Mesa/Freedreno
packages. Both have Denial 0.7.3-1, identical deniald
(`c2f9bc1a5f78c837bbf0c86884e3864d5b45f1b7229cd2ac38527ebd59e935aa`)
and identical Flutter libapp.so
(`9a38e476ae60247fdfe78acd8cfa7aff9116e5fcea47977278e0f7511aeba64b`).

**Verified configuration.** The diagnostic overlay uses the
[Phonewave service](https://github.com/denialwm/phonewave/blob/16bd32bedfdd5fb07afd573dc296796d62df10e1/image/rootfs/usr/lib/systemd/system/denial.service)
(main, 16bd32bedfdd5fb07afd573dc296796d62df10e1) with a user drop-in.
The service opens a logind session on tty1 and runs denial-session
with the mobile profile. The emulation overlay selects Virtual-1,
normal portrait, scale 2.75. Bochs provides KMS. Software Mesa and
DENIAL_NO_VULKAN select GLES for the compositor and Flutter Impeller.
GTK uses Cairo as a Wayland client. No physical GPU or firmware participates.

## Software-rendered RAM session

**Verified** with `PHASE7_ONLY=graphics tests/check-rootfs-transfer.sh`.
The 587,310,363-byte compressed root had SHA-256
`5c9407cc2776a5873a95c05badd9999fd87d5e125d49a0c11d712b50d5a01baa`.
No guest disk was attached. The verified archive was unpacked into tmpfs.
The runner added cmp and removed the unavailable ttyGS0 getty link there.
The launcher reported bochs-drm and the mobile profile. The compositor
logged GLES, Flutter Impeller and eight llvmpipe workers. Vulkan was
disabled. No Adreno acceleration was tested.

**Verified final result — 23/23 checks passed.** D-Bus and logind were
checked separately on the 303-package root. On the software root no
system units had failed at login. Denial ran without a restart through
the client test. A forced compositor exit then triggered systemd
recovery with a different PID and a Wayland socket. The VM powered down
cleanly. Times start at QEMU launch and include transfer and extraction.

| Observation | Result |
|---|---|
| Serial login and active deniald | 87 s |
| First sampled full home screen | 121 s |
| Before GTK launch | 2,466 MiB used, 1,461 MiB available, deniald RSS 516,108 KiB |
| After GTK exit | 2,589 MiB used, 1,338 MiB available, deniald RSS 672,472 KiB |
| At 162 s | Same compositor PID, 120 open descriptors before and after GTK |

Memory includes the RAM root. Available memory fell 123 MiB across
the client test. One cycle cannot establish whether that growth persists.
Captured [home](phase-7-screens/home.png), [GTK entry](phase-7-screens/client.png)
and [built-in keyboard](phase-7-screens/keyboard.png) are from the final
run. [Welcome](phase-7-screens/welcome.png) is from the second RAM run.
All four are full-resolution QEMU screenshots. The Wayland trace recorded
show_input_panel and set_surrounding_text("s", 1, 1) after the tap.

**Verified evidence.** All 65 private files passed
`sha256sum -c --quiet SHA256SUMS` in
`$OUT_DIR/phase7-graphics.1CqxjDo9`. The subdirectories ending in
aCDwYeQW, ylWZQt4S, TUU6aIHr, TuUSEg61 and tE0FpLbB hold the
303-package transfer and four graphical trials in order.

**Verified initial graphical RAM run.** The first run scored 19/20.
At the 20 s sample after the launcher check the status bar and loading
indicator were visible, but the welcome app had no rendered content.
The GTK app still worked. Denial exposed wayland-1. GTK acknowledged the
configuration and attached a buffer. Injected touch generated
wl_touch down and up, the client enabled zwp_text_input_v3, requested the
panel and reported surrounding text "s" after the key tap. Systemd
restarted the compositor and the guest powered down. A second run
reached Welcome by 128 s but its image persisted over the client (20 of
23 checks passed). Client redraw, touch and keyboard checks failed. Moving the
desktop file also failed (19/23). Denial starts Settings directly, as confirmed by
the guest startup journal and [upstream welcome.rs](https://github.com/denialwm/denial/blob/bff99b71668d78f6d4c0665a8b4d825640a3cf39/compositor/src/bin/deniald/welcome.rs)
(main, bff99b71668d78f6d4c0665a8b4d825640a3cf39). The final runner
uses tmpfiles to create the .config/denial/welcome
marker for the disposable account only. It also waits for the guest
input reader to close before checking the byte count. No desktop file
or Settings binary is removed. The first-run wizard remains a separate
integration risk.

**Verified limits.** The client dialog extends beyond the left and right
edges. Its action buttons are clipped at the tested scale. Keyboard
integration here covers one Latin character in one GTK entry. Frame
watchdog expirations, failed Flutter backing-store requests and unsupported
scheduling hints appeared under TCG. This is a short functional test.
It establishes neither sustained frame rate nor long-term reliability.

**Verified inputs.** The offline resolver reproduced
`userspace/denial-emulation-swrast.lock` byte for byte with
`python3 -I scripts/host/denial-userspace.py resolve "$OUT_DIR/phase6h-userspace/db" . --emulation --lock "$TMPDIR/emu.lock"`
using a private temporary directory. Sorted names and versions match
phase7-emu/log/installed.txt. The emulation kernel is unchanged from
the [original transfer](phase-7-transfer.md). All 32,196 entries passed
`sha256sum -c --quiet SHA256SUMS.baseline` under preserved-phase5h.

## Reproduction and limitations

Use the existing sibling outputs phase7-emu-kernel/Image, phase7-emu/root
and preserved-phase5h/artifacts/initramfs-berlna-stage1.cpio.gz.
Run `PHASE7_ONLY=graphics tests/check-rootfs-transfer.sh` for the graphical
test. It needs the same mapped user namespace and loopback access as the
[transfer test](phase-7-transfer.md), QEMU Bochs and virtio input support,
and private Unix sockets. PHASE7_LOGDIR can point to an existing private
directory outside Git. Keep its path short for Unix sockets.
The default transfer suite remains independent of the software root.

**Verified during debugging.** The old runner lost the first output line
after disabling echo. Explicit serial markers fixed that. QMP multitouch
stalled twice. Guest evdev injection into the virtual touchscreen let
the test check delivery independently through Wayland. Stale journal
replay in a copy of the prior ext4 disk invalidated a cmp addition and
disk tests timed out on shutdown. The RAM test avoids that disk entirely.
The launcher uses cmp to synchronize output state. Both tests add the
5H BusyBox cmp applet only to the verified, unpacked guest. Neither
original package set includes it.

## First graphical hardware boot checklist — NO-GO

**Assumptions requiring independent review** before any hardware trial

- Confirm a reviewed RAM-only path, reserved memory and transfer budget,
  archive trust, reliable recovery console and cleanup on failure. Provide
  cmp in the intended root. Remove emulation autologin, virtual input and
  test probes. Review diagnostic USB root login separately.
- Check panel bias, backlight limits, reset sequence, single-encoder DSC,
  DSI-1 connector and advertised timing against the Phase 6 evidence.
  The proposed 1080×2460 normal portrait mode, 144 Hz and scale 2.75 need
  panel validation. Check NT36675 axes, edge taps and rotation.
- Confirm the actual DRM paths and supported renderer before enabling
  the session. Keep GPU, firmware, eFuse and storage gates independent.
  Require a stable mobile shell, client input, keyboard, sufficient free
  RAM and a reviewed stop condition on heat, display or session failure.
- Close [recovery readiness](../docs/recovery-readiness.md) and the
  [first-boot review](../docs/first-boot-checklist.md). The exact installed
  17-8-2 boot and restore set, trusted low-level recovery, current rollback
  and slot evidence, and a verified return path remain unresolved.
  The audited 17-12 package changes rollback level and lacks a proven
  return to 17-8-2. Document user-data coverage, independent sign-off and
  fresh owner authorization per operation.

**Inaccessible in emulation.** Real DSI timing, panel orientation,
digitizer calibration, USB transport, thermals and Adreno acceleration.
