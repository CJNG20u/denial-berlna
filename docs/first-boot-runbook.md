# First controlled physical boot — owner runbook

**Historical Phase 5 runbook — not the Phase 9 boot #22 plan.** This file
contains executable commands for superseded Phase 5 artifacts, including
an old `fastboot boot` example. Do not use any command or approval record here
for boot #22. Use the [Phase 9 operation record](../reports/phase-9-boot22-operation.md)
and current [recovery-readiness gate](recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-22).

No command in this historical runbook is currently authorized. Any Phase 9
device operation remains subject to its own review, current preflight and the
owner's exact conditional approval.

Strategy A: retain the installed Android and Magisk. One RAM-only boot. No
flash, partition write, firmware upgrade, slot change, bootloader relock and no
automatic retry.

The Phase 5E diagnostic image (white Stage 1 only) was attempted by the owner
and stopped before `bootcmd` (white screen, no green/gray stage, no USB
enumeration). The Phase 5F image (granular six-band state/fatal beacons) was
then attempted and stopped at state 21 (`010101`). Phase 5G traced that stop to
a defect, not a hardware fault: board_late_init() treated a successful
`lmb_alloc_mem()` (return 0) as failure. Phases 5C to 5F all carry it.
The Phase 5G image corrects it. See
[Phase 5G investigation](../reports/phase-5g-independent-investigation.md) and
[Phase 5G progress](../reports/phase-5g-progress.md).

The Phase 5G image was attempted (fourth boot). U-Boot completed the whole
chainload and printed `Starting kernel ...`; ~30.4 s later the phone reset to
Android without any Linux USB output. The Phase 5H image adds a firmware
protection fix and Linux-side diagnostics. See
[Phase 5H progress](../reports/phase-5h-progress.md).

## 0. Artifact identity

The Phase 5C/5D production artifact (boot 1) is preserved unchanged. It
carries the inverted `lmb_alloc()` check and must not be booted again:

| Item | Value |
|---|---|
| Phase 5C image (preserved) | `$OUT_DIR/preserved-phase5f/UNSAFE-chainload-production-5c/chainload-boot-UNSAFE.img` (private, outside the repo; `$OUT_DIR/UNSAFE-chainload/` now holds the current Phase 5H production build, not proposed for boot) |
| Size | 19,456,000 bytes |
| SHA-256 | `ed6300fdf6d54926b5d6c650e121c9ec2ce69b6d146f4ed570978b215116bbba` |
| Reviewed in | Phase 5C (`reports/phase-5c-final-review.md`) |

The Phase 5E diagnostic image is preserved unchanged for the record:

| Item | Value |
|---|---|
| Phase 5E diagnostic image (preserved) | `$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img` (private, outside the repo) |
| Size | 19,456,000 bytes |
| SHA-256 | `9bf87b079063f9aea9290a6adb7ca147ed69fb3121a7b526b29920d15a27005e` |
| Phase 5E diagnostic U-Boot (private copy) | `$OUT_DIR/preserved-phase5e/u-boot-berlna-diag-5e.bin`, SHA-256 `289dc0f8767e6d1950d93ae83f370c1a8d6bf741e5d60b7b940ac335ae385026` |
| Status | Attempted by the owner; white Stage 1, stopped before `bootcmd`; root cause not yet proven |

The Phase 5F diagnostic image (boot 3) is preserved unchanged for the record.
It stopped at state 21 because of the inverted check and must not be booted again:

| Item | Value |
|---|---|
| Phase 5F diagnostic image (preserved) | `$OUT_DIR/UNSAFE-chainload-diag-5f/chainload-diag-5f-UNSAFE.img`, copy in `$OUT_DIR/preserved-phase5f/UNSAFE-chainload-diag-5f/` (private) |
| SHA-256 | `6a176ee5c55fe54cd6e92fd52c194f3a8a335805d5c7bcca8a328ad5d70cc3c1` |
| U-Boot diagnostic binary (private copy) | `$OUT_DIR/preserved-phase5f/u-boot-berlna-diag-5f.bin`, SHA-256 `9d86c93292f1347452586c3c437e38f2be3d5a00222ac8427127b0e3601b3877` |
| Status | Attempted by the owner; stopped at state 21 (`010101`); root cause identified in Phase 5G |

The Phase 5G diagnostic image (boot 4) is preserved unchanged and must not be
booted again:

| Item | Value |
|---|---|
| Phase 5G diagnostic image (preserved) | `$OUT_DIR/UNSAFE-chainload-diag-5g/chainload-diag-5g-UNSAFE.img`, copy in `$OUT_DIR/preserved-phase5g/UNSAFE-chainload-diag-5g/` (private) |
| SHA-256 | `3ee083e32250450d1b5343360086fdf0034a104de16da0f4cf2dcd0f87bafa49` |
| Status | Attempted; U-Boot complete, Linux silent, reset after ~30.4 s |

The next attempt, if independently reviewed and explicitly approved, uses the
**Phase 5H diagnostic image**. It is **UNREVIEWED and NOT AUTHORIZED**:

| Item | Value |
|---|---|
| Phase 5H diagnostic image | `$OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img` (private, outside the repo) |
| Size | 19,468,288 bytes |
| SHA-256 | `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` |
| Payload FIT | `b3cf057e…ae721`: same kernel and initramfs as production; DTB with the console enabled and `BERLNA_DIAG_CMDLINE` |
| U-Boot diagnostic binary | `$OUT_DIR/artifacts/u-boot-berlna-diag.bin`, SHA-256 `0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620` (code identical to boot 4; only the appended control DTB changed) |
| Status | Host-side validation passed; independent review and explicit owner approval still required |

The Phase 5G diagnostic image was the Phase 5F diagnostic image with the
corrected allocation checks and one extra fatal code (48). Like Phase 5F, it kept the same kernel, DTB, initramfs and
storage/memory safety gates. It changes only the U-Boot kernel slot: the
diagnostic-only build adds six-band black/white state/fatal beacons around the
relocation guards, MMU setup, driver-model bind/probe, board init and LMB
reservations, plus fatal beacons on specific guard, reservation, bind and
`cmd-db` failures. Production U-Boot and the production image are unchanged.
See [Phase 5F progress](../reports/phase-5f-progress.md) for the complete map.

## 1. Preconditions (all must hold before OP-1)

- Phone in Android, unlocked, Magisk present, battery at or above the agreed
  threshold (99 % at Phase 5B), USB cable connected to the host.
- `fastboot` and `adb` installed; ModemManager inactive.
- Private log directory outside the repository exists.
- **Serial access:** `/dev/ttyACM*` is `root:uucp` mode `0660`; the user must be
  in `uucp` (or the logger must run under `sudo`). Check with
  `id -nG | grep -w uucp`.
- **Fastboot access:** systemd's uaccess rule tags ADB/fastboot USB
  interfaces, so `fastboot` should work as the user on a local seat. If it
  reports "no permissions", use `sudo fastboot`.
- The owner has read §9 (recovery limitations) and accepts them.
- Each operation below has its own written approval.

The repository's `scripts/lib.sh` is Bash-only. The commands below are given
for **fish** (the owner's shell) and **bash**; neither sources `lib.sh`.

### One-time host group change (optional but recommended)

```fish
sudo usermod -aG uucp "$USER"
```

Then open a new terminal, or run `newgrp uucp` in the logger terminal. Without
it, run the logger with `sudo` (the log file will be root-owned; `sudo chown
"$USER" "$LOG"` afterwards). This is a host change, not a phone operation.

## 2. Host preparation — first terminal (no phone interaction)

**fish**

```fish
cd <repo>
set -gx OUT_DIR (dirname (git rev-parse --show-toplevel))/denial-berlna-out
sha256sum $OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img
sha256sum $OUT_DIR/preserved-phase5g/UNSAFE-chainload-diag-5g/chainload-diag-5g-UNSAFE.img
sha256sum $OUT_DIR/preserved-phase5f/UNSAFE-chainload-diag-5f/chainload-diag-5f-UNSAFE.img
sha256sum $OUT_DIR/preserved-phase5f/UNSAFE-chainload-production-5c/chainload-boot-UNSAFE.img
sha256sum $OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img
systemctl is-active ModemManager
id -nG | grep -w uucp
mkdir -p "$HOME/denial-berlna-logs"
set -l LOG "$HOME/denial-berlna-logs/firstboot-"(date -u +%Y%m%dT%H%M%SZ)".log"
python3 -I -B scripts/host/acm-log.py --log $LOG --reconnect --forward-stdin
# without uucp membership instead:
# sudo python3 -I -B scripts/host/acm-log.py --log $LOG --reconnect --forward-stdin
```

**bash**

```bash
cd <repo>
export OUT_DIR="$(dirname "$(git rev-parse --show-toplevel)")/denial-berlna-out"
sha256sum "$OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
sha256sum "$OUT_DIR/preserved-phase5g/UNSAFE-chainload-diag-5g/chainload-diag-5g-UNSAFE.img"
sha256sum "$OUT_DIR/preserved-phase5f/UNSAFE-chainload-diag-5f/chainload-diag-5f-UNSAFE.img"
sha256sum "$OUT_DIR/preserved-phase5f/UNSAFE-chainload-production-5c/chainload-boot-UNSAFE.img"
sha256sum "$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img"
systemctl is-active ModemManager
id -nG | grep -qw uucp
mkdir -p "$HOME/denial-berlna-logs"
LOG="$HOME/denial-berlna-logs/firstboot-$(date -u +%Y%m%dT%H%M%SZ).log"
python3 -I -B scripts/host/acm-log.py --log "$LOG" --reconnect --forward-stdin
# without uucp membership instead:
# sudo python3 -I -B scripts/host/acm-log.py --log "$LOG" --reconnect --forward-stdin
```

Expected: the five hash lines (`f41bdd3a…7ae1` for the Phase 5H diagnostic
image, `3ee083e3…fa49` for the preserved Phase 5G image, `6a176ee5…c3c1` for
the preserved Phase 5F image, `ed6300fd…bbba` for
the preserved Phase 5C production image, `9bf87b07…005e` for the preserved
Phase 5E image), `inactive`, a `uucp`
line, then the logger waits for a `/dev/ttyACM*`. It timestamps every line,
records the USB identity of each stage, follows the gadget across the
U-Boot → Linux handover, and logs typed input as `>>>` lines. It occupies this
terminal: keep it open, use the second terminal for host kernel monitoring
below, and use a third terminal for the `fastboot` steps. Press **Ctrl-]** to
stop it and release the port.

Do **not** open the port with another program while the logger runs.

### Required host kernel USB monitoring (second terminal)

The ACM logger only sees a port that enumerates. Keep the host kernel log
monitor running independently for the whole attempt; it records fastboot
connect/disconnect, every `new ... USB device` and `idVendor` line, and any
xHCI/PHY error even when no ACM port appears.

```sh
mkdir -p "$HOME/denial-berlna-logs"
journalctl -k -f -o short-iso | tee "$HOME/denial-berlna-logs/host-kernel-$(date -u +%Y%m%dT%H%M%SZ).log"
```

Record the start time and keep this terminal open until the post-reset Android
verification is complete. Both the ACM logger **and** this host kernel log are
required for the diagnostic attempt.

## 3. OP-1 — enter the bootloader (owner, approval required)

Either:

- power the phone off, then hold **Volume Down + Power** until the bootloader
  screen appears; or
- with USB debugging already authorized: `adb reboot bootloader`.

In a **third terminal** (the logger owns the first; host kernel monitoring
owns the second):

**fish**

```fish
cd <repo>
set -gx OUT_DIR (dirname (git rev-parse --show-toplevel))/denial-berlna-out
fastboot devices
```

**bash**

```bash
cd <repo>
export OUT_DIR="$(dirname "$(git rev-parse --show-toplevel)")/denial-berlna-out"
fastboot devices
```

Expected: one line with the device serial and `fastboot`. Do not record the
serial. If it reports "no permissions", repeat with `sudo fastboot`. If
nothing appears within 30 s, check the cable/driver and stop.

## 4. OP-2 — the single RAM-only boot (owner, approval required)

**fish**

```fish
fastboot boot $OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img
```

**bash**

```bash
fastboot boot "$OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img"
```

Expected output, in order:

```
Sending 'boot.img' (19000 KB)   OKAY [ ... ]
Booting                         OKAY [ ... ]
Finished. Total time: ...
```

The command returns after the image is handed to the bootloader. The phone
then runs U-Boot and, if it succeeds, Linux. **No other fastboot command is
part of this experiment.** If the command hangs for more than 60 s, press
Ctrl-C, do not retry, and return to Android (§7).

**Phone screen (diagnostic beacons).**

Legacy solid stages (still used by `berlna_stage`):

| Stage | Screen | Meaning |
|---|---|---|
| 1 | solid white | U-Boot reached `board_check_relocation`, before the relocation guards |
| 2 | solid green | diagnostic `bootcmd` started, before the USB console wait |
| 3 | light gray | `abl_fit` located the FIT |
| 4 | dark gray | FIT verified and extracted, immediately before `booti` |

Phase 5F state/fatal beacons use **six horizontal bands** of the first display
frame: 410 rows each, top-to-bottom bits 5..0, **white = 1, black = 0**.
Record the exact six-band pattern (for example `001010`) or take a photo; do
not guess a code. A coded band pattern means U-Boot stopped **before**
`bootcmd`; solid green means `bootcmd` started. Codes are in
[Phase 5F progress](../reports/phase-5f-progress.md) §4; the key localizing
codes are:

| Code | Bands | Meaning |
|---:|---|---|
| 1 | `000001` | relocation guards passed |
| 2 | `000010` | `setup_bdinfo()` reached |
| 3 | `000011` | end of `board_init_f` (`clear_bss` initcall) |
| 4 | `000100` | `enable_caches()` entry (after relocation) |
| 5 | `000101` | `enable_caches()` done (MMU/page tables/dcache on) |
| 6 | `000110` | `MMU_PGPROT` done |
| 7 | `000111` | `mem_malloc_init()` / heap clear done |
| 8 | `001000` | entering `initr_of_live()` |
| 9 | `001001` | `initr_of_live()` done |
| 10 | `001010` | `dm_init_and_scan(false)` done |
| 11 | `001011` | `initr_dm()` done (`dm_autoprobe` done) |
| 12–13 | `001100`/`001101` | `board_init()` entry/done |
| 14 | `001110` | `initr_lmb()` done |
| 15 | `001111` | `serial_initialize()` done |
| 16 | `010000` | env/cpu-secondary/settings event done |
| 17 | `010001` | `stdio_add_devices()` done |
| 18 | `010010` | `console_init_r()` done |
| 19 | `010011` | boardinfo/console announce done |
| 20 | `010100` | `board_late_init()` entry |
| 21 | `010101` | ABL FDT/initrd reservations done |
| 22–26 | `010110`–`011010` | loadaddr/kernel, ramdisk, kernel_comp, script, pxefile steps done |
| 28–30 | `011100`, `011101`, `011110` | fdt_addr, overlay block, late init done |
| 31 | `011111` | `EVT_LAST_STAGE_INIT` fired |
| 32 | `100000` | `EVT_MAIN_LOOP` fired (before `main_loop`) |
| 48 | `110000` | fatal (Phase 5G): a `board_late_init()` load-address allocation, address check or env update failed |
| 50 | `110010` | fatal: guard 1 — ABL FDT missing/invalid |
| 51 | `110011` | fatal: guard 2 — empty relocation window |
| 52 | `110100` | fatal: guard 3 — relocation window not in one DRAM bank |
| 53 | `110101` | fatal: guard 4 — relocation window overlaps ABL FDT |
| 54 | `110110` | fatal: guard 5 — relocation window overlaps ABL initrd |
| 55 | `110111` | fatal: prevbl FDT invalid |
| 56 | `111000` | fatal: reserve ABL FDT failed |
| 57 | `111001` | fatal: reserve ABL initrd failed |
| 58 | `111010` | fatal: `of_live_build()` failed |
| 59 | `111011` | fatal: driver bind failed (generic) |
| 60 | `111100` | fatal: cmd-db base read failed |
| 61 | `111101` | fatal: cmd-db magic invalid |
| 62 | `111110` | fatal: generic `dm_init_and_scan()`/`dm_autoprobe()` failure |

**Phase 5H: after `Starting kernel ...`.** The Phase 5H image continues the
six-band code into Linux, then hands the panel to the kernel console:

| Code | Bands | Meaning (Linux reached and passed this point) |
|---:|---|---|
| 33 | `100001` | kernel entered; FDT and memory map parsed (`setup_arch`) |
| 34 | `100010` | `setup_arch` done (page tables, PSCI, CPU list) |
| 35 | `100011` | memory management initialised |
| 36 | `100100` | interrupt controller (GIC) initialised |
| 37 | `100101` | timers initialised and calibrated |
| 38 | `100110` | `kernel_init` thread running |
| 39 | `100111` | secondary CPUs brought up (`smp_init`) |
| 40 | `101000` | about to populate platform devices (ramoops, TLMM pinctrl) |
| 41 | `101001` | platform devices populated, ramoops and TLMM probed |
| 42 | `101010` | clocks/subsystems done (GCC); about to start drivers |
| 43 | `101011` | all drivers initialised |
| 44 | `101100` | starting the initramfs `/init` |

- Bands drawn **magenta** instead of white: the kernel **panicked** after
  that code. Photograph the screen.
- Once the display driver (simpledrm) starts, normally between 42 and 43,
  the screen switches to **scrolling kernel text**. Record a video; if it
  stops, photograph the last screen. A panic then shows a panic screen with
  the last kernel messages. Photograph it.
- Timing: note when the phone resets. About **45 s** after `Starting kernel`
  means a kernel panic (the diagnostic command line sets `panic=45`); about
  30 s points to something else; no reset means Linux kept running.
- If Linux reaches the initramfs, USB `1d6b:0104` appears and the logger
  receives the `BERLNA-DIAG:` markers and a shell.

**Phase 5G prediction.** With the corrected image, state 21 is followed by
22–26, 28–30, 31 and 32, then solid green. If the screen still stops at
21, `lmb_alloc_mem()` itself hung or faulted. That is new information which the
Phase 5F image could not provide. Code 48 means a real allocation failure.

If the screen never changes from the logo, U-Boot did not reach the first
white beacon (or the splash validation failed). If it stays solid white, the
white beacon was written but the Phase 5F post-guard/state beacon was not
reached (or the band geometry did not render as bands on the panel; record the
raw screen). If USB does not enumerate, remember U-Boot's ACM console is only
selected once `bootcmd` starts; its absence is expected while a pre-bootcmd
state is shown. U-Boot drops `usbacm` after 10 s if it does start and no host
connects; USB failure must not stop the beacon or the chainload.

## 5. Observation

What the logger and host kernel monitor should show:

| Stage | USB identity | Evidence |
|---|---|---|
| U-Boot diagnostic console | `18d1:4ee0` | selected at the start of `berlna_diag_boot`, so it appears only after solid green Stage 2; `BERLNA-UBOOT: stage=...` and `BERLNA-DIAG: ...` lines. If it does not connect within 10 s, U-Boot drops it and continues |
| Linux diagnostic gadget | `1d6b:0104` | manufacturer `denial-berlna`, product `berlna stage-1 diagnostics` |
| Linux markers | — | history replayed on enumeration, then `SHELL-READY` |

With the diagnostic image, a successful chainload may show the U-Boot gadget
first, then re-enumerate as the Linux gadget; if U-Boot's USB times out, only
the Linux gadget appears. The screen beacon stages remain visible in both
cases. The host kernel log independently records every USB enumeration and
disconnect; a missing `new ... USB device` line proves no gadget reached the
host even if the logger stayed empty.

If the port is blank after enumeration, press **Enter** once, then:

```
cat /run/markers
cat /run/diag.txt
```

Read-only commands that may be typed (logged as `>>>`):

```
cat /run/markers
cat /run/diag.txt
dmesg | tail -n 50
uname -a
cat /proc/cmdline
head -5 /proc/meminfo
ls /sys/class/udc
cat /sys/class/udc/*/state
cat /sys/firmware/devicetree/base/model
```

Do not run `mount`, `dd`, `ip link`, `insmod`, `modprobe`, any write, or any
storage command. Do not run `reboot` except as the return step.

## 6. Timeouts, abort conditions

| Window | Expected | If not |
|---|---|---|
| `fastboot devices` | within 30 s | stop; check cable/driver |
| `fastboot boot` | returns within 60 s | Ctrl-C; no retry; return to Android |
| U-Boot / Linux start | first ACM within 60 s | treat as a hang; forced restart |
| Linux USB enumeration | `USB-CONFIGURED` within 120 s | abort; forced restart |
| Markers | `KERNEL-OK`, `USB-OK`, `SHELL-READY`, `DIAG-SUMMARY` | missing marker localizes the failure |

Abort and return on: image rejection, no ACM within 60 s, wrong USB identity,
any block device appearing (`ls /dev` shows `sd*`, `mmcblk*`, `vd*`, `nvme*`),
repeated resets, abnormal heat or smell, or any unexpected storage access.

## 7. OP-3 — return to Android (owner, approval required)

1. **U-Boot failure console is up:** with no input, U-Boot resets after 300 s
   (`bootretry=300`). To return sooner, type `reset` at the prompt (the logger
   forwards input).
2. **Linux shell is up:** type `reboot -f`, or use the physical control.
3. **Hang (no console, no shell):** forced restart — hold **Power** until the
   device power-cycles (Verizon documents about 30 s; Motorola's generic page
   says 10–20 s), then release and wait for Android.

No retries. No troubleshooting flash.

## 8. OP-4 — read-only Android verification (owner, approval required)

```sh
adb devices -l
adb shell getprop ro.product.model
adb shell getprop ro.product.device
adb shell getprop ro.boot.hardware.sku
adb shell getprop ro.build.fingerprint
adb shell getprop ro.boot.verifiedbootstate
adb shell getprop ro.boot.flash.locked
adb shell getprop ro.boot.slot_suffix
adb shell getprop ro.boot.vbmeta.digest
adb shell getprop ro.boot.vbmeta.size
adb shell 'for p in ro.boot.hab.product ro.boot.hab.cid ro.boot.hab.csv; do echo "$p=$(getprop $p)"; done'
adb shell 'dumpsys battery | grep -E "level|status|health|temperature|powered"'
adb shell 'pm list packages | grep -iE "magisk|topjohnwu"'
```

Expected (Phase 5B baseline):

| Field | Expected |
|---|---|
| model / device / SKU | `motorola edge (2021)` / `berlna` / `XT2141-2` |
| build | `T1RM33.1-110-17-8-2` |
| verifiedbootstate / flash.locked | `orange` / `0` |
| slot | `_a` |
| vbmeta digest / size | `46f5fed8…5f0f` / `6720` |
| HAB | `berlna` / `50` / `34` |
| Magisk | `com.topjohnwu.magisk` present |
| battery | at or above the pre-experiment level, good health |

Also confirm calls, Wi-Fi, USB and charging behave normally. If Android does
not boot, stop: do not flash anything; the recovery decision is separate.

### Persistent pstore/ramoops check (owner, read-only root, separate approval)

This is **OP-5** (a separate read-only root operation, not part of the
unprivileged OP-4 set). Stock Android reserves `0xae000000+0xc0000` for ramoops
through the berlna DTBO overlay and does not clear it on a `hardware_reset` boot
(corrected in `reports/phase-5d-first-boot-results.md` §5). After a reset and
Android boot, read it **before** any other diagnostic:

```sh
adb shell su -c 'ls -l /sys/fs/pstore'
adb shell su -c 'for f in /sys/fs/pstore/*; do echo "=== $f"; cat "$f"; done'
```

Expected if the diagnostic kernel reached the initramfs marker writes and the
region survived the reset: `console-ramoops-0` and/or `pmsg-ramoops-0` contain
`BERLNA-DIAG: init-start`, `pseudo-fs-mounted`, `pstore-mounted ...`,
`KERNEL-OK ...` and later markers. `dmesg-ramoops-0/1` hold oops/panic dumps.
The stock layout is two `0x20000` dmesg zones, `0x40000` console and `0x40000`
pmsg (`record-size 0x3f800` is rounded down to `0x20000` by the kernel).

If the reset reason is `kernel_panic`, `hw_warmreset`, `watchdog` or
`pmic_watchdog`, Motorola's vendor `apanic` services may copy or annotate
records into `/data/vendor/dontpanic/` (`last_kmsg`, `apanic_console`) and the
`kpan` path; read `/sys/fs/pstore` first. On a `hardware_reset` boot those
services do not run. An empty pstore means no valid previous-boot records
survived; cross-check it with the beacon stage and the host kernel USB log.

## 9. Recovery limitations (disclosure)

- **No verified blankflash.** A failure that damaged the bootloader or GPT
  would be potentially unrecoverable. This operation writes neither.
- **The exact installed-build `boot` is missing.** The installed build cannot
  be rebuilt from scratch; the current Magisk-patched `boot_a` is backed up.
- **The official 17-12 package is a one-way upgrade** (rollback 34 → 37) and
  may wipe data. Using it is a separate decision and operation.
- **HAB authentication is unverified offline**; AVB consistency is not
  independent OEM trust.
- **Software Fix on this unlocked, Magisk-patched unit is untested.**
- The residual hardware unknowns are ABL acceptance, ABL load addresses, the
  firmware watchdog, USB timing, forced restart and PMIC side effects.

## 10. Gate status — no gate weakened

| Gate | Status |
|---|---|
| Image identity | Phase 5C production image preserved (`ed6300fd…bbba`); Phase 5E diagnostic image preserved (`9bf87b07…005e`); Phase 5F diagnostic image preserved (`6a176ee5…c3c1`); Phase 5G diagnostic image preserved (`3ee083e3…fa49`); Phase 5H diagnostic image pinned (`f41bdd3a…7ae1`), **UNREVIEWED / NOT AUTHORIZED** until independent review and owner approval |
| Storage isolation | unchanged: no storage drivers, no mass storage, no `/dev/mem`, no `dd`; diagnostic variants keep the same forbidden-option policy and add only `berlna_stage` and validated framebuffer beacon writes |
| Memory safety | contract `GUARDED`; relocation guards compiled in; every beacon write re-validates the splash intersection (alignment, one DRAM bank, disjointness from ABL FDT, initrd, control DTB and U-Boot window) before writing |
| Recovery readiness | **NO-GO** (unchanged) |
| Owner authority | required per operation; the agent performs none |

This runbook authorizes nothing. It documents the operations the owner may
choose to approve, one at a time.

## 11. Approval record

| Operation | Description | Approved (owner, date) |
|---|---|---|
| OP-1 | Reboot the phone into the bootloader | |
| OP-2 | One `fastboot boot` of the Phase 5H diagnostic image (after independent review) | |
| OP-3 | Return to Android (reset / reboot / forced restart) | |
| OP-4 | Read-only ADB verification after the experiment | |
| OP-5 | Read-only root inspection of `/sys/fs/pstore` (and `/data/vendor/dontpanic` if present) | |
