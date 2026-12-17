# Physical installer qualification · exact approval request

**Status: pending independent review and fresh owner approval. No device
access, boot, activation, flash or persistent write is authorized by this
file.** Target is the privately identified XT2141-2 RETUS berlna slot A.
The owner has accepted permanent loss of Android and userdata; the other
75 partitions and both GPTs must remain unchanged.

## Exact operation

One manually entered fastboot session and one `fastboot boot` of the
private candidate `../denial-berlna-out/UNSAFE-standalone-installer/installer.img`
(29,732,864 bytes, SHA-256
`cf0f5771476576fd3faa544768780b1ae176892b608468e0e0054888fc2ad96d`).
The package pins the physical confinement kernel, installer and thermal
witness; its component hashes are in its `SHA256SUMS` (`payload.itb`
`5262a6db...`, `kernel.gz` `083dedd1...`, `payload.dtb` `6fe2f85c...`,
`cmdline` `233e585c...`, `ramdisk.cpio.zst` `ba77f5d0...`). The kernel
cmdline carries the exact gate token that enables `/dev/berlna_physical`;
without that token the device is absent and all writes remain denied.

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
   `installer.img` hash, one `fastboot boot`, the host server and the
   protected partitions. Any artifact or host change requires fresh
   approval.
4. Fresh read-only preflight: private identity/build/slot-A/unlocked
   state, battery >60 % below 40 °C, charger ≤30.5 °C, XO ≤30 °C, cool
   gate, exclusive USB host, known-good cable, owner present with Power
   recovery available, one manual bootloader entry, and no competing
   USB/ACM/serial consumer.
5. One attempt only. No retry, no automatic fallback, no Android
   restoration, and no unrelated commands.

## Timing and limits

- Kernel bounded session: maximum 3600 s from arm; 4 MiB maximum
  request; exact userdata range only; thermal witness must be ≤3 s old
  for every accepted request; any refusal, stale thermal, reset/error,
  transport fault, unprotected request or completion closes the window.
- Init wall-clock abort: 4500 s, after which the guest powers off.
- Thermal ceilings reused from the qualification guard: board zones
  10.24–40.96 °C, `pm7325-thermal` 37 °C, battery 10–<40 °C, GPU zones
  10–<55 °C, and four strictly rising GPU samples abort; witness stops
  → installer is killed and guest stops.
- Duration model (Assumption; no physical write throughput measured):
  logical 237.37 GB at 100–400 MB/s is 9.9–39.6 min; readback at
  200–400 MB/s is 9.9–19.8 min; 2.284 GB authenticated wire traffic is
  about 46–114 s at 20–50 MB/s; expected total about 17–62 min. The
  3600 s write session and 4500 s init deadline bound the worst case.
- Stop immediately on any unexpected kernel/UFS/thermal/transport
  message, any protected-partition access report, wrong identity/UUID,
  host log gap, or owner decision. Owner forced reset/Power recovery is
  the return path; the host has no write authority.

## Post-run evidence required

Require `P10 INSTALL verified`, `P10 INSTALL STATUS 0`, verified every
readback frame, clean guest poweroff, full private host log replay,
unchanged six GPTs and protected target identities if separately read
under a later authorization, and owner confirmation of return/fastboot
availability. A failed or incomplete stream leaves only userdata
possibly partial; stop, preserve logs and require fresh approval before
any restart. The preserved escape image and private backup inventory are
not modified by this operation.
