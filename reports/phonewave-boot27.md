# Boot #27 · serialized Phonewave rescue console

**Boot #27 executed once at `1ae25b7`.** Rescue, shell verification and
monitored return succeeded. Qualification failed on absent ext4 evidence.
Android return verified. See the [checkpoint](phase-4-progress.md).

**Verified, #26 milestone at `170d04d`.** The owner confirmed Phonewave
recovery. The preserved `milestone-boot26` capture and `UNSAFE-boot26`
package passed their manifests. Handoff, Linux ACM and rescue were real.
Qualification failed and disconnect came 65.035 s after handoff, beyond
the operator deadline. Android returned with matching slot A and vbmeta.
The approval is spent.

**Verified, private ACM log.** Lines 148 and 150 doubled the diagnostic
prefix. In `tools/phonewave/phonewave-watch`, marker() assigned to the
caller's loop variable before the second prefix was added. Lines 158–161
show prompt fragments, a shell error interpreting banner text, and an
incomplete thermal field joined to the kernel-watch header. Replay first
rejects line 161. The readiness hint was never recognized and the logger
sent no shell command. The interactive shell, marker stream and kernel
forwarder all used ttyGS0. **Inaccessible** exact terminal echo path and
byte ordering. No expected ext4 rejection appeared. A later denied UFS
RTC update must still abort.

## Focused correction

**Verified by [repack](../scripts/host/phonewave-boot27.py) and
[regression](../tests/test-phonewave-boot27.py).** Only init and
phonewave-watch change in the CPIO. PID 1 signals rescue readiness
instead of running an interactive ACM shell. The [bridge](../tools/phonewave/console27)
holds one raw, no-echo terminal. One foreground writer drains complete
marker and kernel lines and emits each readiness line once. The reader
accepts the exact fixed probe and one return command. The writer runs
only the embedded probe literal and serializes its response. On a return
request it sends `Rebooting.` and the reader invokes BusyBox forced
reboot after 250 ms even if output stalls. Confirmation and disconnect
are both required. No arbitrary shell input.

Legacy usb-ready stays unset. This disables competing direct writes,
including the poweroff helper's duplicate last-40-line dump. Kernel
records and poweroff markers still flow through the RAM logs. The
collectors, thermal policy, emergency poweroff helper, storage filters,
firmware, kernel, DTB and host monitor bytes are unchanged.

The original private #26 capture remains rejected. Diskless ARM64 QEMU
ran the packaged BusyBox and console section on the r6 kernel with a
virtual UART, captured diagnostics, a split kernel record, simulated
sysfs, owner token and query responses. Missing ext4 evidence and an RTC
fault after verification each produced one acknowledged return and
rejected qualification. An early RTC fault sent no command. Complete
evidence with a synthetic ext4 rejection passed live and replay. No
physical USB timing or Android return was established by QEMU.

## Historical operation, approval spent

Private package `../denial-berlna-out/phonewave-berlna/UNSAFE-boot27/`.
The 29,609,984-byte v3 image retains #26's 28,683,921-byte FIT at
`0xe2000`. Only the ramdisk data and its SHA-256 field differ. The
10,408,373-byte Zstd frame plus 17,305 NULs retains the exact slot.
Memory contract remains GUARDED.

| File | SHA-256 |
|---|---|
| `phonewave-berlna-boot27-UNSAFE.img` | `6e966e5170aaaf3ade9f77b93676986b979bf8c06aaef957df54b89ac388952f` |
| `payload.itb` | `a64843667c23b5f29b3004b9ce7793987861049ccfe8cf3f5880ee3c9b044fb3` |
| `SHA256SUMS` | `87b3878bcceefbf45ad78f0cb3a1a7967f9e0fd474127acb264da96dbbd6970c` |
| `monitor/SHA256SUMS` | `623659ef2a395f28ce5671dd8aec6fd0d14783f4de58b7ecc0b5bde9f6a9dfe0` |

Incorporate the [#26 operation](phonewave-boot26.md#one-proposed-operation)
and its [#25 §5 controls](phonewave-berlna-readiness-review.md#5-exact-proposed-ram-only-operation-for-owner-approval)
with the #27 pins and restricted console above. Require independent
review, fresh written owner approval, Phase 9 gates, fresh read-only
preflight, exclusive host, private capture and manual bootloader entry.
Only one proposed RAM transfer on XT2141-2 RETUS berlna, Android
T1RM33.1-110-17-8-2 slot A, from the repository root:

`fastboot boot ../denial-berlna-out/phonewave-berlna/UNSAFE-boot27/phonewave-berlna-boot27-UNSAFE.img`

Keep the owner watching the local terminal for immediate Power recovery
on pre-verification abort, 20 s handoff timeout or missing return.
Display monitor alerts locally without waiting for chat. Retain the
three-second observation, verified-shell emergency return, 55 s target
and 60 s hard cutoff. Enforce all thermal, battery, read-only mapping,
query and replay checks. Missing evidence still rejects qualification.
Require Android identity, build, boot completion, slot, vbmeta and battery
postchecks even on failure. No persistent writes or retries.
