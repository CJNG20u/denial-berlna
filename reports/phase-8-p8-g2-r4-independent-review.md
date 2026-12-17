<!-- Independent Codex re-review of P8-G2 r4 (read-only sandbox), verbatim. Responses: phase-8-p8-g2-candidate.md section 10. -->

# P8-G2 r4 independent re-review

| Decision | Verdict |
|---|---|
| Host packaging | **GO** |
| One temporary RAM-only diagnostic boot | **GO** |

**Verified** — Reviewed `14011656e7519b9c9c54cc937be69cdc070269b7`, the r3 independent review, candidate packet, private r4 archive, r2 build evidence and pinned Perpetua kernel `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`.

## Blocking findings

**None identified. B2b is closed.** The r4 collector resolves the specific overwrite-induced false clean pass demonstrated in the r3 review.

The boot verdict is an independent technical recommendation. It grants no hardware authorization and remains subject to the standing recovery, signature and owner-approval gates.

## Nonblocking findings

### 1. Collector continuity — B2b closed

**Verified** — [boot-watch-g2.patch](tools/g2/boot-watch-g2.patch) inserts the gap check after replay deduplication and before updating `last` or applying message exclusions.

```awk
if (seq <= last) next
if (last >= 0 && seq > last + 1) {
    ...
}
last = seq
```

The resulting behavior is correct for the reviewed kernel interface.

| Situation | Result |
|---|---|
| First observed sequence is greater than zero | Establishes baseline without reporting earlier loss |
| Consecutive records | No gap |
| Forward jump after overwrite | One ordered gap record covering the entire missing range |
| First record following loss would normally be filtered | Gap still emitted |
| Overlapping replay after restart | Previously consumed sequences discarded |
| Gap before start sentinel | Outside the scanned interval |
| Gap between sentinels | Refusal, `scan=2` |
| Start sentinel overwritten unread | Refusal because start is absent |
| End sentinel overwritten unread | Refusal after bounded sentinel wait |

**Verified** — Pinned `kernel/printk/printk.c:838–843` advances the reader position and returns `-EPIPE` on overwrite. The existing [boot-watch collector](tools/boot-watch/boot-watch#L89) keeps one AWK process alive across `cat` restarts. Its sequence state therefore survives the restart.

The first-record exception is sound. A collector starting after early boot records disappeared cannot establish their history, but those records precede any start sentinel it subsequently observes. If that history contained the required start sentinel, the scan refuses.

**Verified** — `printk.c:658–659,671–705` establishes that:

- Continuation records retain a numbered header with the `c` flag.
- Embedded nonprintable characters are escaped.
- Dictionary entries begin with a space and belong to the preceding numbered record.

Ignoring space-prefixed lines does not discard independently numbered kernel records.

The gap record is appended and flushed through the same output stream as retained kernel messages. It cannot be reordered past the end sentinel by the collector's normal control flow.

**Assumption** — This establishes sequence continuity across the observed interval under normal collector and filesystem operation. It does not establish protection against arbitrary output corruption, failed filesystem writes or kernel messages suppressed before entering the printk ring.

### 2. Independent synthetic verification

**Verified** — I extracted the collector and scanner AWK programs from the actual r4 archive in memory and exercised them with host AWK. I redirected collector output to the in-memory test stream and removed the file-specific flush calls. No files were created.

| Synthetic case | Scanner status | Result |
|---|---:|---|
| Clean interval, continuation header and dictionary line | 0 | PASS |
| Five missing records followed by a filtered informational record | 2 | REFUSE |
| Nine missing records before start | 0 | PASS |
| Replay of the same numbered start | 0 | PASS |
| Missing start, surviving end | 2 | REFUSE |
| Repeated start with a new sequence | 2 | REFUSE |
| Additional start at the wrong severity | 2 | REFUSE |

The five-record loss produced exactly:

```text
K[    0.000100] <0> BERLNA-KWATCH gap lost=5 seq=101..105
```

This independently exercises the essential correction, including loss immediately before a record that the normal severity filter discards.

### 3. Sentinel validation — sound, with a documentation qualification

**Verified** — [g2-gpu-probe](tools/g2/g2-gpu-probe#L48) requires the warning-level collector prefix and an exact sentinel payload. Its state machine rejects missing, duplicate, reversed and malformed matching sentinels.

The supplied `<4>` encoding remains correct under pinned `devkmsg_write()`. The default userspace facility produces priority 12, and the collector recovers severity 4.

The initial `grep` is a readiness check. The subsequent AWK scan makes the authoritative decision.

**Verified — minor qualification.** The packet's statement that the nonce appearing *in any other form* causes refusal is broader than the implementation.

The relevant rule is:

```awk
/BERLNA-G2: probe-/ && index($0, " " nonce) { bad = 1 }
```

An unrelated, otherwise benign record containing the nonce passes. I confirmed that behavior independently. The timestamp expression also accepts variable fractional precision rather than requiring exactly six digits.

Neither behavior permits an unrelated line to substitute for the required exact start or end payload. Neither reopens B2b.

**Recommendation** — Narrow the packet wording to malformed matching probe records, or strengthen the predicate if literal nonce exclusivity is intended.

### 4. Devcoredump requirement — correct

**Verified** — The retained r2 build configuration contains `CONFIG_DEV_COREDUMP=y`.

Pinned `drivers/base/devcoredump.c` establishes:

| Source | Evidence |
|---|---|
| Line 238 | Class name `devcoredump` |
| Line 399 | Device names `devcd%d` |
| Lines 471–473 | Class registration through an initcall |

The archived init mounts sysfs at `/sys`.

Consequently, requiring `/sys/class/devcoredump` to exist and rejecting an existing `devcd*` entry is appropriate for this candidate. Missing class availability produces `scan=2`.

**Assumption** — The check is a snapshot. It cannot detect a dump already removed, one created after the check, or every possible directory traversal failure. The sentinel scan provides complementary evidence.

### 5. Regression tests — meaningful coverage

**Verified by source inspection** — [check-phase8-g2.sh:173–292](tests/check-phase8-g2.sh#L173) constructs the collector from the base source and applies the ADSP and G2 patches with zero fuzz.

The fixtures generate numbered raw records, drain sentinel writes, inject diagnostic events and invoke the patched `kwatch_filter`. The archive-supplied BusyBox is selected for the second pass through the 26 probe cases, including its shell and AWK applets.

| Fixture | Assessment |
|---|---|
| `gap-before-probe` | Meaningful. Advances sequence before the start and expects acceptance. |
| `gap-in-probe` | Strong. Requires the actual gap evidence with `lost=5`. |
| `gap-hides-watchdog` | Meaningful. Simulates one unobserved record and requires `scan=2`. |
| `replay-no-loss` | Meaningful for acceptance of overlapping replay. |
| `start-lost` | Meaningful. Discards pending start while allowing collection of end. |
| `start-repeated` | Meaningful. Reissues the start payload with a fresh, consecutive sequence. |
| `no-devcoredump-class` | Meaningful. Exercises the new availability requirement. |

The repeated-start fixture advances the sequence counter to account for the manually appended duplicate. Its refusal is attributable to the repeated sentinel without requiring a sequence gap.

Two coverage qualifications remain.

- The replay fixture repeats benign DRM records. It proves replay does not cause refusal, but would also pass some implementations that retained duplicate benign records. Replaying the original numbered start sentinel or asserting output multiplicity would test deduplication more directly.
- The fake collector reconstructs the numbered stream when collecting. It does not reproduce a live kernel file descriptor returning `EPIPE`, concurrent reader timing or actual `cat` process replacement. Those aspects are supported by source inspection.

The lost-start and repeated-start tests assert the generic `scan=2` result. Explicit assertions on the resulting sentinel counts would make those fixtures more resistant to unrelated regressions.

**Inaccessible under the requested read-only review** — I did not execute the complete shell suite or extract and execute the archived BusyBox. Those workflows create files. The packet's reported 52-case PASS remains reported build evidence. The independent in-memory host-AWK cases above are separate verification.

### 6. Variant isolation and archive identity

**Verified** — [phase8-adc-initramfs.sh:89–93](scripts/host/phase8-adc-initramfs.sh#L89) applies the new collector patch inside `if ((gpu))`. The underlying shared collector and ADSP patch are unchanged by r4.

G1 and T2 therefore retain their existing collector construction paths.

**Verified** — [check-phase8-g2.sh:345–370](tests/check-phase8-g2.sh#L345) includes a byte comparison of the archived `boot-watch` against the reconstructed patched source.

I independently parsed the private compressed archive in memory and confirmed:

- 456 archive entries.
- Archived `boot-watch` equals the base collector with the ADSP and G2 additions applied.
- Archived GPU probe equals the repository source.
- Collector, GPU probe and diagnostic binary digests match their MANIFEST entries.

One minor test weakness is that the archive check supplies the archived collector's own mode as the expected mode. That validates content but makes the mode comparison tautological. An explicit expected mode would improve the check.

### 7. Artifact pins

**Verified** — Independently calculated digests match [p8-g2.inputs](kernel/phase8/p8-g2.inputs).

| Artifact | SHA-256 | Result |
|---|---|---|
| r2 Image | `2e0e7df42cb884f66b7dcd0e0ac2f54a4c24483932572a9f32e88a7d83a07987` | Match |
| r2 G2 DTB | `e336d9e41bd08a2715ab74f136add7ff49340ef99e9d1debbbeba2812181a17c` | Match |
| r4 initramfs | `80457d389b3a41da3cd249e40db696995428bcfe4849704f8997102e911edc5f` | Match |
| Derived FIT | `82f33f2ed0bc48f6806364d82677ad73f3e8769f895aaff616aebeec295faae5` | Pin present |

**Inaccessible** — I found no retained `payload.itb` under the Phase 8 output directories to hash independently. The FIT digest is verified as pinned. Successful validation and byte-identical reproduction remain packet evidence.

**Verified** — `git show 1401165` contains no kernel, DTB, kernel harness or symbolic checker changes. The diagnostic C modification correctly prints `faults_delta=unavailable` when either counter read fails and preserves the existing refusal logic.

### 8. Remaining fault-recognition limitations

**Verified** — The pinned kernel still contains the concrete messages examined in the previous review:

- `a6xx_gmu.c:47` — GMU watchdog expiry.
- `msm_gpu.c:590` — GPU recovery failure.
- `arm-smmu.c:425` — unhandled context fault.

The revised scanner recognizes these reviewed forms. The broader case-insensitive GPU identifier is a reasonable conservative improvement.

The collector retains all warning-and-higher-severity records, subject to its explicit exclusion, and selected lower-severity messages. Sequence continuity proves that numbered records reached the collector. It does not imply that every informational message is retained for subsequent fault classification.

**Assumption** — Asynchronous faults may occur after the end sentinel. Rate-limited kernel logging may suppress individual messages. These remain limitations of the diagnostic evidence and justify the existing monitoring and stop criteria.

### 9. Section 9 — adequate

**Verified** — [Candidate §9](reports/phase-8-p8-g2-candidate.md#L258) corrects both outstanding documentation issues from r3:

- The expected success marker now matches the implemented probe.
- The 60-second deadline is explicitly operator-observed, with its anchor and diagnostic overhead explained.

The plan retains eight-zone thermal supervision, positive renderer evidence, explicit stop conditions, a bounded session window and a safe partial-result classification.

The distinction between guard readiness and an owner-observed working graphical session is appropriate. Growing DRM engine time provides materially stronger renderer evidence than frequency changes alone.

The deferred work in §7 remains outside the candidate's scope. No new dependency on CPU TSENS enablement, speed-bin reads, higher GPU OPPs or Vulkan was introduced.

**Assessment — GO.** Section 9 is adequate for one temporary diagnostic experiment under the standing gates. It does not establish sustained thermal safety, performance improvement or general-purpose GPU stability.

## Final disposition

| Finding | Status |
|---|---|
| B1 — symbolic DTB validation | Closed, unchanged |
| B2a — ambiguous SKIP fallback | Closed, unchanged |
| B2b — watchdog recognition | Closed |
| B2b — scanner exit-status propagation | Closed |
| B2b — unreadable fault counters | Closed |
| B2b — collector completeness across overwrite | **Closed in r4** |
| B3 — cancellation | Closed, unchanged |
| New blocking regressions | None identified |

**Host packaging — GO.**

**One temporary RAM-only diagnostic boot — GO**, for the reviewed r4 artifact set and §9 diagnostic scope, subject to the existing human authorization and recovery-readiness requirements.

No files were modified, no network commands were run, and no device was accessed.