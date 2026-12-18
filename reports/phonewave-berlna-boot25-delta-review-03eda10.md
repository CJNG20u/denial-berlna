# Independent delta review — boot #25 at 03eda10

**Verdict: NO-GO — not ready to request owner approval.**

This report records the independent read-only Codex CLI review of the host
monitor, qualification evidence, regression tests and operation plan for the
unchanged Phonewave RAM-only boot candidate. It is not an owner signature and
authorizes no device operation.

## Review identification

| Item | Result |
|---|---|
| Reviewer | GPT-6, OpenAI Codex |
| Reviewed commit | `03eda10704cf7c2380e6ae1b0fad2d1e2fff66d0` |
| Prior reviews | `15fcba6`, `d06dcfc` |
| Scope | Host monitor, qualification evidence, tests and operation plan |
| Mode | Independent, read-only host review; no device operation, file changes or rebuilds |
| Boot image | 46,313,472 bytes, SHA-256 `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577` (unchanged) |
| Package `SHA256SUMS` | `ba458a3ed1e302ebf8f3bbb41c8e46b557267b78006fc3b2456d96078b835e90` |
| Monitor `SHA256SUMS` | `54cd83108bdade8be1c04cde2c612c0c14b5d848a703f61bc6b8391fa60989f4` |
| `monitor/monitor.py` | `c02a1a710ab75a7a8a05cd091f89b4a1b5c2b96bb5d8bce0c6042a921d15f75e` |
| `monitor/phase9_events.py` | `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708` |
| `monitor/acm-log.py` | `2cd8675ab48e799b9f775d7fabd25fd2b434e02498bf877f000a7c41a1bc2d61` |

**Verified:** All package and monitor checksum manifests passed, the packaged
monitor matched the committed generator in memory, and the boot image identity
was unchanged from the initial review. The reviewer excluded an uncommitted
working-tree generator modification from the reviewed commit.

## Findings

| ID | Severity | Finding | Status after this review |
|---|---|---|---|
| C1 | **Critical** | A later line in the same read could establish shell readiness after an earlier abort, selecting monitored return instead of owner Power recovery | Open; fixed by first-abort latching in the follow-up commit |
| C1a | **High** | A prefixed contradictory `fastboot` keyed line could bypass identity validation | Open; fixed by strict output-grammar validation in the follow-up commit |
| C1b | **High** | The four-second shell-response timeout and live monotonic observation deadline could be bypassed by newly available evidence | Open; fixed by deadline checks before accepting evidence in the follow-up commit |
| H4 | **High** | Replay accepted premature return, excessive return dispatch and six-second confirmation delay | Open; fixed by return dispatch/confirmation timestamp validation in the follow-up commit |
| H5 | **High** | Live success did not reload/validate qualification contents against the live session; temporary-file cleanup ownership was wrong on creation failure | Open; fixed by live qualification validation and creation-owned cleanup in the follow-up commit |
| H1 | High | Disk binding resolved; live delivery deadline issue remained under C1b | Split into C1b |
| H2 | High | Partially resolved; timeout bypass and same-read abort ordering remained under C1/C1b | Addressed by follow-up |
| H3 | High | Documentation resolved | Closed for `03eda10` text |
| M1/M2 | Medium | Resolved | Closed |
| L1 | Low | Resolved | Closed |

### C1 — Same-batch abort selects the wrong response

The monitor processed every newly available log line before deciding how to
respond to an abort. A warning followed in the same read by `P9BAT` and the
remaining probe output selected the monitored return command instead of the
required owner Power recovery exit. Independent reproduction:

| Synthetic case | Result |
|---|---|
| Warning before readiness hint, separate read | Correct owner Power exit |
| Warning after probe, before response, separate read | Correct owner Power exit |
| Warning before `P9BAT`, same read | **Incorrect monitored return** |
| Warning after verified `P9BAT` | Correct monitored return |

Required correction: preserve the shell-verification state at the first
aborting event, stop qualification processing immediately, and prevent later
records in the same read from changing the selected emergency response.

### C1a — Contradictory fastboot identity output accepted

The query validator selected lines with `line.startswith(name + ':')`, so a
contradictory response with a `(bootloader) ` prefix escaped the filter:

```text
denial-install: yes
(bootloader) denial-install: no
```

This established rescue identity successfully. The process-group cleanup
improvements passed independent tests for both a running leader with a child
and an exited leader with a surviving child.

Required correction: define the accepted host-tool output grammar and reject
ambiguous or contradictory keyed responses regardless of prefix, covering all
four query names.

### C1b — Absolute deadlines remain bypassable

| Synthetic case | Actual result |
|---|---|
| Shell response 3.20 s after probe | Accepted correctly |
| Shell response 4.04 s after probe | **Accepted incorrectly** |
| Valid ext4 record delivered 40 ms after the live observation deadline with a timestamp 10 ms before the deadline | **Live qualification succeeded** |

Required correction: evaluate the four-second shell-response deadline and both
live monotonic and logged absolute observation deadlines before accepting
newly available shell and qualification evidence, including query start and
completion; preserve safety-monitoring exceptions for continuing thermal and
watch records.

### H4 — Replay accepts invalid return timing

| Replay case | Expected | Actual at `03eda10` |
|---|---|---|
| Return exactly 3.00 s after shell readiness | Accept | Accept |
| Return 2.96 s after shell readiness | Reject | **Accept** |
| Return 9.00 s after shell readiness | Reject | **Accept** |
| Disconnect 6.00 s after return, with fresh thermal records | Reject | **Accept** |
| Query completion after observation deadline | Reject | Reject |

The premature return was accepted because `TIME_TOLERANCE = 0.05`; the
confirmation delay was accepted because the five-second `until` deadline was
conditional on the live `returning` variable and replay did not establish it
from the logged return command.

Required correction: record and validate return-command timing during replay,
use timestamp-resolution-appropriate tolerance, validate a bounded return
dispatch interval, and enforce the five-second confirmation limit
independently of live execution state.

### H5 — Live success does not validate qualification contents

| Evidence condition | Actual result at `03eda10` |
|---|---|
| Owner evidence removed before return | Rejected; monitored return sent |
| Qualification writer raises `OSError` | Rejected; monitored return sent |
| Invalid regular qualification file at disconnect | **Live success** |

The live monitor checked only that the qualification file was a sufficiently
small regular file at disconnect and did not reload/validate its contents
against the live session. Also, if exclusive temporary-file creation failed
because the temporary file already existed, the error handler attempted to
unlink that pre-existing file even though this invocation did not create it.

Required correction: reload and validate qualification contents against the
live session before declaring success and again at disconnect; preserve
emergency return on validation or write failure; delete temporary evidence only
when this invocation created it.

## Test evidence and limitations

Independent in-memory checks verified artifact integrity, committed generator
equivalence, nominal replay, wrong-disk and logged-late ext4 rejection,
duplicate and contradictory raw query rejection, process-group cleanup,
expired-query rejection, owner removal, evidence-write failure and the failing
cases listed above. The complete PTY suite was inaccessible under the
read-only review mode and was not independently rerun by the reviewer. No device
interfaces were opened; physical enumeration, display, fastboot response timing,
thermal behavior and recovery remain physical checks.

## Conditions for reconsideration

1. Latch the first abort and its contemporaneous shell-verification state,
   including multiple records received together.
2. Reject ambiguous, duplicate or contradictory prefixed query responses for
   all four query names.
3. Enforce the four-second shell-response deadline and both absolute observation
   deadlines before accepting shell or qualification evidence and query work.
4. Make replay enforce return dispatch and the five-second confirmation
   contract independently of live state.
5. Reload and validate live qualification contents before success and at
   disconnect; correct temporary-file cleanup ownership.
6. Add regressions for these cases, run the host lifecycle suite, and obtain
   independent review of the resulting exact committed monitor and manifest
   hashes.

These are host-side corrections. No boot-image change was required.

**Final verdict: NO-GO for requesting owner approval for boot #25 at
`03eda10704cf7c2380e6ae1b0fad2d1e2fff66d0`.**

No physical operation was performed or authorized. Persistent installation,
firmware changes and destructive operations remain **NO-GO**.
