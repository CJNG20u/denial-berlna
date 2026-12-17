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
