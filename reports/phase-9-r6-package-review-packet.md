# Phase 9 r6 · focused packaging-path review packet

**Status:** r6 inspector/FIT candidate was independently reviewed and passed
for host-only use. This packet requests one focused independent review of the
new r6 wrapper-packaging gate. No Android wrapper has been generated, no
owner record has been signed, and no r6 device operation is authorized.

## Previously reviewed candidate

- Candidate source commit:
  `17d3683b670ddf185a83c5cb5ab28d1de998aee8`
- Candidate FIT: `OUT_DIR/p9-fit-r6.hDdp2OoJ`
- Seven pins: [`discovery-r6.sha256`](../kernel/phase9/discovery-r6.sha256)
- Candidate review:
  [`phase-9-r6-independent-review.md`](phase-9-r6-independent-review.md)
- Prior Kimi disposition: **PASS for the host-only r6 FIT candidate only**.
  The one low coverage gap for combined diagnostic masks/conflicts is
  documented and not changed by the wrapper packager.

Do not repeat kernel, DTB, firmware, graphics, full GPT/QEMU or zstd
investigations. The packaged r6 FIT, embedded hashes, input manifest and
memory-contract result were already verified.

## New packaging change under review

Review:

- `scripts/host/phase9-package-r6.sh`
- `kernel/phase9/discovery-r6-gate.pins`
- `scripts/README.md`
- the reviewed-path list and exact owner/report pin handling in the new
  packager

The script is a host-only adaptation of the reviewed r5 packaging path. It
must preserve:

1. Seven r6 candidate pins plus four pinned G2 platform inputs (exactly
   eleven signed record digests).
2. A tracked, clean worktree, full reviewed-source commit ancestry/equality,
   committed package-review report and committed gate pins.
3. Exact copied review-report and owner-record hashes, owner signature
   verification, and reviewer/source-commit identity checks.
4. The boot #20 monitor and classifier pins, boot #17 wrapper geometry and
   prefix comparison, v3 validation/unpack, no-clobber publication, and a
   non-authorizing `DO-NOT-FLASH.txt`.
5. A pending gate that refuses while any source/record/review pin is pending.
   The r5 signed record and r5 wrapper must remain untouched.

The r6 payload FIT is pinned at 28,683,921 bytes; the established v3 wrapper
size target is 29,609,984 bytes. The reused boot #17 baseline is SHA-256
`cfaf1cfd281dff0d36fa7af5dc9a89a271e53ac9d4c3c4edc12c7f852861e718`.
The package must use a separate path
`OUT_DIR/UNSAFE-chainload-phase9-discovery-r6` and must fail if that
destination already exists or appears during publication.

## Owner record and gates

After an independent **GO for host packaging only**, prepare a new r6 owner
record containing the exact eleven existing digests, the actual reviewed
source commit, Kimi K3.1 Pro identity, host-packaging-only scope, and explicit
non-authorization of device access. The owner—not the lead or reviewer—must
sign that exact record with the established OpenSSH namespace. The source,
record and review hashes must be committed to `discovery-r6-gate.pins` before
the packager can run.

A host package does not authorize boot #23. Any later physical operation needs
its own independent readiness review and fresh written owner approval. No
permanent write, retry, slot change, or userdata write is in this scope.

## Required review response

State the exact reviewed commit, Kimi model/session, commands and evidence.
Report findings by severity with path/line references. Give GO/NO-GO only for
host packaging. Do not edit files, sign, package, boot, access the phone, or
authorize a physical operation. The lead must not approve its own changes.
