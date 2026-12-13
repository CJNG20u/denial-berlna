# Phase 3.6 report: installed firmware extraction (read-only)

Date: 2026-12-13. Owner-approved **read-only** extraction over ADB root
(Magisk 31.1). Phone commands: getprop, id, ls/readlink, blockdev, sha256sum,
cat of allowlisted block devices and `/sys/firmware/fdt`. Nothing was written,
flashed, rebooted or switched. No temp files were created on the phone.
Backups are private (`../denial-berlna-out/device-backup`, 0700) and never committed.

## Device
berlna XT2141-2, build T1RM33.1-110-17-8-2, bootloader
MBM-3.0-berlna_global-f3f80e80a08-240529, active slot `_a`, unlocked (orange),
root confirmed (uid 0). The vbmeta digest is unchanged since Phase 1.

## Backup verification
- 38 partitions (boot chain + bootloader chain, both slots) plus the live ABL FDT: **39/39 PASS**. Host size == `blockdev --getsize64` and host SHA-256 == on-device `sha256sum`.
- A second independent extraction via `scripts/device-readonly-backup.sh` was byte-identical.
- Device-unique and security-sensitive partitions were not read (list in `docs/firmware-analysis.md`).

## Findings
See `docs/firmware-analysis.md` § Installed firmware for detail.

- **Slot A** vbmeta chain: RSA valid, 6720 B, **digest == the phone's.** vendor_boot_a and dtbo_a verified exact stock.
- **Slot B** is the older T1RM33.1-110-17 (rollback 28, bootloader chain 231104).
- **Magisk:**
  - `boot_a` is patched. The original Magisk recorded (SHA-1 `df015fc3…`) is exactly `boot_b`, slot B's stock boot.
  - The phone runs a 2023-11 kernel on a 2024-05 vendor/system.
  - **Stock slot-A boot is not on the phone**, and Magisk kept no backup.
- **Installed DT:** base DTB + berlna DTBO (entry 5; the index is build-specific) are byte-identical to the package's. `dt_compare` 13/13 PASS: 26/26 carveouts, rails, keys, splash, panel.
- **Installed ABL/XBL:** equal to the package apart from build stamps; same uefiplat.cfg memory map. The running kernel header has text_offset 0x80000 (as U-Boot now does).
- **Live ABL FDT:**
  - 3 unsorted `/memory` banks (7.90 GiB, 2-cell).
  - initrd range 64-bit, exactly vendor ramdisk + boot ramdisk: header-v3 concatenation **confirmed**.
  - splash_region 0xE1000000+0x2300000 after ABL's rewrite.
  - `/chosen/mmi,bl_sigs` property names that dtc rejects (libfdt is fine).

## Implementation changes
- `tests/qemu-chainload.sh` + `scripts/package-chainload.sh`: new **ablfdt** emulation case. The previous-bootloader FDT carries dtc-invalid `/chosen` property names and an ABL-style `splash_region`; U-Boot must report the region exactly and still boot the payload.
- `scripts/firmware/dtnodes.py`: decompile with `dtc -f` (ABL's live FDT quirk).
- `scripts/device-readonly-backup.sh` (approval flag, partition allowlist and denylist, read-only commands only) and `scripts/verify-device-backup.sh` (host-only).
- No kernel/DT/U-Boot functional change was required: all installed-firmware facts match the Phase 3.5 implementation (carveouts, rails, text_offset 0x80000, 64-bit initrd cells, bank sorting by upstream `board.c`, `NR_DRAM_BANKS` 24).
- Docs: firmware analysis, recovery plan §1/§7/§8, the reserved-memory table's provenance.
- CI fixes (CI had been red since Phase 3):
  - Install `libc6-dev-arm64-cross`. Without it, the BusyBox cross build fell back to the host `/usr/include` and failed on `bits/libc-header-start.h`.
  - The BusyBox build runs in a `set -e` subshell. `{ …; } || die` had hidden that failed `make`.
  - The BusyBox tarball has a Debian mirror fallback (byte-identical; pinned SHA-256 still enforced).
  - The source cache is saved right after the fetch step instead of on job success.

## Tests
- QEMU chainload 21/21 PASS, including 4 new ablfdt checks.
- `verify-device-backup.sh`: 0 unexpected failures. The one boot_a AVB mismatch is the documented Magisk effect.
- Kernel/DTB/U-Boot artifacts are unchanged from Phase 3.5, apart from the QEMU test payload set.
- Hardware boot: UNTESTED.

## Remaining blockers
1. Stock `boot_a` (T1RM33.1-110-17-8-2), plus super, radio/dsp/bluetooth/logo for a full restore; no blankflash.
2. ABL acceptance of `fastboot boot` with U-Boot, and its use of text_offset (P6). Only hardware can show this.
3. Framebuffer pixel format and stride (P5).
4. Independent review (checklist item 1).

**Recovery: NOT READY. Device experiments: NO-GO.**
Ready for an independent Codex review of the repository at this commit.
