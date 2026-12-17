<!-- Independent Codex re-review of P8-G2 r3 (read-only sandbox), verbatim. Responses: phase-8-p8-g2-candidate.md section 10. -->

# P8-G2 r3 independent re-review

| Decision | Verdict |
|---|---|
| Host packaging | **GO** |
| One temporary RAM-only diagnostic boot | **NO-GO** |

**Verified** — Reviewed `f8abe516cf33ba533cf77f9d859f638ea87e9af4` against the prior independent review, candidate packet, private artifacts and pinned Perpetua kernel `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`.

B2a is closed. The GMU watchdog detection and fault-counter corrections are sound. **B2b remains partially open because the sentinel protocol cannot establish lossless collection across a kernel log overwrite.**

## Blocking finding

### B2b — Both sentinels can survive while intervening fault records are lost

**Verified** — [g2-gpu-probe, lines 43–69](tools/g2/g2-gpu-probe#L43) accepts a well-formed, apparently clean interval containing both sentinels. [boot-watch, lines 51–91](tools/boot-watch/boot-watch#L51) does not establish continuity across that interval.

The pinned kernel's `kernel/printk/printk.c`, `devkmsg_read()`, lines 838–843, handles overwritten records by advancing the reader's sequence position and returning `-EPIPE`.

The collector handles this with:

```sh
(while :; do cat /dev/kmsg 2>/dev/null; sleep 1; done | kwatch_filter) &
```

Its AWK filter retains sequence state across `cat` restarts:

```awk
if (seq <= last) next
last = seq
```

That removes duplicate records. It silently accepts forward sequence gaps.

**Verified — counterexample by control-flow analysis.** The following illustrative sequence is sufficient:

| Sequence | Event | Collector result |
|---|---|---|
| 100 | Start sentinel | Retained |
| 101 | Ordinary kernel record | Consumed |
| 102 | GMU watchdog expiry | Overwritten before consumption |
| 103–4999 | Kernel log burst | Reader encounters `EPIPE` |
| 5000 | First available record after restart | Accepted because `5000 > 101` |
| 5001 | End sentinel | Retained |

Both sentinels remain in `/run/kwatch`. The missing watchdog record does not. Assuming successful diagnostics and no remaining devcoredump, the probe can return success.

The end sentinel proves that collection progressed through its sequence number. It does not prove that collection was uninterrupted.

This contradicts the explicit completeness claim in [candidate §4](reports/phase-8-p8-g2-candidate.md#L142) and the B2b disposition in §10.

**Assumption** — The probability of this occurring during the proposed diagnostic boot is unknown. The r2 configuration has `CONFIG_LOG_BUF_SHIFT=17`. A fault-related logging burst is precisely when retaining evidence matters most.

#### Required correction

Establish continuity before filtering, using the raw `/dev/kmsg` sequence numbers.

For example:

- Detect forward gaps in `kwatch_filter` before severity and message exclusions.
- Emit an explicit collection-loss record into the same ordered evidence stream.
- Make the GPU scanner refuse an interval containing that record.
- Preserve deduplication for replayed records after reopening.
- Add regression cases covering a forward sequence gap between valid sentinels, overlapping replay without loss, and a gap outside the probe interval.

A dedicated sequence-aware collector would also be acceptable.

The correction should patch the G2 collector without changing previously reviewed variants unnecessarily. Regenerate and repin the affected initramfs and derived FIT.

## Nonblocking findings

### 1. B2a — Closed

**Verified** — [g2-gpu-probe, lines 72–114](tools/g2/g2-gpu-probe#L72) has removed the ambiguous software fallback.

| Condition | Result |
|---|---|
| Firmware copy fails | Refusal |
| `info` returns SKIP, FAIL or timeout | Refusal |
| Cancellation between diagnostics | Refusal |
| `submit` fails or times out | Refusal |
| Sentinel write reports failure | Refusal |
| Scanner returns nonzero | Refusal |
| Session installation fails | Refusal |
| Both diagnostics and evidence checks pass | GPU session installed |

The [rootfs integration](tools/g2/rootfs-step-g2.patch) refuses the switch on probe failure and retains cancellation checks.

The pinned `msm_drv.c:310–315` confirms that `msm_open()` calls `load_gpu()`. Removing the SKIP fallback resolves the r2 ambiguity.

I found no remaining explicit fallback after a failed or ambiguous GPU open. The collector completeness defect above can still produce a false clean pass.

### 2. Sentinel level, facility and ordering

**Verified** — The sentinel encoding is correct.

In pinned `kernel/printk/printk.c:738–797`, `devkmsg_write()` defaults to `LOG_USER`, parses the supplied priority and preserves the default facility when the supplied facility is zero.

| Property | Result |
|---|---|
| Written prefix | `<4>` |
| Facility | `LOG_USER` = 1 |
| Encoded priority | 12 |
| Collector severity | `12 % 8 = 4` |
| Warning-level retention | Yes |
| `BERLNA-DIAG:` exclusion | No |
| ADSP filter patch interference | None |

The sentinel participates in the same printk sequence ordering as kernel records. Using record order avoids the earlier clock-boundary problem.

**Verified** — `/dev/kmsg` rate limiting can silently return the requested write length without emitting a record. However, rate-limit state is initialized per open in `printk.c:936–941`, and these sentinel writes use separate redirections. More importantly, an absent sentinel causes refusal even when the write reported success.

**Assumption** — Kernel work queued by a diagnostic can emit records after the end sentinel. The bracket covers emitted records within the interval, with no assurance that all asynchronous recovery work has completed.

### 3. Fault recognition

**Verified** — The revised rule catches the concrete watchdog failure identified in r2.

| Pinned kernel evidence | r3 recognition |
|---|---|
| `adreno/a6xx_gmu.c:47` — `GMU watchdog expired` | Yes |
| `adreno/a6xx_gmu.c:90` — GMU firmware fault | Yes |
| `arm-smmu.c:425` — unhandled context fault with the matching device prefix | Yes |
| `msm_gpu.c:499` — hangcheck recovery | Yes |
| `msm_gpu.c:704` — hangcheck GPU lockup | Yes |
| `a6xx_gpu.c:1843` — GPU fault with the GPU device prefix | Yes |
| Existing `devcd*` entry | Yes |

The severity calculation at [probe line 56](tools/g2/g2-gpu-probe#L56) is correct. In `] <3> `, `RSTART + 3` selects `3`.

**Verified** — The recognition rule still depends on the subsystem-identification expression. It is not a universal detector for arbitrary DRM recovery messages. For example, `msm_gpu.c:590` contains `GPU did not recover, dropping pending submits`, whose recognition depends on its accompanying device or driver prefix.

**Recommendation** — Add the literal recovery message and actual captured-format DRM prefixes to the fixtures. Consider a case-insensitive standalone GPU identifier. Conservative false refusals are acceptable for this experiment.

### 4. Scan failure handling and BusyBox semantics

**Verified by source inspection** — The main shell-status handling is correct.

- `scan=$(g2_gpu_scan "$nonce")` preserves the command substitution's exit status.
- `verdict=$?` captures it before the logging pipeline.
- The logging pipeline cannot overwrite the saved verdict.
- AWK `match()` and `RSTART` are used correctly.
- Missing or reversed sentinels and malformed intervening records return nonzero.
- A failed AWK invocation propagates through `|| return $?`.

This closes the previous redirection-based fail-open defect.

**Verified** — The devcoredump check at lines 66–68 cannot distinguish an empty directory from an unavailable directory or failed glob traversal. The reviewed kernel enables `CONFIG_DEV_COREDUMP=y`, and the initramfs mounts sysfs.

**Recommendation** — Explicitly check availability of the devcoredump class before accepting an empty result. Also validate sentinel record structure instead of accepting arbitrary lines ending in the expected sentinel text.

The broader claim that *every* evidence-collection failure refuses is still unsupported because of the sequence-gap defect.

### 5. `msm-gpu-diag` fault-counter change

**Verified** — [msm-gpu-diag.c, lines 257–324](tools/gpu-diag/msm-gpu-diag.c#L257) correctly captures both `get_param()` return values.

`get_param()` returns zero on success and negative errno on failure. A successful fence and magic-value check cannot produce PASS when either fault-counter read failed.

Earlier failure paths remain failures.

**Recommendation** — Avoid printing an apparently meaningful `faults_delta` when either counter read failed. The current verdict is correct, but the preceding diagnostic value can be misleading.

### 6. Test adequacy

**Verified** — [check-phase8-g2.sh, lines 173–261](tests/check-phase8-g2.sh#L173) defines 21 ordinary probe cases and five BusyBox repetitions, plus the separate hung-diagnostic check.

The fixtures cover the principal r2 defects, including watchdog expiry, SKIP, malformed evidence, a dead collector and cancellation.

However, the test substitutes direct file appends for `/dev/kmsg` and injects records directly into the simulated `/run/kwatch`. Consequently, it bypasses the actual collector and its sequence handling.

| Coverage | Assessment |
|---|---|
| Probe decision branches | Good |
| BusyBox shell and AWK compatibility | Reasonable |
| Actual collector filtering and replay | Missing |
| Forward sequence loss | Missing |
| Individual fault-counter ioctl failures | Missing |
| Missing start with surviving end | Missing |
| Duplicate or reversed sentinels | Missing |

The generic submit-failure fixture verifies the shell's response to a nonzero result. It does not independently test the C implementation's two counter-read failures.

**Inaccessible under the requested read-only review** — I did not execute the test suite or rebuild the archive. Those workflows create files. The reported PASS results remain packet evidence.

### 7. Artifact identity and packaging

**Verified** — Independently calculated SHA-256 values match [p8-g2.inputs](kernel/phase8/p8-g2.inputs).

| Artifact | SHA-256 | Result |
|---|---|---|
| r2 Image | `2e0e7df42cb884f66b7dcd0e0ac2f54a4c24483932572a9f32e88a7d83a07987` | Match |
| r2 G2 DTB | `e336d9e41bd08a2715ab74f136add7ff49340ef99e9d1debbbeba2812181a17c` | Match |
| r3 initramfs | `90fe06d86e934e5dcc187de3e9f2f7f4128199731babed01466243a8e5a19279` | Match |
| Derived FIT pin | `05bebe2c31fa8fff8beea7c924869afe34d3ebb87be730d4f862a9a7f22aac7d` | Present |

Additional verification:

- The r2 run's `RESULT` records `rc=0`, `verdict=PASS`.
- The archived GPU probe compares byte-for-byte equal to the repository source.
- The archived diagnostic binary matches its MANIFEST digest `10ad1496…d401c24`.
- The packaging script enforces derived artifact digests before packaging.
- The r3 commit contains no kernel, DTB checker or kernel harness changes.

**Inaccessible** — I did not find a retained r3 FIT to hash independently. The derived FIT digest is verified as pinned, with successful validation reported by the packet. Independent regeneration was outside this read-only review.

The **host packaging GO** remains appropriate.

### 8. Section 9 boot plan

**Verified** — The plan retains appropriate diagnostic constraints, including:

- Explicit operator-observed deadlines.
- Eight-zone thermal admission and monitoring.
- Positive renderer evidence through growing DRM engine time.
- Separate criteria for a safe partial result and full success.
- Recovery provisions for uninterruptible diagnostics.
- Recognition that guard readiness alone does not establish a working graphical session.

Two documentation corrections remain:

1. The expected success marker in §9 still says `no fault records`. The actual r3 marker says `kernel records collected and clean; GPU session installed`.
2. The 60-second deadline includes two 20-second diagnostic limits, up to 10 seconds of sentinel waiting and approximately 10 seconds of remaining overhead. This is an operator deadline, not an enforced upper bound on the complete probe.

**Assessment** — The operational plan is adequate once the evidence-continuity blocker is resolved. It does not compensate for an automatic false clean pass.

## Final disposition

| Finding | Status |
|---|---|
| B1 — symbolic DTB validation | Closed, unchanged |
| B2a — ambiguous SKIP fallback | **Closed** |
| B2b — GMU watchdog recognition | Closed |
| B2b — scanner exit-status propagation | Closed |
| B2b — unreadable fault counters | Closed |
| B2b — collector completeness across overwrite | **Open, blocking** |
| B3 — cancellation | Closed, unchanged |

**Host packaging: GO.**

**One temporary RAM-only diagnostic boot: NO-GO.** Correct the collector continuity defect, exercise it with sequence-aware fixtures, regenerate the affected artifacts and obtain a focused review of those changes.

This review grants no hardware authorization. No files were modified, no network commands were run, and no device was accessed.