# Phase 9 discovery r6 · independent host-candidate review

## Review identity and disposition

- **Reviewer/model:** Kimi K3.1 Pro, `opencode-go/kimi-k3.1-pro`
- **Session:** separate model-specific OpenCode session
  `ses_d7ba22c75fferlMgo753gRsRwP`
- **Reviewed commit:** `17d3683b670ddf185a83c5cb5ab28d1de998aee8`
- **Scope:** r6 inspector, focused GPT fixtures, r6 input/repack scripts,
  candidate pins and review packet.
- **Mode:** independent, read-only host review. No files, records, images,
  keys, or device state changed.

**Verdict: PASS FOR THE HOST-ONLY r6 FIT CANDIDATE ONLY.** This does not
establish that r6 fixes boot #22's physical refusal, authorize an Android
wrapper, sign or package r6, or authorize a physical boot.

## Findings

### Critical / High / Medium

None found in the reviewed r6 scope.

### Low — combined diagnostic branches lack a direct fixture

The test suite checks the individual `checks` reason labels and bounded
diagnostic fields, but does not directly assert:

- a multi-bit `checks` mask;
- simultaneous duplicate-GUID and overlap (`conflicts=0x03`,
  `entry-guid-and-overlap`);
- the production summary for multiple equal-capacity reference mismatches.

Kimi inspected these code paths and found them bounded and logically correct.
This is a non-blocking test-coverage gap; the current tests do cover the
specific r5 entry predicates and unused-entry behavior.

## UEFI and Motorola comparison

**Verified by source review against [UEFI 2.10 §5.3.1 and §5.3.3](https://uefi.org/specs/UEFI/2.10/05_GUID_Partition_Table_Format.html):**

- A zero `PartitionTypeGUID` is unused under §5.3.3 Table 5.6. §5.3.1's
  all-zero-unused wording does not say that all-zero is the only unused
  representation. r6's type-GUID rule is defensible.
- Both GPT arrays are still read only after bounded placement checks, and
  their mirror and CRC checks remain mandatory before an entry is skipped.
- Zero `UniquePartitionGUID` on an active entry remains a refusal.
- Empty `PartitionName` is a valid null-terminated string structurally;
  r6 defers the exact expected Motorola label requirement to the later
  inventory comparator.
- Inclusive range ordering, usable-range boundaries, GUID uniqueness and
  non-overlap checks remain.

**Verified from the pinned Motorola reference inventory used by the tests:**
six LUN layouts and 77 named partitions are represented. The reference
16 MiB LUN has no entry 3; other reference LUNs populate entry 3. The review
does not map boot #22's Linux letter `a` to any reference LUN. The old
capture lacks the disk capacity and raw entry fields needed to identify the
exact predicate that refused.

## Diagnostics and safety

**Verified by source inspection:**

- Entry failures now distinguish zero unique GUID, reversed range, and
  out-of-usable-range predicates; duplicate GUID and overlap have separate
  stages.
- Diagnostic output uses fixed labels, bounded indices, the 1 TiB-limited
  disk capacity, masks and aggregate counts. It emits no raw GUID, partition
  name, entry bytes, or device identity.
- The new partial-unused summary reads already buffered, CRC-checked GPT
  arrays; it adds no device reads.
- The read-only open, block read-only check, 4096-byte sector check, bounded
  capacity and table placement, header pair/CRC, table mirror/CRC, exact
  Motorola labels/sizes/counts and sysfs geometry checks remain.
- r6 input/repack scripts reuse the pinned r5 DTBs/cmdline and r2 kernel/FIT
  base; they produce a host-only FIT, not an Android wrapper or device action.
  The memory contract remains **GUARDED**.

## Validation and artifacts

The independent review verified:

- `python3 -I -B tests/phase9-gpt.py` — PASS for four valid layouts, 24
  refusal cases, unused zero-type entries, empty-name reference mismatch,
  precise reason labels, and bounded unused-entry diagnostics.
- Shell syntax and saved r6 input/FIT manifests — PASS.
- `payload.itb` embedded kernel, FDT and ramdisk hashes and component bytes —
  PASS.
- Reused `Image`, kernel.gz, DTBs, command line and boot #17 FIT geometry —
  unchanged; `contract: GUARDED`.

No kernel, DTB, firmware, graphics, full QEMU, or UFS emulation rerun was
performed. No r6 wrapper, signature, package, physical read, or boot exists.
The host-only candidate is at `$OUT_DIR/p9-fit-r6.hDdp2OoJ`, pinned by
[`discovery-r6.sha256`](../kernel/phase9/discovery-r6.sha256).

## Remaining limits

**Inaccessible:** the actual boot #22 entry bytes and exact predicate are
not recoverable from the r5 log; full physical inventory and userdata offset
remain unknown. r6 addresses the identified over-restrictive assumptions
and improves future diagnostics but has not been physically tested. The r5
one-boot approval does not authorize r6 or another attempt.
