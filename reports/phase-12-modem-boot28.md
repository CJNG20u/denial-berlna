# Phase 12 · Modem bring-up: boot-28 on boot_b (operation record)

2026-12-21. Goal: the owner's SIM works under Denial's `dmail` (QMI over QRTR).
This record covers one persistent write: `boot-28.img` to `boot_b`.

## Change

- **Kernel** `7.3.7-devices26-berlna`: Perpetua `69978605247c576736d13e81a2416673aad03930`
  plus [0044](../kernel/perpetua/0044-arm64-dts-qcom-sm7325-motorola-berlna-start-the-mode.patch)
  (worktree commit `41da30afb391adab4cf3bb3af2aef7a33321faec`). Enables `&remoteproc_mpss`
  (`modem.mdt`), `&ipa` (`yupik_ipa_fws.mdt`) and `&rmtfs_mem` (VMIDs MSS_MSA + NAV).
  **Verified** DTB diff against devices-25 is only these three nodes; `kernel.config` is
  byte-identical; same 958 module paths; `devices/check berlna` passed; zero compiler warnings.
  **Verified** the fixed rmtfs carve-out 0x9c900000+0x280000 overlaps no stock reserved
  region; stock uses a dynamic 0x280000 `qcom,rmtfs_sharedmem` with `qcom,vm-nav-path`.
  The PAS driver has `auto_boot = false`: the MPSS stays offline until dmail starts it.
- **Boot tail** (`denial/phonewave/devices/berlna/boot/tail/`): `modem=dmail` in
  `phone.conf`; `dmail/device.toml` (IPA v4.11 endpoints rx 2 / tx 16, from
  `drivers/net/ipa/data/ipa_data-v4.11.c`); fail-closed modem start:
  - `libexec/berlna-modem-setup`: Denial's `modem-setup` (phonewave `3567e4b`), Qualcomm
    path only, every prerequisite mandatory. The drop-in
    `systemd/system/dmail.service.d/berlna-modem-gate.conf` binds it over
    `/usr/lib/dmail/modem-setup` in dmail's mount namespace (`BindReadOnlyPaths`), so it
    runs before **every** MPSS start dmail makes, its internal retries included
    (`daemon.rs` `SETUP` is that fixed path). It writes `start` to the MPSS only when:
    `/dev/qcom_rmtfs_mem1` exists; all 34 modem/IPA files match `modem-firmware.sha256`;
    `rmtfs.service` runs `-r -P`; rmtfs and tqftpserv started; `tqftpserv-stock` is
    active, `/run/tqftpserv/fsg` is mounted and `/var/lib/tqftpserv/.from-persist` and
    `mot_rfs/` exist; QRTR services 14 (rmtfs) and 4096 (TFTP) are registered.
    Otherwise exit 1: dmail reports setup failed and the MPSS stays offline.
  - `libexec/berlna-modem-stop` as unsandboxed `ExecStopPost`: stopping dmail stops the
    MPSS remoteproc; it exits 1 ("CONTAINMENT FAILED") unless the modem remoteproc is
    found and reads `offline` within 5 s. **Verified on host** against a mock sysfs:
    offline → 0, stuck → 1, no modem → 1.
  - Start limit 3 per 60 s; `tqftpserv.service.d/berlna-requires-stock.conf`:
    `Requires=tqftpserv-stock.service`.
  - **Verified on the phone** in a temporary unit file (removed afterwards; no other
    change): `%v` expands in `BindReadOnlyPaths`, the bound file replaces
    `/usr/lib/dmail/modem-setup` under `ProtectSystem=strict`, and a `+` ExecStopPost runs.
    `systemd-run` does not expand `%v`; unit files do. Verified the pinned hashes match the
    running modem_b (read-only); every loadable segment the phone's own `.mdt` headers list
    is present (modem 25, IPA 3). The firmware check of an earlier gate failed closed on
    host for missing and other-release firmware.

## Firmware provenance

- **Verified** the phone boots slot B; its modem_b holds MPSS
  `MPSS.HI.4.3-01293-LC_ALL_PACK-1.424708.14.441187.209`, part of slot B's older stock
  chain ([recovery plan §8](../docs/recovery-plan.md#8-recovery-inventory-after-r1)).
  It is not the 17-12 set `stock-firmware.sha256` pins: the running ADSP, WPSS and zap
  `.mdt` files already fail those pins (pre-existing, ADSP and Wi-Fi work). Host
  `phase6f-firmware/NON-HLOS.raw` is build `...221` and differs.
- **Assumption** TrustZone's PAS authentication refuses a damaged modem image.
- **Inaccessible** whether this older MPSS accepts the EFS in modemst1/modemst2 last
  written by Android's newer modem on slot A. Writes the modem makes through the
  reviewed read-only rmtfs stay in memory; that is the expected behaviour, not yet
  observed.

## Persistent effects

| What | Effect |
|---|---|
| `boot_b` | Replaced by boot-28 (the operation) |
| modemst1, modemst2, fsg_b, fsc | Not written by design: `rmtfs -r -P` (checked before each start), `DeviceAllow=block-sd r`; fsg_b mounted `ro,noload`. Runtime behaviour **Inaccessible** until the first start |
| persist | Only read (`rfs/msm/mpss` copied once) |
| Denial root filesystem (userdata) | **Written**: `/var/lib/tqftpserv` (modem's read-write files, `.from-persist`), `/var/lib/dmail` (`messages.db`, state). **Verified** absent on 2026-12-21 before the operation (`ls -ld`). Flashing boot-27 back does not remove them; they are inert without dmail |
| Slot, bootloader, vbmeta, GPT | Untouched |

Recovery plan §7 items 4 and 8: the slot-B rule ("never switch to slot B") predates the
2026-12-19 slot-B installation. This operation flashes the already-active `boot_b` in
place, as boot-25, boot-26 and boot-27 were, with no slot change.

## Artifacts

| | Release | Size | SHA-256 |
|---|---|---|---|
| Candidate boot-28 | 7.3.7-devices26-berlna | 100663296 | `61e4efbac24f144152b77b5da09b7c27e8b5a72df9e2865a6066812ef31210a0` |
| Rollback boot-27 | 7.3.7-devices25-berlna | 100663296 | `ea896c6e69da41ca331893cd5148a63a36bb9b9b31ab89c04a21db00ce5a3e45` |

Both from the stock template `84f6dcdc...b50e`, same header, kernel and ramdisk sizes
and tail offset; ramdisk byte-identical. Private copies in the vault.

## Procedure

1. Preflight (read-only, over SSH): battery > 60 %, board cool (chg_therm <= 30.5 C),
   `uname -r` = devices25, no failed units. Same USB-C cable that carries the working
   USB network link now. Host `fastboot` 37.0.0p1 (android-tools).
2. Owner powers off from Denial's power menu and holds Volume Down + Power.
3. Host, all must hold: `fastboot devices` shows exactly one device, whose serial
   matches the one recorded privately in earlier fastboot sessions; `getvar product` =
   berlna; `unlocked` = yes; `current-slot` = b; `slot-unbootable:b` = no;
   `partition-size:boot_b` = 0x6000000; `sha256sum boot-28.img` matches above.
4. `fastboot flash boot_b boot-28.img`; on `OKAY`/`Finished`, `fastboot reboot`.
5. Wait up to 3 min for SSH at 10.77.71.2.

## Abort and recovery

- Abort before step 4 on any mismatch in step 3, or if the battery or temperature is
  out of range. Nothing is written then.
- `fastboot flash` errors, hangs or is interrupted (completion uncertain): do not
  reboot. The bootloader does not depend on boot_b and stays in fastboot. Report, then
  with fresh owner approval flash boot-27 (or retry boot-28) to boot_b and verify by
  booting. Unexpected bootloader responses: stop and report.
- No SSH after 3 min, rescue screen, or boot loop: owner holds Power until it restarts,
  then Volume Down + Power to the bootloader (independent of boot_b), and flash boot-27
  back. **That rollback is a separate write needing its own owner approval.**
- Linux up but the modem misbehaves (contingency, its own owner approval; it is a
  further persistent userdata change): `systemctl mask --now dmail.service`. Then all
  three must be verified: the remoteproc named `modem` reads `offline`, `systemctl
  is-active dmail` is not active, and `/etc/systemd/system/dmail.service` links to
  `/dev/null`. The mask outranks the boot tail's generated want on later boots. Verified
  absent before the operation; undo with `systemctl unmask dmail.service`.
- **Containment failed** (any of the three checks fails, the stop helper reports
  CONTAINMENT FAILED, the mask fails, or SSH is lost while containing): emergency
  recovery. Owner holds Power until the phone restarts (the modem starts again only
  after Linux is up), then Volume Down + Power to the bootloader, and with fresh
  approval flash boot-27 to boot_b.
- The modem starts automatically at boot, possibly before SSH is reachable. If the
  phone does not come up, the recovery is the boot-27 rollback above.
- First modem start, observed over SSH: mask dmail as above if the modem crashes
  repeatedly, the board exceeds 45 C, or the journal shows any write to a modem
  partition.

## Reviews

- Codex CLI (GPT-6), first pass on the earlier boot-28 (`2ed2d4b1...267d`): **NOT READY**.
  H1 persistent-write claim, H2 fail-open startup, H3 this record, M1 firmware coverage.
  Addressed above.
- Codex re-review #2 of `0abf952b...2f2f`: **NOT READY**. H2a carrier preparation could
  succeed empty; H2b dmail's internal retries bypassed the ExecStartPre gate; H3a
  stopping dmail did not stop the MPSS; H3b preflight gaps; wording. Addressed by
  `berlna-modem-setup`, `berlna-modem-stop`, the mask procedure and the preflight above.
- Codex re-review #3 of `6fc82dcc...eb1f`: **NOT READY**, one blocker (H3a: no fallback
  when containment fails). Resolved by the hardened stop helper and the containment
  procedure above. Open, not blocking: QRTR 4096 for tqftpserv is **Inaccessible**
  offline (a wrong id keeps the MPSS off, fail-closed); dmail's 60 s setup timeout vs.
  the script's waits; the rmtfs `-r -P` check reads the unit, not the process.
- Codex re-review #4 of `61e4efba...10a0` (record sha256 `bb08fa26...cdba`, before this
  line): **READY TO REQUEST OWNER APPROVAL**, no blocking findings. Low: the stop helper
  polls about 4.5 s; treat any non-zero exit as containment failure. Private copies of
  all four reviews are kept outside the repository.
