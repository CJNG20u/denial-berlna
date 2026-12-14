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
