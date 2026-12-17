# Phase 9 discovery r5 · independent review packet

**Review requested:** independent, read-only host review by Kimi K3.1 Pro in a
separate OpenCode model-specific agent session. This packet and the current
working changes are not an approval to sign, package, boot, read the phone, or
write storage.

## Exact scope

- Candidate base: r5 discovery artifacts pinned by
  [`discovery-r5.sha256`](../kernel/phase9/discovery-r5.sha256), prepared at
  `18bad5f61dc43b3ebc27c947f92f4ddce4405473`.
- Review the r5 GPT placement change from `9a392c2` through `18bad5f`,
  including `kernel/phase9/inspect.c`, `tests/phase9-gpt.py`, and the r5
  repack script.
- Review current working changes to `AGENTS.md`,
  `scripts/host/phase9-package-r5.sh`,
  `scripts/host/phase9-review-pins.py`,
  `kernel/phase9/discovery-r5-gate.pins`, and associated tests/docs.
- Review the pinned seven candidate artifacts, their FIT-embedded hashes,
  exact saved Image comparison, and the existing r5 test evidence in
  [`boot21`](phase-9-boot21.md).
- Review the boot #20 monitor and event classifier against their pins in
  [`boot19`](phase-9-boot19.md) and how the r5 package gate verifies them.

The reviewer must inspect the GPT arithmetic and bounds before either table
read; headers, usable-range and table non-overlap; CRC and mirror checks;
diagnostic output bounds; refusal behavior; and whether the four valid layouts
and 20 invalid cases actually cover the changed predicates. Challenge any
claim that the QEMU six-LUN fixtures establish physical geometry or a write
target.

## Packaging gate

`scripts/host/phase9-package-r5.sh` is a new host-only path. It:

1. Rechecks all seven r5 candidate hashes and four pinned G2 platform inputs.
2. Requires a non-pending `kernel/phase9/discovery-r5-gate.pins` naming the
   exact reviewed source commit and SHA-256 values for both `REVIEW-RECORD`
   and the independent review report. It requires the source commit to be an
   ancestor of `HEAD`, tracked files to be clean, and packaging sources to
   match that reviewed commit. The copied record and report bytes are pinned
   before parsing/signature verification, avoiding a check-then-copy race.
3. Requires the owner-signed record to approve exactly the eleven artifact
   digests and verifies the signature with the existing external allowed
   signers file.
4. Verifies the preserved boot #20 monitor, its manifest and the repository
   event classifier; then constructs a v3 wrapper in a new private output
   directory, checks the boot #17 size/header prefix, unpacks and compares both
   components, and writes a package manifest.
5. Labels the output RAM-only and non-authorizing. The package does not touch
   a phone and does not authorize any physical operation.

The source, owner-record and independent-report hashes are now prepared in
`kernel/phase9/discovery-r5-gate.pins`. Packaging remains blocked until those
pins and this independent review report are committed and the owner signs the
exact external record. The signature is still absent. The lead developer must
not sign the record. Any exact signed record or report change must fail the
pin check.

## Prior evidence and limits

**Verified in the previous checkpoint** — four alternative GPT layouts,
twenty invalid cases, six synthetic read-only LUNs and 77 partitions, and
missing-storage refusal were reported in `reports/phase-9-boot21.md`. The r5
artifact and input hashes were reverified in `reports/phase-9-r5-handoff.md`.
Those tests were not repeated for this packet unless explicitly stated in the
test outcome section below.

**Inaccessible** — physical entry-array contents, complete partition
inventory, actual userdata offset, a writable emergency recovery, and a cold
standalone boot. The discovery kernel is diagnostic and intentionally does
not implement installation or writable recovery.

## Required reviewer disposition

Record the exact reviewed commit, model (`Kimi K3.1 Pro`), separate-session
status, scope, commands and outcomes. List findings by severity with file and
line references. State `GO` or `NO-GO` for host packaging only. Do not sign the
owner record, run a device command, authorize a boot, or imply physical
validation. No finding may override the owner signature, recovery-readiness,
or per-operation approval gates.

## Current validation

**Verified on the host**:

- `bash -n scripts/host/phase9-package-r5.sh`: PASS.
- `python3 -I -B tests/test-phase9-review-pins.py`: PASS, including pending
  refusal, exact source-commit/record/report pins, clean Git provenance,
  tampering, modified-source refusal and no-clobber publication.
- `python3 -I -B tests/test-review-record.py .`: PASS for the existing
  owner-signature and exact-digest gate.
- Targeted `RegressionTests.test_phase9_review_pins_fail_closed`: PASS.
- Updated provenance tests cover committed source ancestry, required tracked
  report/pins, clean tracked worktree, and refusal after a packaging-source
  change; no-clobber publication fixtures pass.
- The saved seven r5 candidate hashes, five input hashes, monitor manifest
  and repository classifier digest were verified without rebuilding.

**Corrected invocation errors**: an initial regression selector named a
nonexistent method; the correct test selector passed. An initial candidate
hash check used a repository-relative manifest path from the external output
directory; rerunning with the absolute manifest path passed all seven pins.
Neither error changed artifacts.

No wrapper was packaged, no owner key was accessed, and no physical or
emulated test was run for this packet. The earlier r5 QEMU results remain
historical evidence, not a result of these changes.

**Independent review results:** see
[`phase-9-r5-independent-review.md`](phase-9-r5-independent-review.md).
The Kimi follow-up grants host-packaging GO only at
`7b23a987a82d0dc19e1b24d6e9ff526f091e4901`; the owner record and exact pins
remain pending. Dedicated negative fixtures for reordered pins, invalid
source commits, and untracked reports/pins are not present, and
`tests/test-review-record.py` is not a reviewed-source path; these were
reported as low-severity, non-blocking coverage/provenance improvements.
