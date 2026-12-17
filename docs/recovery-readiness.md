# Recovery readiness — full recovery and Phase 9 RAM-only gate

**Status is scope-specific.** Full restoration of the current Android
installation, permanent boot/storage changes, and recovery after loss of ABL
remain **NO-GO**. A bounded RAM-only discovery boot is a separate, non-writing
trial class: boots #18–22 provide verified return evidence, but do not prove
that another boot is harmless or guarantee return. Boot #22 was executed once
under its exact conditional owner approval and returned after an entry
refusal; that approval is spent. This document grants no further device
authorization.

Scope is XT2141-2 RETUS, berlna, installed Android 13 build
`T1RM33.1-110-17-8-2`. This is a host-side assessment. An unlocked bootloader
and a modified boot image remain the recorded device state. Phase 4.6 audited a complete official
`T1RMS33.1-110-17-12` package obtained through Motorola Software Fix; see
[the Phase 4.6 report](../reports/phase-4.6-progress.md). [Phase 3.6 extraction
evidence](../reports/phase-3.6-installed-firmware.md)

| Item | Evidence and gap |
|---|---|
| Backup inventory | **Verified offline.** `python3 -I scripts/firmware/check_backup.py ../denial-berlna-out/device-backup` verified the exact 38 partition images and live ABL FDT. Names, sizes, capture SHA-256, independent manifest entries and current hashes agreed. Both manifests are local evidence from the same capture workflow and do not constitute OEM provenance. |
| Active slot boot chain | **Verified offline.** The captured active vbmeta size and digest match the prior device record. Its vendor_boot and dtbo match the signed hash descriptors checked locally. The active boot descriptor mismatch is associated with a Magisk record. The stored original boot hash identifies the older slot-B boot image. That older image is not a replacement for exact stock slot-A boot. |
| Exact installed-build stock boot | **Inaccessible.** Phase 4.6 confirmed the official 17-12 `boot.img` does **not** satisfy the installed `vbmeta_a` descriptor, so the stock `T1RM33.1-110-17-8-2` boot (expected size 54,415,360 B) is still missing. Its digest cannot be recovered from the installed slot, which is Magisk-patched. |
| Complete official package (17-12) | **Verified offline, Phase 4.6.** Software Fix produced `BERLNA_GLOBAL_T1RMS33.1-110-17-12` (7.5 GiB, 33 files). 26/26 manifest MD5s match; the AVB chain verifies (same key as the installed build, rollback 37); `boot`, `dtbo`, `vendor_boot` hashes match; all 4 `super` hashtrees verify; every one of the 38 captured partition dumps matches its GPT size. It covers GPT, the 14-partition boot chain, boot, vendor_boot, dtbo, vbmeta, vbmeta_system, radio, Bluetooth, DSP, logo and super. It is a restore target for **17-12, not the installed 17-8-2**. |
| Official recovery | **Verified by owner action, Phase 4.6.** Motorola Software Fix identified the connected XT2141-2 RETUS device and selected `T1RMS33.1-110-17-12`; the downloaded package was audited offline. The service is a Windows-hosted full-software update that drives a connected phone. What it would do to this specific unlocked, Magisk-patched unit, whether it preserves user data, and whether it can be stopped or retried mid-flash remain unverified. **Executing it is a device operation and is not authorized.** [Motorola Software Fix](https://en-us.support.motorola.com/app/softwarefix) · [Verizon update page](https://www.verizon.com/support/motorola-edge-5g-uw-update/) |
| Exact installed build metadata | **Verified.** Verizon's public page lists `T1RM33.1-110-17-8-2` as System Update 16, released 2024-07-01, with the May 2024 security patch. It offers an on-device OTA and the repair assistant, not a downloadable image. The page is evidence that the build exists in a carrier channel, not provenance for a restore package. |
| Third-party firmware listings | **Listed, untrusted, not downloaded.** Public listings name `T1RM33.1-110-17-8-2` (for example addrom) and a lolinet mirror carries a `berlna` tree with a `blankflash` directory. Neither is a Motorola channel. Hash, signing-chain and model provenance are unverified; the earlier `T1RMS33.1-110-17-8` mirror package did not match the phone's vbmeta digest. Nothing was downloaded or executed in Phase 4.5. |
| AVB and rollback | **Verified format and indices.** The offline verifier checks parent-delegated keys, descriptor bounds, signatures and image hashes. The installed build is rollback index 34 / HAB security version 34; the official 17-12 package is **37/37**. Upgrading is allowed; **reverting to 17-8-2 would be blocked**, so flashing is a one-way move. **Inaccessible.** Motorola's trusted root key, the device's stored rollback state and Qualcomm HAB authentication cannot be established offline. Embedded-key verification is cryptographic consistency, not independent OEM trust. [AOSP AVB documentation at b6d68322](https://android.git.googlesource.com/platform/external/avb/+show/b6d683222de58dafa23239db521f36fd4601e929/README.md) |
| Loss of ABL or its host transport | **Inaccessible.** No Motorola-verified berlna blankflash programmer, authorization, or working recovery path was found. The official package does not include one; `bootloader.img` and `gpt.bin` are flashed through fastboot and a failure there has no verified recovery. A third-party mirror `blankflash` directory exists but was not downloaded or executed. Escalation is Motorola support or authorized repair; service recovery remains unverified. |
| Device-specific data | **Verified omission by design.** User data, FRP, calibration and identity partitions such as persist/prodpersist, modemst1/2, fsg/fsc, cid, hw, utags and devinfo were excluded. Decide separately which additional evidence is necessary. Any extraction requires approval and private encrypted storage. Device-bound data can be unrecoverable from an ordinary image backup. |

## Strategy recommendation (Phase 5A)

Two strategies were compared in [recovery-strategy.md](recovery-strategy.md):
retain the installed `T1RM33.1-110-17-8-2` with the 17-12 package as an
emergency upgrade, or upgrade to 17-12 before the first Linux boot. The
recommendation is **retain**: it avoids an irreversible bootloader/GPT flash
before the RAM-only test, keeps the exact current boot image (the Magisk-patched
slot A is backed up), keeps the captured ABL evidence valid, and still leaves
the verified 17-12 package as a last-resort recovery. Upgrading first front-loads
the highest-risk operation, loses the return path to 17-8-2 and invalidates the
ABL memory-map evidence until it is re-captured.

**Exact installed-build boot.** `scripts/firmware/match_stock_image.py` tested
every available candidate against `vbmeta_a`. None matches; the stock
`T1RM33.1-110-17-8-2` boot is not recoverable from the material in hand. Slot
B's stock boot does match `vbmeta_b`, which validates the method.

**Phase 5B device confirmation (read-only ADB).** The phone reports slot `_a`,
`verifiedbootstate=orange`, `flash.locked=0`, HAB CID 50 / CSV 34 and Magisk
installed. Its runtime `ro.boot.vbmeta.digest` (6720 bytes) matches the private
`vbmeta_a` + `vbmeta_system_a` chain exactly, so the backup describes the
running boot chain. Battery was 99 % and charging.

## Owner actions that unblock the assessment

These are the only steps that can move items marked **Inaccessible**. None of
them may be performed by an agent, and none is authorized by this document.

1. **Decide the recovery target.** Software Fix produced a complete, verified
   official `T1RMS33.1-110-17-12` set (Phase 4.6). Accepting it means a one-way
   rollback-index move from 34 to 37 and a build-label change from `T1RM33` to
   `T1RMS33`; there is no verified path back to 17-8-2. The exact installed-build
   `boot` is still not available. Record this decision before any flash.
2. **Rollback evidence.** From a separately authorized read-only session, record
   the current slot, anti-rollback indices in use, and the vbmeta digest. That
   determines whether an older build can even boot.
3. **Trusted blankflash.** Ask Motorola support or an authorized service centre
   whether a signed berlna programmer exists. A mirror copy is not evidence. A
   failed `gpt`/`bootloader` flash currently has no verified recovery.
4. **User data.** Decide separately whether user-data extraction is needed; it
   requires explicit approval and private encrypted storage.

Items 1–3 remain blockers for **full restoration and permanent/modifying
operations** regardless of host progress. For a temporary RAM-only diagnostic,
see the separate, still-conditional gate in §9; it does not close any
full-restoration gap.

## Closure criteria

For a **full restore or permanent/modifying operation**, an owner and
independent reviewer must identify the exact boot and recovery artifacts,
verify trusted provenance and anti-rollback compatibility for every relevant
stage, and record a safe return path to the current Android configuration.
Record user-data restoration coverage separately. Preserve the current slot
and lock state. An older slot, generic recovery image, or a self-consistent
AVB signature leaves that gate closed. A bounded RAM-only diagnostic has the
separate §9 gate and is not evidence that these closure criteria are met.
See the [first-boot checklist](first-boot-checklist.md).

## What Phase 4.5 added (host evidence only)

- A fail-closed placement contract and 26 regression tests
  (`docs/abl-memory-contract.md`, `tests/test-memory-contract.py`). The captured
  ABL layout returns `GUARDED`, not `PASS`, because ABL's load address for
  U-Boot and its FDT is not observable offline.
- Runtime guards in U-Boot for malformed memory maps, failed ABL and carveout
  reservations, stale load addresses and relocation windows that overlap ABL's
  FDT/initrd.
- A re-check of official recovery channels. The installed build is listed by
  Verizon, but no trusted downloadable full image or Motorola-verified
  blankflash was found. Exact stock `boot` and the complete restore package
  remain missing.
- **Phase 4.6:** a complete official `T1RMS33.1-110-17-12` package was audited
  offline and verified end to end (manifest, AVB, hashtrees, GPT, boot chain).
  It closes the *artifact* gap for a full restore to 17-12, not the *authorization*
  or *return-path* gaps. The DTBs are byte-identical to the installed build.

None of this changes the **full-restore/permanent-operation** decision:
**NO-GO** until the exact artifacts, their provenance, rollback compatibility
and a verified full recovery path exist. The separate temporary RAM-only
assessment is recorded in §9.

## Phase 8A re-assessment (2026-12-15, host only)

**Verdict: full-recovery readiness remains NO-GO under the closure criteria
above.** Nothing in this Phase 8A assessment closed an Inaccessible full-
restore item. It separated the RAM-only return question from full restore;
Phase 9 later adds evidence for the former in §9.

| Question | Evidence | Status |
|---|---|---|
| Can a RAM-only trial return to the installed Android? | Phase 4/5 history is listed below. Phase 9 adds four physical returns: #18 returned after owner power-key recovery from U-Boot fatal 56; #19's monitor requested return after an unrecognized storage event (no inventory or refusal marker); #20 returned after `P9-REFUSED`; #21 after `table-location` refusal. The reports record slot A and unchanged vbmeta on #18–21; #19–21 reached Linux/UFS, while #21 validated both headers on the first physical disk but stopped before entry arrays. See [#18](../reports/phase-9-boot18.md), [#19](../reports/phase-9-boot19.md), [#20](../reports/phase-9-boot20.md), and [#21](../reports/phase-9-boot21.md). | **Return demonstrated, not guaranteed.** This evidence supports a separate bounded-trial assessment; it does not prove zero UFS/controller side effects or ensure #22 will return. |
| Can a damaged Android installation be restored to its current state? | Backup: both slots of the 19-partition boot chain, including the Magisk-patched `boot_a` that is running now. With the bootloader unlocked (`orange`), that image restores the current boot exactly. The missing stock 17-8-2 `boot` matters only to remove Magisk or relock. **Missing:** the installed 17-8-2 `super` (system/vendor), device-unique partitions (persist, modem state, calibration; excluded by design), userdata, and any trusted blankflash. The official 17-12 package restores a working Android but raises rollback 34 → 37, with no way back to 17-8-2. | **NO-GO** (unchanged). The Phase 9 RAM-only returns do not exercise full restoration. |

**Legitimate exact-firmware sources, re-checked.** A web search on
2026-12-15 found no Motorola- or Lenovo-hosted download of `T1RM33.1-110-17-8-2`.
Software Fix (Phase 4.6) remains the only official channel found, and it
offered 17-12. Third-party listings remain untrusted and were not downloaded.

**Practical significance of the gaps.** The missing full-restore artifacts
are not part of the intended RAM-only path, which writes no partition. They
remain consequential if a device or firmware fault damages Android, and do
not prove that UFS initialization has no controller side effects or guarantee
return. The owner decides whether to accept residual risk for each operation;
no agent can make that decision.

**Owner confirmation, fifth boot (recorded 2026-12-15).** The owner reports
that after the fifth temporary Linux boot the phone returned to Android and
is functioning normally. This is an **owner report**. Unlike boots 1, 2 and 4,
no slot suffix, vbmeta digest or `boot_completed` value was recorded for this
return. The read-only Android check before P8-1 (first-boot-runbook.md §8)
provides that evidence. The tally is now:
- 5 of 5 RAM-only boots returned to Android;
- 3 of them with an owner-verified slot and vbmeta record (boots 1, 2 and 4);
- 1 with "Android recovered" only (boot 3);
- 1 owner-reported (boot 5).

**Fresh Android baseline before P8-1 (owner-reported, recorded 2026-12-15).**
The owner reports a read-only Android check, now after the fifth boot:
`sys.boot_completed` = 1, active slot `_a`, vbmeta digest unchanged from
the recorded value, battery 78 %, 28 °C, health good. This is an **owner
report**; no raw output entered the repository. It supplies the slot and
vbmeta evidence that the fifth boot's return lacked, so the tally becomes:
5 of 5 RAM-only boots returned to Android, and the current state of the
installation matches the pre-trial records (slot `_a`, same vbmeta digest).
It does not change the full-restore verdict.

**Recovery gaps re-checked against local material (2026-12-15, host only).**
- The 39 backed-up boot-chain images verify against `SHA256SUMS.images`.
  The official 17-12 package verifies against its recorded SHA-256 list.
  **Verified** locally.
- The 17-12 package contains no programmer or blankflash: no `.elf`,
  `.mbn`, firehose or single-image file. Its `super` is 17-12 (the
  `phase5e-super` extraction), not the installed 17-8-2. The third-party
  17-8 package is a different build (17-8, not 17-8-2) and stays untrusted.
- Device-unique partitions (persist, modem state, calibration) exist only on
  the phone. Reading them is a device operation that needs root and `dd`
  against `/dev/block`, which AGENTS.md §1 reserves for a separate written
  owner approval. No host material can close this gap.

So the full-restore gaps are unchanged and cannot be closed from the host:
the 17-8-2 `super`, the device-unique partitions and a trusted blankflash.
None of them is on the RAM-only return path, which writes nothing.

## 9. Phase 9 RAM-only discovery gate (boot #23)

This section governs the separate, narrowly scoped RAM-only discovery trial.
It does **not** declare full recovery ready and the document itself does **not**
authorize a device operation. The Phase 4/5 checklist above is historical;
apply the exact Phase 9 operation plan and the current approval/review status
below.

**Verified physical recovery evidence:** boots #18–22 returned to Android
on slot A with matching vbmeta. Boot #18
required owner power-key recovery after U-Boot fatal 56. Boot #19's monitor
requested return after an **unrecognized storage event**; neither inventory
nor refusal marker arrived. Boot #20 returned after `P9-REFUSED`; boot #21
after `table-location` refusal. Boot #21 read both GPT headers on the first
physical disk and stopped before the entry arrays. Boot #22 read and
CRC/mirror-validated both entry arrays on the first enumerated LUN, then
refused at entry index 3. No full inventory or userdata offset was emitted.
No partition write, flash, erase, format, slot change, or filesystem mount
was reported. These outcomes improve the evidence for the RAM-only return
path; they are not a guarantee and do not rule out UFS controller or firmware
state changes.

**Boot #22 review and approval:** Kimi's readiness review said
**READY TO REQUEST OWNER APPROVAL**; the owner then approved the exact r5
artifact. That one-boot approval was consumed by boot #22 and is spent.
See [`phase-9-boot22-readiness-review.md`](../reports/phase-9-boot22-readiness-review.md)
and [`phase-9-boot22-operation.md`](../reports/phase-9-boot22-operation.md).

**Verified boot #22 outcome:** the read-only preflight passed. The monitor
reached Linux and returned on `P9-REFUSED`, `stage=entry`, `index=3`, on the
first enumerated LUN. Both GPT entry arrays had been read, mirrored, and CRC
checked before entry validation rejected index 3; the refusal marker does not
identify which entry predicate failed. No full inventory or userdata offset
was produced. The exact 35-event UFS denial replay completed with no
additional monitored warning/error or collector gap. No Linux thermal sample
arrived before the refusal return. The monitor requested return, and read-only
post-return checks verified Android on slot A with matching vbmeta and healthy
battery. No partition write, flash, erase, format, slot change, mount, retry,
ADB reboot, root, or pstore action occurred. See
[boot #22](../reports/phase-9-boot22.md).

**Boot #23 r6 status — executed once; approval spent.** The owner conditionally
approved the exact wrapper SHA-256
`e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072` for one
read-only inventory attempt. Kimi's plan review returned **PLAN COMPLETE FOR
CONDITIONAL APPROVAL** at commit `ef19356eda96f895e0a1a1350ea6d7f923b6e0b2`;
see [`phase-9-boot23-readiness-review.md`](../reports/phase-9-boot23-readiness-review.md).
The fresh preflight passed. The inspector emitted a six-LUN/77-partition
inventory marker and a userdata offset, but the live host monitor crashed at
startup; offline replay found two unexpected post-marker UFS errors. The
inventory is therefore **rejected for operation acceptance**. The owner
returned Android using the physical Power key and post-return checks passed.
See [`phase-9-boot23.md`](../reports/phase-9-boot23.md). No retry, write, or
installation is authorized by the spent approval.

**Host-monitor correction for any future separately approved attempt:** the
r6 monitor was invoked with isolated Python mode and failed to import its
packaged sibling `phase9_events.py`. The actual launch command must place the
package's `monitor/` directory on `sys.path`; an import check must use the
same launch mode. Keep assertions enabled. This host-side correction does
not require rebuilding the verified boot image.

The marker is not a raw entry-array dump, does not independently establish a
physical write target, and does not close full recovery readiness. Full
restore, permanent modifications, and recovery after ABL loss remain **NO-GO**
pending their separate recovery checklist and exact written approval.

**Residual risk:** “read-only GPT inventory” does not mean a side-effect-free
UFS probe. Device initialization and controller behavior may change internal
state; asynchronous filtering may miss events. Boot #23's marker reports a
userdata offset, but the raw entry arrays were not retained, and physical LUN
identity/write-target mapping remains **Inaccessible**. Full restore remains
**NO-GO** because the exact installed-build boot, current `super`,
device-unique data, and trusted blankflash/recovery path are missing.

The boot #20 limits remain in force without relaxation for any future
reviewed operation: one attempt; private capture and packaged
monitor/classifier verified before use; monitor invoked from the package's
`monitor/` directory with Python assertions enabled; exclusive host control;
cool gate; eight valid thermal zones; battery and GPU limits; 20-second
handoff window; return target by 55 seconds after handoff; 60-second operator
deadline; immediate return on refusal, inventory, anomaly, or incomplete
evidence; complete late-capture replay before accepting results. The detailed
values are in the operation record.

### Boot #24 outcome

**Verified** — the [single approved r6 inventory](../reports/phase-9-boot24.md)
passed live monitoring, replay and Android return checks. This supersedes
the earlier inaccessible physical mapping status for discovery. The private
sysfs mapping and Software Fix template agree on placement. The template
does not authenticate the installed PARTUUID. No physical write target
has been qualified for use. Approval is spent and full recovery remains
NO-GO under [§7](recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations).
