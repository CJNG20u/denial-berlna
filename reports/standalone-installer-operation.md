# Physical installer qualification · exact approval request

**Status: pending re-review of this corrected candidate and fresh owner approval. No device
access, boot, activation, flash or persistent write is authorized by this
file.** Target is the privately identified XT2141-2 RETUS berlna slot A.
The owner has accepted permanent loss of Android and userdata; the other
76 partitions (including boot_a) and both GPTs must remain unchanged for this
userdata-only operation.

## Exact operation

This request covers one manually entered fastboot session, one `fastboot boot`
of the private candidate, **and the persistent rewrite of the logical
237,371,371,520-byte userdata target performed by that boot**. The boot is
RAM-only; the install is destructive to Android/userdata as accepted by the
owner and preserves all other 76 partitions (including boot_a) and both GPTs.
`../denial-berlna-out/UNSAFE-standalone-installer/installer.img`
(29,745,152 bytes, SHA-256
`36594db023b6aa3c1ea1b0c33444a7b6244b3477b13c413ae7cdcbc49108e096`).
The package pins the physical confinement kernel, installer and thermal
witness; its component hashes are in its `SHA256SUMS` (`payload.itb`
`4fdd628d...`, `kernel.gz` `c4dd8145...`, `payload.dtb` `6fe2f85c...`,
`cmdline` `233e585c...`, `ramdisk.cpio.zst` `20be0b0e...`). The kernel
cmdline carries the exact gate token that enables `/dev/berlna_physical`;
without that token the device is absent and all writes remain denied. The
installer repeats complete six-LUN binding verification while holding the
exclusive userdata descriptor and binds that same descriptor and reset
epoch into the arm ioctl.

Inside the RAM initramfs, `inspect-ufs` verifies all six mirrored GPTs,
the userdata UUID and target geometry before any network or write.
`thermal-witness` starts the eight-zone heartbeat before the installer
arms the session. The installer streams only the pinned 45-byte frame
table and dense authenticated stream from host NCM address
`172.16.42.2:8080` (`scripts/host/standalone_install.py` serving the
verified store `standalone-store.i5yK3B33`), writes only the exact
userdata interval `[3903744, 61855739)` through the bounded kernel
window, flushes, verifies every readback frame, and powers off. No
`fastboot flash`, erase, format, slot change, reboot, ADB, mount, shell,
Android restoration or partition-table action is part of this request.

Host command during boot (separate terminal, exclusive host USB):
`python3 -I -B scripts/host/standalone_install.py ../denial-berlna-out/standalone-store.i5yK3B33 --bind 172.16.42.2 --port 8080`.
The host serves only `/table` and `/stream`, checks the pinned table and
wire digests, and never opens a device.

## Preconditions and approval required

1. Independent read-only verification of the complete candidate and
   source commit is recorded under `reports/` (Codex CLI or authorized
   Kimi separate-model session per `AGENTS.md`).
2. All applicable full-recovery/§7 readiness items are satisfied and
   recorded; this request does not claim §7 closure. In particular the
   owner must resolve/record the still-open exact stock-build boot,
   rollback evidence, forced-reset timing, independent rescue and
   operator/signature items before a persistent operation is executed.
3. Owner signs a private approval record outside Git binding this exact
   `installer.img` hash, one `fastboot boot`, the persistent userdata
   rewrite, the host server and the protected partitions. The embedded
   gate token is only an activation interlock compiled into this candidate,
   not an owner signature; exclusive artifact custody and the separate
   signed owner approval remain required. Any artifact or host change
   requires fresh approval.
4. Fresh read-only preflight: private identity/build/slot-A/unlocked
   state, battery >60 % below 40 °C, charger ≤30.5 °C, XO ≤30 °C, cool
   gate, exclusive USB host, known-good cable, owner present with Power
   recovery available, one manual bootloader entry, and no competing
   USB/ACM/serial consumer.
5. One attempt only. No retry, no automatic fallback, no Android
   restoration, and no unrelated commands.

## Timing and limits

- Kernel bounded session: maximum 3600 s from arm; 4 MiB maximum
  request; exact userdata range only; thermal witness must be ≤3 s old; a timer revokes the session on
  heartbeat loss and any refusal, stale thermal, reset/error, unsupported
  operation or rejected flush latches it closed. Clean disarm before
  completion supports interruption recovery; the packaged init still makes
  one attempt and stops on any installer failure.
- Init wall-clock abort: 4500 s, after which the guest powers off.
- Thermal ceilings reused from the qualification guard: board zones
  10.24–40.96 °C, `pm7325-thermal` 37 °C, battery 10–<40 °C, GPU zones
  10–<55 °C, and four strictly rising GPU samples abort; witness stops
  → installer is killed and guest stops.
- Duration model (Assumption; no physical write throughput measured):
  logical 237.37 GB at 100–400 MB/s is 9.9–39.6 min; readback at
  200–400 MB/s is 9.9–19.8 min; 2.284 GB authenticated wire traffic is
  about 46–114 s at 20–50 MB/s; expected total about 20.5–61.3 min. The
  3600 s write session and 4500 s init deadline bound the worst case.
- The host captures the ACM/serial and server logs privately; no separate
  packaged automated kernel-message classifier is claimed. Require the
  owner/operator to stop immediately on any unexpected kernel/UFS/thermal/
  transport message, protected-partition access report, wrong identity/
  UUID, host log gap, or owner decision. Owner unplug/forced reset/Power
  recovery is the return path; the host has no write authority. The guest
  init kills the installer if the witness exits and stops on installer
  error or its early wall-clock watchdog.

## Post-run evidence required

Require `P10 INSTALL verified`, `P10 INSTALL STATUS 0`, verified every
readback frame, clean guest poweroff (kernel `admission-complete` alone is
only admission accounting, not durable success), full private host log replay,
unchanged six GPTs and protected target identities if separately read
under a later authorization, and owner confirmation of return/fastboot
availability. A failed or incomplete stream leaves only userdata
possibly partial; stop, preserve logs and require fresh approval before
any restart. The preserved escape image and private backup inventory are
not modified by this operation.
