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

## 5. Persistent kernel logs

Unprivileged ADB (OP-4) cannot read them:

- `/sys/fs/pstore`: `Permission denied`
- `dmesg`: `klogctl: Permission denied`
- `/data/system/dropbox`: `Permission denied`
- `/proc/last_kmsg`: does not exist

A root read via Magisk (`su -c`) is outside the approved OP-4 set and was not
run. Its value is also limited: our payload DTB put `ramoops` at
`0xae000000+0xc0000`, but the stock vendor DTB (used by Android) has **no**
ramoops/pstore node and reserves nothing at that address, so Android neither
exposes nor preserves those records. Any markers from the failed boot would be
unprotected RAM and probably overwritten.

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

**Not proven**

- Whether U-Boot executed at all.
- Whether Linux executed at all, or how far it got.
- Where the hang occurred.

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
| H3 | U-Boot succeeded; Linux hung before init (early port issue) or before USB probe | No USB, no auto-reset (hard hang); new SoC port | A pstore marker set would exclude this, but pstore is not recoverable on Android |
| H4 | Linux reached init but the USB gadget failed (no UDC / PHY / clock / regulator) | Init's `USB-FAIL` is silent without a console; kernel stays alive, no auto-reset | Markers in pstore would show `KERNEL-OK` + `USB-FAIL <reason>`; need a visible kernel channel |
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

### E0 — non-boot checks (optional, low value)

- Root read-only `su -c 'ls -l /sys/fs/pstore'` via Magisk: unlikely to help
  (§5), but harmless and read-only.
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
4. **Kernel visibility (if U-Boot is proven).** Prepare a payload variant with
   `simple-framebuffer` on the splash region and `console=tty0` (format/stride
   to be checked), or fix the USB probe first. Kernel markers should also be
   written to the framebuffer if simplefb works.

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

### E3 — follow the evidence

- If U-Boot's chainload fails: fix the failing stage (guard/reservation,
  `abl_fit` scan, `iminfo`, `imxtract`, `booti`) and re-test with the beacon.
- If Linux hangs before init: add the simple-framebuffer console and capture the
  first kernel output; fix the early port issue.
- If Linux reaches init but USB fails: the marker/`USB-FAIL` reason tells which
  resource is missing (UDC, PHY, clock, regulator, configfs); fix and re-test.
- Only after a successful, logged diagnostic boot should the first-boot plan
  resume.

## 9. Status

- Android is booted, verified unchanged, and must be left untouched.
- No further boot attempt is authorized; the next step is owner review of this
  report and the Phase 5E plan.
- The host logger must be running before the next attempt, with the host kernel
  log (`journalctl -k`) also being collected.
