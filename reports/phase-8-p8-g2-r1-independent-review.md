<!-- Independent Codex review of P8-G2 r1 (read-only sandbox), verbatim. Responses: phase-8-p8-g2-candidate.md section 10. -->

# Independent review — P8-G2 r1

| Decision | Verdict |
|---|---|
| Host packaging of the exact pinned candidate | **GO** |
| One temporary RAM-only diagnostic boot | **NO-GO pending corrections** |

**Verified** — Reviewed repository commits `c7f68f1` and `c8cc36e`, pinned Perpetua `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`, the clean build artifacts, the initramfs, the supplied rootfs scripts and stock GPU firmware.

All inspection was host-only and read-only. No files were modified, no network or device commands were run, and no binaries from the supplied rootfs or firmware were executed.

The packaging verdict covers artifact construction and validation only. It does not constitute hardware authorization.

## Blocking findings

### B1. The DTB checker accepts unintended hardware changes

**Verified — High confidence.**

[`phase8-gpu-dtb.py`](scripts/host/phase8-gpu-dtb.py) accepts changed numeric cells whenever their old and new values happen to correspond to phandles naming the same node.

That is insufficient because ordinary integers, including register addresses, interrupt numbers and clock selectors, can also have those values.

I reproduced this against the actual reviewed DTBs using an in-memory mutation, without changing either file.

| Property | Original | Mutation | Checker result |
|---|---|---|---|
| `/cpus/cpu@100/reg` | `<0x00 0x100>` | `<0x00 0xff>` | **Accepted** |

The checker returned an empty error list.

This changes the CPU hardware identifier. It is outside the permitted GPU delta.

There are two additional weaknesses.

- Identical numeric cells are accepted without verifying that a genuine phandle reference still resolves to the same target after renumbering.
- `load()` discards `/memreserve/` entries.

**Verified** — The genuine G2 DTB passes the checker and its 20 supplied mutations. I found no evidence that the demonstrated CPU mutation exists in the actual candidate. The problem is the strength of the claimed equivalence proof.

**Required correction:** restrict phandle normalization to actual reference positions, compare ordinary numeric arguments literally, and preserve reservation information. Alternatively, independently establish exact equivalence of the pinned pair with a stricter comparison. Add the demonstrated mutation as a regression test.

### B2. GPU probe failure can proceed into a session despite evidence of a GPU fault

**Verified — Control-flow defect.**

[`g2-gpu-probe`](tools/g2/g2-gpu-probe) treats these outcomes alike.

- GPU unavailable.
- Firmware copy failure.
- GPU initialization failure.
- Submission failure.
- Diagnostic timeout.
- Potential GPU fault or recovery during submission.

Each can result in software fallback and successful return to the rootfs step.

The subsequent `g1_admit` verifies thermal conditions. It does not establish that the GPU, GMU and SMMU are healthy or quiescent.

The driver can already have enabled runtime power management, powered the GPU, initialized firmware and submitted work before the diagnostic fails. Selecting software rendering does not undo those operations.

**Assumption** — A failed GPU initialization or timed-out submission could leave recovery work, repeated interrupts, elevated power consumption or an active fault condition while the software session starts.

The packet's section 9 recognizes these as stop conditions, but the automatic fallback does not distinguish them from harmless absence.

**Required correction:** allow automatic fallback only for explicitly classified benign failures. A timeout, failed submission, GPU recovery, SMMU fault, GMU fault or devcoredump should inhibit automatic session handoff and retain the diagnostic environment.

### B3. The probe extends the cancellation window without another cancellation check

**Verified.**

The actual initramfs `usr/lib/berlna/rootfs-step` checks `/run/rootfs-cancel` after verification, then invokes the GPU probe, then performs thermal admission and proceeds toward `switch_root`.

There is no cancellation check after the probe.

The probe introduces two nominal 20-second diagnostic intervals. A cancellation issued during either interval can therefore be ignored even when the diagnostic eventually returns.

This is particularly relevant because section 9 requires prompt intervention on display corruption, abnormal heating, GPU faults and console degradation.

**Required correction:** recheck cancellation after the probe and immediately before committing to handoff. Cancellation should take precedence over installing or starting either rendering configuration.

---

## 1. Kernel configuration and storage gate

**Verified — PASS for the actual build.**

I compared the effective `config-phase8` files directly.

- T2 run `20261217T002111Z-818ed8c34d32-thermal-glink-touchcrc`
- G2 run `20261217T010819Z-c7f68f15590b-thermal-glink-gpu`

The complete effective difference is:

| Option | T2 | G2 |
|---|---|---|
| `CONFIG_SC_GPUCC_7280` | `m` | `y` |
| `CONFIG_NVMEM_QCOM_QFPROM` | `n` | `y` |
| `CONFIG_QCOM_TSENS` | `n` | `y` |
| `CONFIG_ARM_QCOM_CPUFREQ_NVMEM` | Hidden | Visible, unset |

The recorded configuration delta agrees with the actual build.

### QFPROM exception

**Verified** — Perpetua `drivers/nvmem/qfprom.c` registers a platform driver matching the Qualcomm QFPROM compatibles. Its read callback and conditional write support are established through `qfprom_probe()`.

The G2 DTB retains the disabled `efuse@784000` and removes the GPU's speed-bin consumer properties.

Consequently, ordinary DT population does not instantiate that provider, and the reviewed GPU path has no speed-bin NVMEM request.

**Assumption** — No alternative runtime platform device is synthesized for that hardware. I found no evidence of one in this candidate.

The exception is sound for this fixed DTB and kernel combination. The wording should distinguish compiled-in fuse access code from a reachable, bound fuse provider.

### Remaining gates

**Verified** — [`tests/check-kernel-storage.sh`](tests/check-kernel-storage.sh) reports every prohibited enabled option. The GPU branch accepts exactly the single expected QFPROM diagnostic. Additional enabled prohibited options change the captured output and fail the gate.

The effective configuration comparison establishes that no other storage, USB, SMMU or CPU-frequency option changed.

**Conclusion:** no observed weakening beyond the deliberate, narrowly scoped QFPROM exception.

## 2. DTB and TSENS

**Verified — Candidate appears consistent with the intended delta, subject to B1.**

The same-run G1/T2 DTB hashes to:

`056ce90f10ab01e1fd63c1656d106b9eae2871d4f7606c8a7c9c0b6588a5f1b3`

This matches the T2 pin.

I ran the read-only DTB checker using the locally available kernel-build `dtc`. It reported:

- GPU enabled.
- Speed-bin consumer removed.
- Only 315 and 450 MHz retained.
- Device-specific ZAP firmware and reserved region retained.
- Exactly 25 non-GPU TSENS zones disabled.
- Both GPU zones retained.
- UFS and eFuse disabled.
- Display, touch, GMU, GPUCC, Adreno SMMU and TSENS enabled.
- All 20 supplied negative mutations rejected.

### Disabled thermal zones

**Verified** — Pinned Perpetua:

- `drivers/thermal/thermal_of.c:140` iterates available thermal-zone children.
- `drivers/thermal/qcom/tsens.c:1333–1338` calls `devm_thermal_of_zone_register()` per sensor and continues on an error.
- The interrupt processing paths around lines 662 and 709 skip sensors without a registered thermal zone.

Missing disabled zones therefore do not inherently fail TSENS probe. A controller without matching enabled zones can continue through registration.

**Important qualification:** the same error handling can also skip an enabled GPU zone whose registration fails for another reason. The eight-zone userspace admission requirement is consequently important.

### Trips and cooling

**Verified** — The checker reports both GPU zones retain:

| Trip | Temperature | Action |
|---|---:|---|
| Passive | 95,000 m°C | GPU cooling map |
| Critical | 110,000 m°C | Critical thermal action |

**Inaccessible** — Actual TSENS readings, successful cooling-device binding, effective GPU throttling and critical-trip behavior on this handset.

The DT describes the intended protection. Physical enforcement remains unverified.

## 3. GPU bring-up and display interaction

### Firmware loading sequence

**Verified** — The pinned source establishes this sequence.

| Stage | Source | Behavior |
|---|---|---|
| DRM registration | `msm_drv.c` | Separate GPU and display DRM devices requested |
| GPU DRM open | `msm_drv.c:310–317` | Calls `load_gpu()` |
| Firmware acquisition | `adreno_device.c:68–99` | `adreno_load_fw()` followed by microcode loading |
| GPU power-up | `adreno_device.c:100–120` | Runtime PM and hardware initialization |
| GMU startup | `a6xx_gmu.c:922–1022` | Loads GMU firmware during the applicable startup sequence |
| ZAP | `a6xx_gpu.c:1137–1149,1507` | Loads signed shader firmware during hardware initialization |

The packet is substantially correct about deferred loading. More precisely, it is an open of the GPU DRM device that triggers this flow. The render node is the expected first consumer here, but the kernel mechanism is not restricted exclusively to render-node opens.

### Firmware paths

**Verified** — `a6xx_catalog.c:1091–1102` identifies `0x06030500` as `ADRENO_6XX_GEN4`, with 512 KiB GMEM and the A660 SQE/GMU filenames.

`adreno_gpu.c` implements the Qualcomm-prefixed firmware lookup and honors the DT's explicit ZAP `firmware-name`.

I independently extracted the initramfs entries in memory and compared their bytes with the supplied stock directory. All six matched.

- `lib/firmware/qcom/a660_sqe.fw`
- `lib/firmware/qcom/a660_gmu.bin`
- `lib/firmware/qcom/sm7325/motorola/berlna/a660_zap.mdt`
- Corresponding `.b00`, `.b01` and `.b02`

The initial firmware placement satisfies the reviewed lookup before root handoff.

### Display risk

**Verified** — The pinned command line contains `msm.separate_gpu_kms=1`. The display and GPU have separate DRM-device initialization paths.

**Assumption** — This reduces the risk of GPU firmware failure directly preventing KMS initialization. It does not isolate the display from shared interconnects, power infrastructure, memory traffic, interrupt load or system-wide kernel failures.

GPUCC and the Adreno SMMU can bind before a successful rendering diagnostic. Their presence therefore introduces risk even when userspace eventually selects software rendering.

### OPP selection

**Verified from the existing 6F evidence** — [`phase-6f-progress.md`](reports/phase-6f-progress.md) records six stock bins with maximum frequencies of 812, 812, 700, 608, 550 and 450 MHz, and common support for the selected 315/450 MHz levels.

**Assumption** — The stock bin evidence and RPMh level correspondence remain applicable to this exact handset and upstream operating sequence.

The conservative two-OPP strategy is justified. I found no reason to enable fuse access or higher frequencies for this diagnostic.

## 4. Stock firmware compatibility

**Verified — No static incompatibility identified.**

### SQE

`a6xx_gpu.c:985–1056` explicitly accepts `a660_sqe.fw`. The minimum-version checks for earlier A630 and A650 firmware families do not reject the A660 filename.

### GMU

I parsed the supplied GMU firmware as little-endian four-word block headers, following `a6xx_gmu.c`.

| Check | Result |
|---|---|
| Firmware length | 55,256 bytes |
| Parsed block stream ends exactly at EOF | Yes |
| Nonempty ITCM block | Present |
| Nonempty instruction-cache block | Present |
| Nonempty DTCM blocks | Present |
| A660 preallocation descriptors | Present |

The nonempty payload destinations fit the reviewed A660-family TCM and instruction-cache layout. The two stock preallocation requests at `0x60000000` and `0x60001000` fit the driver's hardcoded 16 KiB dummy allocation.

Perpetua explicitly documents its hardcoded A660 allocation assumptions in `a6xx_gmu.c:2427–2450`.

**Inaccessible** — Actual GMU startup, HFI compatibility, secure ZAP authentication and sustained runtime behavior. I could not independently establish the complete difference from linux-firmware 20261124 without the comparison firmware or external research.

**Verdict:** stock firmware choice is **nonblocking** on the available evidence. Retain the exact pins.

## 5. Admission, guard, probe and fallback

### Thermal rules

**Verified** — The patched admission code requires eight zones and validates both GPU readings.

| Check | Effective GPU range |
|---|---|
| Entry history | 10,000–55,000 m°C inclusive |
| Entry live sample | 10,000–55,000 m°C inclusive |
| Two-argument running admission | 10,000–80,000 m°C inclusive |
| Session guard entry | 10,000–55,000 m°C inclusive |
| Session guard running | 10,000–79,999 m°C |

Missing, duplicate and unexpected zones are rejected by the reviewed rules. Invalid GPU readings are rejected.

The two-argument callers in [`admit-glink`](tools/g1/admit-glink) continue to work through `${3:-80000}`.

**Nonblocking discrepancy:** exactly 80,000 m°C passes the two-argument admission functions but fails the session guard. Align both to reject temperatures at or above 80,000 m°C.

The packet's earlier 70 °C human stop threshold remains separate from these automatic checks.

### Probe ordering

**Verified** — The archived rootfs step preserves this order:

1. Root verification.
2. Cancellation check.
3. GPU probe.
4. Thermal readmission.
5. Firmware and guard preparation.
6. Root handoff.

This is correct for post-probe thermal validation, subject to B2 and B3.

### Software fallback

**Verified** — I inspected `usr/bin/denial-session` and `etc/denial/session.conf` directly from the supplied rootfs archive.

The original configuration exports the expected software settings, including `LIBGL_ALWAYS_SOFTWARE`, `MESA_LOADER_DRIVER_OVERRIDE=kms_swrast`, `GBM_ALWAYS_SOFTWARE` and `LP_NUM_THREADS=4`.

The session launcher:

- Calls `separate_render_device` when no render device is configured.
- Resolves and validates an explicitly configured render device.
- Passes a nonempty resolved render device through `--render-device`.

Pinning the display card therefore prevents automatic selection of the separate Adreno render node.

**Assumption** — Explicitly passing the KMS card as `--render-device` behaves equivalently to G1's implicit use of that card. G1 did not normally need that explicit argument. This remains a runtime compatibility question for `deniald`.

A further weakness exists in `g2_software()`. Failure to append the KMS pin only produces a marker and returns success. The missing-probe-library branch also continues without installing that pin.

These paths should refuse handoff if the required software configuration cannot be established.

**Conclusion:** the software selection is a reasonable approximation of G1's rendering configuration. It is not a demonstrated restoration of G1's hardware or power state.

## 6. Artifact identity and packaging

**Verified — PASS for the pinned inputs.**

The clean-run `RESULT` reports `rc=0`, `verdict=PASS`, and `INPUTS` records `repo_changes=0`.

I independently recomputed the actual file hashes against [`p8-g2.inputs`](kernel/phase8/p8-g2.inputs).

| Input | Result |
|---|---|
| Clean-run Image `6501e7bc…f17c604` | Match |
| G2 DTB `e336d9e4…12181a17c` | Match |
| Initramfs `8fc3422f…5d7506dc` | Match |
| Diagnostic U-Boot | Match |
| U-Boot configuration | Match |
| Control DTB | Match |
| Private ABL FDT | Match |
| G1 command line | Match |

**Verified** — [`phase8-package.sh`](scripts/host/phase8-package.sh) selects the G2 input file, checks input digests, and at lines 146–153 requires GPU `okay` while retaining disabled UFS and eFuse requirements.

An explicitly disabled GPU DTB fails the G2 status requirement. An unreviewed replacement also fails the pinned input digest.

**Nonblocking hardening:** `status()` defaults to `okay` on any `fdtget` failure. This conflates an absent status property with a missing node or read error. Explicitly require GPU node existence before accepting its status.

**Inaccessible under the read-only constraint** — I did not rebuild the initramfs, generate a payload, execute the packaging script or independently reproduce the derived FIT and compressed-kernel hashes. The existing archive matches the stated reproducible hash. The second-build reproducibility claim remains supported by the packet's recorded results.

## 7. Physical risk and section 9

**Assumption — Relative to boot #16**, G2 adds meaningful risk despite preserving the existing display, touch and battery baseline.

| Risk | Assessment |
|---|---|
| GPU heating | Two new monitored die zones help, but CPU TSENS remains unavailable |
| Power | GMU, GPUCC, GDSC, RPMh and interconnect votes introduce new active states |
| Display | Separate DRM reduces direct coupling, with shared-system failure still possible |
| Touch | No intended DT/config regression, but interrupt or system stalls can disrupt responsiveness |
| SMMU faults | Repeated translation faults could consume CPU and overwhelm the console |
| GPU hang | Recovery, devcoredump and stalled work can outlive the diagnostic process |
| Uninterruptible probe | Userspace timeout cannot terminate a task blocked indefinitely in the kernel |
| Firmware | Static compatibility looks reasonable. Authentication and startup remain untested |

The session guard samples approximately once per second. Its normal reporting interval is longer. Neither mechanism guarantees observation or intervention during a kernel-wide stall.

### Section 9 assessment

The existing stop criteria are directionally appropriate, especially the 70 °C intervention threshold, display regression, console loss and GPU fault conditions.

They are **insufficient for r1** because the automatic handoff can continue after the same failures.

Before reconsidering the diagnostic boot, I would require:

1. Resolution of B1–B3.
2. Explicit refusal of handoff after a GPU timeout, fault, recovery or failed submission.
3. Confirmation of both valid GPU temperatures after the probe.
4. A defined observation period and hard deadline covering the probe and session startup.
5. Abort on missing thermal telemetry, unexpected battery behavior or repeated power-management errors.
6. Positive evidence of actual hardware rendering for a full-success classification.

A successful diagnostic submission plus installing a configuration file does not establish that the graphical session uses freedreno. Renderer identity should be part of the success criteria.

**Inaccessible** — Current recovery readiness and fresh owner authorization were not established by this review. Existing repository gates remain applicable independently of the technical verdict.

## 8. Bottleneck analysis

The packet's section 6 mixes measured configuration, historical observations and untested performance conclusions.

| Claim | Assessment |
|---|---|
| Four llvmpipe threads | **Verified** in the supplied rootfs configuration |
| CPU cap | **Verified** guard default of 1,804,800 kHz |
| Exact historical policy maxima | **Inaccessible** independently from the supplied evidence locations |
| Historical MemAvailable and RSS series | **Inaccessible** independently from the supplied evidence locations |
| Rendering is the dominant cost | **Assumption** |
| Memory is not a bottleneck | **Assumption**, broader than available-memory evidence supports |
| 450 MHz GPU ceiling | **Verified** DT operating-point selection |
| Faster hardware composition | **Assumption** |

Three qualifications matter.

**CPU:** the guard's default ceiling is 1.8048 GHz. Describing it approximately as 1.8 GHz is reasonable. The literal claim that every policy is at or below 1.8000 GHz is inaccurate.

**Memory:** several gigabytes of available memory would support a conclusion of no observed memory-capacity pressure during the cited interval. It does not exclude memory bandwidth, cache pressure, allocation latency or graphics-buffer-related contention.

**Rendering:** 144 Hz provides a nominal 6.94 ms frame interval, compared with 13.89 ms at 72 Hz. A high-resolution software-rendered session is a plausible performance bottleneck. Display refresh rate alone does not establish the actual composition rate, frame misses or dominant CPU workload.

GPU diagnostic results, frequency samples and renderer identity demonstrate functionality and operating state. They do not measure the claimed acceleration. Comparative frame-time measurements and CPU utilization would be needed for that conclusion.

---

## Final disposition

**Host packaging — GO**, restricted to the exact pinned candidate. The kernel delta, firmware placement, input identity and package status requirements are consistent with the reviewed design.

**Temporary diagnostic boot — NO-GO for r1.** The DTB equivalence checker has a demonstrated false acceptance, the fallback can continue after potentially serious GPU failures, and cancellation is not rechecked after the newly introduced probe interval.

The firmware selection and conservative OPP table are not blockers on current evidence.

A corrected candidate should retain the existing firmware and frequency pins unless new evidence warrants changing them, address the three blocking findings, and undergo a focused independent re-review before any hardware authorization.