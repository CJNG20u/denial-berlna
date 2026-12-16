# Phase 8 · First graphical boot on berlna: prerequisites and test sequence

**Status: NOT AUTHORIZED.** This is a host-prepared plan. No step below may
run without the prerequisites in §1 and fresh, written owner approval for that
exact step and artifact (AGENTS.md §1). The first independent review returned
**NO-GO** ([P8-1 review](../reports/phase-8-p8-1-independent-review.md)); its
corrections await targeted re-review ([packet §7](../reports/phase-8-review-packet.md)).
The [Phase 8 report](../reports/phase-8-progress.md) has the evidence.

**Sixth boot (P8-1), 2026-12-16.** The exact P8-1 image reached
`SHELL-READY`, and the owner returned the phone to Android. No KMS takeover
happened. The DSI `refgen-supply` regulator was built as a module that never
loads, so MSM could not bind. P8-1T now builds it in. See the
[sixth-boot report](../reports/phase-8-sixth-boot.md). P8-1 is kept unchanged
as the booted artifact, and P8-1T is the next candidate.

## 1. Prerequisites (all required before trial P8-1)

| # | Prerequisite | State |
|---|---|---|
| 1 | Independent review of 6D, 6E/6E.1 and the Phase 8 integration (`kernel/phase8`, `tools/kms-test`, `tools/rootfs-transfer/rootfs-step`, `scripts/host/phase8-initramfs.sh`, the display-only overlay) by a human or a separate reviewer | **Open.** Only author self-audits exist |
| 2 | Owner decision on the recovery gate: the RAM-only return path in §5 (Android returned after boots 1–4), against the unresolved full-restore gaps in [recovery readiness](recovery-readiness.md) | **Open.** An owner decision, not an agent GO |
| 3 | Fifth boot's return to Android | **Owner-reported** 2026-12-15 (returned, functioning normally). Slot and vbmeta are not recorded; the pre-P8-1 read-only check covers them |
| 4 | Package with `scripts/host/phase8-package.sh package RUN REVIEW_RECORD` (5H diagnostic U-Boot, `kernel/phase8/p8-1.inputs`, `kernel/phase8/p8-1.cmdline`). `validate` mode passes, enforces the pinned derived digests and writes nothing | **Workflow ready; not run.** `package` refuses without a signed review record that has one exact line per input, command-line and derived digest (§6) |
| 5 | Pre-boot checklist of [first-boot-runbook.md](first-boot-runbook.md) §1–§5 (battery, cable, logger, read-only Android baseline) | Owner, at the time |
| 6 | For P8-2: a private touch firmware archive from `scripts/host/touch-firmware-pack.py`, verified against the pinned digest | Owner/host, private |
| 7 | For P8-3: the display-only root image (`$OUT_DIR/phase8-rootfs/image`) and a host NCM address of 172.16.42.2 | Built privately; see the report |

**Thermal limitation (accepted only by owner decision).** The display-only
kernel has no TSENS driver (TSENS needs the QFPROM driver, which the eFuse
gate excludes) and no ADC5 driver. Linux sees only the PM7325 temperature
alarm, which **does not measure temperature**. Without an ADC it reports a
fixed 37000 m°C until the PMIC crosses an over-temperature stage, and then a
value derived from the stage threshold (P
`drivers/thermal/qcom/qcom-spmi-temp-alarm.c:121,251–299,746`). A steady
`37000` is the default value, not a reading. A changed value means the PMIC
itself has crossed a stage and is a reason to abort, not a margin. **Verified**
by source reading. Neither the alarm nor the KMS test limits total display-on
time: the trial does that with the owner's elapsed-time bound and an
immediate heat abort (§3, §4). P8-1 and P8-2 run one CPU-light program for
under a minute. P8-3 runs llvmpipe and is bounded by the session guard (CPU
cap, 4 render threads, 15 minutes, memory floor) and by the owner's hand on
the phone. Hardware LMh/TSENS protection in firmware is an **Assumption**, not
verified. Thermal acceptance for P8-1 stays an owner decision (packet §5).

**Thermal variant P8-1T (packet §9).** `kernel/phase8/berlna-thermal.dtsi`
and `thermal.config` add the PMK8350 ADC7 and ADC-TM5 gen2 with four stock
board thermistors. The zones are `xo`, `quiet`, `sdm-skin` and `chg-skin`.
The values are in the ADC7 table unit, °C × 1024 (the stock kernel uses the
same table). Two kernel safeguards act without any userspace:
- **45000 passive** (43.9 °C): step_wise lowers the cpufreq limit of all
  three CPU domains.
- **60000 critical** (58.6 °C): hardware protection power-off, forced
  5 s later because the stage-1 init ignores BusyBox `poweroff`.

P8-1T also builds in the DSI refgen regulator (`kernel/phase8/refgen.config`,
sixth-boot finding), without which MSM cannot bind. P8-1T is pinned in
`kernel/phase8/p8-1t.inputs`. It uses the same
initramfs, U-Boot, control DTB and command line as P8-1. `P8_VARIANT=p8-1t`
selects those pins in `validate` and `package`, and P8-1T is packaged into
its own directory (packet §11, under review). **P8-1T is the candidate for
the seventh boot:** see [the seventh-boot procedure](phase-8-p8-1t-seventh-boot.md).

## 2. Artifacts (host outputs, UNREVIEWED)

| Artifact | Source | Where |
|---|---|---|
| Kernel `Image` | `tests/check-phase8.sh` | `$OUT_DIR/phase8-runs/<run>/UNREVIEWED-Image` |
| DTB, display only | 5H board + `kernel/phase6d/berlna-display.dtsi` | `…/UNREVIEWED-display.dtb` |
| DTB, display + touch | + `kernel/phase6e/berlna-touch.dtsi` | `…/UNREVIEWED-display-touch.dtb` |
| Initramfs variant | `scripts/host/phase8-initramfs.sh` | private OUTDIR |
| RAM root | `scripts/host/build-rootfs.sh build … denial/berlna-rootfs denial/berlna-display-only` | `$OUT_DIR/phase8-rootfs` |

Each run's `SHA256SUMS` identifies the exact bytes to review and approve.

## 3. Smallest useful physical sequence

Three trials. Each one is a separate owner approval. Each one stops at its
first failure, and the next trial waits for review of its results.

### P8-1 · Native display, no touch, no root (display DTB)

Command line: 5H diagnostic line + `msm.separate_gpu_kms=1`. No `berlna.usbnet`.

1. `fastboot boot` the approved image (owner).
2. Wait for `SHELL-READY ttyGS0` on the ACM logger (as in 5H). The panel may
   go dark when MSM takes over; the USB console does not depend on it.
   Run the logger with `--forward-stdin` and type every command below into
   it, so that the transcript holds inputs and outputs. The sixth boot
   recorded neither.
3. From the ACM shell, read only:
   `dmesg | grep -iE 'msm|dpu|dsi|tianma|panel|simpledrm|drm|smmu' ; ls -l /dev/dri ; cat /sys/class/drm/card*-DSI-1/status`
   then the MSM bind check (sixth-boot finding):
   `cat /sys/kernel/debug/devices_deferred ; ls /sys/bus/platform/drivers/qcom-refgen-regulator/`.
   `ae94000.dsi` must not be deferred, and P8-1T must list
   `88e7000.regulator`. A deferred `ae94000.dsi` means failure 2 before the
   KMS test: save `dmesg` and return (§5). P8-1 (sixth boot) has no refgen
   driver and fails here by construction.
   Then the PMIC alarm zones (stage indicators only, see §1; `37000` is the
   default, not a temperature):
   `for z in /sys/class/thermal/thermal_zone*; do echo "$(cat $z/type) $(cat $z/temp)"; done`
   **P8-1T only: temperature gate before step 4.** The four zones
   `xo`, `quiet`, `sdm-skin` and `chg-skin` must exist. Each must read
   between 10240 and 40960 (10–40 °C in the table unit). A missing zone, a
   value outside that range (an open thermistor reads −40960) or an alarm
   value other than 37000 means: do not start; return (§5). Read the same
   line again after step 4 and record both readings.
4. Note the time on the host logger, then run
   `berlna-kms-test --seconds 20 --frames 300`. Expected markers:
   `KMS-OPEN … driver=msm-kms` (the KMS-only driver that
   `msm.separate_gpu_kms=1` selects; P `msm_drv.c:914–927,1087–1099`),
   `KMS-CONNECTOR … type=16 status=1`,
   `KMS-MODE … 1080x2460 … (kept, not changed)`, `KMS-SCANOUT`,
   `KMS-FLIP-OK frames=300 measured=…Hz`, `KMS-DONE`. Success needs all 300
   flips: fewer within 20 s is failure 7 and prints no `KMS-FLIP-OK`. At
   144 Hz the 300 flips take about 2.1 s, so the pattern is on screen only
   that long; 20 s is a ceiling, not the expected duration.
   **Independent abort.** The test's own watchdog (`--seconds` + 15 s = 35 s)
   writes only to the kernel log and cannot end an uninterruptible ioctl or
   kernel cleanup. The owner therefore keeps an independent elapsed-time
   bound: no `KMS-DONE` or `KMS-FAIL` on the ACM logger within **45 s** of
   `KMS-START`, or the ACM console lost at any point during the test, means
   hold Power (§5) without further commands.
5. Owner confirms on the panel during those ~2 s (a recording by a separate
   camera helps): white 8-pixel border on all four edges; red top-left, green
   top-right, blue bottom-left, yellow bottom-right; eight vertical colour
   bars; a black band moving downwards.
6. **Exit is a display change; confirm restoration separately.** `KMS-DONE`
   is printed before the program closes the card. On close the kernel
   releases the test's active framebuffer before the last-close fbdev restore
   (P `drm_file.c:253,438–441`). Removing an in-use framebuffer may retry
   with the CRTC disabled (P `drm_framebuffer.c:790–823,1043–1098`), which
   reaches panel unprepare (display off, sleep in; VDDI and inherited bias
   kept) and DSI link and PHY power-down, before fbdev enables the pipe again
   through the panel restart path (reset high/low/high, 46 ON packets, PPS, on
   inherited bias). After the shell prompt returns: the owner checks the text
   console is visible on the panel, and the ACM shell reads
   `dmesg | tail -60` for `tianma`, `msm_dsi`, `dpu` or `arm-smmu` errors.
   A running CRTC alone cannot tell retained ABL state from a successful
   restart; the dmesg lines and the visual check together can.
7. Repeat the alarm-zone read, save `dmesg` through the logger, then return
   (§5). `reboot -f` also reaches the display shutdown path
   (`msm_kms_shutdown()` → `drm_atomic_helper_shutdown()`, P
   `msm_kms.c:420–433`, `dpu_kms.c:1604`); ACM loss at that point is expected.

**Success:** all markers, the visual check, and console restoration after
exit (step 6). **Failure codes:** 2 no `msm-kms` card (MSM did not bind, or
bound as the combined `msm` driver: read the `KMS-SKIP` line and dmesg), 3 no
connected DSI connector, 4 no running CRTC or wrong mode (takeover did not
happen: audit M3), 5 buffers, 6 scanout refused, 7 no flip completion within
1 s (vblank/DSI stall) or fewer than 300 flips within 20 s, 9 watchdog (in the
kernel log only: `dmesg | grep KMS-`).

### P8-2 · Touch on the native display (display-touch DTB + firmware)

Same command line. Initramfs with the private touch firmware. After step 3
of P8-1, `cat /proc/bus/input/devices` must show `NVTCapacitiveTouchScreen`.
Run `berlna-kms-test --touch /dev/input/eventN --seconds 60` and touch the four
corners, then each edge. **Success:** a cross follows the finger with matching
orientation, and `KMS-TOUCH-SUMMARY` spans close to `x=0..1079 y=0..2459`.
A touch failure must leave the display test and the ACM shell working.

### P8-3 · Denial Mobile on the panel (display-touch DTB + RAM root)

Command line adds `berlna.usbnet=1 berlna.rootfs=1`. On the host, once the NCM
interface has 172.16.42.2 (DHCP from the phone), serve the root read-only:

    python3 -I tools/rootfs-transfer/serve.py "$OUT_DIR/phase8-rootfs/image" 172.16.42.2 8080

Markers: `ROOTFS-WAIT`, `ROOTFS-FETCH`, `fetch-rootfs: SHA-256 verified`,
`ROOTFS-FIRMWARE`, `ROOTFS-SWITCH`, then systemd on the panel console and
`BERLNA-GUARD: start …` every 10 s on the ACM console (serial-getty on ttyGS0
logs in as root). `touch /run/rootfs-cancel` on the ACM shell before
`ROOTFS-SWITCH` cancels. Not starting the server times out after 300 s. Either
way the stage-1 shell stays. **Success:** Denial's home screen on the panel,
a tap opens and closes an application, and the on-screen keyboard appears.
The guard stops the session after 15 minutes at the latest.

## 4. Abort immediately and return (§5) on

No ACM within 60 s of `fastboot boot`; no `KMS-DONE`/`KMS-FAIL` within 45 s
of `KMS-START`, or ACM lost during the KMS test; any block device under `/dev`;
repeated resets; a panel that stays white, shows noise or flickers
abnormally after `KMS-SCANOUT`; noticeable heat at the back of the phone, or
any PMIC alarm zone other than `37000`; any
`BERLNA-GUARD: STOP`; a kernel oops (the line carries `panic_on_oops=1` and
`panic=45`, so the phone resets to Android by itself).

For P8-1T, also abort on any board zone at or above 45000. If the phone
powers itself off, that is the 60000 critical trip (`critical temperature
reached`, then `HARDWARE PROTECTION shutdown` in the log). Let the phone cool
and power it on into Android. No reset is needed.

## 5. Return to Android (owner)

Nothing is written to the phone, so a reset ends every trial:

1. ACM shell (stage 1 or systemd): `reboot -f`.
2. No console: hold Power until the phone restarts (5D–5H practice).
3. Then the read-only Android check of first-boot-runbook.md §8: slot `_a`,
   vbmeta digest, `orange`/unlocked, battery.

Boots 1–4 returned to Android this way, with the slot and vbmeta digest
unchanged where recorded. The owner reports that the fifth boot also
returned (slot and vbmeta not recorded). This is
evidence for the RAM-only return path only. A damaged Android installation
would still need the unresolved full-restore path in
[recovery-readiness.md](recovery-readiness.md).

## 6. Shortest remaining path to P8-1

1. **Reviewer** (not Claude Code):
   - work through [the P8-1 review packet](../reports/phase-8-review-packet.md);
   - rebuild with `tests/check-phase8.sh` and compare the DTB digests and the
     build-ID-masked Image digest with `kernel/phase8/p8-1.inputs`;
   - run `scripts/host/phase8-package.sh validate RUN`;
   - write a review record outside the repository with one line
     `independent-review: approved`, one `reviewer: NAME`, one
     `signer: IDENTITY` and exactly one `sha256 KEY HEX` line for each of
     `image dtb initrd uboot ubootcf control ablfdt cmdline payload.dtb
     kernel.gz payload.itb` (the last three are the `derived` pins);
   - the owner signs it:
     `ssh-keygen -Y sign -f OWNER_KEY -n denial-berlna-p8-1-review RECORD`
     with a key listed for IDENTITY in an allowed-signers file outside the
     repository (owner-only writable), named by `P8_ALLOWED_SIGNERS`.
     `scripts/host/review-record.py` checks both. The signature binds the
     record to the owner's registered key; it cannot prove who typed it if
     that key is usable from the agent's shell, so keep it off this host or
     passphrase-protected.
2. **Owner**: decide the recovery question for RAM-only trials (8A) and
   choose the thermal position: P8-1 without a sensor (packet §5) or
   P8-1T with board thermistors and kernel trips (packet §9). Choosing P8-1T
   means review and package its pins with `P8_VARIANT=p8-1t` (packet §11;
   [seventh-boot procedure](phase-8-p8-1t-seventh-boot.md)).
3. **Host**: `P8_ALLOWED_SIGNERS=… scripts/host/phase8-package.sh package RUN REVIEW_RECORD`.
   It refuses unless the derived digests equal their pins and the signed
   record names exactly those values. This creates
   `$OUT_DIR/UNSAFE-chainload-phase8-p8-1/`; recompare its SHA256SUMS
   independently.
4. **Owner**: read-only Android baseline ([first-boot-runbook.md §8](first-boot-runbook.md)), then written approval
   of one `fastboot boot` of that exact image digest, then P8-1 as in §3.
