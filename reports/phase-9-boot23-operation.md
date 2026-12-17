# Boot #23 · r6 operation plan

**Status: EXECUTED ONCE; approval spent; inventory rejected for acceptance.**
The exact operation was attempted under the owner's conditional approval.
See [`phase-9-boot23.md`](phase-9-boot23.md) for the monitor failure, offline
replay, and post-return checks. No retry or storage write is authorized.

## Candidate identity

- **Target:** Motorola Edge (2021), XT2141-2 RETUS, `berlna`
- **Operation proposed:** one temporary RAM-only diagnostic boot for bounded,
  read-only GPT inventory and immediate monitored return
- **Wrapper:** `chainload-phase9-discovery-r6-UNSAFE.img`
- **Size:** 29,609,984 bytes
- **SHA-256:** `e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072`
- **FIT SHA-256:** `3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6`
- **Owner host-packaging record:** SHA-256
  `ff636f17d99a6ff2d74089ed3abfec31f0ba0d2efa1d5bdd449d3f4f9e82fab7`
- **Monitor:** `e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871`
- **Classifier:** `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708`

The owner signature and package verification authorize host packaging only.
They do not authorize boot #23. The r5 one-boot approval is spent and does
not transfer to r6. The conditional r6 approval does not waive any readiness
gate or authorize a retry or write.

## Exact operation and conditional approval

One temporary RAM-only boot on XT2141-2 using the exact wrapper SHA above,
solely to attempt read-only GPT inventory and return. One attempt only: no
retry, ADB reboot, root, pstore, partition write, mount, slot change,
installation, or repair. The packaged monitor's `reboot -f` over ACM is the
reviewed return path; without a verified Linux console, the owner uses the
physical Power key. The owner said they will remain present for recovery.
Confirm current owner presence, known-good cable, and power-key recovery
availability immediately before any operation; none carries over from an
earlier boot.

## Reused reviews and r6 delta

- Kimi K3.1 Pro independently reviewed the r6 inspector/FIT candidate and
  returned **PASS for the host-only FIT candidate**. One low test gap for
  combined diagnostic masks/conflicts is recorded in
  [`phase-9-r6-independent-review.md`](phase-9-r6-independent-review.md).
- Kimi separately reviewed the r6 package gate and returned **GO for host
  packaging only**; see
  [`phase-9-r6-package-review.md`](phase-9-r6-package-review.md).
- Kimi’s boot #22 readiness review and documentation follow-ups remain
  applicable to the unchanged monitor, return, recovery, and preflight
  controls. Kimi reviewed this plan at commit
  `ef19356eda96f895e0a1a1350ea6d7f923b6e0b2`, plan blob
  `8ea94e6da5382690d63a1c6b273345dcb91dc370`, and returned **PLAN COMPLETE
  FOR CONDITIONAL APPROVAL**. See
  [`phase-9-boot23-readiness-review.md`](phase-9-boot23-readiness-review.md).
  This is not device authorization; unchanged kernel/package reviews are not
  repeated.

The r6 inspector treats zero `PartitionTypeGUID` as an unused GPT entry,
accepts an empty partition name structurally before the exact Motorola-label
comparison, and emits fixed predicate labels plus bounded diagnostics. It
preserves mirror/CRC, unique-GUID, range, overlap, read-only, UFS transport,
expected-count, label/size, and sysfs checks. This may resolve an
over-restrictive r5 check but is not physically demonstrated. Boot #22’s
exact failed predicate remains unknown. Boot #22 inspected the first
enumerated LUN; Linux disk letters, capacity, and reference comparisons do
not identify a physical LUN or establish a future write target. Even a
successful r6 inventory is discovery evidence only, not write-target
validation.

## Current read-only preflight snapshot

**Historical snapshot only; not execution readiness.** The prior
owner-authorized read-only preflight found:

- One authorized ADB target matched XT2141-2/berlna and the expected
  `T1RM33.1-110-17-8-2` build.
- Android was boot-complete, unlocked/orange, on slot A; vbmeta digest and
  size matched the private baseline; HAB identity matched.
- Battery was 99%, healthy, 22.0 °C, charging.
- Direct Android thermal zones were readable, unique, and in range:
  charger 24.94 °C, XO 24.12 °C; cool gate passed.
- The packaged monitor imports its packaged classifier with Python
  assertions enabled. No known competing host serial consumer was present.

These results are not current execution readiness. Before execution, repeat
the permitted read-only identity/build, boot-complete, unlocked/orange,
slot-A/vbmeta, battery and thermal preflight, and verify exclusive host
control and monitor readiness. No bootloader-mode preflight has been
performed.

## Proposed one-attempt procedure and abort limits

The owner enters bootloader mode using the approved physical procedure;
**no ADB reboot** is included. Arm private ACM and host USB capture before
the single RAM transfer. Run the packaged monitor from the package’s
`monitor/` directory with Python assertions enabled, verify that it imports
the packaged sibling classifier, and use the monotonic fastboot-disconnect
baseline. Maintain exclusive host control.

Reuse the reviewed limits without relaxation: charger ≤30.5 °C, XO ≤30.0 °C,
battery above 60% and below 40 °C, all eight Linux thermal zones, reviewed
GPU/rising-temperature and ADC checks, PM7325 sentinel check, handoff within
20 seconds, return target by 55 seconds after handoff, and 60-second operator
deadline. These are limits, not guarantees against uninterruptible I/O.

On inventory, any refusal, unexpected storage event, incomplete/altered
35-denial sequence, capture gap, additional error, writable node, filesystem
activity, warning, SMMU fault, thermal/battery violation, or console loss,
return immediately and reject the inventory. The monitor’s ACM `reboot -f`
return is part of the one-shot monitored operation; if no verified Linux
console is present, it sends no reboot request and the owner uses the physical
Power key. No retry, peripheral troubleshooting, root, pstore, or ADB reboot.

After return, replay the full capture before accepting inventory. Require
`sys.boot_completed=1`, XT2141-2/berlna identity, build
`T1RM33.1-110-17-8-2`, slot `_a`, unchanged vbmeta digest and size against
the private baseline, and battery health `good`, level above 60%, and
temperature below 40 °C. If any check fails or cannot be verified, reject
the inventory and stop. Raw logs remain outside Git.

The r6 marker reported six LUNs, 77 partitions, and userdata offset
`15,989,735,424` bytes; the inspector's reference comparison also matched
userdata capacity. The raw entry arrays and physical LUN identity were not
captured, and two unexpected post-marker UFS events caused offline policy
replay to reject acceptance. This does not establish a write target.
Persistent installation or emergency-recovery writes require their own full
recovery readiness, exact independent review, and fresh owner approval. This
one-attempt approval is spent; no retry is in scope.

## Boundaries

The conditional owner approval was limited to this one RAM-only attempt and
is spent. No flash, erase, format, slot change, partition write, userdata
write, installation, or repair is authorized. The marker's offset does not
identify a physical write target; raw GPT entries remain unavailable. Full
Android restoration and recovery after ABL loss remain **NO-GO**.
