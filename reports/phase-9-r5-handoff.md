# Phase 9 discovery r5 · host artifact and gate handoff

**Verified on the host** at `18bad5f61dc43b3ebc27c947f92f4ddce4405473`.
No device command, rebuild, package, signature, or emulator run was performed
for this handoff.

## Candidate preservation and artifact verification

The working tree was already at `main` / `origin/main` commit `18bad5f`.
Three pre-existing untracked Phase 8 reports were left untouched. Existing
candidate directories and the preceding r2 build artifacts were preserved.

**Verified** by recomputing the seven r5 pins from
`kernel/phase9/discovery-r5.sha256` against the saved FIT directory:

| Artifact | SHA-256 |
|---|---|
| `Image` | `a7ec77225ed9e43e4d033f11bd3aa85b0382adef32277cf1e2c340a37a61ea51` |
| `ufs.dtb` | `036b01e5bf0020277c0e1fa12b9c2e21d9bd4f236a044afe90f821742c0f76d9` |
| `cmdline` | `3583d4afeeaa4ecfa631445722a10ce1d2ae924082ab5e4497449c0d4feb4e7b` |
| `payload.dtb` | `3c973f72e47bc1ed58e23e9b41b3146845b75d7713f82468d1035d630fa74ea7` |
| `ramdisk.cpio.zst` | `a3969fc945a3fdf600638ff1f60d6900af719a62d3baf890d2351a85844c9b35` |
| `kernel.gz` | `382a1a70d27917237e3816459cbcbd160882b58914efee17074338798d6cd570` |
| `payload.itb` | `bc6bcc11cb139abd2bbf337df8f046bedc62f2bc93adb44783f887f0d3c1d209` |

**Verified**: the saved r5 input manifest passes; the FIT's embedded kernel,
DTB and ramdisk hashes validate and their bytes match the pinned files. The
saved build `Image` is byte-identical to the FIT directory's `Image`. The
zstd frame is 10,395,561 bytes followed by 30,039 NUL padding bytes. Decoding
the first frame with libzstd and comparing it to the saved cpio archive passed.
The plain zstd CLI rejects the padded stream as trailing unsupported data;
this is an expected tooling limitation for this format, not a successful
kernel-level test. Prior QEMU tests and the r5 report remain the evidence for
runtime behavior; they were not repeated.

## Independent review and packaging

**Blocked** — no independent r5 review exists in the checkout or local
candidate records. `AGENTS.md` assigns Codex CLI the independent kernel and
safety review role. Codex is unavailable in this session. This handoff is not
that review and does not approve r5.

An unsigned, mode-restricted owner-record draft was prepared outside Git at
`OUT_DIR/p9-discovery-r5-review-DRAFT`. Its decision remains `pending`; no key
was accessed and no signature was created. It binds the eleven candidate and
platform-input digests, but it is not acceptable to the packaging verifier.

**Verified** — `scripts/host/phase9-package.sh` currently supports only r4:
it pins the r4 review-record digest, r4 FIT digest, r4 image name and package
destination. It must not be used to package r5. After Codex review, prepare a
reviewed r5 packaging change that pins the final reviewed record and candidate,
then verify the signed eleven-digest record, v3 wrapper, unpacked contents,
boot #17 geometry, saved checksums, monitor/classifier and recovery checks.
Only then can the owner sign the exact record and packaging run. Packaging
approval will not authorize a boot.

## Device and installation gates

**Inaccessible / not done** — no physical partition inventory or userdata
offset has been established. Boot #21 validated both GPT headers on the first
physical disk but stopped before entry arrays. The r5 synthetic and QEMU
evidence does not establish phone geometry or identify a physical write
target.

Boot #22 is **not authorized**. An exact approval request cannot yet name an
artifact because r5 has no independent review, signed record, or packaged
wrapper digest. Do not boot or inspect the phone until those gates are met and
the owner gives fresh written approval for the exact operation and artifact.

Writable emergency recovery and standalone cold boot remain **Inaccessible**.
The installation target remains the reviewed proposal: Denial bootstrap on
`boot_a`, persistent Linux storage on `userdata`, all other 75 partitions
preserved. Existing QEMU rescue/handoff tests are not physical recovery
evidence. The owner's decision not to return to Android is recorded as a
product goal, not as a waiver of recovery, review, or per-operation approval.
Unfinished peripheral drivers are not listed as installation prerequisites.

## Commands and outcomes

- `git status --short --branch`; `git log -8 --oneline`: confirmed the stated
  main checkpoint and identified pre-existing untracked files.
- `sha256sum -c kernel/phase9/discovery-r5.sha256` in the saved candidate
  directory: **PASS**, seven of seven.
- `sha256sum -c SHA256SUMS` in the saved r5 inputs directory: **PASS**.
- Read-only FIT embedded-hash and component comparison: **PASS**.
- Saved build `Image` versus saved FIT `Image`: **PASS**, byte-identical.
- First-frame libzstd decode versus saved cpio archive and zero-padding check:
  **PASS**.
- No rebuild, QEMU run, CI run, signing, packaging, device access, or physical
  operation was performed.
