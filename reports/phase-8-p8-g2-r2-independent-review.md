<!-- Independent Codex re-review of P8-G2 r2 (read-only sandbox), verbatim. Responses: phase-8-p8-g2-candidate.md section 10. -->

# P8-G2 r2 independent re-review

| Decision | Verdict |
|---|---|
| Host packaging of the pinned r2 candidate | **GO** |
| One temporary RAM-only diagnostic boot | **NO-GO** |

**Verified** — Reviewed `1e6f22d` and `5f866a6` against `c8cc36e`, the supplied build evidence, the initramfs archive and Perpetua `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`.

B1 and B3 are substantially resolved. **B2 remains blocking.** The revised probe can still select software rendering after attempting GPU initialization, and its fault detector misses a concrete GMU recovery condition.

All inspection was host-only and read-only. No files were modified, no network or device commands were run, and no supplied binaries were executed.

## Blocking findings

### B2a — `SKIP no msm render node` does not establish that the GPU was never opened

**Verified.** [msm-gpu-diag.c:135–166](tools/gpu-diag/msm-gpu-diag.c#L135) silently continues when:

- Opening a render node fails.
- Opening succeeds but `driver_name()` fails.
- Opening succeeds but the reported driver differs.

After exhausting the directory, `open_node()` explicitly sets `errno = ENOENT`. The caller converts that into `SKIP no msm render node`, exit status 2.

The revised [g2-gpu-probe](tools/g2/g2-gpu-probe) considers precisely that combination sufficient to permit software fallback.

The pinned kernel provides a concrete counterexample.

| Perpetua source | Behavior |
|---|---|
| `msm_drv.c:310–317` | `msm_open()` calls `load_gpu()` before `context_init()` |
| `msm_drv.c:287–294` | Context allocation can fail with `-ENOMEM` |
| `msm_drv.c:241–249` | `load_gpu()` invokes `adreno_load_gpu()` |

Consequently, this sequence is possible:

1. The diagnostic discovers the MSM render node.
2. The DRM open enters `msm_open()` and initiates GPU loading.
3. Context allocation fails.
4. Userspace receives a failed `open()`.
5. `open_node()` continues and ultimately reports `ENOENT`.
6. The probe selects software rendering and permits the root switch.

A successful open followed by a failed driver-identification ioctl produces the same classification.

The software branch also bypasses the new fault-record and devcoredump checks entirely.

**Assumption** — Whether either failure occurs on this particular handset is unknown. The reachable failure path itself is verified.

**Required correction:** Distinguish positively established render-node absence from enumeration errors, open failures and identification failures. Refuse ambiguous outcomes. The simplest conservative solution for this diagnostic candidate is to refuse every unsuccessful `info` result.

Add tests exercising the actual diagnostic's node-discovery error paths. The current stubbed `SKIP` test assumes the classification that needs proving.

### B2b — The fault scanner misses an actual GMU watchdog event

**Verified.** Perpetua `drivers/gpu/drm/msm/adreno/a6xx_gmu.c:45–51` contains:

```c
dev_err_ratelimited(gmu->dev, "GMU watchdog expired\n");

a6xx_gmu_fault(gmu);
```

This is an explicit GMU fault-handling path.

The [boot-watch filter](tools/boot-watch/boot-watch#L53) retains this error-level record. The revised probe's first expression matches `GMU`, but its second expression matches neither `watchdog` nor `expired`.

A representative record is therefore missed:

```text
K[   33.000000] <3> adreno 3d6a000.gmu: GMU watchdog expired
```

**Assumption** — A subsequent recovery message, changed fault counter or devcoredump may independently expose this event. None is established as a guaranteed substitute for detecting the original record.

There are additional fail-open cases in [g2_gpu_faults()](tools/g2/g2-gpu-probe#L39):

- An unreadable or missing `/run/kwatch` produces an unsuccessful `awk` invocation, interpreted like an empty fault search.
- A failed redirection to `/run/gpu-faults` can bypass the refusal branch.
- There is no confirmation that the collector is alive and has consumed records through the end of the probe.
- The diagnostic initializes fault counters to zero and ignores the return values of the corresponding `get_param()` calls. Two unsuccessful reads can consequently appear as an unchanged counter.

**Required correction:** Detect the actual watchdog message, distinguish scan failure from a successful clean scan, and establish trustworthy evidence collection before reporting a clean GPU probe. Add regression cases for watchdog expiry, unavailable evidence and failed fault-counter reads.

## Nonblocking findings

### 1. B1 — DTB checker

**Verdict: resolved for the pinned candidate, with limitations on the general checker claim.**

**Verified** — [phase8-gpu-dtb.py](scripts/host/phase8-gpu-dtb.py) removes the r1 numeric-phandle normalization defect. It recompiles each source and compares the resulting bytes against the supplied DTB, then compares the symbolic trees.

| Concern | Assessment |
|---|---|
| Integer equal to a phandle | Compared literally. The r1 false acceptance is addressed. |
| `&{/path}` references | Retained symbolically where emitted by dtc. Explicit reference handling recognizes path syntax. |
| Property labels | Stripped from property keys. These source annotations ordinarily do not alter the compiled property. |
| Multiline properties | Unrecognized continuation lines cause rejection. Potential compatibility issue with different dtc output formatting. |
| `/delete-node/` | Comparison operates on the resulting effective tree. Unexpected surviving node removal is detected. |
| `/memreserve/` | Entries compared, but represented as dictionary keys, losing duplicate multiplicity and ordering. |
| Node labels | Complete node-label-to-path dictionaries compared. |
| Identical node names | Distinguished by full ancestor paths. |
| Compiler version | Run records DTC v1.8.1. Reproduction should retain that version. |

Two residual limitations deserve documentation.

**Verified** — The checker drops *every* property named `phandle`. It does not establish that each dropped value was automatically generated. An explicit phandle-only change can therefore escape the symbolic comparison. Likewise, comparison dictionaries discard node and property ordering.

**Assumption** — These limitations do not introduce a dangerous delta in this exact candidate. The candidate DTB is byte-identical to r1, and the same-run baseline matches the reviewed G1 pin. The checker should avoid claiming proof of arbitrary DTB semantic equivalence.

**Verified** — The supplied run contains:

- `repo_changes=0`
- `verdict=PASS`
- DTC v1.8.1
- The r2-specific `PASS G2 DTB (symbolic, literal)` record in both `runner.log` and `dtb-gpu.check`
- All 25 mutations reported rejected
- A matching SHA-256 for `dtb-gpu.check` in `SHA256SUMS`

[tests/check-phase8.sh:236–238](tests/check-phase8.sh#L236) passes both preprocessed sources and their compiled DTBs into the revised checker.

**Inaccessible** — Independent replay of that source comparison. The supplied run does not retain the `.pp` files, and the checker itself uses a temporary directory. I did not regenerate sources or write temporary files.

The recorded evidence is sufficient to establish that the r2 checker ran on the build producing the pinned DTBs.

### 2. Boot-watch record format, filtering and timing

**Verified** — The probe's timestamp expression matches the collector's actual format:

```text
K[%5d.%06d] <%d> message
```

The ADSP patch retains the original warning-and-higher filter and adds further informational categories.

| Issue | Assessment |
|---|---|
| Error and warning records | Retained at levels 0–4, subject to the collector's existing exclusions. |
| Informational records | Selected by substring. GPU-specific informational messages are not universally retained. |
| Timestamp parsing | Compatible with the actual formatted records. |
| Two-second settle | Useful allowance, without a producer-consumer synchronization guarantee. |
| Devcoredump | Supported by the candidate kernel configuration. |
| False positives | Possible from unrelated SMMU errors, unrelated devcoredumps and broad substring matching. |

**Verified** — The probe comment describing a once-per-second kernel-record copy is inaccurate. `boot-watch` continuously reads `/dev/kmsg` and flushes retained records. The one-second sleep is associated with restarting the reader following termination. ACM forwarding is separate.

**Verified** — The timestamp sources differ. Perpetua `kernel/printk/printk.c:2296` uses `local_clock()`, whereas `fs/proc/uptime.c:24–31` uses boottime with centisecond precision.

**Assumption** — During a short, continuously awake diagnostic boot these clocks should ordinarily be sufficiently close. Suspend, clock offsets and collector backlog undermine any assertion of complete interval coverage.

Conservative false refusals are acceptable here. Missed recovery events are the important concern, particularly the verified watchdog example above.

### 3. B3 — Cancellation

**Verdict: resolved for preventing handoff.**

**Verified** — Inspection of the archived `rootfs-step` confirms the following order:

1. Cancellation check after verification.
2. GPU probe, with refusal on unsuccessful return.
3. Cancellation check after the probe.
4. Fresh G1 thermal admission.
5. Firmware and guard installation.
6. Cancellation check before the switch.
7. Marker copying and transition to systemd.

A cancellation requested during a normally returning probe is observed before handoff. Refusal also leaves the diagnostic shell available.

**Verified limitation** — Cancellation does not interrupt a running diagnostic. A request during `info` can still be followed by `submit` and the settling interval. A diagnostic blocked uninterruptibly in the kernel can prevent the next cancellation check indefinitely.

There is also a small interval after the final check and before the actual transition.

These are residual limitations of cooperative cancellation. The original B3 requirement to recheck before handing off is satisfied. An additional check between `info` and `submit` would improve responsiveness.

### 4. Admission boundary and package node existence

**Verified — both fixes hold.**

- [g1-admission-g2.patch](tools/g2/g1-admission-g2.patch) applies the `79999` default to both historical and live GPU temperature checks.
- The guard accepts running temperatures below `80000` m°C.
- The archived admission script contains the corrected defaults.
- [check-phase8-g2.sh:115–117](tests/check-phase8-g2.sh#L115) covers both sides of the boundary.

**Verified** — [phase8-package.sh:145–152](scripts/host/phase8-package.sh#L145) requires a readable `compatible` property on each gated GPU, UFS and eFuse node before applying the status logic. The earlier missing-node acceptance is closed.

The G2 GPU exception still relies on the reviewed input DTB and its existing digest and delta gates.

### 5. Artifact identity and reproducibility

**Verified** — Independently calculated SHA-256 values match [p8-g2.inputs](kernel/phase8/p8-g2.inputs).

| Artifact | SHA-256 prefix | Result |
|---|---|---|
| r2 Image | `2e0e7df42cb884f6` | Match |
| r2 G2 DTB | `e336d9e41bd08a27` | Match |
| r2 initramfs | `04b210fc08e215a2` | Match |
| Same-run G1 DTB | `056ce90f10ab01e1` | Match G1 |
| G1 command line | `f9d8d8dbe088a91b` | Match |
| r1 G2 DTB | `e336d9e41bd08a27` | Identical to r2 |

**Verified** — Both r1 and r2 recorded the same masked Image digest:

```text
6b98d070c4e33394a72e96eb2cef8e7ac9c824617842d8276292a04c39a05d26
```

Both report three masked build IDs. Direct binary comparison reported 60 differing bytes, consistent with three 20-byte build IDs.

**Verified** — The U-Boot binary, configuration, control DTB, ABL FDT and command-line pin entries agree with G1. The probe source hash also matches the supplied initramfs manifest.

**Inaccessible** — Independent regeneration of the derived payload DTB, compressed kernel and FIT during this read-only review. I did not run packaging or rebuild the kernel.

The evidence supports the claim that r2 preserves the r1 kernel and DTB while changing the diagnostic userspace.

### 6. Section 9 operational criteria

**Verdict: substantially adequate, subject to the blocking probe corrections.**

| Criterion | Assessment |
|---|---|
| Probe within 60 seconds | Observable through rootfs and probe markers. |
| Session ready within 120 seconds | Guard readiness and transition markers exist. |
| Positive renderer evidence | Supported by the pinned MSM driver. |
| Eight-zone telemetry | Admission and guard explicitly account for both GPU zones. |
| Battery behavior | Guard reports status, capacity and current alongside temperature telemetry. |
| Runtime-PM and interconnect errors | Kernel logging provides evidence, subject to collection coverage. |
| Missing thermal readings | Guard refusal and stop conditions address this. |
| GPU temperature at 70 °C | Requires operator intervention before the automatic 80 °C running guard. |

**Verified** — Perpetua `msm_gpu.c:152–155` exports `drm-engine-gpu` in nanoseconds. The driver accumulates elapsed time at `msm_gpu.c:747`, and `msm_drv.c` registers the fdinfo callbacks.

Observing increasing GPU engine time on the rendering client's DRM descriptor is meaningful positive evidence of GPU work. It is considerably stronger than inferring rendering from a devfreq reading alone.

**Assumption** — The active renderer is `deniald` itself and its relevant descriptor remains observable to the diagnostic operator.

**Inaccessible** — Actual renderer ownership, counter movement, thermal behavior, battery-current conventions and runtime-PM stability on this handset.

Two clarifications would improve the packet:

- Anchor the 60-second deadline to the final `root ready` marker. `fetch-rootfs` emits SHA-256 verification before extraction, so the current wording is ambiguous.
- Explicitly distinguish operator-observed deadlines and stop conditions from automatic guard enforcement. The guard's readiness message establishes guard readiness, while successful UI presentation still requires separate evidence.

## Recommended disposition

| Finding | Status |
|---|---|
| B1 — numeric DTB false acceptance | **Closed for pinned candidate** |
| B2a — ambiguous render-node discovery | **Open, blocking** |
| B2b — missed GMU watchdog and unreliable clean-scan classification | **Open, blocking** |
| B3 — cancellation before handoff | **Closed** |
| Admission at 80000 m°C | Closed |
| Missing gated DTB nodes | Closed |
| Artifact identity | Verified against supplied evidence |
| Section 9 improvements | Acceptable with clarifications |

**Host packaging: GO.** The pinned artifacts and packaging controls support continued offline validation.

**Temporary RAM-only diagnostic boot: NO-GO.** Resolve B2a and B2b, regenerate and repin the affected initramfs and derived artifacts, and obtain a focused independent review of those changes.

No kernel, DTB, firmware or OPP change is indicated by this re-review. No hardware operation is authorized by this verdict.