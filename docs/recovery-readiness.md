# Phase 4 recovery readiness

**NO-GO for recovery and any experimental boot.** Scope is XT2141-2 RETUS, berlna, installed Android 13 build `T1RM33.1-110-17-8-2`. This is a host-side assessment. An unlocked bootloader and a modified boot image remain the recorded device state. [Phase 3.6 extraction evidence](../reports/phase-3.6-installed-firmware.md)

| Item | Evidence and gap |
|---|---|
| Backup inventory | **Verified offline.** `python3 -I scripts/firmware/check_backup.py ../denial-berlna-out/device-backup` verified the exact 38 partition images and live ABL FDT. Names, sizes, capture SHA-256, independent manifest entries and current hashes agreed. Both manifests are local evidence from the same capture workflow and do not constitute OEM provenance. |
| Active slot boot chain | **Verified offline.** The captured active vbmeta size and digest match the prior device record. Its vendor_boot and dtbo match the signed hash descriptors checked locally. The active boot descriptor mismatch is associated with a Magisk record. The stored original boot hash identifies the older slot-B boot image. That older image is not a replacement for exact stock slot-A boot. |
| Exact stock boot and complete package | **Inaccessible.** No trusted copy for the installed build was located in the host evidence or an official public download verified during the review. Still missing are same-build stock boot, complete super/logical partitions, radio, DSP, Bluetooth and logo. A matching OTA might be incremental and require the correct source images. Require exact target build metadata, artifact provenance and signed-partition verification. |
| Official recovery | **Verified documentation, re-checked Phase 4.5.** Motorola describes Software Fix Rescue as a Windows-hosted full software update and warns to back up device data. The Software Upgrade/Repair Assistant is the equivalent Verizon-documented route. **Inaccessible.** What either service offers for this exact unit, channel and build, whether an exact older build can be retrieved, and service availability with an inaccessible ABL remain unverified. Motorola support pages returned HTTP 403 to the host fetcher; only search-indexed text was available. [Motorola Software Fix](https://en-us.support.motorola.com/app/softwarefix) · [Motorola Rescue guide](https://en-us.support.motorola.com/app/answers/detail/a_id/171320) · [Verizon update page](https://www.verizon.com/support/motorola-edge-5g-uw-update/) |
| Exact installed build metadata | **Verified.** Verizon's public page lists `T1RM33.1-110-17-8-2` as System Update 16, released 2024-07-01, with the May 2024 security patch. It offers an on-device OTA and the repair assistant, not a downloadable image. The page is evidence that the build exists in a carrier channel, not provenance for a restore package. |
| Third-party firmware listings | **Listed, untrusted, not downloaded.** Public listings name `T1RM33.1-110-17-8-2` (for example addrom) and a lolinet mirror carries a `berlna` tree with a `blankflash` directory. Neither is a Motorola channel. Hash, signing-chain and model provenance are unverified; the earlier `T1RMS33.1-110-17-8` mirror package did not match the phone's vbmeta digest. Nothing was downloaded or executed in Phase 4.5. |
| AVB and rollback | **Verified format.** AVB trust begins at an independently trusted top-level key, with delegated keys and rollback indices at their respective locations. The offline verifier checks parent-delegated key equality and descriptor bounds. Signature verification with an embedded top-level key alone cannot establish OEM trust. **Inaccessible.** Motorola's trusted key provenance, device-stored rollback indices, Qualcomm boot-chain authentication and any newer package's compatibility are unresolved. A newer label alone is insufficient. [AOSP AVB documentation at b6d68322](https://android.git.googlesource.com/platform/external/avb/+show/b6d683222de58dafa23239db521f36fd4601e929/README.md) |
| Loss of ABL or its host transport | **Inaccessible.** No Motorola-verified berlna blankflash programmer, authorization, or working recovery path was found. Third-party search hits do not establish trust or model suitability. A mirror `blankflash` directory exists but was not downloaded or executed. For loss of ABL, the documented escalation is Motorola support or authorized repair. Service recovery remains unverified. |
| Device-specific data | **Verified omission by design.** User data, FRP, calibration and identity partitions such as persist/prodpersist, modemst1/2, fsg/fsc, cid, hw, utags and devinfo were excluded. Decide separately which additional evidence is necessary. Any extraction requires approval and private encrypted storage. Device-bound data can be unrecoverable from an ordinary image backup. |

## Owner actions that unblock the assessment

These are the only steps that can move items marked **Inaccessible**. None of
them may be performed by an agent, and none is authorized by this document.

1. **Exact installed-build stock images.** Run Motorola Software Fix (or the
   Verizon Repair Assistant) against this phone on a Windows host, with the
   phone connected, and export or record the package it downloads. Do not flash.
   Report the package version, hashes and signing chain. This is the only
   documented channel that can produce the same-build `boot` and the complete
   restore set.
2. **Rollback evidence.** From a separately authorized read-only session, record
   the current slot, anti-rollback indices in use, and the vbmeta digest. That
   determines whether an older build can even boot.
3. **Trusted blankflash.** Ask Motorola support or an authorized service centre
   whether a signed berlna programmer exists. A mirror copy is not evidence.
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

None of this changes the recovery decision: **NO-GO** until the exact artifacts,
their provenance, rollback compatibility and a verified return path exist.
