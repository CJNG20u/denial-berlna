# P8-G2 candidate: Adreno 642L GPU acceleration (host only)

**Status 2026-12-17: r2 (resolves r1 review B1–B3); awaiting focused re-review.**
The r1 independent review ([verbatim](phase-8-p8-g2-r1-independent-review.md))
gave GO for host packaging and NO-GO for the boot, with three blocking
findings. §10 answers each one.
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
- **[g2-gpu-probe](../tools/g2/g2-gpu-probe) r2** via
  [rootfs-step-g2.patch](../tools/g2/rootfs-step-g2.patch). The step runs:
  1. a cancel check;
  2. the probe, which may refuse;
  3. a cancel check;
  4. the final 8-zone admission, which re-reads both GPU zones after the
     probe;
  5. the firmware and guard steps;
  6. a cancel check;
  7. the switch.

  A refusal removes the root and keeps the initramfs shell (ACM) for
  diagnosis, like an admission refusal. A missing probe library also
  refuses. The probe:
  1. copies the SQE and GMU into the new root (a failure refuses);
  2. runs `msm-gpu-diag info` under `timeout 20`, logging every line as a
     `GPU-DIAG` marker;
  3. **software**, only when `info` reports `SKIP no msm render node`. No
     msm render node means the GPU never bound, so nothing opened, powered or
     loaded it. G1's software `session.conf` stays, plus one line pinning
     `DENIAL_RENDER_DEVICE` to the KMS card. Without that pin,
     `denial-session` would hand the Adreno node to a session forced into
     software rendering. If the pin cannot be written, it refuses;
  4. **refuses** on any other `info` result, a `submit` failure or timeout;
  5. after both pass, waits 2 s and scans `/run/kwatch` (boot-watch's
     continuous kernel-record copy) from the probe's start. Any GPU, GMU,
     GPUCC, ZAP or SMMU line with fault, error, fail, timeout, hang,
     hangcheck, lockup, recover, crash, WARNING, BUG or oops, or any
     devcoredump, refuses and is logged as `GPU-FAULT`;
  6. only then replaces `session.conf` with
     [session-g2.conf](../tools/g2/session-g2.conf). That file drops
     `LIBGL_ALWAYS_SOFTWARE`, `MESA_LOADER_DRIVER_OVERRIDE`,
     `GBM_ALWAYS_SOFTWARE` and `LP_NUM_THREADS`, and keeps
     `DENIAL_NO_VULKAN=1`. A failed install refuses.

Archive r2 `04b210fc08e215a21c58c18a31ee4242a66abfdcbfb76d441881c5d2c7829701`
(456 entries, 45 pinned firmware files), rebuilt byte-identically. (r1 was
`8fc3422f…`.)

## 5. Host tests (Verified)

| Test | Result |
|---|---|
| `PHASE8_… PHASE8_GPU=1 tests/check-phase8.sh` (clean tree: r1 `c7f68f1`, r2 `1e6f22d`) | PASS both; config delta equal to the record; the G1 DTB in the same run is byte-identical to T2's (`056ce90f…`); r2 runs the symbolic checker |
| `tests/check-phase8-g2.sh display-gpu-r2` | PASS. Static order (cancel, probe, cancel, admission, cancel, switch) and read-only checks; 18 admission cases under host sh and the initramfs BusyBox, including the 79999/80000 boundary; 6 guard cases; 16 probe cases (pass, unbound GPU, SKIP for another reason, info/submit failure and timeout, missing firmware, SMMU fault, GMU timeout, hangcheck, devcoredump, a fault from before the probe ignored, missing session) plus a hung diag stopped by `timeout`; 5 stubbed rootfs-step runs (pass switches; probe refusal, missing library and cancellation during or after the probe keep the shell and remove the root); the archive against its sources and pins |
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

## 8. Pins (r2)

[p8-g2.inputs](../kernel/phase8/p8-g2.inputs), from the clean-tree run
`20261217T012611Z-1e6f22d1e95c-thermal-glink-gpu` (`repo_changes=0`, PASS,
with the r2 checker):

| Item | SHA-256 |
|---|---|
| Image | `2e0e7df4…83a07987`. Masked `6b98d070…`, equal to the r1 run (`c7f68f1`) and the dirty build: the same kernel, only build IDs differ |
| G2 DTB | `e336d9e4…12181a17c` (unchanged from r1) |
| initramfs `display-gpu-r2` | `04b210fc…7829701` (rebuilt byte-identically) |
| cmdline, U-Boot, control DTB, ABL FDT | G1/T2's, unchanged |
| derived payload.dtb / kernel.gz / payload.itb | `2048c9ef…` / `7cf8b047…` / `9804e445…` |

`P8_VARIANT=p8-g2 phase8-package.sh validate` passes: GPU okay, UFS and eFuse
disabled (each node must exist), SPI13 okay. p8-t2 and p8-g1 still validate.

## 9. Boot plan (needs owner signature and approval)

Same gates and steps as boot #16:
1. Cool-board gate.
2. RAM-only `fastboot boot`; slot unchanged.
3. Rootfs `6cea4766` over NCM.
4. `reboot -f` back to Android.

**Deadlines:**
- the probe's `GPU-PROBE` result within 60 s of `ROOTFS` verification;
- the session's `ready` within 120 s of the switch;
- otherwise stop.

The session window is the guard's 900 s maximum, or less at the owner's word.

**Success criteria (full):**
- `GPU-PROBE PASS info and submit, no fault records`;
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

**Partial results (safe, not success):**
- `GPU-PROBE SOFTWARE` (GPU never bound) reaching the home screen;
- `ROOTFS-REFUSED GPU probe` leaving the initramfs shell with the
  `GPU-DIAG`/`GPU-FAULT` evidence. Return with `reboot -f`.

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
