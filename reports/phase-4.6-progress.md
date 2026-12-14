# Phase 4.6 progress — official recovery firmware audit

Scope: **offline analysis only.** No ADB, fastboot, flashing, reboot, partition
change or Motorola Rescue was executed. Nothing was copied out of the package
and no proprietary image or device identifier is published here.

## Checkpoint 1 — artefact identification

The owner obtained the package directly through Motorola Software Fix, which
identified the connected XT2141-2 RETUS device and selected it.

| Item | Value |
|---|---|
| Path | `<owner Downloads>/BERLNA_GLOBAL_T1RMS33.1_110_17_12_subsidy_DEFAULT_regulatory_DEFAULT_cid50_CFC.xml` (kept outside the repository) |
| Kind | **Directory**, an extracted Software Fix/Rescue package (not an archive or a single XML) |
| Size | 7.5 GiB, 33 files |
| Build | `T1RMS33.1-110-17-12`, fingerprint `motorola/berlna_global/berlna:13/T1RMS33.1-110-17-12/f7bcd-35c05:user/release-keys` |
| Build date | 2024-07-17 11:31:02 CDT |
| Product / CID | `berlna_global`, CID `0x0032` (50, Retail) |
| HAB | product `berlna`, security version **37**, region Retail, AR sum `009` |
| Modem / FSG / MBM | `M7325_HI43_45.1293.01.105R`, `FSG-7325-02.138`, `MBM-3.0-berlna_global-daf8cbfd1-240717` |
| Kernel | `5.4.254-moto-00318-g721b1c0eef72`, built 2024-07-17 |

Installed device (Phase 1/3.6): `T1RM33.1-110-17-8-2` (incremental
`bc18e6-311a5`), AVB rollback 34, security patch 2024-05-01, MBM
`f3f80e80a08-240529`. The package is a **different and newer build with a
different build identifier** (`T1RMS33…` vs `T1RM33…`), selected for this
device by Motorola's own tool. The `S` is not documented Motorola semantics and
is not interpreted here.

## Checkpoint 2 — integrity

**Verified** with `scripts/firmware/audit_recovery_package.py` (new, committed):

| Check | Result |
|---|---|
| `flashfile.xml` / `servicefile.xml` manifest | 26 file-flash steps, identical file lists, one CID |
| Manifest MD5s | **26/26 match** (every file read in place) |
| Boot/vendor_boot v3 headers | valid; sections fit the files |
| AVB chain | 2 vbmeta structs, auth hash + RSA signature valid, **same key** as the installed build (`sha1 fd29248b…`) |
| AVB hash descriptors | `boot` (54,415,360 B), `dtbo` (3,266,100 B), `vendor_boot` (3,190,784 B) all match |
| AVB hashtrees over `super` | **4/4 verify**: `product`, `vendor`, `system`, `system_ext` (dm-verity roots recomputed from the sparse chunks) |
| Super sparse set | 15 chunks, all declare the GPT `super` size 15,854,469,120 B; chunk numbers contiguous; no overlapping extents |
| Logical partition metadata | geometry and both table checksums valid; A/B virtual partitions as expected |
| GPT container | 6 LUN tables, 75 partitions; **all 38 captured partition dumps match their GPT size exactly** (`boot` 96 MiB, `vendor_boot` 96 MiB, `dtbo` 24 MiB, `abl` 1 MiB, `xbl` 5 MiB, …), so the layout is unchanged |
| Bootloader container | `SINGLE_N_LONELY` with recipe and 14 boot-chain payloads (`tz`, `hyp`, `devcfg`, `keymaster`, `storsec`, `uefisecapp`, `prov`, `abl`, `aop`, `qupfw`, `cpucp`, `shrm`, `xbl_config`, `xbl`), every payload inside its GPT slot |
| Image sizes | `boot`, `vendor_boot`, `dtbo`, both vbmeta images, `radio`, DSP, Bluetooth and logo all fit their GPT partitions |

**Not verified:** the Qualcomm/Motorola HAB signature over the boot-chain images.
That needs the OEM root CA, which is not available offline. The package's
`signing-info.txt` is metadata, not proof. Cryptographic consistency is not
independently established OEM trust.

## Checkpoint 3 — comparison with the installed build and the 17-8 package

**Verified by hashing against the private backup** (`../denial-berlna-out/device-backup`):

- Every boot-chain payload in this package differs from both installed slots
  (ABL: 318,837 of 339,968 bytes differ from slot A).
- The package's `boot.img`, `dtbo.img` and `vendor_boot.img` do **not** satisfy
  the installed `vbmeta_a` descriptors, so the exact stock slot-A `boot` is
  **still missing**. Its expected size is known (54,415,360 B); its digest is not
  recoverable.
- **The vendor_boot DTB area is byte-identical across all three builds** —
  installed device slot A, the third-party 17-8 package, and this official 17-12
  package: 4 concatenated DTBs, 1,415,390 bytes, `sha256 f1c91c4d…`. The base
  device tree, and therefore the firmware carveouts and splash reservation, did
  not change.
- The vendor_boot command line is identical except `androidboot.hab.csv=34` →
  `37`.
- `dspso.bin` is byte-identical to the 17-8 package; `radio.img`, `BTFM.bin`,
  `logo.bin`, `gpt.bin` and `bootloader.img` changed.
- The per-image anti-rollback version table is unchanged (`AR sum 009`); the HAB
  security version and the AVB rollback index both rise 34 → 37.
- **Coverage gained:** the device backup has no `modem`, `dsp`, `bluetooth`,
  `logo` or `super` images. This package supplies all of them, plus the full
  boot chain.

## Checkpoint 4 — what it means for our work

| Area | Effect |
|---|---|
| Device tree / carveouts | **None.** The DTBs are byte-identical, so the control/payload DTB, the memory contract and the splash evidence stay valid for 17-12. |
| U-Boot chainload | **No code change.** It is RAM-only and never reads storage; the package does not affect the build. |
| ABL | **Changed** (new payload, new MBM date). The captured ABL memory map and the "GUARDED" load-address evidence describe the *old* ABL. After any update, `/sys/firmware/fdt` must be re-captured and the contract re-run, and P6 (ABL acceptance) is unverified for the new bootloader. |
| Kernel reference | The stock kernel changed (5.4.254-moto, 2024-08 patch). A new downstream reference tag `MMI-T1RMS33.1-110-17-12` exists if the port wants it; the mainline work is unaffected. |
| DTBO | Changed, but the chainload injects its own DTB and never uses the vendor dtbo. |

## Recovery assessment

This is the first **complete, internally verified, official** restore set for
berlna in hand. It is suitable as a recovery target **for build 17-12**, not for
the installed 17-8-2.

| Question | Answer |
|---|---|
| Complete for a full restore? | **Yes** for every flashable partition the package defines: GPT, boot chain, boot, vendor_boot, dtbo, vbmeta, vbmeta_system, radio, Bluetooth, DSP, logo, super. |
| Exact match to the installed build? | **No.** 17-12 is a newer build on a different channel label; the exact stock slot-A boot is still missing. |
| Anti-rollback compatible? | **Upgrading is allowed** (34 → 37). **Reverting afterwards is blocked** by the rollback index, so flashing is effectively a one-way move to 17-12. |
| Data? | `flashfile.xml` erases `userdata`, `metadata`, `carrier`, `ddr`; `servicefile.xml` erases only `carrier` and `ddr`. Which one Software Fix uses is not recorded, so data loss is unresolved. |
| Provenance? | Owner-attested download from Motorola Software Fix; internally consistent and key-continuous with the installed build; **no independent OEM root trust**. |
| Brick recovery if the bootloader flash fails? | **No verified blankflash.** A failed `gpt`/`bootloader` flash remains potentially unrecoverable. |

Remaining recovery blockers: (1) no blankflash, (2) one-way upgrade, (3) no
independent HAB trust, (4) the exact installed build is still unavailable,
(5) flashing is a device operation that requires explicit owner approval.

## Commands and tests

```sh
source scripts/lib.sh
python3 -I -B scripts/firmware/audit_recovery_package.py \
  "<package-dir>" --verify-super --device-backup ../denial-berlna-out/device-backup/images
python3 -I -B tests/test-recovery-audit.py
```

Audit result on this package: all checks **PASS**, package status `UNVERIFIED`
only because HAB authentication cannot be evaluated offline. One tool limit: a
sparse don't-care region is treated as zeros when computing a hashtree root; on
this package no such region falls inside a verified partition, and all four
roots match.

All host suites pass on the same commit: `tests/phase4-regressions.py` (9),
`tests/test-memory-contract.py` (26, plus the artifact integration class when
`OUT_DIR` is set), `tests/test-recovery-audit.py` (12) and
`scripts/validate-chainload.sh` (61 checks plus all 25 QEMU assertions).

## Final assessment

| Decision | Status | Basis |
|---|---|---|
| Phase 5 host preparation (DTS/driver work) | **GO** | The official package confirms the DT did not change, and every host check passes. |
| Phase 5 hardware bring-up | **NO-GO** | Phase 5 is a device phase. It requires the Phase 4 first-boot gate, a bootloader whose behaviour is characterized on the device, and a recovery path. None of those exist yet. |
| Recovery readiness | **NO-GO to execute**, artifact gap narrowed | A complete official 17-12 set is verified, but executing it needs owner approval, accepts a one-way upgrade, and still has no blankflash. |
| Temporary hardware boot | **NO-GO** | ABL changed; the captured map/acceptance evidence no longer describes the bootloader that would run after an update. Re-capture and re-review first. |
| Permanent installation / Denial Mobile | **NO-GO** | Follows from the above. |

No device operation is authorized. Stop for owner review.
