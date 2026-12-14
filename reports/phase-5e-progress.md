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
| Installed effective DT agrees | Berlin base DT (`vendor_boot` Yupik) + installed `dtbo_a.img` entry 5 (`berlna`), via `fdtoverlay`; same node/properties | Verified |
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

The previous diagnostic image `ed6300fd…bbba` and its private log path are
unchanged. No new diagnostic image has been built in this checkpoint.

## Phase 5E next steps (host-side)

1. **Config-gated diagnostic U-Boot variant** (separate from the production
   chainload artifact): early framebuffer stage beacon with compile-time and
   runtime bounds/cache checks, guarded so an unverified splash format/stride
   cannot cause arbitrary writes; early `usbacm` console with failure ordering
   that keeps serial fallback; stage markers before/after relocation, `abl_fit`,
   `imxtract` and `booti`.
2. **Framebuffer safety validation**: derive/confirm splash base, size,
   ownership, cacheability and overlap against the ABL FDT/initrd/relocation
   window; disable the beacon if any check fails.
3. **Early USB diagnostics**: fix or avoid unverified RPMh/USB dependencies
   without weakening safety; USB failure must not stop other diagnostics.
4. **Private diagnostic image**: build, hash, reproduce and audit it; keep it
   outside the repository and keep production artifacts unchanged.
5. **Tests**: add negative tests for framebuffer bounds/overlap and beacon
   validation, update structural/QEMU checks, run the full host test suite.
6. **Owner runbook and reports**: document logger + host USB monitoring, the
   read-only pstore checks after the boot, and expected milestones.
7. **Stop** for independent review and explicit owner authorization. Do not
   execute any device command or boot.

## GO / NO-GO

| Gate | Status |
|---|---|
| Host-side ramoops/DT verification and report correction | **GO** (local checks pass; CI run to be recorded after push) |
| New diagnostic beacon/USB image | **NOT BUILT YET** (host-side work pending) |
| Physical boot / any device operation | **NO-GO** pending independent review and fresh owner approval |
| Recovery readiness | **NO-GO** (no blankflash; exact installed stock boot missing; HAB trust offline unverified; one-way 17-12 upgrade) |
