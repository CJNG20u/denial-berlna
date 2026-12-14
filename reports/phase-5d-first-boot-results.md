# Phase 5D — first physical boot results

Attempt date: 2026-12-14. Executed by the owner; the agent performed only the
authorized read-only OP-4 Android verification and host-side log analysis.
**No flash, partition write, reboot, firmware change or further boot attempt
was performed.**

## 1. Observed result

- `fastboot boot` of the pinned image (`ed6300fd…bbba`): transfer **OKAY**
  (0.496 s), **Booting OKAY** (10.383 s).
- The Motorola logo remained on screen.
- No USB diagnostic interface appeared; no `/dev/ttyACM*` appeared.
- The USB logger was not running during the attempt.
- The owner restarted the phone; Android and ADB returned.

The attempt did **not** produce a usable diagnostic interface. Whether U-Boot
or Linux executed cannot be concluded from the observation alone; see §4–6.

## 2. Timeline (host time, EST / UTC)

| Local | UTC | Event |
|---|---|---|
| 10:33:06 | 15:33:06 | Android USB device disconnected |
| 10:33:16 | 15:33:16 | USB device `22b8:2e80` "Fastboot berlna S" enumerated |
| ~10:34:36 | ~15:34:36 | `fastboot boot` began (0.496 s transfer, 10.383 s Booting) |
| 10:34:47 | 15:34:47 | Fastboot USB device disconnected (device number 3) |
| 10:34:47–10:38:25 | — | **No USB device enumerated on the port** |
| ~10:37:50 | ~15:37:50 | Owner's hardware reset (`ro.boot.bootreason=hardware_reset`) |
| 10:38:25 | 15:38:25 | Android USB device `22b8:2e76` enumerated again |
| 10:39:30 | 15:39:30 | OP-4 verification; Android uptime 91 s |

## 3. OP-4 read-only Android verification

Owner-authorized read-only ADB; no root, no writes. Compared with the Phase 5B
baseline:

| Check | Phase 5B | Now | Match |
|---|---|---|---|
| Model / device / SKU | motorola edge (2021) / berlna / XT2141-2 | same | yes |
| Build fingerprint / id | `T1RM33.1-110-17-8-2` / `bc18e6-311a5` | same | yes |
| Android / security patch | 13 / 2024-05-01 | same | yes |
| Active slot | `_a` | `_a` | yes |
| Bootloader state | `verifiedbootstate=orange`, `flash.locked=0` | same | yes |
| vbmeta digest / size | `46f5fed8…5f0f` / 6720 | same | yes |
| HAB product / CID / CSV | berlna / 50 / 34 | same | yes |
| Magisk | `com.topjohnwu.magisk` present | present | yes |
| Boot completed | — | `sys.boot_completed=1`, `dev.bootcomplete=1` | — |
| Boot reason | — | `hardware_reset` (owner's forced reset, not watchdog/panic) | — |
| Battery | 99 %, charging, health good, 26 °C | 99 %, status charging, health good, 28.0 °C, AC powered | yes |

Android returned to the pre-attempt state. The only persistent change is the
normal boot counter; no partition, slot or boot-chain state changed.

## 4. Host USB evidence

Host kernel log for the attempt window:

- 10:34:47 — `usb 5-1: USB disconnect, device number 3` (the fastboot gadget).
- 10:34:47 → 10:38:25 — **no** `new ... USB device`, no `idVendor=18d1`
  (U-Boot ACM), no `idVendor=1d6b, idProduct=0104` (Linux ACM), no `ttyACM` or
  `cdc_acm` events, no xHCI errors.
- 10:38:25 — Android `22b8:2e76` re-enumerated after the reset.

The logger was not running, but this is conclusive for USB **enumeration**:
the kernel logs any attached USB device regardless of userspace. Nothing
enumerated, so neither U-Boot's gadget nor Linux's gadget reached the bus.

## 5. Persistent kernel logs — corrected

**Correction (owner read-only root ADB, 2026-12-14).** An earlier version of
this report claimed that stock Android had no ramoops/pstore node and therefore
could neither expose nor preserve the diagnostic markers. That was wrong. The
live device tree, the installed effective DT and the owner's `/proc/iomem` all
show an active ramoops region. The owner's read-only root inspection of
`/sys/fs/pstore` returned **empty** after the failed boot; that emptiness needs
a different explanation.

Unprivileged ADB (OP-4) could not read them:

- `/sys/fs/pstore`: `Permission denied`
- `dmesg`: `klogctl: Permission denied`
- `/data/system/dropbox`: `Permission denied`
- `/proc/last_kmsg`: does not exist

**Stock ramoops is present and matches our payload (Verified):**

- The live FDT captured from `/sys/firmware/fdt` in Phase 3.6
  (`live-abl-fdt.dtb`, private) has `/reserved-memory/ramoops_mem`:
  `compatible = "ramoops"`, `no-map`,
  `reg = <0x0 0xae000000 0x0 0xc0000>`,
  `console-size = <0x40000>`, `pmsg-size = <0x40000>`,
  `record-size = <0x3f800>`. It is identical to the installed effective DT
  (base `vendor_boot` Yupik DTB + berlna DTBO entry 5) and to the official
  17-12 package's effective DT.
- The base `vendor_boot` Yupik DTB has **no** ramoops node. The node is added
  by the berlna DTBO overlay (`dtbo_a.img`, entry 5, a fragment targeting
  `&reserved_memory`). That is how the original analysis missed it when it
  looked only at the base vendor DTB.
- The repository's own `tests/check-reserved-memory.py` already listed
  `moto_ramoops` at `0xAE000000+0xC0000` (from
  `yupik-moto-extra-overlay.dtsi`), and `dt_compare.py` counted it among the 26
  carveouts. The Phase 5D narrative contradicted the repository's verified
  table.
- The owner's read-only root `/proc/iomem` shows the stock kernel registering
  the same region:

  ```
  ae000000-ae01ffff : ramoops:dmesg(0/1)
  ae020000-ae03ffff : ramoops:dmesg(1/1)
  ae040000-ae07ffff : ramoops:console
  ae080000-ae0bffff : ramoops:pmsg
  ```

- Layout derivation (Verified against `fs/pstore/ram.c` in the pinned kernel):
  `record-size = 0x3f800` is not a power of two, so `ramoops_probe()` rounds it
  down to `0x20000`; `dump_mem_sz = 0xc0000 - 0x40000 - 0x40000 = 0x40000`,
  giving two `0x20000` dmesg zones followed by `0x40000` console and `0x40000`
  pmsg. This reproduces `/proc/iomem` byte for byte.
- Our control and payload DTBs (`ramoops@ae000000`) have the same `reg`,
  `no-map`, `console-size`, `pmsg-size` and `record-size`, and likewise omit
  `ecc-size`, `mem-type`, `flags`, `max-reason` and `ftrace-size` (the node name
  differs; the kernel matches `compatible`). The stage-1 kernel has
  `CONFIG_PSTORE=y`, `CONFIG_PSTORE_RAM=y`, `CONFIG_PSTORE_CONSOLE=y`,
  `CONFIG_PSTORE_PMSG=y`, `CONFIG_PSTORE_COMPRESS=y` and `CONFIG_PSTORE_BLK`
  off, so ECC is off and the memory type/default max-reason are the same.
  `dt_compare.py` now checks every one of these fields against both the
  installed effective DT and the live FDT.

**Android does not clear the records on this boot (Verified from the official
17-12 package images and AOSP sources; the installed 17-8-2 super partition was
not dumped):**

- Installed/generic `system/etc/init/hw/init.rc` mounts pstore and sets
  permissions; it does not delete. `bootstat` reads
  `console-ramoops-0`/`console-ramoops`; `logd`/`liblog` and `logcat -L` read
  pstore; none of them unlink the files.
- Motorola's vendor `init.mmi.rc` starts `vendor.apanic_copy` only when
  `sys.boot_completed=1 && ro.vendor.bootreason=coldboot`, and
  `vendor.apanic_annotate` only when `ro.vendor.bootreason` is `watchdog`,
  `pmic_watchdog`, `kernel_panic` or `hw_warmreset`. This boot's
  `ro.boot.bootreason` was `hardware_reset`, so neither service ran.
  `vendor.pstore_annotate` only writes `annotate-ramoops-0` /
  `/proc/driver/mmi_annotate`.
- The only pstore deletion found is in the legacy `apanic_annotate.sh`
  (`rm /sys/fs/pstore/dmesg-ramoops-0`, after copying it to
  `/data/vendor/dontpanic/apanic_console`). It has no init trigger in the
  package's vendor or system images, and it does not delete
  `console-ramoops-0` or `pmsg-ramoops-0`.

**Interpretation.** `/sys/fs/pstore` is empty because the Android kernel found
no valid previous-boot pstore records when it probed ramoops, not because
Android ignores or clears the region. That is consistent with the failed boot
never reaching the Linux ramoops initialization/marker writes (a U-Boot hang or
a very early kernel hang), or with the region being overwritten or lost before
Android read it. It does not by itself distinguish those cases.

**Open uncertainty (Assumption / Inaccessible).** We have no on-device
experiment proving whether the owner's forced `hardware_reset` preserves DRAM
contents or whether XBL's DDR training / ABL image loading overwrites
`0xae000000` before Android reads it. The stock crash path expects ramoops to
survive `hw_warmreset`, watchdog and `kernel_panic` boots, but `hardware_reset`
is a different boot reason (and the vendor apanic services do not run for it).
The next diagnostic boot should write explicit `console-ramoops-0` /
`pmsg-ramoops-0` markers and read them after a reset to settle this.

## 6. What the evidence proves and does not

**Proven**

- ABL accepted the image, loaded it, and returned `Booting OKAY`; the fastboot
  USB device disconnected at 10:34:47.
- For the next 3 min 38 s no USB device enumerated at all.
- The phone stayed on the bootloader logo until the owner's hardware reset
  (`hardware_reset`).
- No automatic reset occurred before the owner's: a kernel panic would have
  reset after `panic=30` if PSCI reset worked, and U-Boot's 300 s inactivity
  reset would have fired at about 10:39:47, after the owner's reset.
- Stock Android reserves `0xae000000+0xc0000` for ramoops (DTBO overlay, live
  FDT, `/proc/iomem`), with the exact layout and configuration our payload uses.
- The owner's read-only root inspection found `/sys/fs/pstore` empty, and the
  `hardware_reset` boot did not run the Motorola apanic save/copy services.

**Not proven**

- Whether U-Boot executed at all.
- Whether Linux executed at all, or how far it got.
- Where the hang occurred.
- Whether the failed boot wrote any valid ramoops record. If it had reached the
  Linux pstore init and initramfs marker writes, the console/pmsg zones should
  have contained `BERLNA-DIAG` markers (unless the region was lost or
  overwritten).
- Whether the forced `hardware_reset` preserves DRAM contents or whether ABL
  loading overwrites the ramoops region before Android reads it.

**Why silence alone does not prove non-execution**

- U-Boot's default console is serial, not USB. The USB ACM console is only
  selected by `berlna_fail` after a failed `bootcmd`. If U-Boot ran, failed the
  chainload and its USB gadget did not enumerate, the error went to serial only
  and the host would see exactly this silence.
- Linux's diagnostic gadget requires the DWC3 UDC to probe and the init's
  configfs bind to succeed. A kernel hang before init, or a USB probe failure,
  also produces no USB device.
- The logo persisting is expected on success too: neither U-Boot nor the
  diagnostic kernel writes the framebuffer.

## 7. Failure hypotheses

| # | Hypothesis | Supporting | Against / what distinguishes |
|---|---|---|---|
| H1 | U-Boot ran, `bootcmd` failed (abl_fit / iminfo / imxtract / booti), and its USB ACM console failed to enumerate | U-Boot's USB path is untested on hardware; the error echo runs before `stdout` is switched to `usbacm`; the 300 s reset had not elapsed when the owner reset | If the USB ACM works, 18d1:4ee0 would appear. Needs an early USB beacon or a non-USB beacon |
| H2 | U-Boot hung before USB: relocation guard (`hang()`) or a failed reservation (`INITCALL` → `hang()`) | Both call `hang()`, silent on serial, no reset; the ABL FDT address is the `GUARDED` unknown; a reservation `-EEXIST` is possible if ABL's FDT lies in a reserved region | Needs a pre-relocation visible beacon to locate |
| H3 | U-Boot succeeded; Linux hung before init (early port issue) or before USB probe | No USB, no auto-reset (hard hang); new SoC port; pstore was empty, consistent with a hang before the Linux pstore init/marker writes | Pstore is stock-reserved (§5), so a marker written before the hang would distinguish this once we prove the reset preserves/does not overwrite the region |
| H4 | Linux reached init but the USB gadget failed (no UDC / PHY / clock / regulator) | Init's `USB-FAIL` is silent without a console; kernel stays alive, no auto-reset | Markers in pstore would show `KERNEL-OK` + `USB-FAIL <reason>`. The empty pstore makes this less likely if the reset preserved DRAM, but it is not conclusive until preservation is verified |
| H5 | ABL never jumped to U-Boot despite OKAY | Unlikely: fastboot disconnected and the device sat at the logo for minutes | A minimal beacon would show whether any code after ABL runs |

**U-Boot USB specifics checked host-side:** U-Boot has the femto-v2 PHY driver,
the QCOM DWC3 glue with the VBUS override, and ACM with IDs `18d1:4ee0`, so
the path is plausible. However, the PHY references a `qcom,sc7280-rpmh-clk`
provider that U-Boot's `clock-sc7280.c` does not implement (GCC only), and the
whole U-Boot USB path is untested on hardware. Its failure is plausible and is
not evidence that U-Boot did not run.

## 8. Phase 5E debugging plan

Each item that touches the phone is a separate device operation needing
explicit owner approval. No automatic retries.

### E0 — non-boot checks (completed, no further value)

- Root read-only `su -c 'ls -l /sys/fs/pstore'` via Magisk was performed by the
  owner after the failed boot; it returned an empty directory, and the root
  `/proc/iomem` confirmed the stock ramoops registration (§5).
- Host: no further logs exist from the failed boot.

### E1 — host-side design (no device)

1. **Visible framebuffer beacon.** ABL leaves the display scanning the splash
   region at `0xe1000000+0x2300000` (from the live ABL FDT). A U-Boot beacon
   that fills part of that region (with cache maintenance) should change the
   visible logo. Possible stages: before the relocation guard, after
   relocation, at the start of `bootcmd`, after `abl_fit`, after `booti`.
   This gives visibility even if USB fails or U-Boot hangs. Needs care with
   panel scanout offset/format and cache flush; a solid fill is safest.
2. **Early U-Boot USB console.** Set `stdin`/`stdout`/`stderr` to include
   `usbacm` at the start of `bootcmd` and print each stage before the chainload,
   instead of only in `berlna_fail`. Also move the failure `echo` after the
   `setenv`.
3. **Guard visibility.** If the pre-relocation guard can hang, its reason must
   become visible: either a pre-relocation framebuffer beacon written before
   the check, or a later stage marker that proves the guard passed.
4. **Kernel visibility and ramoops.** Keep the stock-matching ramoops node and
   kernel options (§5). The initramfs already mounts pstore read-only, logs the
   previous record count, and writes `BERLNA-DIAG` markers to `/dev/kmsg` and
   `/dev/pmsg0` (the console and pmsg ramoops zones). After the next boot, read
   `/sys/fs/pstore` (`console-ramoops-0`, `pmsg-ramoops-0`,
   `dmesg-ramoops-0/1`) before any vendor apanic service runs. If the boot
   reason becomes `kernel_panic`, `hw_warmreset`, `watchdog` or `pmic_watchdog`,
   also check `/data/vendor/dontpanic/` (`last_kmsg`, `apanic_console`), because
   Motorola's `vendor.apanic_annotate` copies records to the `kpan` path on
   those boot reasons. `logcat -L` also reads pstore. The diagnostic initramfs
   should remain the primary reader because it can run before Android's
   services. Keep `simple-framebuffer`/`console=tty0` as a later option once
   the pixel format and stride are verified.

### E2 — one approved beacon boot

Build a **U-Boot beacon image** in the same v3 format (same kernel slot; FIT
unchanged or minimal), re-audit it (hash, storage/memory gates, QEMU tests) and
boot it once with the host logger running and the host kernel log captured.
Expected outcomes:

| Observation | Conclusion |
|---|---|
| Screen changes, USB beacon seen | U-Boot runs and USB works; the chainload is the failure; read the stage output |
| Screen changes, no USB | U-Boot runs; its USB ACM does not work; use the framebuffer beacon to locate the chainload stage and fix U-Boot USB |
| No screen change | U-Boot did not run, or hung before the first beacon (ABL jump, BSS, early init); investigate ABL acceptance with a minimal payload |
| `BERLNA-DIAG` records in pstore after reset | The diagnostic kernel reached the marker writes and the ramoops region survived the reset; read the last marker to locate the boot stage |

### E3 — follow the evidence

- If U-Boot's chainload fails: fix the failing stage (guard/reservation,
  `abl_fit` scan, `iminfo`, `imxtract`, `booti`) and re-test with the beacon.
- If Linux hangs before init: add the simple-framebuffer console and capture the
  first kernel output; fix the early port issue.
- If Linux reaches init but USB fails: the marker/`USB-FAIL` reason tells which
  resource is missing (UDC, PHY, clock, regulator, configfs); fix and re-test.
- After each attempt, read `/sys/fs/pstore` read-only (root) and record the
  previous-record count and whether the ramoops region survived; if the boot
  reason triggers Motorola's apanic service, check `/data/vendor/dontpanic/`
  too.
- Only after a successful, logged diagnostic boot should the first-boot plan
  resume.

## 9. Status

- Android is booted, verified unchanged, and must be left untouched.
- No further boot attempt is authorized; the next step is owner review of this
  report, the corrected ramoops finding and the Phase 5E plan.
- The host logger must be running before the next attempt, with the host kernel
  log (`journalctl -k`) also being collected.
- See [Phase 5E progress](phase-5e-progress.md) for the host-side work and the
  verified ramoops comparison.
