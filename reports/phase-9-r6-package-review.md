# Phase 9 r6 · independent package-gate review

## Review identity and disposition

- **Reviewer/model:** Kimi K3.1 Pro, `opencode-go/kimi-k3.1-pro`
- **Session:** separate model-specific OpenCode session
  `ses_d7b916ec6ffeCJnQmY37m0y6M2`
- **Reviewed commit:** `36d3c86454414703c726bb041f2bdb16f1892dcb`
- **Scope:** r6 host-only wrapper packager, review pins, owner-record
  verifier, r6 gate pins, and their relation to the already reviewed r6 FIT.
- **Mode:** independent and read-only. No files, records, images, keys,
  packages, or device state were changed.

Reviewer: Kimi K3.1 Pro (separate model-specific OpenCode agent session)
Reviewed commit: 36d3c86454414703c726bb041f2bdb16f1892dcb
Scope: host packaging only.
Device operation authorization: none.
Verdict: GO for host packaging only.

**Critical / High / Medium findings:** none.

## Low finding and finalization rule

The packager and generic record parser do not enforce a host-only scope line
or device-non-authorization line in the signed record. Kimi classified this
as low and non-blocking for host packaging, but required a procedural
compensation: do not pin or package a record without the exact scope and
device-authorization lines.

The prepared owner record therefore contains:

```text
Scope: host packaging only for the Phase 9 discovery r6 RAM diagnostic.
Device authorization: none.
```

It also states that the record does not authorize physical access, boot,
flashing, installation, repair, slot changes, or storage writes. The exact
record bytes are pinned and owner-signed. The package separately includes a
`DO-NOT-FLASH.txt` non-authorization notice. No physical authorization is
created by this report or package gate.

## Verified gate and package controls

Kimi verified that:

- The pending source/record/review pin gate refuses packaging. All 23 reviewed
  source paths are unique and cover direct wrapper-generation and
  validation dependencies.
- The signed record must bind exactly seven r6 artifact digests plus four G2
  platform inputs. Missing, duplicate, unexpected, or incorrect digest keys
  are rejected.
- Exact copied record/report bytes are SHA-256 pinned; the owner signature is
  checked before wrapper generation.
- The preserved boot #20 monitor and classifier are hash-checked before and
  after copying.
- The r6 payload FIT digest, boot #17 baseline digest, v3 layout and wrapper
  size, 925,696-byte boot #17 prefix, unpacked kernel/ramdisk bytes, and final
  package manifest are checked.
- r6 has a distinct package destination. GNU `mv -Tn` plus its postcondition
  prevents replacing a concurrently created destination.
- The package remains a RAM-only diagnostic with no device operation
  authority.

The Kimi result was **GO for host packaging only**, contingent on final
source/report/record pins and the owner's signature. It is not approval for
device access or boot #23.

## Non-blocking test coverage note

The earlier independent r6 candidate review identified one low, non-blocking
gap: there are no focused tests for combined diagnostic masks, simultaneous
duplicate-GUID plus overlap, or multiple equal-capacity reference-summary
formatting. Kimi inspected those code paths and found them bounded and
logically correct. This report does not claim that gap is closed.

## Commands and outcomes

Kimi reported:

- `bash -n` for the r6 and related Phase 9 host scripts: **PASS**.
- Existing owner-signature/pin tests: **PASS**.
- Pending source/record/review pins: expected **refusal**.
- Saved r6 input/FIT hashes and embedded components: **PASS**.
- No package directory, Android wrapper, owner signature, or device operation
  existed at the reviewed commit.

No build, QEMU/UFS emulation, device access, signing, or packaging was run for
this review.
