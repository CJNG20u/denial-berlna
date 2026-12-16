# Phase 4 recovery readiness

**NO-GO to execute recovery or any experimental boot.** Scope is XT2141-2
RETUS, berlna, installed Android 13 build `T1RM33.1-110-17-8-2`. This is a
host-side assessment. An unlocked bootloader and a modified boot image remain
the recorded device state. Phase 4.6 audited a complete official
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

Until 1–3 exist, the recovery gate cannot open regardless of host progress.

## Closure criteria

An owner and independent reviewer must identify the exact boot and recovery artifacts, verify trusted provenance and anti-rollback compatibility for every relevant stage, and record a safe return path to the current Android configuration. Record the user-data restoration coverage separately. Preserve the current slot and lock state. An older slot, generic recovery image, or a self-consistent AVB signature leaves the gate closed. See the [first-boot checklist](first-boot-checklist.md).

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

None of this changes the recovery decision: **NO-GO** until the exact artifacts,
their provenance, rollback compatibility and a verified return path exist.

## Phase 8A re-assessment (2026-12-15, host only)

**Verdict: recovery readiness remains NO-GO under the closure criteria above.**
Nothing new closes an Inaccessible item. The assessment now separates the
two recovery questions, because the next trials write nothing to the phone.

| Question | Evidence | Status |
|---|---|---|
| Can a RAM-only trial return to the installed Android? | `fastboot boot` writes no partition. Boots 1–4 returned to Android after a reset, with slot `_a` and the vbmeta digest unchanged where recorded ([5D](../reports/phase-5d-first-boot-results.md), [5F](../reports/phase-5f-progress.md), [5G](../reports/phase-5g-progress.md), [5H](../reports/phase-5h-progress.md)). The fifth boot's return is **owner-reported** (below); its slot and vbmeta digest were not recorded. The Phase 8 kernel passes the storage gate with no exception, keeps `ufshc@1d84000` disabled and adds no storage driver (`tests/check-phase8.sh`). `panic_on_oops=1 panic=45` resets on a kernel oops. | **Evidenced for RAM-only trials**, subject to the owner's decision. The new native display path drives panel rails and the reset line, so a dark panel is possible. The return path does not depend on the panel. |
| Can a damaged Android installation be restored to its current state? | Backup: both slots of the 19-partition boot chain, including the Magisk-patched `boot_a` that is running now. With the bootloader unlocked (`orange`), that image restores the current boot exactly. The missing stock 17-8-2 `boot` matters only to remove Magisk or relock. **Missing:** the installed 17-8-2 `super` (system/vendor), device-unique partitions (persist, modem state, calibration; excluded by design), userdata, and any trusted blankflash. The official 17-12 package restores a working Android but raises rollback 34 → 37, with no way back to 17-8-2. | **NO-GO** (unchanged). Not exercised by any planned Phase 8 trial. |

**Legitimate exact-firmware sources, re-checked.** A web search on
2026-12-15 found no Motorola- or Lenovo-hosted download of `T1RM33.1-110-17-8-2`.
Software Fix (Phase 4.6) remains the only official channel found, and it
offered 17-12. Third-party listings remain untrusted and were not downloaded.

**Practical significance of the gaps.** For RAM-only trials the gaps do not
change the return path. They matter only if Android storage is damaged by
something outside the plan (for example, a mistaken flash). Then the result
is either a one-way upgrade to 17-12 or loss of device-unique data. The owner
accepts or refuses that risk before each trial. No agent can make that
decision.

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
