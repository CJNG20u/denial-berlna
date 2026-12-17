# Recovery capture R1 · complete, approval spent

One read-only Android capture on the privately identified XT2141-2 berlna,
installed RETUS T1RM33.1-110-17-8-2 slot A. Use only the existing authorized
USB ADB connection and already available superuser access. No new privilege
grant, reboot, installation, setting, device file creation, target write,
mount, retry or fallback. Android and the existing privilege manager may
perform their own logging. Stop if a new grant is needed. The owner must
separately authorize reading and locally retaining sensitive calibration,
identity, security state and possible diagnostic logs.

**Scope** — scripts/host/standalone-backup.py with the explicit R1 capture
flag. Verify one USB transport against private identifiers, build, slot,
unlock, HAB, bootloader, fingerprint, completed Android startup and vbmeta.
Read battery and existing privilege status. Check canonical by-name link,
block node and size against the pinned 77-partition reference before both
reads. Stream each image to an exclusive host file, sync, hash its readback
and compare an independent SHA-256 computed on the phone.

- Device-specific recovery set per recovery plan §2 — hw, persist,
  prodpersist, modemst1, modemst2, fsg_a, fsg_b, fsc, utags, utagsBackup,
  cid, devinfo, frp, carrier, uefivarstore, rtice, kpan and logfs.
- Installed firmware set — modem_a, dsp_a, bluetooth_a, logo_a and super.
- Total 23 images, 16732524544 bytes. Excludes userdata, metadata, raw
  LUNs and partition tables. Private host output only, directory mode
  0700 and files 0600. No upload, external sharing or repository copy.

**Stop conditions** — owner present, trusted private host, exclusive USB,
healthy battery above 60% and 10 to below 40 °C. Recheck each image and
poll during streaming. Stop at identity or mapping change, disconnect,
read error, mismatch, insufficient space, thermal fault, 15 seconds of
stream inactivity, 180 seconds for a phone digest or 30 minutes total.
An incomplete directory is quarantined without a final manifest. A matching
manifest attests separate reads, not an atomic snapshot of running Android.
The R1 authorization excludes
the RAM trial, a restore, or installation.

**Independent Codex verdict** — READY TO REQUEST OWNER APPROVAL for R1 only
at 7fe7b4925f371f8ca08d20351d232d12603a870c versus aad4c92. The reviewer
ran python3 -I -B tests/test-standalone-backup.py. Frozen, simulated
and duplicate battery evidence was rejected and the 1810-second case
remained incomplete. No phone access. The reviewed script SHA-256 is
648ad4b7ac79981816a863f9d870392eaf3e59e5d580a8718f43e6d3a4ba0e97.

## Verified outcome

Owner authorized one R1 capture. Executed once at 570836c using the
reviewed 7fe7b49 script. All 23 complete files (16732524544 bytes) passed
the size, local SHA-256 readback and separate on-device SHA-256 comparison.
The final identity and battery gates passed. No retry or reboot. No
partition writes requested. Private data and checksums remain outside Git.

The offline scripts/host/verify-standalone-backup.py check verified modes,
inventory, hashes, active signed metadata and the chain key. With the
private output parent as TMPDIR, lpunpack slot 0 and avbtool verified
the signed root digest and stored tree of system_a, system_ext_a, product_a
and vendor_a. FEC parity and restoration were not tested. A host-only
option mismatch and temporary quota limited the first offline attempts.
The completed check used long options and private disk-backed scratch.
