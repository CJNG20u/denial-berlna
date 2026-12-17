# P8-G2 candidate: Adreno 642L GPU acceleration (host only)

**Status 2026-12-17: r4; independent re-review GO for host packaging and
one temporary RAM-only diagnostic boot. No blocking findings. Awaiting the
owner-signed review record; the boot needs separate owner approval.**
- **r1 review** ([verbatim](phase-8-p8-g2-r1-independent-review.md)):
  packaging GO, boot NO-GO on B1–B3.
- **r2 re-review** ([verbatim](phase-8-p8-g2-r2-independent-review.md)): B1
  and B3 closed; B2 still open (B2a, B2b).
- **r3** changed only the initramfs (probe and diag). Its re-review
  ([verbatim](phase-8-p8-g2-r3-independent-review.md)) closed B2a and most of
  B2b. One part stayed open: the collector silently skipped records that
  kmsg overwrote unread.
- **r4** changes only the initramfs again: a gap-aware collector, a stricter
  scan, and tests that drive the real collector. §10 maps every finding to
  its fix. Its re-review
  ([verbatim](phase-8-p8-g2-r4-independent-review.md)) closed B2b, found no
  new blocking findings, and gave GO for packaging and for one temporary
  RAM-only diagnostic boot.
No device authorization. P8-G2 is the P8-T2 image (boot #16: display, touch,
stock ADSP, PMIC GLINK battery and the thermal layer all working) plus the
Phase 6F GPU candidate and GPU thermal protection. It changes the kernel Image
(three config options), the DTB (GPU node and two TSENS zones) and the
initramfs (GPU firmware, a bounded GPU probe, thermal rules for the two GPU
zones). The cmdline, U-Boot, ABL and the rootfs (`6cea4766`) stay G1/T2's.

## 1. What is reused (Phase 6F/6G/6H)

| From | Reused as is | Changed for G2 |
|---|---|---|
| 6F GPU DT ([berlna-gpu.dtsi](../kernel/phase6f/berlna-gpu.dtsi)) | GPU `okay`; no speed-bin cell (F2); OPPs 315 and 450 MHz only, without `opp-supported-hw` (F1); ZAP `qcom/sm7325/motorola/berlna/a660_zap.mdt` with the kodiak carve-out (F3) | Included on top of the G1 DTB instead of the 5H one |
| 6F F4 | `msm.separate_gpu_kms=1` (already on the G1 cmdline) | — |
| 6F F5 firmware ([gpu-firmware.py](../scripts/host/gpu-firmware.py)) | The device's own signed ZAP and the stock SQE/GMU, pinned and checked (SHA-384 segment table, Motorola chain, SM7325 binding) | Staged in the initramfs (§4) |
| 6F F6 option A ([gpu.config](../kernel/phase8/gpu.config)) | `QCOM_TSENS=y` with `NVMEM_QCOM_QFPROM=y` for its Kconfig dependency; `efuse@784000` stays disabled, so the QFPROM driver binds nothing | Only the two GPU zones enabled (§3) |
| 6F `msm-gpu-diag` ([source](../tools/gpu-diag/msm-gpu-diag.c)) | `info` and `submit`, unchanged source and flags, pinned UAPI | Built static into the initramfs; run once, bounded |
| 6G Mesa analysis | `0x06030500` family is served by freedreno (FD643) | The G1 rootfs's ALARM Mesa 26.3.1 is used, not `mesa-denial`: it has `msm_dri.so` and the same family table; no Turnip, so GLES only |

## 2. Kernel (Verified, host build)

Delta over the P8-T2 config: exactly
`CONFIG_SC_GPUCC_7280 m -> y`, `CONFIG_NVMEM_QCOM_QFPROM n -> y`,
`CONFIG_QCOM_TSENS n -> y` ([recorded](../kernel/phase8/config-delta-thermal-glink-gpu.expected)).
`ARM_QCOM_CPUFREQ_NVMEM` becomes visible and stays unset. Everything the GPU
needs was already built in: `DRM_MSM`, `QCOM_MDT_LOADER`, `QCOM_SCM`,
`ARM_SMMU_QCOM`, `QCOM_LLCC`, `QCOM_OCMEM`, `PM_DEVFREQ`, `DEVFREQ_THERMAL`,
`QCOM_AOSS_QMP`, `INTERCONNECT_QCOM_BCM_VOTER`. GPUCC was a module, and the
RAM-only initramfs loads none: it supplies the Adreno SMMU and GMU clocks (the
5H `-110` suspect, 6F).

The storage gate's only finding is `CONFIG_NVMEM_QCOM_QFPROM=y`, as 6F F6
option A predicted. `tests/check-phase8.sh PHASE8_GPU=1` accepts exactly that
string and fails on anything else. The built Image contains `adreno_driver`,
`a6xx_gpu_funcs`, `gpu_cc_sc7280_driver`, `tsens_driver`, `qfprom_driver` and
`qcom_mdt_load`; no UFS, no KUnit.

## 3. DTB (Verified, [phase8-gpu-dtb.py](../scripts/host/phase8-gpu-dtb.py))

The G2 DTB is the G1/T2 DTB (`056ce90f…`, byte-identical in this run) plus:

- the 6F GPU node (above);
- `status = "disabled"` on the 25 TSENS zones other than `gpuss0-thermal`
  and `gpuss1-thermal`.

With `QCOM_TSENS` built in, every TSENS zone would otherwise register (27 of
them). The G1 admission, boot watch and session guard accept only zones they
know. Perpetua's `thermal_of` registers only available zone nodes, and `tsens`
continues past a sensor without a zone. The two GPU zones keep their kodiak
trips: passive 95 °C cooling the GPU through devfreq, critical 110 °C. The CPU
TSENS zones stay off, as in G1: no regression, and enabling them is a later
step (§7).

**r2 (review B1).** r1 normalized renumbered phandles numerically. A plain
integer that happened to equal a phandle could therefore pass: the review's
CPU `reg` change did. r2 does no phandle normalization at all:
1. The checker recompiles each preprocessed source and requires a byte-equal
   DTB, proving it is the pinned DTB's source.
2. It compares `dtc`'s source-to-source output, in which every reference
   stays symbolic (`<&label …>`). The comparison is literal, with only the
   generated `phandle` properties dropped.
3. Labels must name the same nodes, and `/memreserve/` entries must be equal.

Any changed integer is a difference. The checker also states the invariants
directly:
- eFuse and UFS are off;
- GMU, GPUCC, the Adreno SMMU, both TSENS blocks, display and touch SPI are on;
- the OPPs are exactly 315 and 450 MHz;
- the ZAP is named, with its carve-out;
- each GPU zone has its two trips and a passive map to the GPU.

It rejects 25 mutations of the passing tree, among them:
- the review's CPU `reg` change;
- an interrupt number;
- a retargeted reference;
- an added `/memreserve/`;
- a re-enabled CPU zone;
- a raised GPU trip;
- a dropped cooling map;
- a kept 550 MHz OPP;
- an `opp-supported-hw` mask;
- an enabled eFuse;
- a renamed ZAP.

The upstream schema adds nothing new, and the supplier gate passes.

## 4. Initramfs (Verified, reproducible)

`scripts/host/phase8-adc-initramfs.sh OUT --gpu 17-8-2 ADSP_DIR TOUCH_FW_CPIO GPU_FW_DIR`
is the G1 `--glink` build (still reproduces G1 r2 `19827fbe…` exactly) plus:

- **Firmware** (pinned, read-only, mode 0444):
  - `a660_zap.mdt`/`.b00`–`.b02` next to the ADSP, at the DTB's ZAP path;
  - `a660_sqe.fw` and `a660_gmu.bin` in `lib/firmware/qcom/`.

  These are the stock `T1RMS33.1-110-17-12` files, checked by
  `gpu-firmware.py zap` and `microcode` before and after staging.
  **Decision for review:** the stock SQE/GMU, not linux-firmware's. There is
  no local linux-firmware copy, and nothing is downloaded. 6F called this a
  hardware-test choice.
- **`msm-gpu-diag`**: static aarch64, `-Werror`, pinned UAPI.
- **[g1-admission-g2.patch](../tools/g2/g1-admission-g2.patch)**: each THERM
  row and the live zones hold exactly 8 zones. `gpuss0/1` must read 10000 to
  55000 for entry admission. The default limit is 79999, used by the running
  checks of `admit-glink`; like the guard, 80 °C and above fail. Any other TSENS zone, a G1 6-zone row or a
  missing, duplicate or invalid GPU reading refuses admission.
- **[session-guard-g2.patch](../tools/g2/session-guard-g2.patch)**: GPU zones
  at most 55 °C at entry; the session stops at 80 °C, 15 °C under the
  kernel's passive trip. The 10 s line adds the GPU frequency and each CPU
  policy's current and maximum frequency.
- **[boot-watch-g2.patch](../tools/g2/boot-watch-g2.patch)** (r4): boot-watch's
  kernel-record collector dedups by kmsg sequence number when `cat` restarts
  after an overwrite (`EPIPE`). It accepted forward gaps silently. Now it
  writes `K[ts] <0> BERLNA-KWATCH gap lost=N seq=A..B` in sequence position,
  before any filtering. Only the G2 initramfs carries this patch.
- **[g2-gpu-probe](../tools/g2/g2-gpu-probe) r4** via
  [rootfs-step-g2.patch](../tools/g2/rootfs-step-g2.patch). The step runs:
  1. a cancel check;
  2. the probe, which may refuse;
  3. a cancel check;
  4. the final 8-zone admission, which re-reads both GPU zones after the
     probe;
  5. the firmware and guard steps;
  6. a cancel check;
  7. the switch.

  A refusal removes the root and keeps the initramfs shell (ACM) with the
  evidence; return to Android is `reboot -f`. A missing probe library also
  refuses. **There is no software fallback** (review r2, B2a): a diag `SKIP`
  cannot prove the GPU was never opened. The probe returns 0 only when all
  of the following hold:
  1. The SQE and GMU were copied into the new root.
  2. A warning-level sentinel `BERLNA-G2: probe-start NONCE` was written to
     `/dev/kmsg`, as `marker()` writes markers.
  3. `msm-gpu-diag info`, then `submit`, each under `timeout 20`, passed. Every
     line is logged as `GPU-DIAG`. `submit` now fails when either fault-counter
     read fails (r3 diag change). A cancel between them skips `submit` and
     refuses.
  4. The `probe-end NONCE` sentinel was written and reached `/run/kwatch`
     within 10 s, in boot-watch's exact `K[ts] <4> BERLNA-G2: …` form. Both
     sentinels appear exactly once and in order. Any other probe-sentinel
     record carrying this nonce (a malformed or wrong-level copy) refuses.
     Unrelated records that happen to contain the nonce are not checked.
     kmsg is sequence-ordered, so no clock is involved.
  5. There is no `BERLNA-KWATCH gap` record between the sentinels, so every
     record in the interval was collected (r4). Every record parses. None
     names the GPU (any case-insensitive `gpu`), GMU, ZAP or SMMU, or the
     GPU/GMU/GPUCC/SMMU addresses, at error level or worse (the GMU watchdog
     record is error level) or with a fault word: fault, error, fail,
     timeout, hang, hangcheck, lockup, recover, crash, watchdog, expired,
     abort, stall, WARNING, BUG, oops, panic.
  6. The devcoredump class exists (`CONFIG_DEV_COREDUMP=y`) and holds no
     dump.
  7. [session-g2.conf](../tools/g2/session-g2.conf) replaced the root's
     `session.conf`. That file drops `LIBGL_ALWAYS_SOFTWARE`,
     `MESA_LOADER_DRIVER_OVERRIDE`, `GBM_ALWAYS_SOFTWARE` and
     `LP_NUM_THREADS`, and keeps `DENIAL_NO_VULKAN=1`.

  Any failure to write, collect or parse the evidence refuses, logged as
  `GPU-PROBE REFUSE … scan=2`; it is never read as a clean result. Fault
  lines are logged as `GPU-FAULT`.

Archive r4 `80457d389b3a41da3cd249e40db696995428bcfe4849704f8997102e911edc5f`
(456 entries, 45 pinned firmware files), rebuilt byte-identically. (r1
`8fc3422f…`, r2 `04b210fc…`, r3 `90fe06d8…`.)

## 5. Host tests (Verified)

| Test | Result |
|---|---|
| `PHASE8_… PHASE8_GPU=1 tests/check-phase8.sh` (clean tree: r1 `c7f68f1`, r2 `1e6f22d`) | PASS both; config delta equal to the record; the G1 DTB in the same run is byte-identical to T2's (`056ce90f…`); r2 runs the symbolic checker |
| `tests/check-phase8-g2.sh display-gpu-r4` | PASS. Static order and read-only checks; 18 admission cases under host sh and the initramfs BusyBox (79999/80000 boundary); 6 guard cases; 52 probe cases (26 under the host shell, the same 26 under the initramfs BusyBox). **r4:** every probe case runs through the *real* patched collector (`kwatch_filter` of G1 + ADSP + G2 patches) over raw `/dev/kmsg` records from a fake kernel that numbers them and can lose some. Cases: pass; benign records; a pre-probe fault; a gap before the probe (passes); a replay without loss (passes); a gap inside the probe; a gap that hides a watchdog; info SKIP/fail/timeout; submit fail/timeout; missing firmware; GMU watchdog; "GPU did not recover"; an error-level GPU record; SMMU fault; hangcheck; devcoredump; no devcoredump class; a dead collector; a lost start sentinel; a repeated start sentinel; a missing session; a cancel between info and submit. Plus a hung diag stopped by `timeout`, 5 stubbed rootfs-step runs, and the archive (now including the patched `boot-watch`) against its sources and pins |
| `tests/check-gpu-diag.sh` | PASS (host and static aarch64 builds, QEMU selftest, refusals) with the fault-counter change (r3) and `faults_delta=unavailable` (r4) |
| `tests/check-phase8-g1.sh` | PASS (G1 layer unchanged) |
| `msm-gpu-diag selftest` (QEMU user) | PASS; `info` on the host: SKIP, no msm node |

**Not tested on the host (Inaccessible):**
- that the A642L, GMU and ZAP start;
- freedreno on this GPU;
- `deniald` with hardware GBM/EGL in the separate-KMS topology. 6G names it
  `--device`/`--render-device` (**Assumption**).

## 6. Bottlenecks: CPU, memory, rendering

Evidence: the private ACM logs `boot13-g1-r2-*/acm.log` and
`boot15-p8-t1-r2-*/acm.log` (policy lines), and `boot14-g1-r2-*/acm.log`
(guard series), under the private log directory.

- **Software rendering (Verified configuration; cost is an Assumption).**
  Flutter (Impeller) composites 1080×2460 at 144 Hz, a 6.94 ms frame
  interval, through llvmpipe limited to 4 threads (`LP_NUM_THREADS=4`), on a
  capped CPU. That this is the dominant cost is an **Assumption**: no frame
  times or CPU utilization were measured. G2 targets it.
- **CPU cap (Verified).** The guard's cap is 1804800 kHz. Each policy takes
  its highest frequency at or under the cap:
  - policy0 1804800 kHz;
  - policy4 1651200 kHz;
  - policy7 1766400 kHz.

  Boots #13 and #15 log all three. The earlier "policy7 only" reading came
  from a log tail. The cap stays in G2: no CPU TSENS zone or LMh is active,
  so the guard is the only CPU thermal bound. Raising it needs the CPU TSENS
  zones first (§7).
- **Memory capacity (Verified for the interval; broader claims are an
  Assumption).** MemAvailable stayed at 4.8–5.3 GB in the boot #14 session,
  far above the guard's 512 MiB floor. There was no capacity pressure in
  that interval. Bandwidth, cache and allocation latency were not measured.
  deniald RSS grew from 492 MB (t=110 s) to 586 MB (t=530 s). That growth is
  worth watching across a longer G2 session.
- **GPU clock ceiling (G2).** 450 MHz until the speed bin can be read: 6F
  option B, a read-only eFuse node. Stock bins go higher.
- **Refresh rate.** 144 Hz doubles the frame budget pressure versus 72 Hz. If
  G2 falls back to software, a lower panel mode is the cheapest relief
  (not done; display mode is unchanged).

Assumption: freedreno at 450 MHz composites this UI far faster than llvmpipe
on 4 capped cores. G2's markers (`GPU-DIAG`, the guard's `gpu=` and `cpu=`
fields, the renderer) show function and operating state, not speed. A claim
of acceleration needs comparative frame times and CPU utilization, measured
in the same scene on a software and a GPU session (a later step).

## 7. Not in G2 (later steps)

- CPU TSENS zones and cooling (then the CPU cap can rise).
- Speed-bin read (6F option B) and higher OPPs.
- Turnip/Vulkan: not in the rootfs.
- linux-firmware SQE/GMU instead of stock.

## 8. Pins (r4)

[p8-g2.inputs](../kernel/phase8/p8-g2.inputs). The kernel and DTB come from the
r2 clean-tree run `20261217T012611Z-1e6f22d1e95c-thermal-glink-gpu`
(`repo_changes=0`, PASS, symbolic checker). r3 and r4 did not touch the
kernel, the DTB or the harness. The initramfs is r4.

| Item | SHA-256 |
|---|---|
| Image | `2e0e7df4…83a07987`. Masked `6b98d070…`, equal to the r1 run (`c7f68f1`) and the dirty build: the same kernel, only build IDs differ |
| G2 DTB | `e336d9e4…12181a17c` (unchanged since r1) |
| initramfs `display-gpu-r4` | `80457d38…11edc5f` (rebuilt byte-identically) |
| cmdline, U-Boot, control DTB, ABL FDT | G1/T2's, unchanged |
| derived payload.dtb / kernel.gz / payload.itb | `2048c9ef…` / `7cf8b047…` / `82f33f2e…` |

`P8_VARIANT=p8-g2 phase8-package.sh validate` passes: GPU okay, UFS and eFuse
disabled (each node must exist), SPI13 okay. p8-t2 and p8-g1 still validate.

## 9. Boot plan (needs owner signature and approval)

Same gates and steps as boot #16:
1. Cool-board gate.
2. RAM-only `fastboot boot`; slot unchanged.
3. Rootfs `6cea4766` over NCM.
4. `reboot -f` back to Android.

**Deadlines** (observed and enforced by the operator, not automatic; the
guard enforces only temperatures, memory and its 900 s maximum):
- the `GPU-PROBE` result within 60 s of the final root-ready marker (after
  extraction, not the earlier SHA-256 line). The probe's own limits add up
  to about 60 s at worst: two 20 s diag limits, 10 s sentinel wait and
  overhead. So this is an operator deadline, not an enforced bound;
- the guard's `ready` within 120 s of `ROOTFS-SWITCH`;
- otherwise stop.

The guard's `ready` shows only that the guard is ready. The home screen
needs the owner's eyes. The session window is the guard's 900 s maximum, or
less at the owner's word.

**Success criteria (full):**
- `GPU-PROBE PASS info and submit, kernel records collected and clean; GPU
  session installed`;
- `GPU-DIAG` shows chip `0x06030500`, a valid GMEM and a frequency of 315 or
  450 MHz;
- the guard is `ready` with all 8 zones, both GPU zones valid after the probe;
- **positive renderer evidence**: deniald holds the Adreno render node, and
  its DRM fdinfo (`/proc/<deniald>/fdinfo/<fd>`, read-only) shows a
  `drm-engine-gpu` time that grows while the owner uses the UI. A freedreno
  renderer string from the session journal, if logged, corroborates it. The
  guard's `gpu=` field changing under use is supporting evidence only;
- the owner sees the home screen and touch still works;
- `gpuss0/1` stay below 55 °C idle and the board zones behave as on boot #16.

**Safe partial result (not success):** `ROOTFS-REFUSED GPU probe` leaves the
initramfs shell with the `GPU-DIAG`/`GPU-FAULT` evidence. Return with
`reboot -f`.

**Stop promptly and return to Android** (in addition to the standing
cool-board, thermal, recovery and time-window gates) on any of:
- a GPU zone at or above 70 °C, or rising steadily at idle;
- an SMMU or GMU fault storm, a GPU hang/recovery loop or devcoredump;
- display corruption or flicker;
- a touch regression;
- kernel warnings, a lockup or loss of console response;
- a missing or invalid thermal reading (any zone, GPU included);
- unexpected battery behaviour (discharge under charge, temperature jump);
- repeated runtime-PM, GDSC or interconnect errors;
- either deadline above missed.

**Residual risks:**
- A diag call blocked uninterruptibly in the kernel cannot be stopped by
  `timeout`. The rootfs step would then stall in the initramfs; recovery is
  the owner's power-key reset.
- A GPU-driver oops panics and reboots after 45 s (`panic_on_oops=1 panic=45`).
- If TSENS registered late, early THERM rows would lack the GPU zones, and
  admission would refuse. That fails safe: no session.

## 10. Responses to the r1 independent review

| Finding | r2 |
|---|---|
| **B1** DTB checker accepts unrelated integers that equal phandles | Fixed (§3). Literal comparison of the symbolic sources, each proven to compile to its pinned DTB; labels and `/memreserve/` compared; the review's CPU `reg` mutation and three more are self-test cases (25 in all) |
| **B2** fallback after GPU failures | Fixed (§4). Software only for an unbound GPU. Every other failure, and any fault record or devcoredump after a pass, refuses the switch and keeps the shell (16 probe and 5 step cases) |
| **B3** no cancel check after the probe | Fixed (§4). Cancellation is re-checked after the probe and right before the switch; both are tested |
| Pin-write failure and missing library continued | Both refuse now |
| 80000 accepted by admission, refused by the guard | Admission default 79999; tested at the boundary |
| `status()` reads a missing node as okay | `phase8-package.sh` requires the GPU, UFS and eFuse nodes to exist |
| QFPROM wording | The driver is compiled in; no provider binds, because `efuse@784000` stays disabled and nothing references a cell |
| §9 criteria | Deadlines, positive renderer evidence, missing telemetry, battery and PM errors added |
| §6 labels | Evidence files named; dominant-cost, memory and speed claims relabelled as Assumptions |

Unchanged by design: the kernel Image, the G2 DTB, the firmware choice and
the OPPs. The review found them nonblocking and asked to keep the pins.

**r2 re-review → r3:**

| Finding | r3 |
|---|---|
| **B2a** `SKIP no msm render node` does not prove the GPU was never opened | Fixed. No software fallback: every unsuccessful `info` refuses (tested for SKIP, fail and timeout) |
| **B2b** GMU watchdog missed | Fixed. Any GPU/GMU/GPUCC/ZAP/SMMU record at error level or worse refuses; `watchdog`, `expired`, `abort`, `stall` and `panic` were added to the fault words. The review's exact record is a test case |
| **B2b** scan failure read as clean | Fixed. The scan returns 0 clean, 1 fault, 2 unavailable; 2 refuses. The result comes back through command substitution, not a file redirect |
| **B2b** no proof the collector consumed the probe interval | Fixed. Start and end kmsg sentinels; the end one must reach `/run/kwatch` within 10 s; records are taken between the sentinels by order, not by clock |
| **B2b** unreadable fault counters | Fixed in `msm-gpu-diag submit`: either failed `MSM_PARAM_FAULTS` read fails the submit |
| Probe comment on boot-watch timing | Corrected: the collector reads `/dev/kmsg` continuously |
| Cancel between `info` and `submit` | Added |
| Deadline anchoring; operator versus automatic | §9 clarified |
| DTB checker limits | Documented here: it drops every `phandle` property and ignores node, property and `/memreserve/` order. That is sound for this pinned pair, which compiles byte-identically from sources whose references are all symbolic. It is not a general proof of DTB equivalence. Reproduce with DTC v1.8.1, as in the run |

**r3 re-review → r4:**

| Finding | r4 |
|---|---|
| **B2b** both sentinels survive while records between them were overwritten unread | Fixed. [boot-watch-g2.patch](../tools/g2/boot-watch-g2.patch) records every forward sequence gap, before filtering, as `BERLNA-KWATCH gap`; the scan refuses an interval containing one. Replays still dedup. Tested through the real collector: a gap in the interval refuses, a gap before it and a replay without loss pass |
| Tests bypassed the real collector | Fixed. All probe cases go through the patched `kwatch_filter` over raw kmsg records, under the host shell and the initramfs BusyBox |
| Missing start with surviving end; repeated sentinels | Tested; both refuse |
| Sentinel structure | Exact `K[ts] <4> BERLNA-G2: probe-… NONCE` form required; another probe-sentinel record of the nonce in any other form refuses |
| devcoredump class availability | Required (`scan=2` without it); tested |
| "GPU did not recover" and DRM prefixes | Fixture added; any case-insensitive `gpu` now counts as a GPU identifier (conservative) |
| Misleading `faults_delta` after a failed read | Prints `unavailable` |
| §9 marker text and the 60 s deadline | Corrected |
| Asynchronous recovery work after the end sentinel | Not covered by the bracket (Assumption in the review). The final admission and the guard keep watching temperatures, and the stop criteria cover later GPU faults |
| Individual `MSM_PARAM_FAULTS` ioctl failures | Not unit-tested on hardware paths. The C change was verified by the review and compiles with `-Werror` for host and aarch64 |

**r4 re-review:** GO for packaging and for one temporary RAM-only diagnostic
boot; B2b closed; no new blocking findings. Nonblocking notes, kept as-is
for this candidate:
- The nonce rule covers only malformed probe-sentinel records; §4 now says
  so.
- The replay fixture repeats benign records, and the lost-start and
  repeated-start fixtures assert the generic `scan=2` rather than sentinel
  counts.
- The fake kernel does not reproduce live `EPIPE` timing; the review
  covered that by reading the source.
- The archive check takes the expected `boot-watch` mode from the archive
  itself.
- The fault scan sees only the records the collector keeps; asynchronous
  faults after the end sentinel stay with the guard and the §9 stop
  criteria.
