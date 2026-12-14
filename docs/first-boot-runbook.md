# First controlled physical boot — owner runbook

**Status: PREPARED, NOT AUTHORIZED.** This runbook contains device commands
that **only the owner may execute**, each after its own explicit written
approval. The AI agent performs none of them and has not touched the phone.

Strategy A: retain the installed Android and Magisk. One RAM-only boot. No
flash, partition write, firmware upgrade, slot change, bootloader relock and no
automatic retry.

## 0. Artifact identity

The Phase 5C/5D production artifact is preserved unchanged:

| Item | Value |
|---|---|
| Phase 5C image (preserved) | `$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img` (private, outside the repo) |
| Size | 19,456,000 bytes |
| SHA-256 | `ed6300fdf6d54926b5d6c650e121c9ec2ce69b6d146f4ed570978b215116bbba` |
| Reviewed in | Phase 5C (`reports/phase-5c-final-review.md`) |

The next attempt, if independently reviewed and explicitly approved, uses the
**Phase 5E diagnostic image**. It is **UNREVIEWED and NOT AUTHORIZED**:

| Item | Value |
|---|---|
| Phase 5E diagnostic image | `$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img` (private, outside the repo) |
| Size | 19,456,000 bytes |
| SHA-256 | `9bf87b079063f9aea9290a6adb7ca147ed69fb3121a7b526b29920d15a27005e` |
| Payload FIT | identical to the Phase 5C payload FIT (`6d10bfa1…f498`) |
| U-Boot diagnostic binary | `$OUT_DIR/artifacts/u-boot-berlna-diag.bin`, SHA-256 `289dc0f8767e6d1950d93ae83f370c1a8d6bf741e5d60b7b940ac335ae385026` |
| Status | Host-side validation passed; independent review and explicit owner approval still required |

The diagnostic image keeps the same kernel, DTB, initramfs and storage/memory
safety gates. It changes only the U-Boot kernel slot: it adds framebuffer stage
beacons, early USB ACM output, and a 10 s bounded USB-console wait so a USB
failure cannot prevent the rest of the diagnostics.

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
sha256sum $OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img
sha256sum $OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img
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
sha256sum "$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img"
sha256sum "$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img"
systemctl is-active ModemManager
id -nG | grep -qw uucp
mkdir -p "$HOME/denial-berlna-logs"
LOG="$HOME/denial-berlna-logs/firstboot-$(date -u +%Y%m%dT%H%M%SZ).log"
python3 -I -B scripts/host/acm-log.py --log "$LOG" --reconnect --forward-stdin
# without uucp membership instead:
# sudo python3 -I -B scripts/host/acm-log.py --log "$LOG" --reconnect --forward-stdin
```

Expected: the two hash lines (`9bf87b07…005e` for the diagnostic image,
`ed6300fd…bbba` for the preserved production image), `inactive`, a `uucp`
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
fastboot boot $OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img
```

**bash**

```bash
fastboot boot "$OUT_DIR/UNSAFE-chainload-diag/chainload-diag-UNSAFE.img"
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

**Phone screen (diagnostic beacon).** The diagnostic U-Boot fills the whole
reserved splash region with a solid stage pattern; the patterns stay solid in
RGB565, RGB888 and BGRA:

| Stage | Screen | Meaning |
|---|---|---|
| 1 | white | U-Boot reached `board_check_relocation`, before the relocation guards |
| 2 | green | diagnostic `bootcmd` started, before the USB console wait |
| 3 | light gray | `abl_fit` located the FIT |
| 4 | dark gray | FIT verified and extracted, immediately before `booti` |

If the screen never changes, U-Boot did not reach the first beacon (or the
splash range validation failed; the serial console prints `BERLNA-DIAG: stage 1
beacon skipped: <errno>` and, once the USB console is up, the replay prints
`BERLNA-DIAG: stage 1 rc=<errno>` / `stage 2 beacon skipped: <errno>`). If USB
does not enumerate, U-Boot drops `usbacm` after 10 s and continues; USB failure
must not stop the beacon or the chainload.

## 5. Observation

What the logger and host kernel monitor should show:

| Stage | USB identity | Evidence |
|---|---|---|
| U-Boot diagnostic console | `18d1:4ee0` | selected at the start of `berlna_diag_boot`; `BERLNA-UBOOT: stage=...` and `BERLNA-DIAG: ...` lines. If it does not connect within 10 s, U-Boot drops it and continues |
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
| Image identity | Phase 5C production image preserved (`ed6300fd…bbba`); Phase 5E diagnostic image pinned (`9bf87b07…005e`), **UNREVIEWED / NOT AUTHORIZED** until independent review and owner approval |
| Storage isolation | unchanged: no storage drivers, no mass storage, no `/dev/mem`, no `dd`; diagnostic variant keeps the same forbidden-option policy and adds only `berlna_stage` (validated splash writes) |
| Memory safety | contract `GUARDED`; relocation guard compiled in; beacon range checks require page alignment, one DRAM bank, and disjointness from ABL FDT, initrd, control DTB and U-Boot window |
| Recovery readiness | **NO-GO** (unchanged) |
| Owner authority | required per operation; the agent performs none |

This runbook authorizes nothing. It documents the operations the owner may
choose to approve, one at a time.

## 11. Approval record

| Operation | Description | Approved (owner, date) |
|---|---|---|
| OP-1 | Reboot the phone into the bootloader | |
| OP-2 | One `fastboot boot` of the Phase 5E diagnostic image (after independent review) | |
| OP-3 | Return to Android (reset / reboot / forced restart) | |
| OP-4 | Read-only ADB verification after the experiment | |
| OP-5 | Read-only root inspection of `/sys/fs/pstore` (and `/data/vendor/dontpanic` if present) | |
