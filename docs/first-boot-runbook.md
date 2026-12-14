# First controlled physical boot — owner runbook

**Status: PREPARED, NOT AUTHORIZED.** This runbook contains device commands
that **only the owner may execute**, each after its own explicit written
approval. The AI agent performs none of them and has not touched the phone.

Strategy A: retain the installed Android and Magisk. One RAM-only boot. No
flash, partition write, firmware upgrade, slot change, bootloader relock and no
automatic retry.

## 0. Artifact identity

| Item | Value |
|---|---|
| Image | `$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img` (private, outside the repo) |
| Size | 19,456,000 bytes |
| SHA-256 | `ed6300fdf6d54926b5d6c650e121c9ec2ce69b6d146f4ed570978b215116bbba` |
| Reviewed in | Phase 5C (`reports/phase-5c-final-review.md`) |

The Phase 5D preparation re-verified the hash and extracted the initramfs from
the image: it contains the Phase 5C marker-replay fix (`flush_markers`,
`start_shell`, `/run/usb-ready`). The image is the reviewed artifact.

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
sha256sum "$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img"
systemctl is-active ModemManager
id -nG | grep -qw uucp
mkdir -p "$HOME/denial-berlna-logs"
LOG="$HOME/denial-berlna-logs/firstboot-$(date -u +%Y%m%dT%H%M%SZ).log"
python3 -I -B scripts/host/acm-log.py --log "$LOG" --reconnect --forward-stdin
# without uucp membership instead:
# sudo python3 -I -B scripts/host/acm-log.py --log "$LOG" --reconnect --forward-stdin
```

Expected: the hash line, `inactive`, a `uucp` line, then the logger waits for a
`/dev/ttyACM*`. It timestamps every line, records the
USB identity of each stage, follows the gadget across the U-Boot → Linux
handover, and logs typed input as `>>>` lines. It occupies this terminal:
keep it open and use a second terminal for the `fastboot` steps. Press
**Ctrl-]** to stop it and release the port.

Do **not** open the port with another program while the logger runs.

## 3. OP-1 — enter the bootloader (owner, approval required)

Either:

- power the phone off, then hold **Volume Down + Power** until the bootloader
  screen appears; or
- with USB debugging already authorized: `adb reboot bootloader`.

In a **second terminal** (the logger owns the first):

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
fastboot boot $OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img
```

**bash**

```bash
fastboot boot "$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img"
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

## 5. Observation

What the logger should show:

| Stage | USB identity | Evidence |
|---|---|---|
| U-Boot failure console | `18d1:4ee0` | appears **only** if the chainload failed; the U-Boot prompt |
| Linux diagnostic gadget | `1d6b:0104` | manufacturer `denial-berlna`, product `berlna stage-1 diagnostics` |
| Linux markers | — | history replayed on enumeration, then `SHELL-READY` |

A successful chainload normally shows only the Linux gadget; the U-Boot
gadget appearing is a failure signal.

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
| Image identity | Phase 5C artifact; hash re-verified; marker fix present |
| Storage isolation | unchanged: no storage drivers, no mass storage, no `/dev/mem`, no `dd` |
| Memory safety | contract `GUARDED`; relocation guard compiled in |
| Recovery readiness | **NO-GO** (unchanged) |
| Owner authority | required per operation; the agent performs none |

This runbook authorizes nothing. It documents the operations the owner may
choose to approve, one at a time.

## 11. Approval record

| Operation | Description | Approved (owner, date) |
|---|---|---|
| OP-1 | Reboot the phone into the bootloader | |
| OP-2 | One `fastboot boot` of the pinned image | |
| OP-3 | Return to Android (reset / reboot / forced restart) | |
| OP-4 | Read-only ADB verification after the experiment | |
