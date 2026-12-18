# Phonewave RAM-only boot · focused readiness review and approval request

**Status: revised after the independent Codex CLI reviews of 15fcba6,
d06dcfc, 03eda10, 5042e9f, 6130871, faefbff, fbd8f9f and 41e34d4; await fresh delta re-review before requesting
fresh written owner approval of one exact RAM-only boot. Not approved; no
device access, boot, flash, mount or write has been performed or is authorized
by this file.** This is the lead operation plan, not the
independent reviewer approval required by `AGENTS.md` and not an owner
signature.

The previous candidate package is preserved as
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot-3203059/`.
The current package is
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot-d3d0361f/`. The boot image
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
| `monitor/SHA256SUMS` | 237 | `623659ef2a395f28ce5671dd8aec6fd0d14783f4de58b7ecc0b5bde9f6a9dfe0` |
| `monitor/monitor.py` | — | `0839b6acfc3b2c23e8ae4b10fbb101158229feb3f158e0749fa25fd8feabba1c` |
| `hook/phonewave-init` | 8,689 | `cb2ea7d0b2dcfadfeec539643d907e1d1d84c14ab0fc86faae18e3bb3a795d1d` |

The package `SHA256SUMS` digest is
`be4521d76370c52657967177521e385faf6f31cfa33561af8ffaa1998f813b79`.
The monitor bundle keeps the pinned `phase9_events.py` (`e0287a84…`),
adds serial deadlines to `acm-log.py` (`d3d0361f…`) and replaces `monitor.py` with the bounded rescue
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

The `/sbin/poweroff` wrapper logs the kernel thermal/hardware-protection state
using ordinary shell diagnostic writes and redirections to `/dev/ttyGS0`
without an explicit userspace timeout; those writes may block for an
unspecified time. After them the script intends a one-second sleep and
`/bin/busybox poweroff -f`. The independent kernel
`thermal_emergency_poweroff`/`__hw_protection_trigger` forced-poweroff delay
of 5 s remains the backstop. This is not instantaneous poweroff.

The host monitor bundle (`scripts/host/phonewave_monitor.py`) enforces the
bounded rescue qualification and fail-closed emergency response:

- Any abort condition (thermal/storage/warning/hardware-protection/owner error)
  stops the query worker immediately and latches the first abort's
  contemporaneous shell-verification state before any later line in the same
  read is processed. If valid `P9BAT` output had already proven an interactive
  shell at that first abort, it sends `reboot -f` through the ACM FIFO; if no
  verified shell existed at the first abort, it prints the owner Power-recovery
  requirement and exits immediately without sending an unverified command. This
  applies before the readiness hint, between the hint and actual shell response,
  and to same-read warning-plus-response races.
- It sends the fixed sysfs PROBE 0.25 s after the wrapper's `SHELL-READY` hint,
  but does not accept that hint as actual shell readiness. Valid `P9BAT`/`P9MAP`
  /`P9END` output proves command execution; `P9MAP` requires LUN 4 geometry,
  `PARTNAME=userdata`, `PARTN=27`, valid `PARTUUID`, and both parent and
  partition `ro=1`. The 4 s shell-response timeout is evaluated before accepting
  any shell evidence and on both the live monotonic clock and the logged
  probe-dispatch/`P9BAT` timestamps. If no valid response arrives within 4 s of
  the probe, the monitor exits without sending an unverified return command and
  requires owner Power recovery. There is no hint-based missing-evidence
  deadline.
- At Linux ACM open it starts a bounded worker for the four read-only rescue
  queries, in identity-first order: `denial-install` must return exactly one
  `denial-install: yes` line before the worker accepts exactly one
  `product: Motorola Edge (2021)`, `partition-size:userdata: 0x37446fb000` and
  `max-download-size: 0x40000000`. The accepted host-tool output grammar is one
  exact `<name>: <expected>` response line (optionally with the standard
  `(bootloader) ` prefix), optional blank lines and at most one exact
  `Finished. Total time: <decimal>s` line; any extra, wrong, duplicate, wrongly
  prefixed, malformed or contradictory line, including failure markers in a
  timing line, is invalid for all four query names. Each command uses the
  worker's own monotonic clock, refreshed before launch, after spawning, after
  output collection and immediately before accepting or advancing identity; it
  rechecks the 0.75 s command deadline and both clocks of the absolute
  observation deadline before committing any intermediate or final response. A
  stale caller timestamp cannot extend either deadline. Timeout, abort, return,
  disconnect or expiry kills the process group even if its leader already
  exited, records cleanup failure, and never starts a query after return or
  disconnect. Empty success and malformed failures abort. Only the exact
  no-devices diagnostic (exit 1, optional final LF) permits another query
  after a nonzero exit.
- Owner visual confirmation must be a regular `owner.ok` containing exactly
  `SCREEN-OK` with an optional single LF, created atomically after the handoff line timestamp and no later
  than the observation deadline; a wrong, symlinked, pre-handoff, late or
  removed file aborts qualification. Owner metadata is obtained once through a
  single exception-safe validation helper that retains the validated mtime and
  rechecks file identity, size and mtime after reading; disappearance,
  replacement or metadata-read failure is routed through the normal latched
  abort and emergency-return decision rather than escaping the monitor. Fresh
  monotonic and wall-clock observation-window checks occur before and after the
  blocking owner-file read and before acceptance. The monitor revalidates the
  intact owner file and its mtime again after acceptance, after writing
  qualification evidence, immediately before success/return, and at disconnect.
- The three-second observation window begins only when valid `P9BAT` output
  proves actual shell execution; its deadline is `shell_ready + 3.0 s` both on
  the live monotonic clock and in the logged host timestamps. Fastboot queries
  run concurrently from Linux ACM open, so they normally finish before the
  window starts; tests cover 0.4 s per-query delays and a shell response
  3.2 s after probe dispatch. Before query launch, after process spawn/output
  collection and before any intermediate/final query acceptance, and before
  owner-evidence acceptance, the monitor checks both the live monotonic clock
  and the host wall clock against the absolute observation deadline; expiry on
  either clock terminates qualification work while preserving the verified
  shell's monitored return or owner Power recovery. New qualification evidence
  after either deadline (query start/completion, owner confirmation,
  ext4/probe/storage evidence) is rejected; continuing `THERM`/`WATCH` safety
  lines remain allowed. The single
  expected ext4 probe failure must name the same disk as the mapped userdata
  partition and may arrive before or after P9END but before return; duplicate,
  wrong-disk, unrelated or late filesystem events abort. Any
  `POWEROFF-REQUEST` or `HARDWARE PROTECTION` marker aborts. At the global
  return deadline, a verified shell latches a deadline abort and receives the
  monitored `reboot -f` return; without a verified shell the monitor exits to
  owner Power recovery without sending a command. At or past 60 seconds
  after handoff, owner Power recovery is mandatory even for a verified shell.
  Both clocks are checked before dispatch and again before the FIFO write.
  The logger latches the first handoff on both clocks. It refuses commands
  without that baseline and rechecks both limits at each serial write,
  including partial writes and retries after a blocked port.
- At query completion the monitor records the session, timestamp and results
  in an exclusive `queries.txt`. Live validation and replay require an exact
  match. An abort still consumes return confirmation and disconnect while
  permanently rejecting qualification.
- On success the monitor revalidates owner evidence, writes a session-bound
  `rescue-qualification.txt` atomically containing the handoff session,
  shell-ready timestamp, observation deadline, query-completion timestamp,
  owner mtime and four verified query values, and immediately reloads and
  validates its contents against the live session before declaring success.
  A qualification temporary file is deleted only if this invocation created it.
  An evidence-write or validation failure is recorded but cannot prevent the
  emergency return. Qualification timestamps are stored to six decimal places,
  and revalidation requires exact equality of the canonical six-decimal values
  and the owner file's canonical mtime; no extra tolerance beyond the recorded
  six-decimal serialization is accepted for integrity comparison. The monitor then sends
  `reboot -f` through the ACM FIFO, requires the shell echo or `Rebooting.`
  confirmation and the single disconnect, and revalidates qualification
  contents and intact owner evidence again at disconnect. Replay requires
  matching session, exact canonical shell-ready/deadline/owner/query timing,
  intact owner file with recorded mtime, full log evidence, a `>>> reboot -f`
  command timestamp within the inclusive millisecond-resolved dispatch window
  `[shell_ready_stamp + 2.999, shell_ready_stamp + 3.500]` s, and confirmation
  plus disconnect within 5.0 s (`+0.001` timestamp tolerance) of that
  return-command timestamp.
**Verified host/QEMU:** `python3 -I -B tests/test-phonewave-monitor.py` passes
the isolated PTY lifecycle for normal, delayed-shell (3.2 s after probe),
delayed-ext4 and 0.4 s-per-query cases; rejects incomplete/wrong query,
contradictory/missing identity, prefixed and malformed-timing contradictions
for every query name, stale caller timestamps at query acceptance and
observation deadline, expired query, query timeout, working-tool missing
FunctionFS, thermal abort, bad/late/missing/removed owner confirmation,
qualification write failure and 9 ms qualification/owner timestamp changes,
unconfirmed return, shell timeout, late shell response, global-deadline return
or owner-Power paths for verified/unverified shells, and abort before/after
the readiness hint or in the same read before/after shell evidence without
selecting the wrong response; verifies process-group cleanup for running and
already-exited leaders with surviving children, temporary-file cleanup
ownership, live qualification/owner tamper rejection, live monotonic and
wall-clock dual-deadline rejection, query launch/commit guard refusal after
window expiry, exception-safe owner metadata removal, inclusive
dispatch-boundary enforcement, confirmation timing, and replay with fail-closed mutations for
missing/duplicate/wrong-disk/late ext4, wrong LUN/RO/PARTNAME, thermal bounds,
missing denial, late RTC error, poweroff marker, trailing capture,
unconfirmed/premature/late return, delayed confirmation with fresh thermal
records, and missing/altered/stale qualification or owner evidence. The final ramdisk in
QEMU reached `KERNEL-OK`, `DIAG-SUMMARY`, `WATCH-START` and `THERM` markers,
entered Phonewave rescue, and registered FunctionFS with fastboot descriptors
read (`../denial-berlna-out/phonewave-berlna/qemu-rescue-final.log`) without a
panic. **Assumption / physical check:** actual USB enumeration of the
ACM+ECM+FFS gadget, `/dev/fb0` rescue drawing, host fastboot query responses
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
Phonewave init mounts procfs, sysfs, devtmpfs, tmpfs `/run`, configfs,
devpts and FunctionFS; attempts the read-only ext4 root-detection probe on
discovered partitions (including reading its superblock/journal metadata);
attempts `mount -t pstore pstore /sys/fs/pstore` in rescue without an explicit
`ro` option; starts the ACM/ECM/FunctionFS gadget, Dropbear, the privileged
ACM shell and the rescue fastboot process; the ramdisk monitor writes RAM
`/run`, `/dev/kmsg`, `/dev/ttyGS0` and scans procfs/sysfs. These are intended
automatic actions of the exact candidate, not additional operator actions, and
no block storage can be written under the r6 policy.

**Prohibited additional operator actions:** no manual `fastboot flash`, erase,
format, rescue write, slot change, mount, filesystem/partition-content read
(other than the automatic read-only ext4 probe), root, pstore, ADB reboot,
retry or unrelated command.

**Exact artifact and command (proposed; do not run without written approval):**

- Artifact: `../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot-d3d0361f/phonewave-berlna-boot-UNSAFE.img`
  (46,313,472 bytes, SHA-256
  `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577`).
- One proposed host command, from the repository root, after the owner
  manually enters fastboot and the logger is armed:
  `fastboot boot ../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot-d3d0361f/phonewave-berlna-boot-UNSAFE.img`.

**Exact host orchestration contract:**

1. Verify the package `SHA256SUMS` digest
   `be4521d76370c52657967177521e385faf6f31cfa33561af8ffaa1998f813b79`
   and monitor `SHA256SUMS`
   `623659ef2a395f28ce5671dd8aec6fd0d14783f4de58b7ecc0b5bde9f6a9dfe0`.
   Run `python3 -I -B tests/test-phonewave-monitor.py` from the repository as
   the host rehearsal. Confirm `fastboot --version` is the expected host tool
   (37.0.0p1 recorded in preflight) and no competing ACM/serial/fastboot
   consumer exists.
2. Create a fresh owner-only private capture directory `CAPTURE` outside the
   repository and bundle; it must not already contain `queries.txt`, `rescue-qualification.txt`
   or its temporary file. Keep stdout/stderr private. Do not pre-create
   `owner.ok`.
3. Perform the fresh read-only Android preflight (identity/build,
   boot-complete, unlocked/orange, slot A, HAB/vbmeta, battery health/level,
   charger ≤30.5 °C, XO ≤30.0 °C, cool gate); confirm owner presence, known-good
   cable and physical Power recovery.
4. Before transfer, from the verified package `monitor/` directory arm the
   logged capture (this is the only pre-transfer host process):
   `python3 -I -B acm-log.py --phase9 --reconnect --log "$CAPTURE/acm.log" --cmd-fifo "$CAPTURE/acm.cmd"`.
   Require the phase9 header and ready FIFO. In a separate terminal prepare the
   owner confirmation command, which publishes complete evidence atomically
   only after the owner sees the rescue screen and types `SCREEN-OK`:
   `read -r answer && [ "$answer" = SCREEN-OK ] && { printf 'SCREEN-OK\n' > "$CAPTURE/owner.ok.tmp" && mv -f "$CAPTURE/owner.ok.tmp" "$CAPTURE/owner.ok"; }`.
5. Run the single `fastboot boot` transfer above once. At the moment the
   bootloader fastboot USB device disconnects, record the monotonic disconnect
   baseline from the host kernel journal/tool (`$DISCONNECT`), then immediately
   start the monitor from the verified `monitor/` directory:
   `python3 -I -B monitor.py "$CAPTURE" "$DISCONNECT"`.
   Require `armed`; if monitor activation fails or does not become armed before
   the Linux session/qualification begins, do not accept a result, do not
   transfer again, and use owner Power recovery. The monitor reads the
   pre-armed capture from the beginning and accepts a fresh post-handoff
   `owner.ok` even if it was created while monitor startup was delayed.
6. Monitor behavior: the query worker runs the four read-only queries with
   identity-first exact-line validation, rejection of duplicate/contradictory/
   prefixed-extra/malformed-timing output and 0.75 s per-command deadlines
   evaluated with a fresh monotonic clock before launch, observation and
   acceptance; the shell probe proves command execution independently; the
   monitor launches `reboot -f` only after verified shell output, never through
   an unverified console. The owner confirmation file's allowed publication
   interval is after the handoff line timestamp through the three-second
   observation deadline measured from actual `P9BAT` shell readiness; it is
   published atomically and a late, wrong, removed or pre-handoff file aborts.
   The first abort in any read latches its contemporaneous shell-verification
   state: any error before a verified shell exits immediately and requires
   owner Power recovery; any error after a verified shell sends the monitored
   abort return and rejects the attempt. Owner-file metadata is obtained once
   through an exception-safe helper and disappearance/replacement/read failure
   routes to that same latched abort decision. The global return deadline uses
   the same verified-shell abort path. The 4 s shell-response timeout is
   enforced on fresh live monotonic and logged probe/P9BAT timestamps; the 3 s
   observation deadline is enforced on both fresh live monotonic and host
   wall-clock/logged timestamps before starting/accepting query work, before
   accepting owner evidence, and before accepting new evidence. Pending queries
   are killed on abort, return, disconnect or deadline and cannot attach to a
   later USB session.
7. Limits without relaxation: one attempt; charger ≤30.5 °C, XO ≤30.0 °C,
   battery above 60% and below 40 °C, eight valid thermal zones, reviewed
   GPU/rising-temperature and ADC/PM7325 checks, 20-second handoff window,
   return target by 55 seconds after handoff, 60-second operator deadline.
   The three-second observation window is retained; queries run concurrently
   from Linux ACM open and must complete by `shell_ready + 3.0 s`. The return
   command echo must occur within the inclusive millisecond-resolved window
   `shell_ready + 2.999 s` through `shell_ready + 3.500 s`, and confirmation
   plus disconnect within 5.0 s of the return-command timestamp.
   Immediate return on result, refusal, unexpected storage/RTC/filesystem
   event, thermal/battery violation, warning, console loss or missing evidence;
   owner Power key fallback if the console or return is not confirmed. No
   retry, manual FIFO input except the monitor's own command, or peripheral
   troubleshooting.
8. After return require the full private capture plus
   `queries.txt`, `rescue-qualification.txt` and `owner.ok` intact; replay with
   `python3 -I -B monitor.py "$CAPTURE" --replay` must pass, including the same
   handoff session, exact canonical shell-ready/deadline/query/owner timing,
   recorded owner mtime, query values, validated qualification contents, a
   monitored `>>> reboot -f` command within the inclusive dispatch bound and
   confirmation/disconnect within 5.0 s. Then repeat read-only Android identity/build, boot-complete,
   slot A, vbmeta digest/size and battery health checks. Require owner
   confirmation of the rescue screen observation. Full restoration and recovery
   after ABL loss remain **NO-GO**.

## 6. Remaining limits

Remaining items are the physical checks above, required independent review of
the changed host monitor and operation plan, fresh owner approval, and the
separate writable-userdata/persistent-operation gates; no physical boot,
flash, erase, format, mount or storage write occurred.
