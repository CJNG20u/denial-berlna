# Boot #21 · physical GPT headers read, array location refused

**Verified** on 2026-12-17 UTC at `9a392c2` with the [signed r4
image and reviewed monitor](phase-9-boot20.md#independent-review-for-boot-21).
One owner-approved RAM boot. Private checksummed evidence in
boot21-p9-r4 outside Git.

- The signature, eleven digests, v3 wrapper, monitor and classifier
  passed. Preflight waited for cooling. Charger 30.459 °C, XO 29.993 °C,
  battery 26 °C at 100%. Capture armed before bootloader entry.
- Fastboot reported slot A. Kernel handoff at 03:13:55.724. Charging
  and four eight-zone samples with GPU peak 33.3 °C and battery 26 °C.
  Full capture replay counted exactly 35 expected UFS denials and no
  additional monitored error or collector gap. Event coverage remains
  limited by asynchronous filtering.
- ACM reported refusal at 03:14:00.817 with Linux letter a, stage
  `table-location`, index 0. Return requested 15 ms later. Android
  completed boot on the matched device with unchanged vbmeta, slot A
  and healthy 100% battery at 26 °C. No retry or permanent writes.

**Verified from the r4 code path** — the first enumerated disk passed
the UFS path, read-only block and 4096-byte sector checks. Both GPT
headers passed CRC and paired-field checks. The inspector stopped
before reading either partition entry array. Linux letter a does not
establish a physical write target. No physical partition inventory or
userdata offset has been verified.

## Host-only r5 candidate

**Assumption** — a gap adjacent to an entry array could explain this
refusal. The r4 check also covers other placement failures. There is
no evidence identifying which predicate failed on the phone.
[UEFI 2.10 chapter 5](https://uefi.org/specs/UEFI/2.10/05_GUID_Partition_Table_Format.html)
defines separate metadata regions and header-provided entry array
locations. The r4 adjacency requirement was stricter.

**Verified offline** — r5 follows the two header LBAs only after checking
their ranges. Each entire array must fit within the corresponding first
or last 32 sectors, outside headers, MBR and declared usable space.
The 32-sector limit is a local diagnostic restriction. The inspector
requires at least 16 KiB reserved per side, reads at most 16 KiB per
array and retains mirror, CRC, partition and sysfs checks. No scanning
or repair. Refusals distinguish reservation and primary or backup
placement, with capped sector distances. 33 marks an out-of-range value.

- Compiling the r4 inspector from `9a392c2` against the new compact-gap
  fixture reproduced table-location. The fixture declares 32 entries
  and places the one-sector backup array four sectors before the last
  header. This reproduces a possible cause only.
- `tests/phase9-gpt.py` accepted four layouts and refused 20 fault cases
  including header and usable-range overlap, wraparound and edge limits.
  `tests/check-phase9-virtual-ufs.sh` exercised the gap on virtual LUN 0.
  The PCI fixture variant matched six read-only LUNs and 77 partitions.
  The phone inspector refused PCI. `tests/check-phase9-refusal.sh`
  reproduced stage=readiness at 36.75 seconds without disks.
- Private p9-inputs.PvphjECj and p9-fit-r5.6UGQZZd0 from phase9-inputs.sh
  and phase9-repack.sh with the pinned r2 base. [Seven r5 digests](../kernel/phase9/discovery-r5.sha256).
  Only usr/bin/inspect-ufs changed among 456 archive entries versus r4.
  Frame 10,395,561 bytes plus 30,039 NULs. FIT 28,683,921 bytes.
  Embedded hashes passed and placement remains runtime guarded. Offline
  RAM escape and 39 backup checks passed.

**Pending** — independent review of the bounded metadata reads, fresh
signature, packaging and separate physical authorization. Retain boot
#20 monitor and abort limits. No r5 Android wrapper or device access.
Writable emergency recovery and standalone boot remain unverified.
