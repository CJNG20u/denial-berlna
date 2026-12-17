# P8-G2 candidate: Adreno 642L GPU acceleration (host only)

**Status 2026-12-17: r1 built and host-tested; awaiting independent review.**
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

The checker compares the full node and property set against the G1 DTB.
Phandle renumbering is accepted only when both values name the same node.
The speed-bin cell loses its `phandle` because nothing references it now.
It also states the invariants directly:
- eFuse and UFS are off;
- GMU, GPUCC, the Adreno SMMU, both TSENS blocks, display and touch SPI are on;
- the OPPs are exactly 315 and 450 MHz;
- the ZAP is named, with its carve-out;
- each GPU zone has its two trips and a passive map to the GPU.

It rejects 20 mutations of the passing DTB, among them:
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
  55000 for entry admission; the default limit is 80000, used by the
  running checks of `admit-glink`. Any other TSENS zone, a G1 6-zone row or a
  missing, duplicate or invalid GPU reading refuses admission.
- **[session-guard-g2.patch](../tools/g2/session-guard-g2.patch)**: GPU zones
  at most 55 °C at entry; the session stops at 80 °C, 15 °C under the
  kernel's passive trip. The 10 s line adds the GPU frequency and each CPU
  policy's current and maximum frequency.
- **[g2-gpu-probe](../tools/g2/g2-gpu-probe)** via
  [rootfs-step-g2.patch](../tools/g2/rootfs-step-g2.patch). It runs after the
  root is verified and before the final admission and the switch.
  1. It copies the SQE and GMU into the new root.
  2. It runs `msm-gpu-diag info`, then `submit`, each under `timeout 20`, and
     logs every line as a `GPU-DIAG` marker.
  3. Only if both pass, it replaces the root's `session.conf` with
     [session-g2.conf](../tools/g2/session-g2.conf), which drops
     `LIBGL_ALWAYS_SOFTWARE`, `MESA_LOADER_DRIVER_OVERRIDE`,
     `GBM_ALWAYS_SOFTWARE` and `LP_NUM_THREADS`, and keeps
     `DENIAL_NO_VULKAN=1`.
  4. Any failure keeps G1's software `session.conf` and appends
     `DENIAL_RENDER_DEVICE=` pointing at the KMS card.

  Without that pin, `denial-session` would now pass the Adreno render node
  to a session forced into software rendering, a combination G1 never ran.
  The admission re-check after the probe covers the GPU zones.

Archive `8fc3422f653e8731246fa0fad7cbbd4ce2a364ceff60694ff2464251dd7506dc`
(456 entries, 45 pinned firmware files), rebuilt byte-identically.

## 5. Host tests (Verified)

| Test | Result |
|---|---|
| `PHASE8_… PHASE8_GPU=1 tests/check-phase8.sh` (clean tree, `c7f68f1`) | PASS; config delta equal to the record; the G1 DTB in the same run is byte-identical to T2's (`056ce90f…`) |
| `tests/check-phase8-g2.sh display-gpu-r1` | PASS. Static order and read-only checks; 17 admission cases under host sh and the initramfs BusyBox; 6 guard cases; 8 probe cases, including a hung diag stopped by `timeout`; the archive against its sources and pins |
| `tests/check-phase8-g1.sh` | PASS (G1 layer unchanged) |
| `msm-gpu-diag selftest` (QEMU user) | PASS; `info` on the host: SKIP, no msm node |

**Not tested on the host (Inaccessible):**
- that the A642L, GMU and ZAP start;
- freedreno on this GPU;
- `deniald` with hardware GBM/EGL in the separate-KMS topology. 6G names it
  `--device`/`--render-device` (**Assumption**).

## 6. Bottlenecks: CPU, memory, rendering

Verified, from the G1 boot logs (private ACM logs, boot #14 era):

- **Rendering is the dominant cost.** Flutter (Impeller) composites
  1080×2460 at 144 Hz through llvmpipe, limited to 4 threads
  (`LP_NUM_THREADS=4`), on a CPU capped by the guard. G2 targets exactly this.
- **CPU cap.** The guard limits every policy to ≤ 1.8 GHz:
  - policy0 1804800 kHz;
  - policy4 1651200 kHz;
  - policy7 1766400 kHz.

  All three policies exist; the earlier "policy7 only" reading came from a
  log tail. The governor is schedutil (cpufreq-hw). The cap stays in G2,
  because no CPU TSENS zone or LMh is active, so the guard is the only CPU
  thermal bound. Raising it needs the CPU TSENS zones first (§7).
- **Memory is not a bottleneck.** MemAvailable stayed at 4.8–5.3 GB in the
  session, far above the guard's 512 MiB floor. deniald RSS grew from 492 MB
  (t=110 s) to 586 MB (t=530 s). That growth is worth watching across a longer
  G2 session.
- **GPU clock ceiling (G2).** 450 MHz until the speed bin can be read: 6F
  option B, a read-only eFuse node. Stock bins go higher.
- **Refresh rate.** 144 Hz doubles the frame budget pressure versus 72 Hz. If
  G2 falls back to software, a lower panel mode is the cheapest relief
  (not done; display mode is unchanged).

Assumption: freedreno at 450 MHz composites this UI far faster than llvmpipe
on 4 capped cores. G2 measures it: `GPU-DIAG` lines, the guard's `gpu=` and
`cpu=` fields, and the session's renderer line.

## 7. Not in G2 (later steps)

- CPU TSENS zones and cooling (then the CPU cap can rise).
- Speed-bin read (6F option B) and higher OPPs.
- Turnip/Vulkan: not in the rootfs.
- linux-firmware SQE/GMU instead of stock.

## 8. Pins

[p8-g2.inputs](../kernel/phase8/p8-g2.inputs), from the clean-tree run
`20261217T010819Z-c7f68f15590b-thermal-glink-gpu` (`repo_changes=0`, PASS):

| Item | SHA-256 |
|---|---|
| Image | `6501e7bc…f17c604` (masked `6b98d070…`, equal to the earlier dirty build) |
| G2 DTB | `e336d9e4…12181a17c` |
| initramfs `display-gpu-r1` | `8fc3422f…5d7506dc` (rebuilt byte-identically) |
| cmdline, U-Boot, control DTB, ABL FDT | G1/T2's, unchanged |
| derived payload.dtb / kernel.gz / payload.itb | `2048c9ef…` / `ea566ea9…` / `f1ff3878…` |

`P8_VARIANT=p8-g2 phase8-package.sh validate` passes: GPU okay, UFS and eFuse
disabled, SPI13 okay. p8-t2 still validates unchanged.

## 9. Boot plan (needs owner signature and approval)

Same gates and steps as boot #16:
1. Cool-board gate.
2. RAM-only `fastboot boot`; slot unchanged.
3. Rootfs `6cea4766` over NCM.
4. `reboot -f` back to Android.

**Success criteria:**
- `GPU-PROBE PASS info and submit`;
- `GPU-DIAG` shows chip `0x06030500`, a valid GMEM and 315/450 MHz;
- the session starts with the GPU session;
- the owner sees the home screen and touch still works;
- `gpuss0/1` stay below 55 °C idle and the board zones behave as on boot #16.

A software fallback (`GPU-PROBE FAIL …`) that still reaches the home screen
is a safe partial result, not success.

**Stop promptly and return to Android** (in addition to the standing
cool-board, thermal, recovery and time-window gates) on any of:
- a GPU zone at or above 70 °C, or rising steadily at idle;
- an SMMU or GMU fault storm, a GPU hang/recovery loop or devcoredump;
- display corruption or flicker;
- a touch regression;
- kernel warnings, a lockup or loss of console response.

**Residual risks:**
- A diag call blocked uninterruptibly in the kernel cannot be stopped by
  `timeout`. The rootfs step would then stall in the initramfs; recovery is
  the owner's power-key reset.
- A GPU-driver oops panics and reboots after 45 s (`panic_on_oops=1 panic=45`).
- If TSENS registered late, early THERM rows would lack the GPU zones, and
  admission would refuse. That fails safe: no session.
