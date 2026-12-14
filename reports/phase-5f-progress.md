# Phase 5F progress — second-boot investigation and granular diagnostic beacons

**Host-side work only. No device operation, boot, flash, ADB, fastboot, reboot,
partition write or hardware trial was performed in this phase.** The only
physical result recorded here is the owner's Phase 5E diagnostic boot, reported
by the owner. Recovery readiness remains **NO-GO**. Any future device operation
needs independent review and fresh written owner approval for the exact
operation and artifact.

Baseline before this phase: `f1ad734` (`main`, Phase 5E CI green).

## 1. Second physical boot result (Phase 5E diagnostic image)

The owner performed one RAM-only `fastboot boot` of the previously reviewed
Phase 5E diagnostic image
(`9bf87b079063f9aea9290a6adb7ca147ed69fb3121a7b526b29920d15a27005e`, private
`$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img`). The production
image was not used and no partition was written.

Owner-reported observations (sanitized; no device identifiers):

| Observation | Value | Label |
|---|---|---|
| `fastboot boot` transfer | **OKAY** (0.503 s) | Verified (owner) |
| `Booting` phase | **OKAY** (10.376 s) | Verified (owner) |
| Host fastboot disconnect | 13:00:28 | Verified (owner) |
| Screen | white, stayed white; no green, light-gray or dark-gray beacon | Verified (owner) |
| Host USB after disconnect | U-Boot ACM `18d1:4ee0` never enumerated; Linux ACM `1d6b:0104` never enumerated | Verified (owner + host kernel log) |
| Recovery | forced hardware reset at 13:02:14; Android recovered | Verified (owner) |
| Android state after recovery | active slot and VBMeta unchanged | Verified (owner) |
| pstore | empty | Verified (owner, read-only root check; see Phase 5D/5E) |

### Why the white screen is information

The Phase 5E diagnostic variant writes its white **stage 1** fill inside
`board_check_relocation()` through `berlna_diag_early()`, immediately after the
Android boot-source check and before the five relocation guards. The fill is
written only after `berlna_diag_beacon()` proves:

1. `qcom_boot_source == QCOM_BOOT_SOURCE_ANDROID`;
2. ABL's live FDT and U-Boot's control DTB are valid;
3. each FDT has exactly one enabled `splash*` reservation with 2/2 address and
   size cells;
4. the intersection is non-empty, page-aligned and 4-byte aligned;
5. the intersection lies wholly inside one ABL-reported DRAM bank and is
   disjoint from the ABL FDT, the ABL initrd, the control DTB and U-Boot's
   `[start_addr_sp, ram_top)` window;
6. `gd->ram_top > gd->start_addr_sp`.

A white screen therefore proves **Verified by execution**: U-Boot was accepted
and entered by ABL, the early beacon validation and a 36 MiB framebuffer
write/cache flush worked on this phone, and the Android boot source and memory
map parsed successfully. It also proves the `board_f` initcalls before
`board_check_relocation` completed. It does **not** prove that the relocation
guards, relocation, MMU setup or any `board_init_r` initcall completed.

The green stage 2 beacon is the first command of the diagnostic `bootcmd`
(`berlna_stage 2` in `denial-berlna-diag.env`). It was never seen, so execution
never reached `bootcmd` / `main_loop()`. The absence of U-Boot's ACM gadget is
therefore expected and is not evidence about the USB PHY or USB console: the
diagnostic environment only selects `usbacm` in `berlna_diag_boot`. Linux did
not reach its ramoops marker writes (empty pstore is consistent with that).

**Root cause remains unproven.** The white beacon localizes the stop to the
interval between the early beacon inside `board_check_relocation()` and
`bootcmd`; a third boot with the Phase 5F granular beacons is required to
identify the exact point.

## 2. Source and disassembly audit of the white-to-green interval

The interval contains, in order:

1. the five `board_check_relocation()` guards and return;
2. `show_dram_config()`, `setup_bdinfo()`, `reloc_fdt()`, `setup_reloc()`,
   `clear_bss()` (weak no-op in upstream `board_f.c`), `cyclic_unregister_all()`;
3. the ARM64 `crt0_64.S` relocation: `relocate_code()` copy,
   `.rela.dyn` fixups, cache flush, `c_runtime_cpu_setup()`, BSS clear, jump to
   `board_init_r()`;
4. `board_init_r()` → `enable_caches()` first, then `initr_reloc_global_data()`
   (`MMU_PGPROT` `pgprot_set_attrs`), `initr_malloc()` (`mem_malloc_init` clears
   the 256 MiB + 0x1f000 env-size heap), `log_init()`,
   `console_record_init()`, `initr_of_live()`, `initr_dm()`, `board_init()`,
   `initr_lmb()`, `initr_dm_devices()`, `stdio_init_tables()`,
   `serial_initialize()`, `dm_announce()`, `arch_initr_trap()`,
   `power_init_board()`, `initr_env()`, `cpu_secondary_init_r()`,
   `EVT_SETTINGS_R`, `stdio_add_devices()`, `jumptable_init()`,
   `console_init_r()`, `console_announce_r()`, `show_board_info()`,
   `interrupt_init()`, `board_late_init()`, `EVT_LAST_STAGE_INIT`,
   `initr_boot_led_on()`, `run_main_loop()` and `main_loop()`.

Facts established by source/disassembly review (Verified against the pinned
U-Boot `v2026.10` commit `5508406582f6f7120dce0c4b3059819a41788db2` and the
diagnostic binary `9d86c932…3877`):

- **`INITCALL()` is silent and fatal.** `include/initcall.h` prints only to the
  unavailable console and calls `hang()` on any nonzero return. A failure in
  any initcall therefore leaves the last framebuffer beacon visible indefinitely
  and needs a forced reset.
- **Relocation guards.** White already proves guard 1 (invalid ABL FDT) and
  guard 2 (empty window) could not have been the immediate failure: the same
  FDT and `ram_top > start_addr_sp` were required for the white write. Guards 3
  (window not inside one DRAM bank), 4 (window overlaps ABL FDT) and 5 (window
  overlaps ABL initrd) remain logically possible but less likely: the modeled
  relocation window `[0x26e5d84a0, 0x280000000)` is inside bank 3
  (`0x180000000+0x100000000`) and ABL's FDT/initrd are normally in lower
  memory. The Phase 5F image now records a distinct fatal code for each guard.
- **Driver-model bind failure is a strong candidate.** `initr_dm()` calls
  `dm_init_and_scan(false)` and returns any bind error to `INITCALL(initr_dm)`,
  which hangs. The scan visits all enabled DT nodes (including
  `/reserved-memory`). A concrete hardware-dependent bind path exists:
  `drivers/soc/qcom/cmd-db.c:cmd_db_bind()` maps and reads
  `/reserved-memory/aop-cmd-db@80860000` (from the control DTB; the live ABL
  FDT has the same range as `/reserved-memory/cmd_db@80860000`) and returns
  `-EINVAL` if its magic is not `{0xdb,0x30,0x03,0x0c}`, or `-ENOENT` if the
  base cannot be read. That error propagates through `lists_bind_fdt()` →
  `dm_scan_fdt_node()` → `dm_scan()` → `initr_dm()` → `hang()`. Whether XBL
  leaves a valid magic there on this boot is **Inaccessible** offline. The
  bind-callback audit of the other enabled nodes (button-gpio, button-qcom-pmic,
  clock-sc7280, clk-stub, dwc3-generic, pinctrl-sc7280, pmic-qcom,
  rpmh-regulators, qcom-spmi-gpio, psci, syscon, simple-bus, gic-v3) found no
  unconditional bind error; most allocate/bind children or return 0. The
  generic bind path is also instrumented with fatal code 59.
- **MMU/cache path.** `enable_caches()` builds `mem_map` from the three ABL
  banks, creates primary and emergency page tables in the 1 MiB
  `get_page_table_size()` reservation, enables the MMU/dcache and then
  `initr_reloc_global_data()` changes text/rodata/data permissions via
  `pgprot_set_attrs()`. A page-table overflow calls `panic()`; a bad mapping or
  exception would leave the last pre-MMU beacon visible. White was written
  before the MMU and dcache were enabled, so this path is completely
  unobserved. It is instrumented at entry and exit of `enable_caches()` and
  after `pgprot_set_attrs()`.
- **`of_live_build()`.** `initr_of_live()` unflattens the 129,315-byte control
  DTB into the malloc heap and scans aliases. Any error returns to
  `INITCALL(initr_of_live)` → hang. It is instrumented before, after success,
  and with fatal code 58 on error.
- **LMB/ABL reservations in `board_late_init()`.** `initr_lmb()` adds the DRAM
  banks, reserves the U-Boot region and reserves every enabled control-DTB
  carved-out region (`LMB_NOOVERWRITE`/`LMB_NOMAP`). `board_late_init()` then
  calls `qcom_reserve_prevbl_regions()`, which requests the ABL FDT and initrd
  with `lmb_alloc_mem(LMB_MEM_ALLOC_ADDR, ..., LMB_NONE)`. If either range
  overlaps an existing reservation (including the control-DTB carved-outs or
  the U-Boot region), LMB returns `-EEXIST`; if it is outside the banks it
  returns `-EFAULT`; either way `qcom_reserve_prevbl_regions()` fails closed
  and `INITCALL(board_late_init)` hangs. The captured layout model succeeds for
  all allocations, but the ABL FDT address is **Inaccessible** offline. Fatal
  codes 55–57 and per-step state codes 20–30 instrument this path.
- **No-serial / no-stdio console is not itself a crash.** `stdio_add_devices()`
  calls `drv_system_init()` (`common/stdio.c`), which always registers a
  `serial` stdio device backed by the serial stubs; `serial_putc()` /
  `serial_puts()` / `serial_getc()` check `gd->cur_serial_dev`
  (`drivers/serial/serial-uclass.c`); `console_init_r()` falls back when
  `stdin`/`stdout`/`stderr` env values are absent and
  `stdio_print_current_devices()` uses `get_stdio()`'s `"No devices
  available!"` fallback; `CONFIG_REQUIRE_SERIAL_CONSOLE` is off. The control
  DTB's disabled UART nodes therefore produce a silent console, not a null
  dereference. This explains why all failure logs are invisible on the screen
  or host, not why the boot stopped.
- **Relocation itself.** `crt0_64.S` sets the new stack and `gd`, calls
  `relocate_code()` from `relocate_64.S` (copy `__image_copy_start`..end,
  process `.rela.dyn` fixups, flush, clear BSS) and branches to
  `board_init_r()`. No defect was found in the pinned sources or the
  diagnostic binary's symbol layout; the pass/fail boundary is instrumented by
  pre-relocation state 3 and post-relocation `enable_caches()` entry state 4.
- **Upstream comparison.** `doc/board/qualcomm/phones.rst` explicitly warns
  that driver bind/probe failures (especially pinctrl/gpio, SMMU, clock, PHY,
  USB) can hang silently without UART and recommends disabling drivers for
  bisection. Upstream has `sm7325-nothing-spacewar` DT data but no dedicated
  SM7325 board defconfig; the nearest supported family is
  `qcm6490_defconfig`/`sc7280` (same SC7280/SM7325 generation). Our config
  already disables storage, network, watchdog, video and hardware-write
  commands, but keeps the upstream drivers needed for the chainload and USB
  failure console (SC7280 GCC, pinctrl, SPMI, PMIC, RPMh regulators, SMMU,
  dwc3/femto PHY, geni, RNG, SMEM, buttons). The audit found no unconditional
  bind failure among them apart from the hardware-dependent `cmd_db_bind()`
  check.

## 3. Ranked failure points for the next boot

| Rank | Candidate | Why it fits the white screen | What distinguishes it in Phase 5F |
|---|---|---|---|
| 1 | `initr_dm()` bind failure, especially `cmd_db_bind()` magic/base check; or `dm_autoprobe()` failure | Any bind error is fatal through `INITCALL`; `cmd-db` deliberately reads a hardware-owned reserved region from the control DTB | Last state 8/9/10 or fatal 59/60/61/62 |
| 2 | `enable_caches()` / MMU page tables / `pgprot_set_attrs()` / `mem_malloc_init()` | Entirely after the white pre-MMU beacon; a bad table, mapping, permission or cache-clear fault hangs before state 6/7 | Last state 4/5/6/7 |
| 3 | `initr_of_live()` / `of_live_build()` error or hang | First large malloc/unflatten after relocation; errors return to `INITCALL` → hang | Last state 7/8 or fatal 58 |
| 4 | `board_check_relocation()` guards 3–5; or relocation copy/PIE path | White is written immediately before the guards; any guard return hangs; relocation itself is unobserved | Fatal 52/53/54 or last state 1/3/4 |
| 5 | `board_late_init()`: ABL FDT/initrd LMB reservation conflict, or later LMB/env failure | `initr_lmb()` has already reserved the control-DTB regions; ABL FDT address is unknown offline; every failure is fail-closed | Last state 20/21 and fatal 55/56/57 or states 22–30 |
| 6 | `board_late_init()` success followed by `run_main_loop()`/`main_loop()`/event dispatch failure | Green stage 2 is inside `bootcmd`; a hang before it would leave the last late state visible. No source defect found in `main_loop()` | Last state 30/31/32 versus green stage 2 |
| 7 | Post-MMU peripheral/SoC exception (pinctrl, SMMU, GPIO, RPMh, USB) during bind/probe or later | Upstream phone guide warns these can cause crashdump/hang on new SoCs; our config keeps some of them enabled | Fatal 59 / state 10–15 and absence of later states; any crashdump/reboot would be owner-observed |

## 4. Phase 5F diagnostic changes (host-only)

All Phase 5F U-Boot changes are in a **diagnostic-only patch**,
`bootloader/patches/diag/0006-berlna-diag-granular-state-beacons.patch`, applied
only while `scripts/build-bootloader.sh` builds the `berlna-diag` target and
reverted before the QEMU build and before exit. Production source, production
`u-boot-berlna.bin` and the production image were not modified.

### Beacon encoding

- Legacy solid fills remain for the existing `berlna_stage 1..4` command:
  1 white (`0xffffffff`), 2 green (`0xff00ff00`), 3 light gray (`0xaaaaaaaa`),
  4 dark gray (`0x55555555`).
- New state/fatal beacons write a **six-band black/white code** into the first
  display frame at the validated base `0xe1000000`:
  - geometry from the control DTB `/chosen/framebuffer@e1000000`:
    `a8r8g8b8`, width 1080, height 2460, stride 4320, frame size `0xa22880`
    bytes; six bands of 410 rows each (2460 / 6);
  - band 0 is the top screen band; bits 5..0 are top-to-bottom; 1 = white
    (`0xffffffff`), 0 = black (`0x00000000`);
  - the frame is a subset of the same validated ABL/control splash
    intersection and is re-checked with the same bank/avoid-range rules before
    every write; no guard is bypassed;
  - code 0 (`000000`) and 63 (`111111`) are reserved/not written; state codes
    1–32 and fatal codes 50–62 are distinct;
  - if a fatal state occurs, the first fatal code written wins so a specific
    cause (for example cmd-db magic) is not overwritten by a later generic
    `initr_dm` code.
- Host tests pin the geometry against the control DTB and exercise the pure
  band-word/range helpers.

### State/fatal map

Top-to-bottom bands are shown as `1=white, 0=black`; code is decimal.

| Code | Bands | Meaning |
|---:|---|---|
| 1 | `000001` | `board_check_relocation()` guards passed |
| 2 | `000010` | `setup_bdinfo()` / `arch_setup_bdinfo()` reached |
| 3 | `000011` | `clear_bss()` initcall reached (end of `board_init_f`) |
| 4 | `000100` | `enable_caches()` entry (after relocation) |
| 5 | `000101` | `enable_caches()` done (MMU/page tables/dcache enabled) |
| 6 | `000110` | `initr_reloc_global_data()` / `MMU_PGPROT` done |
| 7 | `000111` | `initr_malloc()` / `mem_malloc_init()` done |
| 8 | `001000` | entering `initr_of_live()` (after log/console record) |
| 9 | `001001` | `initr_of_live()` done |
| 10 | `001010` | `dm_init_and_scan(false)` done (before `dm_autoprobe`) |
| 11 | `001011` | `initr_dm()` done (after `dm_autoprobe`) |
| 12 | `001100` | `board_init()` entry |
| 13 | `001101` | `board_init()` done |
| 14 | `001110` | `initr_lmb()` done |
| 15 | `001111` | `serial_initialize()` done |
| 16 | `010000` | `initr_env`/`cpu_secondary_init_r`/`EVT_SETTINGS_R` done |
| 17 | `010001` | `stdio_add_devices()` done |
| 18 | `010010` | `console_init_r()` done |
| 19 | `010011` | `console_announce_r()`/`show_board_info()` done |
| 20 | `010100` | `board_late_init()` entry |
| 21 | `010101` | ABL FDT/initrd reservations done |
| 22 | `010110` | `loadaddr`/`kernel_addr_r` allocated and set |
| 23 | `010111` | `ramdisk_addr_r` allocated and set |
| 24 | `011000` | `kernel_comp_addr_r`/`kernel_comp_size` set |
| 25 | `011001` | `scriptaddr` set |
| 26 | `011010` | `pxefile_addr_r` set |
| 27 | `011011` | fastboot buffer set (disabled in this config; normally skipped) |
| 28 | `011100` | `fdt_addr_r` allocated and set |
| 29 | `011101` | overlay allocation block done (overlay disabled; reached) |
| 30 | `011110` | `board_late_init()` done (control-DTB copy/env/late/show source/capsule) |
| 31 | `011111` | `EVT_LAST_STAGE_INIT` event handler fired |
| 32 | `100000` | `EVT_MAIN_LOOP` event handler fired (before `main_loop()`) |
| 50 | `110010` | fatal: guard 1 — ABL FDT missing/invalid |
| 51 | `110011` | fatal: guard 2 — empty relocation window |
| 52 | `110100` | fatal: guard 3 — relocation window not in one DRAM bank |
| 53 | `110101` | fatal: guard 4 — relocation window overlaps ABL FDT |
| 54 | `110110` | fatal: guard 5 — relocation window overlaps ABL initrd |
| 55 | `110111` | fatal: `qcom_reserve_prevbl_regions()` invalid/missing ABL FDT |
| 56 | `111000` | fatal: reserve ABL FDT failed (e.g. LMB overlap/`-EEXIST`) |
| 57 | `111001` | fatal: reserve ABL initrd failed |
| 58 | `111010` | fatal: `of_live_build()` failed |
| 59 | `111011` | fatal: generic `lists_bind_fdt()` bind failure |
| 60 | `111100` | fatal: `cmd-db` base address read failed |
| 61 | `111101` | fatal: `cmd-db` magic check failed |
| 62 | `111110` | fatal: generic `dm_init_and_scan()`/`dm_autoprobe()` failure |

Because existing green stage 2 overwrites the frame only when
`berlna_diag_boot` starts, a coded band pattern means U-Boot stopped before
`bootcmd`; solid green means `bootcmd` started; light/dark gray remain the
later FIT stages.

## 5. Host validation and artifact identity

### Commands run (host only)

- `scripts/build-bootloader.sh all` — **0 warnings**. Production
  `u-boot-berlna.bin` remained byte-identical to Phase 5C/5D/5E
  (`ee646469ad4d5aacd19379e0ae41c429384d65c9779f3e4fea40a363d08c7186`).
  Diagnostic build produced `u-boot-berlna-diag.bin` and QEMU variant; the diag
  patch was reverted before the QEMU build.
- `scripts/package-chainload.sh --i-understand-this-is-unsafe-diag-5f` —
  reproduced the same Phase 5F image hash twice.
- `scripts/validate-chainload.sh` — **PASS**: structural, memory contract,
  framebuffer helper tests, Phase 5F diagnostic header/enum tests, control DTB
  framebuffer geometry check, `.data` placement check for
  `berlna_diag_fatal_code`, preserved Phase 5E image hash check, and all QEMU
  chainload cases (good/ablfdt/wrongdesc/badhash/truncated). Hardware remains
  **UNTESTED**.
- `python3 -I -B tests/test-berlna-diag.py -v` — **2/2 PASS**.
- `python3 -I -B tests/test-berlna-fb.py -v` — **1/1 PASS**.
- `python3 -I -B tests/test-ramoops.py -v` — **7/7 PASS**.
- `python3 -I -B tests/test-memory-contract.py` (with `OUT_DIR`) — **PASS**,
  including artifact integration (private live FDT remains outside the repo).
- `python3 -I -B tests/phase4-regressions.py` — **PASS** (10 tests; run with
  `scripts/lib.sh` and host tool PATH for `dtc`/`fdtget`).
- `tests/check-dtb.sh` / `tests/check-dtb-regressions.sh` — **PASS**.
- `tests/check-kernel-storage.sh` — **PASS**.
- `tests/check-initramfs-safety.sh` — **PASS**.
- `tests/privacy-scan.sh` — **clean**.

### Tested commit and CI

| Commit | Scope | CI outcome |
|---|---|---|
| `1935341` | Phase 5F record, diagnostic-only patch 0006, header/tests, build/package/validation updates | **PASS** — [run 49363746316](https://github.com/CJNG20u/denial-berlna/actions/runs/49363746316), privacy 7 s, build 21m16s |

The CI run rebuilt the kernel, DTB, initramfs, all three U-Boot variants,
reproduced the packages and passed the same structural/QEMU validation as the
local run. Hardware remains UNTESTED.

### Artifact table

| Artifact | SHA-256 | Status |
|---|---|---|
| Preserved production image `$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img` (19,456,000 bytes) | `ed6300fdf6d54926b5d6c650e121c9ec2ce69b6d146f4ed570978b215116bbba` | unchanged (pinned Phase 5C/5D) |
| Preserved production U-Boot `$OUT_DIR/artifacts/u-boot-berlna.bin` | `ee646469ad4d5aacd19379e0ae41c429384d65c9779f3e4fea40a363d08c7186` | byte-identical |
| Preserved Phase 5E diagnostic image `$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img` | `9bf87b079063f9aea9290a6adb7ca147ed69fb3121a7b526b29920d15a27005e` | unchanged |
| Preserved Phase 5E diagnostic U-Boot copy `$OUT_DIR/preserved-phase5e/u-boot-berlna-diag-5e.bin` | `289dc0f8767e6d1950d93ae83f370c1a8d6bf741e5d60b7b940ac335ae385026` | private backup |
| Corrected Phase 5F diagnostic image `$OUT_DIR/UNSAFE-chainload-diag-5f/chainload-diag-5f-UNSAFE.img` (19,456,000 bytes) | `6a176ee5c55fe54cd6e92fd52c194f3a8a335805d5c7bcca8a328ad5d70cc3c1` | **UNREVIEWED / NOT AUTHORIZED** |
| Corrected Phase 5F diagnostic U-Boot `$OUT_DIR/artifacts/u-boot-berlna-diag.bin` | `9d86c93292f1347452586c3c437e38f2be3d5a00222ac8427127b0e3601b3877` | built, 0 warnings |
| Payload FIT `$OUT_DIR/UNSAFE-chainload-diag-5f/payload.itb` | `6d10bfa10a1ae99f1b300f5591d7d3774947732af6661ac4e4bf297c298df498` | identical to production |
| Payload DTB | `6b1826a281e138768be21571a5a6c0335282b2bdb0b3141851b4bd8ec01f295c` | same except `/chosen/bootargs` |
| Diagnostic config `$OUT_DIR/artifacts/config-u-boot-berlna-diag` | `cd47e17189a4f63961bf268543a3090346f9a6ed5ab5b4501460f7bb467e41fc` | same policy as production |
| Phase 5F diagnostic header `bootloader/include/berlna_diag.h` | `352d6e54a2003c7a47f324aac92ff2fb291e0811b01bce7f96f172789bd28e35` | host-tested |

The Phase 5E image is preserved at its original path and the new Phase 5F image
is in a separate directory; neither the production image nor the Phase 5E
image was rewritten.

## 5b. Final Phase 5F safety review finding and correction

During the final safety review of the first Phase 5F image
(`ac60974d…2457`, U-Boot `21c2a638…b459`), a **pre-BSS global-variable defect**
was found in the diagnostic-only code:

- `berlna_diag_fatal_code` had been declared as an uninitialized static
  (`static unsigned int berlna_diag_fatal_code;`) and therefore landed in
  `.bss` (`0xa7d80`).
- U-Boot's ARM64 linker script overlays `.bss` on `.rela.dyn`
  (`u-boot.lds` `ADDR(.rela.dyn) (OVERLAY)`). Before relocation, BSS is not
  cleared; the loaded image's `.rela.dyn` bytes occupy that address and are
  nonzero (the first word at the symbol address was `0x000855ed`).
- Consequently `berlna_diag_fatal()` could read a nonzero stale value and
  return before writing a fatal beacon on a pre-relocation guard failure
  (guards 50–54). If the bytes had been zero, it would have written into the
  in-memory `.rela.dyn` before the fatal guard returned (the boot stops before
  relocation on that path, but it is still an unsafe write into the loaded
  image).
- This defect did **not** affect normal production boot or the no-fatal path;
  no physical boot of the defective image was attempted.

**Correction:** the diagnostic-only patch now declares
`static unsigned int berlna_diag_fatal_code __section(".data") = 0;`.
The rebuilt diagnostic ELF places the symbol in `.data` at offset `0x98008`
(`readelf -sW`: `OBJECT ... 6 berlna_diag_fatal_code`, section 6 = `.data`);
the loaded image contains zero there, so pre-relocation fatal-beacon handling is
deterministic and does not touch `.bss`/`.rela.dyn`. No other diagnostic
pre-relocation static was found: `berlna_diag_early_rc` is initialized in
`.data` (`-EAGAIN`), and the remaining state/event code uses only `gd` and
initialized `.data` board state. A host structural check now fails the build
validation if `berlna_diag_fatal_code` is not in `.data`.

The defective pre-review image and diagnostic binary are retained privately
under `$OUT_DIR/preserved-phase5f-pre-review/` (`ac60974d…2457` and
`21c2a638…b459`) and are superseded by the corrected artifact below. The
preserved production image/binary and Phase 5E image are unchanged.

## 6. Residual risks and limits

- **Root cause not proven until a new physical boot.** The Phase 5F image is
  designed to localize the exact stop in one boot, but it is still a
  diagnostic experiment on real hardware.
- **Beacon geometry is host-derived.** The six-band code assumes the display
  scans the first frame at `0xe1000000` with the control DTB geometry
  (`a8r8g8b8`, 1080x2460, stride 4320). The Phase 5E white fill proved that
  the validated splash region is visible, not that the exact band orientation
  or stride is the same on hardware. If bands appear rotated/inverted or are
  not visible, record the raw screen or photograph and do not infer a state
  code. Solid legacy stage 1 white remains the first screen; the coded frame is
  written only after it.
- **No hardware observation of MMU/cache/relocation/USB on SM7325 yet.**
  Upstream warnings about pinctrl/SMMU/clock/PHY/USB remain applicable.
- **Recovery readiness remains NO-GO** (no blankflash; exact installed stock
  boot missing; HAB trust offline unverified; one-way 17-12 upgrade). A failed
  diagnostic boot still requires a forced reset and carries the same residual
  risk as Phase 5E.
- **No device operation is authorized.** The new image needs independent
  review and fresh written owner approval for the exact operation and artifact.

## 7. GO / NO-GO

| Gate | Status |
|---|---|
| Second physical boot investigation and source/disassembly audit | **GO** (host-side evidence recorded; root cause not yet proven) |
| Phase 5F diagnostic variant, host tests, build, package and validation | **GO** (local host validation PASS; CI run 49363746316 PASS) |
| Production image and Phase 5E image preserved | **GO** (hashes unchanged) |
| Corrected Phase 5F image `6a176ee5…c3c1` | **BUILT and safety-review corrected; UNREVIEWED / NOT AUTHORIZED** |
| Physical boot / any device operation | **NO-GO** pending independent review and fresh owner approval; after approval, one RAM-only `fastboot boot` of the Phase 5F image is the recommended next step |
| Recovery readiness | **NO-GO** (unchanged) |
