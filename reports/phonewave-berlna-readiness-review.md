# Phonewave RAM-only boot · focused readiness review and approval request

**Status: ready to request the required independent review and fresh written
owner approval for one exact RAM-only boot. Not approved; no device access,
boot, flash, mount or write has been performed or is authorized by this file.**
This is a lead host-only review, not the independent reviewer approval required
by `AGENTS.md` and not an owner signature.

The previous candidate package is preserved as
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot-3203059/`.
The current package is
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/`.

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
| `monitor/SHA256SUMS` | 237 | `7c89b33fc22499a844c01dfc77c478d343b609de05c0fb946c0ed7be8f21cb0e` |
| `hook/phonewave-init` | 8,689 | `cb2ea7d0b2dcfadfeec539643d907e1d1d84c14ab0fc86faae18e3bb3a795d1d` |

The package `SHA256SUMS` digest is
`53a5a0bc34d9edd803c22b3cfb62074761f7019e854acc4ce254d52b4da95445`.
The pinned monitor bundle files match the same `monitor.py`, `phase9_events.py`
and `acm-log.py` sources used with boot #24, with the Phonewave adjustments
below.

## 1. Read-only storage confirmation

**Verified from the preserved r6 source and final config.** The candidate uses
the unchanged discovery kernel:

- `drivers/scsi/sd.c` `sd_read_write_protect_flag()` forces
  `sdkp->write_prot = 1` and `set_disk_ro(sdkp->disk, 1)` for every SCSI disk;
  this runs during `sd_revalidate_disk()`, including first disk discovery.
  Boot #24 already verified both parent and partition `ro=1` for userdata on
  this kernel and DTB.
- `drivers/ufs/core/ufshcd.c` rejects every non-whitelisted SCSI CDB in
  `ufshcd_queuecommand()` with `DATA_PROTECT`, and rejects every UFS device
  command except the read-only query opcodes or the narrowly allowed
  `FDeviceInit` flag with `-EPERM`, before composition/submission. The compile
  assertions and final config exclude `SCSI_UFS_BSG`, `SCSI_UFS_CRYPTO`, `RPMB`,
  `BLK_DEV_BSG`, `CHR_DEV_SG`, `DEVMEM`, `KEXEC` and `KEXEC_FILE`.
- The Phonewave init tries only a read-only ext4 mount on userdata for root
  detection. Stock `/data` is f2fs, so this fails without a write; even a
  dirty ext4 image cannot replay its journal through a read-only block device
  (`really_read_only` check in `ext4_load_and_init_journal`). The rescue
  fastboot process can open only the named partitions, and any write attempt
  is blocked by the read-only block device and the UFS CDB filter.
- The proposed operation issues only `fastboot boot` and read-only `getvar`
  queries; no `fastboot flash`, rescue write, mount, pstore, root or ADB reboot
  is part of it.

## 2. Thermal monitoring, USB recovery and emergency reboot

**Readiness blocker found and fixed without touching kernel, DTB or U-Boot.**
The published Phonewave early userspace alone did not emit the Phase 9
`boot-watch` markers, did not forward thermal samples to the ACM console, and
did not install the reviewed `/sbin/poweroff` wrapper in the kernel's helper
path. The existing monitor therefore could not verify thermal state and would
also reject the expected ext4 probe error on stock f2fs data.

The minimal delta in the adapted ramdisk is:

- Added `hook/phonewave-watch` (`cc583d80…`), a small background bridge started
  from the official init. It reads procfs/sysfs and `/dev/kmsg`; writes only
  RAM (`/run`), `/dev/kmsg` and the ACM tty; never mounts, reboots or touches
  storage. It emits the reviewed `KERNEL-OK`, `DIAG-SUMMARY`, USB-ready and
  `SHELL-READY` markers and starts the unchanged `hook/boot-watch`
  (`fa7cd68d…`).
- Added the unchanged reviewed `hook/poweroff` (`33cbfe3a…`) at
  `/sbin/poweroff`, so kernel thermal/hardware-protection `orderly_poweroff()`
  (PID 2) logs the thermal state and powers off immediately. The kernel's
  `CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS=5000` forced-poweroff fallback
  remains in place.
- Changed the published init by exactly one added line:
  `+/usr/lib/berlna/phonewave-watch >/dev/null 2>&1 &` (no removed lines; all
  official binaries and firmware additions unchanged).

The DTB has 32 thermal-zone nodes with passive/critical trips, the ADC board
thermistors have 45/60 °C-equivalent passive/critical trips, and the kernel has
`CONFIG_QCOM_TSENS=y` and `CONFIG_THERMAL_EMERGENCY_POWEROFF_DELAY_MS=5000`.
The existing `tools/boot-watch/boot-watch` samples every zone each second and
forwards kernel watch records. BusyBox in the published ramdisk provides
`reboot`, `poweroff`, `halt`, `sh`, `sleep`, `ip` and the marker tooling.

The new host monitor bundle (`scripts/host/phonewave_monitor.py`) reuses the
pinned #24 monitor/classifier/logger with three deliberate Phonewave changes:

- allows exactly one expected `EXT4-fs (sd[a-f]27): VFS: Can't find ext4
  filesystem` line from the read-only ext4 probe on f2fs stock userdata;
- completes on the fixed shell probe only after the two supply notices, the
  35 ordered denials, the ext4 probe, the kernel-watch header and valid
  thermal samples; and
- holds three seconds after shell readiness while continuing thermal
  monitoring so the rescue screen is visible before the monitored return.

Any other storage/filesystem warning, RTC error (expected around 10–11 s if the
boot is held), thermal gap/violation, invalid mapping, missing marker or
console loss returns immediately and rejects the attempt. The fixed probe
checks battery status and LUN 4 entry 27 sysfs geometry, partition name/UUID
and both parent and partition read-only flags (hardware WP0 remains the
separate shadow/inspector check, not this probe).

**Verified host/QEMU:** `python3 -I -B tests/test-phonewave-monitor.py` passed
the isolated PTY lifecycle, replay and fail-closed refusal cases. The final
ramdisk in QEMU reached `KERNEL-OK`, `DIAG-SUMMARY`, `WATCH-START` and `THERM`
markers, entered Phonewave rescue, and registered FunctionFS with fastboot
descriptors read (`../denial-berlna-out/phonewave-berlna/qemu-rescue-final.log`)
without a panic. **Assumption / physical check:** actual USB enumeration of
the ACM+ECM+FFS gadget, `/dev/fb0` rescue drawing, fastboot `getvar`
responses, physical thermal-zone values and emergency reboot remain physical
checks in the proposed operation.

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

**Exact artifact and command (proposed; do not run without written approval):**

- Artifact: `../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/phonewave-berlna-boot-UNSAFE.img`
  (46,313,472 bytes, SHA-256
  `ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577`).
- After the owner manually enters fastboot and arms the private capture and
  monitor, the single proposed host command, from the repository root, is:
  `fastboot boot ../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/phonewave-berlna-boot-UNSAFE.img`.
  The absolute path of that same package artifact is pinned by the private
  workspace; the image itself is the exact hash above.
- Read-only checks during rescue, allowed after fastboot reports
  `denial-install: yes`: `fastboot getvar product`,
  `fastboot getvar denial-install`, `fastboot getvar partition-size:userdata`,
  `fastboot getvar max-download-size`. Owner visually confirms the rescue
  screen (`Denial OS`, product, missing-system reason and install/SSH lines).
- No `fastboot flash`, erase, format, slot change, mount, partition content
  read, root, pstore, ADB reboot, retry or unrelated command is in scope.

**Review/control requirements before execution:** independent review of this
operation plan and artifact under `AGENTS.md`; fresh written owner approval
naming the exact artifact hash and one boot; private capture directory and
packaged monitor verified in `monitor/` with Python assertions; isolated
launch from that directory; exclusive host; known-good cable; owner present
with physical Power recovery; fresh read-only Android identity/build,
completed boot, unlocked/orange, slot A, HAB/vbmeta, battery health/level,
charger and XO cool gate, and no competing ACM/serial consumer. Reuse the
boot #20/#24 limits without relaxation: charger ≤30.5 °C, XO ≤30.0 °C,
battery above 60% and below 40 °C, eight valid thermal zones, reviewed
GPU/rising-temperature and ADC/PM7325 checks, 20-second handoff window,
return target by 55 seconds after handoff, 60-second operator deadline.
Immediate monitored return on result, refusal, unexpected storage/RTC/filesystem
event, thermal/battery violation, warning, console loss or missing evidence;
fallback is owner Power recovery. Replay the full private capture and require
Android completion, identity/build, slot A, vbmeta match and healthy battery
after return. Full restoration and recovery after ABL loss remain **NO-GO**.

## 6. Remaining limits

Host-side boot blockers in scope are resolved. Remaining items are the
physical checks above, required independent review, fresh owner approval, and
the separate writable-userdata/persistent-operation gates; no physical boot,
flash, erase, format, mount or storage write occurred.
