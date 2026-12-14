# Phase 5G progress: inverted LMB checks fixed and validated

**Host-side work only. No device operation, boot, flash, ADB, fastboot, reboot,
partition write or hardware trial was performed in this phase.** The only
physical result used here is the owner's third RAM-only boot (Phase 5F
diagnostic image), as reported by the owner. Recovery readiness remains
**NO-GO**. Any future device operation needs independent review and fresh
written owner approval for the exact operation and artifact.

Baseline before this phase: `9606c6a` (`main`).
Investigation: [phase-5g-independent-investigation.md](phase-5g-independent-investigation.md).

## 1. Third physical boot (Phase 5F diagnostic image), owner-reported

| Observation | Value | Label |
|---|---|---|
| Image | `6a176ee5c55fe54cd6e92fd52c194f3a8a335805d5c7bcca8a328ad5d70cc3c1` (RAM-only `fastboot boot`) | Verified (owner) |
| Screen, top to bottom | black, white, black, white, black, white = `010101` = 21 = `BERLNA_DIAG_STATE_PREVBL_RESERVED` | Verified (owner) |
| Recovery | Android recovered | Verified (owner) |

## 2. Root cause

**Verified (source and both compiled binaries).**

Patch 0004 contained:

```c
#define lmb_alloc(size, addr) lmb_alloc_mem(LMB_MEM_ALLOC_ANY, SZ_2M, addr, size, LMB_NONE)
if (!lmb_alloc(SZ_128M, &addr) || env_set_hex("loadaddr", addr))
	return -ENOMEM;
```

`lmb_alloc_mem()` returns 0 on success, so the condition was true exactly when the allocation
succeeded. `INITCALL(board_late_init)` then called `hang()`, an endless loop.

The defect was present in every image booted so far:

| Boot | Image | U-Boot | Compiled code at the first allocation |
|---|---|---|---|
| 1 | production `ed6300fd…` | `ee646469…` | `bl lmb_alloc_mem` at `0x4230`, then `cbnz w0` at `0x4234`, then `mov w20, #-12` |
| 3 | diagnostic `6a176ee5…` | `9d86c932…` | `bl lmb_alloc_mem` at `0x4a40`, then `cbnz w0` at `0x4a44`, then `mov w20, #-12` |

In both, the success path returns `-ENOMEM`. Boot 2 (Phase 5E, white screen) is consistent with the
same defect, which is an **Assumption**: that boot had no finer beacons.

**Upstream comparison:** upstream v2026.10 writes `status |= !lmb_alloc(...) ? env_set_hex(...) : 1`,
which is correct (and failures there only warn). The regression was ours. The full evidence,
alternatives considered, and incorrect earlier assumptions are in the investigation report.

## 3. Allocation-call audit

Every call into the LMB allocator compiled into the berlna U-Boot was reviewed. Source:
U-Boot v2026.10 plus our patches. Binary: `objdump` of the production ELF, call sites of
`lmb_alloc_mem`, `lmb_free` and `lmb_reserve`.

| Caller | Calls | Result handling | Verdict |
|---|---|---|---|
| `board_late_init()` load addresses (patch 0004) | 6–8 | `!lmb_alloc()` treated as failure | **Defect, fixed** |
| `board_late_init()` → `qcom_reserve_prevbl_regions()` (patch 0004) | 2 | `if (lmb_alloc_mem(...))` = failure | correct |
| `do_abl_fit()` (patch 0001) | 2 + 2 `lmb_free` | `if (ret)` = failure | correct |
| `do_booti()` (`cmd/booti.c`) | 1 | `if (ret)` | correct (upstream) |
| `bootm_run_states()` (`boot/bootm.c`) | 2 | `if (err)` | correct (upstream) |
| `boot_ramdisk_high()` (`boot/image-board.c`) | 2 | `if (err)` | correct (upstream) |
| `boot_relocate_fdt()` (`boot/image-fdt.c`) | 3 | `if (err)` / `if (!err)` = success | correct (upstream) |
| `boot_fdt_handle_region()` | 1 + 1 `lmb_free` | `!ret \|\| ret == -EFAULT` = acceptable | correct (upstream) |
| `image_setup_libfdt()` | 1 + 1 `lmb_free` | `if (ret)` prints only (upstream, non-fatal) | correct semantics |

`lib/lmb.c` has one upstream quirk: `_lmb_alloc_base()` returns 0 without writing `*addr` if
`lmb_add_region_flags()` fails. The new helper rejects that case (address 0).

The emulation patch runs the boot-path callers (`booti`, the FIT ramdisk/FDT re-reservations and
`abl_fit`) on top of LMB-reserved buffers. They all succeed (section 5).

## 4. Code changes

| File | Change |
|---|---|
| `bootloader/include/berlna_lmb.h` (new) | The one implementation of the load-address sequence, U-Boot-header-free so the host and QEMU build the same code. `berlna_alloc_env()` (kept out of line for the binary check) treats `lmb_alloc_mem() != 0` as failure. It rejects size 0, address 0 (`LMB_ALLOC_ANYWHERE`), a non-2 MiB-aligned address, overflow and an address outside the ABL DRAM banks. It publishes nothing on failure. `berlna_alloc_load_addrs()` keeps upstream's order and sizes (128M/128M/64M/4M/4M/2M, optional fastboot/overlay) and stops at the first error. |
| `bootloader/patches/0004-…` | Removes the `lmb_alloc()` macro. `board_late_init()` reserves the ABL FDT/initrd, then calls `berlna_alloc_load_addrs()`, copies the control FDT to `fdt_addr_r` and continues unchanged. Primitives: `lmb_alloc_mem(LMB_MEM_ALLOC_ANY, …)`, `env_set_hex()`, `qcom_range_in_dram()`. The commit message records the Phase 5G correction. All guards (memory-map validation, `board_check_relocation()`, ABL reservations) are unchanged. |
| `bootloader/patches/diag/0006-…` | Regenerated on the new 0004. States 20 and 21 are unchanged; states 22–29 now come from the shared progress hook; the new fatal code **48** (`110000`) covers any load-address failure. |
| `bootloader/include/berlna_diag.h` | `BERLNA_DIAG_FATAL_LATE_ALLOC = 48`. |
| `bootloader/patches/emulation/0002-…` (new, QEMU only) | `qemu-arm` `board_late_init()` runs the same `berlna_alloc_load_addrs()` against the real `lib/lmb.c` and fails closed (INITCALL hang) like berlna. |
| `scripts/build-bootloader.sh` | Copies `berlna_lmb.h` into the tree. The QEMU env no longer sets fixed `kernel_addr_r`/`fdt_addr_r`/`ramdisk_addr_r` (the build fails if it ever does). The header hash is recorded in the build info. |
| `scripts/package-chainload.sh` | New `--i-understand-this-is-unsafe-diag-5g` writes to `UNSAFE-chainload-diag-5g/`. `-diag-5f` (and `-diag`) are refused. Packaging builds in a scratch directory and replaces an existing image only if it is byte-identical or a copy is preserved under `$OUT_DIR/preserved-*/`. |
| `scripts/validate-chainload.sh`, `.github/workflows/build.yml` | Phase 5G checks (section 5). The 5G diagnostic image is the validated diagnostic artifact, and preserved images are hash-checked when present. |
| `scripts/firmware/memory_contract.py` | Models the C return contract and the helper's address checks. Splits the U-Boot estimate into the relocation window and the `CONFIG_STACK_SIZE` LMB stack reservation. Documents that it is a placement model with approximate addresses. |
| Docs | The runbook and first-boot checklist name the 5G image (**UNREVIEWED / NOT AUTHORIZED**) and the preserved images; the runbook gains fatal code 48. Bootloader README updated. |

**Not changed:**

- Linux kernel, DTB, initramfs and FIT payload: reused, byte-identical.
- U-Boot configs (`85013a01…` production, `cd47e171…` diagnostic).
- Patches 0001–0003 and 0005.
- Relocation guards and ABL reservations.

The proposed optional extension of `board_check_relocation()` to cover the stack below
`start_addr_sp` is **not** implemented and stays an open hardening item.

## 5. Validation (all host-only)

### Step 1: source regressions (`tests/phase4-regressions.py`, 12 tests, PASS)

- No added line in any patch, and nothing in `berlna_lmb.h`, negates an LMB allocation result.
- The `lmb_alloc()` macro is gone, and 0004 includes the helper and calls `berlna_alloc_load_addrs()`.
- Every `lmb_alloc_mem(LMB_…)` added by 0004 is assigned or tested with `if (`.
- The QEMU env has no fixed load addresses, and the emulation patch uses the same helper.

### Step 1b: host C tests (`tests/test-berlna-lmb.py`, PASS)

The real header is compiled with `-Wall -Wextra -Werror` against mocks that follow the U-Boot
contract.

- **Full success:** the sequence publishes 8 env values in upstream order; `loadaddr == kernel_addr_r`; progress states are `22,23,24,25,26,28,29`.
- **Real failure:** a `-1` at each of the 6 steps stops immediately, with no later allocation and nothing published for that variable.
- **Rejected results:** a positive return, the zero-address quirk, a misaligned address, an out-of-bank address and an overflowing address are all rejected before publishing.
- **Other cases:** an `env_set_hex` failure at each of the 8 points stops the sequence; size 0 is rejected without calling LMB; the fastboot/overlay variants work.
- **State codes:** state codes are checked against `berlna_diag.h` with `_Static_assert`.

A mutation run that compiled the header with an inverted check failed this test (Verified locally).

### Step 2: compiled-binary check (`tests/check-lmb-calls.py`, unit tests `tests/test-lmb-calls.py`, 9 tests, PASS)

For each `bl lmb_alloc_mem` / `bl berlna_alloc_env` in `board_late_init`, `berlna_alloc_env` and
`do_abl_fit`, the checker follows the AArch64 control flow to the test of `w0`. It then requires:

- the **0** path to reach the next step (`env_set_hex`, the next allocation, `memcpy`/`memmove`) or a `return 0`;
- the **nonzero** path to reach none of them and never return 0.

| ELF | Result |
|---|---|
| new production `uboot-berlna/u-boot` | **PASS**, 14 checks (incl. `board_late_init` → `berlna_alloc_env` ×6, `lmb_alloc_mem` ×2; `berlna_alloc_env` → `lmb_alloc_mem` ×1) |
| new diagnostic `uboot-berlna-diag/u-boot` | **PASS**, 14 checks |
| preserved Phase 5C production ELF | **FAIL as required**: `board_late_init+0x44 bl lmb_alloc_mem: success path (0) reaches neither the next step nor return 0` |
| preserved Phase 5F diagnostic ELF | **FAIL as required**: `board_late_init+0x54 …` (the `0x4a40` call) |

The disassembly of the new diagnostic `board_late_init` shows the expected sequence:

1. state 20, then state 21;
2. `bl berlna_alloc_env` (loadaddr), `env_set_hex` (kernel_addr_r), then state 22;
3. the remaining allocations with states 23, 24, 25 and 26;
4. fdt_addr_r with state 28, then state 29;
5. `memcpy`, then state 30.

The load-address failure path writes fatal `0x30` (48), and fatal codes 55, 56 and 57 are unchanged.

### Step 3: real allocation sequence under QEMU (`tests/qemu-chainload.sh`, 34 checks, PASS)

**`good` (2 GiB RAM).** The real `lib/lmb.c` allocates:

| Variable | Address |
|---|---|
| `loadaddr` = `kernel_addr_r` | `0xb5400000` |
| `ramdisk_addr_r` | `0xad400000` |
| `kernel_comp_addr_r` | `0xa9400000` |
| `scriptaddr` | `0xa9000000` |
| `pxefile_addr_r` | `0xa8c00000` |
| `fdt_addr_r` | `0xa8a00000` |

All are 2 MiB aligned and disjoint from each other, from the ABL-like initrd and from the FIT copy.
`abl_fit` then reserves the initrd and copies the FIT; `iminfo`, `imxtract` and `booti` work on top
of the LMB-reserved buffers, and Linux reaches `KERNEL-OK`.

**`ablfdt`.** The previous-bootloader FDT reserves `splash_region 0xb0000000+0x100000`. LMB
allocates around the hole: the 128 MiB ramdisk goes below it and the smaller buffers above it. The
check verifies disjointness from the splash region. Linux reaches userspace.

**`lmbfail` (new negative case, 256 MiB RAM).** The 128 MiB kernel buffer fits but the ramdisk
buffer cannot. The log shows `BERLNA-LMB: state 22`, `allocation failed: -1` and
`initcall board_late_init() failed`, and U-Boot stays stopped until the 30 s timeout. Nothing after
the failure is published, and `bootcmd`/`abl_fit`/Linux never run.

**Unchanged cases.** `wrongdesc`, `badhash` and `truncated` behave as before.

Note: this exercises the shared allocator and `lib/lmb.c` on QEMU virt. It does not exercise the
Snapdragon memory map or ABL. The berlna-specific primitives (`qcom_range_in_dram()`, Snapdragon
`lmb_alloc_mem` call) are covered by steps 1b and 2.

### Step 4: memory-model correction (`tests/test-memory-contract.py`, 29 tests, PASS)

- **New contract functions:** `lmb_alloc_mem_any()` returns `(0, addr)` / `(-1, 0)` like C, and `berlna_alloc_env()` mirrors the helper's checks; new tests cover the contract, the rejections and the stack/window split.
- **Live private ABL FDT run:** `contract: GUARDED`, with the same addresses as before. The relocation estimate is now reported as stack `0x26e5d8498+0x1000000` plus window `0x26f5d8498+0x10a27b68`, labelled approximate. The GUARDED note now states that a stack-region overlap is caught only by LMB (`-EEXIST`, fatal 56/57).

### Step 5: rebuild, package, validate

- **Rebuild:** `scripts/build-bootloader.sh all` built all three U-Boot variants with **0 warnings**. The kernel, DTB and initramfs were **not** rebuilt.
- **Packaging:** `package-chainload.sh --qemu-test`, `--i-understand-this-is-unsafe` and `--i-understand-this-is-unsafe-diag-5g` all succeeded. Packaging `-diag-5g` twice gave the identical hash. `-diag-5f` and `-diag` are refused. A deliberately altered, unpreserved image was not overwritten, and no partial output was left.
- **`scripts/validate-chainload.sh`:** **PASSED** (114 PASS, 0 FAIL). Preserved images confirmed byte-identical:
  - 5C production `ed6300fd…bbba`
  - 5E diagnostic `9bf87b07…005e`
  - 5F diagnostic `6a176ee5…c3c1`
- **Other tests, all PASS:**
  - `test-ramoops` 7, `test-berlna-fb` 1, `test-berlna-diag` 2, `test-recovery-audit` 12, `test-stock-image` 4, `test-acm-log` 5;
  - `check-dtb.sh`, `check-dtb-regressions.sh`, `check-kernel-storage.sh`, `check-initramfs-safety.sh`;
  - `tests/privacy-scan.sh` clean.

### CI

**PASS.** See section 8.

## 6. Artifacts

| Artifact | SHA-256 | Status |
|---|---|---|
| **Phase 5G diagnostic image** `$OUT_DIR/UNSAFE-chainload-diag-5g/chainload-diag-5g-UNSAFE.img` (19,456,000 bytes) | `3ee083e32250450d1b5343360086fdf0034a104de16da0f4cf2dcd0f87bafa49` | **UNREVIEWED / NOT AUTHORIZED** |
| Phase 5G diagnostic U-Boot `$OUT_DIR/artifacts/u-boot-berlna-diag.bin` | `79890791ef32d39a273f3884c26fa7652f64f296a367def966fbee9da5070959` | built, 0 warnings |
| Phase 5G production image `$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img` | `355fa8393181ea4a163f0a45ec97f5a431e5761324572daf741fe69efa0c124c` | not proposed for boot |
| Phase 5G production U-Boot `$OUT_DIR/artifacts/u-boot-berlna.bin` | `5f935f651114bff76fabd25e144a557729be984dd7e52c94c417dd7c41566fb1` | built, 0 warnings |
| QEMU U-Boot `u-boot-qemu-chainload-test.bin` | `c554ed65d17225acbdff41c13d29f6d48e2776ba2fe85b1845ebb87d35c98e92` | emulation only |
| Payload FIT `payload.itb` | `6d10bfa10a1ae99f1b300f5591d7d3774947732af6661ac4e4bf297c298df498` | identical to Phases 5C–5F |
| Payload DTB | `6b1826a281e138768be21571a5a6c0335282b2bdb0b3141851b4bd8ec01f295c` | identical to Phase 5F |
| U-Boot configs | production `85013a01…`, diagnostic `cd47e171…` | unchanged |
| `bootloader/include/berlna_lmb.h` | `f1b1e46c15caac9f49a983612e7b64d5e4ea7392ed646c43b828676002d92c90` | host/QEMU/binary-tested |
| Preserved 5C production image (boot 1) | `ed6300fd…bbba` in `$OUT_DIR/preserved-phase5f/UNSAFE-chainload-production-5c/` | preserved, do not boot |
| Preserved 5E diagnostic image (boot 2) | `9bf87b07…005e` in `$OUT_DIR/UNSAFE-chainload-diag/` | preserved |
| Preserved 5F diagnostic image (boot 3) | `6a176ee5…c3c1` in `$OUT_DIR/UNSAFE-chainload-diag-5f/` and `$OUT_DIR/preserved-phase5f/` | preserved, do not boot |
| Preserved 5C/5F U-Boot binaries and ELFs | `ee646469…`, `9d86c932…` in `$OUT_DIR/preserved-phase5f/` | used by the binary self-test |

All of these are private and live outside the repository.

## 7. Safety assessment and recommendation

**What the change does and does not do:**

- It removes the one verified defect between state 21 and `bootcmd`.
- No guard is weakened. Allocation is stricter than before: it adds the zero-address, alignment and in-bank checks.
- Every failure is still fatal before `bootcmd`.
- Storage, environment, flash and USB policy are unchanged: configs are byte-identical and the command allowlists pass.

**New exposure if a corrected image is ever booted:**

For the first time on SM7325, U-Boot would run past `board_late_init()`: `configure_env`, the
last-stage and main-loop events, `bootcmd` → `abl_fit` → `iminfo` → `imxtract` (gunzip into
`kernel_addr_r`) → `booti` → Linux. All of this is RAM-only and has passed QEMU, but none of it has
run on this phone.

**Failure behaviour:**

- A failure inside `bootcmd` starts the USB ACM console and resets after `bootretry` (300 s).
- A pre-`bootcmd` failure still needs a forced reset: `hang()` never resets (investigation §3.9).

**Open hardening items (not blockers for a diagnostic boot, labelled):**

- `board_check_relocation()` does not cover the stack below `start_addr_sp`. On this device, LMB caught that case fail-closed at state 21 (verified by execution).
- `hang()` vs reset is not reflected in the config comment.

**Recommendation:**

- The Phase 5G diagnostic image `3ee083e3…fa49` is technically justified as the candidate for a fourth RAM-only `fastboot boot`.
- **Predicted outcome:** 21 → 22 … 30 → 31 → 32 → solid green. If it stays at 21, `lmb_alloc_mem()` itself hangs. Code 48 means a real allocation failure.
- **It is not authorized.** It needs independent review of this diff and image hash, and fresh written owner approval for that one operation.
- **Recovery readiness remains NO-GO.** Never flash, never change slots, never use the production image `355fa839…` for a first test (it has no beacons).

## 8. CI

| Commit | Scope | CI outcome |
|---|---|---|
| `2dc3c41` | Phase 5G fix, validation steps 1–5, reports | **PASS**: [run 49385890511](https://github.com/CJNG20u/denial-berlna/actions/runs/49385890511) (privacy 6 s, build 19 m 36 s) |

What the run did:

- **Pre-build tests:** ran the new pre-build tests (Phase 5G source regressions, model contract, `test-berlna-lmb`, `test-lmb-calls`).
- **Rebuild:** rebuilt the kernel, DTB, initramfs and all three U-Boot variants, and packaged `--qemu-test`, production and `-diag-5g`.
- **`validate-chainload.sh`:** passed with **109 PASS, 0 FAIL**. This includes the binary LMB check on both berlna ELFs (14 checks each) and all QEMU cases, among them `lmbfail`.
- **Local-only checks:** the 5 checks that need the private preserved images (3 preserved-hash checks and 2 binary self-tests on the defective ELFs) are recorded as notes in CI and passed locally (114 PASS).

**Reproducibility:**

- Rebuilding locally from the committed tree reproduced `u-boot-berlna.bin`, `u-boot-berlna-diag.bin` and the QEMU binary byte-for-byte.
- CI's U-Boot hashes differ from the local ones because the runner uses Ubuntu's cross-compiler instead of the pinned local toolchain; its effective configs differ too.
- The reviewed artifact is the locally built image `3ee083e3…fa49`. CI uploads logs only, never binaries.
