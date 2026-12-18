# Standalone Phonewave installation proposal · HOLD

**Verified host candidates** under private `phonewave-berlna/permanent-host/UNREVIEWED-dgcirx7i/`.
Supersedes the old store proposal for this goal. No physical permission.
The attempt 1/2 pair `UNREVIEWED-w8gsii1k/` is preserved and must not be
reused; its installer still has the old 40960 raw thermal ceiling that
aborted attempt 2 at 118 GB.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Official 2026.12.06 sparse userdata | 4779158752 | c9a5368b9e3b1740e5b93e4878605f78b714ffd6c7bf9c147867b10f3f35cd30 |
| Expanded ext4 | 7631536128 | bd281066ed7eed1fa904897543b12025c10bade5c06be475e103ac5df8d7c3e0 |
| Full userdata, zero extended | 237371371520 | fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166 |
| installer/installer.img (new) | 29609984 | f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128 |
| old attempt 1/2 installer.img (preserved, do not use) | 29609984 | 713f524f1f9745d83bbc381100d9bde0b99ff76f512ebea6bd8d118727ef0e1e |
| boot_a/boot_a.img (unchanged) | 29609984 | f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882 |

**Final handover package.** The clean release directory is private
`../denial-berlna-out/phonewave-berlna/release/berlna-standalone/` with
`installer.img`, `boot_a.img`, the full logical official `userdata.ext4`,
the manual host script `install-berlna.py` plus its helper modules,
`README.md` and `SHA256SUMS`. The operator-facing procedure, exact
copy-and-paste commands and emergency recovery instructions are in
[`docs/install-berlna.md`](../docs/install-berlna.md). No agent, ADB or
fastboot automation is required during installation.

**Verified** with sha256sum against the [release pins](phonewave-berlna-assessment.md),
simg2img, e2fsck -fn, debugfs (marker, systemd, modules directory and
growfs fstab), standalone_install.py --phonewave --check-only and
phonewave-permanent.py. Both v3 envelopes retain #27's U-Boot and
28683921-byte FIT at 0xe2000. Permanent DTB unchanged.
Both omit appended tails. The permanent image carries #27 firmware,
phone.conf and outputs.conf inside the FIT. Installed init supplies these
through a read-only bind mount from RAM. Drivers are built in. The
installer keeps its prior DTB and requires continuous ACM acknowledgement
of the kernel records and thermal samples. No ACK means no renewal. The
final sample follows readback and the kernel checks owner, completion,
epoch, disk sequence, fault latch and thermal freshness before success.
The new installer kernel and host monitor both use the kernel passive board
ceiling 45000 raw ADC7 counts (43.945 °C) instead of the old 40960 ceiling;
battery <40000, the PM7325 37000 alarm sentinel, the GPU limits, critical
trip 60000 and the exact userdata write window are unchanged.

**Attempt 2 (2026-12-18):** the owner-approved second stage 1 attempt using
the old `713f524f...` image wrote 28,144 / 56,594 frames (118,044,491,776
bytes) before the host monitor refused the 593rd LEASE because
`chg-skin-thermal` was 40,978 raw (40.018 °C in ADC7 table units) against
the old 40,960 ceiling. The monitor stopped ACKs; the witness/init fail-closed
path followed, and no non-userdata write window existed. The 40960 ceiling
was an unsupported qualification guard, below the kernel's 45000 passive and
60000 critical trips and below the `chg-skin` charge-current trips
37888/39936/41984; it is replaced by the sensor-specific/per-zone kernel
passive ceiling in both host and kernel. The interrupted install does not
need a resume protocol: the installer always starts at byte 0, authenticates
the full stream and verifies every readback frame, so a fresh full rewrite
from zero (with fresh review/approval) safely discards the partial prefix.
Details are in [the staged operation](phonewave-permanent-operation.md).

## Proposed order, separate authorizations

1. Close [recovery §7](../docs/recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations),
independent and human review, owner signature, exclusive USB and private
monitoring. Recheck the private XT2141-2 RETUS identity, unlocked healthy
slot A, hashes, battery above 60% at 10 to below 40 °C, charger at most
30.5 °C and XO at most 30 °C. Require owner present with tested reset.
2. One temporary installer launch for the destructive userdata operation.
Verify six mirrored GPT pairs and both GUIDs. Require verified LUN 4 entry
27, 4096-byte LBAs [3903744,61855739), exclusive descriptor, same disk
sequence and epoch, FUA, eight-zone witness and authenticated table.
Require exclusive raw ACM capture with phonewave_install_monitor.supervise.
Use only the Phonewave stream on isolated NCM 172.16.42.2 port 8080.
Write all logical bytes once, flush, read back every frame, require verified
completion and power off. Heartbeat under 3 s, 3600 s write window and
4500 s total deadline. Preserve the other 76 partitions and all GPTs.
Treat Android as lost from the first write.
3. Require independent content and filesystem verification, protected
region comparison and proof of installed-root startup before replacing
boot. Use the same tail-free bootstrap under separate approval for this
installed-root check. It may replay the ext4 journal and grow userdata.
4. Only after separate review and fresh approval, revalidate private
identities and both GPT copies immediately before replacing only boot_a
on LUN 3 entry 19, LBAs [163552,188128), 100663296 bytes. Require exact
image readback and protected-region comparison. No init_boot, vendor_boot,
vbmeta, GPT, slot, firmware or other changes. Verify disconnected cold
start, systemd, thermal protection, writable home persistence and orderly
shutdown. No automatic retry or slot fallback.

**Inaccessible / blockers.** No proven physical FUA, duration, live monitor
behavior or physical installed-root handoff. Persistent ABL/tail handling
unproven. Backup checks passed for 39 original manifest entries, 23 R1 images
and four logical hash trees. The archived patched boot is not stock 17-8-2;
that exact image matters only to reconstruct the previous Android build.
The official verified 17-12 package is an optional one-way emergency restore
to 17-12 (bootloader/GPT flash risk, no blankflash) and is not required for
the standalone objective. Stored rollback indexes remain unavailable.
R4 rescue and the UFS-disabled escape FIT passed private manifests.
Forced-reset/recovery timing is resolved from repeated physical evidence:
holding Power until restart worked in boots 1–3 and for owner recovery after
#18, #23 and #26; manual bootloader entry worked in R3/R3c and #24/#26/#27.
Independent recovery after loss of ABL remains unavailable. See the
[staged operation and stage 1 request](phonewave-permanent-operation.md).
Stop on mismatch, heat, loss of monitor, I/O error or timeout.
Keep boot_a unchanged on any first-stage failure. If reachable, preserve
bootloader access for separately authorized read-only rescue. Never switch
to older B, retry or attempt automatic restoration.

## Independent review history

**Verified** by separate Codex CLI (GPT-6, session model gpt-6.3-astra)
at 33761e94f809204ee125b2b6a976fb3d2b6c22f1 against 1ae25b7. **NO-GO**.
Both manifests, FITs, kernels, original tail and 4838579242-byte wire
stream passed. No demonstrated out-of-range write. Four critical issues
were missing final kernel and witness verification, no continuous host
supervision, rejected shutdown cache sync, and startup proof requiring
boot_a to have been replaced first. Original private w_oy4jps pair
rejected and preserved. The revised pair above addresses these findings
in source and requires its own review.

**Verified** by separate Codex CLI (GPT-6) at
07335a1ccdbb960f49f82ed6625b53fc4b9df149 against 33761e9. **PASS for
host candidates only**. All 22 manifest checks, both kernel and image
pins, FIT placement, embedded installer, guard, bindroot, init and monitor
fixtures passed. The four findings were resolved in source. No physical
clearance. The reviewer excluded uncommitted changes.

**Host monitor follow-up.** The #27 log places the last UFS denial after
init starts. Require the exact 35 ordered discovery denials up to the
first sample, including those crossing init. Reject extra or changed
denials and faults during the monitored session. Normalize one terminal
CRLF only for parsing. Preserve the raw log. No image change.

**Verified** by independent GPT-6 Codex CLI on the host parser and test
delta 07335a1..c323f369cd67b21499a11a7e8f94a092afc79dbb. **PASS** for
LF/CRLF, 36 INIT placements, missing/reordered/extra denials, unexpected
errors, post-ACK denials and completion using synthetic strings. The
reviewer excluded the private capture and imported allowlist. Local replay
separately passed with the actual #27 denials and with those messages
injected before the first sample in an ARM64 QEMU challenge capture.
No physical authorization.

**Final software handover review.** Independent Kimi K3.1 Pro review at
source commit `ab99edf8` returned **GO for software preparation/handover
only** for the final private release
`../denial-berlna-out/phonewave-berlna/release/berlna-standalone/`
(`SHA256SUMS`
`d192f9cfcf8f1c39760a9c328343db369ec3a5dd2b2e70d89b71bb29bce54002`). It
verified release artifacts, rebuilt installer kernel, preserved working
`boot_a`, thermal/confinement consistency, host supervision and the manual
guide/emergency commands. The independent review grants no physical-operation
authorization; the owner performs manual operations. See
[final review](phonewave-installer-final-review.md).

**Post-attempt-2 thermal delta (host only).** `tools/standalone/physical-abi.h`
and `kernel/phase9/physical-window.h` plus
`scripts/host/phonewave_install_monitor.py` now enforce the shared per-zone
board ceiling 45000 raw (passive trip) while preserving lower bound 10240,
battery <40000, PM7325 == 37000, GPU <55000 with rising refusal, critical
60000 and every write-window/session check. A rebuilt physical kernel
(`dbbb25a3...`) produced new `UNREVIEWED-dgcirx7i/installer/installer.img`
(`f453cb2c...`) with byte-identical `boot_a.img`; manifests, installer
tests, architecture-QEMU fixture and actual attempt-2 capture parse pass.
Independent review of the delta and fresh owner approval are still required;
no physical operation followed.
