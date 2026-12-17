# P9 discovery r2 · review packet for proposed boot #18

**Historical packet** — [boot #18 stopped before Linux](phase-9-boot18.md).
The following gate status applied before review. Independent disposition, recovery
readiness, owner signature, packaging and per-operation approval pending.
This is a temporary storage inspection candidate. It cannot install or
repair a phone. All 76 non-userdata partitions remain protected, and
this trial also excludes writes to userdata.

## Candidate identity

**Verified** on 2da22d3 plus these changes. The private sibling output
tree contains p9-discovery.ipakspZT (kernel build), p9-inputs.qkMnavTQ
(DTB, command line, inspector and initramfs) and p9-fit.IoxmbIQg (review
set). Check the latter against [the seven pins](../kernel/phase9/discovery-r2.sha256).
Only FIT a6e967ba… is current. Superseded FIT 1ccc31be… and kernel
3751fac4… failed the shutdown requirement. No Android image exists.

- [Pinned Perpetua](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
  branch perpetua/v7.3, 0c4e7e76fc3d54fdea38b6994f89443a24aa73b8.
  `scripts/host/phase9-discovery.sh` uses a pristine archive, G2 config
  252fd684…, original display, touch CRC, ADSP/GLINK, GPU and ADC patches
  and panel commands 4cedf8a0…. One dangling-else compiler warning in
  dpu_crtc.c:768 also appears in G2. Checked config.delta. The discovery
  config d20662813bed762071a6984975b6c9db8594cf47266c1d9607dfaa1db9122101
  adds UFS core/platform/QCOM and built-in PHY, removes BSG, kexec and
  dependent crash options. After the r1 test, reset the three affected
  source files from the pinned archive, applied the revised patch, copied
  discovery.h and relinked incrementally. No reproducibility claim.
- [Discovery filter](../kernel/phase9/discovery.patch) and
  [command policy](../kernel/phase9/discovery.h). Review the separate
  normal and reserved queues, UFS raw management paths, reset, runtime PM,
  error handling, clock gating, LUN exposure, passthrough and power down.
  Attribute writes including time, ICC and exception masks are refused.
  Device initialization via fDeviceInit remains necessary. A read-only
  disk does not rule out internal controller state changes.
- `scripts/host/phase9-inputs.sh` tests G2 DTB identity and isolated UFS
  wiring. The newc transformation replaces the fetch helper and
  rootfs-step of boot #17's pinned r4 archive. The USB serial shell and
  thermal watch remain. USB networking and RAM root transfer arguments
  are removed. No userspace root switch, GPU workload or graphical login.
  The existing diagnostic shell is privileged. Restrict operator access
  to monitoring and return. The guard used after desktop handoff will
  **not** run here.
- [Inspector](../kernel/phase9/inspect.c) uses O_RDONLY on six whole
  disks, checks transport path, 4096-byte logical blocks, kernel RO flags,
  both GPT header and entry-array CRCs, mirror agreement, intervals,
  partition indexes, names, lengths and sysfs geometry. It matches
  LUNs by content. No partition filesystem mount or partition payload
  extraction. Only an aggregate success marker and userdata offset are
  emitted. It reads GPT blocks at fixed ends even if media are malformed.
  This is an inventory comparison. It cannot establish prior GUID identity,
  OEM provenance or data restorability. Unsupported layouts fail closed.
- `scripts/host/phase9-fit.sh` rechecked the signed G2 rescue kit,
  39 backups, U-Boot and ABL inputs, FIT hashes, headers and memory
  contract. Runtime ABL relocation remains guarded. The boot #17
  signature does not cover this build.

## Tests and failure history

**Verified** — `tests/phase9-gpt.py` accepted a synthetic full-size
userdata LUN and rejected ten mutations. The C predicate fixture covers
all 64 combinations of power-down preconditions and single-bit mutations
of the six command bytes. `tests/check-phase9-virtual-ufs.sh` uses the
actual discovery Image and a separate QEMU-only UFS PCI module and
initramfs. First pass with read-only backing files found all six LUNs
but denied the kernel START STOP power-down command, result 402.

r2 permits only the six-byte power-down request with no data, an empty
buffer, the device WLUN, shutdown in progress, active PM and RQF_PM.
It drops Qualcomm runtime autosuspend capability for this diagnostic.
On writable synthetic backing files all six units and 77 partitions
reported read-only. The virtual inspector changed only the controller
path predicate. The phone inspector refused the PCI controller. Power
down completed without the former warning. WRITE_ATTR IDNs 3, 13 and
48 still logged EPERM and bounded retries. This includes failure to
configure active ICC and the background-operations exception mask.
**Inaccessible** — actual Qualcomm link training, power consequences,
firmware background work, error recovery, thermal behavior and return.

`tests/check-phase9-refusal.sh` used r2 Image and the exact discovery
ramdisk without disks in QEMU test mode. P9-REFUSED appeared at 35.88 s
and the guest exited. No phone or raw backup media were connected.

## Proposed trial limits for review

**Proposal** — once reviewed and separately authorized, require matching
berlna, slot A, vbmeta, healthy battery above 60%, reliable cable, owner
available for power-key recovery and the boot #17 cool gate (charger
≤30500 and XO ≤30000 m°C). Verify exact signed inputs, packaged image
hash, private serial logger and fallback first. One temporary RAM trial.
No storage installation, normal Linux desktop, slot change or retries.

Require ACM and thermal evidence within 60 s of kernel handoff. The step
waits up to 30 s for the last LUN and USB readiness, settles for 2 s and
requests a 10 s inspector timeout. Kernel I/O may be uninterruptible.
Operator deadline 60 s after handoff for a result. Return promptly on
success or refusal. Never extend the session for peripheral diagnosis.
Require eight valid zones, PM7325 at 37000 and battery status from the diagnostic console. Abort for rising idle GPU temperature or GPU
≥55 °C, ADC board zones >40960 raw, battery ≥40 °C, missing readings,
unexpected discharge, filesystem activity, a writable node, new kernel
warning, PM loop, SMMU fault, reset, unresponsive console or missed
deadline. Require review of the expected bounded EPERM messages before
accepting them. Treat any other storage error as a stop. Return through
the separately authorized Linux reboot or owner power-key recovery on
loss of console. Confirm Android completion, slot, vbmeta and battery.
No hardware operation is authorized by this packet.
