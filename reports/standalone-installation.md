# Standalone installation · host qualification

**Verified** on 6fbcc59 plus this change. No physical command, package
signature, boot wrapper or device write. The accepted #24 observation is
the baseline. [Procedure and stop conditions](../docs/standalone-installation.md).

| Private output | Bytes | SHA-256 |
|---|---:|---|
| Denial ext4 root | 2415919104 | `c84c134e5f74b931e5204dab4a6c9472288b4213eb8ebdff04ed1c8b68815a77` |
| Dedicated boot_a trial FIT | 28683921 | `6da330860164fb998a7844e22e4c6d560c6fd8b1e99cf8c26410af22e183fe2f` |
| Sparse userdata.ext4, logical bytes | 237371371520 | `30e04899ccd7fc32583eefebb3a8604a0e6472f9e9d322efe022b852721419d6` |

These are individual build hashes. New ext4 filesystems receive new
identifiers. Rebuilds require fresh pins. Keep the entire outputs outside
Git, including the compiled checker and embedded private PARTUUID.

## Reproduction on the host

1. `scripts/host/standalone-root.sh` uses the verified #17 archive and
   exact r6 cpio. It provisions the G2 GPU session, guard for eight zones,
   private display, GPU, touch and DSP dependencies, removes serial root
   autologin, locks root and empty credentials and verifies selected ext4
   contents through debugfs. The 900-second desktop limit remains during
   qualification. The initial fakeroot invocation mishandled standard
   input. The corrected build and e2fsck passed.
2. `scripts/host/standalone-fit.sh ROOT GPT` uses the private root
   directory and Software Fix 17-12 gpt.bin. It compares the private
   capture and reference, embeds the UUID in GPT byte order and runs
   host mutation checks. It reuses the #24 kernel, hardware DT and r6
   parser. Only the boot mode token changes in the DT. The dedicated
   init has no network dependency, ACM shell or installer. It checks
   admission, all six LUNs and the resolved UFS parent, both device
   numbers, geometry, both GPT copies, super boundary and private UUID
   before opening a read-only store. It rechecks the root image digest,
   uses a read-only loop root and temporary etc and var, requires the G2
   probe and renewed thermal admission, then starts systemd directly.
   This avoids the QEMU fixture's kexec dependency. The first compressed
   frame exceeded the budget by 9138 bytes. Level 6 and the corrected
   FIT description length restored the original size. FIT hashes and
   embedded payload checks passed. Placement remains **GUARDED** by the
   existing relocation checks. Persistent ABL acceptance is untested.
3. `scripts/host/standalone-store.sh ROOT FIT GPT` creates a new
   regular sparse file in private output, verifies the matched root pin,
   ext4 consistency, active selector, home ownership and full root
   readback. Its filesystem has 57951995 blocks of 4096 bytes.
4. `tests/check-standalone-bootstrap.sh FIT` exercises the no-media
   refusal in QEMU with the phone kernel and new ramdisk. No interactive
   shell appeared. The initial log check mistook the kernel's absent
   UEFI notice for a missing command. The corrected check passed.
   The offline C write-window model also passed LUN, opcode, payload,
   overflow, FUA and adjacent boundary cases. It is intentionally absent
   from the phone kernel. It grants no access.
5. `tests/check-standalone.sh ROOT` uses an isolated ARM64 virt guest
   and a disposable 6 GiB store. The independent read-only rescue disk
   carries the full root. The Phase 9 stage, verify, sync and rename
   sequence restores a damaged release while retaining the home marker.
   A bad seed is refused before publication. A new guest without rescue
   media checks the disk digest and starts the installed ARM64 systemd
   as PID 1. A temporary unit checks the Denial binary, release and home
   mount. `tests/check-standalone.sh ROOT STORE` checks the full-capacity
   store with a read-only virtio disk. Both passed through systemd and
   filesystem checks. The first test used an invalid systemd output
   setting. A tty service and volatile guest journal corrected it.

The first systemd shutdown reported one loop still in use. A RAM exit
environment initially failed to unmount the old root while child mounts
remained. Releasing those first allowed the loop filesystem to unmount.
The test requires the backing file to disappear before poweroff. The
store was created with the earlier trial FIT before this change. Its
external fit.pins records that build history. The new FIT uses the same
root.pin, checked separately. Neither the root nor the store was rebuilt.

## Limits

**Inaccessible on the phone** — physical writable rescue, protected flush
and reset behavior, durable writable home, systemd shutdown, long-running
thermal safety, persistent boot_a loading and independent cold boot.
The guest uses an emulation kernel and a test unit rather than the
phone desktop. The rescue test assumes a trusted intact outer filesystem.
The trial FIT enforces read-only UFS. An actual installer and emergency
environment require a different independently reviewed storage policy.
There is no approved destructive request.
