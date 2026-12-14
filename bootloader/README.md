# bootloader/: RAM-only U-Boot chainload for berlna

**Status: built and validated on the host (structural and QEMU emulation). Never run
on a phone. Not approved for `fastboot boot`.** See `AGENTS.md` for the approval rules.

## Problem this solves

berlna uses Android boot header v3. Motorola ABL takes the DTB from the
**vendor_boot partition**, and `fastboot boot` only uploads a boot image. A
mainline kernel sent that way would start with the stock downstream DTB, and
writing vendor_boot is forbidden (docs/boot-blockers.md, P1).

## Design

```
fastboot boot (RAM only)
   └─ boot.img v3
        ├─ kernel slot : u-boot-berlna.bin  (U-Boot + embedded control DTB = our validated berlna DTB)
        └─ ramdisk slot: payload.itb       (FIT: Image.gz + berlna DTB w/ bootargs + initramfs, SHA-256 each)

ABL loads: stock vendor ramdisk ++ our ramdisk → one initrd range in RAM
           stock DTB (from vendor_boot) → passed to U-Boot in x0 (memory map + initrd range only)

U-Boot:  abl_fit  → scan ABL's initrd range for the FIT whose root description is
                    "denial-berlna chainload payload v1", validate, copy to an LMB buffer
         iminfo   → verify all SHA-256 hashes
         imxtract → kernel / fdt / ramdisk to LMB-allocated addresses
         booti    → Linux with OUR DTB (/memory filled from ABL's map, cmdline from payload DTB)
```

Nothing is written to storage at any stage. Rebooting the phone returns it to the
stock boot flow, because no partition, slot or environment store was changed.

| Piece | File |
|---|---|
| Upstream U-Boot | `v2026.10` @ `5508406582f6f7120dce0c4b3059819a41788db2` (`scripts/sources.lock`) |
| Config fragment on `qcom_defconfig` | `configs/berlna.config` |
| Compiled-in environment | `configs/denial-berlna.env` |
| `abl_fit` command | `patches/0001-cmd-add-abl_fit-to-find-a-FIT-payload-in-ABL-ramdisk.patch` |
| Reserve ABL ramdisk + FDT in LMB | `patches/0002-mach-snapdragon-reserve-ABL-ramdisk-and-FDT-in-LMB.patch` |
| Fail closed on malformed memory maps, failed reservations and a relocation window that overlaps ABL's FDT/ramdisk | `patches/0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch` |
| Load-address allocation (`lmb_alloc_mem()` == 0 is success; Phase 5G fix), shared with the QEMU harness | `include/berlna_lmb.h` (used by patch 0004 and `patches/emulation/0002-*`) |
| Make the Image header `text_offset` base settable (used to match the stock kernel's 0x80000) | `patches/0003-arm-make-LNX_KRNL_IMG_TEXT_OFFSET_BASE-settable.patch` |
| Phase 5E diagnostic beacon variant (config-gated) | `patches/0005-mach-snapdragon-add-diagnostic-beacon.patch`, `configs/berlna-diag.config`, `configs/denial-berlna-diag.env` |
| Phase 5F granular state/fatal beacons (diagnostic-only patch) | `patches/diag/0006-berlna-diag-granular-state-beacons.patch`, `include/berlna_diag.h`; applied only for the `berlna-diag` target and reverted before QEMU/production |
| Emulation-only harness | `patches/emulation/`, `configs/qemu-chainload-test.config` (never in the berlna image) |
| Build | `scripts/build-bootloader.sh` |
| Package | `scripts/package-chainload.sh` (`--i-understand-this-is-unsafe-diag-5g`; the Phase 5E/5F paths are refused, and an image is replaced only if identical or preserved) |
| Validate | `scripts/validate-chainload.sh`, `tests/qemu-chainload.sh`, `tests/check-lmb-calls.py` (compiled LMB result handling) |
| Host memory contract | `scripts/firmware/memory_contract.py`, `docs/abl-memory-contract.md` |

### Why U-Boot uses its own copy of our DTB

`arch/arm/mach-snapdragon/board.c` prefers a DT embedded in the U-Boot image
over ABL's ("for supporting quirky devices where it's easier to leave the
downstream DT in place to improve ABL compatibility"). From ABL's DT it takes only
the `/memory` banks, because our DT's `memory@80000000` has size 0, and the initrd range.
Embedding the same DTB we boot Linux with means:

- U-Boot's allocator (LMB) reserves exactly the `/reserved-memory` that Linux
  reserves. `tests/check-reserved-memory.py` checks this list against all 26 fixed
  carveouts of the stock firmware.
- U-Boot never binds a driver to downstream nodes it doesn't understand.

## Safety properties (enforced by `scripts/validate-chainload.sh`)

| Property | How |
|---|---|
| No storage access | MMC, UFS, SCSI, NVMe, USB storage, SPI flash and MTD are not built. |
| Environment is never saved | `ENV_IS_NOWHERE` is set, and `saveenv`/`eraseenv` are not built. |
| No install, flash or update paths | EFI loader, EFI capsule updates, DFU, fastboot, UMS and GPT writes are not built. |
| No commands that write hardware | No `mw`/`cp`/`go`/`gzwrite`, I2C, GPIO, regulator, pinmux, clock or watchdog commands. |
| U-Boot does not drive the watchdog, display or network | WDT, VIDEO and NET are not built. |
| Fail-closed boot | Any failure (payload missing, wrong description, bad hash, extract error) stops before anything executes. |
| Failure path | U-Boot starts a USB ACM console. If it is idle for 300 s it resets (`RESET_TO_RETRY`), back to ABL and the stock boot. A U-Boot panic also resets (`PANIC_HANG` off). |
| No autoboot interruption | `BOOTDELAY=-2`. Nothing on the phone can drop U-Boot into a console by accident. |

The full built command list is checked against an allowlist:
`abl_fit bdinfo boot bootd booti bootm coninfo cyclic dm echo editenv env exit
false fdt help iminfo imxtract itest log meminfo panic poweroff printenv reset rng
run setenv setexpr showvar sleep source test true version`.

## Image header (Phase 3.5)

The stock berlna kernel (`boot.img` of `T1RMS33.1-110-17-8`) has an arm64
Image header with `text_offset` 0x80000 and flags 0xa. U-Boot's upstream
snapdragon defaults (`TEXT_BASE` 0, `LNX_KRNL_IMG_TEXT_OFFSET_BASE`
0x80000000) produce `text_offset` 0xffffffff80000000. The fragment sets the
base to 0xfffffffffff80000, so the header carries 0x80000, the only value
known to boot through this ABL. U-Boot is position independent, so a loader
that ignores `text_offset` sees no difference. `scripts/validate-chainload.sh`
asserts the value and checks that `image_size` covers the whole file.

`abl_fit` also prints, read-only, the `/reserved-memory/splash_region` that
ABL reports. ABL rewrites that node from its UEFI memory map, so the first
hardware run records the real splash buffer address.

## Memory placement

- **U-Boot:** ABL loads it at its normal kernel address. It is
  position-independent and relocates itself to the top of ABL's highest RAM bank.
- **ABL's ramdisk and FDT:** reserved in LMB before any allocation (patch 0002).
  `abl_fit` reserves the ramdisk range again, so the copy can never overlap
  its source.
- **FIT copy and kernel/ramdisk/fdt buffers:** taken from LMB at runtime (2 MiB
  aligned). LMB excludes `/reserved-memory`, U-Boot itself and the ABL regions
  above. No fixed addresses are used.
- **Linux:** gets ABL's memory map in `/memory` (fixed up by U-Boot) and the same
  `/reserved-memory`.

## What has been validated, and what has not

| Category | Result |
|---|---|
| Structural (host) | Config policy, command allowlist, compiled env, arm64 Image header (`text_offset` == stock 0x80000, `image_size` covers file), embedded DTB == kernel DTB, reserved-memory coverage, boot image v3 round trip, FIT contents == validated artifacts. All pass. |
| Emulation (QEMU virt) | The same `abl_fit` and `berlna_boot` logic runs with an unaligned FIT behind a 3 MB fake vendor ramdisk. It locates the FIT, verifies hashes, extracts, `booti`s, and the payload kernel reaches userspace. Wrong-description and corrupted-hash payloads fail closed. |
| **Hardware** | **UNTESTED.** Unknowns:<br>• Whether Motorola ABL accepts a non-Linux kernel in `fastboot boot` (static ABL analysis: refused only when locked).<br>• Whether ABL uses `text_offset` (now equal to the stock kernel's).<br>• Where ABL places kernel, ramdisk and FDT.<br>• Whether ABL's `/memory` is sane (U-Boot's docs warn that some ABLs give bogus entries).<br>• Whether ABL's FDT carries `linux,initrd-start/end`.<br>• Whether the snapdragon board code, RPMh, the clock driver and the USB PHY work on SM7325 under Motorola firmware.<br>• What happens on a hang (the APSS watchdog is firmware-owned). |

The emulation harness differs from the phone in its board glue. qemu-arm has
no LMB reservation from ABL and uses fixed load addresses. Patch 0002 is
therefore exercised only by compilation and review, not by a run.
