# Phase 8 · Eighth physical boot and native KMS candidate

**Verified** against the owner-supplied eighth-boot capture dated 2026-12-16
UTC and the signed P8-1T revision 2 artifacts at 1ec1882, kernel build
770dbdd. **GO for reuse in host review. NO-GO for physical KMS or another
boot.** The prior [independent review](phase-8-p8-1t-r2-independent-review.md)
covers host packaging. This follow-up changes only documentation and host
tests. It grants no device permission.

## Evidence preserved

**Verified** in the private, read-only snapshot
`$OUT_DIR/preserved-phase8-p8-1t-eighth-boot/`. Originals remain in place.
The ten entries in `SHA256SUMS.preserved` include the entire package,
the separate review and signature and `eighthboot-20261216T033817Z.log`.
The manifest itself hashes to
`2185874170575ec89528101d067c4ec432013d7d0755ebc2a70bb8e9c1fb9d80`.

| Item | SHA-256 |
|---|---|
| RAM diagnostic image | `37cd371172d26d02232bfb1fe2f8fe501179adefeff867d852b629d506d6a11a` |
| FIT | `12a6a6020bd2bf965109fab051a7f373af4d67fa6b828a08a4ad646be347fc57` |
| Payload DTB | `f2e26acee3f6beb49e32963ffec46a61c17bb873bc5cceb67772be13f732a048` |
| Signed review contents | `503d39ed026fb64ae7c6dc035f1b3c1fbe9a2e408083f05d787a57469b29ec9a` |
| Embedded berlna-kms-test | `9f6516faa135fddb291db5293bdeda878a52c4c5f267c7cc1fdaf84ee9663e52` |

Both checksum manifests passed. The package record matched the detached
record. OpenSSH verified the signature against the owner's allowed signers
with principal `owner` and namespace `denial-berlna-p8-1-review`.
`tests/check-bootimg-v3.py` verified the archived image against 5H U-Boot
and the FIT. P8-1T package validation repeated successfully for
`20261216T031952Z-770dbdde7263-thermal`, including placement with the ABL
runtime guard. Attribution to the actual boot relies on the owner's account.
The ACM log alone cannot authenticate image bytes.

## Native display milestone

**Verified** from kernel timestamps. Simpledrm registered minor 0 at
0.465662 s. DPU bound DSI, then msm-kms 1.13.0 registered minor 1 at
0.550785 s. At 0.577311 s fb0 became msm-kmsdrmfb. MDSS, DPU, DSI PHY,
Tianma panel and DSI probes returned zero. WATCH at t3, t10, t30 and t60
showed enabled refgen with two users, card1, card1-DSI-1 and
card1-Writeback-1. USB ACM reached SHELL-READY. The owner confirmed
visible Linux console text and interactive input. The log records a manual
reboot request at the end, with no preceding automatic reset. The observed
3da0000 IOMMU probe timeout and GMU dependency warning remain outside this
display-only test. No GPU support is inferred.

**Inaccessible** from this run are userspace flips, visible motion and
console restoration after DRM master release. No KMS test markers appeared.

## Charging channel investigation

**Verified** by aggregating 101 THERM records from uptime 0.86 to 475.07 s.
All five fields were numeric. The maximum gap was 10.22 s. No continuous
coverage between samples is implied.

| Channel | Minimum | Maximum | Last | Last in °C using ADC7 table |
|---|---:|---:|---:|---:|
| XO | 30519 | 32177 | 32177 | 31.42 |
| Quiet | 28585 | 29612 | 28990 | 28.31 |
| SDM skin | 31865 | 33278 | 33278 | 32.50 |
| Charging skin | 58400 | 59584 | 59554 | 58.16 |
| PM7325 alarm | 37000 | 37000 | 37000 | Alarm default |

The PM7325 alarm has no IIO channel in the payload. Perpetua
`drivers/thermal/qcom/qcom-spmi-temp-alarm.c` uses 37000 as its default
and estimates temperature from alarm stages without an ADC. This value
cannot validate a nearby thermistor.

**Verified** against the private effective Motorola DT, the
[Motorola release MMI-T1RM33.1-110-17-8-2](https://github.com/MotorolaMobilityLLC/kernel-msm/tree/78c86034c0606de627dd3592d889543749703f4d)
and [Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8).

- The enabled stock zone `chg_therm` references ADC-TM channel 0x34b.
  The similarly named charger-therm-usr alias is disabled. Stock VADC
  and ADC-TM both specify PM7325B SID 3, GPIO2 0x4b with 100 kΩ pull-up,
  ratiometric calibration and 200 µs settling. VADC prescale is 1:1.
  The PM8350B macro used in berlna-thermal.dtsi expands to the same
  0x34b as Motorola's PM7325B macro. XO, quiet and SDM use 0x044,
  0x144 and 0x146. The candidate uses local monitor index 3 for 0x34b.
- Both drivers select SCALE_HW_CALIB_THERM_100K_PU_PM7 for GPIO2.
  Motorola's adc-tm-common.c reads the processed IIO value. The private
  vendor thermal-engine-berlna.conf uses chg_therm as one input to a
  weighted BACK_TEMP estimate. That composite is a different quantity.
- `tests/check-phase8-thermal.sh` now extracts Motorola's actual
  qcom-vadc-common.c table, interpolator and scaling routine. The
  100000 Ω pull-up and full scale 16384 match. Both compute integer
  resistance as 100000 × code / (16384 − code). Every table row and all
  16384 valid conversions agreed. At half scale the result is 25600 for
  25 °C. The ADC7 unit is 1/1024 °C. Dividing by 1000 overstates the
  physical estimate and the trip by the same proportion.
- Charging started at 58431 (57.06 °C) and peaked at 59584 (58.19 °C)
  at 444.90 s. The unchanged critical 60000 is 58.59 °C, leaving just
  416 units or 0.40625 °C at peak. The extrema invert to codes 3274
  and 3156 (24973 and 23858 Ω). These are inferred values. The log
  has no raw codes. The critical ADC-TM threshold is code 3115.
  All 101 samples exceeded both passive 45000 and the existing 40960
  pre-test ceiling. Cooling states were already nonzero at the first sample.

**Conclusion** A stock conversion discrepancy does not explain the high
value. The first high reading precedes any userspace graphics workload.
Treat it as potentially genuine local heat. **Inaccessible** are actual
component temperature, pre-boot heating, effective electrical bias, NTC
characteristics and unit calibration. A plausible curve alone cannot
distinguish them. The next useful evidence is a separately authorized
matched cold, idle Android baseline for the direct chg_therm channel and
peer sensors, with ambient, elapsed time, battery current and USB charging
state recorded, plus an independent local temperature reference. Compare
like units and conditions. A surface measurement cannot exclude an
internal hot spot. If stock is consistently cool under matched conditions,
review GPIO bias, ADC acquisition and charging state before any graphics
trial. If stock also reads high, resolve the thermal condition first.
No threshold, polling, cooling or emergency shutdown changes are proposed.

## Next candidate and acceptance criteria

**Verified** the archived image already contains the desired program.
Recompiling only the static ARM64 tool with the pinned UAPI reproduced
its embedded digest. Reuse the exact image above. No kernel, DTB,
initramfs, refgen, panel, PHY, USB, GPU, touch or storage changes.

**Proposed scope after clearance** is one strict display-only run with
300 flips and a 20 s rendering budget. Discovery scans card0 through
card7, requires msm-kms, skips Writeback and selects connected DSI with
an active 1080×2460 mode. Expect card1 on this topology. No permissive
driver override, touch option or new mode. Two XR24 buffers show eight
bars, white border, red/green/blue/yellow corners and a black 40-row band
advancing eight rows per flip. At 144 Hz the intended motion lasts about
2.1 s. Require video of motion, 300 completed flips, measured rate,
KMS-DONE, return of console text and a responsive ACM shell.

The per-flip wait is 1 s. Late completions fail. The independent alarm
is 35 s from setup for this profile. Exit closes the DRM fd and relies
on kernel lastclose for fbcon. A kernel hang cannot be bounded by a
userspace alarm. Keep the existing 45 s outer abort rule. Failure,
loss of ACM, absent console return or thermal errors preclude progression.
Physical cleanup still requires observation.

**Host regressions** at 1ec1882 plus this test delta, all final exit codes 0.

- `tests/check-kms-test.sh` passed ASan/UBSan, static ARM64 selftest,
  strict card1 with card0 absent and Writeback listed first, 300 flips,
  refusal without DSI, incorrect driver/mode and timeout tests.
  The blocked-output watchdog exited 9 at 16 s for a 1 s profile.
  Bochs QEMU kept 1080×2460, completed 120 flips, and three captures
  showed eight bars and band rows 2208, 36 and 284. The deliberate
  incomplete run exited 7. A subsequent capture showed console text
  on a cleared framebuffer. This emulation uses a different DRM driver.
- `tests/check-phase8-thermal.sh` passed the Motorola comparison, six
  ADC7 regressions, schema, 25 mutation refusals per composition,
  three cooling domains, 5000 ms forced fallback and 5H integrity.
- `tests/check-phase8-rootfs.sh` passed the 307-package lock and overlay,
  software rendering, guard and seed checks after a sandbox newuidmap
  failure and authorized rerun. The existing 587784277-byte RAM archive
  rehashed to `f0c5aafc13ea0f663f279406a5524faed694411bf918c2bebf93effa18ce5cc4`.
  No full kernel build, CI run or device operation in this follow-up.

## Decision and route to Denial

**NO-GO for physical execution.** Resolve the thermal discrepancy and
[recovery readiness](../docs/recovery-readiness.md), record the required
checklist, obtain independent review of the operation, a separately
approved fresh baseline and written owner authorization for the exact
image and operation. The existing [pre-start gate](../docs/phase-8-p8-1t-seventh-boot.md)
requires four healthy enabled thermistors in 10240–40960 and alarm
defaults. Prior signatures cannot authorize a new boot.

**Proposed after physical KMS success** reuse the display-only kernel,
DTB and r4 PID 1 transfer hook. Review the USB network and RAM-root
bootargs as a separate candidate with new FIT pins and review record.
Reuse Phase 7 verified transfer and systemd handoff with the Phase 8
display-only overlay. Verify the ae01000 display-controller by-path link
resolves to the native card. Keep kms_swrast, software EGL, four llvmpipe
threads and no Vulkan. Before launch address the current guard's 70000
limit above the kernel trip and its skipping of missing readings. Require
a pre-launch thermal gate and fail-closed monitoring below the kernel
limit, plus review of archive authentication, USB console and rollback.
Recheck the updated root in QEMU before review. First success means
visible Denial UI, session logs and clean console return. Input and GPU
remain separate milestones.
