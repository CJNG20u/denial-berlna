# Phase 6A · Host evidence and regression gates

**Verified on host** against the preserved [Phase 5H baseline](phase-5h-physical-boot.md)
and the 6A changes based on `2c95bb2914c12fd360e851a940189944919b0137`.
The [dependency inventory](../docs/phase-6a-inventory.md) gives stock,
Motorola, LineageOS and Perpetua evidence. No device access, hardware
enablement, target rebuild, boot image replacement or partition operation.
Recovery readiness remains [NO-GO](../docs/recovery-readiness.md).

## Host results

| Check | Verified result |
|---|---|
| SHA-256 snapshot | All 32,196 regular files passed before and after testing. Image remains 19,468,288 bytes, digest `f41bdd3a…7ae1`. |
| Source and artifact comparison | Both reviewed DTBs, kernel, config, U-Boot, FIT and three embedded components, archive contents and boot image identity passed. |
| Private stock evidence | Effective DT matched `bf1af45a…6abbd`. Checks resolve primary panel, regulator and pin phandles. Altered WLED bases/OVP, LCDB delay, panel and DSI supplies, IRQ and GPU ID were rejected. |
| Public fixture | [Sanitized 5H facts](../tests/fixtures/phase5h.json) matched the pinned private capture, including relative microseconds and eight distinct pending ETMs. Zero init errors preceded Adreno SMMU -110. |
| 6A tests | 15 passed with private stock DT, including negative subtests. Without it the stock mutation case skips. The other tests use ordinary build artifacts. |
| Existing Python suites | 86 passed including 29 memory-contract tests. Other suites cover Phase 4 gates, ramoops, framebuffer, diagnostic encoding, LMB, recovery audit, stock image and ACM logger. |
| Existing shell gates | Kernel storage, DT assertions including 26 carveouts, eight expected DT mutation rejections and static initramfs checks passed. |
| Generic QEMU | Initramfs markers passed, chainload including bad hashes, truncation and LMB failure passed, framebuffer breadcrumbs 20/20. No physical USB coverage in emulation. |

**Failures and fixes.** The DT mutation test copied the preserved input's
read-only mode and fdtput failed. Only its temporary copy now gets owner
write permission. The sandbox denied QEMU's local monitor socket, so the
breadcrumb tests initially failed before guest execution. Repeating the
same suite with local socket permission passed. No change to the emulator
test or kernel was necessary.

## Dependency closure and memory

**Verified for the diagnostic profile.** The archive has static ARM64
BusyBox, 373 applet links, init, diag and three etc files. The safety
check enumerates the actual applets, compares all non-directory paths,
verifies the scripts against source and rejects extra payloads. The test
inserts an inert unknown firmware entry into a temporary newc stream.
The offline baseline verifier also pins the decompressed archive digest.
No modules, firmware or dynamic libraries are admitted. Required early
drivers must be built in. A kernel option set to module does not make
the driver available. Kernel embedded firmware and external built-in
initramfs source must stay empty.

| Object | Actual bytes | Gate |
|---|---:|---|
| Kernel Image / ARM64 header image_size | 47,221,248 / 50,135,040 | 128 MiB shared load/kernel buffer and SYS_XIMG_LEN |
| Initramfs gzip | 1,113,075 | 128 MiB ramdisk allocation |
| Expanded newc | 2,105,344 | 128 MiB conservative 6A host policy |
| Diagnostic DTB | 129,642 | 2 MiB initial allocation plus relocation and padding checks |
| FIT | 18,541,724 | Contiguous 2 MiB-aligned copy in the placement model |

**Verified** — the [placement model](../docs/abl-memory-contract.md)
returned **GUARDED** using the private archived ABL FDT. Relocated DTB
prediction 0xb96dd000. The model checks bank boundaries, reservations,
kernel placement and the actual FIT extent. The initial load address is
external and the unknown ABL FDT address still requires U-Boot's runtime
relocation guard. The expanded limit is a policy choice, independent of the
compressed allocation. Tests exercise both limits, truncation and extra
gzip members. The limit is not a measurement of Linux working-set capacity.

**Inaccessible until a future candidate exists.** No 6B or userspace archive
is qualified. Before changing the admitted set, require exact config, DT,
module ABI and dependency graph, firmware provenance and hashes, loader and
library closure for any dynamic binaries, and a fresh placement calculation.
Test simultaneous archive, decompression, rootfs, framebuffer and application
memory use. Reject any unknown dependency. Do not infer a budget from
MemTotal alone. The immutable 5H profile must remain separately verifiable.

## Reproduce without rebuilding

From the repository root, using the existing private sibling output layout.
The tool prefix in `scripts/lib.sh` supplies host tools when available.
Use only the reviewed local output with the BusyBox and QEMU tests.

```sh
source scripts/lib.sh
b="$OUT_DIR/preserved-phase5h"
a="$b/artifacts"
export BERLNA_STOCK_DTB="$OUT_DIR/device-backup/analysis/dt_a/berlna-effective.dtb"
(cd "$b" && sha256sum SHA256SUMS.baseline && sha256sum --quiet -c SHA256SUMS.baseline)
python3 -I -B scripts/host/phase6a.py "$b" \
  --abl-fdt "$OUT_DIR/device-backup/images/live-abl-fdt.dtb" \
  --stock-dtb "$BERLNA_STOCK_DTB" \
  --capture "$b/fifthboot-live-20261215T003430Z.log"
python3 -I -B tests/test-phase6a.py "$a"
tests/check-kernel-storage.sh "$a/config-berlna-stage1"
tests/check-initramfs-safety.sh "$a/initramfs-berlna-stage1.cpio.gz"
tests/check-dtb.sh "$a/sm7325-motorola-berlna.dtb"
tests/check-dtb-regressions.sh "$a/sm7325-motorola-berlna.dtb"
for suite in tests/phase4-regressions.py tests/test-{ramoops,berlna-fb,berlna-diag,berlna-lmb,lmb-calls,recovery-audit,stock-image,acm-log,memory-contract}.py; do
  OUT_DIR="$b" python3 -I -B "$suite"
done
rd="$a/initramfs-berlna-stage1.cpio.gz"
tests/qemu-initramfs.sh "$a/Image" "$rd"
tests/qemu-chainload.sh "$a/u-boot-qemu-chainload-test.bin" "$b/chainload-qemu" "$rd"
python3 -I -B tests/qemu-breadcrumb.py "$a/Image" "$rd"
```

Compare the manifest hash with the [published digest](phase-5h-physical-boot.md).
Keep all private inputs and raw output outside Git. The ordinary build
validation now invokes the public 6A regressions without requiring private
evidence. Full rebuild, fresh dt-schema run and hosted CI were not run
for this change. The push requests CI skip because the main workflow
would repackage the diagnostic image.

## Recommendation

**GO for 6B host-only implementation** of PM7325B bindings, mocked
sequencing, fault injection and driver development in isolation. Start
with the shared bias state machine and the L10C USB protection tests.
**NO-GO for enabling hardware**, new physical trials, storage or recovery.
The WLED node-name trap, shared LCDB ownership, power sequencing,
calibration, protection handling and rollback must all be addressed.
The [review gate](../docs/first-boot-checklist.md) still applies.
