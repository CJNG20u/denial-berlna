# Phase 8 · First graphical boot on berlna: prerequisites and test sequence

**Status: NOT AUTHORIZED.** This is a host-prepared plan. No step below may
run without the prerequisites in §1 and fresh, written owner approval for that
exact step and artifact (AGENTS.md §1). Nothing here has been independently
reviewed. The [Phase 8 report](../reports/phase-8-progress.md) has the evidence.

## 1. Prerequisites (all required before trial P8-1)

| # | Prerequisite | State |
|---|---|---|
| 1 | Independent review of 6D, 6E/6E.1 and the Phase 8 integration (`kernel/phase8`, `tools/kms-test`, `tools/rootfs-transfer/rootfs-step`, `scripts/host/phase8-initramfs.sh`, the display-only overlay) by a human or a separate reviewer | **Open.** Only author self-audits exist |
| 2 | Owner decision on the recovery gate: the RAM-only return path in §5 (Android returned after boots 1–4), against the unresolved full-restore gaps in [recovery readiness](recovery-readiness.md) | **Open.** An owner decision, not an agent GO |
| 3 | Fifth boot's return to Android | **Owner-reported** 2026-12-15 (returned, functioning normally). Slot and vbmeta are not recorded; the pre-P8-1 read-only check covers them |
| 4 | Package with `scripts/host/phase8-package.sh package RUN REVIEW_RECORD` (5H diagnostic U-Boot, `kernel/phase8/p8-1.inputs`, `kernel/phase8/p8-1.cmdline`). `validate` mode passes and writes nothing | **Workflow ready; not run.** `package` refuses without a review record naming every digest |
| 5 | Pre-boot checklist of [first-boot-runbook.md](first-boot-runbook.md) §1–§5 (battery, cable, logger, read-only Android baseline) | Owner, at the time |
| 6 | For P8-2: a private touch firmware archive from `scripts/host/touch-firmware-pack.py`, verified against the pinned digest | Owner/host, private |
| 7 | For P8-3: the display-only root image (`$OUT_DIR/phase8-rootfs/image`) and a host NCM address of 172.16.42.2 | Built privately; see the report |

**Thermal limitation (accepted only by owner decision).** The display-only
kernel has no TSENS driver (TSENS needs the QFPROM driver, which the eFuse
gate excludes). Linux sees only PMIC temperature alarms. P8-1 and P8-2 run one
CPU-light program for under a minute. P8-3 runs llvmpipe and is bounded by the
session guard (CPU cap, 4 render threads, 15 minutes, memory floor) and by
the owner's hand on the phone. Hardware LMh/TSENS protection in firmware is an
**Assumption**, not verified.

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
3. From the ACM shell, read only:
   `dmesg | grep -iE 'msm|dpu|dsi|tianma|panel|simpledrm|drm|smmu' ; ls -l /dev/dri ; cat /sys/class/drm/card*-DSI-1/status`
   and the PMIC temperatures:
   `for z in /sys/class/thermal/thermal_zone*; do echo "$(cat $z/type) $(cat $z/temp)"; done`
4. Run `berlna-kms-test --seconds 20`. Expected markers:
   `KMS-OPEN … driver=msm`, `KMS-CONNECTOR … type=16 status=1`,
   `KMS-MODE … 1080x2460 … (kept, not changed)`, `KMS-SCANOUT`,
   `KMS-FLIP-OK frames=300 measured=…Hz`, `KMS-DONE`.
5. Owner confirms on the panel: white 8-pixel border on all four edges; red
   top-left, green top-right, blue bottom-left, yellow bottom-right; eight
   vertical colour bars; a black band moving downwards. Repeat the
   temperature read, save `dmesg` through the logger, then return (§5).

**Success:** all markers plus the visual check. **Failure codes:** 2 no msm card
(MSM did not bind: read dmesg), 3 no connected DSI connector, 4 no running
CRTC or wrong mode (takeover did not happen: audit M3), 5 buffers, 6 scanout
refused, 7 no flip completion within 1 s (vblank/DSI stall), 9 watchdog.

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

No ACM within 60 s of `fastboot boot`; any block device under `/dev`;
repeated resets; a panel that stays white, shows noise or flickers
abnormally after `KMS-SCANOUT`; noticeable heat at the back of the phone; any
`BERLNA-GUARD: STOP`; a kernel oops (the line carries `panic_on_oops=1` and
`panic=45`, so the phone resets to Android by itself).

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
   - write a review record outside the repository: reviewer, every digest,
     the command-line digest, `independent-review: approved`.
2. **Owner**: decide the recovery question for RAM-only trials (8A) and
   accept or refuse the P8-1 thermal position (packet §5).
3. **Host**: `scripts/host/phase8-package.sh package RUN REVIEW_RECORD`. This
   creates `$OUT_DIR/UNSAFE-chainload-phase8-p8-1/`; check that its payload
   digests equal the validated ones.
4. **Owner**: read-only Android baseline ([first-boot-runbook.md §8](first-boot-runbook.md)), then written approval
   of one `fastboot boot` of that exact image digest, then P8-1 as in §3.
