# P8-1 targeted independent re-review

**NO-GO for packaging and trial.** Codex reviewed
`834f9a2a95c18b3fe522c8824f50392898cce13f` against
[packet §7](phase-8-review-packet.md#7-targeted-re-review-after-the-no-go-corrections-at-434ceb1).
This review carries forward the [independent assessment](phase-8-p8-1-independent-review.md)
of unchanged components at `6f47719`, including takeover, PHY margins,
storage, touch isolation and RAM-root gating. Kernel references use
[Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8).
Host only. No approval record issued, owner key used, boot image packaged
or device accessed.

## Blocking findings · Verified

**High — signature and contents can refer to different records.**
`scripts/host/review-record.py:122–124,88–97` parses a path, then opens it
again for signature verification. A change between reads can authenticate
different bytes from the approval and eleven digests. In a controlled unit
test using the disposable fixture from `tests/test-review-record.py`, I
mocked only `Path.read_text` to return the valid fixture. The actual file
contained only a rejection signed by the fixture key. The unmodified
verification function and real OpenSSH returned PASS. This models a file
change, with no claim about its likelihood. Separately, a single signed
fixture containing both approval and rejection passed without mocks.
Line 40 counts only exact approvals. Read one immutable byte string, parse
that buffer, require a single unambiguous decision field and pass those
same bytes to OpenSSH. Add both negative tests. Owner control of the
external trust file remains a workflow requirement.

**Medium — M1 partially corrected.** The watchdog avoids stdout and
blocked stdout produced exit 9 at 16.1 s. Incomplete and stalled runs
failed with code 7. However, `tools/kms-test/berlna-kms-test.c:470–511`
checks the deadline before submission and accepts the last completion
even after the deadline. The stock stub with `KSTUB_FLIP_US=650000`,
two frames and one second reported success in 1.337 s. For the actual
20 s / 300 frame settings, a temporary copy of `tests/kms-stub.c:186`
slept 63,500 µs for each of the first 298 flips, then 600,000 and
900,000 µs. These waits alone total 20.423 s. Exit was 0 in 20.508 s
with `KMS-FLIP-OK frames=300` and `KMS-DONE`. Check completion time
against the deadline before crediting a required flip. Test a late final
event and require code 7 without either success marker. Keep the
independent 45 s operator abort.

## Other corrections · Verified

- **H1 closed.** P `msm_drv.c:58–71,927` and the pinned command line agree
  with strict `msm-kms`. The strict host model passed 300 flips and
  unchanged SETCRTC. It rejected combined MSM, bochs, near matches,
  non-DSI and wrong height. GPU remains disabled.
- **H2 closed for P8-1.** The panel driver parks enabled handles through
  direction and attach failures and remove. Reprobe of the same device
  adopts one vote. The display DT has no AVDD/AVEE supplies.
  **Assumption** — one persistent panel device. The single parking slot
  compares raw device pointers. It gives no guarantee after destruction
  and recreation or permanent probe failure. With owned bias, a successful
  reprobe, prepare and unprepare releases all three votes. Without a
  reprobe they can remain parked indefinitely. A partial lit-panel enable
  can still roll back VDDI before parking. Keep owned bias outside clearance.
- **M2 closed.** Packet §3 and runbook §3 account for FB release before
  lastclose, possible CRTC disable, unprepare, link and PHY shutdown and
  separate restoration checks. P `drm_file.c:253,438–441`,
  `dpu_kms.c:1604` and `msm_kms.c:420–433` support these paths.
- **L1 closed.** All three runners use the successful empty suffix.
  `tests/check-runner-suffix.sh` passed and Phase 8 started clean.
- **L2 closed.** Packet §1 matches the rebuilt cpio listing for
  `dev/console` (character 5,1, mode 0600). Comparing newc headers and
  content hashes against the previous display archive found only
  `usr/bin/berlna-kms-test` changed.

## Host regression evidence · Verified

- `tests/check-phase6d.sh` passed after rerunning with write access to
  its isolated build directory. GPIO failure, five deferred attaches,
  permanent attach error, rebind, cold refusal and owned bias were covered.
- `tests/check-kms-test.sh` first hit sandbox LeakSanitizer restrictions.
  Outside the sandbox, native and ARM64 selftests, strict regressions,
  QEMU bochs refusal, 120 emulated flips, screendump and touch assertions
  passed. **Runner failure, rc 1** — line 91 clears `vm`, then the EXIT
  trap at line 24 calls `kill` with an empty argument under `set -e`.
  An isolated Bash reproduction returned 1 before cleanup. Guard the
  kill with a nonempty PID and tolerate an already exited VM.
  `tests/test-kms-strict.py` independently returned 0.
- `python3 -IB tests/test-review-record.py "$PWD"` passed the positive
  case and all 13 refusals with temporary test keys. The additional
  negative cases above remain open.
- `scripts/host/phase8-package.sh validate 20261216T003124Z-434ceb1962b2`
  passed seven input pins, extraction, payload checks and all three
  derived pins. The command line and derived hashes match packet §7.
  A private pin copy with a changed kernel.gz digest failed validation.
  ABL placement remains runtime guarded. Only validate mode was exercised.

## Remaining gates

**Verified** — P `qcom-spmi-temp-alarm.c:121,288,746` supports the
corrected warning about the default 37000 m°C reading. It establishes
neither the actual temperature nor a time limit. Recovery readiness
remains NO-GO. Keep both owner decisions, fresh Android baseline,
exact-operation approval and post-return checks open.
**Inaccessible** — hardware takeover, electrical margin, USB continuity,
restoration and thermal protection. Takeover and shared-rail behavior
remain trial questions only after the blockers and owner gates close.

## Independent rebuild · Verified

Clean `tests/check-phase8.sh` run `20261216T004047Z-834f9a2a95c1`
returned 0 with Clang/LLD 23.1.3. Schema, 17 display and 23 touch
mutations, 18-option config delta, storage and both 5H checks passed.
Only the known `dpu_crtc.c:768` warning appeared. Both evidence manifests
verified. Against the pinned run above, `cmp` matched both DTBs, resolved
config and generated command hash. `cmp -l` counted 59 differing Image
bytes. Two-input `scripts/host/image-buildid-digest.py` reported MATCH
after masking three GNU build-ID descriptors in each. The no-firmware
`scripts/host/phase8-initramfs.sh` rebuild matched its pin.

```text
Image pinned   ec3baca0034a32b6a00b11a79b021ace0b6399c74ac95bbe78088fdc848d78fa
Image rebuilt  dbd9d5775eebf3690e8ab24fd681f54bcd2f1a9b60cb28a2a0771b03d589241d
Image masked   56f712ec4fede932118653d53e52b44fcd64a0bb579a4589f4c2357dc1b9d50b
display DTB    7be63204584285b4cf2c8b610d964ca1b9b5439a49b7fa4240d3ad1c3d7c0a42
second DTB     7afb680be33531f7073ac45005214453cdf1b67f9d061736f8ae0e285a92f938
initramfs      e11d6972173ae4f8ed128f22c0ee0c64d3bc18ad42f2fd13f77642ea8ae82daf
```
