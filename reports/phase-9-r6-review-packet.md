# Phase 9 discovery r6 · focused independent review packet

**Status:** host-only candidate. No Android wrapper or boot image is
packaged; no phone command or operation is authorized. The r5 boot #22
approval is spent and does not apply to r6.

## Exact change scope

- r5 base commit: `18bad5f61dc43b3ebc27c947f92f4ddce4405473`.
- Review the r6 changes in `kernel/phase9/inspect.c`,
  `tests/phase9-gpt.py`, `scripts/host/phase9-inputs-r6.sh`,
  `scripts/host/phase9-repack-r6.sh`, the r6 pin file, and this packet.
- Review only the r6 diagnostic logic and candidate assembly. Kernel Image,
  DTBs, command line, firmware, U-Boot, GPU, display and touch stack are
  reused from the verified r5/r2 inputs.

## Boot #22 evidence and limits

**Verified:** the r5 inspector returned `P9-REFUSED`, `stage=entry`,
`index=3`, on the first enumerated LUN. Its old output combined multiple
predicates, so the exact failure cannot be recovered from the saved output.
The host replay validated the 35 expected UFS denials; Android returned.
Both GPT arrays had passed r5 mirror/CRC checks before the entry validator.
No full inventory or userdata offset was produced. Raw captures remain
outside Git.

**Inaccessible:** the physical entry fields themselves were not preserved.
The physical LUN cannot be mapped to a Motorola reference-LUN letter from
the Linux disk letter alone.

**Assumption, not a cause finding:** the pinned Motorola reference inventory
contains a 16 MiB LUN with no partition at entry index 3, while other
reference LUNs have populated entries there. A partially populated
zero-type-GUID unused slot is a plausible false refusal if the physical
capacity maps to that reference LUN; boot #22 did not record the capacity or
entry bytes, so this is unproven.

## UEFI comparison and r6 changes

Normative comparison: [UEFI Specification 2.10 §5.3.1 and §5.3.3](https://uefi.org/specs/UEFI/2.10/05_GUID_Partition_Table_Format.html).

The private Motorola reference inventory is the checksum-pinned capture read
by `tests/phase9-gpt.py` (the test verifies its recorded hash). It contains
six LUN layouts and 77 named partitions. In that reference, the 16 MiB
layout has no entry at index 3 while other layouts have a used entry there.
This is a layout comparison only; it does not identify boot #22's physical
LUN, whose capacity was not logged.

| Predicate in r5 | UEFI / Motorola assessment | r6 behavior |
|---|---|---|
| Skip only an entirely zero 128-byte entry; reject a zero type GUID otherwise | UEFI 2.10 §5.3.1 explicitly describes an all-zero unused entry; §5.3.3 Table 5.6 says a zero `PartitionTypeGUID` defines an unused entry. The more specific field rule permits other stale bytes in an unused slot. The Motorola reference contains unused slots. | Treat zero type GUID as unused; count partially populated unused slots without printing their bytes. Count only nonzero type GUIDs toward the expected partition count or sysfs checks. Reviewer should challenge this interpretation against both specification clauses. |
| Reject an empty first UTF-16 name unit | UEFI defines `PartitionName` as a null-terminated string; empty is a valid string. It need not be a structural GPT error. The Motorola inventory comparator still requires the expected labels. | Accept empty name during GPT structural validation; the later exact Motorola label comparison still refuses a mismatch. |
| Reject zero unique GUID for a used entry | A used entry needs its own unique GUID; preserving this is a genuine integrity check. | Keep and report `entry-unique-guid`. |
| Reject inverted or out-of-usable-range extents | GPT partitions use inclusive LBAs within the header-declared usable interval. | Keep; split to `entry-range-order` and `entry-outside-usable`. |
| Reject duplicate unique GUIDs and overlapping used extents | Preserve GPT integrity checks. | Keep; report separately as `entry-duplicate-guid` and `entry-overlap`. |

Entry refusal diagnostics are fixed labels plus bounded index, capacity and
predicate bitmasks/counters. They expose no GUIDs, partition names, raw entry
bytes or identities. The capacity is a comparison hint only and never
identifies a physical write target. No extra reads beyond the two already
bounded, CRC/mirror-checked entry arrays are added.

The existing 4096-byte sector, 128-entry limit, bounded table placement,
header pair/CRC, table mirror/CRC, capacity, transport, block-read-only,
partition sysfs geometry, exact expected counts, names/sizes and no-mount/no-
partition-payload-read checks remain in force. The index-3 failure itself is
not represented as resolved until an independently reviewed candidate and
future separately approved trial establish that.

## Reused artifacts and r6 candidate pins

**Verified, reused without rebuilding:** the r5 Image, kernel.gz, UFS and
payload DTBs, command line, G2/U-Boot inputs, firmware, bootloader and
graphical stack. r6 changes the inspector binary, initramfs and derived FIT
only. The memory contract remains **GUARDED**, not a physical placement pass.

`kernel/phase9/discovery-r6.sha256` pins the seven existing candidate files:

| Artifact | SHA-256 |
|---|---|
| `Image` | `a7ec77225ed9e43e4d033f11bd3aa85b0382adef32277cf1e2c340a37a61ea51` |
| `ufs.dtb` | `036b01e5bf0020277c0e1fa12b9c2e21d9bd4f236a044afe90f821742c0f76d9` |
| `cmdline` | `3583d4afeeaa4ecfa631445722a10ce1d2ae924082ab5e4497449c0d4feb4e7b` |
| `payload.dtb` | `3c973f72e47bc1ed58e23e9b41b3146845b75d7713f82468d1035d630fa74ea7` |
| `ramdisk.cpio.zst` | `84573024416f36464d9e35d6ce93e07b7b2ecfce933de9cb502840fa1c947422` |
| `kernel.gz` | `382a1a70d27917237e3816459cbcbd160882b58914efee17074338798d6cd570` |
| `payload.itb` | `3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6` |

The FIT remains 28,683,921 bytes to match boot #17 wrapper geometry. Its
embedded kernel, FDT and ramdisk hashes were verified by the repacker; no
Android wrapper or owner-signed r6 record exists.

The changed uncompressed inspector and intermediate initramfs inputs are
also pinned in the private r6 input manifest: `inspect-ufs`
`375e309f7f0c4edae6094b3edf4d74fbb13761f9d9067872a5df4be8f3f589d1`,
`ramdisk.cpio.gz`
`518e7baf22f64d575b01344c7968999bee8e03d3cbf8975ad19e89d8266ac6f0`.

## Focused host validation performed

- `python3 -I -B tests/phase9-gpt.py ../denial-berlna-out/device-backup/partitions.txt`:
  **PASS**; it compiled fixture and production inspector paths with
  `-Wall -Wextra -Werror`, exercised four valid layouts, 24 refusal
  cases, partial zero-type unused entries, an empty name reaching the
  reference-label check, exact reason labels and bounded unused-entry
  diagnostics.
- `bash -n scripts/host/phase9-inputs-r6.sh scripts/host/phase9-repack-r6.sh`:
  **PASS**.
- Existing r5 input manifest: **PASS**; r6 reuse comparisons verified the
  unchanged DTBs and command line.
- Repacker verified r6 FIT embedded hashes and byte equality of the reused
  kernel/FDT, then reported `GUARDED`.

**Corrected invocation failure:** the first r6 input-script run called the
GPT test from the external work directory with a relative repository path and
failed to locate the test file. The script now uses `$REPO_ROOT`; the
corrected run passed. No phone operation occurred.

An initial standalone `cc -fsyntax-only` invocation also lacked the generated
`inventory.h` include and failed before compiling the inspector. The focused
`tests/phase9-gpt.py` driver generates that header, compiles both fixture and
production host inspector paths with warnings-as-errors, and passed. No
artifact or device state changed from the failed invocation.

## Required independent disposition

Review the exact r6 source commit and these candidate hashes, challenge the
UEFI interpretation and Motorola-reference comparison, inspect all changed
predicates/diagnostics and tests, and give one focused host-candidate
disposition with findings by severity. Do not package, sign, boot, access
hardware, or imply the boot #22 physical refusal was fixed. No permanent
installation or storage writes are authorized.

## Independent result

Kimi K3.1 Pro reviewed exact commit
`17d3683b670ddf185a83c5cb5ab28d1de998aee8` in a separate model-specific,
read-only OpenCode session. **PASS for the host-only r6 FIT candidate only.**
No critical/high/medium findings were reported. One low, non-blocking
test-coverage gap for combined diagnostic masks/conflicts is recorded in
[`phase-9-r6-independent-review.md`](phase-9-r6-independent-review.md).
The physical r5 refusal cause remains inaccessible; r6 has not been booted.
