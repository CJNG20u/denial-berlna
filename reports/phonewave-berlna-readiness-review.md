# Phonewave RAM-only boot · focused readiness review and approval request

**Status: revised after the independent Codex CLI review of 15fcba6; ready for
delta re-review and fresh written owner approval of one exact RAM-only boot.
Not approved; no device access, boot, flash, mount or write has been performed
or is authorized by this file.** This is the lead operation plan, not the
independent reviewer approval required by `AGENTS.md` and not an owner
signature.

The previous candidate package is preserved as
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot-3203059/`.
The current package is
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/`. The boot image
itself is unchanged from the independently reviewed 15fcba6 candidate; only
the pinned host monitor bundle and this operation plan changed.

## Candidate identity

Kernel `Image` (`a7ec7722…`), `kernel.gz` (`382a1a70…`), payload DTB
(`c73ebc9f…`, only `/chosen/bootargs` differs from r6) and U-Boot
(`0f403ed2…`) are byte-identical to the r6 chainloader inputs.

| Package artifact | Bytes | SHA-256 |
|---|---:|---|
| `phonewave-berlna-boot-UNSAFE.img` | 46,313,472 | `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577` |
| `payload.itb` | 31,136,621 | `1eafab42d5abd95c6d4d654d76e05819e2f92e073edf082896785a979b91670a` |
| `payload.dtb` | 134,628 | `c73ebc9f8ebd518ac29b812d40ee2ddcba475d4a64ee5c6a6faea23d598faae8` |
| `ramdisk.cpio.lz4` | 12,878,378 | `bbd7a2cbaa373d309645d6f8de5484086727404071be9f62b904b9b4a70195e7` |
| `ramdisk.cpio` | 23,268,864 | `c484eef3ba480a7e0df2c97f27f3572014399a464badedaefd1704aeff1cafdf` |
| `tail.erofs` | 14,249,984 | `46ddf69bd13f74e2ba023717ca6540358bcada0e2db449c0a13fca9d2aa5c194` |
| `contract.log` | 1,487 | `3f478e08684dcdb9900c7e2354228d7f5ad881dc1c04c62477ef26f1959d68d9` |
| `monitor/SHA256SUMS` | 237 | `b3b048ca7357191827035898034139e0bdde5d9015a6b5bd18ef511d408d1f6a` |
| `monitor/monitor.py` | — | `b5a5276c5befb5e5490822cf6172a06d0e0b757be6409e7c47248a2862c09cdb` |
| `hook/phonewave-init` | 8,689 | `cb2ea7d0b2dcfadfeec539643d907e1d1d84c14ab0fc86faae18e3bb3a795d1d` |

The package `SHA256SUMS` digest is
`4780374e10435bed97a4cde849ed3c86b02a67879e8e2b3b21f3bf9c4561ce35`.
The monitor bundle keeps the pinned `phase9_events.py` (`e0287a84…`) and
`acm-log.py` (`2cd8675a…`) and replaces `monitor.py` with the bounded rescue
qualification monitor described below.

## 1. Read-only storage confirmation

**Verified from the preserved r6 source and final config.** The candidate uses
the unchanged discovery kernel:

- `drivers/scsi/sd.c` `sd_read_write_protect_flag()` forces
  `sdkp->write_prot = 1` and `set_disk_ro(sdkp->disk, 1)` for every SCSI disk;
  it runs during `sd_revalidate_disk()`, including first disk discovery. Boot
  #24 already verified both parent and partition `ro=1` for userdata on this
  kernel and DTB.
- `drivers/ufs/core/ufshcd.c` rejects every non-whitelisted SCSI CDB in
  `ufshcd_queuecommand()` with `DATA_PROTECT`, and rejects every UFS device
  command except the read-only query opcodes or the narrowly allowed
  `FDeviceInit` flag with `-EPERM`, before submission. The compile assertions
  and final config exclude `SCSI_UFS_BSG`, `SCSI_UFS_CRYPTO`, `RPMB`,
  `BLK_DEV_BSG`, `CHR_DEV_SG`, `DEVMEM`, `KEXEC` and `KEXEC_FILE`.
- The automatic root-detection ext4 mount is read-only. Stock `/data` is f2fs,
  so this fails without a write; even a dirty ext4 image cannot replay its
  journal through a read-only block device. The rescue fastboot binary contains
  write commands, but storage writes are blocked by the read-only block device
  and the UFS CDB filter.
- The operator scope permits only the automatic early-userspace actions listed
  in §5 plus `fastboot boot` and the four read-only `getvar` queries; no manual
  flash, erase, format, slot change, write, mount, pstore, root or ADB reboot
  is in scope.

## 2. Thermal monitoring, USB recovery and emergency reboot

The boot image carries the minimal ramdisk hook introduced for the 15fcba6
candidate; it is unchanged here. It reuses the reviewed
`tools/boot-watch/boot-watch` and `tools/boot-watch/poweroff` helpers plus a
small `tools/phonewave/phonewave-watch` bridge behind exactly one added init
line: `+/usr/lib/berlna/phonewave-watch >/dev/null 2>&1 &`. All official
binaries and firmware additions are unchanged.

The DTB has 32 thermal-zone nodes with passive/critical trips, the ADC board
thermistors have 45/60 °C-equivalent passive/critical trips, and the kernel has
`CONFIG_QCOM_TSENS=y` and `CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS=5000`.
The watch samples every thermal zone each second and forwards kernel watch
records. BusyBox provides `reboot`, `poweroff`, `halt`, `sh`, `sleep`, `ip`
and the marker tooling.

The `/sbin/poweroff` wrapper logs the kernel thermal/hardware-protection state,
attempts diagnostic output that may block only up to its bounded writes, then
sleeps one second and calls `/bin/busybox poweroff -f`. The independent kernel
`thermal_emergency_poweroff`/`__hw_protection_trigger` forced-poweroff delay
of 5 s remains the backstop. This is a diagnostic delay, not instantaneous
poweroff.

The host monitor bundle (`scripts/host/phonewave_monitor.py`) now enforces the
rescue qualification rather than a fixed delay alone:

- It sends the fixed sysfs PROBE 0.25 s after the wrapper's `SHELL-READY` hint,
  but does not accept that hint as actual shell readiness. Valid `P9BAT`/`P9MAP`
  /`P9END` output proves command execution; `P9MAP` requires LUN 4 geometry,
  `PARTNAME=userdata`, `PARTN=27`, valid `PARTUUID`, and both parent and
  partition `ro=1`. If no valid shell response arrives within 4 s of the probe,
  the monitor exits without sending an unverified return command and requires
  owner Power recovery.
- At Linux ACM open it starts a bounded worker for the four read-only rescue
  queries, in identity-first order: `denial-install` must return
  `denial-install: yes` before the worker accepts `product: Motorola Edge
  (2021)`, `partition-size:userdata: 0x37446fb000` and
  `max-download-size: 0x40000000`. Each command has a 0.75 s timeout; the
  worker kills its process group on timeout, abort, return, disconnect or
  deadline and never starts another query after return or disconnect.
- It requires owner visual confirmation: a fresh `owner.ok` file containing
  exactly `SCREEN-OK`, created after the handoff line. A wrong, symlinked or
  pre-handoff file aborts qualification.
- The three-second observation window begins only when valid `P9BAT` output
  proves the shell executed the probe. Fastboot queries run concurrently from
  Linux ACM open, so they normally finish before the window starts; a test
  with 0.4 s per-query delay confirms they fit within the window. At
  `shell_ready + 3.0 s` the monitor requires all queries, owner confirmation,
  shell probe, ext4 event, two supply notices, 35 ordered denials, kernel-watch
  header, and valid thermal samples; otherwise it marks missing evidence and
  returns an aborted result. The one expected ext4 probe line may arrive before
  or after P9END but before return; duplicate/unrelated/late filesystem events
  still abort. Any `POWEROFF-REQUEST` or `HARDWARE PROTECTION` marker aborts.
- On success the monitor writes a session-bound
  `rescue-qualification.txt` (handoff session ISO plus the four verified query
  values and `owner-screen=confirmed`) atomically, prints the result, and sends
  `reboot -f` through the ACM command FIFO. It then requires the shell echo or
  `Rebooting.` confirmation and the single disconnect; replay checks all log
  evidence plus the qualification and owner files against the same handoff
  session.

**Verified host/QEMU:** `python3 -I -B tests/test-phonewave-monitor.py` passes
the isolated PTY lifecycle for normal, delayed-shell, delayed-ext4 and
0.4 s-per-query cases; rejects missing fastboot, incomplete/wrong query,
missing identity, query timeout, thermal abort, bad/missing owner confirmation,
unconfirmed return and shell timeout; and passes replay with fail-closed
mutations for missing/duplicate/wrong ext4, wrong LUN/RO/PARTNAME, thermal
bounds, missing denial, late RTC error, poweroff marker, trailing capture,
unconfirmed return and missing/altered qualification or owner evidence. The
final ramdisk in QEMU reached `KERNEL-OK`, `DIAG-SUMMARY`, `WATCH-START` and
`THERM` markers, entered Phonewave rescue, and registered FunctionFS with
fastboot descriptors read (`../denial-berlna-out/phonewave-berlna/qemu-rescue-final.log`)
without a panic. **Assumption / physical check:** actual USB enumeration of
the ACM+ECM+FFS gadget, `/dev/fb0` rescue drawing, host fastboot query responses
and response timing, physical thermal-zone values and emergency reboot remain
physical checks in the proposed operation.

## 3. FIT and appended EROFS tail memory placement

**Verified host-only.** `scripts/firmware/memory_contract.py` passed as
`GUARDED` with the final FIT (31,136,621 bytes / `0x1db1b6d`) and ramdisk
(12,878,378 bytes), unchanged kernel/U-Boot/DTB and the pinned runtime
relocation guard. The placement plan keeps `loadaddr`/`kernel_addr_r` at
`0x266400000`, `ramdisk_addr_r` at `0x25e400000`, `fit-copy` at `0x257c00000`,
and the relocated DTB at `0xb96dc000`; the larger FIT still fits its LMB
buffer and avoids the ABL reservations and initrd range. The EROFS tail is
page-aligned after the v3 ramdisk at `0x1e94000` (total 46,313,472 bytes,
below the 96 MiB boot slot); U-Boot extracts the FIT images and sets
`berlna_rd_size` from the extracted ramdisk, so the tail is not a U-Boot
memory buffer. **Assumption:** Motorola ABL accepts the trailing bytes after
the v3 ramdisk on the physical RAM boot; this is part of the proposed boot
check. On a RAM-only boot the tail is not on the stock `boot` partition;
rescue runs before `modules()`, and probe-time firmware is in the ramdisk.

## 4. Minimum changes for writable userdata in normal standalone operation

The r6 read-only policy is enforced in the kernel source, not userspace, so a
writable standalone build needs one new kernel `Image` from the same
linux-perpetua base and config, with only these storage-policy reversions:

1. In `drivers/ufs/core/ufshcd.c`, remove the `discovery.h` include and
   compile assertions and the discovery CDB/query filter calls in
   `ufshcd_queuecommand()` and `ufshcd_exec_dev_cmd()`; do not copy
   `kernel/phase9/discovery.h` into the build.
2. In `drivers/scsi/sd.c`, restore the upstream
   `sd_read_write_protect_flag()` body so `write_prot` comes from Mode Sense
   rather than being forced to 1.
3. Optional for normal power management: restore
   `hba->caps |= UFSHCD_CAP_RPM_AUTOSUSPEND;` in
   `drivers/ufs/host/ufs-qcom.c`.

No config change is required for writable ext4 userdata: `SCSI_UFSHCD`,
`SCSI_UFSHCD_PLATFORM`, `SCSI_UFS_QCOM`, `PHY_QCOM_QMP_UFS`, `BLK_DEV_SD`,
ext4/f2fs and EROFS are already enabled; leaving BSG/SG/RPMB/DEVMEM/KEXEC
disabled is sufficient and preferable. The universal Phonewave ext4 root with
`x-systemd.growfs` needs no early-userspace change; the existing read-only
ext4 root-detection mount will succeed on a clean installed image before
systemd remounts it writable. Do not rebuild the kernel for this RAM-only
review; the writable variant is a separate later artifact and gate.

## 5. Exact proposed RAM-only operation for owner approval

**Target:** Motorola Edge (2021) XT2141-2 RETUS `berlna`, installed Android
`T1RM33.1-110-17-8-2` slot A (confirm fresh in preflight).
**Scope:** one temporary RAM-only boot of the exact candidate above solely to
qualify Phonewave rescue display, USB recovery interface and safe return;
one attempt only. No persistent operation is requested.

**Automatic candidate behavior authorized by booting this exact artifact:**
Phonewave init mounts procfs, sysfs, devtmpfs, tmpfs `/run`, configfs and
FunctionFS; attempts the read-only ext4 root-detection probe on discovered
partitions (including reading its superblock/journal metadata), attempts a
read-only pstore mount in rescue, starts the ACM/ECM/FunctionFS gadget,
Dropbear, the privileged ACM shell and the rescue fastboot process; the ramdisk
monitor writes RAM `/run`, `/dev/kmsg`, `/dev/ttyGS0` and scans procfs/sysfs.
These are intended automatic actions of the exact candidate, not additional
operator actions, and no block storage can be written under the r6 policy.

**Prohibited additional operator actions:** no manual `fastboot flash`, erase,
format, rescue write, slot change, mount, filesystem/partition-content read
(other than the automatic read-only ext4 probe), root, pstore, ADB reboot,
retry or unrelated command.

**Exact artifact and command (proposed; do not run without written approval):**

- Artifact: `../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/phonewave-berlna-boot-UNSAFE.img`
  (46,313,472 bytes, SHA-256
  `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577`).
- One proposed host command, from the repository root, after the owner
  manually enters fastboot and the host capture/monitor are armed:
  `fastboot boot ../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/phonewave-berlna-boot-UNSAFE.img`.

**Exact host orchestration contract:**

1. Verify the package `SHA256SUMS` digest
   `4780374e10435bed97a4cde849ed3c86b02a67879e8e2b3b21f3bf9c4561ce35`
   and monitor `SHA256SUMS`
   `b3b048ca7357191827035898034139e0bdde5d9015a6b5bd18ef511d408d1f6a`.
   Run `python3 -I -B tests/test-phonewave-monitor.py` from the repository as
   the host rehearsal. Confirm `fastboot --version` is the expected host tool
   (37.0.0p1 recorded in preflight) and no competing ACM/serial/fastboot
   consumer exists.
2. Create a fresh owner-only private capture directory `CAPTURE` outside the
   repository and bundle; it must not already contain `owner.ok` or
   `rescue-qualification.txt`. Keep stdout/stderr private.
3. Perform the fresh read-only Android preflight (identity/build,
   boot-complete, unlocked/orange, slot A, HAB/vbmeta, battery health/level,
   charger ≤30.5 °C, XO ≤30.0 °C, cool gate); confirm owner presence, known-good
   cable and physical Power recovery.
4. From the verified package `monitor/` directory arm the logged capture before
   transfer:
   `python3 -I -B acm-log.py --phase9 --reconnect --log "$CAPTURE/acm.log" --cmd-fifo "$CAPTURE/acm.cmd"`.
   Require the phase9 header and ready FIFO. In a separate terminal prepare the
   owner confirmation command (do not run it to completion until the rescue
   screen is visible):
   `read -r answer && [ "$answer" = SCREEN-OK ] && printf 'SCREEN-OK\n' > "$CAPTURE/owner.ok"`.
5. Run the single `fastboot boot` transfer above once. At the moment the
   bootloader fastboot USB device disconnects, record the monotonic disconnect
   baseline from the host kernel journal/tool (`$DISCONNECT`), then immediately
   start the monitor from the verified `monitor/` directory:
   `python3 -I -B monitor.py "$CAPTURE" "$DISCONNECT"`.
   Require `armed`; the monitor reads the already-armed capture from its start
   and processes the handoff/Linux lines from the beginning. Do not transfer a
   second time.
6. Monitor behavior: the query worker runs the four read-only queries with
   bounded timeouts and identity-first validation as soon as Linux ACM appears;
   the shell probe proves command execution independently; the monitor launches
   `reboot -f` only after a verified shell response, never through an
   unverified console. After the rescue screen appears, the owner types
   `SCREEN-OK`; the monitor requires that file, all four queries and all
   log/thermal evidence before the three-second observation window from actual
   shell readiness expires. If any item is missing or wrong at that deadline,
   or on any error/abort, the monitor stops pending queries, sends an abort
   return through the verified shell and rejects the attempt.
7. Limits without relaxation: one attempt; charger ≤30.5 °C, XO ≤30.0 °C,
   battery above 60% and below 40 °C, eight valid thermal zones, reviewed
   GPU/rising-temperature and ADC/PM7325 checks, 20-second handoff window,
   return target by 55 seconds after handoff, 60-second operator deadline.
   Immediate return on result, refusal, unexpected storage/RTC/filesystem
   event, thermal/battery violation, warning, console loss or missing evidence;
   owner Power key fallback if the console or return is not confirmed. No
   retry, manual FIFO input except the monitor's own command, or peripheral
   troubleshooting.
8. After return require the full private capture plus
   `rescue-qualification.txt` and `owner.ok` intact; replay with
   `python3 -I -B monitor.py "$CAPTURE" --replay` must pass (including same
   handoff session and query values). Then repeat read-only Android identity/
   build, boot-complete, slot A, vbmeta digest/size and battery health checks.
   Require owner confirmation of the rescue screen observation. Full
   restoration and recovery after ABL loss remain **NO-GO**.

## 6. Remaining limits

Remaining items are the physical checks above, required independent review of
the changed host monitor and operation plan, fresh owner approval, and the
separate writable-userdata/persistent-operation gates; no physical boot,
flash, erase, format, mount or storage write occurred.
