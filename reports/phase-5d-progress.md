# Phase 5D progress — first controlled physical boot preparation

Baseline: `5f03dc5` (Phase 5C, CI green). **No device interaction was
performed in this phase.** The phone was not touched; no ADB, fastboot, reboot,
flash, partition write, firmware upgrade or slot change was executed.

## 1. Artifact verification

| Check | Result |
|---|---|
| SHA-256 of `chainload-boot-UNSAFE.img` | `ed6300fdf6d54926b5d6c650e121c9ec2ce69b6d146f4ed570978b215116bbba` — matches the Phase 5C pin |
| Size | 19,456,000 bytes |
| Initramfs inside the image | extracted from the FIT and unpacked: contains `flush_markers`, `start_shell` and `/run/usb-ready`, i.e. the Phase 5C marker-replay fix |
| Boot image | v3, kernel slot = U-Boot, ramdisk slot = FIT; the Phase 5C audit still applies |

The artifact the owner will boot is the independently reviewed one.

## 2. Phase 5C conditions, one by one

| Phase 5C condition | How Phase 5D satisfies it |
|---|---|
| Written authorization for one RAM-only boot of the pinned image | runbook §11 approval record, OP-1…OP-4, each separate |
| Owner accepts residual hardware risk, no blankflash, one-way 17-12 | runbook §9 disclosure, read before OP-1 |
| Battery threshold, logger, ModemManager stopped, private log | runbook §1–2, checked before OP-1 |
| Forced-restart method agreed | runbook §7, Verizon wording, owner performs |
| Abort on rejection/silence/wrong identity/resets/heat/block device | runbook §6 |
| Read-only Android verification, no troubleshooting flash | runbook §8 |

## 3. Host prerequisites (checked, host-only)

- Shell: **fish 4.9.3** is the owner's shell. The runbook now gives fish and
  bash variants and no longer sources the Bash-only `scripts/lib.sh`; it
  computes `OUT_DIR` from the repository path in either shell.
- Tools: fastboot 37.0.0p1, adb 1.0.41, Python 3.14.8, GNU coreutils sha256sum.
- ModemManager: inactive. Disk: 366 GiB free. Private log directory
  `$HOME/denial-berlna-logs` created.
- **Serial access gap:** `/dev/ttyACM*` will be `root:uucp` mode `0660` and the
  owner is not in `uucp`. The logger will fail with EACCES unless the owner
  adds the group (`sudo usermod -aG uucp "$USER"`, then a new terminal or
  `newgrp uucp`) or runs it with `sudo`. Both are in the runbook.
- **Fastboot access:** no `android-udev` rules are installed, but systemd's
  `70-uaccess.rules` tags ADB/fastboot interfaces (`ID_DEBUG_APPLIANCE`) with
  `uaccess`, and the connected phone already has a user ACL on its USB node.
  `fastboot` should work as the user on this local seat; the runbook gives
  `sudo fastboot` as the fallback.
- No `/dev/ttyACM*` exists yet (expected until the Linux gadget runs).
- The phone is enumerated in Android mode (`22b8:2e76`). No command was sent
  to it.

## 4. Host tooling

`scripts/host/acm-log.py` now supports `--forward-stdin`: the owner can type
the read-only diagnostics into the same terminal while every line is
timestamped in the private log; input is recorded as `>>>` lines. The tool
refuses log paths inside the repository and follows the U-Boot → Linux
handover with `--reconnect`. Five PTY-based tests pass (formatting, refusal,
no-device path, forwarding).

`fastboot` and `adb` are present on the host; ModemManager is inactive.

## 5. Runbook

[docs/first-boot-runbook.md](../docs/first-boot-runbook.md) contains the exact
owner-operated commands in order, expected output, timeouts, abort conditions,
the forced restart, the post-experiment read-only Android checks, the recovery
disclosure and the approval record. It authorizes nothing and the agent
executes none of it.

## 6. Gate status

| Gate | Status |
|---|---|
| Host preflight | **GO** |
| Image identity | **Verified** (hash + embedded fix) |
| Storage isolation / memory guards | **Unchanged** |
| Recovery readiness | **NO-GO** |
| First temporary boot | **Prepared; awaiting per-operation owner approval** |
| Persistent install / Phase 5 bring-up | **NO-GO** |

No safety gate was weakened. The recovery gate remains closed; the owner's
approval is authority to attempt one RAM-only boot, not evidence of recovery
capability.

## 7. Owner decisions

0. Host preparation: add the owner to `uucp` (recommended) or plan to run the
   logger under `sudo`; optionally install `android-udev` if `fastboot` as the
   user reports no permissions.
1. Approve **OP-1** (reboot to bootloader).
2. Approve **OP-2** (one `fastboot boot` of the pinned image).
3. Approve **OP-3** (return to Android), only if needed.
4. Approve **OP-4** (read-only ADB verification).

Each is a separate operation on the physical device. The owner executes them
manually after reviewing the runbook.
