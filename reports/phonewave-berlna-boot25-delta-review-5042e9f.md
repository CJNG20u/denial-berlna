# Independent delta re-review — boot #25 at 5042e9f

**Reviewer:** GPT-6, OpenAI Codex CLI (`gpt-6.3-astra`), read-only independent host review.
**Session:** Inaccessible in the returned report.
**Reviewed commit:** `5042e9f7e8fa363e592c61c83d0592a3fe158d9b`.
**Boot image reviewed:** 46,313,472 bytes, SHA-256 `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577` (unchanged).
**Package reviewed:** `SHA256SUMS` `64147e4f226f349dc702b04140fb42f7794d37c008a7c05e9bea815dc798a341`; monitor `SHA256SUMS` `e50193b18de6538f647d12963a3c7dbd01ac49a22c43f13b9b8149afd46f6db2`; `monitor/monitor.py` `87bcfd881a8ce10a36601a971e5f9d2441aff016a34d723cd05260d056320531`.
**Outcome:** NO-GO for requesting owner approval at `5042e9f`. The host monitor,
tests, plan and manifests were corrected again in the subsequent host-only
delta; the unchanged boot image requires no rebuild.

The returned review follows verbatim.

# Independent delta re-review — berlna boot #25

**Verdict: NO-GO for requesting fresh written owner approval.**

The boot image and both manifests match the supplied hashes. The packaged monitor is reproducible from the reviewed sources. However, independent testing reproduced remaining query-validation and deadline defects, and the complete PTY regression suite could not run in the current sandbox.

No physical operation is authorized by this review.

## 1. Review identification

| Field | Result |
|---|---|
| Reviewer | OpenAI GPT-6, Codex |
| Role | Independent host-only reviewer under AGENTS.md §5 |
| Session ID | Inaccessible |
| Reviewed commit | `5042e9f7e8fa363e592c61c83d0592a3fe158d9b` |
| HEAD | **Verified — exact match** |
| Tracked working-tree changes | **None** |
| Previous review baseline | `03eda10704cf7c2380e6ae1b0fad2d1e2fff66d0` |
| Review date | 2026-12-18 |

**Verified** using `git rev-parse HEAD`, `git --no-optional-locks status --short -uno`, and the commit delta. The tracked checkout remained clean at review completion.

## 2. Artifact and manifest verification

All hashes below were independently computed against the private package.

| Artifact | Computed SHA-256 | Result |
|---|---|---|
| Boot image | `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577` | PASS |
| Package `SHA256SUMS` | `64147e4f226f349dc702b04140fb42f7794d37c008a7c05e9bea815dc798a341` | PASS |
| `monitor/SHA256SUMS` | `e50193b18de6538f647d12963a3c7dbd01ac49a22c43f13b9b8149afd46f6db2` | PASS |
| `monitor/monitor.py` | `87bcfd881a8ce10a36601a971e5f9d2441aff016a34d723cd05260d056320531` | PASS |
| `monitor/phase9_events.py` | `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708` | PASS |
| `monitor/acm-log.py` | `2cd8675ab48e799b9f775d7fabd25fd2b434e02498bf877f000a7c41a1bc2d61` | PASS |

**Verified additional checks**

- Boot image size is exactly **46,313,472 bytes**.
- Package manifest verification passed all 20 entries.
- Monitor manifest verification passed all three entries.
- Executed the generator's `files()` function in memory, including its source-pin assertions.
- Compared every generated file byte-for-byte against the packaged monitor.
- Reconstructed the monitor manifest in memory and verified byte-for-byte equality.

Relevant generator source is `scripts/host/phonewave_monitor.py:22–27,812–847`.

**Artifact integrity verdict — PASS.** This establishes package identity and monitor reproducibility. Physical compatibility remains untested.

## 3. Test results

### Requested regression suite

I executed the requested command directly.

```sh
python3 -I -B tests/test-phonewave-monitor.py
```

**Result — BLOCKED by the read-only execution environment.**

Python reached `tests/test-phonewave-monitor.py:350` and failed while creating its disposable `TemporaryDirectory`.

```text
FileNotFoundError: [Errno 2] No usable temporary directory found
```

The execution approval mechanism rejected both attempts to obtain temporary-fixture access with `approval request failed`.

The suite did not reach its PTY lifecycle tests. I cannot independently certify its reported PASS result.

### Independent in-memory reproductions

These checks executed under isolated Python with assertions enabled, using the actual generated monitor code and synthetic inputs. No device executable was invoked.

| Case | Observed result | Assessment |
|---|---|---|
| Warning before `P9BAT`, same batch | Abort latch `False` | PASS |
| Warning after `P9BAT`, same batch | Abort latch `True` | PASS |
| Prefixed contradictory responses, all four names | Rejected | PASS |
| Standalone `FAILED` alongside valid response | Rejected | PASS |
| Failure and contradiction embedded in timing line, all four names | **Accepted** | FAIL |
| Completed query evaluated at its deadline | Discarded | PASS |
| Completed query evaluated using stale pre-deadline sample | **Accepted** | FAIL |
| Shell response at 3.20 s | Accepted | PASS |
| Shell response at 4.04 s | Rejected | PASS |
| Ext4 delivered at 3.04 s with logged timestamp inside window | Rejected | PASS |
| Dispatch at 2.96 s | Rejected | PASS |
| Dispatch at 3.00 s | Accepted | PASS |
| Dispatch at 3.50 s | Accepted | PASS |
| Dispatch at 3.501 s | Rejected | PASS |
| Dispatch at 4.00 s | Rejected | PASS under documented bound |
| Dispatch at exactly 2.999 s | Rejected | Boundary discrepancy |
| Malformed qualification contents | Rejected | PASS |
| Qualification completion timestamp altered by 9 ms | **Accepted** | FAIL |
| Verified shell at 54 s, global limit reached at 55.1 s | **Exited without monitored return** | FAIL |

The dispatch tests isolated the timing predicate from unrelated qualification requirements. The global-limit test used a mocked live-loop state and transport.

## 4. Remaining findings

All source references below refer to the reviewed commit.

### C1a-R1 — Critical — Query grammar still accepts contradictory failure output

**Verified by independent reproduction.**

Source: `scripts/host/phonewave_monitor.py:294–335`.

The following condition discards an entire line based exclusively on its prefix.

```python
if not text or text.startswith('Finished. Total time:'):
    continue
```

Consequently, this synthetic successful-process output establishes rescue identity:

```text
denial-install: yes
Finished. Total time: 0.001s FAILED denial-install: no
```

The actual returned state was:

```text
values = {'denial-install': 'yes'}
errors = set()
```

I reproduced the same acceptance for `product`, `partition-size:userdata`, and `max-download-size`.

The ordinary `(bootloader)` contradiction from the previous review is correctly rejected. The unrestricted timing-line exemption leaves another route to accepting contradictory output.

This conflicts with the strict grammar asserted in `reports/phonewave-berlna-readiness-review.md:114–126`.

**Required correction**

- Validate the entire permitted timing line against the actual host-tool format.
- Reject failure markers and contradictory keyed content anywhere in the output.
- Require exactly one valid response for the requested variable.
- Add regression coverage for malformed timing lines containing contradictions, failure indicators, or additional keyed responses for all four variables.

### C1a-R2 — High — Query deadline depends on a stale caller timestamp

**Verified by independent reproduction.**

Source: `scripts/host/phonewave_monitor.py:275–295,349–358,670–704,726–738`.

The corrected deadline test precedes `poll()`, which fixes the specific case where the caller supplies a timestamp at the deadline. However, `now` is sampled before processing the newly available ACM records and is reused when the query worker runs.

The worker never refreshes the monotonic time before accepting the process result.

Independent simulated execution produced:

| Worker deadline | Supplied `now` | Actual mocked monotonic time | Result |
|---|---:|---:|---|
| 0.750 s | 0.750 s | 0.800 s | Discarded |
| 0.750 s | 0.749 s | 0.800 s | **Accepted identity** |

This models a scheduling delay between sampling the clock and observing query completion. The previous finding required enforcement at actual observation.

The same stale sample is used for deciding whether another query may start inside the observation window.

**Required correction**

Refresh the monotonic clock immediately before process launch, completion observation and evidence acceptance. Recheck the applicable deadlines after potentially blocking cleanup or output collection. Add deterministic tests that advance the clock between those stages.

### H6 — High — Global return deadline bypasses the verified-shell emergency path

**Verified by independent reproduction.**

Source: `scripts/host/phonewave_monitor.py:623–638,710–716,755–796`.

The final deadline branch is:

```python
if not returning and now >= limit:
    sys.exit('no verified console, owner power key required')
```

It does not inspect whether the shell has already been verified.

I exercised the live loop with a simulated verified shell established at 54 seconds, fresh thermal evidence, and an observation window extending beyond the 55-second return target.

At 55.1 seconds the result was:

```text
no verified console, owner power key required
```

The mocked return transport received **zero calls**.

This conflicts with the plan's verified-shell emergency-return rule in `reports/phonewave-berlna-readiness-review.md:95–101,305–323`.

**Required correction**

Route global deadline expiry through the same latched abort mechanism as other failures. Preserve the owner Power fallback when no verified shell is available. Ensure insufficient time remaining for qualification cannot defer the emergency-return decision beyond the established target.

Add live-loop regressions for verified and unverified shells approaching the global deadline.

### H5-R1 — Medium — Qualification revalidation tolerates changed timestamps

**Verified by independent reproduction.**

Source: `scripts/host/phonewave_monitor.py:81–88,138–147,158–180,189–195`.

Qualification timestamps are serialized with six decimal places, while revalidation allows differences of up to 10 milliseconds.

I supplied an otherwise valid qualification record with its query-completion timestamp changed by 9 milliseconds.

```text
validate_evidence(...) = True
errors = set()
```

Replacing the qualification with malformed contents correctly caused rejection.

The earlier arbitrary-invalid-file defect is fixed. The stated guarantee that qualification contents remain intact is still stronger than the implementation.

**Required correction**

Compare canonical serialized values against the originating session using the precision actually recorded. Apply equivalent precision to owner evidence. Keep any necessary logger timestamp tolerance separate from qualification-file integrity checks.

### L2 — Low — Dispatch tolerance has a floating-point boundary discrepancy

**Verified by independent reproduction.**

Source: `scripts/host/phonewave_monitor.py:41–43,509–514` and `scripts/host/acm-log.py:105–107`.

The plan specifies a lower dispatch boundary of 2.999 seconds. A test with millisecond-resolution timestamps produced:

```text
2.998999834060669
```

The monitor rejected that boundary as an early return.

This is a conservative false rejection. It does not establish unsafe acceptance.

**Required correction**

Use integer timestamp units or an equivalent precise comparison and test both inclusive boundaries.

## 5. Disposition of previous findings

| Finding | Status | Independent assessment |
|---|---|---|
| C1 — First abort and same-batch ordering | **Resolved** | First-error shell state is latched and batch processing stops. See lines 386–390, 623–638, 704–706. |
| C1a — Query identity and deadline | **Open** | Original prefixed contradiction and exact-deadline case fixed. C1a-R1 and C1a-R2 remain. |
| C1b — Shell and observation deadlines | **Partially resolved** | Direct late-shell and late-ext4 reproductions now fail correctly. Query timing still requires correction. |
| H1 — Ext4 ordering and binding | **Resolved in reviewed logic** | Both arrival orders supported, disk matching enforced, duplicate and late evidence rejected. Lines 447–462, 538–551, 575–583. |
| H2 — Actual shell and rescue readiness | **Partially resolved** | Valid `P9BAT` establishes shell readiness. Remaining query and global-return defects prevent closure. |
| H3 — Operation scope and orchestration | **Partially resolved** | Automatic actions and host sequence documented. Remaining implementation discrepancies require reconciliation. |
| H4 — Return and confirmation timing | **Substantially resolved** | Logged dispatch and confirmation/disconnect limits implemented. L2 remains, along with the separate global-return defect. |
| H5 — Qualification and cleanup | **Partially resolved** | Live reload, disconnect validation and creation-owned cleanup implemented. H5-R1 remains. |
| M1 — Unexpected LUN | **Resolved** | Explicit LUN 4 requirement at lines 541–543. |
| M2 — Kernel poweroff marker | **Resolved** | Explicit fault classification at lines 47, 462–463. |
| L1 — Poweroff description | **Resolved** | Plan accurately acknowledges potentially blocking output, userspace delay and kernel backstop. |

For H5, the temporary-file ownership correction is visible at lines 200–220. Exclusive creation must succeed before cleanup is enabled. The full filesystem regression could not independently execute in this sandbox.

## 6. Operation-plan reconciliation

### Verified matches

The reviewed plan correctly records:

- The exact boot image and monitor hashes.
- The automatic rescue userspace actions, including the automatic pstore mount attempt without an explicit read-only option.
- The distinction between automatic candidate behavior and prohibited additional operator actions.
- The four expected rescue query values.
- The three-second observation window following verified shell evidence.
- The capture, baseline, owner-confirmation and replay sequence.
- The five-second logged confirmation/disconnect limit.
- The limitations of userspace emergency poweroff.

I cross-checked these descriptions against the packaged init and watch hooks, the pinned logger, monitor generator and `tools/boot-watch/poweroff`.

### Dispatch-window clarification

The implementation defines:

```python
OBSERVATION_SECONDS = 3.0
TIME_TOLERANCE = 0.001
RETURN_DISPATCH_LIMIT = 0.5
RETURN_CONFIRM_LIMIT = 5.0
```

The actual intended logged dispatch interval is therefore:

**[shell readiness + 2.999 s, shell readiness + 3.500 s]**

This agrees with `reports/phonewave-berlna-readiness-review.md:156–160,318–320`.

The proposed 4.0-second upper bound in the review request is not implemented. The current 3.5-second upper bound is stricter and consistent with the committed operation plan. I would retain it unless the contract is deliberately revised and reviewed.

### Remaining discrepancies

The plan currently overstates enforcement of:

- Strict host-tool output grammar.
- Query deadlines at the actual point of observation.
- Verified-shell emergency handling at the global deadline.
- Qualification timestamp integrity.

The claimed complete regression-suite PASS remains independently unverified.

## 7. Required corrections before reconsideration

1. Close C1a-R1 by validating complete output grammar, including timing lines and failure markers.
2. Close C1a-R2 by using fresh monotonic timestamps for query launch, observation and acceptance.
3. Close H6 by applying verified-shell emergency handling at the global return deadline.
4. Tighten qualification timestamp comparisons under H5-R1.
5. Resolve the documented millisecond boundary discrepancy under L2.
6. Add deterministic regressions for each reproduced case and successfully execute the complete isolated PTY/replay suite.
7. Regenerate the monitor bundle and both affected manifests, update the operation plan and submit the changed host-side delta for independent review.

The identified defects are host-side. **No boot-image rebuild is indicated by these findings.**

## 8. Scope and limitations

**Verified:** checkout identity, tracked cleanliness, package integrity, pinned-source monitor reproduction, static implementation review and targeted synthetic reproductions.

**Inaccessible:** complete temporary-directory-dependent regression suite, physical enumeration, actual rescue FunctionFS behavior, display operation, real thermal readings, physical return behavior and fresh device preflight.

The synthetic malformed-output cases establish parser behavior. They do not establish that the current physical host tool or phone would emit those exact malformed responses.

No repository or package file was modified. No phone, ADB device, fastboot device, block device or pstore was accessed. No physical operation was performed. The report is returned here in accordance with the explicit read-only scope.

---

## Final verdict

**NO-GO — do not request fresh written owner approval for boot #25 on this revision.**

The unchanged image passes identity verification, and several previous defects are genuinely corrected. The remaining query-validation bypass, stale deadline enforcement and verified-shell emergency-return gap prevent independent clearance.

This verdict concerns readiness for requesting approval for exactly one RAM-only operation with the specified image. It grants no device-operation authority and does not waive any Phase 9 or persistent-operation recovery gate.
