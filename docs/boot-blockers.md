# Boot blockers

Status (Phase 3): **no device operation is authorized.** The chainload images are
UNSAFE / UNREVIEWED and were built for host-side inspection only.

| ID | Blocker | Phase 3 status |
|---|---|---|
| P1 | DTB can't be delivered without writing `vendor_boot` | **Addressed by design, unproven on hardware:** RAM-only U-Boot chainload (`bootloader/`) |
| P2 | ABL DTB/DTBO selection | **Avoided** by the chainload; still unknown for any vendor_boot route |
| P3 | `fastboot boot` is not risk-free | Open. Stage-1 kernel and DT audited and narrowed (see `docs/stage1-audit.md`) |
| P4 | Recovery readiness | **Open, blocking.** Official stock firmware not obtained (`docs/firmware-analysis.md`) |
| P5 | Display handoff unverified | **Resolved conservatively:** framebuffer disabled; USB ACM is the interface |
| P6 | Motorola ABL behaviour with a U-Boot "kernel" | **New, open:** only answerable on hardware |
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

- Official firmware for XT2141-2 RETUS `T1RM33.1-110-17-8-2` is **not obtained.** The only official channel is Motorola Software Fix (RSA), which needs the owner's account and a Windows host. The lolinet mirror has removed berlna under its 5-year retention policy. A third-party copy can be verified against the phone's own `ro.boot.vbmeta.digest` (method in `docs/firmware-analysis.md`), but none has been downloaded.
- No berlna blankflash is available. Treat a hard brick as unrecoverable.

## P5: Display handoff

The simple-framebuffer at `0xe1000000` is **disabled.** Its format and stride were
assumed from dubai, and the stock DTB that would confirm berlna's splash config
isn't available. With no display, you can't see anything on screen. The feedback channels are:
USB ACM (`ttyGS0`, enumerates as 1d6b:0104 "berlna stage-1 diagnostics"), the
`USB-OK` / `KERNEL-OK` markers in pstore (RAM), and, on failure, the U-Boot ACM
console.

## P6: Motorola ABL and a U-Boot "kernel" (new)

The chainload depends on ABL behaviour that can only be observed on the phone:
1. `fastboot boot` is accepted at all on MBM-3.0-…-240529 with an unlocked bootloader.
2. ABL starts the U-Boot image: it has an arm64 Image header and is uncompressed, 0.9 MiB. Its header `text_offset` is 0xffffffff80000000 and `image_size` 0x227b60, the values upstream `qcom_defconfig` produces (`TEXT_BASE` 0 minus `LNX_KRNL_IMG_TEXT_OFFSET_BASE` 0x80000000); flags bit 3 is set (place anywhere). How Motorola ABL uses `text_offset` is unknown.
3. ABL's FDT has a sane `/memory` and `/chosen/linux,initrd-start/-end`. U-Boot upstream warns that some ABLs give bogus memory entries.
4. ABL concatenates the stock vendor ramdisk and our ramdisk into one range. If it doesn't, `abl_fit` finds nothing and the boot fails closed.

If 2 or 3 fails, U-Boot panics, and `PANIC_HANG` is off, so the phone resets. Or it
hangs (see P7). It never touches storage either way.

## P7: Hangs (new)

`kodiak.dtsi` marks the APSS watchdog `status = "reserved"` (firmware-owned).
Neither U-Boot nor Linux drives it. Whether firmware resets a hung phone is unknown.
Recovery from a hang is a forced reset: hold Power (or Power + Volume Down) for
about 10–15 s. That boots the untouched stock slot. The exact key timing for this unit hasn't been tested.
