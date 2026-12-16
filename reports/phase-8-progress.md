# Phase 8 · Toward the first graphical boot on the phone

**Original host scope.** Claude Code, after Codex's Phase 7. Host-only work on `942a2c6`
plus this change. **No device operation**, no boot image, no FIT, no flashing.
Nothing here is independently reviewed. The plan for the physical trials is
[docs/phase-8-first-graphical-boot.md](../docs/phase-8-first-graphical-boot.md).

## 8A · Recovery readiness

**Verdict: NO-GO** under the [closure criteria](../docs/recovery-readiness.md).
That document now has a Phase 8A section that separates the two questions:

- **RAM-only return path: evidenced.** Boots 1–4 returned to Android after a
  reset, with slot `_a` and the vbmeta digest unchanged where recorded. The
  Phase 8 kernel passes the storage gate with no exception. The fifth boot's
  return is **owner-reported** (2026-12-15), without a slot or vbmeta record.
- **Full restore of a damaged installation: NO-GO, unchanged.** The 17-8-2
  `super`, device-unique partitions and a trusted blankflash are missing.
  17-12 is a one-way move (rollback 34 → 37). The backed-up Magisk `boot_a`
  restores the current boot exactly on this unlocked device. The missing stock
  17-8-2 `boot` matters only to remove Magisk or relock.
- **Official exact-build sources, re-checked:** none found. Software Fix's 17-12
  remains the only official package. No third-party file was downloaded.

## 8B · Native display, integrated host build

**Verified** with `tests/check-phase8.sh` (evidence
`$OUT_DIR/phase8-runs/20261215T192242Z-942a2c651716-dirty`, SHA256SUMS `84f82dbadc5536ba…`). One full ARM64 Image from pinned
Perpetua `0c4e7e76` with the 5H patches, the 6D MDSS late-reset patch, the
Tianma panel driver **built in** (until now only an external scratch object)
and the 6E/6E.1 touch patches. Two DTBs from the unchanged 5H board:
`display` (5H + 6D) and `display-touch` (+ 6E).

| Check | Result |
|---|---|
| Base DTB | byte-identical to the 5H control DTB |
| 6D / 6E DT checks | delta and ownership invariants; 17 and 23 unsafe mutations rejected |
| Nodes | GPU, UFS, eFuse disabled in both; MDSS, DPU, DSI, 7 nm PHY, panel enabled; SPI13 only in `display-touch`. The GMU node keeps 5H status, and msm only binds it through an available GPU (`msm_drv.c:1075`) |
| Schema | nothing added beyond the two new compatibles |
| Config | exactly 18 changes over 5H, recorded in `kernel/phase8/config-delta.expected`; none in USB, PHY, storage, thermal, SMMU, cpufreq or regulators. Storage gate passes with no exception; no QFPROM, no TSENS |
| Build | 47 MiB Image in 430 s, SHA-256 `07dc3d20…951433a`; DTBs `7be63204…7c0a42` (display) and `7afb680b…92f938` (display-touch); only the known upstream `dpu_crtc.c` warning |
| Symbols | DPU, DSI host, `dsi_phy_7nm_7280_cfgs`, panel, MDSS, msm fbdev, simpledrm, NT36675, GENI SPI, GPI built in; KUnit sections empty |
| 5H baseline | 32,196 files and image SHA-256 unchanged, before and after |

**Display test without Denial: `tools/kms-test/berlna-kms-test.c`.** A static
aarch64 program for the ACM shell. It keeps the running CRTC and mode and
refuses rather than choosing a timing. It also refuses a non-msm card unless
`--any` is given. It shows an orientation pattern (border, four coloured corners,
bars, a moving band), page-flips, measures the rate, can draw touch contacts,
and prints `KMS-*` markers and numbered failure codes. A watchdog bounds it.
`tests/check-kms-test.sh` **passed**: -Werror host (ASan/UBSan) and aarch64
builds, selftest under qemu-user, and a QEMU bochs run that refused the
non-msm card (code 2), kept 1080×2460, flipped 120 frames and passed a
screendump colour check of the border and corners. TCG measured 37 Hz against a
75 Hz bochs timer, so the measurement is a lower bound.

**Software rendering on msm KMS.** **Verified by source** (not on hardware):
- The launcher passes `--software-rendering` only for vmwgfx
  ([denial-session](https://github.com/denialwm/denial/blob/bff99b71668d78f6d4c0665a8b4d825640a3cf39/packaging/arch/denial-session),
  main, bff99b71). That flag sets `MESA_LOADER_DRIVER_OVERRIDE=kms_swrast`.
- The root ships `msm_dri.so`, so an `msm` card would select freedreno, not
  llvmpipe. Phase 7's bochs card has no Mesa driver, so it fell back to
  kms_swrast by itself and never tested this case.
- With the default `separate_gpu_kms=0` and no GPU, msm registers the combined
  driver: a render node with no GPU behind it.

The display-only configuration therefore uses `msm.separate_gpu_kms=1` (one
KMS-only card with dumb buffers, as 6F F4 already requires) and **exports**
both Mesa variables. The previous draft overlay set `LIBGL_ALWAYS_SOFTWARE`
without `export`, so it would not have reached deniald. Whether msm dumb
buffers present correctly through kms_swrast on the panel is **Inaccessible**
until P8-3.

## 8C · Touch

The 6E/6E.1 patch stack applies to the pinned tree without fuzz and builds in.
The production-config guard passes and no KUnit hook is in the Image. The
pinned firmware digest `d7ff2fcb…c538` is checked by the packer and again by
the driver; no bypass exists. NT36675 has no flash, so the private initramfs
variant carries the firmware, and `rootfs-step` copies it into the RAM root
for resume. Axes: the touch size is the panel's 1080×2460 portrait, and the
udev rule uses the identity matrix bound to DSI-1. The KMS test's touch mode
checks orientation and edge range on the phone; offline it is tested with
synthetic corner events. Touch is a separate DTB so P8-1 can show the display
without it. **Open:** M3 (takeover), hardware timing, shared rails and wake.

## 8D · Graphical userspace

- **Lock `userspace/denial-display-swrast.lock`** (new resolver profile
  `--display`): the 306-package Phase 7 set plus `diffutils`, because the
  launcher's `cmp` was missing from both earlier roots. The emulation lock
  reproduces byte for byte. Only diffutils was downloaded; it matched the
  lock's SHA-256, and pacman checked its signature.
- **Overlay `denial/berlna-display-only`** over `denial/berlna-rootfs`:
  - exported software GBM/EGL selection, `DENIAL_NO_VULKAN` and
    `LP_NUM_THREADS=4`;
  - an output config without a forced 144 Hz mode;
  - a seed that skips the first-run wizard and holds DPMS off for one hour
    (no panel power cycle on the first boot);
  - `berlna-session-guard`, described under 8E.
- **Root** built in the isolated namespace (`scripts/host/build-rootfs.sh`, now
  committed with `fetch-locked.py`; `check-rootfs-transfer.sh` already
  needed it). `tests/check-phase8-rootfs.sh` **passed**: 307 packages equal
  the lock; cmp, pidof, kms_swrast, the guard and the seed present; no
  emulation file. Image 587,784,277 bytes, SHA-256 `f0c5aafc…ce5cc4`.
  **Approval note:** running the packages' aarch64 scriptlets under qemu-user
  needed owner approval (6F/6H). The only record of that approval is the
  script's header ("owner-approved, 2026-12-15", Phase 7). This root re-ran the
  same isolated, network-less build for the same packages plus diffutils. The
  owner should confirm that the approval covers it.
- **Memory budget (Verified arithmetic).** Root 1,598 MiB installed. The
  transfer needs 2,927 MiB of the phone's 7,284 MiB MemTotal (5H capture),
  and 5,686 MiB remain beside the root. Phase 7 measured about 2.5 GiB used
  under QEMU, including the root.
- **Transfer on the phone needs PID 1.** `switch_root` must run as PID 1,
  but the stage-1 init runs the ACM shell as a child, so the Phase 7 fetcher
  could not have switched from that shell. New `tools/rootfs-transfer/rootfs-step`
  is sourced by the init only with `berlna.rootfs=1` and `berlna.usbnet=1`.
  It waits at most 300 s for the host and can be cancelled with
  `/run/rootfs-cancel`. It verifies, extracts, copies the touch firmware and
  the marker history, stops the other processes and switches. Every failure
  returns to the stage-1 shell. The tracked init is unchanged:
  `scripts/host/phase8-initramfs.sh` builds a private variant from the
  hash-checked 5H cpio with one inserted line.
  `tests/check-phase8-initramfs.sh` **passed**:
  - exact file set, one-line init delta, no storage, flash or reboot operation;
  - in QEMU: timeout and a corrupt image return to the init, and a synthetic
    root switches as PID 1;
  - with `PHASE8_REAL_ROOT=1`, the real 588 MB root was verified, switched into
    systemd 262.2 as PID 1, and the guard started and reported.

  The `kill -1` of USB-mode children is code-reviewed only: QEMU mode has none.
- **Diagnostic console.** The ACM gadget persists across the switch, and the
  root's `serial-getty@ttyGS0` logs in as root over USB only (as in 5H; this
  still needs separate review). The panel keeps the msm fbdev console if the
  session stops.

## 8E · Safety and boot readiness

- **Thermal.** The display-only kernel has no TSENS (the eFuse gate excludes
  QFPROM), so SoC temperatures are not observable. QEMU confirmed the guard's
  "no thermal zone" warning path. The guard:
  - caps every cpufreq policy at ≤ 1.8048 GHz;
  - logs memory, deniald RSS and all thermal zones every 10 s to kmsg and the
    ACM console;
  - stops `denial.service` at 70 °C on any zone, at MemAvailable < 512 MiB or
    after 900 s. It never reboots.

  **Assumption:** firmware-side LMh and TSENS protection works without Linux.
  Option A (6F F6) stays out of the display milestone, as instructed.
- **GPU and eFuse:** unchanged and absent from every Phase 8 artifact.
- **Timeouts and aborts:** `fastboot boot` 60 s, KMS test watchdog, flip
  completion 1 s, manifest wait 300 s, `wget` 20 s × 5, session 900 s, and
  `panic_on_oops=1 panic=45`. The abort list is in the runbook §4.
- **Smallest physical sequence:**
  - P8-1: display only, the KMS test from the ACM shell;
  - P8-2: plus touch;
  - P8-3: plus the RAM root and Denial.

  Each needs its own approval.

## Remaining genuine blockers

1. **Independent review** of 6D, 6E/6E.1 and all Phase 8 code. Only author
   self-audits exist; this report is not a review.
2. **Owner recovery decision** (8A): accept the RAM-only return path or not.
   The fifth boot's return is now owner-reported.
3. **Packaging** of the reviewed Image, DTB and initramfs into the FIT and v3
   chainload image is deliberately not done: it creates the gated candidate.
4. **Hardware unknowns** that no host test can close: M3 takeover on SC7280,
   DSI/DSC timing and refresh, panel orientation, digitizer calibration, msm
   dumb buffers through kms_swrast, USB NCM throughput, heat under llvmpipe.

## Run history

- **Runs 1 and 2 failed in the runner, not in the build.** Run 1's assertion
  had a wrong GMU path. Run 2's Image linked, but the runner's guessed symbol
  name failed. Run 3's Image linked, but the KUnit check matched the
  linker's always-present suite markers. The check now requires those
  sections to be empty and `CONFIG_KUNIT` unset.
- `tests/check-denial-userspace.sh` had no flag mapping for Phase 7's
  emulation lock, so it could not have re-resolved it. Both profiles are now
  mapped and the suite passed.
- `tests/privacy-scan.sh` flagged `/home/denial/`, the image's own account,
  as a host path. That one path is now exempt; a negative control still
  fails. The pre-existing 1.6 MiB `reports/phase-7-screens/home.png` still
  exceeds the scanner's 1 MiB limit and was left as Codex committed it.

## Reproduction

    TMPDIR=<private scratch> tests/check-phase8.sh
    tests/check-kms-test.sh
    tests/check-phase8-initramfs.sh            # PHASE8_REAL_ROOT=1 for the real root
    PHASE8_IMAGE=1 tests/check-phase8-rootfs.sh

The private outputs are listed in the runbook §2. Push requests CI skip, as
for every host-only phase since 5H.

## P8-1 readiness (continuation of b5501ff, host only)

**Owner confirmation (owner-reported, 2026-12-15).** The phone returned to
Android after the fifth temporary Linux boot and works normally. Recorded in
[recovery-readiness.md](../docs/recovery-readiness.md) separately from the
verified slot and vbmeta records of boots 1, 2 and 4. The pre-P8-1 read-only
Android check provides the missing slot and vbmeta evidence.

**Artifacts re-verified** (all `SHA256SUMS -c` pass): Phase 8 DTBs, both
initramfs variants, the touch firmware cpio, the RAM root image, and the 5H
baseline (32,196 files, image `f41bdd3a…7ae1`, unchanged).

**Host integration fixes**
- *No Phase 8 packaging path.* `scripts/package-chainload.sh` is hard-wired to
  the 5H artifacts. Added `scripts/host/phase8-package.sh`:
  - `validate` checks seven pinned inputs (`kernel/phase8/p8-1.inputs`), the
    command line (`kernel/phase8/p8-1.cmdline`) and U-Boot's 128 MiB
    extraction limit;
  - it builds the payload DTB, which must differ from the reviewed DTB only by
    bootargs, and the FIT, in a temporary directory;
  - it checks the FIT hashes, the ABL placement contract (PASS, plus the same
    GUARDED item as 5H) and the GPU, UFS, eFuse and SPI13 nodes, then deletes
    everything. Its output digests are deterministic over repeated runs.
  - `package` additionally requires a review record outside the repository
    that names every digest. The missing-record, unapproved-record and
    record-without-digests cases were each refused; no boot image exists.
- *Kernel Image digest not reproducible.* A rebuild of the same sources gave
  a different Image SHA-256. The differences are confined to GNU build-ID
  notes:
  - Random scratch paths in debug info changed the 64- and 32-bit vDSO
    build-IDs.
  - The kernel's own build-ID changed even at a fixed build path. It hashes
    non-loaded ELF sections.
  - `.BTF` (6.8 MiB, loaded) and every other loaded byte were identical.
  - Ten builds (the original `07dc3d20…` and nine rebuilds, including fixed
    path, prefix-map and pahole variants) all give the same digest with
    build-IDs masked: `cc16cca2…a17f`. The 5H Image (control) differs.
  - Added `scripts/host/image-buildid-digest.py`, which zeroes only the
    20-byte NT_GNU_BUILD_ID descriptors. `tests/check-phase8.sh` records
    this digest; that runner line is not yet exercised by a full build.
  - The experimental build changes were reverted. The pinned P8-1 kernel is
    still the original `07dc3d20…`; the reviewer compares a rebuild by the
    masked digest.

**Thermal limitation.**
- P8-1 adds no sensor. The load is a ~20 s single-threaded test over a scanout
  ABL already runs. The runbook now reads the existing PMIC thermal zones
  before and after the test, read-only.
- Before P8-3, a real temperature source is required. Recommended: PMK8350
  ADC7 and ADC-TM5 with the stock thermistor channels, which reads no fuse.
  The alternative is option A (TSENS, behind the eFuse gate). See
  [review packet §5](phase-8-review-packet.md).

**Stop point.** Independent review ([packet](phase-8-review-packet.md)) and
the owner's written authorization. Shortest path:
[runbook §6](../docs/phase-8-first-graphical-boot.md).

## P8-1 NO-GO corrections (host only)

**Verified locally** at `434ceb1` (code) plus the pin and documentation
commit. All six findings of the [independent review](phase-8-p8-1-independent-review.md)
and its packaging and thermal notes are addressed. Each has a regression test
that fails on `6f47719` and passes now. The table is in
[packet §7](phase-8-review-packet.md#7-targeted-re-review-after-the-no-go-corrections-at-434ceb1).

- **H1**: strict KMS discovery requires `msm-kms`, exercised end to end
  against an LD_PRELOAD KMS-ioctl model (`tests/kms-stub.c`).
- **H2**: the panel driver parks a lit panel's enabled rails on every
  probe failure and on remove. The next probe adopts them. The real driver
  source runs against a regulator/GPIO/DSI shim (`tests/phase6d-panel.c`).
- **M1**: the watchdog no longer writes to stdout, and an incomplete run is
  code 7. The runbook adds an independent 45 s abort.
- **M2**: display-off paths documented in the packet (H2/H4) and runbook §3
  step 6.
- **L1**: `dirty_suffix()`. The rebuild ran from a clean tree.
- **L2**: `/dev/console` (c 5 1) listed.
- **Packaging**: derived digests are pinned and enforced. The record needs
  exact per-key lines and an owner-registered OpenSSH signature.
- **Thermal**: the alarm reads 37000 m°C below a stage. Documented.

Rebuild `20261216T003124Z-434ceb1962b2`: both DTBs, the cmdline and the
payload DTB are unchanged. The new Image is `ec3baca0…`, masked `56f712ec…`.
The initramfs `e11d6972…` changes only the KMS test binary. `validate`
passed with the derived pins. Checks run: `check-phase6d.sh`,
`check-kms-test.sh` (host strict and QEMU), static initramfs checks,
`check-runner-suffix.sh`, `test-review-record.py` and `check-phase8.sh`. The
5H baseline passed before and after. Not repeated: Phase 7 tests and the
RAM-root emulation (unchanged code). No review record, package or device
operation. CI skip requested.

## P8-1 second re-review corrections · ready for targeted re-review

**Verified locally** at `f9d3021` (code) plus the pin and documentation
commit. The three NO-GO items of the
[targeted re-review](phase-8-p8-1-independent-rereview.md) are fixed. Each
has a regression test that fails on `196e1b8`. The table is in
[packet §8](phase-8-review-packet.md#8-second-targeted-re-review-corrections-at-f9d3021).

- **Review record**: the gate reads the record once and verifies those
  same bytes. It allows exactly one decision line, and that line must be
  `approved`. There are 18 refusals, including a conflicting signed record
  and a file changed between parse and verify.
- **M1 late final flip**: the deadline is checked at each completion.
  Codex's 20 s / 300 profile gives code 7 with no success marker.
- **Runner trap**: `stop_pid` is used in both QEMU/server runners.
  `check-kms-test.sh` returns 0.

The kernel was reused because its inputs are unchanged since `434ceb1`.
`check-phase8.sh` (no build) passed and the DTBs are identical. The
initramfs `490e072c…` changes only the KMS test. The FIT is `6ce6ee8e…`.
`validate` passed. No review record, package or device operation.
CI skip requested.

## P8-1T thermal layer and readiness (host only)

**Verified locally** at `cebdcaf` plus the pin and documentation commit.
Details are in [packet §9](phase-8-review-packet.md#9-thermal-layer-option-t1-cebdcaf-as-variant-p8-1t),
and the blocker list is in [readiness](phase-8-p8-1-readiness.md).

- **Owner baseline** (owner-reported 2026-12-15): boot completed 1, slot
  `_a`, vbmeta unchanged, battery 78 %, 28 °C.
- **Thermal T1, additive.** PMK8350 ADC7 and ADC-TM5 gen2 read four stock
  thermistors (xo, quiet, sdm-skin, chg-skin). Kernel trips: passive 45000
  caps all three cpufreq domains; critical 60000 forces a power-off after
  5 s, because BusyBox `poweroff` is ignored by the stage-1 init. Values are
  °C × 1024, as in the stock table, so the trips fire at 43.9 and 58.6 °C.
  No TSENS, QFPROM, GPU or UFS change.
- **Tests:** `check-phase8-thermal.sh` (22 rejected DT mutations, the pinned
  ADC7 conversion on the host, source paths) and
  `PHASE8_THERMAL=1 check-phase8.sh`, run
  `20261216T012049Z-cebdcaff34a3-thermal`, rc 0, with a 22-line config
  delta. The display-only DTBs are byte-identical to the pins.
- **Pins:** `kernel/phase8/p8-1t.inputs`. Image `9171a939…`, masked
  `560e2e2f…`, thermal DTB `55791c77…`, FIT `99532af2…`. `validate` was
  deterministic. P8-1 and `package` are unchanged.
- **Recovery gaps re-checked:** unchanged and not closable from the host.
- **Runbook:** P8-1T pre-start temperature gate and abort rules.

Not repeated, because their inputs are unchanged: the KMS test, initramfs,
RAM root and Phase 7 suites. No review record, package or device operation.
CI skip requested.

## Eighth physical boot · Native MSM display confirmed

**Verified** [eighth-boot evidence and KMS review](phase-8-eighth-boot.md)
for P8-1T revision 2 (770dbdd and 1ec1882). The owner saw the Linux console.
MSM took over fb0 from simpledrm on card1 with DSI-1 and Writeback-1.
MDSS, DPU, DSI, PHY and Tianma bound. Refgen was enabled with two users.
The ACM shell worked and telemetry reached uptime 475.07 s without an
automatic reset. The private signed package and log are preserved.

**NO-GO for physical KMS.** Charging skin peaked at 59584 against 60000
and exceeded the 40960 entry limit throughout. All 16384 Motorola and
Perpetua conversions agree. Genuine local heating remains possible.
The existing image passed host card1, motion and cleanup checks. Physical
userspace flips, thermal clearance and recovery readiness remain open.

## Charging investigation and guarded RAM root · follow-up to 1ec1882

**Verified** the stock comparison now includes timer calibration and
the normal ADC7 compatible. See the [operation packet](phase-8-kms-operation-review.md)
and [Android sampling design](../docs/phase-8-thermal-comparison.md).
USB contribution remains **Inaccessible** from available logs.
The archived image remains byte-identical. Physical NO-GO continues.

**Verified** on the host with this overlay. The display-only unit waits
for guard readiness with a 10 s startup timeout. Denial binds to the
guard and has automatic restart disabled. The guard checks four enabled
thermistors at 10240–40960 and the enabled PM7325 alarm at 37000 before
readiness. It resamples after one-second sleeps, exits at 45000 or above
on any thermistor, and rejects missing, duplicate, invalid, disabled or
unexpected zones. Six seconds without a watchdog notification also fails
the guard. The 60000 kernel trip and 5000 ms forced fallback are unchanged.
None of these RAM-root changes affect the stage-1 image.

- `tests/check-phase8-guard.sh` passed 15 fixture cases including the
  eighth-boot peak, runtime sensor loss and failed notifications.
- Copied the existing root under a mapped user namespace, merged the
  display-only overlay and verified the units with systemd-analyze.
  `PHASE8_ROOT_DIR=<scratch-root> tests/check-phase8-rootfs.sh` passed
  with the existing 307-package inventory and exact guard files.
- Packed the scratch root with `tools/rootfs-transfer/make-image.sh`.
  `PHASE8_REAL_ROOT=1 PHASE8_ROOT_IMAGE=<scratch-image-dir> tests/check-phase8-initramfs.sh`
  passed timeout, corrupt transfer, synthetic switch and real root.
  The 587787286-byte test archive had SHA-256
  `73b9586261fe5c3572e1568b1fb07c0a7826eea03e8344c38bd978c7cd298fa6`.
  QEMU reached systemd 262.2 at 88.40 s and the guard rejected the
  sensorless guest at 93.59 s before readiness. Live service teardown
  with real thermistors remains unverified. The old default root is
  stale and should fail the overlay comparison. Use the updated overlay
  for the next independently reviewed transfer.

## Android charging sample and register replay

**Verified** [PM7325B routing and acquisition review](phase-8-charging-path.md)
at 2b2a6c1 plus the focused host test. The owner reported 36280 on
Android at full battery and 7 W. Linux reported 59450 while XO differed
by only 23 table units. No wrong selector or calibration write was
demonstrated in 768 modeled cases. Live GPIO bias and power remain open.
The [matched comparison](../docs/phase-8-thermal-comparison.md) precedes
further hardware decisions. No thermal or display changes.

## Stock Android A/B/A2 · owner evidence

**Verified** [capture analysis and next action](phase-8-charging-path.md).
Charging skin 30529 → 31356 → 30388 with 3.265 W USB input at B.
The first Linux sample exceeded B by 26.44 °C. GPIO identity and live
bias are unresolved. No evidence supports adding GPIO or GLINK drivers
yet. Preserve r2 and hold KMS pending thermal and recovery clearance.

## P8-1T-ADC r1 · host candidate

**Verified** [run and review packet](phase-8-p8-1t-adc-candidate.md).
Owner confirmed SID 3 pinctrl@8800. Bias remains inaccessible and
Android discovery ends. Kernel at `9242142`, guest launcher checks and
two FIT validations passed. The original r2 archive verified. No CI or
device access. Independent review pending. Recovery, thermal clearance
and separate owner approvals remain open. Physical NO-GO.
