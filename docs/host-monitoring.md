# Host-side monitoring for the first boot

**Status: preparation only.** This document describes how the host observes the
USB ACM console. It does not authorize a device operation.

## What the phone exposes

Exactly one interface: USB CDC ACM serial. No network, no storage, no display.

| Stage | USB identity | Strings |
|---|---|---|
| U-Boot | `18d1:4ee0` (`CONFIG_USB_GADGET_VENDOR_NUM`/`PRODUCT_NUM`) | U-Boot gadget |
| Linux | `1d6b:0104` | manufacturer `denial-berlna`, product `berlna stage-1 diagnostics`, serial `berlna-diag` |

The gadget re-enumerates at the U-Boot → Linux handover, so the host may see a
disconnect and a new `/dev/ttyACM*` number. Distinguish the stages by the USB
identity, not by the tty name.

## Host requirements

- Linux with the `cdc_acm` driver (in-tree; check `lsmod | grep cdc_acm`).
- The user in the `dialout` group, or read access to the tty.
- **ModemManager must not probe the port.** It can send AT commands to a new
  ttyACM and disturb the console. It is inactive on the current host; confirm
  again before the trial (`systemctl is-active ModemManager`).
- No other terminal program holding the port. Only one reader.
- USB autosuspend can drop the link; keep the phone on an external port and
  watch for disconnects in the log.

## Logging tool

`scripts/host/acm-log.py` reads the port, timestamps every line, and writes a
private log outside the repository. It refuses a log path inside the working
tree and never writes to the phone.

```sh
scripts/host/acm-log.py --list
scripts/host/acm-log.py --log /path/outside/repo/acm-firstboot.log --reconnect
scripts/host/acm-log.py --log /path/outside/repo/acm.log --reconnect --forward-stdin
```

`--forward-stdin` makes the logger interactive: typed input goes to the port
and is recorded in the log as `>>>` lines, so the read-only diagnostics are
captured with the device output.

`--reconnect` follows the handover to the new tty. `--idle-timeout` (default
900 s) stops an unattended capture. The log starts with the device and USB ID
and records disconnects.

If an interactive session is needed, use a second terminal only after the
logger is stopped; the owner must agree to any typed command in advance.

## Required host kernel USB monitoring

The ACM logger only sees a port that enumerates. Run an independent host kernel
monitor in a second terminal for the whole attempt (including fastboot and the
post-reset checks):

```sh
journalctl -k -f -o short-iso | tee "$HOME/denial-berlna-logs/host-kernel-$(date -u +%Y%m%dT%H%M%SZ).log"
```

It records fastboot connect/disconnect, every `new ... USB device` and
`idVendor` line, and any xHCI/PHY errors even when no ACM port appears. Both the
ACM logger and this host kernel log are required for the diagnostic attempt; a
missing enumeration line in the kernel log proves no gadget reached the host.

## Persistent pstore/ramoops after reset

Stock Android reserves `0xae000000+0xc0000` for ramoops through the berlna DTBO
overlay and does not clear it on a `hardware_reset` boot (see
[Phase 5D results](../reports/phase-5d-first-boot-results.md) §5 and
[Phase 5E progress](../reports/phase-5e-progress.md)). The diagnostic initramfs
mounts pstore read-only and writes `BERLNA-DIAG` markers to `/dev/kmsg`
(`console-ramoops-0`) and `/dev/pmsg0` (`pmsg-ramoops-0`). After a reset, read
`/sys/fs/pstore` read-only (root, separate owner approval) before anything
else; `dmesg-ramoops-0/1` hold oops/panic dumps. If the reset reason is
`kernel_panic`, `hw_warmreset`, `watchdog` or `pmic_watchdog`, Motorola's vendor
`apanic` services may copy records to `/data/vendor/dontpanic/` and the `kpan`
path; on `hardware_reset` those services do not run. The stock layout is two
`0x20000` dmesg zones, `0x40000` console and `0x40000` pmsg (`record-size
0x3f800` rounds down to `0x20000` in the kernel).

## Markers and what to record

Expected order (from `initramfs/init`):

1. `KERNEL-OK <release> on '<model>'`
2. `soc_id ... machine ...`, `cpus ... memtotal ...`
3. `USB-OK acm on ttyGS0 (udc=... functions=ACM)` or `USB-FAIL <reason>`
4. `USB-CONFIGURED host enumerated the gadget` (or `USB-WAITING ... 120s`)
5. `SHELL-READY ttyGS0 (USB ACM)`
6. `DIAG-SUMMARY errors=<n>` and any `error:` lines

The shell starts only after the host enumerates, and the init replays the
marker history to the tty at that point. If the terminal looks blank, press
Enter once to get a prompt, then `cat /run/markers` (or
`dmesg | grep BERLNA-DIAG`) shows the stages that ran before USB was ready.

Record for each: wall-clock time, which stage's USB ID was present, and the
exact marker text. A missing marker localizes the failure; a wrong USB ID means
the wrong stage.

## Privacy

Keep the log outside the repository and treat it as private. The diagnostic
report is designed without serial numbers, IMEI or MAC addresses, but the log
also contains kernel messages; review before sharing. Do not attach it to an
issue or commit it.
