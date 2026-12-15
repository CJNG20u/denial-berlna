# Phase 6E.1 review · Codex's lifecycle remediation

**Subject.** Commit `6553349bb6d98b0ef0148b2cfa6d1da0636d0f13` by Codex: patches
[0002](../kernel/phase6e1/0002-input-nt36536-lifecycle-hardening.patch) and
[0003](../kernel/phase6e1/0003-input-nt36536-kunit-lifecycle-tests.patch), the
[runner](../tests/check-phase6e1.sh), the packer and the [report](phase-6e1-progress.md).
The baseline is the [6D/6E self-audit](phase-6de-audit.md). The review involved no
device operation, firmware load, flash, storage change or 5H rebuild, and no Phase 6F
work. **Recovery remains NO-GO.**

## Who reviewed what

| Item | Author | Reviewed here by | Independent? |
|---|---|---|---|
| 6D display candidate | Claude Code | No one (self-audit only) | **No** |
| 6E 0001 touch variant | Claude Code | No one (self-audit only) | **No** |
| 6D/6E audit findings H1–L10 | Claude Code (self-audit) | — | **No** |
| 6E.1 0002 and 0003, runner, packer | Codex CLI | Claude Code (this report) | **Yes**, for Codex's changes only |

**DeepSeek's review — Inaccessible / not found.** No DeepSeek review of 6D, 6E or 6E.1
exists in the repository, its history or the private output and log directories. The
only DeepSeek material is the earlier Phase 5G boot investigation
([5G report](phase-5g-independent-investigation.md)). The H1–L10 findings Codex fixed
come from the 6D/6E self-audit, not from DeepSeek. A DeepSeek final review, if one was
made, must be added to `reports/` before anyone can rely on it.

## Verification of Codex's claims

**Verified** (rerun at `6553349`, `tests/check-phase6e1.sh`, private scratch, rc 0, 228 s):

| Claim | Result |
|---|---|
| 21/21 KUnit lifecycle cases (KASAN, lockdep, debug objects) | Confirmed. `pass:21 fail:0 skip:0`, no splats |
| 229 allocation faults in the probe sweep | Confirmed. "229 allocation faults injected into probe" |
| 6E control catches the use-after-free | Confirmed. `pass:0 fail:4 skip:17`, only the expected follower use-after-free reports |
| KTAP negative controls | Confirmed. 13 FIXED and 15 LEGACY mutations rejected |
| ARM64 W=1 module and built-in GENI SPI, GPI DMA and touch objects | Confirmed |
| Packaging (synthetic fixtures), rail rules, decoder clamp | Confirmed. 9 refusals, 6 DT mutations rejected |
| 5H baseline (32,196 entries, image SHA-256 `f41bdd3a…c77ae1`) | Confirmed before and after the run |

**Not rerun:** the 6B–6E suites, the 6A gates and the QEMU chainload/framebuffer checks.
6E.1 adds new files only, and none of those suites' inputs changed. Codex's recorded
pass stands on its report (**Assumption**: no drift since `6553349`).

## Code review of 0002 (correctness against the audit)

| Finding | Status | Basis |
|---|---|---|
| H1 UAF | **Fixed** | All state is devm. `nvt_quiesce` is registered after the follower, so devres runs it first. Then `panel_unpreparing` sees `dying` and returns. The claim is released last. The control reproduces the UAF |
| M1 probe busy-wait | **Fixed** | Probe does no SPI, reset or sleep. The follower error propagates. Bring-up runs on an ordered workqueue from `panel_prepared`. Cancellation is checked between transfers |
| M2 integration | **Fixed (host)** | `touch-builtin.config` is separate and explicitly unsets the KUnit option. The packer is fail-closed |
| L1, L2, L4, L5 | **Fixed** | Inclusive edge clamp. One frame read per IRQ. `pen_switch_lock` removed. IRQ stays off after a refused or failed download |
| L3 singleton | **Accepted limitation** | Global `ts` remains. A second probe gets `-EBUSY` without disturbing the first |
| M3, M4, L6–L10 (display, rails, GPU) | **Open** | Out of 6E.1 scope. M4 rules are tested on the candidate DT only |

Lock order is consistent: `lock` before `state_lock` everywhere. The panel callbacks
never take `lock` while DRM's follower lock is needed elsewhere. Sysfs groups are
removed before devres runs.

## Remaining maintenance issues (software only, none blocking host work)

1. **R1 · Evidence retention (Medium, process).** The runner deletes its scratch on
   exit, so no transcript backs the committed 21/229 claims. The only preserved private
   log is a stale 17-case, 141-fault run from before the commit. Fix: copy both KTAP
   transcripts and their SHA-256 to a private `OUT_DIR` path on success (never the repo).
2. **R2 · Sticky identification failure (Low).** `nvt_identify()` sets `id_failed` on
   the first failure, so a transient SPI error disables touch until rebind. Consider one
   bounded retry on the next `panel_prepared`, still with no reset during deferral.
3. **R3 · Test hook in the production unit (Low).** `nvt_kunit_fw_sha256` can override
   the pinned digest when `TOUCHSCREEN_NT36536_KUNIT_TEST=y`, and it defaults to
   `KUNIT_ALL_TESTS`. Keep the explicit unset in every integrated fragment, and make any
   future image runner assert it.
4. **R4 · Re-hash per request (Low).** L5's "hash once per boot" was not adopted.
   Resume re-requests the image and depends on the initramfs copy. This is documented
   and acceptable.
5. **R5 · Report wording (Nit).** The [6E.1 report](phase-6e1-progress.md) maps
   findings to fixes but does not name the review source. As noted above, the source is
   the self-audit.

### Follow-up (maintenance commit after `b11c0e4`, by Claude Code, not independently reviewed)

| Item | Resolution |
|---|---|
| R1 | Runner keeps private evidence on every exit. KUnit fixture digests are pinned |
| R2 | Bounded retry: a bus error is retried up to 3 times. A clean mismatch is final. New KUnit case |
| R3 | No Kconfig default. `production-config` guard on the module and built-in configs, plus a negative control on the KUnit configs |
| R4 | Decided: keep hashing on every request (see the [6E.1 report](phase-6e1-progress.md#maintenance-after-review)) |
| R5 | [6E.1 report](phase-6e1-progress.md) now names the self-audit as the source |

**Verified** — `tests/check-phase6e1.sh` passed with rc 0 on the maintenance tree.
KUnit FIXED gave `pass:22`. LEGACY gave `fail:4 skip:18` with only the expected
use-after-free. There were 229 allocation faults, and the guard refused both KUnit
configs. 5H was unchanged. The private evidence has `RESULT` PASS and its
`SHA256SUMS` verify. The independent review request is in the
[review packet](phase-6de-review-packet.md).

## Readiness for Phase 6F (host-only)

| Condition ([6D/6E audit](phase-6de-audit.md), [checkpoint](phase-4-progress.md)) | State |
|---|---|
| 6E.1 changes reviewed by an agent other than their author | **Met** (this report) |
| 6E.1 claims reproduced | **Met** |
| Independent review of 6D | **Not met.** Only the author's self-audit exists |
| Independent review of 6E 0001 | **Not met.** Its author is also this reviewer |
| DeepSeek final review available locally | **Not met** |

**Verdict: not ready. Do not start 6F host-only development yet.** The missing condition is a
human or separate agent (DeepSeek, or Codex for 6D, which it did not write) reviewing 6D
and 6E 0001. The review should be recorded under `reports/`. When it is met, 6F may
proceed under the audit's limits: source reading, DT drafting and isolated ARM64 builds,
with GPU and GMU `disabled` or `separate_gpu_kms=1`, and no change to 6D, 6E or 5H
artifacts. Hardware and recovery remain **NO-GO**.

**Verified privacy.** Raw transcripts stayed in the session scratchpad. This report
contains no serials, MACs, keys or host paths.
