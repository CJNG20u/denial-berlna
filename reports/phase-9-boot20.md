# Boot #20 · inspection refused, Android recovered

**Verified** on 2026-12-17 UTC at `bae9183` with [reviewed inputs and
limits](phase-9-boot19.md#independent-disposition-for-boot-20). The
owner authorized one temporary trial. Private checksummed evidence
is in boot20-p9-r3 outside Git.

- ADB matched the device and vbmeta. Preflight waited for cooling before
  reboot. Final charger 30.031 °C, XO 29.505 °C and battery 25 °C at
  100%. The owner signature, eleven pins, image, monitor and classifier
  hashes passed. Fastboot reported slot A and accepted the image once.
- ACM recorded kernel handoff at 03:04:56.970, charging status and four
  complete thermal samples including one after the return request.
  GPU peak 33.3 °C, battery 25 °C. The inspector path reported
  P9-REFUSED at 03:05:01.959. The monitor requested reboot 57 ms later.
  Android completed boot on slot A with matching identity and vbmeta,
  healthy battery at 100% and 26 °C. No retries or partition operations
  beyond the authorized read-only inspection.
- Full capture replay through DiscoveryEvents counted exactly 35 expected
  UFS denials. No extra storage error, warning signature, collector gap
  or late inventory was observed. The kernel log stream is filtered.

**Inference** — the refusal came well before the 30-second readiness
timeout. With the pinned discovery argument and the two-second settle
delay this is consistent with sdf and USB readiness followed by inspector
failure. The old message conflates multiple failures. It cannot establish
which check failed, whether both GPTs were read or whether any GPT is
inconsistent. No physical userdata offset, writable rescue or standalone
boot has been validated.

## Proposed r4 diagnostic for independent review

**Verified offline** — private p9-inputs.P5myrnWJ and p9-fit-r4.b8sfCIbR
from scripts/host/phase9-inputs.sh and phase9-repack.sh with the pinned
r2 FIT directory and new inputs. [Seven digests](../kernel/phase9/discovery-r4.sha256).
The kernel, compressed kernel, DTBs and command line match r3. Only
usr/bin/inspect-ufs and usr/lib/berlna/rootfs-step changed among 456
newc entries. Zstd frame 10,394,533 bytes plus 31,067 NUL bytes. FIT
28,683,921 bytes. Embedded hashes passed, memory contract GUARDED.
The offline escape kit and 39 backup files passed verification.

- Failure output uses fixed labels and bounded ordinals. The inspector
  distinguishes transport, read-only status, sector size, GPT validation,
  capacity-matched reference failures and partition sysfs checks.
  The shell distinguishes readiness and empty execution failures.
  No new storage command, mount, partition content read or write path.
- tests/phase9-gpt.py passed the valid fixture and ten labeled failures.
  The former CRC fixture stopped at unequal header CRC fields for the
  tables. It now corrupts both tables identically against the original
  table checksum to reach table-crc. The mirror case reaches table-pair.
- tests/check-phase9-virtual-ufs.sh passed in QEMU. The PCI fixture
  variant matched six read-only LUNs and 77 synthetic partitions. The
  phone inspector rejected PCI with stage=transport. Its log now stays
  in temporary storage to preserve prior evidence. The exact r4 kernel
  and ramdisk passed tests/check-phase9-refusal.sh without disks at
  36.75 seconds with stage=readiness.

**Pending** — review the r4 changes under the existing boot #20 monitor
and abort limits. No Android wrapper produced. Require a fresh signed
record, wrapper verification and explicit owner approval before another
physical trial. All permanent writes remain unauthorized.

## Independent review for boot #21

**Verified** — independent read-only review of
`4c590f05c81d068fa7a0a46b6701999ea34129c9` gave conditional GO for host
packaging and one temporary RAM-only trial on berlna. The reviewer
checked all eleven inputs, embedded FIT hashes, geometry, decompression,
the two changed archive entries, inspector checks and fixture changes.
The reviewer replayed the 35-event sequence and verified the retained
[monitor and classifier](phase-9-boot19.md#independent-disposition-for-boot-20).
The existing QEMU evidence was used without rebuilding.

**Verified offline** — in a separate test the unchanged monitor read
the boot #20 capture prefix with synthetic r4 markers and a regular
temporary file for command output. Four refusal forms triggered storage
abort and a complete synthetic inventory triggered immediate return.
The shell syntax and review-record tests passed. The r4 packager pins
record `777e533452d6d70f308b1d26fe9ab49a2fd67f1343d39f7a60a3e6bfaf4601bb`
and FIT `e4e5d76273450b6bc3d6a5cdb5b5d10491c5555902c8d203733947a3da247191`.

**Conditions** — fresh owner signature, v3 wrapper and unpack checks,
recovery readiness and explicit device approval including read-only GPT
inspection and return. Retain boot #20 limits and exact monitor, including
exclusive control, pre-Linux timeout, 60-second Linux limit, all eight
zones, battery checks and immediate return on result or abort. Verify
Android recovery and check late ACM records. Retrieve refusal details
from the private capture. A LUN letter denotes Linux enumeration order
and cannot establish a write target. No permanent disposition.

**Verified after signing** — the owner signature and eleven exact digests
passed before packaging and again on the saved copy. The v3 checker,
unpacked kernel and FIT comparisons, boot #17 prefix, package manifest,
monitor hashes and offline RAM escape checks including 39 backup files
passed. Boot #21 RAM diagnostic image is 29,609,984 bytes with SHA-256
`505887fa43b42a4b43d743b5462f61cd2197e9df26faacdbe1f154e243c1be97`.
Physical authorization pending. Writable emergency recovery unverified.
