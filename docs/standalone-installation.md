# Standalone Denial installation and emergency recovery

**Scope** — Motorola Edge (2021) XT2141-2 RETUS berlna. The owner accepts
loss of existing userdata and wants one standalone OS. No physical operation
is authorized. [Boot #24](../reports/phase-9-boot24.md) completes discovery.
Do not repeat discovery as a separate trial unless evidence invalidates it.

**Manual installation handover:** use [install-berlna.md](install-berlna.md)
for the packaged artifacts, host-side installer script, exact copy-and-paste
commands for userdata installation, standalone startup verification and
`boot_a` flashing, and emergency recovery instructions.

## Fixed boundaries

| Object | Scope and required validation |
|---|---|
| userdata | Only filesystem destination. UFS controller 1d84000, LUN 4, entry 27. Parent 253361127424 bytes, logical sector 4096 bytes, byte interval [15989735424, 253361106944). Compare the private #24 UUID in GPT byte order. |
| boot_a | Only proposed bootstrap destination. R2 verified LUN 3, entry 19, LBAs 163552–188127, 100663296 bytes and the archived patched image digest. Revalidate its private UUID and both GPTs before a separate operation. |
| Other 75 partitions | No changes. This includes super, metadata, boot_b, vendor_boot, vbmeta, bootloader firmware, calibration and identity. Preserve both GPTs and the active slot. |

**Verified** — the last allowed userdata LBA is 61855738. LBA 3903743
belongs to super and the last five disk sectors are outside userdata.
The Software Fix template corroborates the starting LBA only. Never use
its UUID, its open-ended length, a Linux disk letter or a package recipe
to select the destination.

## Recovery for standalone operation

- With ABL still reachable, emergency startup must work independently of
  both installed targets. The preserved #17 RAM image has UFS disabled.
  It can establish a console but cannot repair the store. The external
  qualification FIT can use a host-supplied pinned Denial root with the
  current Android boot digest. The separate standalone-fit.sh ROOT
  --escape candidate disables UFS and omits that dependency. Its scope
  is independent startup only. A separate repair environment is required.
  Test that rescue also starts with a missing store or corrupt boot_a. A recovery path that first requires the
  installed boot digest to match would fail precisely when needed.
- Loss of ABL or USB defeats both RAM paths. Restoring Android boot cannot
  fix that failure. There is no demonstrated independent service recovery
  on this unit. The operation must leave the loader, USB return path,
  partition tables and slot metadata untouched.
- Exact Android restoration is outside the standalone objective. The
  archived patched boot preserves the earlier running configuration.
  Restoring it alone after userdata replacement cannot recover Android.
  Neither local Motorola package matches the installed boot descriptor.
  The full-recovery requirement in §7 remains in force for any write.

**Confinement limit** — the pinned kernel's include/ufs/ufs.h and
drivers/ufs/core/ufs-sysfs.c expose bLUWriteProtect per logical unit.
LUN 4 also contains super. No verified hardware mechanism in this project
protects adjacent partitions while allowing userdata writes. The tested
kernel filter is software enforcement on virtual PCI UFS. R4 keeps the
physical transport read-only. Neither backup bytes nor RAM acceptance
demonstrate a working restore path or a persistent ABL load.

## Qualification sequence

1. **Full recovery gate.** Complete and record [§7](recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations).
   The recovered Android system after #24 proves a temporary return path
   only. The installed patched boot backup and the newer 17-12 package
   do not replace exact stock 17-8-2 recovery evidence. Establish and
   test independent recovery media, the original boot restore path,
   verified private backup of unique data, owner data disposition, and
   recovery if ABL or USB is lost. Resolve outstanding rollback, review,
   human and power/cable checks. Stop at any missing item.
2. **Split qualification.** [R4](../reports/standalone-rescue.md)
   covers independent RAM rescue, exclusive read-only binding and a
   simulated request window under the #24 gate. It may precede full
   recovery readiness. The 90-second desktop fixture is host-only.
   Reserve installed-root handoff and cold boot for their own operations
   after verified storage, recovery, review and authorization.
3. **Persistent userdata operation, separately gated.** Immediately
   before any authorized write, require the private #24 capture pin,
   unique matching controller and LUN, fresh dual GPT CRCs, equal mirrors,
   valid distinct GUIDs, exact reference labels and sizes, adjacency,
   exact userdata UUID, boundaries, device numbers and sector geometry.
   Check all six LUNs and reject mounts, holders, stale or changed devices.
   Keep the checked handle exclusively bound through the operation. A
   reset, re-enumeration, transport error, loss of thermal evidence or
   timeout must close the write window. Require default-deny transport
   enforcement even for raw parent requests. Test cache flush and power
   loss before use. Only virtual PCI UFS has exercised the kernel filter. Physical
   activation remains disabled. No discard, partition-table adjustment, or whole-disk
   transfer. A sparse host file is not a transfer protocol. Define and
   verify all logical bytes, including holes, before selecting a method.
4. **Verify before changing boot.** With writes closed, independently
   read back the authorized result, check filesystem consistency and
   release hashes, and compare protected evidence and both GPTs. Prove
   boot from the installed release using a separately approved temporary
   bootstrap while the independent rescue path remains available. Treat
   Android as potentially unusable from the first userdata modification.
   Never rely on Android to finish the installation.
5. **Dedicated boot_a operation.** Require an independently reviewed,
   signed and placement-tested boot wrapper, verified original boot
   backup and independent rescue access. Recheck slot, target and all
   artifact digests. Require fresh written approval for this target alone.
   After verification, test a full power-off and disconnected cold start.
   Acceptance requires Denial systemd, graphical session, input, GPU,
   sustained thermal protection, a persisted home marker across another
   disconnected boot and orderly shutdown. Leave the older slot untouched.

## Emergency procedure

**Proposed, blocked for physical use.** If startup fails, stop normal boot
attempts. Use the independently qualified return path. With a reachable
bootloader, a separately approved RAM rescue must run without the installed
root, keep storage read-only by default, repeat the full binding checks
and classify the failure. On a healthy outer store with a damaged release,
stage the trusted replacement beside the damaged image, verify its digest,
sync, atomically publish the image, then publish the selector and sync.
Reopen read-only, check home preservation, verify the release and test
boot with rescue media detached. Any physical repair needs its own exact
approval. A missing home, corrupt outer filesystem, altered GPT, different
UUID, failed readback or loss of bootloader transport stops this procedure.
No automatic formatting, slot fallback, firmware replacement or retry.
Escalate loss of ABL to the [recovery plan](recovery-plan.md#6-if-the-bootloader-becomes-inaccessible).

[Implementation and evidence](../reports/standalone-installation.md)
