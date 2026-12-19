# Egis ET5xx (Motorola edge 2021, berlna)

Fingerprint for the capacitive Egis sensor behind Motorola's signed trusted
app `egtzappf` (stock `modem_a` `image/`, joined, loaded unchanged), on
Denial's fingerprint stack: fprintd, libfprint's `uff` driver, the helper,
and `egis-worker`.

## How it works

- Transport: `/dev/qseecom_app` with `QCOM_QSEECOM_IOC_LOAD` and
  `QCOM_QSEECOM_IOC_SEND_DATA` (kernel patch 0022) and the SCM QSEECOM heap
  (patch 0021). Power, reset and interrupt: `/dev/tee_fp`
  (`egistec,et516`, patches 0019-0020).
- Message format and command flow were read from Motorola's
  `libets_teeclient`, `libets_fp_et5` and the fingerprint HIDL service; no
  vendor code is included.
- Enrollment is authorized the way the stock HAL does it, with nothing
  weakened:
  1. the app's challenge (extra subcommand 0xe);
  2. a hardware auth token for it from Denial's root broker
     (`/run/fingerprint-enroll/enroll.sock`), after the owner's PIN is
     verified by Motorola's keymaster64 Gatekeeper (`gatekeeper=qseecom`);
  3. the token, unpacked to the stock 80-byte record, to the app (subcommand 1);
  4. when the app answers -60, keymaster64's auth-token key for fingerprint
     use (keymaster command 0x205, type 2) is passed to the app unchanged
     (subcommand 0x10) and the token sent again. The worker never logs or
     keeps those bytes; the app verifies the token's MAC itself;
  5. subcommand 0xa with the challenge, subcommand 2, then init_enroll.
- Each touch: (init_enroll after the first) do_enroll until opcode 0,
  progress at block1 0x1c (100 = done), then final_enroll, which waits for
  the finger to lift. Opcodes: 4 wait for interrupt, 5 finger down, 6 timing
  mark, 7 sleep, 8 reset.
- Verify: init_identify, do_identify (word 0x4e0 returns 1 on a match, the
  print's id at block1 0x34, result at 0x14), final_identify. The id is
  accepted only if the app lists it.
- Files: the app's older GP file commands (0-3 on listener 0x7000) are served
  by `egis-gpfs.c`, inside `qseecom-secure-storage`
  (`patches/qseecom-secure-storage-egis.diff`), under
  `/var/lib/qseecom-secure-storage/egis`; the app keeps them encrypted.
- libfprint's `uff` driver needs the sensor's compatible
  (`patches/libfprint-uff-egistec.diff`).

## Files

| File | Role |
|---|---|
| `egis.c`, `egis.h` | Load the app, its calls, opcodes, interrupt |
| `egis-gpfs.c`, `egis-gpfs.h` | The app's file commands, confined to its directory |
| `egis-worker.c` | The UFW1/UFF1 worker the helper starts as `egis-worker` |
| `egis-tool.c` | Step-by-step bring-up tool |
| `patches/` | Against the fingerprint-phonewave sources |

Build (static, aarch64), against UAPI headers carrying `linux/tee_fp.h` and
`linux/qcom_qseecom.h`, with `goodix/goodix-authorization.h` on the path:
`cc -O2 -static -pthread egis.c egis-gpfs.c egis-worker.c -o egis-worker`.

## Surviving package updates

`libfprint-2.so.2.0.0` and `qseecom-secure-storage` are hand-built replacements of files owned by
`libfprint-phonewave` and `fingerprint-phonewave`; `egis-worker` is owned by no package. Copies of
all three, with a `SHA256SUMS` manifest, live in `/usr/local/lib/berlna-fingerprint`. The pacman
hook `pacman/90-berlna-fingerprint.hook` (installed in `/etc/pacman.d/hooks`) runs
`pacman/berlna-fingerprint-restore` (installed in `/usr/local/bin`) after either package is
installed or upgraded, putting back each file whose hash differs. It restarts nothing; reboot to
use the restored files. Refresh the stash whenever a file is rebuilt on purpose.
