# Phase 5E progress — early-boot diagnostics and ramoops correction

**Host-side work only. No device operation, boot, flash, ADB, fastboot, reboot or
partition write was performed.** The recovery readiness gate remains **NO-GO**;
any future device operation needs independent review and fresh written owner
approval for the exact operation and artifact.

Baseline before this phase: `d382fa6a8e51136988f72b00ff1ce00268bfda2a`
([Phase 4 CI-equivalent run 49326061662](https://github.com/CJNG20u/denial-berlna/actions/runs/49326061662)).

## Checkpoint 1 — ramoops discovery and correction

The Phase 5D report assumed that stock Android had no ramoops node and therefore
could not expose records written by the diagnostic payload. The owner's
read-only root ADB inspection showed the opposite: `/proc/iomem` registers four
active ramoops zones, and `/sys/fs/pstore` was empty after the failed boot.

### Verified facts

| Fact | Evidence | Label |
|---|---|---|
| Stock effective DT reserves ramoops | Live FDT from `/sys/firmware/fdt` (private `live-abl-fdt.dtb`, captured Phase 3.6): `/reserved-memory/ramoops_mem`, `compatible = "ramoops"`, `no-map`, `reg = <0x0 0xae000000 0x0 0xc0000>`, `console-size = <0x40000>`, `pmsg-size = <0x40000>`, `record-size = <0x3f800>` | Verified |
| Installed effective DT agrees | Yupik base DT (`vendor_boot`) + installed `dtbo_a.img` entry 5 (`berlna`), via `fdtoverlay`; same node/properties | Verified |
| Official 17-12 package effective DT agrees | `firmware/effective/berlna-effective.dtb`; same node/properties | Verified |
| The node comes from the DTBO, not the base DTB | Installed `vendor_boot` Yupik base DTB has no ramoops node; every installed `dtbo_a.img` entry contains the ramoops fragment (entry 5 is the berlna overlay, fragment targeting `&reserved_memory`) | Verified |
| The repo already recorded the carveout | `tests/check-reserved-memory.py` has `("moto_ramoops", 0xAE000000, 0xC0000, "yupik-moto-extra-overlay.dtsi ramoops")` | Verified |
| Stock Android activates ramoops | Owner read-only root `/proc/iomem`: `ae000000-ae01ffff ramoops:dmesg(0/1)`, `ae020000-ae03ffff ramoops:dmesg(1/1)`, `ae040000-ae07ffff ramoops:console`, `ae080000-ae0bffff ramoops:pmsg` | Verified (owner-provided) |
| Layout matches kernel rounding | `record-size = 0x3f800` is not a power of two, so `ramoops_probe()` rounds it down to `0x20000`; `dump_mem_sz = 0x40000`, giving two `0x20000` dmesg zones, then `0x40000` console, then `0x40000` pmsg. Matches `/proc/iomem` byte for byte | Verified from pinned `fs/pstore/ram.c` and `tests/test-ramoops.py` |
| Experimental DT and config match stock | Control and payload DTBs have the same `reg`, `no-map`, sizes, and omit `ecc-size`, `mem-type`, `flags`, `max-reason`, `ftrace-size`; kernel has `CONFIG_PSTORE=y`, `CONFIG_PSTORE_RAM=y`, `CONFIG_PSTORE_CONSOLE=y`, `CONFIG_PSTORE_PMSG=y`, `CONFIG_PSTORE_COMPRESS=y`, `CONFIG_PSTORE_BLK` off | Verified |
| Android does not clear pstore on this boot | Generic `init.rc` mounts pstore and chmods; `bootstat`/`logd`/`logcat -L` read; vendor `pstore_annotate` writes only annotations; vendor `apanic_copy` triggers only on `coldboot` at `sys.boot_completed=1`; vendor `apanic_annotate` triggers only on `watchdog`/`pmic_watchdog`/`kernel_panic`/`hw_warmreset`; this boot was `hardware_reset` | Verified from official 17-12 vendor/system images and AOSP sources; installed 17-8-2 super was not dumped |
| Only found pstore deletion | Legacy vendor `apanic_annotate.sh` copies `dmesg-ramoops-0` to `/data/vendor/dontpanic/apanic_console` then `rm`s it; no init trigger found in vendor/system images; it does not touch `console-ramoops-0` or `pmsg-ramoops-0` | Verified |
| Failed boot left no valid pstore record | Owner read-only root `/sys/fs/pstore` was empty after the failed boot | Verified (owner-provided) |

### Why the original analysis missed it

The base `vendor_boot` Yupik DTB alone has no ramoops node, and the earlier
narrative in `reports/phase-5d-first-boot-results.md` §5 appears to have been
written from that base DTB instead of the effective DT (base + DTBO). The live
FDT and the repository's own carveout table already contained the region. This
was a report/narrative error, not a missing tool check.

### Reset preservation and Android consumption

- **Verified:** Android's normal startup does not delete `console-ramoops-0` or
  `pmsg-ramoops-0`; on the `hardware_reset` boot the vendor apanic save/copy
  services did not run.
- **Verified:** the stock crash path expects ramoops to survive `hw_warmreset`,
  `watchdog`, `pmic_watchdog` and `kernel_panic` boots (`init.mmi.rc` triggers
  `vendor.apanic_annotate` → `kpreadwrite w` to the `kpan` path).
- **Inaccessible / Assumption:** whether the owner's forced `hardware_reset`
  preserves DRAM contents, and whether XBL's DDR training or ABL image loading
  overwrites `0xae000000` before Android reads it. The empty `/sys/fs/pstore`
  is consistent with (a) the failed boot never reaching Linux ramoops
  initialization/marker writes, (b) the reset losing the region, or (c) ABL
  overwriting it. It does not distinguish these.
- The next diagnostic boot should write explicit markers to `/dev/kmsg`
  (`console-ramoops-0`) and `/dev/pmsg0` (`pmsg-ramoops-0`) and check pstore
  after reset. Note that if the reset reason becomes `kernel_panic` or
  `hw_warmreset`, Motorola's vendor service may move records to the `kpan` path
  and `/data/vendor/dontpanic/`; read `/sys/fs/pstore` first.

### Corrections made

- Corrected `reports/phase-5d-first-boot-results.md` §5–§9: stock ramoops
  reservation, layout derivation, Android consumption analysis, corrected
  hypotheses H3/H4, and updated Phase 5E steps/handling.
- Added `scripts/firmware/ramoops_layout.py` (layout mirror of the pinned
  kernel) and `tests/test-ramoops.py` (7 tests).
- Extended `scripts/firmware/dt_compare.py` to compare the ramoops node and
  kernel-effective zone layout between the stock effective/live DT and ours.
- Extended `tests/check-dtb.sh` and `tests/check-dtb-regressions.sh` to pin our
  DTB's ramoops properties and reject mutations.
- Wired `tests/test-ramoops.py` into the host CI workflow.

## Checkpoint 2 — host-side verification

Commands run on the host (no device):

- `python3 -I -B tests/test-ramoops.py -v` — **7/7 PASS**.
- `tests/check-dtb.sh <built berlna DTB>` — **PASS**, including the new ramoops
  property checks (`compatible`, `reg`, `no-map`, sizes, unset ECC/mem-type/
  flags/max-reason/ftrace).
- `tests/check-dtb-regressions.sh <built berlna DTB>` — **PASS**; mutated
  ramoops `record-size`, added `ecc-size`, and removed `no-map` are all
  rejected with the expected diagnostics.
- `scripts/firmware/dt_compare.py` against the installed effective DT and the
  live FDT — **PASS**; both report
  `dmesg(0/1)=0xae000000+0x20000`, `dmesg(1/1)=0xae020000+0x20000`,
  `console=0xae040000+0x40000`, `pmsg=0xae080000+0x40000`, and all ramoops
  fields match our DTB.

The previous production image `ed6300fd…bbba` and its private log path are
unchanged.

## Checkpoint 3 — diagnostic beacon variant and new private image

### U-Boot changes (patch 0005)

- Added `config BERLNA_DIAG` (`arch/arm/mach-snapdragon/Kconfig`), disabled in
  production.
- `arch/arm/mach-snapdragon/board.c`: config-gated early beacon
  (`berlna_diag_early`, called before the relocation guards) and a
  `berlna_stage <1..4>` command. The beacon writes a solid stage pattern into
  the intersection of ABL's live `/reserved-memory/splash_region` and our
  control DTB's `/reserved-memory/splash@e1000000`, but only after checking:
  both `/reserved-memory` nodes are 2-address/2-size cells and each has exactly
  one enabled `splash*` node; the intersection is non-empty, page-aligned and
  4-byte aligned; it lies wholly inside one ABL-reported DRAM bank; and it is
  disjoint from ABL's FDT, the ABL initrd, the control DTB and U-Boot's
  `[start_addr_sp, ram_top)` window. It then fills the region and flushes the
  data cache. Any failed check skips the beacon and never fails the boot; the
  command prints the error and returns success so the chainload continues.
- `bootloader/include/berlna_fb.h`: pure range-intersection/validation helpers,
  copied next to `board.c` by the build script. `tests/test-berlna-fb.py`
  compiles and runs the same helpers on the host against the stock splash and
  negative bounds/overlap cases.
- `drivers/usb/gadget/f_acm.c`: under `CONFIG_BERLNA_DIAG`, the USB ACM console
  start waits at most 10 s for the host to connect. On timeout it unregisters
  and returns `-ETIMEDOUT`, so `iomux_doenv` keeps serial and the chainload
  continues. A static flag prevents repeated waits. In production the original
  loop is compiled unchanged.
- `include/init.h`: `berlna_diag_early` prototype in the diagnostic build and an
  empty inline in production.
- Line-number preservation: diagnostic code is appended at the end of
  `board.c`; the only in-place change is a same-line call in
  `board_check_relocation`; `f_acm.c` keeps the original loop in its `#else`
  branch after all line-number-sensitive log sites. Verified: the production
  `u-boot-berlna.bin` SHA-256 remains
  `ee646469ad4d5aacd19379e0ae41c429384d65c9779f3e4fea40a363d08c7186`.

### USB/RPMh and regulator scope

- The USB2 PHY's `qcom,sc7280-rpmh-clk` provider is matched by the existing
  `clk-stub.c` driver (`CONFIG_CLK_STUB=y` in both builds); `clock-sc7280.c`
  remains GCC-only and the PHY driver does not request clocks. The USB glue uses
  the GCC USB clocks/resets/GDSC already present in `clock-sc7280.c`.
- No unverified regulator, PMIC, eFuse or PHY register write was added. The
  PHY driver still relies on the supplies ABL left enabled; a USB failure now
  falls back to serial and cannot block the beacons, chainload or pstore.

### Diagnostic build and image

- `scripts/build-bootloader.sh` builds `berlna`, `berlna-diag` (base
  `berlna.config` + `berlna-diag.config` + `denial-berlna-diag.env`) and `qemu`.
  The diagnostic config enables `CONFIG_BERLNA_DIAG=y`, keeps
  `CONFIG_CLK_STUB=y` and the same forbidden-option policy, and adds only the
  `berlna_stage` command (production command table has no `berlna_stage` and no
  beacon strings).
- `scripts/package-chainload.sh --i-understand-this-is-unsafe-diag` produced
  `$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img` (private, outside
  the repository) without touching `UNSAFE-chainload`:
  - diagnostic image SHA-256:
    `9bf87b079063f9aea9290a6adb7ca147ed69fb3121a7b526b29920d15a27005e`
    (19,456,000 bytes);
  - payload FIT: `6d10bfa10a1ae99f1b300f5591d7d3774947732af6661ac4e4bf297c298df498`,
    byte-identical to the validated production payload FIT;
  - diagnostic U-Boot:
    `289dc0f8767e6d1950d93ae83f370c1a8d6bf741e5d60b7b940ac335ae385026`;
  - preserved production image `ed6300fd…bbba` unchanged.
  - Re-running the packaging produced the identical diagnostic image hash
    (reproducible).
- The diagnostic env switches `stdout` to `serial,usbacm` at the start of
  `berlna_diag_boot`, calls `berlna_stage` 2/3/4 around the chainload, and logs
  `BERLNA-UBOOT: stage=...` plus the early-stage result. It replays
  `berlna_stage 2` after the USB console setup so the host sees the early
  `stage 1 rc` and stage 2 result even though the first stage 2 ran before USB.
  Stage patterns: 1 white (`0xffffffff`), 2 green (`0xff00ff00`), 3 light gray
  (`0xaaaaaaaa`), 4 dark gray (`0x55555555`).
- Runbook: `docs/first-boot-runbook.md` now pins `9bf87b07…005e` as the
  **unreviewed** diagnostic image, documents the beacon stages, requires both
  the USB ACM logger and a host kernel USB log (`journalctl -k -f`), and adds
  the owner-approved read-only root pstore/ramoops check (OP-5).
  `docs/first-boot-checklist.md` records the Phase 5E host-side status.

### Host validation results

- `scripts/build-bootloader.sh` — **0 warnings**; production binary hash
  unchanged; diagnostic binary built.
- `python3 -I -B tests/test-berlna-fb.py -v` — **PASS** (stock splash, bank
  containment, overlap/overflow negative cases).
- `scripts/validate-chainload.sh` — **PASS**:
  - production config/command/env/binary/boot-image checks unchanged (no
    `berlna_stage`, no beacon code);
  - diagnostic config/command/env/binary/boot-image checks pass;
  - diagnostic payload FIT identical to production;
  - memory contract tests pass;
  - QEMU chainload PASS (good, ablfdt, wrongdesc, badhash, truncated).
- `python3 -I -B tests/test-ramoops.py -v` — **7/7 PASS**.
- `tests/check-dtb.sh` and `tests/check-dtb-regressions.sh` — **PASS**.
- `tests/phase4-regressions.py` — **PASS** when run with the repo tool PATH.

### Tested commits and CI

| Commit | Scope | CI outcome |
|---|---|---|
| `de7238f` | Ramoops correction, layout verifier, DTB regressions, host tests | Run 49336552085 cancelled after hanging in the runner's "Install host tools" apt step for 32 min; superseded by the green run below, which includes this commit |
| `dd964b2` | Diagnostic beacon variant, build/package/validation, runbook/checklist | **PASS** — [run 49343190669](https://github.com/CJNG20u/denial-berlna/actions/runs/49343190669), build 21m03s |

The Phase 5E code and image hashes above were built and validated on the host
at `dd964b2`; the production U-Boot binary and production image remained
byte-identical to the Phase 5C/5D values throughout.

## Remaining before any device action

1. Independent kernel/safety review of patch 0005, the new custom command, the
   framebuffer range checks and the 10 s USB wait.
2. Fresh written owner approval for OP-1/OP-2/OP-3/OP-4/OP-5 against the exact
   diagnostic image hash `9bf87b07…005e`.
3. Recovery readiness remains **NO-GO** (no blankflash; exact installed stock
   boot missing; HAB trust offline unverified; one-way 17-12 upgrade).

## GO / NO-GO

| Gate | Status |
|---|---|
| Host-side ramoops/DT verification and report correction | **GO** (CI run 49343190669 passed; includes `de7238f`) |
| Diagnostic beacon/U-Boot variant and host validation | **GO** (CI run 49343190669 passed, 21m03s; 0 warnings locally; production binary unchanged) |
| New diagnostic image | **BUILT** (`9bf87b07…005e`); **UNREVIEWED / NOT AUTHORIZED** |
| Physical boot / any device operation | **NO-GO** pending independent review and fresh owner approval |
| Recovery readiness | **NO-GO** (no blankflash; exact installed stock boot missing; HAB trust offline unverified; one-way 17-12 upgrade) |
