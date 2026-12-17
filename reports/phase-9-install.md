# Persistent Denial Mobile · installation and update prototype

**Verified in ARM64 QEMU** on 664244b with the Phase 9 changes in this
commit. Run `tests/check-phase9.sh` with the private boot #17 root,
preserved 5H BusyBox and Phase 7 emulation Image. Temporary images are
regular files under the external output tree. No device is forwarded.
The guest uses virtio disks, a 4 GiB ext4 store and no networking.

## What the guest exercised

1. An empty store produced the rescue marker. A mismatched digest was
   refused. An independently pinned read-only source provided the boot
   #17 root archive and ARM64 **emulation** kernel.
2. [Release functions](../tools/persistent-root/releases) verified hashes,
   extracted the root, staged its kernel and published a selector using
   sync and rename. The host extracted the installed kernel with debugfs,
   rechecked its pin and used it for subsequent guest boots.
3. With installer media detached, the guest selected the installed root,
   bind-mounted shared home and used switch_root into the installed Bash
   as PID 1. A file written under /home survived a second boot.
4. An update added /etc/p9-release in a separate system tree. The first
   selection consumed the trial before handoff. Powering down without
   confirmation left the original release selected on restart. A retry
   rejected a wrong confirmation ID, accepted the correct one, and the
   next boot saw both the update marker and the original home data.
5. `tests/check-phase9-releases.sh` separately exercised kernel-only
   identity changes with synthetic files, damaged kernel refusal, stale
   confirmations, explicit rollback and malformed state.

The first run exhausted the /tmp quota while preparing the update.
The full test moved to private disk space. Forced guest shutdown left a
dirty journal. A read-only check skipped recovery and reported allocation
count mismatches despite returning zero. The test now mounts and cleanly
unmounts the volume in a final guest and rejects filesystem warnings.

## Boundaries

**Verified scope** — single trusted initramfs writer, trusted local
store, pinned archives and kernel bytes. The release ID hashes both
digests. The trial and confirmed selectors are Linux filesystem state,
independent of Motorola slots. A later kernel trial must consume its
selector before actual kernel launch. The QEMU test used the same kernel
for both releases and simulated confirmation. It did not cut power during
extraction or metadata updates. An interrupted stage can leave a
directory requiring offline inspection. Only /home is shared across
releases. System configuration and application state elsewhere require
explicit migration.

**Inaccessible on hardware** — production boot selection, kernel loading,
root integrity after extraction, writable recovery and persistent session
health. The QEMU harness supplies the initramfs and kernel externally.
The probe uses Bash in place of systemd. It does not exercise the desktop
or phone thermal policies on disk. The guest rescue marker powers down.

**Proposed integration** — retain a separately recoverable bootstrap.
Authenticate a release manifest covering kernel, DTB, initramfs, root
and matching modules before use. Keep recovery independent of that root.
Enforce selection before kernel startup, automatic fallback on failed
health confirmation and fail closed into rescue on invalid state.
Bring the boot #17 GPU, firmware, thermal admission and session checks
into the persistent handoff. Remove diagnostic auto-login and replace
the bounded trial guard with reviewed continuous protection before
everyday use. Confirm only after verified service and storage health.
Prove these in emulation and a separately reviewed temporary trial before
any permanent change. [UFS gates and data protection](phase-9-ufs.md).

## Disk kernel handoff and writable rescue fixture

**Verified** with `tests/check-phase9-handoff.sh` on 2da22d3 plus
this change. ARM64 QEMU virt, two CPUs, network disabled, a disposable
128 MiB ext4 volume. The bootstrap and its trusted kernel and initramfs
hashes were supplied outside that volume. Normal boot rejected a broken
selector. A separate rescue boot checked the known release, mounted the
fixture writable, atomically replaced the selector, synced and unmounted.
All five e2fsck passes completed. A fresh boot copied the pinned kernel
and second initramfs from disk to RAM, checked both, unmounted storage
and used kexec_file_load. The second kernel checked the persistent data
marker and switched into the disk root. Both boot and rescue rejected a
damaged second initramfs.

**Limits** — this tests a deliberately small trusted fixture and selector
repair. Both kernel stages use the same emulation Image. It does not
authenticate the mutable disk root, handle hostile filesystems, restore
a missing system tree, or demonstrate a standalone phone bootstrap.
The physical discovery build intentionally has kexec disabled. The
QEMU helper and writable mode are absent from its ramdisk.

**Architecture decision** — keep all 76 non-userdata partitions unchanged.
The existing boot chain loads the installed Android boot image on normal
startup. See [the chainload design](../bootloader/README.md) and
[recovery strategy](../docs/recovery-strategy.md). Boot #17 received
its first stage over USB. No verified path from that unchanged installed
boot chain to a Linux kernel on userdata has been established. A durable
bootstrap needs an independently verified entry point. Do not infer
permission to replace boot_a from permission to repurpose userdata.
Do not change the Android slot, vendor_boot, firmware or GPT.

## Revised installation scope after boot #18

**Owner decision** — development may target a dedicated Denial bootstrap
on boot_a and persistent Linux releases and data on userdata. This
supersedes the earlier constraint on boot_a only. Preserve all other
75 partitions, including boot_b, vendor_boot, vbmeta, bootloader firmware,
calibration and identity. Keep GPT and active slot unchanged. The earlier
76-partition exclusion still applies to the filesystem installer itself.
No Android dual boot or Android restoration target. No automatic authority
to touch either target. Each write needs its own review, recovery evidence
and written approval. The dedicated bootstrap requires an independent
review separate from the temporary discovery review.

**Verified in ARM64 QEMU** — the expanded handoff fixture at 158b6c3
plus these changes puts a pinned miniature ext4 rescue image in the first
initramfs. With the root image missing, ordinary selection refused. The
rescue boot validated the replacement, copied it into a fresh temporary
directory, verified, synced and renamed it, then published the selector.
A fresh boot loaded the second kernel, mounted the verified root image
read-only through loop, bound shared home and read its prior marker.
Both filesystem checks completed. One reported a near-future write
timestamp on the first guest. A damaged second-stage initramfs still
causes refusal. The rescue fixture assumes an intact trusted outer ext4
store. This does not prove repair of corrupt media or a cold phone boot.

**Verified size constraint** — boot_a is 100663296 bytes. The #18
temporary wrapper used 29990912 bytes, leaving 70672384 bytes by simple
subtraction. This is not an ABL placement budget. Fatal 56 shows why
partition fit alone cannot qualify a bootstrap. Keep the initial stage
small and validate its actual placement before any persistent operation.
