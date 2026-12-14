# Phase 4.5 progress

Scope: host-only ABL memory placement verification and recovery preparation.
**No device operation is authorized.** Nothing here was run on a phone.

Baseline commit: `4941596bdf459527afda7cc44c15d7d48c73a146`
([Phase 4 CI](https://github.com/CJNG20u/denial-berlna/actions/runs/49200931090)).

## Checkpoint 1 — memory placement contract

**Added `scripts/firmware/memory_contract.py`** (a fail-closed offline verifier).

- A defensive pure-Python FDT reader: bounds-checked header/struct/strings
  blocks, no `libfdt`, no `dtc` dependency at run time, depth-capped recursion.
- Verifies `/memory` banks (page alignment, non-empty, no 64-bit overflow, no
  overlap, at most `CONFIG_NR_DRAM_BANKS` = 24), the 26 fixed firmware
  carveouts, the ABL initrd and splash ranges, and the U-Boot relocation window.
- Reproduces U-Boot's LMB sequence from `board_late_init()` and `abl_fit`
  (128 MiB `loadaddr`/`kernel_addr_r`, 128 MiB ramdisk, 64 MiB
  `kernel_comp_addr_r`, 4 MiB script, 4 MiB pxe, 2 MiB `fdt_addr_r`, the FIT
  copy) with top-down 2 MiB alignment, then checks the arm64 `Image` header
  placement that `booti_setup()` and `memmove()` perform.
- Checks the FIT structure, SHA-256 nodes, inline data extents, the
  `CONFIG_SYS_XIMG_LEN` gunzip limit, and the control/payload DTB `/memory`
  contracts.
- Refuses symlinks, FIFOs, device nodes, empty files and oversized inputs, so
  the verifier cannot accidentally read a live device node or follow a link out
  of the evidence tree.
- Status is `PASS` (statically proven), `GUARDED` (one offline unknown covered
  by a reviewed runtime check, exit 0), `UNVERIFIED` (exit 2) or `FAIL` (exit 1).

**Result on the captured layout:** `GUARDED`. The single offline unknown is
ABL's load address for the U-Boot image and the FDT it passes in `x0`; the
`fastboot boot` protocol does not expose it. Modeled window
`0x26e5d84a0+0x11a27b60`, allocations `0x258800000`–`0x266400000`, both far from
ABL initrd `0xaf2a9000` and splash `0xe1000000`. The model is not an observed
address; see the runtime guard below.

**Corrections the model forced on earlier reasoning** (**Verified** by source
reading of the pinned tree, except the relocation one which the QEMU log also
shows):

- `board_late_init()` publishes `loadaddr` and `kernel_addr_r` as the *same*
  address (the `CONFIG_FASTBOOT` override branch reuses `addr`, and fastboot is
  off). The first draft of the model allocated two 128 MiB blocks and
  overestimated free memory.
- `imxtract kernel-1` gunzips to `kernel_comp_addr_r` with
  `CONFIG_SYS_XIMG_LEN` as the output limit, so the uncompressed
  `image_size`, not the compressed FIT data, is what must fit.
- The DTB handed to Linux is not the `fdt_addr_r` copy. `boot_prep_linux()`
  calls `boot_relocate_fdt()`, which pads the blob by `CONFIG_SYS_FDT_PAD`
  and moves it to the highest free block below `bootm_low + bootm_mapsize`.
  The QEMU log confirms the second copy (`Loading Device Tree to 0xbd488000`
  after extracting to `0x5c000000`). On the captured map the model puts it at
  `0xb96dd000`, at the top of bank 0 and below the ABL initrd. The contract
  now checks that final region, not just the extraction buffer.
- A model bug of its own: `Allocation.region` used `final_size or 0`, so every
  allocated region had size 0 and the containment checks were vacuous. Sizes
  are now carried through, which is what makes the DTB-relocation and overlap
  assertions meaningful.

**Added `tests/test-memory-contract.py`** — 26 tests: malformed FDT,
unsorted banks, overlapping/zero/overflowing/misaligned banks, more than 24
banks, sub-page carveouts, missing initrd endpoints, coverage gaps, insufficient
contiguous memory, `kernel_addr_r` aliasing, kernel escaping its buffer,
relocation overlap with the initrd, reservation overlap with the initrd, FIT
hash corruption, truncation and out-of-blob extents, DTB relocation, arm64
header rejection, symlink/FIFO//dev/null refusal, and an artifact integration class that builds a
synthetic ABL FDT from the reviewed carveout table and runs the CLI against the
real built images (`OUT_DIR`).

## Checkpoint 2 — bootloader fail-closed hardening

**Added `bootloader/patches/0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch`**
(241 added / 69 removed), applied after 0001–0003.

Failure path (**Verified**): the new hook runs through `INITCALL`, whose failure
branch prints the function and calls `hang()`, so U-Boot never relocates with a
bad window. A hung phone needs a forced reset; that is the P7 assumption, not a
recovery guarantee.

Confirmed defects it fixes:

1. `qcom_parse_memory()` truncated more than 24 banks, and accepted zero-size,
   overflowing and overlapping `reg` entries. A map that does not match the
   hardware was silently used for relocation and handed to Linux.
2. `qcom_reserve_prevbl_regions()` logged a failed LMB reservation and
   continued, so the payload or FDT could be overwritten later.
3. `board_late_init()` could publish a stale `addr` after a failed allocation,
   and the FDT fallback copy used `addr` instead of the `fdt_addr_r` buffer.
4. Relocation happens in `board_init_f()`, **before** `board_late_init()`
   reserves the ABL regions, so an overlapping window was already corrupt by
   the time any reservation ran.
**Correction: carveouts were already reserved.** A draft of this patch claimed
LMB knew nothing about `/reserved-memory` and added a runtime reservation of
ABL's carveouts. That was wrong and was reverted. **Verified** by source
reading:

- `initr_lmb()` runs before `board_late_init()` and calls
  `boot_fdt_add_mem_rsv_regions(gd->fdt_blob)`, which reserves every enabled
  `/reserved-memory` child with `LMB_NOOVERWRITE`, or `LMB_NOMAP` when the node
  has `no-map`.
- Because our control DTB is valid, `board_fdt_blob_setup()` keeps the built-in
  FDT ("Using built in FDT", returns `-EEXIST`). The runtime therefore reserves
  **our** carveouts. The contract verifies our DTB covers every carveout ABL
  reports on the captured map, which is what makes the model's assumption true.
- `lmb_reserve_uboot_region()` also reserves the relocated U-Boot region with
  `LMB_NOOVERWRITE` before any board allocation, consistent with the model
  subtracting the relocation window.

The reverted draft was also dangerous: re-reserving a region that already has
`LMB_NOOVERWRITE`/`LMB_NOMAP` returns `-EEXIST` from `lmb_reserve()`
(`lmb_overlap_checks()` only tolerates an overlap of `LMB_NONE` regions), and
the draft mapped that to a fatal error, so it would have hung every chainload
on hardware. QEMU could not catch it because the QEMU board has no
`/reserved-memory` handling. Residual gap, left open: if ABL's live map ever
gains a region our control DTB does not list, nothing reserves it at runtime.

The patch rejects bad maps, makes reservations and every `env_set_hex` fatal,
captures `fdt_addr` separately, and adds a `board_check_relocation()` hook
(called after `reserve_stacks`, declared in `include/init.h`) that requires the
window `[gd->start_addr_sp, gd->ram_top)` to sit inside one DRAM bank and avoid
ABL's FDT and initrd. The weak default leaves other boards unchanged.

**Header parity (Verified).** The retained unmodified stock image is slot B
(`boot_b.img`, captured read-only); slot A is Magisk-patched. Stock and our
chainload image agree on magic, header version 3, page size 4096, header size
1580, an empty cmdline, and kernel `Image` `text_offset=0x80000`,
`flags=0xa`, magic `0x644d5241`. Parity is necessary, not sufficient: ABL
acceptance remains open as P6.

**Checked and refuted:** `abl_fit` re-reserves the ABL initrd range that patch
0002 already reserved. LMB merges overlapping `LMB_NONE` reservations
(`lmb_overlap_checks()` allows a same-flag overlap and `lmb_add_region_flags()`
coalesces it), so this is not an `-EEXIST` failure. The comment in `abl_fit` is
accurate and no change was made.

Verified: patches 0001–0004 apply cleanly to
`5508406582f6f7120dce0c4b3059819a41788db2`; `scripts/build-bootloader.sh` builds
both variants with **0 warnings**.

## Checkpoint 3 — recovery investigation

Re-checked the legitimate channels only. **No download, no execution.**

- **Verified:** Verizon's public update page lists the exact installed build
  `T1RM33.1-110-17-8-2` (System Update 16, 2024-07-01, May 2024 security
  patch). It offers an on-device OTA and the repair assistant, not a
  downloadable full image.
- **Inaccessible:** Motorola Software Fix / Rescue and the Software Upgrade /
  Repair Assistant are Windows tools that drive a *connected* phone. The
  Motorola support pages returned HTTP 403 to the host fetcher, so only
  search-indexed text was available. What they offer for this exact unit,
  channel and build — and whether an older build is retrievable — is unverified.
- **Listed, untrusted:** public third-party listings name this build (addrom)
  and a lolinet mirror carries a `berlna` tree with an `official` and a
  `blankflash` directory. Neither is a Motorola channel; hash, signing chain and
  model provenance are unverified, and the earlier owner-supplied
  `T1RMS33.1-110-17-8` package did not match the phone's vbmeta digest.
- **Unchanged blockers:** the exact stock slot-A `boot` and a complete trusted
  restore package are still missing; no Motorola-verified blankflash exists.

## Checkpoint 4 — test wiring

- `scripts/validate-chainload.sh` now runs the memory contract tests with
  `OUT_DIR` after packaging, as a `STRUCTURAL` gate. It passed alongside all 25
  QEMU chainload assertions.
- `.github/workflows/build.yml` runs `tests/test-memory-contract.py` in the same
  step as the other tool-independent regressions.
- `tests/phase4-regressions.py` gained four checks (9 tests total): every
  bootloader patch uses `a/`/`b/` headers that `git apply` accepts, patch 0004
  still contains its guards (`board_check_relocation`,
  `qcom_reserve_prevbl_regions`, `qcom_reserve_abl_carveouts`,
  `qcom_range_in_dram`, `return -ENOMEM`, the `common/board_f.c` and
  `include/init.h` hunks), and the repo-owned U-Boot config fragment never
  enables storage, an environment store or fastboot. The effective config is
  re-checked post-build by `scripts/validate-chainload.sh`, which forbids MMC,
  UFS, SCSI, NVMe, USB storage, flash/update, network and hardware-write
  options. The fourth check pins the rejected carveout re-reservation out of
  the patch, so it cannot be reintroduced by accident.

## Open blockers (unchanged)

| Blocker | Status |
|---|---|
| Exact stock slot-A `boot` image | Missing |
| Trusted complete restore package | Missing |
| Rollback / anti-rollback evidence for a restore | Unverified |
| ABL acceptance of a U-Boot `Image` (P6) | Open; hardware required |
| ABL load address for U-Boot and the passed FDT | Not observable offline; runtime-guarded |
| Watchdog / forced-reset return path (P7) | Inaccessible |
| USB enumeration timing on `fastboot boot` | Inaccessible |

## Continuation instructions

1. Any change to the chainload sequence, allocation sizes or config must re-run
   `tests/test-memory-contract.py` with `OUT_DIR` and re-check
   `docs/abl-memory-contract.md`.
2. A new or updated ABL memory map must be re-captured read-only and re-run
   through the contract before any hardware trial; the contract is fail-closed
   but only the captured map is verified.
3. Recovery work needs owner action on the channels above (Motorola Software
   Fix on a Windows host, or a Verizon/Motorola service path) before the gate
   can move.
4. Do not treat `GUARDED` or a passing QEMU run as hardware evidence.

## Final assessment (Phase 4.5 review gate)

Verified code state: `aac2bf3` (the revert commit); its
[hosted run 49209364328](https://github.com/CJNG20u/denial-berlna/actions/runs/49209364328)
passed privacy, tooling smoke, the pre-build regressions (9) and memory
contract tests (26), kernel/DTB/BusyBox builds, DT schema and negative DTB
assertions, initramfs safety, generic QEMU Linux, both U-Boot builds, v3
packaging, structural chainload checks and all 25 QEMU chainload assertions.
The six earlier Phase 4.5 commits also passed CI.

**Limit of that evidence:** the carveout commit that has since been reverted
*also* passed CI in full. CI cannot detect a reservation-ordering bug that only
appears with the Snapdragon board code and firmware devicetree. Only source
reading and the model caught it. Green CI is not hardware evidence.

| Decision | Status | Basis |
|---|---|---|
| Host-side development | **GO** | Deterministic builds, zero warnings, all host suites green locally and in CI. |
| ABL memory placement verification | **GUARDED** | Banks, carveouts, initrd, splash, LMB allocation, kernel and DTB placement, and FIT bounds are proven for the captured map. ABL's load address for U-Boot and its FDT is not observable offline; patch 0004 fails closed on a window that overlaps it. Not hardware-verified. |
| Recovery readiness | **NO-GO** | Exact stock slot-A `boot`, a trusted complete restore package, rollback evidence and a trusted blankflash are still missing. Owner action is required (see `docs/recovery-readiness.md`). |
| Temporary hardware boot | **NO-GO** | ABL acceptance (P6), the live load address, watchdog/reset (P7), USB enumeration timing and the return path are unverified. Nothing has run on a phone. |
| Permanent installation | **NO-GO** | Follows from recovery and hardware boot. No installation procedure exists and none is authorized. |
| Denial Mobile integration | **NO-GO** | Depends on a booted, recoverable device. |

The Phase 4.5 gate is now **closed pending human owner review**. No device
operation is authorized by this document, and no agent may approve one.

Phase 4.6 continues in [`phase-4.6-progress.md`](phase-4.6-progress.md): an
official Motorola Software Fix package (`T1RMS33.1-110-17-12`) was audited
offline and closes the complete-restore *artifact* gap for that build. The DTBs
are byte-identical to the installed build; the ABL is not.
