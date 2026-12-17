# Boot #24 candidate · XT2141-2 RETUS berlna

**Pending independent delta review and fresh owner authorization.** One
proposed RAM-only inventory with immediate monitored return. No device
operation performed. Boot #23 approval is spent. No retry, mount, partition
content reads, root, ADB reboot, pstore, slot change, flash or repair.

## Verified host evidence on 9958ff8 plus this change

The unchanged r6 wrapper is 29,609,984 bytes, SHA-256
`e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072`.
FIT SHA-256 is `3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6`.
The package and kernel/phase9/discovery-r6.sha256 checks passed. Reuse
[the prior reviews and operation controls](phase-9-boot23-operation.md).
The original packaged monitor still fails isolated startup. Leave it
archived. The separate host bundle from scripts/host/phase9-monitor-bundle.sh
pins the original package manifest, new monitor, unchanged classifier and
ACM logger. Its SHA256SUMS digest is
`c26c627effcfb76eba7283404f2fd891e14f1cc4ce11a95bfcb3527699660eb8`.

**RTC finding.** The private [#23 capture](phase-9-boot23.md) hash matched.
The marker arrived 5.101 s after handoff. The two late errors arrived
6.785 s after the marker at kernel times 11.241255 and 11.243466 s.
Reapplying kernel/phase9/discovery.patch to
[linux-perpetua, perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
and comparing ufshcd.c, ufs.h and the discovery filter with the preserved
build matched. Its Image also matched the r6 FIT input.

In patched drivers/ufs/core/ufshcd.c lines 9355–56 schedule work after
10 s even with zero periodic interval. Lines 8816–46 issue one idle RTC
update request. include/ufs/ufs.h identifies attribute 0x0f as seconds
passed and opcode 4 as WRITE_ATTR. This differs from the earlier flag
ID 15. Lines 3428–44 reject this request with -EPERM before composition
or submission. The query and caller each log the failure. The C policy
test covers this exact tuple. This explains the pair without proving
absence of other device state changes. Both records still abort acceptance.

**Verified binary check.** Applying the preserved Image extraction flags
(`llvm-objcopy -O binary -R .note -R .note.gnu.build-id -R .comment -S`)
to the preserved vmlinux reproduced the pinned r6 Image byte for byte.
In `llvm-objdump -d`, ufshcd_rtc_work+0x104 and +0x10c set 4 and 15.
In ufshcd_exec_dev_cmd, the 0x2a mask at +0x5c excludes bit 4.
The branch at +0x64 takes the +0x250 path, which sets -1 and rejects
opcode 4 at +0x25c/+0x260 before the composition path at +0x68.

**Thermal finding.** The archived usr/lib/berlna/boot-watch switches
from 1 s to 10 s sleeps after sample 60. The 64.13 to 74.28 s uptime
jump agrees with the 10.149 s host gap, past the operator deadline.
The new monitor checks elapsed monotonic time, logged times and device
uptime, including batched samples and the final disconnect. No extension
for the slower cadence. Full #23 replay rejects storage, missing evidence,
deadline, thermal gap and unconfirmed return. No new acceptance of #23.

## Operation delta for review

- From the fresh private monitor directory, check the pinned manifest and
  files. Host rehearsal uses `python3 -I -B tests/test-phase9-monitor.py`
  from the repository with the staged directory as argument. It runs the
  real logger on two pseudo-terminals with simulated USB identities.
  Before transfer use a fresh owner-only directory outside the bundle.
  From the verified bundle the capture contract is
  `python3 -I -B acm-log.py --phase9 --reconnect --log CAPTURE/acm.log --cmd-fifo CAPTURE/acm.cmd`.
  Keep stdout and stderr private. Require the phase9 header and ready FIFO
  before transfer. Stop on ambiguous ports, missing logger or monitor, or
  competing consumers. No manual FIFO input. Require one Linux session.
  The live
  process contract in that directory is `python3 -I -B monitor.py CAPTURE DISCONNECT`
  with a new private capture directory containing acm.log and acm.cmd FIFO
  and monotonic disconnect seconds. Replay substitutes `--replay` for the
  timestamp and never opens the FIFO. Assertions must stay enabled.
  Require live and replay success. Reject even a partial final Linux line.
  One exact shell prompt prefix may precede the watch header. Only the
  observed supply notices in order before the denials may bypass the
  35-event classifier among recognized storage messages. The RTC pair,
  additional storage warnings even without error keywords, and any
  observed filesystem activity abort. The kernel watch samples and filters
  logs. Events never forwarded over ACM remain inaccessible.
- Require explicit approval covering the exact wrapper, one attempt,
  read-only preflight and postchecks, the fixed PROBE in scripts/host/monitor.py
  and the monitored ACM return. After verified Linux shell readiness the
  probe combines battery status and sysfs metadata for entry 27, the only
  such entry in the pinned reference. Validate resolved controller and SCSI
  host/channel/target/LUN path, parent capacity, logical sector, both RO
  flags, node and major/minor agreement, PARTNAME userdata, PARTN 27,
  nonzero PARTUUID, byte start 15989735424 and length 237371371520.
  Require exactly one response and the full r6 marker plus ordered 35
  denials. Keep the mapping and UUID private. **Assumption** — the physical
  sysfs layout follows the tested form. Any difference rejects. A first
  observation needs independent corroboration and fresh revalidation
  before future target selection. Never select by disk letter.
- Retain [§9](../docs/recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-23)
  and all #23 gates. Require owner present with Power recovery available,
  good cable, exclusive host, private ACM and USB capture, fresh matching
  identity/build, completed Android, unlocked/orange, slot A, HAB and
  vbmeta, healthy battery above 60% below 40 °C, charger ≤30.5 °C and
  XO ≤30 °C. Preserve eight-zone, ADC, sentinel, GPU and 3 s freshness
  limits. Handoff within 20 s, return by 55 s after handoff, operator
  deadline 60 s. Return immediately on result, refusal or fault. Without
  verified console or on monitor/return failure use owner Power recovery.
  No retry. Require command log, console echo or reboot acknowledgment,
  disconnect, clean complete replay through disconnect and successful
  authorized Android identity/build/slot/vbmeta/boot/battery rechecks.
  A command echo alone cannot establish recovery.

**Inaccessible** — accepted physical mapping, writable recovery, full
restore and standalone cold boot. The separate [persistent gate](../docs/recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations)
remains closed.
