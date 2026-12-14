# ABL memory placement contract (Phase 4.5, host-only)

**Status: host verification only. Hardware remains UNTESTED and recovery remains
NO-GO.** This document defines what a RAM-only chainload must satisfy before any
`fastboot boot` trial, and what the new host verifier and U-Boot guards actually
prove. It grants no authorization.

## Why a contract

The chainload puts three independently built objects into memory that the
previous bootloader (Qualcomm ABL) already populated:

1. ABL's live devicetree, passed in `x0` (memory map and initrd range);
2. ABL's initrd range, which is the stock vendor ramdisk concatenated with our
   ramdisk containing the FIT payload;
3. our U-Boot image, loaded by ABL as if it were a Linux arm64 `Image`.

U-Boot then relocates itself, allocates `kernel_addr_r`/`ramdisk_addr_r`/
`fdt_addr_r` from LMB, extracts the FIT, and calls `booti`. A single wrong range
can silently overwrite the payload or the FDT before either is used. The
contract makes every range and every transition explicit and fails closed when
the evidence is incomplete.

## Inputs and evidence

| Input | Source | Label |
|---|---|---|
| ABL `/memory`, `/chosen`, `/reserved-memory` | Live FDT captured read-only in Phase 3.6 (`../denial-berlna-out/device-backup/images/live-abl-fdt.dtb`, private) | **Verified** for the captured Android boot |
| U-Boot relocation, LMB and `booti` behaviour | Pinned U-Boot `v2026.10`, commit `5508406582f6f7120dce0c4b3059819a41788db2`; `arch/arm/mach-snapdragon/board.c`, `lib/lmb.c`, `common/board_f.c`, `arch/arm/lib/image.c` | **Verified** by source reading |
| Kernel/initramfs/DTB/FIT sizes | Host build artifacts for the reviewed commit | **Verified** for those artifacts |
| ABL's load address for U-Boot and its FDT | Not recorded; `fastboot boot` protocol does not expose it | **Inaccessible** offline |
| ABL acceptance of a U-Boot `Image` | Static analysis and header parity only | **Assumption / open (P6)** |
| Watchdog and reset behaviour | Firmware-owned; no APSS watchdog driver | **Inaccessible (P7)** |

The live FDT is private because it contains serial numbers and MAC addresses; it
is never copied into this repository or the reports.

## Captured layout

From the live ABL FDT (banks are stored unsorted; U-Boot sorts them):

| Bank | Base | Size |
|---|---:|---:|
| 0 | `0x80000000` | `0x39700000` (919 MiB) |
| 1 | `0xC0000000` | `0xC0000000` (3 GiB) |
| 2 | `0x180000000` | `0x100000000` (4 GiB) |

- `gd->ram_base = 0x80000000`, `gd->ram_size = 0x200000000` (8 GiB), because
  upstream Snapdragon code spans the `0x4900000` hole between bank 0 and bank 1.
- ABL initrd: `0xaf2a9000..0xafffef56` (inside bank 0, outside all carveouts).
- ABL splash: `0xe1000000+0x2300000` (inside bank 1).
- 26 fixed `/reserved-memory` regions, all inside a bank.

U-Boot relocates below `ram_top = 0x280000000`. With
`CONFIG_SYS_MALLOC_LEN=0x10000000`, `CONFIG_STACK_SIZE=0x1000000`, the U-Boot
`image_size` and 8 MiB of slack, the model places the window at
`0x26e5d84a0+0x11a27b60`, the payload buffers at `0x258800000`-`0x266400000`,
and the relocated DTB handed to Linux at `0xb96dd000` (top of bank 0, below the
ABL initrd). These are **model** addresses, not observed ones; the runtime
guard below is what protects hardware.

## Header parity with the retained stock image

The only unmodified stock `boot` retained is slot B, captured read-only in
Phase 3.6 (`../denial-berlna-out/device-backup/images/boot_b.img`, private).
Slot A is Magisk-patched, so it is not a clean reference.

| Field | Stock slot-B `boot` | Our chainload `boot` |
|---|---|---|
| magic / header version | `ANDROID!`, 3 | `ANDROID!`, 3 |
| page size / header size | 4096 / 1580 | 4096 / 1580 |
| kernel `Image` `text_offset` | `0x80000` | `0x80000` |
| kernel `Image` `flags` | `0xa` | `0xa` |
| kernel `Image` magic | `0x644d5241` | `0x644d5241` |
| cmdline | empty (bootargs live in the DT) | empty |

**Verified** by reading the captured header and both Image headers. This is
parity of the fields ABL could plausibly inspect; it is **not** evidence that
ABL accepts the image, which stays open as P6.

## Contract rules

The verifier (`scripts/firmware/memory_contract.py`) rejects a layout when any
of these is false:

1. Every bank is page-aligned, non-empty, non-overflowing and non-overlapping;
   at most `CONFIG_NR_DRAM_BANKS` (24) banks are present.
2. Every fixed carveout lies wholly inside one bank; enabled carveouts do not
   overlap. Sub-page carveouts (for example the 2 KiB Moto annotate region) are
   allowed because firmware really reports them.
3. The ABL initrd and splash ranges lie inside a bank and do not overlap another
   carved-out range or each other.
4. The modeled U-Boot relocation window lies inside one bank and avoids the ABL
   FDT, the initrd and every carveout.
5. LMB's top-down allocations for `loadaddr`/`kernel_addr_r` (one 128 MiB
   block, because `board_late_init()` publishes the same address for both while
   fastboot is disabled), `ramdisk_addr_r`, `kernel_comp_addr_r`, `scriptaddr`,
   `pxefile_addr_r`, `fdt_addr_r` and the FIT copy all succeed, stay inside a
   bank and avoid reservations.
6. The kernel, DTB, initramfs and FIT fit their allocated buffers. The
   uncompressed kernel `image_size` stays under `CONFIG_SYS_XIMG_LEN` (the
   `imxtract` gunzip limit), and `booti`'s `text_offset`/flags placement cannot
   move the kernel outside `kernel_addr_r` or over a live buffer.
7. The DTB handed to Linux is not the extracted copy: `boot_prep_linux()` calls
   `boot_relocate_fdt()`, which pads the blob by `CONFIG_SYS_FDT_PAD` and moves
   it to the highest free block below `bootm_low + bootm_mapsize`. That final
   region must stay in a bank and avoid every carveout, ABL's region and the
   U-Boot relocation window.
7. The U-Boot control DTB has an empty `/memory` (so the ABL map wins) and
   reserves every ABL carveout; the payload DTB reserves them too and its
   `/memory` is empty or exactly matches the ABL map.
8. The FIT is structurally complete, every image has a matching SHA-256, and
   inline data extents stay inside the blob.
9. Inputs are regular files: symlinks, device nodes, FIFOs, empty files and
   oversized files are refused, so the verifier cannot accidentally touch
   persistent storage or a live device node.

Status semantics:

- `PASS` — statically proven for the supplied inputs.
- `GUARDED` — one fact is unknowable offline (currently the ABL FDT address),
  but a reviewed runtime check covers it; exit 0 with the label.
- `UNVERIFIED` — no proof and no guard; exit 2.
- `FAIL` — a concrete violation; exit 1.

## Runtime guards added to U-Boot (patch 0004)

Static modeling is not enough for facts that only exist on the phone. Patch
`0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch` adds:

- **Strict `/memory` parsing.** Rejects malformed `reg`, zero-size banks,
  address overflow, overlapping banks and more than `CONFIG_NR_DRAM_BANKS`
  instead of truncating the map. A failed parse leaves no stale banks for a
  fallback parse.
- **Fail-closed reservations.** Failure to reserve the ABL FDT or initrd is now
  fatal. The old code logged and continued, which could let a later copy
  overwrite the payload.
- **Firmware carveouts are already reserved before allocation.** `initr_lmb()`
  runs before `board_late_init()` and calls `boot_fdt_add_mem_rsv_regions()` on
  `gd->fdt_blob`, which reserves every enabled `/reserved-memory` child with
  `LMB_NOOVERWRITE` (or `LMB_NOMAP`). Because our control DTB is valid,
  `board_fdt_blob_setup()` keeps the built-in FDT, so the runtime reserves the
  carveouts from **our** DTB. The contract independently verifies that our DTB
  covers every carveout ABL reports for the captured map, which is what makes
  the model's "free memory excludes carveouts" assumption true at runtime.
  This was mis-analysed in the first draft of patch 0004; see
  `reports/phase-4.5-progress.md` for the correction and the rejected
  runtime re-reservation.
- **No stale load addresses.** Every LMB allocation and `env_set_hex` result in
  `board_late_init()` is checked; a failure returns before an unallocated
  address can be published. The FDT fallback copy now uses the `fdt_addr_r`
  buffer explicitly instead of whatever `addr` held last.
- **Pre-relocation overlap guard.** `board_check_relocation()` runs after every
  `board_f` reservation and before relocation. It rejects a relocation window
  (`[gd->start_addr_sp, gd->ram_top)`) that is not wholly inside one DRAM bank
  or that overlaps ABL's FDT or initrd. The weak default keeps other boards
  unchanged; it only acts when U-Boot was chainloaded from Android ABL.
  Failure goes through `INITCALL`, which prints the failing function and calls
  `hang()`; U-Boot never continues to relocate. That means a failure leaves the
  phone spinning until a forced reset, which is the behavior P7 assumes.

These guards turn the one offline unknown (the ABL FDT address) into a
`GUARDED` result, and make the runtime allocator as conservative as the model. They do not prove ABL will accept the image, that the phone's
watchdog recovers a hang, or that the USB transport enumerates.

## Running the verifier

```sh
source scripts/lib.sh
python3 -I -B scripts/firmware/memory_contract.py \
  --abl-fdt ../denial-berlna-out/device-backup/images/live-abl-fdt.dtb \
  --control-dtb ../denial-berlna-out/chainload-validate/u-boot-berlna-control.dtb \
  --payload-dtb ../denial-berlna-out/UNSAFE-chainload/sm7325-motorola-berlna-payload.dtb \
  --uboot ../denial-berlna-out/artifacts/u-boot-berlna.bin \
  --kernel ../denial-berlna-out/artifacts/Image \
  --fit ../denial-berlna-out/UNSAFE-chainload/payload.itb \
  --initramfs ../denial-berlna-out/artifacts/initramfs-berlna-stage1.cpio.gz \
  --uboot-config ../denial-berlna-out/artifacts/config-u-boot-berlna \
  --runtime-reloc-guard
```

The command above returns `GUARDED` on the captured layout. Supplying
`--abl-fdt-address` turns the unknown into a static check; an address inside the
modeled window returns `FAIL`.

The regression suite is `tests/test-memory-contract.py` (26 tests: parser,
banks, carveouts, LMB allocation, `loadaddr`/`kernel_addr_r` aliasing, kernel
placement, DTB relocation, FIT hashes/extents, input safety, and an integration
run against built artifacts with a synthetic ABL map derived from the reviewed
carveout table). `scripts/validate-chainload.sh` runs
it with `OUT_DIR` after packaging.

## Firmware-version dependence (Phase 4.6)

The captured map describes the ABL that shipped with the installed build
(`MBM-3.0-berlna_global-f3f80e80a08-240529`). The official
`T1RMS33.1-110-17-12` package carries a **different ABL**
(`daf8cbfd1-240717`), so after any update:

1. `/sys/firmware/fdt` must be captured again (read-only) and the contract
   re-run against the new map;
2. the relocation guard and reservations must be re-reviewed against the new
   loader's behaviour;
3. P6 (ABL acceptance) and P7 (watchdog/reset) revert to fully open.

The vendor_boot DTB itself is byte-identical between the installed build and
the 17-12 package, so the carveouts and splash reservation did not change.
Only the loader did.

## What is still not proven

- **ABL load address for the U-Boot image and its FDT.** Guarded at runtime,
  not known offline.
- **An ABL FDT or initrd that already sits inside a reserved region.** LMB
  returns `-EEXIST` when the range overlaps a `NOOVERWRITE`/`NOMAP` region, and
  `qcom_reserve_prevbl_regions()` treats that as fatal. On the captured map
  neither region overlaps a carveout, but the FDT address is unknown, so this
  edge cannot be evaluated offline. It is fail-closed: U-Boot would hang before
  boot and need a forced reset rather than continue with a partially protected
  range. The alternative (ignoring `-EEXIST`) was rejected because a partial
  overlap would leave part of the payload unprotected.
- **ABL acceptance.** Header parity (`text_offset=0x80000`, flags `0xa`) is
  necessary, not sufficient. P6 remains open.
- **Watchdog/reset and USB timing.** P7 remains open; recovery must assume a
  forced reset.
- **Other ABL maps.** The contract is fail-closed, but only the captured map has
  been verified. A different map (for example after a firmware update) must be
  re-captured and re-run before a hardware trial.
- **Kernel execution on berlna.** Out of scope here; see the first-boot gate.
