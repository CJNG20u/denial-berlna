# Phase 9 discovery r5 · independent review

## Initial review disposition

**Reviewer:** Kimi K3.1 Pro (`opencode-go/kimi-k3.1-pro`) in a separate,
model-specific OpenCode subagent session (`ses_d7df28010ffeU55jZYvP7CYWBF`).
The reviewer operated read-only; no files, records, images, keys, or device
state were changed.

**Actual reviewed commit:** `83fc2e30ecfe6d400078869d403f824195b2eda8`.
**Candidate base:** `18bad5f61dc43b3ebc27c947f92f4ddce4405473`.

The review request accidentally included a different, nonexistent full commit
ID. The reviewer independently checked the actual `HEAD` and reported the
exact ID above. This report corrects the provenance; subsequent review will
also state the actual reviewed commit explicitly.

**Verdict:** conditional **GO for host packaging only**. Packaging at this
reviewed state remained **NO-GO** because the gate pins were pending and the
final independent report and owner-signed record did not exist. No device
operation was authorized.

## Findings and disposition

### Medium · provenance was procedural, not enforced

The first r5 packager checked file hashes but did not require a clean tracked
worktree, prove that the report and pins were committed, or compare the
packaging sources with the reviewed commit. The signed-record parser checks
the decision, signer and eleven hashes, but not a Git commit or scope line.

**Addressed in the follow-up candidate:** the gate now pins the exact reviewed
source commit, owner record and independent report. The verifier requires a
clean tracked worktree, the source commit to exist and be an ancestor of
`HEAD`, the report and gate pins to be tracked, and all listed packaging,
kernel, GPT-test, hash and signature-verifier files to match the reviewed
commit. The packager also checks that the signed record and report identify
the same Kimi reviewer and source commit. New synthetic Git tests cover
uncommitted pins, dirty trees, modified source, and changed report/record
bytes. These changes are **pending independent re-review**.

### Medium · requested review commit ID was not present

The requested full ID was not in the repository; the actual `HEAD` was
`83fc2e30ecfe6d400078869d403f824195b2eda8`, which the reviewer inspected.
This report records that exact ID. The follow-up review is requested against
the actual follow-up candidate commit.

### Low · destination creation was not atomic no-clobber

The initial check could race another creator before the final `mv`.

**Addressed in the follow-up candidate:** final publication uses GNU `mv -Tn`
and verifies that the temporary output directory moved. A concurrently
created destination is preserved and packaging fails rather than replacing
it. This change is **pending independent re-review**.

### Low · retained GPT predicates have no focused negative fixture

The 24 fixtures cover all new placement branches but do not each exercise
retained checks such as header CRC, unequal paired fields, empty GUID/name,
short reads, or capacity edges. The reviewer found no defect in those checks;
this is a test-coverage limitation, not an exhaustive-parser-test claim. It
does not block this bounded read-only diagnostic package.

### Informational · monitor invocation context

The preserved monitor imports the classifier from the current working
directory before falling back to the packaged copy. The r5 package carries
the exact pinned monitor and classifier. Any future operator procedure must
run it from the package's `monitor/` directory or reverify the repository
classifier immediately before use. This is not authorization to run it on a
physical trial.

## Technical and artifact evidence from the initial review

**GPT review:** the reviewer found no arithmetic or read-bound defect in r5.
Entry counts are limited to 1–128 before computing the array size; 4096-byte
sectors make each table read at most 16 KiB. Capacity limits and placement
predicates bound the accepted primary and backup LBAs before byte-offset
conversion or `pread`. Header CRC/layout, paired fields, mirror equality,
table CRC, entry bounds, duplicate GUID and overlap checks remain in place.
Diagnostics are bounded and omit raw partition data and identifiers.

The reviewer independently ran a host arithmetic model over 263,320
primary/backup combinations. This is model evidence only; it is not execution
of the ARM64 inspector or physical-layout evidence.

**Verified by the reviewer without rebuilding:** the seven r5 hashes, five
input hashes, four G2 platform input hashes, FIT-embedded kernel/DTB/ramdisk
hashes and byte comparisons, matching Phase 9 build Image, boot #20 monitor
and classifier, and boot #17 baseline hash/size. The saved memory-contract
log remains `GUARDED`. No build, QEMU run, physical test, signature, or
package was produced.

The four accepted GPT layouts and twenty invalid fixtures cover the revised
placement branches. Six synthetic LUNs and 77 synthetic partitions do not
establish physical geometry, inventory, userdata offset, or a physical write
target.

## Commands and outcomes

The reviewer reported:

- `bash -n scripts/host/phase9-package-r5.sh`: **PASS**.
- `python3 -I -B tests/test-phase9-review-pins.py`: **PASS** for the initial
  record/report pin tests.
- `python3 -I -B tests/test-review-record.py .`: **PASS**, including exact
  eleven-digest and signature cases.
- Targeted `RegressionTests.test_phase9_review_pins_fail_closed`: **PASS**.
- Existing r5 candidate, input, monitor, classifier and baseline hashes:
  **PASS**.
- Pending gate refusal: expected **FAIL** before packaging.

The reviewer also disclosed invocation corrections: a nonexistent commit ID
was first requested; an initial Image comparison used the older Phase 8 build
instead of the saved Phase 9 build; and the first monitor path was incorrect.
Each was corrected, with the expected Phase 9 comparison and monitor hashes
then passing. No artifacts were changed.

## Follow-up review status

The provenance and no-clobber changes described above have not yet been
independently reviewed. The gate remains pending, no owner signature exists,
and no r5 wrapper has been packaged. These changes cannot be represented as
approved until the follow-up Kimi review returns a disposition for the exact
follow-up commit.

Physical entry arrays, complete inventory, userdata offset, writable
emergency recovery and standalone cold boot remain **Inaccessible**. The
owner's product goal not to return to Android does not waive recovery
readiness or per-operation approval.
