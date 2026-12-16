# Phase 8 · Seventh physical boot (P8-1T): reset 6.2 s after kernel start

**Result: FAILED, phone returned to Android unchanged.** The owner approved,
on 2026-12-15, the RAM-only return path, OP-1 (`adb reboot bootloader`),
OP-2 (one `fastboot boot`), and afterwards OP-4 and OP-5 (read-only). Image
`a220b2d0391824b6da961648f10cf13155d37207e4dd2e43d8b9d8ffcce3947b`
(20,467,712 bytes). No retry, flash, slot change or rebuild. Raw logs are
private and outside the repository. Serials are redacted here.

**Do not boot this image again.** Its next use must be the diagnostic re-run in §5.

## 1. Evidence

| UTC (2026-12-16) | Event | Source |
|---|---|---|
| 02:46:17 | Fresh OP-4 baseline matches the recorded one (slot `_a`, vbmeta `46f5fed8…5f0f`, orange/unlocked, battery 100 %, 30.0 °C) | private baseline file |
| 02:58:18 | OP-2 sent, `OKAY` | fastboot |
| 02:58:32.577 | U-Boot: payload 19,540,209 bytes; kernel-1 `1d1b9f45…`, fdt-1 `f2e26ace…`, ramdisk-1 `490e072c…` all `sha256+` | ACM log |
| 02:58:33.295 | `Starting kernel ...` (t = 0) | ACM log |
| 02:58:34.693 | t + 1.40 s: Linux gadget `1d6b:0104` enumerates | host kernel log |
| 02:58:35.506 | t + 2.21 s: `KERNEL-OK`, `USB-OK`, `DIAG-SUMMARY errors=0`, `SHELL-READY` | ACM log |
| 02:58:39.541 | **t + 6.25 s: USB disconnect, no message** on the ACM | host kernel log |
| 02:58:41 | Full-speed enumeration starts (early boot) | host kernel log |
| 02:59:09 | `22b8:2eb7` "motorola edge (2021)" | host kernel log |
| 02:59:41 | Disconnect; the owner saw the phone restart itself | host log, owner |
| 03:01:09 | `22b8:2e76` (Android, as after earlier boots) | host kernel log |
| 03:01:43 | OP-5: `/sys/fs/pstore` mounted, **empty**. OP-4: all fields unchanged; `ro.boot.bootreason` = `sys.boot.reason` = `reboot` | private after-boot file |

**Owner observation:** the panel kept showing the console text with the
ready-shell lines until the reset. It never blanked, turned white or showed noise.

**Verified, item 4 (exact artifacts):** the three U-Boot hashes and the payload
size equal the `p8-1t.inputs` pins and the signed record. This was the reviewed
P8-1T payload and not P8-1, whose kernel is `10a671c7…`.

**Not discriminating:** the empty pstore. pstore was also empty after the 5H
panic (`phase-5h-progress.md` §2.3), and a power-off clears DRAM anyway. The
`reboot` boot reason belongs to the second, self-initiated restart at 02:59:41,
not to the reset at t + 6.25 s.

**New:** `22b8:2eb7` appears in no earlier report. After earlier resets (5D,
5H) Android returned directly as `2e76`. **Assumption:** `2eb7` is
Motorola's charge-only mode (the stock tree has a `chargeonly` persist
directory). A cold boot into it is what a power-off with USB power attached
would produce. It is not identified on the host.

## 2. What changed from the sixth boot

The sixth boot (P8-1) used the same initramfs, U-Boot and cmdline. It stayed up
4.5 minutes, from 01:43:37 to its owner-initiated return at 01:48:06. P8-1T
adds exactly two behaviors:

- **T, the thermal layer:** PMK8350 ADC7 plus four ADC-TM5 zones, each with a
  60000 critical trip. A critical trip forces a power-off 5000 ms later.
- **R, refgen:** refgen is built in and always on, so the native MSM
  DSI/DPU stack can bind for the first time.

## 3. Hypotheses

### A. False critical thermal trip, then forced power-off (leading)

**Verified, timing.** `thermal_zone_device_critical` →
`__hw_protection_trigger` (default action shutdown, `kernel/reboot.c:41,1038–1061`)
→ `orderly_poweroff(true)` runs `/sbin/poweroff`. That is BusyBox, which only
signals PID 1, and the stage-1 init ignores it (`tests/check-phase8-thermal.sh`
SOURCE). The kernel then forces `kernel_power_off()` after
`CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS` = 5000 ms. The zones register
during driver probe, before `/init`, which started by t + 1.2 to 1.4 s. A trip
at the zones' first read, about t + 1.2 s, predicts a disconnect at about
t + 6.2 s. Observed: t + 6.25 s.

**Verified, channel configuration (item 1).**
- All four channels equal the stock berlna channels (`phase8-thermal.py`).
- xo, quiet and sdm-skin equal upstream `qcm6490-fairphone-fp5.dts` (same
  PMK8350 and PM7325).
- The PM8350B GPIO2 channel (0x34b) is in the driver's `adc7_chans_pmic`.
- The VADC and the ADC-TM5 gen2 both program the remote SID
  (`qcom-spmi-adc5.c:278`, `qcom-spmi-adc-tm5.c:574–624`).
- The VADC end-of-conversion interrupt is wired in the booted DTB.
- Ratiometric scaling is host-tested (25 °C at half scale, monotonic).

No channel or calibration error was found.

**Verified, conversion defect.** In the pinned
`drivers/iio/adc/qcom-spmi-adc5.c:354–389`, `adc7_do_conversion` waits 10 ms
(`ADC7_CONV_TIMEOUT`), **ignores the timeout**, and checks only the fault bit.
A late conversion returns the stale or reset content of the result registers.
`qcom_vadc7_scale_hw_calib_therm` and `qcom_vadc_map_voltage_temp`
(`drivers/iio/adc/qcom-vadc-common.c:533–557,346–369`) map code 0 to the clamp, `adcmap7_100k` 130048 (about 127 °C in
the °C x 1024 unit). That exceeds every critical trip. The downstream Qualcomm
driver for this SoC (Lineage `78ec2cb0`, `qcom-spmi-adc5.c:531–596`) waits
501 ms, returns `-ETIMEDOUT`, checks EOC, and documents 15 ms as typical with
several arbiter requesters and 500 ms as the worst case.

**Assumption:** a timed-out first read produced the trip. Contention is
plausible at that moment: four zones register at once while the ADC-TM5
starts its own measurements. Which zone tripped is **inaccessible**: kernel
messages were not on the ACM, and the owner did not report the panel's last
lines.

### B. Native MSM display bind (not excluded)

This is the first boot where refgen lets DSI and DPU probe. Against it:
- A fault during probe would reset before `/init`, but the reset came 4 s after
  `SHELL-READY`.
- The panel was never taken over: no blank, redraw or noise.

A delayed MSM failure, such as a commit or vblank timeout chain or an SMMU
fault storm escalated by firmware, could still fit. The always-on refgen hold
writes at most one enable bit at probe. Nothing in it acts at t + 6 s
(the cleanup of unused regulators would be at 30 s and skips always-on).
**Inaccessible** on the host. §5 separates A from B.

### C. Real overheating

No. The battery was 30.0 °C before and after, the phone was cool, and the
reset came 6 s after power-on.

## 4. Changes in this commit (host only)

1. **Diagnostic capture (item 5), initramfs only, no kernel rebuild.**
   - `tools/boot-watch/boot-watch`, started by a second `/init` hook right
     after `pseudo-fs-mounted`, records:
     - `/run/kwatch`: every kernel record at warning level or above, plus
       thermal, ADC, regulator, DRM/MSM/DSI, panel, SMMU and power records,
       with kernel timestamps. They are forwarded to the ACM once the host
       enumerates, including the backlog from before USB came up.
     - `THERM`: every thermal zone and the cooling states, each second for
       60 s, then every 10 s.
     - `WATCH`: refgen state and users, bound MSM/simpledrm/refgen devices,
       DRM connectors, framebuffers and deferred devices at 0, 3, 10, 30 and 60 s.

     It only reads, and it writes only `/run`, `/dev/kmsg` and the ACM.
   - `/sbin/poweroff` becomes `tools/boot-watch/poweroff`:
     - For the kernel's own request (parent kthreadd, PID 2:
       `kernel/umh.c:165–170`, `UMH_WAIT_EXEC` at `kernel/reboot.c:863`), it
       records `POWEROFF-REQUEST`, the thermal state and the last 40 watch
       lines, then powers off after 1 s.
     - Every other caller gets BusyBox `poweroff` unchanged.
     - The kernel's forced power-off after 5 s stays the backstop.

     Protection only gets faster. No trip, limit or delay changed.
   - `scripts/host/phase8-initramfs.sh` installs both.
     `tests/check-phase8-initramfs.sh` checks:
     - the exact file set, the two hook lines, and that every 5H link is unchanged;
     - that the watch never writes sysfs or procfs;
     - that the wrapper hands over to BusyBox first and powers off only at its end;
     - in QEMU: the watch starts in all three runs, and PID 1's `poweroff -f`
       still powers down.

     rc 0. The `/dev/kmsg` filter was also run under the project's own aarch64
     BusyBox (qemu-user) on synthetic records. It kept the refgen probe,
     critical trip, `HARDWARE PROTECTION` and MSM lines, and dropped
     `initcall` noise, continuation lines, markers and the replayed duplicate.
2. **Conversion defect (proposed, not applied):**
   `kernel/phase8/proposed/0001-iio-adc-qcom-spmi-adc5-fail-adc7-conversion-timeouts.patch`.
   It brings the pinned driver to the downstream behavior: 501 ms,
   `-ETIMEDOUT`, and an EOC check. `git apply --check` passes against
   `0c4e7e76`. It is not compiled, and no build uses it. A failed read keeps
   the zone's last temperature, so a valid reading still trips at 60000.
   Applying it requires a kernel rebuild, which should wait for §5.

Pins, the signed P8-1T record and package, and every trip limit are
unchanged. Built artifacts: none outside temporary test directories.

## 5. Next step (owner decision; nothing authorized)

**Update:** a combined candidate exists, with the watch and the ADC7 fix in one
boot: [P8-1T revision 2](phase-8-p8-1t-r2-candidate.md). Steps 1 and 3
below are merged into it.

1. Build initramfs r4 with the watch (`scripts/host/phase8-initramfs.sh`),
   pin a P8-1T-W variant with the **same** P8-1T kernel and DTB, and have it
   independently reviewed and signed.
2. Boot it once with fresh written owner approval, and film the panel. If A
   is the cause, the ACM log will show the `THERM` values, the
   `critical temperature reached` record naming the zone, `HARDWARE
   PROTECTION`, and `POWEROFF-REQUEST`. If B is the cause, it will show the
   MSM/DSI records and no `POWEROFF-REQUEST`.
3. If A is confirmed with an out-of-range or timed-out read: review the
   proposed ADC7 patch, rebuild the kernel, and re-pin. If B: return to
   packet §3 (H1–H6) with the captured records.

Recovery readiness for a full restore stays NO-GO. The RAM-only return path
worked again. The extra self-restart is new and recorded.
