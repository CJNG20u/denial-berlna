# Boot blockers

Status (Phase 3): **no device operation is authorized.** The chainload images are
UNSAFE / UNREVIEWED and were built for host-side inspection only.

| ID | Blocker | Status (Phase 3.5) |
|---|---|---|
| P1 | DTB can't be delivered without writing `vendor_boot` | **Addressed by design, unproven on hardware:** RAM-only U-Boot chainload (`bootloader/`) |
| P2 | ABL DTB/DTBO selection | **Avoided** by the chainload; still unknown for any vendor_boot route |
| P3 | `fastboot boot` is not risk-free | Open. Stage-1 audit narrowed it; Phase 3.5 checked it against the stock DT (carveouts identical, USB rails match, LPASS clock controller disabled) |
| P4 | Recovery readiness | **Narrowed, still blocking.** A complete official `T1RMS33.1-110-17-12` package was obtained and verified offline (Phase 4.6). Executing it is a one-way rollback move (34→37), the exact installed-build `boot` is still missing, and there is no blankflash. See `docs/recovery-readiness.md` |
| P5 | Display handoff unverified | **Resolved conservatively:** address and resolution now verified from firmware, format/stride not; framebuffer stays disabled |
| P6 | Motorola ABL behaviour with a U-Boot "kernel" | **Open, narrowed.** Static ABL analysis, header parity, a host memory contract and fail-closed relocation checks. The official 17-12 package contains a **different ABL**, so acceptance must be re-verified for that loader; hardware still required |
| P7 | Hang behaviour (watchdog is firmware-owned) | **New, open:** recovery needs a forced reset |

## P1: DTB in vendor_boot → RAM-only U-Boot chainload

berlna uses boot header v3. ABL takes the DTB from the flashed `vendor_boot`, and
`fastboot boot` uploads only a boot image. Routes evaluated, in the priority order
of the Phase 3 brief:

| Route | Writes to device | Verdict |
|---|---|---|
| **U-Boot as the boot.img kernel, payload FIT in the boot.img ramdisk** | no | **Implemented.** Built, structurally validated, emulated end to end in QEMU. Hardware compatibility UNTESTED (P6) |
| Qualcomm shim (e.g. a stub that swaps the DTB) | no | Not needed: U-Boot already provides DTB replacement plus a memory-map handoff, hash verification and a fail-closed console. A custom shim would be new, unreviewed code with less coverage |
| Header v2 boot.img with `--dtb` (FP5/SHIFTphone 8 style) | no | Rejected as primary. Every pmaports QCM6490 device (pmaports@817ed870) uses header v2 *because their ABL expects v2*. berlna's ABL expects v3, and how it reacts to a v2 image is unknown |
| Appended DTB (`Image.gz-dtb`) | no | Rejected: Qualcomm ABL ignores appended DTBs for header ≥ v2 (unverified for Motorola MBM-3.0, so not relied on) |
| Flash `vendor_boot` (any slot) | **yes** | **Forbidden.** Not proposed as a workaround |

How the chainload delivers our DTB, and why nothing persistent changes: `bootloader/README.md`.

## P2: ABL DTB/DTBO selection

With the chainload, ABL selects and overlays its **stock** DTB/DTBO from the
untouched stock partitions, exactly as for Android. U-Boot uses only that DTB's
`/memory` and `/chosen` initrd range. Our mainline DTB never passes through ABL,
so msm-id/board-id matching and DTBO application no longer matter for booting.

## P3: `fastboot boot` is not risk-free

A RAM-booted kernel has full hardware privileges. What Phase 3 changed:
- **Regulators:** still exactly 3 rails, pinned to downstream boot voltages.
- **Storage:** UFS disabled in the DT and not built, in both Linux and U-Boot. U-Boot also has no MMC, SCSI, NVMe, USB storage or SPI flash support.
- **Firmware memory:** all 26 fixed downstream carveouts are covered by enabled `/reserved-memory`, checked automatically (`tests/check-reserved-memory.py`). U-Boot uses the same DT for its allocator.
- **Persistent hardware state:** QFPROM eFuse node disabled and its driver not built. The PMIC SDAM reboot-mode writer is disabled (DT and driver). `RTC_SYSTOHC` is off and `PSTORE_BLK` is off. The initramfs never writes storage and mounts pstore read-only.
- **Remaining risk:** the sc7280-derived drivers are still unproven on SM7325 under Motorola's TZ/hypervisor: RPMh, interconnect QoS, LLCC, PMIC temp-alarm, cpufreq-hw. Their effects are volatile, but a NoC error or secure fault would hang or reset the phone. See `docs/stage1-audit.md`.

## P4: Recovery readiness (blocking)

- The exact build XT2141-2 RETUS `T1RM33.1-110-17-8-2` is **still not obtained.**
  Phase 4.5 re-checked the official surface: Motorola Software Fix/Rescue and the
  Software Upgrade/Repair Assistant are Windows tools that operate on a connected
  phone, and the Motorola support pages returned HTTP 403 to the host fetcher.
  Verizon's public update page does list the exact installed version
  `T1RM33.1-110-17-8-2` (System Update 16, release 2024-07-01) but offers only an
  on-device OTA and the repair assistant, not a downloadable full image. No
  official direct-download URL was verified. [Verizon update page](https://www.verizon.com/support/motorola-edge-5g-uw-update/)
- Third-party listings for this version exist (for example addrom and a lolinet
  mirror). They are not OEM provenance and were not downloaded or executed.
  The earlier owner-supplied `T1RMS33.1-110-17-8` package came from such a
  mirror and does not match the phone's vbmeta digest.
- Phase 3.5 analysed the owner-supplied older build `T1RMS33.1-110-17-8` (third-party mirror).
  - Its signatures are valid, and model, region, CID 50 and security version 34 all match.
  - Its vbmeta digest and size (6656 vs 6720) **don't match** the phone.
  - Its bootloader is 41 days **older** than the phone's.
  - It is analysis firmware, not recovery firmware (`docs/firmware-analysis.md`).
- Phase 3.6 extracted the installed firmware read-only (`docs/firmware-analysis.md` § Installed firmware).
  - The slot-A vbmeta chain matches the phone's digest, so vendor_boot_a, dtbo_a and the bootloader chain are verified exact backups.
  - **The stock slot-A `boot` is missing.** `boot_a` is Magisk-patched from slot B's older boot, and Magisk kept no backup.
  - Full inventory of what is still missing: `docs/recovery-plan.md` §8.
- No Motorola-verified berlna blankflash is available. A third-party `blankflash`
  directory exists on a mirror, but its programmer, authorization and model
  suitability are unverified. Treat a hard brick as unrecoverable.

## P5: Display handoff

The simple-framebuffer at `0xe1000000` stays **disabled** in the base DTB and
the production payload. Phase 5H enables it only in the diagnostic payload:
the U-Boot six-band beacons (boots 3 and 4) rendered as level, equal
horizontal bands, which verifies on hardware the address, the 2460-row height
and the 4320-byte stride. The red/blue order is still unverified (it only
swaps colours; the panic marker uses magenta, which is the same either way).
Phase 3.5 verified from firmware:
- The **address**: XBL `uefiplat.cfg` "Display Reserved" 0xE1000000+0x2400000 equals stock `splash_region` + `dfps_data`.
- The **resolution**: 1080×2460, from both the stock panel node `mipi_mot_vid_tianma_1080p_dsc_678` and XBL's panel table.

Still unknown:
- The UEFI GOP **pixel format and stride**, which no DT or string table states.
- Whether the panel stays lit after a U-Boot handover.
- ~~ABL rewrites `splash_region`, so the runtime address could differ~~. Phase 3.6 read ABL's live FDT: it is `0xE1000000+0x2300000` after the rewrite, identical to the static value.

U-Boot's `abl_fit` now prints ABL's live `splash_region` (read-only), so a first
hardware run yields that fact. Feedback channels meanwhile:
- USB ACM (`ttyGS0`, enumerates as 1d6b:0104 "berlna stage-1 diagnostics").
- The `USB-OK` / `KERNEL-OK` markers in pstore (RAM).
- On failure, the U-Boot ACM console.

## P6: Motorola ABL and a U-Boot "kernel" (new)

The chainload depends on ABL behaviour that can only be observed on the phone:
1. `fastboot boot` is accepted at all on MBM-3.0-…-240529 with an unlocked bootloader.
2. ABL starts the U-Boot image: it has an arm64 Image header and is uncompressed, 0.9 MiB.
   - Phase 3.5 made the header match the stock kernel's: `text_offset` 0x80000 (was 0xffffffff80000000 from upstream defaults; patch 0003) and flags 0xa.
   - `image_size` 0x227b60 is honest and covers the appended DTB.
   - Whether ABL uses `text_offset` is still unknown, but the value is now the one this ABL boots every day.
3. ABL's FDT has a sane `/memory` and `/chosen/linux,initrd-start/-end`. U-Boot upstream warns that some ABLs give bogus memory entries.
4. ABL concatenates the stock vendor ramdisk and our ramdisk into one range. If it doesn't, `abl_fit` finds nothing and the boot fails closed.

Static evidence from the stock ABL (`docs/firmware-analysis.md`):
- `fastboot boot` is refused only on locked devices.
- Header v3 reads vendor_boot from flash and combines it with the boot image.
- Uncompressed Images are supported, with a space check.
- Load failures fall back to fastboot.

Phase 3.6 answered items 3 and 4 for the Android boot path, from ABL's live FDT (`/sys/firmware/fdt`):
- `/memory` is sane: 3 banks, 7.90 GiB, unsorted. U-Boot's snapdragon `board.c` sorts banks and allows up to 24.
- The initrd range uses 64-bit cells and is exactly vendor ramdisk + boot ramdisk bytes, so concatenation is proven.
- The FDT has dtc-invalid `/chosen` property names. U-Boot reads it via libfdt only, and a QEMU case (`ablfdt`) covers this.

Phase 4.5 narrowed the ordering risk but did not run hardware:
- `scripts/firmware/memory_contract.py` models every bank, carveout, ABL region,
  LMB allocation and `booti` placement. The captured layout returns `GUARDED`,
  with the ABL FDT address as the single offline unknown.
- Patch 0004 makes malformed/overlapping/overflowing `/memory` maps fatal,
  makes failed ABL reservations fatal, removes stale load addresses, and refuses
  a relocation window that is not inside one bank or overlaps the ABL FDT or
  initrd. Full reasoning: `docs/abl-memory-contract.md`.
- ABL acceptance of the image, its actual load address for U-Boot/the FDT, and
  the `fastboot boot` path still require hardware. The guards fail closed if
  those facts differ from the model.

`fastboot boot` might follow a different ABL path than a normal boot. Items 1 and 2 still need hardware.

If 2 or 3 fails, U-Boot panics, and `PANIC_HANG` is off, so the phone resets. Or it
hangs (see P7). It never touches storage either way.

## P7: Hangs (new)

`kodiak.dtsi` marks the APSS watchdog `status = "reserved"` (firmware-owned).
Neither U-Boot nor Linux drives it. Whether firmware resets a hung phone is unknown.
Recovery from a hang is a forced reset: hold Power (or Power + Volume Down) for
about 10–15 s. That boots the untouched stock slot. The exact key timing for this unit hasn't been tested.
