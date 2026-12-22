# Phase 13: pre-release image, clean install on the owner's berlna

Operation record for the first install of the berlna install image (a clean
Denial system with the berlna fixes) on the owner's phone, replacing its
current system. This is the destructive "wipe and clean install" of the
final build plan; the owner chose this phone, after a backup, for the test
(2026-12-21).

## Two stages, approved separately

- **Stage A, boot-35 on the current system** (`boot_b` only; rollback
  boot-33): proves the firmware from the phone's own partitions in the real
  early userspace (vendor mount, the join, touch required) on a system known
  to work, before anything is wiped.
- **Stage B, the clean install** (`userdata`, after A passes): the new system.

## What is installed

**Boot: boot-35** (`boot_b`). boot-33 (running now, owner-confirmed) with one
change: the boot tail carries **no firmware of the phone's**. Its three real
firmware files (touch controller, loudspeaker amplifier register list, Egis
fingerprint trusted app) are now bound in at every start from the phone's own
partitions by `libexec/stock-firmware`, as the other six already were:

- `vendor` (`super/vendor_b`, ext4): `firmware/novatek_ts-NT36675-21061805-603a-berlna.bin`,
  `firmware/aw882xx_spk_reg.bin`. **Verified** read-only on this phone: same
  SHA-256 as the tail's (`d7ff2fcb…`, `b194a14b…`); `vendor_b` is one linear
  extent of `super` (loop device, as for other phones).
- `modem` `image/egtzappf.mdt` + `.b00`–`.b07`: joined by the new `joins` step
  (each segment at its program header's offset). **Verified** on the host with
  a POSIX shell on this phone's pieces: SHA-256 `77f9a27f…`, the working
  file; the reviewer reproduced it with the ramdisk's own BusyBox 1.37.0 under
  QEMU. The join is strict: a missing segment, one of the wrong size, a failed
  write or a wrong total length leaves no file (tested: good, missing, short).
- **Content checks.** Structure is enforced (the join, a non-empty touch
  file); content is checked against `stock-firmware.sha256` after binding but
  a mismatch only warns and the boot goes on (as for the six files bound
  before). The touch driver itself refuses any image but the pinned one.
  Stage A's checks compare all three hashes on the phone.
- **Touch is required** (boot-35): the touch firmware is in `required`, and
  required now means a file with contents (`-s`), not the tail's empty bind
  point. Without it the early userspace stops at the rescue screen ("Required
  stock firmware missing") instead of starting a phone whose screen cannot be
  touched. The driver itself accepts only the pinned image's hash.
- Both drivers are modules loaded by udev from the installed root, after the
  early userspace ran `stock-firmware`.

Kernel and ramdisk are byte-identical to boot-33's (verified); the tail differs
only in `stock-firmware.conf`, `stock-firmware.sha256`, `libexec/stock-firmware`
and the three firmware files, now empty bind points. (boot-34, the first
build, lacked the strict join and the touch requirement; not to be flashed.) The boot image keeps the
stock image's AVB descriptor text (Motorola's public build fingerprint and
patch date), the same on every berlna.

**System: the pre-release `userdata.img`** (Android sparse, ext4 5.8 GB with
`encrypt,stable_inodes`, root `inlinecrypt,x-systemd.growfs`). Built by
`denial/phonewave/devices/berlna/image/build-image` from Phonewave
`image/build --published --droidloom` (upstream commit in `phonewave.commit`)
with two checked changes (no shared init_boot; `berlna-layer` before packing):

- Published Denial 0.7.6 and the current Phonewave packages (464), the same
  versions the phone's pending update has, including the new
  `phonewave-encryption` (offered in setup), `phonewave-boot` (writes boot only
  on request and only for phones on Denial's signed list; berlna is not) and
  `phonewave-keymint`.
- dmail 2026.12.20.r54 and callaudio 2026.12.19.r10 rebuilt with the berlna
  patches (pkgrel 1.1; same file lists as the published packages; tests pass:
  dmail 179, callaudio 1), held.
- The berlna files: UCM (earpiece), WirePlumber, dmail clean stop, Wi-Fi power
  save off, locked start (skipped during setup), Wi-Fi unstick and push-wake
  hooks, MTP (now for whatever account setup makes; tested on this phone),
  USB notification, screen-record encoder wrapper, mpv, fingerprint stash and
  hook, `berlna-update` (now installs its own build tools), the Verizon APN as
  an opt-in file.
- Not included: Google's apps (`droidloom-gapps`), any account, Wi-Fi network,
  SSH host key, machine-id, firmware. The x265 compatibility library and
  `/etc/braun` are no longer needed (verified).
- **Pre-release only:** root's SSH public key (the owner's `denial-berlna`
  key) in `/etc/ssh/authorized_keys.d/root`; SSH is keys-only (Denial's
  default), on USB `10.77.71.2` and on Wi-Fi.

Privacy scan of the image root (owner's name, email, account name, Wi-Fi
names, LAN prefix, host user and paths, device serial): no hits except
coincidental strings in `/etc/services`, the IANA port list, libspandsp and
Droidloom's `product.img`, and the build path inside the hand-built
`qseecom-secure-storage` (**must be rebuilt before any public release**).

## Exact writes

| Stage | Partition | Image | Bytes | SHA-256 |
|---|---|---|---:|---|
| A | `boot_b` | `vault/berlna/boot/boot-35.img` | 100663296 | `baf313e67225cc984e5dc86fc7713d952b9992ce8cf4937468bc0529de5d0e70` |
| A rollback | `boot_b` | `vault/berlna/boot/boot-33.img` (running now) | 100663296 | `bdad4c9517fbcb7bfa09406733152046d24bc4d3be0211f17d96d279f0677f82` |
| B | `userdata` | `image-build/prerelease/userdata.img` (Android sparse v1, 194 chunks) | (see below) | `8a91438947ce94369b4d2bb092a27e7c0099e54e07d77fa8d5e26ffd431b210c` |

The sparse image describes the first 5.78 GB of `userdata` (1,410,304 blocks:
4.28 GB of data and 1.50 GB of filled blocks, nearly all zero; no skipped
blocks): that is its logical extent, not the 237 GB partition. What
Motorola's bootloader physically writes or erases for it is **unverified**; the first start grows the
filesystem (metadata only; the kernel zeroes new inode tables in the
background). fastboot splits it into pieces within the bootloader's
`max-download-size` (read at the gate).

**Persistent effects.**
- Stage A: `boot_b` only.
- Stage B: the phone's current system and data on `userdata` are destroyed.
- After Stage B, in normal use, as on the current system: setting the PIN in
  setup goes to Motorola's Gatekeeper and secure storage, which keep their
  records on the `persist` partition and in the UFS RPMB
  (`qseecom-secure-storage`, `phone.conf` `gatekeeper=qseecom`); the new
  PIN replaces the current one there, and fingerprints are enrolled anew.
  **A rollback to today's system therefore cannot count on its old PIN or
  fingerprints**: its lock screen would need the new PIN, or the PIN record
  removed and set again (done once before, phase 8).
- No fastboot write touches any other partition (firmware, `super`, `modem`,
  `persist`, bootloader, slots, vbmeta).

## Backups (private, outside the repository)

`phone-backup-20261221/`: `phone-data.tar.zst` (home, Droidloom data, messages
with a SQLite `.backup` copy, Wi-Fi, Bluetooth, settings; 4.1 GB) and
`full-root.tar.zst` (the whole current system, 7.35 GB), each with a SHA-256
and a passing `zstd -t`. From the full archive, `image-build/rollback/`
holds `rollback-userdata.img`, a sparse image of today's system with its root
UUID, built and checked with `e2fsck -fn` before Stage B. Fingerprints and the
PIN live in the TEE (see persistent effects).

## Recovery readiness (recovery plan §7)

Stage A replaces `boot_b` on the slot that runs now, as boot-29 to boot-33
did (each reviewed, owner-approved, flashed and confirmed:
`reports/phase-12-*.md`). Disposition of §7 for Stage A:

| # | Item | Stage A |
|---|---|---|
| 1 | Independent review | This record's reviews (Codex CLI); human: the owner's approval |
| 2, 5, 2a | Exact stock firmware, Software Fix | Not applicable: no firmware, bootloader or Android restore is written (standalone scope, owner accepted 2026-12-18) |
| 3 | Firmware inspected | Done (Phase 3.6); boot-35's kernel and DTB are boot-33's, byte for byte |
| 4 | Bootloader chain | Not touched; no slot change (the phone runs slot b, as for boot-29 to boot-33) |
| 6 | Manual fastboot entry, one target | Done for every phase-12 flash; rechecked at the gate (one device, serial match) |
| 7 | `getvar` | At the gate: product, `securestate`, `current-slot`, `slot-unbootable:b`, `partition-size:boot_b` |
| 8 | Forced reset and manual bootloader entry | Demonstrated (boots 1-3, #18, #23, #26; phase 12) |
| 9 | Battery, cable, host tools | At the gate: battery > 60 %, the same USB cable as phase 12; host `android-tools 37.0.0.p1-1` |
| 10 | Owner data | Backed up (above); Stage A writes no data |
| 11 | Written plan | This record |
| 12 | Owner approval of the exact command | Requested after this review |

Stage B: the same, plus item 10 (backups and the checked rollback image),
the protected-state consequences accepted by the owner, and the sparse
transfer evidence; its own review and approval after Stage A's result.

## Gates

As boot-33's record (battery > 60 %, `chg-skin-thermal` ≤ 30.5 °C, one fastboot
device whose serial matches, berlna, `flashing_unlocked`, current slot b
bootable, `boot_b` size `0x6000000`, image hashes), plus `max-download-size`
and `partition-size:userdata` read (`0x37446fb000`, 237371371520).

## Procedure

Stage A:
1. Owner powers off, enters the bootloader (Volume Down + Power), USB in.
2. Gates as above.
3. `fastboot flash boot_b boot-35.img`, `fastboot reboot`.
4. Checks on today's system: `uname -r` devices30, `boot_b` hash,
   `stock-firmware` journal lines (vendor_b mounted, no "cannot join", stock
   firmware hashes match), the three files bound with their hashes, touch
   works, loudspeaker and earpiece sound, a fingerprint unlock, no failed
   units, `berlna-update --health`.

Stage B (separate approval, after A):
1. Bootloader as above, gates, plus `max-download-size`.
2. `fastboot flash userdata userdata.img`. **Unverified on this unit:**
   Motorola's handling of a large sparse userdata image.
3. `fastboot reboot`.
4. Expected: Motorola logo, the animation, Denial's setup (language, Wi-Fi,
   time zone, account, PIN, encryption, fingerprint). SSH as root over USB
   with the owner's key; checks: `stock-firmware` lines in the journal (vendor
   mounted, egtzappf joined), touch, sound, modem (data, calls, SMS),
   fingerprint, MTP, `berlna-update --health`, no failed units.

## Abort and recovery

- Any gate fails, or a flash reports anything but OKAY: stop in the
  bootloader, report, a retry needs fresh approval.
- Stage A fails (rescue screen "Required stock firmware missing", no touch,
  no sound, no fingerprint): bootloader, flash boot-33 (fresh approval).
- `userdata` flash rejected or interrupted: treat `userdata` as unusable
  (a partial filesystem may still be tried by the early userspace, which may
  then fail in systemd rather than show the rescue screen). The bootloader and
  other partitions are untouched: stay in (or return to) the bootloader and
  flash `userdata.img` again, or `rollback-userdata.img` with boot-33, each
  with fresh approval.
- New system starts badly: diagnose over SSH (USB `10.77.71.2`, key). Fix by a
  new `userdata.img`, or roll back to today's system: a sparse image made from
  `full-root.tar.zst` plus boot-33. Each write separately approved.
- No SSH after 3 min, or a boot loop: hardware bootloader (Power, then Volume
  Down + Power). The hardware bootloader is the primary path: the rescue
  screen's SSH does not have the pre-release key (only its fastboot), and the
  installed system's SSH listens on USB `10.77.71.2` and, once setup has
  joined Wi-Fi, on the Wi-Fi address (Phonewave's `90-phone-wifi-ssh`).
- boot-35 has no automatic return to an earlier boot image (upstream's
  `phonewave-boot` trial is only for its own updates).

## Reviews

- Codex CLI (GPT-6), first review (boot-34, `d0374a9e…`): **NOT READY**
  (`~/denial-berlna-out/codex-review-prerelease-install.txt`). H1 persist/RPMB
  effects of setup: documented above. H2 full rollback archive incomplete:
  completed, tested, and turned into a checked rollback image. H3 touch
  firmware failed open: boot-35 requires it and the join is strict (M1). H4
  write size and interrupted-install recovery: corrected above. H5 recovery
  readiness: gates recorded at each stage. M5 `berlna-update` tools: installs
  `base-devel` and rustup; the no-account lookup no longer exits. M6 build
  path in `qseecom-secure-storage`: before any public release. M7 Wi-Fi SSH:
  from Phonewave's dispatcher; rescue SSH has no key (above). M2-M4 (PIN step
  failing after the account, MTP lock with several sessions, fingerprint
  hook ordering on a libfprint update): checked in Stage B's first start and
  the first update.

## Stage A result (2026-12-21)

Owner approved boot-35 `baf313e6...0e70` after the r3 review (READY for
Stage A). Gates passed (one device, serial match, berlna, flashing_unlocked,
slot b bootable, boot_b 0x6000000, image hash; chg-skin 30.4 C, battery 99 %;
`max-download-size` 805306368, `partition-size:userdata` 0x37446fb000).
Flash OKAY (4.3 s); SSH after ~20 s.

- `7.3.7-devices30-berlna`, `boot_b` = boot-35, no failed units,
  `berlna-update --health` all pass.
- The three files bound from the phone's partitions with the tested hashes:
  touch `d7ff2fcb...` and amplifier `b194a14b...` from `super/vendor_b`
  (loop device), the Egis app `77f9a27f...` joined by BusyBox from `modem_b`'s
  pieces (tmpfs copy). The touch screen came up (`NVTCapacitiveTouchScreen`),
  the amplifier loaded 36 registers.
- The loader's "holds stock firmware other than T1RMS33.1-110-17-12" warning
  is unchanged from boot-33: four ADSP/WPSS/zap files of this phone's
  `modem_b` differ from the 17-12 list (a known, working difference).
- **Owner: touch, fingerprint unlock, loudspeaker and earpiece all work.**

## Stage B evidence (after Stage A)

**Rollback image** (`image-build/rollback/rollback-userdata.img`, now
`f0d48608f973dd1bd1dd76e7d2e35d805440428e4622345ebf0d433432ecb638`,
15966016656 bytes): built in a user namespace from `full-root.tar.zst`
(`make.sh`) with today's root UUID (`5dc65d3e-...`, as its `/etc/fstab`).
`e2fsck -fn` exit 0 (log and status kept in `e2fsck.log`). Spot checks match
the live phone: `/usr/bin/sudo` 4755 0:0, `/home/xphone` 700 1000:1000,
`/etc/shadow` 600 0:0, `/var/lib/dmail/messages.db` 600 0:0, systemd and
dmail present. GNU tar had kept `user.*` attributes only: the phone's three
file capabilities (`newuidmap`, `newgidmap`, `gst-ptp-helper`; `getcap -r /`
and `getfattr` list nothing else in the root) were set in the image with
`debugfs ea_set` from the phone's exact bytes (`caps.txt`), checked with
`ea_get`, then `e2fsck` again (exit 0). `make.sh` now does both, reads each capability back, records the
`e2fsck` exit status and stops on any failure; the pinned image's three
capabilities were read back again and match. The two other `security.*` attributes on the phone are on the
vendor firmware bind mounts, not in the root.

**Sparse transfer, qualified offline with the real host fastboot.** The
bootloader's `max-download-size` is 805306368 (768 MiB, Stage A's gate). Host
`fastboot` (android-tools 37.0.0.p1-1, `/usr/bin/fastboot`) was run against
a local stand-in device (127.0.0.1, fastboot's TCP protocol) answering with
the phone's values, which kept every download (`image-build/fastboot-capture/`,
private; stand-in and replay scripts in the session scratchpad). Each image
was flashed exactly as Stage B will run it, then the pieces were replayed in
order onto one file (RAW and FILL written, skipped ranges left alone) and
compared with `simg2img` of the original:

| Image | Pieces | Largest piece | Block ranges | Replay vs. original |
|---|---:|---:|---|---|
| install `8a914389...` | 6 | 788,685,100 | contiguous, non-overlapping, 0-1,410,304 | byte-identical (5,776,605,184 bytes) |
| rollback `f0d48608...` | 21 | 803,627,496 | contiguous, non-overlapping, 0-5,341,184 | byte-identical (21,877,489,664 bytes) |

Every piece declares the whole image size and is under the limit. So what
host fastboot sends rebuilds exactly the image, *if* the bootloader writes
each piece's RAW and FILL ranges and leaves skipped ranges alone. That last
part stays **unverified** on this unit for `userdata`; supporting it,
Motorola's own procedure for this phone sends `super` as 15 sequential sparse
pieces of the same form (phase 4.6, checkpoint 2), though that also was never
run on this unit.

**If the sparse flash fails** (a FAIL from the bootloader, or a system that
does not come up): `boot_b` (boot-35), the bootloader, GPT and every other
partition are untouched, so the bootloader stays reachable by Power + Volume
Down. In order:
1. Re-run the same flash once (each run rewrites from block 0).
2. Flash with smaller pieces (`fastboot -S 256M flash userdata ...`), same
   image.
3. Flash the rollback image with boot-33 (same mechanism, so 1 and 2 apply).
4. If fastboot cannot write `userdata` at all: the RAM installer that put
   today's system on this phone (`fastboot boot` of the reviewed
   `installer.img` `f453cb2c...`, no slot or boot write) wrote all of
   `userdata` and read it back verified on 2026-12-18
   (`phase-4-progress.md`, "Stage 1 completed"). It streams a full-size raw
   image; feeding it the rollback image would need its own review and
   approval.
Steps 1-4 each require fresh owner approval for every individual operation.

**Fill content.** Of the install image's 1.50 GB of FILL blocks, 581,632 bytes
are a non-zero fill value; the rest are zero.

**Protected state, for the owner's approval.** Setup's PIN goes to Motorola's
Gatekeeper and secure storage (persist and RPMB), replacing today's PIN
record; fingerprints are enrolled anew. A later rollback to today's system
gets today's files back but not, by itself, today's PIN record: its lock
screen would take the new PIN, or need the PIN record removed and set again.
This is accepted as part of Stage B's approval.

## Stage B attempt 1 (2026-12-21, ~23:20): refused by the bootloader

Owner approved Stage B after r5 (READY). Final message copy taken first
(`final-dmail.tar`, `messages.db` integrity ok). Gates passed (one device,
serial match, berlna, flashing_unlocked, slot b bootable, boot_b 0x6000000,
`max-download-size` 805306368 as in the offline qualification, userdata
0x37446fb000, battery 4379 mV, image hash). Then:

```
Warning: skip copying userdata image avb footer due to sparse image.
Sending sparse 'userdata' 1/6 (748984 KB)          OKAY [ 19.173s]
Writing 'userdata'                                 (bootloader) flash permission denied
FAILED (remote: '')
```

Motorola's unlocked bootloader takes the download but refuses to write
`userdata` (the earlier assessment's open question: answered no). The
refusal came at the write command of piece 1; no piece was written. Per the
approval, stopped: no retry, no reboot by the agent. The approval is spent.
Next: the owner starts the phone from the bootloader menu, the agent checks
read-only that today's system is intact, and the write moves to the path
Phonewave itself uses (its early-userspace rescue, in boot-35's ramdisk:
fastboot over FunctionFS / SSH, writing `userdata` from Linux), with its own
plan, review and approval.

## Stage B, attempt 2 plan: Phonewave's rescue fastboot

**Why.** Motorola's bootloader refuses `flash userdata` (attempt 1).
Phonewave's install path on every phone is its own early-userspace rescue,
which is in boot-35's ramdisk (upstream `image/initramfs/init` `rescue()`,
`image/fastboot/fastboot.c`, built at Phonewave `dfbb300`; never run on this
unit before). It serves fastboot on a USB FunctionFS function, plus SSH at
10.77.71.2 (dropbear, with the installed root's `/root/.ssh/authorized_keys`)
and a serial shell. It writes only `denial`/`userdata` and the booted slot's
`boot`/`init_boot`; it unmounts the read-only root before writing; it decodes
sparse images itself (raw at offset, fill as a 4-byte pattern, skip left
alone, bounds checked against `partition-size`), then `fsync`s. Its
`max-download-size` is 0x40000000 (1 GiB).

**Offline qualification** (same stand-in device, answering as the rescue
does: max 0x40000000, `is-userspace` no, `denial-install` yes; the rescue's
own `write_all`/`write_sparse`, extracted unchanged from `fastboot.c` into a
host harness (`sparse-harness.c`, session scratchpad), applied each captured
piece in order onto a file pre-filled with 0xAA bytes, standing for old
data):

| Image | Pieces | Largest | Rescue writer result vs. `simg2img` |
|---|---:|---:|---|
| install `8a914389...` | 5 | 1,073,533,332 | byte-identical |
| rollback `f0d48608...` | 16 | 1,073,508,828 | byte-identical |

**Operation (one approval):**
1. On the running system (USB SSH, key auth): gates battery > 60 %,
   `chg-skin` <= 30.5 C, `uname -r` = `7.3.7-devices30-berlna`, `boot_b`
   hash = boot-35, `ro.serialno`-equivalent check: `/proc/cmdline`'s
   `androidboot.serialno` equals the private record (never printed).
2. Enter rescue as upstream's `image/install-userdata` does: `touch
   /etc/phone-rescue && sync && systemctl reboot` (the only write before the
   flash; the init removes the file as it reads it: one visit).
3. In rescue: exactly one fastboot device; its serial is the kernel release
   (`7.3.7-devices30-berlna`, by design); `getvar product` berlna,
   `denial-install` yes, `current-slot` b, `max-download-size` 0x40000000,
   `partition-size:userdata` 0x37446fb000. SSH into the rescue (rescue
   host key is new each boot: a separate known-hosts file) to confirm
   `/proc/cmdline` serial equals the private record, `/run/rescue`, the
   mark line, and `chg-skin` <= 30.5 C. Any mismatch: `fastboot reboot`
   (no write was made; the flag is gone, so the system boots as today).
4. `fastboot flash userdata userdata.img` (`8a914389...`), 5 pieces.
5. Only if every piece answers OKAY: `fastboot reboot`. The phone starts
   the new system, which starts Denial's setup.

**If the write fails or the new system does not start:** `boot_b` (boot-35,
with the rescue), the bootloader, GPT and every other partition are not
written. Holding a volume key as the phone starts (`key-held`) always brings
the rescue back, or the init falls into it with no bootable root. From
there, each with fresh owner approval: retry the same flash; or flash the
rollback image `f0d48608...` (16 pieces, qualified above) and boot today's
system (boot-35 runs it, as now). The hardware bootloader stays reachable
by Power + Volume Down throughout, and boot-33 is kept.

**Heat.** 5.78 GB through USB: a few minutes, against the 27-minute
237 GB install of 2026-12-18 that peaked at 40.0 C. The rescue has no
thermal supervisor; the agent reads `chg-skin` over the rescue SSH before
the flash.

**Approval scope:** steps 1-5 above, once. The consequences accepted for
attempt 1 (userdata destroyed, new PIN state in persist/RPMB, possible
permanent loss of credential-bound data even after rollback) apply
unchanged. No retry, rollback, other partition, slot or credential
operation is included.

## Stage B attempt 2, revised after r6: B2a rescue probe, then B2b

r6 (NOT READY) corrections, **verified** on boot-35's actual ramdisk
(`rd35/r`, its `init` `fdb1b7dd...`, `bin/fastboot` `cda2f1ca...` = the
earlier official pin in `scripts/host/phonewave-berlna-boot.sh`; the
ramdisk is byte-identical to boot-31's; it is the **older** Phonewave init,
not `dfbb300`'s, which the attempt-2 plan wrongly cited):

- **No rescue SSH for us:** this init starts dropbear without importing the
  installed root's keys. The way in is the rescue's **root shell on the USB
  serial port** (`ttyGS0` on the phone; `/dev/ttyACM0` on the host, group
  `uucp`, which the host user is in), started by the rescue loop.
- **Product** in rescue fastboot is the device-tree model, `Motorola Edge
  (2021)`; the USB serial is `uname -r`. Neither identifies the unit.
- **Rescue comes before modules:** the flag check is at init line 150,
  `modules()` (the erofs tail) later. The thermal drivers are built in
  (`modules.builtin`: `qcom_tsens`, `qcom-spmi-adc5`, `qcom-spmi-adc-tm5`,
  `qcom-spmi-temp-alarm`), so `chg-skin-thermal` should exist in rescue;
  the battery driver (`qcom_battmgr`) is a module and will not.
- **Flag:** init does `remount,rw; rm -f /etc/phone-rescue; sync;
  remount,ro` and goes to rescue even if the removal fails.

Because rescue has never run on this unit, attempt 2 is split:

### B2a: rescue probe (after r11; v5 after the 2026-12-21 preflight stop)

A rescue visit with an explicit **flag lifecycle on the installed
filesystem** (which lives on `userdata`): one file created exclusively by
the agent, removed by the rescue's init; plus the ordinary filesystem
activity of a clean shutdown. No image installation, no raw partition write.

**Programs** (session scratchpad `fakefb/`; private, outside the repository;
earlier versions withdrawn):

| File | SHA-256 | Role |
|---|---|---|
| `enter_rescue.sh` | `b458dd974bb32c5bf1e56b64899aaa7363295401381cd22de0b74873d16cf9e7` | step 1, on the installed system |
| `rescue_probe.py` v5 | `eed464b224414174d2372dd496611f521f4d0d98f4bee053342bc3f38766fdbb` | steps 2-3, from the host |
| `test_rescue_probe.py` | `d22f99b7b9c913798ff5327b4efdab62b21b86054cbf4022fdf55b86e6fce0da` | offline test |
| `fake_fastboot.py` | `ea06d5d59a7962cf129cb3ee4a25642b85fc4d0647715d3eeffeeeeeb9958105` | stand-in host fastboot for the test |

**`enter_rescue.sh`** (bash on the phone, over the authenticated USB SSH):
`FLAG-EXISTS` if `/etc/phone-rescue` exists or is a link; creates it with
noclobber (bash's `O_CREAT|O_EXCL`); `sync`; `CREATED-SYNCED`; `systemctl
reboot`; `REBOOT-REQUESTED`. **It never removes anything**: `CREATE-FAILED`,
`SYNC-FAILED`, `REBOOT-REFUSED` (or no final word) stop for owner direction
with the flag possibly in place (the next boot then goes to rescue).
Tested in a user/mount namespace with stand-in `systemctl`/`sync`: reboot
accepted, reboot refused, pre-existing flag, dangling link, sync failing;
nothing is ever removed.

**`rescue_probe.py` v4** (v3 plus the r10 corrections; r11 confirmed them). No arguments reach the shell; it can send only
its fixed lists. It waits up to **180 s** for the rescue to enumerate on USB
port `1-2`; from then one monotonic deadline of **420 s** (10 minutes in all)
caps every console command (45 s each), write (rechecked just before each
`write`), fastboot call (15 s each) and the reboot decision.

1. Transport: the tty must belong to the `1d6b:0104` device at `1-2` with
   `bcdDevice` **0201**, which only the rescue sets (the installed system's
   gadget is 0200, read on the phone and the host), so the departing
   system's gadget is never taken for the rescue; its `(busnum, devnum)` is
   recorded (any re-enumeration changes `devnum`) and rechecked after every
   identity command, the diagnostics, each thermal read, before each device
   listing, **after each device listing (right before the query or the
   reboot it clears)**, and after each query. After the reboot is sent the
   device is expected to disappear and is not rechecked. `TIOCEXCL`. First
   exchange `PS1='' PS2=''; stty -echo`.
2. Identity, stopping at the first failure with nothing more sent (exit 2):
   `cat /sys/devices/soc0/serial_number` exactly equal to the private SoC
   serial (the expected-serial file must hold exactly one line
   `[soc0.serial_number]: [DIGITS]`, else refused before anything is sent);
   `/proc/cmdline` with no quotes and a single line, whose only token
   containing `slot_suffix` is exactly `androidboot.slot_suffix=_b`; `cat /proc/device-tree/compatible` first string
   `motorola,berlna`; `uname -r` exactly `7.3.7-devices30-berlna`.
3. Mandatory diagnostics: `test -e /run/rescue` (exit 0, no output);
   `/newroot` line(s) of `/proc/mounts`; `stat -c %F /newroot/etc`
   (`directory`); `stat -c %F /newroot/etc/phone-rescue`, which must fail
   with exit 1 and exactly `stat: can't stat '/newroot/etc/phone-rescue': No
   such file or directory` (busybox's message, as captured in the test) (busybox `stat`
   does not follow links, so a dangling link is seen); `grep -lx
   PARTNAME=userdata` over the partitions (exit 0; 2 is an error); the
   size loop in a `set -e` subshell that tells grep's "no match" (1) from
   an error (2) and fails on an unreadable size. Optional (printed only):
   `dmesg | grep phone-init:`, `free`, `/proc/uptime`.
   Verdict: one `userdata` partition, the same in list and size output,
   463,615,960 sectors; exactly one `/newroot` record of six fields:
   source that partition, `ext4`, options well-formed with `ro` first and
   no `rw`, last two fields `0 0`; flag proven absent.
4. Thermal: exactly one `chg-skin-thermal`, integer, -20 to 80 C, <= 40.0 C.
5. Only if 1-4 pass: five `fastboot -s usb:1-2 getvar`s (addressed to the
   USB port, not the kernel-release serial), each preceded by the USB
   recheck and `fastboot devices -l` (exit 0, nothing on stderr, exactly one
   row `7.3.7-devices30-berlna fastboot usb:1-2`) and followed by the USB
   recheck. Each response must have empty stdout and exactly two
   stderr lines, `VAR: VALUE` and `Finished. Total time: N.NNNs` (the format
   captured from this host's fastboot, which answers on stderr; it exits 0
   even for a refused variable, so the text is what is checked; the two
   streams are never joined), and equal:

   | Variable | Expected |
   |---|---|
   | `product` | `Motorola Edge (2021)` |
   | `denial-install` | `yes` |
   | `current-slot` | `b` |
   | `max-download-size` | `0x40000000` |
   | `partition-size:userdata` | `0x37446fb000` |

6. A second thermal read: <= 40.0 C, at most 3.0 C above the first, and
   the reboot must follow within 60 s of the moment that read **started**. USB and device-list recheck,
   at least 20 s of deadline left. Then one `fastboot -s usb:1-2 reboot`.

Exits: 0 reboot acknowledged exactly (empty stdout; stderr `Rebooting ...
OKAY [...]`, `Finished...`). 2 identity not established or the device changed: nothing
more is sent. 3 a check failed: no reboot sent. 4 console/fastboot failure
or deadline **before** the reboot: no reboot sent. **5 reboot dispatch was
reached and its outcome is not confirmed** (timeout, empty, failed or
cross-stream answer): no retry. The output names each step reached
(`step: reboot dispatch starting` is printed just before the reboot command
is launched), so an exception is classified by the last step printed.

**Offline test, 69/69 pass** (user/mount namespace; busybox ash, our own
aarch64 1.37.0 build under QEMU, as `sh -i` with echo on, on a pty, in a fake
root; a fake sysfs USB tree read by the probe's **own** `usb_id()`; a fake
host `fastboot` printing real fastboot's captured formats, called through
the probe's **own** fastboot functions; only `os.open` of the tty name is
redirected to the pty). Cases: the good path (exit 0, serial never printed,
every fastboot command addressed to `usb:1-2`); wrong, prefixed, duplicate
serial, slot a, an extra quoted slot (r9); expected-serial file with two
identical lines (r9), malformed plus good (r9), none; another USB device on
the port; mounts: none, two, truncated, trailing `x y` (r9), `rw`, `ro` not
first, malformed options, another source, not ext4; flag as file and as
dangling link; two `userdata`, unreadable size, wrong size, no
`/run/rescue`; thermal: two readings, hot, missing, unreadable,
implausible, a 3.1 C rise before the reboot; fastboot: device list exit 1
(r9), stderr, two devices, another port, split answer (r9), contradictory
answer (r9), FAILED answer, slot a, product `berlna`, re-enumeration during
a query, during the first and **the final device listing (r10)**, a
getvar answer split across stdout and stderr (r10), an answer also on
stdout; the installed system's gadget (bcdDevice 0200, r10) not taken for
the rescue; an ENOENT about another path not taken as flag absence (r10);
a second thermal scan slowed to 2 s against a 1.5 s age limit refusing the
reboot (age measured from scan start, r11); reboot: empty answer (r9),
FAILED answer and a cross-stream acknowledgement (r10) give 5, a timeout
(r9) gives 5 and never claims "no reboot sent"; console: echo, status,
no-newline, look-alike marker, busybox `stat` on a missing file,
per-command timeout, overall deadline, disconnect; no enumeration within
the wait. No failing case sends `reboot`.

**Host exclusivity.** ModemManager is not running on the host; nothing holds
`/dev/ttyACM0`; `TIOCEXCL` keeps others out during the probe.

**Procedure** (owner present throughout):

0. Gates over USB SSH (key auth) on the running system: battery > 60 %,
   `chg-skin` <= 30.5 C, `uname -r` `7.3.7-devices30-berlna`, `boot_b` =
   boot-35, `/sys/devices/soc0/serial_number` = the private SoC serial
   (compared, not printed), no `/etc/phone-rescue` (nor link), exactly one
   `1d6b:0104` on the host, at `1-2`.
1. `enter_rescue.sh` over that SSH. Continue only on `REBOOT-REQUESTED`.
   Anything else, or no final word: stop, owner direction.
2. Start `rescue_probe.py /dev/ttyACM0 1-2 <private soc-serial.txt>` at once;
   it waits for the rescue itself. Its output is kept privately.
3. Exit 0: within **3 minutes**, over USB SSH, read-only: `uname -r`
   exactly `7.3.7-devices30-berlna`; root UUID exactly
   `5dc65d3e-37cd-4c66-b3b0-f1bf4730b79d`; SoC serial = private record; `/etc/phone-rescue` absent; `/home/xphone` present;
   `sqlite3 'file:/var/lib/dmail/messages.db?mode=ro' 'pragma quick_check'`
   ok; no failed units; `dmail` active; `chg-skin` <= 40.0 C (above: tell
   the owner, no further steps).
4. Exit 2, 3, 4 or 5, or anything else: no agent action on the device;
   owner direction. A forced restart (Power held) is a possible recovery
   action; it is **not** promised to give a normal boot (it comes back to
   rescue while the flag exists). No manual flag repair is in scope.

### B2b: the install (separate review and approval, after B2a)

Same entry and identity gates as B2a, re-run; additionally, through the
serial console during the write, `chg-skin` read every 30 s (stop
sending pieces above 40 C, or if no reading for 90 s, between pieces;
fastboot has no mid-piece abort, a piece takes about 25 s), a 15-minute
limit for the whole write; then a read-only check of the written extent
from the serial console (`head -c 5776605184 /dev/<userdata> | sha256sum`
= `e9b218bd...` the expanded image hash) before `fastboot reboot`. Thermal
and timing limits will be adjusted to what B2a measures. A failed write is
treated as destructive from the first piece; the rescue session is kept
open for the next approved step (retry or rollback `f0d48608...`, 16
pieces, also qualified). Volume-key entry to rescue is an **unverified**
fallback; the RAM installer of 2026-12-18 remains the emergency path.

## B2a preflight stop (2026-12-21, 23:58) and identity change (v5)

Owner approved B2a after r12 (READY; record `b2a0aea9...`, probe v4
`8a2f4f6a...`). Preflight on the running system: hashes of record, entry
script and probe matched; rescue gadget absent (installed gadget at `1-2`,
bcdDevice 0200); ModemManager inactive; battery 100 %; `chg-skin` 18.2 C;
`uname -r` devices30; `boot_b` = boot-35; flag absent; no failed units.
**Identity gate failed**: this phone's `/proc/cmdline` carries no
`androidboot.serialno` (its tokens: `androidboot.slot_suffix`,
`clk_ignore_unused`, `console`, `log_buf_len`, `loglevel`,
`msm.separate_gpu_kms`, `panic`, `pd_ignore_unused`, `rdinit`,
`systemd.show_status`, `vt.global_cursor_default`: the chainloaded boot
passes no serial), and `/proc/bootconfig` is empty. Stopped before
`enter_rescue.sh`: **nothing was written**, the approval is spent.
(Two temporary files under the phone's `/run` (tmpfs) held the value for
the comparison and were removed.)

The unit is identified instead by the **SoC serial**,
`/sys/devices/soc0/serial_number` (qcom socinfo; `CONFIG_QCOM_SOCINFO=y`,
`CONFIG_QCOM_SMEM=y`, so present in rescue before modules). Read from the
running system, which is this phone by its SSH key, its boot-35 `boot_b`
and the Motorola bootloader's serial match on the same USB port at Stage A
and attempt 1; saved privately (`device-backup/soc-serial.txt`, mode 600,
10 digits, not printed). Probe v5 checks it first and keeps the slot check
on `/proc/cmdline`; nothing else changed. Tests: wrong, extended, prefix and
missing SoC serial, slot a, no slot, two slots, quoted slot, malformed
expected files: all exit 2 or are refused before anything is sent.

## B2a result (2026-12-22, 00:03)

Owner approved B2a v5 after r13 (READY). Preflight passed (record
`79be8a00...`, entry script `b458dd97...`, probe `eed464b2...`; installed
gadget at `1-2` bcdDevice 0200; ModemManager inactive; battery 100 %;
`chg-skin` 21.1 C; devices30; boot_b = boot-35; flag absent; no failed
units; SoC serial match). `enter_rescue.sh`: `CREATED-SYNCED`,
`REBOOT-REQUESTED`. The probe (private output `b2a-run/probe.out`):

- rescue enumerated at `1-2` with bcdDevice 0201 within seconds;
- identity: SoC serial match, slot b, `motorola,berlna`, devices30;
- `/run/rescue`; `/dev/sde27 /newroot ext4 ro,relatime 0 0`;
  `/newroot/etc` a directory; flag **absent** (exact busybox ENOENT);
  exactly one `userdata`, `sde27`, 463,615,960 sectors; init log
  "Rescue requested by the system", rescue SSH up; 7.4 GB RAM, uptime 4 s;
- thermal: gpuss0 23.6, gpuss1 22.8, pm7325 37.0, pm8350c 37.0, xo 21.6,
  quiet 20.4, sdm-skin 22.7 C, **chg-skin 51.2 C**;
- verdict exit 3 (`chg-skin 51239 > 40000`): no fastboot query, no reboot.

The owner held Power; the phone started the installed system. Return
checks passed: SoC serial match, devices30, root UUID `5dc65d3e-...`, flag
absent, `/home/xphone`, `messages.db` quick_check ok (read-only), no failed
units, dmail active; chg-skin 27.5, sdm-skin 26.8, xo 25.1 C.

**chg-skin in rescue.** Both skin zones are channels of the same built-in
adc-tm (`thermal-sensors` phandle 0x1ba: sdm-skin channel 2, chg-skin
channel 3, the charger thermistor). Channel 3 reads 51.2 C in rescue, with
the skin, GPU, XO and quiet sensors at 20-23 C (the two PMIC dies at 37 C)
and the same sensor at 21.1 C half a minute
earlier: the charger-side thermistor reading needs the charger firmware
(ADSP), which the rescue does not start. sdm-skin, by the SoC (where a
write heats), reads consistently in both systems. The rescue thermal gate
uses **sdm-skin-thermal** from now on (probe v6; same limits).

Not yet exercised on the phone: the rescue fastboot answers (the probe
stopped before them).

## B2b: install through the rescue

**Programs** (session scratchpad `fakefb/`, private):

| File | SHA-256 |
|---|---|
| `rescue_probe.py` v6 (thermal zone `sdm-skin-thermal`; library for B2b) | `4219a8ab6f8786377484d7e2fc4a7ce914253cfe30dd87dc22f2840fb0c1f372` |
| `b2b_install.py` (after r15) | `032a4597768c4dcd6883f4eebd764ce9b6b04dea4d4d0ceb388cce892277318b` |
| host `/usr/bin/fastboot` (android-tools 37.0.0.p1-1) | `c51e6bf7a37f110bb1307abff7f8451168e467c2dd39b6427b397423105ab4eb` |
| `enter_rescue.sh` (unchanged) | `b458dd974bb32c5bf1e56b64899aaa7363295401381cd22de0b74873d16cf9e7` |
| `test_rescue_probe.py` (69/69, real chg-skin 51.2 C reading in the fixtures) | `1a0eda3e827f85287ca657e47d351d7d19c95f3bafce14162a7aea9c85b0e5c7` |
| `test_b2b.py` (20/20) | `b75e709faf18a4c561c1c009a5ac970e8f5378a2a286d6fd4390d6b1a4ac4add` |
| `fake_fastboot.py` (adds `flash`) | `3af29e93444fd20f8ed6eceb0ca62e403238e6052f8a4ba20800562c7a3df4ec` |
| `sparse-harness.c` (the rescue fastboot's `write_all`/`write_sparse`, unchanged) | `ab8ac883e3938bef3ca1dd11873f9bba8a9adb6808d1fcb8f772d77a9b4d4c25` |

**The pieces.** The five sparse pieces host fastboot makes of
`userdata.img` `8a914389...` for the rescue's 1 GiB limit
(`image-build/fastboot-capture/rescue-prerelease/`), pinned in
`b2b_install.py`:

| Piece | Bytes | SHA-256 |
|---|---:|---|
| `000.bin` | 1,019,556,308 | `09f8c9d60d5b7e73bcef691a303d1325fc7be1e12fd5e353788c64f7ab077cd0` |
| `001.bin` | 1,068,040,816 | `0ee74465122ae2422ced972f08d7b0ceed6525eb4a3672f931392b7af5392271` |
| `002.bin` | 1,069,286,440 | `2b0a27a7842366b83cfb623dfcec383b06ab05b61c3c7bb784f3c28c85d2d0bc` |
| `003.bin` | 1,073,533,332 | `aeb8c7afe917d68f97fdf98cfb46dfcd93814627f4fdf5e846f43a4a1553b748` |
| `004.bin` | 48,160,836 | `35b9e54d70f10b5a335179e2159dfeee2aac74eb6320e7200f32322b19a1b103` |

Rechecked 2026-12-22: applied in order by the rescue's own `write_sparse`
(`sparse-harness`) onto a file of 0xAA bytes, the first 5,776,605,184
bytes hash to `e9b218bd...`, the expanded image's SHA-256. Flashing an
already-sparse file under the limit makes host fastboot send it unchanged
(captured: `download:` size = file size; output `Warning: skip copying
userdata image avb footer due to sparse image.`, `Sending 'userdata' (N KB)
OKAY`, `Writing 'userdata' OKAY`, `Finished...`, all on stderr).

**`b2b_install.py`**: verifies the five piece hashes on the host first
(refuses otherwise, before anything is sent); then the v6 probe's
enumeration (bcdDevice 0201 at `1-2`), identity, diagnostics and verdict,
thermal and five getvars, unchanged; then for each piece: sdm-skin <= 40.0
C and at most 8.0 C above the first reading, USB recheck, `fastboot devices
-l` exactly the one rescue at `usb:1-2`, USB recheck, enough deadline left
for this piece plus the readback; `fastboot -s usb:1-2 flash userdata
PIECE` (300 s limit), whose stderr must be exactly the four lines above
with N = size // 1024 and stdout empty; USB recheck. Then the readback on
the phone through the serial console: `head -c 5776605184 /dev/sde27 |
sha256sum` (600 s limit) must print exactly `e9b218bd...  -`. Then sdm-skin
<= 40.0 C, USB and device-list recheck, and one `fastboot -s usb:1-2
reboot`. One deadline of 1,500 s from enumeration.

Exits: 0 installed, read back equal, reboot acknowledged; 2/3/4 stopped
**before any write** (identity or USB / a check / console or fastboot
failure): nothing written, no reboot; 5 installed and read back equal,
reboot dispatch reached but not confirmed; **6 stopped after the first piece
was dispatched** (temperature, USB change, fastboot error, deadline,
readback mismatch): `userdata` partly or wrongly written, nothing more is
sent, no reboot, the phone stays in rescue for the owner's decision.

**Offline test `test_b2b.py`, 11/11 pass** (busybox ash under QEMU on a
pty, fake root with a fake `/dev/sde27` of 0xAA bytes; `fake_fastboot.py`'s
`flash` applies each piece with `sparse-harness`; the readback is busybox
`head | sha256sum` in the fake root; a small synthetic 48 MiB image split
by real host fastboot into 3 pieces stands in for the real one, with the
piece pins, size and hash overridden; code paths are the same): good path
(exit 0, readback equal, reboot; chg-skin at 51.2 C ignored; serial never
printed); hot before the write (exit 3, nothing written); piece 1 refused
(exit 6, no further piece); hot after piece 0 (exit 6, stops before piece
1); USB re-enumeration after piece 1 (exit 6); a corrupted write caught by
the readback (exit 6, no reboot); reboot unacknowledged (exit 5); fastboot
slot a (exit 3, nothing written); a tampered piece (refused before anything
is sent).

**Procedure** (owner present):

0. On the running system over USB SSH: the B2a gates (battery > 60 %,
   sdm-skin and chg-skin <= 30.5 C, devices30, boot_b = boot-35, SoC serial
   match, flag absent, one gadget at `1-2`, no failed units, ModemManager
   inactive on the host). A final copy of dmail's database and state to the
   host (SQLite `.backup` with `integrity_check`, as before), since messages
   may have arrived after 23:13.
1. `enter_rescue.sh`; continue only on `REBOOT-REQUESTED`.
2. `b2b_install.py /dev/ttyACM0 1-2 <soc-serial.txt>
   image-build/fastboot-capture/rescue-prerelease` at once; output kept
   privately.
3. Exit 0: the phone starts the new system (root UUID
   `036d6db7-63ed-4d6a-bf05-521b9f49dfc5`, from the image's superblock)
   into Denial's setup. Within 5 minutes over USB SSH with the pre-release
   key (new host key: a separate known-hosts file): SoC serial match,
   `uname -r` devices30, root UUID `036d6db7-...`, no failed units,
   `denial` active as `denial-setup`, sdm-skin. The owner then does setup.
4. Exit 2/3/4: nothing written; the owner holds Power and today's system
   starts (the flag is consumed). Exit 5 or 6: no agent action; owner
   direction. The rescue stays reachable (the flag is gone, so a restart
   with a broken root falls into rescue, or by volume key); the next step
   (retry, or the rollback image `f0d48608...` through the same rescue
   path) needs its own approval.

**Accepted consequences** (as for attempt 1): today's userdata filesystem,
system and personal data are replaced (backups on the host); Denial's setup
then writes a new PIN into Motorola's Gatekeeper state (persist, RPMB) and
fingerprints must be enrolled again; a later rollback may not restore the
old PIN or access to credential-bound data, possibly permanently.

### B2b corrections after r14

**Thermal supervision (r14 H1).** While a piece is being sent, the host
polls fastboot every 20 s and reads sdm-skin through the serial console
(the flash uses the separate fastboot interface). The readback now runs in
the background on the phone (`set +m; ( head -c 5776605184 /dev/sde27 |
sha256sum > /run/b2b-readback; echo $? > /run/b2b-readback.rc ) &`, in the
rescue's `/run` tmpfs, not on any partition), polled every 20 s with a
temperature reading each time. Every reading, before and during each piece,
after the last piece, during the readback and before the reboot, must be
<= 40.0 C **and** at most 8.0 C above the first; an unreadable value or no
good reading for 90 s also stops. A stop latches: no further piece, no
reboot; a piece in flight has its host fastboot killed (the rescue may
still finish writing what it already received). Limits: 300 s per piece,
600 s for the readback, 1,500 s overall.

**Exit 6 covers every post-dispatch failure (r14 M1):** any exception after
the first piece is dispatched returns 6; before it, 4.

**Disposition of outcomes (r14 H2), replacing step 4 of the procedure:**

| Outcome | Disposition |
|---|---|
| Entry not ending in `REBOOT-REQUESTED`, or no final word | Stop, owner direction; flag and reboot state may be uncertain. |
| 2, 3, 4 | The installer dispatched no piece. Whether the flag was removed and whether a restart returns to today's system is **not** confirmed by that alone (the probe's flag check may not have run); owner direction. |
| 6 | `userdata` may be incomplete or wrong. Rescue session left as is; no agent action; owner direction. |
| 5 | Installed and read back equal; reboot outcome uncertain; no retry. |
| Any other exit, exception, interruption or lost output | Classified by the last `step:` line printed; if ambiguous, treat a destructive dispatch as possible (as 6). |
| New system's checks fail after exit 0 | Stop, owner direction; no automatic repair or rollback. |

Recovery after 6 or a failed new system is not guaranteed: the init enters
rescue when no Phonewave root is found, when `/etc/phone-rescue` exists, or
when a volume key is held at start (the volume-key path is **unverified** on
this unit), but a partly written root that still has the marker and
systemd may instead fail later in boot. Routes, each needing its own review
and approval: rescue (if reachable) with a retry or the rollback image
`f0d48608...`; the Motorola bootloader for `boot_b` (it refuses `userdata`);
the RAM installer of 2026-12-18 (`installer.img` `f453cb2c...`) as the
emergency route for `userdata`.

**Hygiene (r14 L1).** Immediately before step 1 the agent rechecks
`sha256sum` of `b2b_install.py`, `rescue_probe.py`, `enter_rescue.sh`, the
five pieces and `/usr/bin/fastboot` against this record; the programs'
output is kept privately (`b2b-run/`).

**Tests, 16/16** (`test_b2b.py`, as above plus): hot while piece 1 is in
flight (fastboot killed, exit 6, no further piece); a rise of 8.5 C below
40 C during piece 0 and after the last piece (exit 6, no reboot); the
temperature unreadable during a piece (exit 6); a slow piece with good
readings (monitored, completes, exit 0). A first run caught the readback
writing to a `/tmp` missing from the test root and busybox's job notice in
the output; fixed (`/run`, `set +m`).

### B2b corrections after r15

- **A transfer in flight is always ended (r15 H1).** The piece's host
  fastboot runs inside `try/finally`: on any exit while it is still running
  (a thermal stop, a console timeout or error, any exception) it is killed
  and reaped, and the record of it printed ("the rescue may finish writing
  what it received").
- **Gaps and limits are enforced on success too (r15 H2).** Each thermal
  reading first checks the time since the previous good reading (> 90 s
  stops) before it counts. Waits for a piece are bounded by that piece's
  remaining time and the overall deadline; a piece that completes after its
  300 s limit, or a readback that completes after 600 s, is not accepted
  (exit 6). A reading is also taken after the readback completes.
- **Host fastboot by absolute path (r15 L1):** `/usr/bin/fastboot`, pinned
  `c51e6bf7...`.
- **Tests 20/20**, adding: the console stops answering during piece 0 (host
  fastboot killed before it completes, exit 6); a gap between readings over
  the limit (exit 6); a piece completing after its limit (exit 6); a
  readback completing after its limit (exit 6).
- Reboot-dispatch and descriptor-cleanup exceptions (r15 M1) remain covered
  by the disposition table (any other exit: classify conservatively).

## B2b result (2026-12-22, ~00:30)

Owner approved B2b after r16 (READY). Pre-install: all pinned hashes
matched (record `08b903ff...`, installer `032a4597...`, probe `4219a8ab...`,
entry `b458dd97...`, `/usr/bin/fastboot` `c51e6bf7...`, the five pieces);
ModemManager inactive; SoC serial match; battery 98 %; sdm-skin 27.3 C,
chg-skin 28.0 C; devices30; boot_b = boot-35; flag absent; no failed units.
Final dmail and modem-state copy to the host (SQLite `.backup`,
`integrity_check` ok), held privately.

`enter_rescue.sh`: `CREATED-SYNCED`, `REBOOT-REQUESTED`. `b2b_install.py`
**exit 0**: identity, diagnostics and all five getvars as expected
(`Motorola Edge (2021)`, `yes`, `b`, `0x40000000`, `0x37446fb000`); pieces
000-004 written, each `OKAY`; sdm-skin 27.0 C at the start, at most 30.9 C
during the write and readback; readback `e9b218bd...  -` (equal);
`fastboot reboot` OKAY.

Return checks (USB SSH with the pre-release key, new host key in a separate
known-hosts file): SoC serial match, devices30, root UUID
`036d6db7-63ed-4d6a-bf05-521b9f49dfc5` (the new image), system `running`,
no failed units, `denial` active; root filesystem grown on first start to
215 GB (4.0 GB used). sdm-skin 35.7 C a minute after start (first-start
work), battery 98 %.

Note: during the return checks a host SSH warning line shifted the check
script's output, and the SoC serial was shown once in the session terminal
(not written to any file). The comparison was then redone privately.

## Release image and B2c: the official install on this phone (2026-12-22)

The owner chose to make the final build the official one (no SSH key) and
to install it on this phone, instead of a second pre-release.

**Build changes since the pre-release** (`devices/berlna/image`,
`rootfs-extras/lock`, `shell/lock-shortcuts`):

- The berlna lock screen (flashlight and camera shortcuts, no battery line,
  larger PIN keys) is built per person on their first session by
  `berlna-lock-shortcuts.service` with Denial's plugin manager (shipped). It
  was tested on this phone: it builds, applies, and replaces an older hand
  build.
- Chromium, Nautilus and mpv are installed. The sync databases are fetched
  for those installs and removed afterwards.
- The Play Store (`droidloom-gapps`) is kept, as in Denial's own image. This
  was the owner's decision; `--no-gapps` leaves it out.
- `qseecom-secure-storage` has its debug info stripped, which removed the
  build host's paths. SHA256SUMS is updated.
- Filesystem headroom is 5 % instead of 25 %. The install writes the whole
  filesystem, and the root grows to the partition at first start
  (`x-systemd.growfs`).

**Release image:** `userdata.img`
`66b325b6c1d9bb4066652fdb86482777cd2c2f26a3e1617e5d8d86d64cb5edf7`. It
holds Denial 0.7.7, the patched dmail r54 and callaudio r10 (held), the
Play Store, Chromium, Nautilus and mpv. It expands to 6,810,501,120 bytes
(6.81 GB), SHA-256
`43840535b368317eae793d6ea17a70be8bd0a672eb18ce4c982b812366178afa` (both
`simg2img` and the rescue's `write_sparse` over the six pieces give this
hash). Root UUID `a8a9aab8-752b-40f2-83ca-10f1f6358451`. No SSH key, no host keys, empty machine-id,
no home, no network connections, no sync databases; no build-host path or
personal name found in `/etc`, `/usr/local` or `/var/lib`.

**Pieces** (`fastboot-capture/rescue-release/`, at the rescue's 1 GiB
limit):

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,431,068 | `ab78283020901cbe7b10f9c6e56443a2fa5272f4f6b989e54c24bd3ba48bae8a` |
| 001.bin | 1,049,698,824 | `5157f563d0bae2be4487c5b627922c4404542b49c0527e64523f9e7dcbf07bc0` |
| 002.bin | 1,071,108,660 | `9f11e4c9bacb2d13b07e8f52059fcfa3451d69149a167a6bfcb695c391772ca9` |
| 003.bin | 1,030,243,064 | `8825cc6ca462f6bb61354e4be4cd4a7683ad1d44c65e96cdc296dd41ff1b173a` |
| 004.bin | 1,033,352,032 | `c6e93e0d2e7d76b6ea1958e8b5185e27f07a97d0cb63aca93a50974bb1a43cc4` |
| 005.bin | 848,781,580 | `21ef776d71d8dbea226c0e627697808338eb76dd1bc3367f546235ef18b499e7` |

**Program:** `b2c_install.py` `87b88ddaccf95ea64522f2323c004705f1ed3b8c3401b93738598032135ec648` is `b2b_install.py` (r16 READY,
`032a4597...`) with only the docstring, the piece list, `IMAGE_BYTES` and
`IMAGE_SHA256` changed. `test_b2c.py` `3321380d91248570d10ec8d00e32e8cc9ed3e57c96704c44889c6a1c35795440` passes 20/20. The probe,
`enter_rescue.sh` and the host fastboot are unchanged. The time budget
still fits: `FLASH_S + READBACK_S + 60` = 960 s is needed before each
piece, with a 1,500 s deadline. The earlier install wrote about 1 GB a
minute and read back 5.8 GB in about 2 minutes.

**Procedure:** as B2b, with these differences:

0. Gates over USB SSH (the pre-release key still works on today's system):
   SoC serial match, battery > 60 %, sdm-skin and chg-skin <= 30.5 C,
   devices30, boot_b = boot-35, flag absent, no failed units. Then a fresh
   copy of dmail's database and modem state to the host.
1. `enter_rescue.sh`, then `b2c_install.py /dev/ttyACM0 1-2 <soc-serial>
   fastboot-capture/rescue-release`.
2. After exit 0, the release has no SSH key, so the agent cannot log in.
   The return checks are the owner's on the screen (setup starts; touch,
   calls, data, fingerprint and the lock screen work after setup). The
   agent's check is read-only USB enumeration (the system's gadget
   `1d6b:0104` bcdDevice 0200 at `1-2` within 5 minutes).
3. Dispositions as in r15's table. Diagnosis after a failure is through the
   rescue serial console only.

**Accepted consequences:** as B2b. The current userdata (system, Android
storage including the Play Store sign-in, messages since the last copy) is
replaced. Setup writes a new PIN to Gatekeeper, and fingerprints must be
enrolled again. A rollback may not restore credential-bound data. The agent
will have no remote access to the installed release.

## Release install by the owner, from Windows (2026-12-22)

The owner chose to install the release himself, with the new one-command
installer (`devices/berlna/release/`: `install.bat`, `install.ps1`,
`install.sh`, README), from a Windows PC, using files downloaded from a
draft GitHub release (`edge2021-pre1`, not public). r18 reviewed the
installer (READY for this run; the public findings were fixed). Before the
run the agent copied dmail's database and modem state (integrity ok) and
the home folder to the host.

- Step 1 (Motorola's bootloader) stopped twice on installer bugs, each before
  any write. First, Motorola answers `securestate: flashing_unlocked`, not
  `unlocked: yes`. Second, it splits `ro.build.fingerprint` over
  `(bootloader) ro.build.fingerprint[N]:` lines and answers `Done`. The
  installer then wrongly required the analysed package's build: the phone
  runs **T1RM33.1-110-17-8-2**, the build everything was tested on. Fixed:
  both answers are understood, and the accepted builds are
  T1RM33.1-110-17-8-2 (tested) and T1RMS33.1-110-17-12.
- Then `boot_b` was written OKAY (boot-35, the same bytes). Google's current
  Windows fastboot first tries `fetch:super`, which Motorola's bootloader
  rejects. This is harmless, and the line is now hidden.
- Entering install mode on a phone that already runs Denial: the first
  restart with Volume Up held started Denial normally. The second attempt,
  holding Volume Up before Power, reached install mode. This needs to be
  confirmed with the owner and pinned down for the guide.
- Step 2 wrote the 6 pieces, each `Sending ... OKAY` and `Writing ...
  OKAY`, at about 52 s each (about 20 MB/s over Windows USB). The phone then
  restarted into **Denial's setup**.
- Entering install mode on a phone that runs Denial: the owner confirmed
  the method that works. Hold Volume Up, press Power while holding it, let
  go of Power at the Motorola logo, and keep holding Volume Up. The
  installer, README and release notes now say exactly this.
- After setup, online, `berlna-lock-shortcuts.service` built the lock screen
  on the phone (about 10-15 minutes at full CPU). The **flashlight and
  camera shortcuts appeared**. Confirmed by the owner.

## After the release install: sounds and display scale (2026-12-22)

- **No notification or ring sound.** This isn't something the install lost:
  Denial plays no sounds at all, and the old system was the same. New:
  `rootfs-extras/sounds/`. `make-sounds.py` generates an original chime and
  ringtone. `berlna-sounds` is a user service that watches dmail on the
  system bus with `gdbus monitor` (the phone's python has no
  `gi.repository`). It plays the ringtone in a loop while a call is
  `incoming`, and one chime for `MessageReceived` and for session
  `Notify` calls. No chime during a call; chimes within 1.5 s play once.
  The owner tuned the volume: pw-play `--volume` 0.15 for the chime and
  0.22 for the ring (the speaker sink is at 119%). Installed on the phone
  and added to the image as berlna-layer step 8b. Not yet tested: a real
  SMS and a real incoming call.
- **The scale returned to 275% at every start.** The boot image's
  `/etc/denial/outputs.conf.d/50-phonewave.conf` (from
  `boot/tail/denial/outputs.conf`) is Denial's declarative source, and
  Denial re-applies it. Fixes: the boot default is now 2.0 (needs a new
  boot image); a per-person `~/.config/denial/outputs.conf` at 2.0, which
  Denial treats as the person's own settings (added to the phone and to
  `/etc/skel`).
- To reach the phone, the release had to have the agent's public key added
  by hand (`/etc/ssh/authorized_keys.d/root`). The owner removes it when
  done.
- **After a restart the lock shortcuts were gone, and the scale was back
  at 275%.** Root cause: the home is fscrypt-encrypted, and deniald starts
  before the PIN unlock ("the encrypted home is locked; starting on
  defaults"). It starts with `/usr/lib/denial/flutter` and the boot
  default scale, and doesn't switch to the person's selected plugin bundle
  after the unlock. Running `denial-plugins apply` after the unlock reloads
  the bundle and reads the outputs (dpr 2.0 and the shortcuts, confirmed by
  the owner). Fix: `berlna-lock-shortcuts` (started by
  graphical-session.target, which deniald queues after the unlock) now runs
  `denial-plugins apply` when the build is already done. Denial keeps only
  2 candidates, so they don't pile up.
- **The scale stayed at 275% even after the plugin re-apply.** While the
  home is locked, denial-session merges `/etc/denial/outputs.conf` and its
  drop-ins into `/run/user/1000/denial/outputs.conf`, and deniald keeps
  that path for the whole session. Drop-ins later in the order win per
  output, so the rootfs now has `/etc/denial/outputs.conf.d/60-berlna.conf`
  (scale 2), which wins over the boot's `50-phonewave.conf`. The
  simulated merge gives `scale=DSI-1,2`. The owner confirmed 200% from
  power-on, with the shortcuts after the unlock.

## Release 1 (v1) image: today's fixes (2026-12-22)

Built with the same command as the first release image
(`build-image` without `--pre-release`). It differs from it only in
berlna's own files:

- step 8b: `berlna-sounds`, its user service, and the generated
  notification.wav and ringtone.wav (volume 0.15 and 0.22);
- `berlna-lock-shortcuts` runs `denial-plugins apply` when the build is
  already done (this reloads the person's desktop after the unlock);
- `/etc/denial/outputs.conf.d/60-berlna.conf` (scale 2) and
  `/etc/skel/.config/denial/outputs.conf` (scale 2);
- `/usr/share/berlna/outputs.conf` at scale 2 (unused, kept consistent).

The boot image stays **boot-35**, unchanged: 60-berlna.conf wins over its
50-phonewave.conf (scale 2.75), which the owner confirmed on the phone.

**Image:** `userdata.img` 45828b19982ef408c5a501d54c12ce83c3231bfabc63b21d15f76bb764f3c9ed, expanding to
6,810,501,120 bytes with SHA-256 `31a10d08224a74364c7ecc15d62f6632db8afa957cc4d2726cbd5296e4309ef9`
(`simg2img` and the sparse-harness replay of the 6 pieces agree).
Packages: denial 0.7.7, denial-plugin-manager 0.7.7, dmail r54-1.1,
callaudio r10-1.1, droidloom-gapps 4.9.20260513-49, chromium 159. Checks:
no `/etc/ssh/authorized_keys.d/root`, empty machine-id, empty /home; the
host username and the owner's names don't occur, except as unrelated
public words: a service name in the standard `/etc/services` and IANA
lists, and place and company names in timezone and hardware data.

**Pieces** (`fastboot-capture/rescue-release1/`):

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,447,452 | `12e76d65c926e0f4dfeacb616e611e0dd1c860a47044ceb8d9ba7b162c58a4f3` |
| 001.bin | 1,049,686,536 | `961e9510eab0bcd64dd9ad567ec2fb59fcc563f98d62ce6d62dbc708ae937b50` |
| 002.bin | 1,071,120,948 | `6f9343909c85edbaa2e965b1c87ef4172d60505adcd0c9fe54e5f9861c2f4288` |
| 003.bin | 1,030,243,064 | `c6d8c948b96f0ddc64e64ef5262576259be4a8e1d66f95cf53b4c396dff9ec57` |
| 004.bin | 1,033,352,032 | `36d2094394752eb71487150dcca04dd828c669829277fcafcfaf187c39895a96` |
| 005.bin | 849,043,724 | `21824da59947852a8782c9aa63c041259b11c98311bd481adb2166551d3982c3` |

**Install plan:** the owner installs the v1 files himself with the release
installer (install.bat on Windows: since r18 it understands Motorola's
`securestate: flashing_unlocked` and split fingerprint, accepts builds
T1RM33.1-110-17-8-2 and T1RMS33.1-110-17-12, hides the harmless fetch
lines and words the Volume Up start exactly; the owner's Windows run went
through all of it). Step 1 rewrites boot_b with
boot-35 (the same bytes). Step 2 writes the 6 pieces through the rescue.
Backups taken before: `v1-dmail.tar` (dmail store plus an online-backup
copy, integrity ok) and `v1-home.tar.zst` (home without caches, Android
storage or the plugin build).

**r19: NOT READY**, with two blocking findings in `berlna-sounds`. First, a
failing `pw-play` was respawned without any pause (an unbounded loop).
Second, ringing could outlive dmail. Fixed: each incoming call rings at most
60 s; a play that fails or ends within 1 s counts as a failure, followed by
a 2 s pause, and the ring gives up after 3; the service rechecks dmail's
`Calls` after every play and stops if no call is `incoming` or dmail can't
be asked; when the dmail monitor ends, the ring stops; repeated
`incoming` signals for the same call don't restart the ring. Also from the
non-blocking findings: no chime for `waiting`, `ending` or `setup`, and app
names are no longer logged. Tested with stand-ins for gdbus and pw-play:
answered (1 play, stops), repeated signals (no restart), a broken player
(3 tries, then stops), dmail gone (stops, no player left), and never
answered (stops at the cap, tested with a 6 s cap). The image and pieces
were rebuilt (see below).

**Rebuilt v1 (after r19), the one to install:** it supersedes the image
and piece hashes above. `userdata.img` e7ad7780fd1721372d2359fc612652eaf1df3ede2756621bc9eb04dcb3449086,
expanding to 6,810,501,120 bytes with SHA-256
`5a4f59bc8a19d2957109a645f3ccd2031ec4b7265a37ae9c78c9d06f1c67861f`
(`simg2img` and the sparse-harness replay agree). Its
`/usr/local/bin/berlna-sounds` is byte for byte the fixed one. No root key,
empty machine-id.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,447,452 | `02220889800b274451cd6fa267fcade8904c7604de597d7214369229ee05cfa0` |
| 001.bin | 1,049,686,536 | `95a0a731715c8c2dd010d5d67ffcfc98a3dfd47638629a6169fad04e0ffbf96b` |
| 002.bin | 1,071,120,948 | `0bc306547b84f39ea8b9dc3200614b9ba8a11e34d9865c4791335daba39bb78d` |
| 003.bin | 1,030,243,064 | `f3aa5b7aa1bb14b81a78aeae268af49ce91553559c4b297bcbb4033312585f38` |
| 004.bin | 1,033,352,032 | `2ec89f39a0bd417a6e4385b8d12200f24101c2f6ed14b4d3a062d5787992826a` |
| 005.bin | 849,043,724 | `56bae3ee8871c89fb4121befe283671fa214bb29ba9872d6f39a347a92b5f112` |

**r20: NOT READY**, again in `berlna-sounds`. First, successive rings shared
`ringing`/`ring_proc`, so an old worker could kill a new call's player
and block its ring. Second, losing dmail during a call left `in_call` set
(chimes held back), and a `Popen` error left the ring state set.
Rewritten: each ring is a `Ring` object with its own stop event and its
own player process, and cleanup runs in `finally` (`ring_ended` clears it
only if it's still the current ring). All shared state changes under one
lock. When dmail is lost (`lost_dmail`), the ring stops and `rung` and
`in_call` are reset. A failed `Popen` counts as a failure. Tested with
stand-ins: answered; back-to-back calls (exactly one player, none left
after); repeated signals; a broken player (3 plays); no player installed
(the service keeps running, the chime is skipped); an SMS during a call
(silent), then dmail lost and the call ended, then an SMS (chime); dmail
gone mid-ring; the cap.

**Rebuilt v1 (after r20), the one to install:** it supersedes both tables
above. `userdata.img` 0d2ad13c1ef0da13e321db26bee8661d5e1440236e4aebcb9edbeae3bed20c37,
expanding to 6,810,501,120 bytes with SHA-256 `d99f934334916501cbd9932065ed1a07ad93c904b378f8181e64e2b32526e327` (`simg2img` and the
sparse-harness replay agree). It contains this `berlna-sounds` byte for
byte. No root key, empty machine-id.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,447,452 | `fc02fb031efaf2f69233c8d7c8dc493e538e73542a712c3da9ea0e1984539fff` |
| 001.bin | 1,049,686,536 | `8ed403828016d7a3e1f76d72fc6ee2185a561d7633645897ef37c0505d285d2a` |
| 002.bin | 1,071,120,948 | `f93a98c383e4d86d10dc4eb83993785b1160425f109e9b6d697e7bebd56917ca` |
| 003.bin | 1,030,243,064 | `fef84a871062317311e1a9c6deb2933540fd5f174175f94365a65d18a41f4466` |
| 004.bin | 1,033,352,032 | `0d89d39279b2aad0af678cec88932a8cbe85d250020d0acf68d82c600edc084c` |
| 005.bin | 849,043,724 | `e3560adab687dfea51ac30519c7d0a11d99f165a549085a161d2d943bbee30f6` |

**r21: NOT READY**, with one remaining case. `gdbus monitor` stays alive
when dmail leaves the bus, so the state reset on monitor exit didn't run.
Fixed: the line "The name org.dmail does not have an owner" (gdbus's own
wording, checked on the phone) calls `lost_dmail()`, and "is owned by"
resyncs from `Calls`. Before `chime()` stays silent for a call, it
rechecks dmail (a stale call no longer mutes chimes). From the non-blocking
finding: a player that ignores SIGTERM is killed after 2 s. Tested with
stand-ins: owner lost and back during a call, then an SMS (one chime); a
call ended without a signal, then an SMS (chime); owner lost mid-ring
(stops, no player left); a player ignoring SIGTERM (killed, none left);
and again answered, back-to-back, broken player, dmail gone mid-ring.

**Rebuilt v1 (after r21), the one to install:** it supersedes all tables
above. `userdata.img` edc990cdca93b774c0c577745b910dbb3a47fe5715d9526dc02fa6cd51e672b0,
expanding to 6,810,501,120 bytes with SHA-256 `c674be6b57067241cff2597a10e6f5e673e7d00257748cf147c79502910447ad` (`simg2img` and the
replay agree). It contains this `berlna-sounds` byte for byte. No root
key, empty machine-id.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,447,452 | `b2bcc5ce4f5f0a49ab9c7ec02af5ad807352c1f36fc9be1284e4315c68955f0d` |
| 001.bin | 1,049,686,536 | `7e38697c69b20cfd2e9ff07e45e6f1e916783b1fd42c5dcde252a8fb6779ec46` |
| 002.bin | 1,071,120,948 | `49e2db09f068ef334b27cfe362eb38f9b224f8b3abb232ba3b935ba20f2fba19` |
| 003.bin | 1,030,243,064 | `6f99c1393bf1ef8278f45610150e0574c57b088cb29bbc2b41f1fc9d36c7b15f` |
| 004.bin | 1,033,352,032 | `d62e5dc70dbccb86e1d203119f6da40cd6c595f2e46eb72ee613cb18b02ae092` |
| 005.bin | 849,043,724 | `7a5013d5b83a21592e30515f105a69b42e1801e0ba174ce6ed0dc33ae2794568` |

**r22: NOT READY**, because of a new race: `chime()`'s stale-call recheck
(on the notification thread) wrote its possibly delayed result into the
shared state. That could cancel a newer ring and restore a stale
`in_call`. Fixed: only the dmail watcher thread changes call state now.
`chime()` reads `ring` and `in_call` under the lock and, for a
remembered call, asks dmail read-only, staying silent only if dmail still
reports a call state. A missing answer means a chime. The final wait after
SIGKILL is bounded (2 s). Tested with stand-ins: the reviewer's sequence
(a slow recheck in flight while the call ends and a new one rings: one
player keeps ringing); an app notification before, during (silent) and
after a call; owner loss and return; a stale call; and the earlier set
again.

**Rebuilt v1 (after r22), the one to install:** it supersedes all tables
above. `userdata.img` c80ec7f9efa06fd4fdddfce4024b8a6ff84ece46effede0cc4b6049ddb1889e1,
expanding to 6,810,501,120 bytes with SHA-256 `a65935254c6b0e9a92716e37c89dda1bf820ebbcf7b2370f7dfb8b282fb20ae9` (`simg2img` and the
replay agree). It contains this `berlna-sounds` byte for byte. No root
key, empty machine-id.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,447,452 | `3bec6229c647c2a631a8d865efc021d40d3c54b2ccc66c554081bf04157fcdf1` |
| 001.bin | 1,049,686,536 | `a1b5102ba88b017bb6aad24d6196d8a7a270196f0b59ec9ce8c04327dcaf1664` |
| 002.bin | 1,071,120,948 | `0146b2e0b13c802615d02224ca0f124941bb9eae822d213ff81ab6dc951f0193` |
| 003.bin | 1,030,243,064 | `eca1ebf287bbbcd9691a817d03ce298529f1bd50707a5ffcc5a9f8ddc5c80689` |
| 004.bin | 1,033,352,032 | `d632e7a052cc87890487b8d9bf0ace68e0f05560ad4eab4b0424ae41e6f17389` |
| 005.bin | 849,043,724 | `3346589a896f9720025368acfe8903c83acee37e341ad09bec9df8a09818d1b4` |

**r23: READY** for the owner reinstalling this phone with `denial-edge2021-v1` through the reviewed installer. Non-blocking: in a narrow timing window, a delayed read-only check could let a chime play just as a new call starts. It cannot change the call state.

## v1 install by the owner, from Windows (2026-12-22)

The owner deleted the old download, downloaded the v1 files from the draft
release, and installed them with install.bat. Step 2 first stopped on a
Windows USB error (`AdbWriteEndpointSync failed`, "A device attached to
the system is not functioning"). After replugging, the rerun wrote all 6
pieces, and the phone reached Denial's setup. The owner reported that after
step 1 the phone starts up normally and doesn't enter install mode by
itself. The installer messages, the README and the release notes now say
so, with numbered Volume Up steps, and the README covers the USB error.
To check after setup: the chime, the ringtone, 200 % from power-on, and the
shortcuts after the first login and after a restart.

## Published (2026-12-22)

The owner asked to publish. The draft became the public release `edge2021-v1`, "Denial for Motorola edge 2021 (XT2141-2): v1" (latest, not a pre-release), with 12 assets. A logged-out download of SHA256SUMS matches. The text files hold no personal data. The working branch is still unpushed, so the release is tagged on `main`.

## After the v1 install: notification beeps and Google sign-in (2026-12-22)

- **A beep for every MB of a Play Store download.** `berlna-sounds`
  chimed on every `Notify` call, and a download notification calls it
  for each progress update. Fixed: it parses the Notify arguments from
  `dbus-monitor` (top-level arguments at an indent of 3, array ends
  skipped) and chimes only when `replaces_id` is 0 (a new notification,
  not an update), not with the hint `suppress-sound`, and at most once per
  app every 10 s. Tested with dbus-monitor-format stand-ins: 1 new and 6
  progress updates give 1 chime; a second new one from the same app within
  10 s, none; another app, 1; suppress-sound, none; the same app after
  10 s, 1. Installed on the phone.
- **Play Store sign-in loop, and Play services not installing.**
  `com.google.android.gms.ui` crashed on every sign-in with
  `MissingWebViewPackageException: No WebView installed`. `dumpsys
  webviewupdate` showed "Current WebView package is null" and "Any WebView
  package installed: false", even though `com.android.webview` 145
  (`/product/app/webview`) was listed as valid and enabled. The WebView
  service on the new Android storage never picked a provider.
  `cmd webviewupdate set-webview-implementation com.android.webview`
  fixed it, and Android keeps it (`settings global webview_provider`). The
  owner then signed in. To make this automatic: `rootfs-extras/webview/`,
  a user oneshot service after login. It waits up to 10 minutes for
  "Android is ready" (it never starts Android itself), checks `dumpsys
  webviewupdate` over Droidloom's adb, and selects the installed valid
  WebView only when none is selected. Retried every 10 minutes if Android
  isn't running. Added as berlna-layer step 8c. Installed on the phone,
  where it reports that a WebView is selected.
- Both fixes are in the repo. The published v1 release files don't have
  them yet: they need a rebuilt image (a v1.1).

## Release v1.1 image (2026-12-22)

Built from commit aad703c (clean tree) with the same command; boot stays
**boot-35**. It contains the berlna-sounds Notify filter and
berlna-webview (8c), both byte for byte the repo's, with the WebView
service enabled. No root key, empty machine-id, empty /home. "ulises",
"CJNG20u" and "sierraucj" don't occur; "xadmin" occurs only in the public
service lists. `userdata.img` 46d8bfb6659b329440b7c179ff30ea15a9b620d2e0f31fc4b42597ce249f59e9,
expanding to 6,804,209,664 bytes with SHA-256
`a0a0f96f5470d3240bfcbf02d76e1fa4c2eba902601ef1a184a9c1077d7f0f20`
(`simg2img` and the sparse-harness replay of the 6 pieces agree). The
installer was dry-run against the rescue stand-in: exit 0, all 6 pieces
sent byte for byte.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,451,548 | `83827cf790ec0b71884f80d4f504eb9ada856f62345d59e93e98df652f01e462` |
| 001.bin | 1,049,747,964 | `f99bd48a5d049d81b29d8ce0d89aba88a1bb0c60e2fe6686a91e7ecb70326c61` |
| 002.bin | 1,065,480,756 | `8ffa61fdc1d949279b502113636a3b6dd0dd0a190cacf6058d1882ee6e29c947` |
| 003.bin | 1,030,243,064 | `668f7fc7de37e465febc4b853376006a0a72e8158c65ba0278ab8d7a7465874c` |
| 004.bin | 1,033,352,032 | `28398fa9a89a697e5acd2b338ad5d79c97b7d97e30e8894d33bd2fee8d83306f` |
| 005.bin | 849,072,396 | `dca974c37bbf7ade9375219bbb30e7c2444968333ad87c3d6c92c015fe07dd64` |

**r24: NOT READY.** Blocking: a notification with a multi-line body was
skipped. `dbus-monitor` prints string newlines as is, and the parser
treated an unindented line as the end of the message. Non-blocking:
berlna-webview could match a "NOT installed/enabled" line, reported success
without checking it, and had an unbounded `adb connect`. Fixed: a message
ends only at a new `method call`/`method return`/`signal`/`error` header.
Arguments are the lines that match `^   (string|uint32|int32|array \[)`,
and everything else (nested values, continuation lines) is nested text.
berlna-webview drops "NOT installed" lines, matches `^ *Valid package
... is installed/enabled`, verifies the selection with `dumpsys` (exit 75
to retry if it didn't take), and bounds `adb connect` (20 s). Tested with
stand-ins: a multi-line body (chime); a signal, then a multi-line one
(chime); a new notification plus 5 multi-line progress updates (1 chime);
the same app within 10 s (none); suppress-sound (none); another app
(chime); the same app after 10 s (chime). The WebView parser gives
`com.android.webview` on the phone's real dumpsys text and nothing for a
"NOT installed/enabled" line. Both are installed on the phone. The image
was rebuilt (see below).

**Rebuilt v1.1 (after r24), the one to publish:** it supersedes the v1.1
table above. Built from commit 736bc5f, `userdata.img` cd5fd1f6584bdf9e38cf14da1c51e11c077eb3c5974fa83ad9716ca4cfaa7dbd,
expanding to 6,804,209,664 bytes with SHA-256 `2188b07d7a43f0bf99ff44403022f869faad3938e8cd74e527e981333aa4f715` (`simg2img` and
the replay agree). berlna-sounds and berlna-webview are byte for byte the
repo's. No root key, empty machine-id, none of the owner's names. The
installer dry run sent all 6 pieces byte for byte.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,451,548 | `5cbb08f4f6cc2d9b769bf6d1316f7e7f5aaea7c1bf8c5d2dd37298c520ab7d4c` |
| 001.bin | 1,049,747,964 | `eb56a0dab7f9ce47ea3093f40fa666dec1a6b41129fb973d74b5f0f43f39f4b6` |
| 002.bin | 1,065,480,756 | `911b4f12489d3d6895406b3a738dec9bd7fea58455eed1b14f4a21d47687baaf` |
| 003.bin | 1,030,243,064 | `565231f284551925d0153a17f2b9142a2db971551c8af0268924c0c6f8456d95` |
| 004.bin | 1,033,352,032 | `bec85a252084833a403ba8b14933c80a3613c90764d1384d8ca9767451c3cee3` |
| 005.bin | 849,072,396 | `f628f82cdb031715e864d90c879d87bebbe7573dd0c4eeb6eed6e00543de507e` |

**r25: NOT READY.** A multi-line body line that started with `error ` or
`signal ` was taken for a message header (for example "Backup failed\nerror
connecting to server"). Fixed: a message boundary is only a line that
matches `^(method call|method return|signal|error) time=[0-9]`, the
header format of the image's own `dbus-monitor` (format string
`%s time=%ld.%06ld sender=%s -> destination=%s`, read from
/usr/bin/dbus-monitor in the image). Tested with stand-ins: bodies with
"error ...", "signal ...", "method call ..." and "method return ..." lines
(all chime); a real signal and method return, then a multi-line one
(chime); a new notification plus 5 multi-line updates (1 chime); the same
app within 10 s (none); suppress-sound (none); the same app after 10 s
(chime). The image was rebuilt (see below).

**Rebuilt v1.1 (after r25), the one to publish:** it supersedes both v1.1
tables above. Built from commit 0ee9942, `userdata.img` b85a3a3e0c5c92265ec2286b0d9339ac7ede84e2a78aad2b254a55fb4f1d67ab,
expanding to 6,804,209,664 bytes with SHA-256 `0b040c9a638c619aef10799012b9e2add5bbedc7e7f9a824da46ff1e6c788276` (`simg2img` and
the replay agree). berlna-sounds and berlna-webview are byte for byte the
repo's. No root key, empty machine-id, none of the owner's names. The
installer dry run sent all 6 pieces byte for byte.

| Piece | Bytes | SHA-256 |
|---|---:|---|
| 000.bin | 1,038,451,548 | `84cb29fd6b57eaeb4b6f8ed4404bfcb6652bcf12fd7205107711fed4f806f9f5` |
| 001.bin | 1,049,747,964 | `6dd52470764ba649af7fbbaeed3a4b03cda8f0a9bc618e80da87369ae9934c24` |
| 002.bin | 1,065,480,756 | `8ab582bf6fc95c09f0ef6f3ed70163392e38a81760474e9fb84f65eb966f526d` |
| 003.bin | 1,030,243,064 | `b0efa2dcaf33d95e726de36a45c9ebbcda798b92d84bd03cca7f19bacaa461a3` |
| 004.bin | 1,033,352,032 | `e4579c790d0390cfbde2742cf7ffbbcc7bb41d74d495baa1863e9e35aba7770d` |
| 005.bin | 849,072,396 | `f8960d35453bdeadd47c1df920b1fe001ba643510940abd496d9f0a8e140005f` |

**r26: READY** for publishing v1.1. No blocking findings.
