# Standalone Phonewave installation proposal · HOLD

**Verified host candidates** under private `phonewave-berlna/permanent-host/UNREVIEWED-w8gsii1k/`.
Supersedes the old store proposal for this goal. No physical permission.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Official 2026.12.06 sparse userdata | 4779158752 | c9a5368b9e3b1740e5b93e4878605f78b714ffd6c7bf9c147867b10f3f35cd30 |
| Expanded ext4 | 7631536128 | bd281066ed7eed1fa904897543b12025c10bade5c06be475e103ac5df8d7c3e0 |
| Full userdata, zero extended | 237371371520 | fe8caf88f7357e25ce88a4688ca7cd5da0dd22b8c9cba0ef67f2d4d102286166 |
| installer/installer.img | 29609984 | 713f524f1f9745d83bbc381100d9bde0b99ff76f512ebea6bd8d118727ef0e1e |
| boot_a/boot_a.img | 29609984 | f64135050b21bb1eae8311195be1320e79d4554a02b08f2bf6fd328968574882 |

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
behavior, physical installed-root handoff or
reviewed boot_a writer and readback. Persistent ABL/tail handling unproven.
Backup checks passed for 39 original manifest entries, 23 R1 images and
four logical hash trees. The archived patched boot is not stock 17-8-2.
Stored rollback indexes and exact stock recovery remain unavailable.
R4 rescue and the UFS-disabled escape FIT passed private manifests.
Independent recovery after loss of ABL and forced-reset timing remain
unverified. Stop on mismatch, heat, loss of monitor, I/O error or timeout.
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
