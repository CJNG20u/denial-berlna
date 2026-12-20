# Phase 4 progress

## Checkpoint 1

- **Verified baseline.** Work starts on main at `b933545ec817d75e6ef60fd98f98b4539e2b8436`. [Baseline CI](https://github.com/CJNG20u/denial-berlna/actions/runs/49193090967) passed. Phase 4 tests are pending.
- **Scope.** Host-only independent audit, safety regressions, and recovery preparation. Hardware remains UNTESTED. Recovery and all hardware operations remain NO-GO.
- **Next steps.** Inspect the chainloader, kernel policy, DT memory checks and backup verifier. Reuse existing host artifacts for build and emulation checks. Examine official Motorola recovery information and recorded offline evidence before drafting the review gate.
- **Existing evidence.** Start with the private sibling output tree `../denial-berlna-out` and pinned sources `../denial-berlna-src`. Keep private logs and backups outside Git.

## Checkpoint 2

- **Verified host changes.** Kernel fragment disables USB mass storage and UAS, which the baseline built in and as a module respectively. The effective config has a storage/persistent-state gate. The DT checks now verify PMIC IDs, the three HS PHY phandles, typed voltages, reserve cell widths, interval overflow, and enabled-region overlap.
- **Verified host changes.** U-Boot rejects short initrd ranges, uses a subtraction-based FIT scan bound, compares FIT descriptions by length and bytes, stops on reservation failure, and checks environment setter return codes. Snapdragon board reservation reads only 4-byte or 8-byte initrd cells. Early ABL relocation coverage remains open.
- **Verified host changes.** The offline verifier checks all 39 files against both manifests and scopes the Magisk exception to the active boot descriptor. The stock OEM trust root and rollback state remain inaccessible.
- **Executed.** Scratch ARM64 Linux and both U-Boot variants rebuilt with zero build warnings. DT schema reported zero findings and DTC reported the known inherited DSI warning. Static initramfs safety and generic QEMU Linux passed. Legacy packaging, Android v3 chainload packaging, FIT structural validation and all 25 generic QEMU assertions passed, including truncated FIT, wrong description and corrupted hash. The independent backup check passed 39/39 and the offline backup verifier reported zero unexpected failures. Four pre-build regression groups passed.
- **Failed test and correction.** Initial PMIC assertions assumed top-level regulators and reported `Error at '/regulators-0/ldo2': FDT_ERR_NOTFOUND`. Corrected the paths to the compiled RPMh node at `/soc@0/rsc@18200000`. The DTB then passed and a mutated 3.180 V L2B minimum was rejected.
- **Files.** Code changes span `bootloader/patches`, `kernel/configs`, host build and verification scripts, and `tests`. Pre-build synthetic tests are wired into GitHub Actions. No device commands were run.
- **Scratch.** The local symlink-free pointer `/tmp/berlna-audit-current` stores the scratch directory if it survives. Within it, `kernel` has the rebuilt kernel/kbuild and `phase4` has the combined packaging and U-Boot artifacts. `phase4-*.log` files at the scratch root contain details. Reusable private Phase 3.6 backup remains in the sibling output tree.
- **Commands.** Run `python3 -I -B tests/phase4-regressions.py`, then use `scripts/build-kernel.sh`, `scripts/validate-build.sh`, `scripts/build-bootloader.sh`, the two host-only packagers, and `scripts/validate-chainload.sh` with the selected scratch `SRC_DIR` and `OUT_DIR`. Online verification is pending for Phase 4.
- **Next.** Finish recovery-readiness and first-boot gate documents, rerun the final DTB tests, stage privacy checks, and monitor the pushed CI. Recovery still lacks exact stock active boot, a complete trusted restore set, rollback evidence, and verified recovery without a reachable ABL.

## Checkpoint 3

- **Latest verified host change:** b3c26af1080f7e4ab32f133d54fa8ae4a0a5808b pushed directly to main. [Phase 4 code CI](https://github.com/CJNG20u/denial-berlna/actions/runs/49197829348) started. Prior passing hosted baseline is b933545; the Phase 4 run is not yet verified.
- **Completed:** The severity audit, cross-referenced recovery inventory, review-only first-boot procedure and owner checklist are under reports and docs. README, AGENTS and CLAUDE point to the active gate. Official Motorola documentation describes Software Fix Rescue. No verified exact-build download, trusted newer substitute, or supported blankflash path was obtained.
- **Handoff:** Review current CI. For failures read the job logs, then retry the corresponding host command on the scratch artifacts. Retain the inherited DSI warning and all guards. Review early Snapdragon relocation ordering and previous-FDT provenance next. Do not touch the device.


## Checkpoint 4

- **Verified AVB hardening.** The offline parser checks declared vbmeta and descriptor bounds and parent-delegated keys. The real private backup still passed with zero unexpected failures. The synthetic mismatched delegation and truncation cases passed. The trusted OEM root, hashtree coverage and rollback evidence remain open.
- **Failed local invocation and correction.** Running the regression suite outside the host tool environment produced the exact error `FileNotFoundError: [Errno 2] No such file or directory: 'dtc'`. Sourcing `scripts/lib.sh` selects the installed Arch tools; all five groups then passed. Ubuntu CI installs its tools and the Python cryptography dependency before running the tests.
- **Added final DTB mutation tests.** The tests run after positive DTB validation and require reason-specific failures for a voltage change, wrong USB supply phandle and an enabled UFS controller.

## Hosted review gate checkpoint

- **Latest verified code SHA:** 4d54b20f9122db52198d0b895f9d2338bf5a3210. [Hosted run 49198495998](https://github.com/CJNG20u/denial-berlna/actions/runs/49198495998) passed privacy, pinned tooling smoke and five pre-build regression groups, Linux/DTB/BusyBox builds, DT schema, positive and negative DTB assertions, initramfs safety, generic QEMU Linux, both U-Boot builds, v3 packaging, structural chainload and all 25 QEMU chainload assertions. It uploaded logs only. Hosted DT schema reported zero findings and DTC reported the one inherited DSI warning.
- **Verified against the pre-existing host capture.** Three ABL memory banks do not overlap. The captured initrd lies entirely within one bank and outside all 26 recorded fixed carveouts. The captured splash range is in RAM and disjoint from that initrd. This describes the captured Android boot only.
- **Review gate.** Host development is GO. Recovery, temporary hardware boot, persistent install and Denial Mobile deployment are NO-GO. Bootloader relocation and realistic allocation failure recovery remain unverified. Exact stock active boot, a trusted restore set and current device rollback evidence are missing.
- **Resume without rebuilding.** Inspect the linked workflow and the private scratch artifacts before scheduling another build. The next useful work is a host-testable ABL placement contract, ABL failure-mode review, and trustworthy recovery artifact provenance. Obtain human review and explicit written owner approval before leaving the gate.

## Phase 4.5 handoff

Phase 4.5 continues in [`phase-4.5-progress.md`](phase-4.5-progress.md): a
fail-closed placement contract (`scripts/firmware/memory_contract.py`), the
relocation/memory-map hardening in bootloader patch `0004`, 24 new contract
tests, and a re-check of official recovery channels. Host development remains
**GO**. ABL placement verification is **GUARDED host-side** (the ABL load
address is runtime-guarded, not statically known). Recovery, temporary hardware
boot, persistent install and Denial Mobile integration remain **NO-GO**; the
first-boot review gate is unchanged and no device operation is authorized.

## Phase 5G handoff

Phase 5G is recorded in [`phase-5g-progress.md`](phase-5g-progress.md) and the
[independent investigation](phase-5g-independent-investigation.md). The third
physical boot stopped at diagnostic state 21. The cause was an inverted
`lmb_alloc()` result check in patch 0004: `lmb_alloc_mem()` returns 0 on
success. Every physical boot so far carried it. The fix
(`bootloader/include/berlna_lmb.h`) is checked in source, in host C tests, in
the compiled binaries, by the memory model, and by real LMB under QEMU,
including a fail-closed negative case. All earlier boot images are preserved.
The corrected diagnostic image is **UNREVIEWED / NOT AUTHORIZED**. Recovery
readiness remains **NO-GO**; no device operation is authorized.

## Phase 5H handoff

[`phase-5h-progress.md`](phase-5h-progress.md): the fourth boot completed the
U-Boot chainload. Linux then stayed silent and the phone reset ~30.4 s later.
A kernel panic (`panic=30`) is the only reset mechanism found; the watchdog,
regulator cleanup and init are excluded. The berlna DT lacked the
firmware-owned TLMM `gpio-reserved-ranges` and GCC `protected-clocks` that
Motorola's own kernel and every mainline SM7325 phone respect; both are now
added. Linux breadcrumbs (codes 33–44, magenta on panic) and an on-screen
console are in the diagnostic payload only. The new diagnostic image is
**UNREVIEWED / NOT AUTHORIZED**; recovery readiness remains **NO-GO**.

## Phase 5H final safety review

[`phase-5h-final-safety-review.md`](phase-5h-final-safety-review.md): author
review of diagnostic image `f41bdd3a…7ae1` (19,468,288 bytes) after CI runs
49418745343 and 49424385294 passed. It verified:
- the artifact, against the built kernel and DTB;
- the framebuffer write bounds, in source and in the compiled code;
- the `simpledrm`/`dispcc`/GDSC interactions;
- that the firmware protections take effect;
- the panic diagnostics.

Verdict: **technical GO** for one RAM-only boot, conditional on an
independent review (or the owner's explicit acceptance of the author review)
and fresh written owner approval. Recovery readiness remains **NO-GO**.

## Phase 5H physical result and Phase 6 planning

- **Verified** — [fifth boot](phase-5h-physical-boot.md) reached a Linux ACM
  shell. Init reported zero errors before the Adreno SMMU timeout. The
  private 5H snapshot passed SHA-256 verification for 32,196 regular files.
  The exact image digest identifies the baseline given dirty build metadata.
- **Verified** — [5H CI](phase-5h-final-safety-review.md) passed on
  `a1bf023` and `fed1fc3`. Documentation reviewed against `5b181ab`.
  No new build or hardware test. Documentation push requests CI skip to
  honor the no-rebuild constraint.
- **Assumption** — the [Phase 6 sequence](../docs/phase-6-plan.md) remains
  untested. Internal storage remains disabled. Recovery and device access
  remain **NO-GO**.

## Phase 6A · Dependency inventory and host regressions

**Verified** — [6A report](phase-6a-progress.md) covers the 6A changes
on `2c95bb2`. All 32,196 preserved regular files reverified. 15 new and
86 existing Python tests passed, plus storage, DT, initramfs, QEMU chainload
and 20 breadcrumb checks. Placement remains GUARDED. The read-only scratch
copy failure was fixed in the mutation test. QEMU's denied monitor socket
required a permitted offline rerun. No new build, target changes or device
access. Push requests CI skip to prevent automatic diagnostic repackaging.
**Recommendation** — 6B host work only. Recovery and hardware remain NO-GO.

## Phase 6B · Host-only PM7325B model

**Verified** — [6B report](phase-6b-progress.md) records results on the
changes based on `eb665ec`. Eight sanitizer test groups, 22 binding
mutations, isolated ARM64 object, both 5H trees, 101 existing Python tests,
QEMU and 32,196 snapshot hashes passed. Initial compile, schema, leak
checker and shell issues are recorded in the report. No boot artifact or
hardware change. The push requests CI skip to avoid repackaging.
**Recommendation** — 6C host-only feasibility. Hardware and recovery NO-GO.

## Phase 6C · Offline Tianma panel and DSC

**Verified** — [6C report](phase-6c-progress.md) records the work based on
`63d6724`. Stock and Lineage agree on 48 packets. Both PPS generators
agree on 128 bytes. Seven new Python tests, four C panel groups, isolated
ARM64 object, pinned timing and allocation helpers, 6B tests, 101 earlier
Python tests and generic QEMU passed. All 32,196 baseline files reverified.
Fixed header, duplicate macro and rectangle field errors. The push requests
CI skip to prevent repackaging. No device operations or bootable changes.
**Recommendation** — GO for isolated 6D host work. Physical DSC throughput
and handoff remain unverified. Hardware and recovery remain NO-GO.

## Phase 6D · Native MSM candidate, host only

**Verified** — [6D report](phase-6d-progress.md) records the work based on
`37d330f`. Scratch-only board candidate, real panel driver, MDSS late-reset
patch and `DRM_MSM` DPU/DSI/7 nm PHY build compile for ARM64 in a separate
object tree. Handoff, flips, vblank and recovery passed **in simulation
only**. No device operations, PMIC writes, storage change or 5H rebuild.

| Regression | Result |
|---|---|
| `tests/check-phase6d.sh` | Scratch base DTB byte-identical to 5H, candidate delta exact, 17 unsafe DT mutations and 8 invalid panel nodes rejected, dt-schema clean, PHY/PLL and 9 simulated groups under ASan/UBSan, ARM64 MSM, panel and patched MDSS objects |
| 6B | 8 RAM groups, ARM64 adapter, 22 binding mutations, both 5H trees with L10C exclusive to the USB PHY |
| 6C | 7 Python tests, PPS and link helpers, ARM64 mock panel |
| 6A and earlier | 101 Python tests, storage, initramfs and DT regression gates. Placement GUARDED |
| Generic QEMU | Initramfs markers, chainload with fail-closed cases, framebuffer breadcrumbs |
| 5H baseline | All 32,196 files and image SHA-256 `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` before and after |

Fixed during the work: a driver refcount asymmetry found by the model,
zero-length command sleeps, and the test issues listed in the report. The
push requests CI skip to prevent repackaging.
**Recommendation** — GO for 6E host-only input and independent review of
6D. Physical display tests, hardware and recovery remain NO-GO.

## Phase 6E · Novatek touch candidate, host only

**Verified** — [6E report](phase-6e-progress.md) records the work based on
`cf8bd91`. The Perpetua `nt36536` SPI driver gains a `novatek,nt36675-spi`
variant (L's packed report and checksum, read-only identification through
the stock reset register, L's CRC download order, reset line never driven,
pinned firmware SHA-256, bounds-checked header parser). An SPI13 candidate
sits on top of 6D. The ARM64 module links in scratch against the 6D tree.
6D's restart PHY timing blocker narrows to links that were never taken over.
No device operations, firmware loading, PMIC writes, storage change or 5H rebuild.

| Regression | Result |
|---|---|
| `tests/check-phase6e.sh` | Patch applies to pinned P, digest matches the private image, touch delta exact with 23 unsafe mutations and 8 invalid binding nodes rejected, dt-schema clean, 9.6 MHz exact, PHY minima, 200,000 frames equal to L, replay, malformed, recovery, timeout and parser tests under ASan/UBSan, ARM64 module with every import exported |
| `tests/check-phase6d.sh` | Unchanged: 17 mutations, 8 binding cases, 9 simulated groups, ARM64 MSM, panel and MDSS objects |
| 6B, 6C | 8 RAM groups, 22 mutations, both 5H trees; 7 Python tests, PPS, ARM64 mock |
| 6A and earlier | 101 Python tests, storage, initramfs and DT regression gates. Placement GUARDED |
| Generic QEMU | Initramfs markers, chainload with fail-closed cases, framebuffer breadcrumbs |
| 5H baseline | All 32,196 files and image SHA-256 `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` before and after |

**Recommendation** — independent review of 6D and 6E. 6F Adreno hardware
work NO-GO; 6F host-only inventory conditional on that review. Recovery
remains NO-GO.

## Phase 6E.1 · Touch lifecycle remediation, host only

**Verified** — [6E.1 progress](phase-6e1-progress.md) records the patch
stack based on `f789cf0f9cdd06cbb2534c49d1f89e676b3abb60`. The isolated
ARM64 module and built-in checks, synthetic archive, decoder and rail tests
passed. The first fixture path collision was corrected. Phase 6B through 6E,
the 6A inventory, 101 Python tests, storage, DT and initramfs gates passed.
Generic QEMU passed including the framebuffer rerun with monitor access.
The 5H snapshot stayed unchanged, including the image SHA-256
`f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1`.

**Inaccessible** — Hardware timing, takeover, shared rails and wake behavior
remain unverified. No independent approval is claimed. Recovery and hardware
remain **NO-GO**. No Phase 6F work. CI skip requested to avoid packaging.

**Verified KUnit** — All 21 fixed cases passed with 229 allocation faults
in the final sweep. The 6E control reproduced the four expected failures
and the follower use-after-free under KASAN. The KTAP negative tests
rejected 28 mutated transcripts. No hosted test result is claimed.

## Phase 6E.1 · Review of Codex's remediation

**Verified** — [6E.1 review](phase-6e1-review.md): Claude Code reviewed Codex's
0002/0003 and reran `tests/check-phase6e1.sh` at `6553349` (21/21 KUnit, 229
faults, 6E control UAF reproduced, 5H unchanged). H1, M1, M2, L1, L2, L4 and L5
are fixed. Five non-blocking maintenance items were recorded.

**Not met** — No DeepSeek review exists locally. 6D and 6E 0001 have only the
author's self-audit. 6F host-only waits for that independent review. Recovery
remains **NO-GO**.

## Phase 6E.1 · Maintenance R1–R5 and review packet

**Verified** — The runner now keeps private evidence (`$OUT_DIR/phase6e1-runs/`)
on every exit. Touch identification retries bus errors at most 3 times per
binding. The KUnit option has no default, and a production-config guard
protects image configs. R4 hashing is a recorded decision. `tests/check-phase6e1.sh`
passed: KUnit 22/22, LEGACY 4 fail / 18 skip with only the expected
use-after-free, and 5H unchanged. The [review packet](phase-6de-review-packet.md)
maps 6D and 6E for an independent reviewer.

**Not met** — No independent review of 6D, 6E 0001 or these maintenance
changes. Phase 6F has not started. Recovery remains **NO-GO**.

## Phase 6F · Adreno 642L host-only candidate (owner deferral)

**Owner decision** — The owner approved 6F host-only work in writing and deferred
the independent review of 6D/6E. That review stays mandatory before any
integrated hardware test. No independent review is claimed.

**Verified** — [6F progress](phase-6f-progress.md): a GPU-only DT candidate,
a config delta and `tests/check-phase6f.sh`. The checks cover pinned sources,
the private stock DT, the DT delta, 23 rejected mutations, schema, an exact
eight-option config delta, and a full ARM64 Image with 0 warnings. 5H is
unchanged. Findings: F1 (an unknown fuse reaches 550 MHz where stock caps
0x60 at 450 MHz), F2 (no speed bin enables 900 MHz), F3 (no zap node selects
the SECVID write) and F4 (`separate_gpu_kms=1` is required).

**Not done** — Mesa, firmware and runtime. The berlna ZAP is Inaccessible.
Images and device steps are **NO-GO**. Recovery remains **NO-GO**.

## Phases 6G/6H · Official Denial Mobile stack, device definitions, roadmap

**Verified (host; signed packages inspected, never executed)** —
[6G](phase-6g-progress.md): Denial's `mesa-denial` (Mesa `98a55f45`) carries the
A642L's A635 family in freedreno and Turnip, with no software rasterizer.
`deniald` implements drm-syncobj, dma-buf, presentation, text-input and
input-method. [6H](phase-6h-progress.md):
- a Perpetua-format berlna device and the first `sm7325.config`, which resolve
  with Perpetua's `devices/config`, pass the storage gate and satisfy every
  `droidloom-doctor` kernel check;
- a phonewave-format `devices/berlna`;
- locked package sets resolved from the signed repositories: minimal 303
  packages (332/1,392 MiB), full 455 (633/2,258 MiB), with Droidloom 461
  (1,579/4,859 MiB);
- a hardware dependency matrix and a roadmap to the first graphical boot.

**Blockers** — Perpetua has no v3 boot writer. Firmware lives on the UFS `modem`
partition, so it needs private RAM delivery or approved storage. A graphical
rootfs cannot fit the 96 MiB boot partition. Droidloom cannot run RAM-only. No
device step. Recovery **NO-GO**. Independent review outstanding.

## Phase 6F · F6 thermal/eFuse finding

**Verified (host)** — 5H's DT has TSENS and 28 thermal zones. The GPU zones
match stock (passive 95 °C, critical 110 °C), but no TSENS driver is built.
`QCOM_TSENS` depends on `NVMEM_QCOM_QFPROM`, which Phase 3 and the storage gate
forbid. SC7280's tsens-v2 reads no eFuse, so two options are checked as
proposals:
- **Option A:** driver built, `efuse@784000` still disabled. TSENS resolves,
  and the storage gate flags only QFPROM.
- **Option B:** a one-region `read-only` eFuse node with no write path, for
  the GPU speed bin.

Neither is in a candidate. **The GPU hardware step is blocked on this
decision.**

**Blocked host work** — A RAM-loadable Denial rootfs needs the packages'
aarch64 install scriptlets run under QEMU, which needs owner approval. A v3 boot
writer is integrated-candidate packaging, which is gated.

## Phase 7 host-only transfer checkpoint

**Verified** on `25b124b` plus this transfer change. Reused the built
303-package root and virt kernel. QEMU resumed a cut transfer, rejected
corruption and excess memory demand, and reached systemd as PID 1.
All six error paths released both mounts. An empty retry fixture initially
failed size validation and passed after correction. See the
[commands, measurements and saved evidence](phase-7-transfer.md).
Local tests only. No CI result claimed. Hardware and packaging gates unchanged.

## Phase 7 graphical integration checkpoint

**Verified locally** on `9a6bd0b` plus this change. The 303-package RAM
root reached D-Bus and logind and correctly lacked Qualcomm DRM in QEMU.
An existing 306-package Mesa variant kept the identical Denial shell and
compositor. QMP touch stalled, disk journal replay interfered with cmp
and an early graphical RAM run caught the Welcome loading screen (19/20).
That run still delivered a key from the built-in keyboard to GTK and
recovered from forced compositor exit. See the [final test measurements
and hardware checklist](phase-7-graphics.md). The preserved 5H baseline
passed all 32,196 checksum entries. No hardware operation or packaging.
CI skipped for this host-only change. Hardware stays NO-GO.

**Verified final run.** Welcome retained focus in two intermediate runs
(20/23 and 19/23). With Denial's onboarding marker in the temporary
guest, `PHASE7_ONLY=graphics tests/check-rootfs-transfer.sh` passed
23/23 including real Wayland text entry, restart and guest poweroff.
The home screen was visible by 121 s. The clipped GTK dialog, memory
growth and first-run behavior remain open.

## Phase 7 portrait client and repeat launches

**Verified locally** on `957749a` plus this change. The original GTK
dialog exceeded its Wayland bounds. Changing the app scale alone still
left clipped controls. A client-specific portrait height and an emulation
settings seed resolved clipping for Zenity. The first portrait test
ended with status 143. The full retry passed 46/46 checks and six
offline tests passed. RSS rose across the first two launches and remained
elevated after idle. See [measurements and evidence](phase-7-client.md).
CI skipped. Host only, hardware still NO-GO.

## Phase 8 · First graphical boot preparation (host only)

**Verified locally** on `942a2c6` plus this change. See the
[Phase 8 report](phase-8-progress.md) and the
[physical trial plan](../docs/phase-8-first-graphical-boot.md).
- One integrated ARM64 Image: 6D display and the Tianma panel built in, and
  6E.1 touch. Two DTBs (display, display-touch). The config delta is exactly
  the recorded 18 options; the storage gate passes; GPU, TSENS and eFuse
  are absent.
- A static KMS test keeps the running mode and checks orientation and touch.
  A PID-1 RAM-root step was validated in QEMU with the real 588 MB root.
- A 307-package display root with exported kms_swrast selection and `cmp`,
  and a bounded-session guard.

Fixed before any hardware use: an un-exported `LIBGL_ALWAYS_SOFTWARE`, a
missing `cmp`, and a fetcher that could not switch roots from the ACM shell.
**Recovery remains NO-GO** for full restore. The RAM-only return path is
evidenced by boots 1–4, and boot 5's return is unrecorded. No packaging, no
device operation, no independent review claimed.

## Phase 8 · P8-1 readiness (host only)

- **Owner report** recorded: the fifth boot returned to Android and the phone
  works normally. There is no slot or vbmeta record for that return. It is
  labelled owner-reported, separately from the verified records of boots 1, 2
  and 4.
- **Phase 8 artifacts re-verified** by SHA-256. The P8-1 inputs are frozen in
  `kernel/phase8/p8-1.inputs` and `p8-1.cmdline`.
- **Packaging workflow** `scripts/host/phase8-package.sh`:
  - `validate` builds the payload DTB and FIT only in a temporary directory,
    and passes the FIT hashes and the ABL placement contract (GUARDED, as for
    5H). It writes no boot image.
  - `package` refuses without an external review record that names every
    digest.
- **Review packet**: [phase-8-review-packet.md](phase-8-review-packet.md).
- Stopped at the independent review gate. No boot image exists, and there was
  no device operation.

## P8-1 independent review · NO-GO

**Verified** at `6f47719fc93aab237c29d1495f3171fd03cf8bbd`.
[Independent report](phase-8-p8-1-independent-review.md) records the clean-tree
runner failure, status-only workaround, successful full rebuild, matching
masked Image and DTBs, unchanged 5H baseline and passing host validation.
Strict KMS discovery rejects the selected driver. Probe failure can release
VDDI under inherited bias. Watchdog output can block. Recovery and thermal
gates remain open. No approval record, packaging or device access.
Local validation only. CI skip requested, no CI result claimed.

## P8-1 NO-GO corrections · ready for targeted re-review

**Verified locally** at `434ceb1` and the following pin commit. H1 (`msm-kms`),
H2 (VDDI parked, not dropped, across probe failures), M1, M2, L1 and L2 are
corrected with regression tests. Packaging now enforces pinned derived
digests and a signed, exact review record. Thermal limits are clarified. New
pins are in `kernel/phase8/p8-1.inputs`; the DTBs are unchanged. See
[packet §7](phase-8-review-packet.md). Recovery readiness stays NO-GO. No
approval record, package or device operation. Host only. CI skip requested,
no CI result claimed.

## P8-1 targeted independent re-review · NO-GO

**Verified locally** at `834f9a2a95c18b3fe522c8824f50392898cce13f`.
[Review and rebuild](phase-8-p8-1-independent-rereview.md) confirm H1,
P8-1 H2, M2, L1 and L2 closed. Clean rebuild matches both DTBs, masked
Image and initramfs. Validation enforces derived pins. M1 still accepts a
late final flip. Signature verification can read different bytes from
the parser and conflicting decisions pass. KMS runner exited 1 during
cleanup despite passing assertions. Recovery and thermal gates remain
open. No approval record, packaging or device operation. CI skip requested,
no CI result claimed.

## P8-1 second re-review corrections · ready for targeted re-review

**Verified locally** at `f9d3021` plus the pin commit. The review record is
parsed and verified from one byte string, and conflicting decisions are
refused. A late final flip is failure 7. The runner EXIT traps tolerate an
empty or already exited PID. The kernel and DTBs were reused unchanged. The
initramfs and FIT were repinned, and `validate` passed. See
[packet §8](phase-8-review-packet.md). Recovery readiness stays NO-GO. No
approval record, packaging or device operation. CI skip requested, no CI
result claimed.

## P8-1 author re-check of packet §8 · not independent

At `f9892f8` Claude Code reproduced all four §8 steps: tests, the initramfs
rebuild (`490e072c…`), and `validate` (rc 0). See the
[author re-check](phase-8-p8-1-author-recheck.md). **No approval record was
issued.** The author cannot review its own fixes, and the owner must sign
the record. Independent review by Codex is still required. Recovery and
thermal gates remain open. No packaging or device operation. CI skip
requested.

## P8-1T thermal layer · host only

**Verified locally** at `cebdcaf` and the following pin commit. The PMK8350
ADC7 and ADC-TM5 gen2 now read four stock board thermistors, with kernel
trips at 45000 (cpufreq cooling) and 60000 (forced power-off). The values
are in the stock table unit, °C × 1024. This is an additive variant: P8-1's
pins and DTB are unchanged. The owner-reported fresh Android baseline is
recorded. The recovery gaps were re-checked, are unchanged, and cannot be
closed from the host. Remaining work: independent review, owner thermal and
recovery decisions, a signed record and exact-operation approval
([readiness](phase-8-p8-1-readiness.md)). No approval record, packaging or
device operation. CI skip requested, no CI result claimed.

## Original P8-1 independent review of packet §8

**Verified by Codex CLI at a6710d8.** GO for host packaging subject to
owner gates. Carried forward the [independent rebuild and prior findings](phase-8-p8-1-independent-rereview.md).
Reviewed 196e1b8..f9d3021. The parser and verifier share one buffer,
late completions fail before counting, and EXIT cleanup handles empty PIDs.
The review-record, runner-trap and KMS suites passed locally including
the late 300th flip (exit 7), watchdog and QEMU. No CI run.
Run 20261216T003124Z-434ceb1962b2 passed SHA256SUMS and RESULT.
No kernel rebuild. A scratch phase8-initramfs.sh reproduction matched r3.
Only the KMS binary changed across 397 r2 entries. Original
phase8-package.sh validate passed all pins. The external record
p8-1-review-f9892f8 passed parsing with 11 digests. Owner recovery decision
and signature pending. No package or device operation. Hardware remains NO-GO.

## Sixth physical boot (P8-1) · refgen finding · P8-1T repinned (host only)

**Owner-reported, log-verified.** The packaged P8-1 image ran: the FIT
hashes equal the P8-1 pins. It reached `KERNEL-OK`, `USB-CONFIGURED` and
`SHELL-READY` with `errors=0`, which counts only init's own steps. The owner
returned to Android after ~4 min 28 s. No command or `KMS-*` marker was
logged, and native takeover was **not demonstrated**. **Verified on the
host:** the SC7280 DSI requires `refgen-supply` (`regulator@88e7000`, the
same block as stock), and `CONFIG_REGULATOR_QCOM_REFGEN=m` with a module-free
initramfs means `msm_dsi` can never probe. simpledrm kept the console. Fixed
in P8-1T only, at `60a2584`, with a new display supplier gate. P8-1 still
reproduces its pinned masked digest. The new P8-1T pins pass `validate`.
See the [sixth-boot report](phase-8-sixth-boot.md) and
[packet §10](phase-8-review-packet.md). No device operation, packaging or
approval. Independent review is required. CI skip requested, no CI result
claimed.

## P8-1T packaging prerequisites for the seventh boot (host only)

**Verified locally.** `phase8-package.sh` gains `P8_VARIANT`: only `p8-1` (the
default) or `p8-1t`. P8-1T has its own package directory, so the sixth-boot
P8-1 package is preserved. `tests/check-phase8-package-variant.sh` passes:
every refusal case passes, nothing is written, and the P8-1 package is
unchanged. An unsigned draft record (decision `pending`) with the P8-1T
digests is outside the repository. The kernel build and pins from `60a2584`
were reused, with no rebuild and no emulator tests.
The [seventh-boot procedure](../docs/phase-8-p8-1t-seventh-boot.md) lists the
commands and expected U-Boot hashes. Still open: independent review
(packet §9–§11), the owner's signature, `package`, the owner's recovery
decision and written approval. No image was produced, no key was used and
there was no device operation. CI skip requested.

### P8-1T independent review at 0c140a6

**Verified** host variant test passed, but [review](phase-8-p8-1t-independent-review.md)
blocks packaging. The pinned kernel permits refgen switching and unused
regulator cleanup. No approved record issued. Existing 60a2584 builds reused.
CI status inaccessible from local evidence.

### P8-1T refgen hold after the NO-GO

**Verified** against 0c140a6 plus the [§10 correction](phase-8-review-packet.md#10-refgen-lifecycle-correction).
Run `20261216T023300Z-60a2584eac9d-refgen` reused the manifest-checked
60a2584 Image and config. Decompiled diffs of both rebuilt DTBs show only
the always-on flag. Storage gate passed. The sandbox blocked LeakSanitizer,
then `tests/check-phase8-thermal.sh` passed outside it with sanitizers and
25 rejected mutations per pair. Validation rejected the stale derived
pins as expected. After repinning, the §11 variant test passed, P8-1 stayed
byte-identical and the old thermal run failed the DTB pin. All eleven new
draft hashes matched. Independent re-review and owner signing remain open.
No package or device operation. CI skip requested.

### P8-1T refgen hold re-review at cbdc312

**Verified** [re-review](phase-8-p8-1t-refgen-rereview.md) PASS for host
packaging. The pinned regulator paths keep an always-on refgen enabled
through registration, DSI unwind and late cleanup. The Image and config were
reused byte-for-byte. Both DTBs differ from the 60a2584 run only by the flag
and rebuild byte-identically from the committed sources. Results: thermal
test, supplier gate, `validate` and the variant test passed; the old run
fails its DTB pin. An unsigned record with decision `approved` is in
`$OUT_DIR/p8-1t-refgen-review`. Still open: owner signature, `package`,
recovery decision and written approval. No package, key use or device
operation. The owner accepted the split review on 2026-12-15.

### P8-1T packaged

**Verified** On 2026-12-15 the owner signed `$OUT_DIR/p8-1t-refgen-review`
(`ssh-keygen -Y verify` reported a good signature). With the owner's
authorization, `P8_VARIANT=p8-1t phase8-package.sh package
20261216T023300Z-60a2584eac9d-refgen` then ran (rc 0). All 7 inputs, the
cmdline and the 3 derived digests matched. The signed record was accepted and
the v3 layout check passed. `sha256sum -c SHA256SUMS` passed. Image
`chainload-phase8-p8-1t-UNSAFE.img`: 20,467,712 bytes, SHA-256
`a220b2d0391824b6da961648f10cf13155d37207e4dd2e43d8b9d8ffcce3947b`. The P8-1
package is unchanged. No rebuild and no device operation. Still open: the
owner's recovery decision, a fresh read-only Android baseline, and written
approval of one `fastboot boot` of this digest.

### P8-1T seventh boot and reset investigation

**Verified** [seventh boot](phase-8-seventh-boot.md): the owner approved one RAM-only
boot of `a220b2d0…947b`. U-Boot verified the pinned kernel, DTB and ramdisk.
Linux reached `SHELL-READY` at t + 2.2 s, then the phone reset with no message
at t + 6.25 s. It passed through an unidentified `22b8:2eb7` stage and a
self-restart, then returned to Android with slot, vbmeta, build and Magisk
unchanged. pstore was empty. Leading hypothesis (**Assumption**): a false
critical thermal trip followed by the 5000 ms forced power-off. **Verified**
supporting code facts: the timing matches, and the pinned ADC7 conversion
ignores its 10 ms timeout and can return code 0, which maps to about 127 °C.
The stock driver waits 501 ms and fails. The MSM bind is not excluded.
Host-only changes:
- the initramfs boot watch and the `/sbin/poweroff` request recorder, tested
  statically and in QEMU (rc 0);
- a proposed ADC7 patch, not applied and not compiled.

No kernel rebuild, no pin change, no limit change and no further device
operation. The P8-1T image must not be booted again. The next trial is a
reviewed P8-1T-W diagnostic variant.

### P8-1T revision 2 candidate

**Verified** [candidate](phase-8-p8-1t-r2-candidate.md): `PHASE8_THERMAL=1
tests/check-phase8.sh` at clean 770dbdd passed (run
`20261216T031952Z-770dbdde7263-thermal`). Image `4726e4fc…`, masked
`ab299ec5…`. The config is identical to the seventh boot; the only change is
the ADC7 patch. Initramfs r4 is `0d7dc285…` and rebuilds byte-for-byte. The
ADC7 host test shows patched equal to stock in six cases. Thermal,
initramfs and variant tests passed, and `validate` passed twice. Derived
digests: kernel.gz `0932fb82…`, payload.itb `12a6a602…`; payload.dtb
unchanged. The seventh-boot package is preserved aside. Host evidence shows
no static MSM binding blocker; runtime takeover risks remain. Independent
review (not Claude Code), owner signature, package and boot approval are
open. No signing, packaging or device access.

## P8-1T revision 2 independent review at 1ec1882

**Verified** [Codex CLI review](phase-8-p8-1t-r2-independent-review.md)
of 770dbdd and 1ec1882 gave GO for host packaging only. Reused the checked
kernel run. Thermal and initramfs suites passed after sandbox failures
with LeakSanitizer and newuidmap. QEMU kernel-helper probe, supplier checks,
variant refusals and all 11 digests passed. Repeated ADC errors can disable
a zone. Physical boot remains NO-GO. Approved record prepared unsigned
outside the repository. No candidate packaging, device access or CI run.

## Eighth boot evidence and KMS follow-up at 1ec1882

**Verified** [native console takeover and archived evidence](phase-8-eighth-boot.md).
Owner-supplied capture reaches 475.07 s. Signed P8-1T r2 image 37cd3711…
retained unchanged. KMS card1, QEMU motion and console cleanup, thermal
including 16384 Motorola comparisons, package validation and display root
checks passed with the host test delta. Root check retried after sandbox
newuidmap failure. Peak charging value 59584 leaves 416 units to critical.
Physical graphics NO-GO pending thermal and recovery clearance. No CI,
new package, kernel rebuild or device access in this follow-up.

## P8-1T thermal and graphical operation packet · follow-up to 1ec1882

**Verified** [guard tests and scratch root QEMU](phase-8-progress.md)
passed 15 guard fixtures, root checks and transfer to systemd with the
expected sensorless startup refusal. Archived eighth-boot manifest
rechecked. [Independent operation packet](phase-8-kms-operation-review.md)
prepared for review. Physical NO-GO remains due to heat and recovery.
USB contribution **Inaccessible** without matched measurements. No
physical commands, kernel rebuild, threshold increases or CI run.

## Charging signal path · 2b2a6c1 plus focused host replay

**Verified** [charging signal-path investigation](phase-8-charging-path.md).
Owner Android chg_therm 36280 versus eighth-boot 59450 implies a 22.63 °C
difference in the established units. The archived Android FDT, effective
DT and Linux payload select SID 3 GPIO2 through monitor slots 4, 2 and 3
respectively. `python3 -I -B tests/check-phase8-charging.py` passed all
three routes and 768 register fixture cases. Shell syntax passed for the
updated read-only comparison draft. Actual bias, heating and USB causality
remain **Inaccessible**. No code change to the image, kernel rebuild, CI
or device access. Physical NO-GO continues.

## Phase 8 owner evidence collection · follow-up to 2b2a6c1

**Verified** Fish syntax and both embedded shell snippets for the
[owner-only thermal and GPIO observations](../docs/phase-8-thermal-comparison.md).
[Charger policy and pinctrl evidence](phase-8-charging-path.md) support
further measurement. Actual GPIO bias and charging behavior remain
**Inaccessible**. No device access, replay, rebuild or CI. Physical NO-GO.

## Owner thermal captures · follow-up to 2b2a6c1

**Verified** [A/B/A2 evidence](phase-8-charging-path.md). B showed
charging and only +0.81 °C versus A. Original GPIO discovery was
inconclusive. Revised read-only identity checks passed Fish and shell
syntax and seven host filesystem cases. Live bias, Linux input power
and local temperature remain **Inaccessible**. No ADC replay, rebuild,
device commands or CI. No change to the signed image or physical NO-GO.

## P8-1T early ADC evidence build · preparation at 2b2a6c1

**Verified** by owner report the stock controller is PM7325B SID 3,
pinctrl@8800. pinconf-groups is inaccessible. Android discovery stops.
Prepared an opt-in host kernel patch for a bounded GPIO2 snapshot before
IIO registration and logging the first two existing ADC7 requests per
thermistor. No hardware fix or policy change. Build evidence and review
pending. Physical NO-GO remains.

## P8-1T-ADC r1 · host candidate

**Verified** [run and review packet](phase-8-p8-1t-adc-candidate.md).
Owner confirmed SID 3 pinctrl@8800. Bias remains inaccessible and
Android discovery ends. Kernel at `9242142`, guest launcher checks and
two FIT validations passed. The original r2 archive verified. No CI or
device access. Independent review pending. Recovery, thermal clearance
and separate owner approvals remain open. Physical NO-GO.

## P8-1T-ADC r1 independent decision

**Verified** at 8d48b35 with kernel 9242142. [Independent review](phase-8-p8-1t-adc-independent-review.md)
grants host packaging GO subject to owner signature and package rechecks.
Unsigned record prepared. Eight hashes recomputed, three derived pins
checked against prior validation evidence. No new CI or hardware access.
Physical boot and graphics remain NO-GO pending their separate gates.

## Ninth boot · GPIO2 bias evidence

**Verified** [capture and stock decode](phase-8-ninth-boot.md) for the
8d48b35 candidate. Enabled MV digital input with nominal 10 µA pull-down,
34b code 3349 twice. Loading is the leading hypothesis. All 72 thermal
samples fail KMS admission. Native display retained. Proposed bias-only
correction awaits review. No kernel edits, rebuild, CI or device access.

## P8-1T-GPIO r1 · host candidate

**Verified** [review packet](phase-8-p8-1t-gpio-candidate.md). Kernel
`f9bda21` built once against the preserved display DTB. All 36 probe
and 9 log cases passed, as did ARM64 guest admission and FIT validation.
Physical bias change and sensor response remain untested. No CI or
device operations. Independent review, recovery and separate owner
decisions remain outstanding. Physical and graphical NO-GO.

## P8-1T-GPIO r1 independent decision

**Verified** d79cffa with kernel f9bda21. [Independent review](phase-8-p8-1t-gpio-independent-review.md)
clears host packaging subject to owner signature and package checks.
All 11 pins agree using existing derived validation. Unsigned record prepared.
Physical boot and graphics remain NO-GO pending PMIC ownership, Android
restoration, recovery, thermal evidence and separate approvals. No new CI
or device access.

## Tenth boot · SPMI ownership

**Verified** [GPIO r1 rejection trace](phase-8-tenth-boot.md) at d79cffa
with kernel f9bda21. The Qualcomm arbiter refused the write before bus
submission based on the mapped owner. Stock enforces the same condition.
Both charging codes were 3197. No exception justified. Preserve display
and thermal gates. Host inspection only, no build, CI or device access.

## P8-1T-ADSP r1 host candidate

**Verified host-only** [ownership investigation and candidate](phase-8-adsp-ownership.md)
on d79cffa plus uncommitted changes.

- The scan-boundary difference (Perpetua also bounds the scan by the
  FEATURES APID count) cannot explain the gap, because the stock kernel
  never writes GPIO2.
- The stock ADSP `charger_pd` has its own PM8350B-class VAdc with a static
  GPIO configuration step and `chg_therm` handling. Android boots it, the
  stage-1 image does not.
- The mainline Nothing spacewar port reads the same 0x34b channel with ADSP
  and pmic_glink enabled.

Candidate:
- The stock ADSP is started manually by the owner, through mainline PAS and
  the in-kernel pd-mapper, with no pmic-glink.
- A read-only GPIO2 watch (0004) replaces the refused write (0003).
- A cmdline dyndbg dumps the arbiter ownership table once.
- The boot is evidence-only: the existing full-history rule refuses KMS in it.

New host tests passed: ADSP watch, start helper, log parser, firmware pins,
ADSP initramfs with a QEMU guest. ADC r1 and GPIO r1 repacks are unchanged.

Harness defect fixed: a linker SIGBUS on a full tmpfs recorded
`verdict=PASS` with no Image (runs 141901Z and 142659Z). `check-phase8.sh`
now requires its final marker before recording PASS.

Build PASS: run 143408Z, Image `5b83c75b…`, ADSP DTB `66d6134d…`, existing DTBs unchanged.

**Update, owner decision on the firmware source:** use the exact stock ADSP
of the installed 17-8-2, copied read-only by the owner
([procedure](../docs/phase-8-adsp-firmware.md)).
- `adsp-firmware.py` now verifies completeness, the SHA-384 table, the
  RSA-PSS SHA-256 signature and the chain to a pinned Motorola Root CA 723
  (the root in the phone's own ABL). It also has `inspect`, `pin` (never
  overwrites) and `compare`. **Verified** on 17-12; 10 mutations refused.
- The private store is `../denial-berlna-out/firmware-adsp/{17-12,17-8-2}`.
  17-8-2 is empty until the owner copies it.
- Packaging has a pinned per-variant command line. The ADSP line is
  `p8-1.cmdline` plus the `dyndbg` table dump and `log_buf_len=1M`. The other
  four variants still reproduce their derived digests.
- `phase8-adsp-pin.sh` writes `p8-1t-adsp.inputs` from a clean run plus
  17-8-2.
- The start helper disables remoteproc recovery before `start`.
- Integration review: the carve-out, IOMMU (none), LCX/LMX, interrupts, QMP
  and SSR all match stock. Shutdown needs no AP stop (Assumption). Charging
  without an AP client is Inaccessible.

**Update, candidate pinned (host only):**
- The owner copied 17-8-2 read-only, and it verified.
- 17-12 and 17-8-2 share the Qualcomm base and layout. 19/38 files differ
  (Motorola relink).
- Committed as `d3d5f10`.
- Clean build `20261216T153037Z-d3d5f10bd938-thermal-adsp` PASS: Image
  `9ec53714…`, DTB `66d6134d…`.
- initramfs `display-adsp-r1` `080cc3d8…`.
- [p8-1t-adsp.inputs](../kernel/phase8/p8-1t-adsp.inputs) derived:
  payload.itb `837a1ea4…`.
- All ADSP and existing-variant regressions pass.
- [Review packet](phase-8-p8-1t-adsp-candidate.md) and an unsigned external
  draft record (`fa91f24a…`).

Next: independent Codex review. Then recovery §7, owner signature,
packaging, operation review and fresh approval. None of these is done.
Physical and graphical NO-GO.

## 2026-12-16 · Independent P8-1T-ADSP r1 review

**Verified** at d3d5f10 / 59197a0. [Independent review](phase-8-p8-1t-adsp-independent-review.md)
records NO-GO for packaging, temporary boot, manual start and graphics.
Host hashes and selected regressions passed. Kernel-derived fixtures exposed
the adsp name mismatch and false positive log cases. Startup ordering,
variant test coverage and recovery remain open. Draft untouched. No CI,
signing, packaging, boot or device access.

## 2026-12-16 · P8-1T-ADSP r2 (host only)

**Verified** at cd6fec2 and the r2 pins. The [r2 packet](phase-8-p8-1t-adsp-r2-candidate.md)
addresses every r1 review finding:
- the kernel-named `adsp` with a verified `3700000.remoteproc` parent;
- 0005: auto-boot off and recovery disabled before `rproc_add`;
- an atomic, single-attempt helper with recovery verified before firmware
  exposure and an independent deadline;
- a strict, time-ordered evidence parser with both false positives as
  fixtures;
- an isolated packaging-gate test.

Clean run `20261216T161206Z-cd6fec2cbdf2-thermal-adsp`: Image `205f8c57`,
DTB `66d6134d` unchanged, initramfs `display-adsp-r2` `2cc5df00`
(reproduced), `payload.itb` `b096e813`. r1 artifacts and every package
are preserved.

The return and charging investigation downgrades safe return to
**Assumption**. PMIC reset behaviour and charging without the AP client
are **Inaccessible**. Also fixed: a SIGPIPE flake in
`check-phase8-thermal.sh` (no thermal logic changed).

Next: independent Codex review of r2. Recovery §7, owner signature,
packaging, operation review and fresh approval are all still open.
Physical, manual-start and graphical NO-GO. No CI, signing, packaging,
boot or device access.

## 2026-12-16 · Strategy change: P8-G1, first graphical candidate (host only)

The owner redirected work from diagnostic-only revisions to practical
bring-up. [P8-G1](../docs/phase-8-g1-graphical-boot.md) adopts the reference
configuration of the mainline SM7325/QCM6490 ports (spacewar, dubai, FP5):
- the stock ADSP with upstream PAS auto-boot and recovery;
- `pmic-glink` with `qcom_battmgr` built in;
- the stock berlna charge-current table as a cooling device on chg-skin.

USB stays peripheral-only, which keeps the ACM console. The thermal trips
are unchanged. The admission rule counts chg-skin only after GPIO2 reaches
the stock configuration once the ADSP is up, and requires a valid battery
temperature. P8-1T-ADSP r1/r2 are superseded and preserved.

**Verified** at 73ede35, clean run `20261216T165156Z-73ede35455a5-thermal-glink`:
- Image `49440744`, masked `a65d1af8`, equal to the dirty trial build;
- G1 DTB `056ce90f`; the other DTBs are unchanged;
- initramfs `display-glink-r1` `61689210`, reproduced three times;
- cmdline `f9d8d8db`;
- `payload.itb` `a4fe57c9`.

Pins: `kernel/phase8/p8-g1.inputs`. The suites pass, including
`check-phase8-g1.sh`, the packaging regressions and every earlier variant's
validate.

Whether the ADSP fixes GPIO2 remains an **Assumption**, tested by G1
step 2. Next: independent review of G1, then the owner's signature,
packaging and written approval of one boot. No signing, packaging, boot or
device access.

### 2026-12-16 · P8-G1 independent review

**Verified** 73ede35 build log PASS and c2702fd local G1 tests and package
validation PASS. [Packaging approved](phase-8-g1-review.md) for the pinned
run. CI unverified. Owner signature and physical approvals pending.
No image packaged or phone accessed. **Assumption** GPIO2 recovery and
charger operation require live confirmation. Exact full restore remains NO-GO.

## 2026-12-16 · First G1 boot; P8-G1 r2 admission (host only after the boot)

**Owner report** of the first G1 boot: the ADSP came up at 0.72 s, PMIC GLINK and
battmgr reported (chg-skin ≈32.8 °C, battery 27 °C), and the interlock
printed `KMS-REFUSED`. GPIO2 changed to `pull=04 enable=00` (raw 6940/6938/6914),
not the predicted `pull=05 enable=80`. The raw log stays private.

**Verified (source)**: `enable=00` clears `EN_CTL` bit 7. The PMIC GPIO peripheral is
disabled, which is high-Z (`bias-high-impedance`) in both Perpetua `0c4e7e76` and
Motorola/Lineage `78ec2cb0` `pinctrl-spmi-gpio.c`.

r2 changes only `g1_valid_gpio2` to the observed tuple. Fixtures now refuse the
old prediction and the near misses, and accept this boot's exact lines. The
other admission, ADC, thermal, battery, ADSP and guard rules are unchanged.
Initramfs `display-glink-r2` `19827fbe` (reproduced 2×). Kernel, DTB, cmdline
and run are r1's. `payload.itb` is `d7307d3b`. Repinned in `kernel/phase8/p8-g1.inputs`.
Passing: `check-phase8-g1.sh` (with the r2 archive under BusyBox),
`check-phase8-guard.sh`, `check-phase8-package-variant.sh`,
`check-phase8-package-cmdline.sh`, and `P8_VARIANT=p8-g1 validate`. CI unverified.
Next: r2 packaging sign-off, the owner's signature and written approval of one boot.
Nothing was packaged and the phone was not accessed.

## 2026-12-16 · G1 r2 independent delta review

**Verified** c2702fd → 2f4d35a. [Host packaging GO](phase-8-g1-r2-review.md)
for FIT d7307d3b only. Local G1 (51 cases), supplemental timestamp and
thermal replay, guard, package variant, cmdline, G1 validate and unsigned
record parser passed. CI unverified. Private hardware log inaccessible.
Owner signature pending. No packaging or device operation performed.

## 2026-12-16 · Boot #12 follow-up: failed re-boots diagnosed (host side)

**Owner report:** boot #12 (G1 r2) brought up the ADSP, thermal correction and
native DRM. Touch firmware download failed (NVT `nvt_check_fw_reset_state`, deferred).
`reboot -f` via picocom returned to Android. The next two `fastboot boot` attempts
"returned to Android".

**Verified (host kernel journal, ms timestamps):** neither attempt skipped the
image. ABL → U-Boot (`18d1:4ee0`) → Linux gadget (`1d6b:0104`) enumerated both
times, and Linux died **0.8–1.3 s after `booti`**. The phone then powered up
about 1.5 s later as `22b8:2eb7` with mass storage (Motorola off-mode
charging; once it then stayed silent for about 6 min), not as Android
(`2e76`). Android pstore was empty, and `POWERUPREASON` (read-only via su)
only covers the later charger → Android transition.

**Assumption (strong, not yet observed on a console):** this is a power-off
inside the pre-ADSP window. With the post-ABL GPIO2 sink, chg-skin reads a
bogus 57674–59289 before the ADSP releases GPIO2 (1.05–1.24 s). The value
rises with board temperature (boots 9–12: about −80 raw per °C xo), and
boot #12 started only about 0.7k below the 60000 critical trip. The failed
attempts followed a warm Linux session plus Android. Timing doesn't fit the
5 s emergency-poweroff delay, so the trigger is either the kernel trip's
forced power-off or the ADSP charger firmware reading the same thermistor.
Both are avoided by starting from a cool board.

**Mitigation (no thermal limit changed):** a pre-boot Android read-only gate,
`chg_therm ≤ 30.5 °C` and `xo-therm-usr ≤ 30.0 °C`. The verified G1 r2
image (`payload.itb d7307d3b`) is reused unchanged.

**Host tooling:** `scripts/host/acm-log.py` wrote to the O_NONBLOCK port
without handling EAGAIN, and dropped stdin on the first full buffer (boot
#12's input problem). It now waits for POLLOUT and keeps input attached. It
also has a new `--cmd-fifo` so a background capture can take commands. 7/7
`tests/test-acm-log.py` pass.

## 2026-12-16 · Boot #13 (G1 r2, owner-approved): KMS-DONE, RAM root switched, Denial blocked by a stale rootfs image

**Verified (private ACM and host logs):**
- **Boot.** The pre-boot gate passed (Android chg_therm 30.4 °C, xo 29.9 °C,
  display off). The same r2 image (`payload.itb d7307d3b`) booted on the first
  attempt with no early power-off, which supports the cool-board mitigation.
  ADSP up at 0.69 s, GPIO2 r2 state at 0.93 s, one ADSP up, no crash lines.
  Battery Charging, 99 %, 27.0 °C.
- **KMS.** `KMS-DONE`: 300 flips at 143.1 Hz on 1080×2460@144. The owner saw
  the colour pattern.
- **RAM root.** The host firewall (UFW) blocked TCP 8080 on the NCM link until
  the owner added an interface-scoped allow rule. Then `ROOTFS-FETCH`,
  `SHA-256 verified`, `ROOTFS-FIRMWARE`, `ROOTFS-GUARD`, `ROOTFS-SWITCH`,
  and systemd 262 autologin on ttyGS0.
- **Blocker: stale image.** The served `rootfs.tar.gz` (`f0c5aafc`,
  2026-12-15 14:20) predates `2b2a6c1`. Against `denial/berlna-display-only` it
  differs in `etc/denial/session.conf` (no `LIBGL_ALWAYS_SOFTWARE`/`kms_swrast`),
  `berlna-session-guard.service` (`Type=simple`, no watchdog) and
  `usr/lib/berlna/session-guard`, and lacks `denial.service.d/thermal.conf`
  (BindsTo guard). Results:
  - the guard stopped with `STOP readiness notification` (no `NOTIFY_SOCKET`
    under `Type=simple`);
  - Denial was not bound to the guard;
  - `deniald` aborted (SIGABRT, start-limit-hit) with `could not create EGL
    display for /dev/dri/card1 … DRI2: failed to get compatible render
    device` (display-only msm-kms, no render node, no swrast override).

  The three corrected files were written into the RAM root (hashes equal to
  the repo) at 19:27–19:28 UTC. Before the guard and Denial were started, the
  phone powered off at 19:28:11 (shell hang-up about 1 s earlier, then
  off-mode charging `2eb7`). Cause **Inaccessible**: the RAM journal was lost.
  Candidates are logind's default `HandlePowerKey=poweroff` or a kernel
  orderly power-off request. Last reading at the switch: chg-skin 35.9 °C,
  rising during extraction.

Next: rebuild the rootfs image with the current overlay (preserving
`f0c5aafc`), then the owner's approval of one boot.

**Update:** the owner confirms the 19:28:11 power-off was an accidental
power-key press (logind's default `HandlePowerKey=poweroff`), not a fault.

**Rootfs repack (host only):** the old image is preserved as
`phase8-rootfs/image-f0c5aafc`. The current `denial/berlna-rootfs` and
`denial/berlna-display-only` overlays were applied over the existing built
root in the same unprivileged namespace, and every overlay file was
byte-compared. `make-image.sh` then produced `rootfs.tar.gz`
**`dbee64e6e5af5ba51f60dd72510f5625d1a286fd12ed8826f5f40f1e2bd8f51c`**
(587845348 bytes, installed 1675868113). The phone side pins no image hash;
it verifies the served manifest.

## 2026-12-16 · Boot #14 (G1 r2, owner-approved): Denial Mobile home screen on berlna

**Verified (private ACM and host logs; owner visual confirmation):**
- **Boot.** Gate passed (chg_therm 30.3 °C, xo 29.9 °C). First-try boot of the
  same r2 image. ADSP up at 1.07 s, GPIO2 r2 state at 1.28 s, no crash lines.
  Battery Charging, 27.0 °C.
- **KMS.** `KMS-DONE` at 144.0 Hz; the owner saw the pattern.
- **RAM root.** The rebuilt rootfs (`dbee64e6`) fetched, verified and switched.
  The guard (now `Type=notify` with watchdog) reported `ready` and sampled all
  six zones plus the battery every 10 s. Denial is bound to it.
- **Blocker: GBM.** `deniald` still failed `DRI2: failed to get compatible
  render device`. Mesa 26.3's `dri_gbm.so` creates a software GBM screen only
  with `GBM_ALWAYS_SOFTWARE=1`. `LIBGL_ALWAYS_SOFTWARE` and
  `MESA_LOADER_DRIVER_OVERRIDE=kms_swrast` alone are not enough on the
  KMS-only card.
- **Fix, applied live.** Appending `export GBM_ALWAYS_SOFTWARE=1` to the RAM
  root's `session.conf` and restarting `denial.service` brought up the Flutter
  shell at 1080×2460@144 (llvmpipe), Xwayland and the keyboard. **The owner
  saw the Denial home screen.** The fix is now in
  `denial/berlna-display-only/etc/denial/session.conf`.
- **Session.** About 9 min. At the end: board zones 33.7–35.5 °C, battery
  29 °C, deniald RSS 586 MB, no guard STOP. Ended by `reboot -f` (ACM FIFO);
  the phone returned to Android.
- **Touch (deferred, owner report: not working).** `NVTCapacitiveTouchScreen`
  is registered, but `nvt_download_firmware_hw_crc` fails
  (`nvt_check_fw_reset_state` retry 11, buf 0x00…). The bin CRCs equal the
  golden ones, but the hardware results differ (ilm `0xC7D7FA8D`, dlm
  `0x30F08290`), ending in `bring-up failed (-1), IRQ off`. Firmware
  `novatek_ts-NT36675-21061805-603a-berlna.bin`.

Rootfs repacked with the fix: `rootfs.tar.gz` **`6cea47662c27d42aebc5ae5f55af7039aacae7267b4b4586a6a668892a806e97`** (`dbee64e6` preserved). Next: touch (host-side investigation).

### 2026-12-16 · Milestone and P8-T1 touch diagnostics (host only)

- **Milestone.** `8bc7cf8` merged into `main`, tagged
  `milestone-boot14-denial-home` and pushed. Image `fce832d2…`
  (payload.itb `d7307d3b…`) and rootfs `6cea4766` are preserved read-only in
  a private milestone directory.
- **Branch `touch-spi-diag`.**
  - Static comparison with the stock driver and DT finds no input
    difference: addresses, rate, mode, memory map, chunking, reset.
  - CS timing cannot be varied from the client on `spi-geni-qcom`
    (**Verified** in source).
  - P8-T1 adds:
    - [0006](../kernel/phase8/0006-berlna-nt36675-touch-diag.patch): SRAM
      readback before boot-ready; four attempts, 63K / 4K / 63K at 4.8 MHz /
      256 B at 4.8 MHz;
    - [0007](../kernel/phase8/0007-berlna-spi-geni-mode-log.patch): GENI
      transfer-mode log;
    - [0008](../kernel/phase8/0008-nt36536-kunit-touchdiag-tests.patch):
      KUnit tests.
- **Build.** Clean run `…aed6aa403894-thermal-glink-touchdiag`, PASS, Image
  `360ce631…`. Config and all DTBs are byte-identical to G1 r2. The
  `p8-t1` pins validate (payload.itb `23eec9e7…`).
- **KUnit.**
  - The touchdiag suite passes 4/4.
  - The lifecycle suite passes 21/22. `nvt_test_alloc_faults` is
    layout-sensitive and fails even when run alone with no 0006 code
    executing. It is open for the reviewer.
- **Packet:** [phase-8-p8-t1-candidate.md](phase-8-p8-t1-candidate.md).
- **Next:** independent review, then owner signature and boot approval.
- **Review (r1): NO-GO**
  ([phase-8-p8-t1-independent-review.md](phase-8-p8-t1-independent-review.md)).
  - Safety findings were favourable: the attempts are bounded, there are no
    new write destinations, the speed change reaches both GENI paths, and
    only the Image differs from G1.
  - Required: result logging on every path, clearer readback semantics,
    stronger KUnit tests, and an alloc-fault sweep with stable coverage.
- **r2 (`4961b73`) answers every finding.** The integrated KUnit harness
  passes (lifecycle 22/22, touchdiag 7/7, dirty-tree run with the same
  content).
- **Stopped at review (Codex usage limit).** Still to do:
  1. build the r2 Image;
  2. refresh `p8-t1.inputs` (marked STALE, r1);
  3. run the clean-tree and baseline KUnit runs;
  4. get the Codex re-review;
  5. get the owner's signature and boot approval.

### 2026-12-16 · P8-T1 r2 resumed, paused before re-review

- **r2 kernel:** clean run `20261216T204205Z-a9dd239b97da-thermal-glink-touchdiag`,
  PASS. Image `c8587743…` (masked `b9b800d7…`). Config and all DTBs are
  byte-identical to G1 r2.
- **Pins:** `p8-t1.inputs` is refreshed for r2 and validates. The derived
  digests are `payload.dtb d37fd4ec…` (= G1 r2), `kernel.gz 8c419f09…` and
  `payload.itb aba29307…`. The STALE note is removed.
- **KUnit:**
  - The baseline 6E.1 harness at `a9dd239` passes.
  - The clean-tree `PHASE6E1_TOUCHDIAG=1` run at `3d52b2d` passes:
    lifecycle 22/22, touchdiag 7/7, no splats.
  - The first clean run missed RBUF and FWBUF in the site test. An
    experiment kernel's ordinal map showed the probe sequence shifting by one
    between identical attempts (226–231 fault-able calls per clean probe).
    Page priming did not help and was removed.
  - Fix: each ordinal is tried several times, and the complete bitmap is
    still required.
- **Next:**
  1. the reproducibility rebuild at HEAD (stopped when we paused);
  2. a second touchdiag run for stability;
  3. the packet §7 update;
  4. the Codex r2 re-review (brief prepared in the session scratchpad);
  5. owner signature, packaging, then owner boot approval.

### 2026-12-16 · P8-T1 r2 reviewed GO and packaged (host only)

- **Reproducibility:** a rebuild at `e52827e` gives the same masked digest
  (`b9b800d7…`).
- **KUnit:** a second touchdiag run passes (22/22, 7/7). The retry pass
  completed the sweep's bitmap.
- **Codex r2 re-review:** GO for host packaging and one temporary diagnostic
  boot ([review](phase-8-p8-t1-r2-independent-review.md)). Nonblocking
  N1/N2 are deferred.
- **Packaging:** the owner signed the review record (verified with
  `ssh-keygen -Y verify`). `P8_VARIANT=p8-t1` packaging passes, including the
  signed record's 11 digests. Image `c5675f93…`, payload.itb `aba29307…`.
  The package is read-only.
- **G1 r2 fallback:** image `fce832d2…` still verifies.
- **Next:** boot #15 (P8-T1 r2), after the owner's written approval.

### 2026-12-16 · Boot #15 (P8-T1 r2): touch still fails; SPI write corruption ruled out

The owner approved one `fastboot boot` (RAM only). The image was
`c5675f93…`, slot `a` was unchanged, the cool-board gate passed and the
rootfs was `6cea4766`.

- **Boot:** Linux, the rootfs switch and the `denial` session came up as in
  boot #14. No KMS test was run; it was not needed for the touch question.
  The phone returned to Android with `reboot -f`.
- **Verified:**
  - **SPI mode:** `BERLNA-SPI mode=fifo` (not GPI DMA).
  - **Readback:** all four attempts (63K/9.6 MHz, 4K/9.6 MHz, 63K/4.8 MHz,
    256 B/4.8 MHz) read back with `bad=0` in every partition (ILM 75504 B
    @0x0, DLM 17792 B @0x27140, part 14 256 B @0x27040).
  - **Failure point:** every attempt failed at `reset-state` (buf
    `0x00…`).
- **Verified — hardware CRCs are deterministic:** ILM `0xC7D7FA8D` against
  golden `0x1A2721EB`, DLM `0x30F08290` against `0x4D877119`.
  - The values are identical in every distinct attempt (four in boot #15,
    and boot #14's), whatever the chunk size or clock. An earlier count of
    27 included repeated console captures.
  - Corruption in transit would not give the same wrong CRC at every chunk
    size and clock.
- **Assumption:** the bytes sent are the bytes stored in SRAM. Readback uses
  the same SPI path, so a symmetric address error is not excluded. The
  remaining fault lies in what the CRC engine checks or what happens after
  the write:
  - the CRC range or length registers;
  - the firmware image or variant for this panel;
  - the memory map seen by the CRC engine;
  - the boot/reset sequence.
- **Next (host only):** compare the stock driver's CRC-register setup and
  bootloader sequence against ours, and check the firmware file against
  stock.

### 2026-12-17 · P8-T2: boot #15 root cause found and fixed; Codex GO (host only)

- **Root cause (Verified, offline and independently by Codex):** the
  NT36675 controller received the firmware intact and computed the correct
  CRCs. Those equal the image header's ILM `0xC7D7FA8D` and DLM
  `0x30F08290`.
  - Our upstream-derived driver programmed golden values from `Crc32()`,
    which reads little-endian words (`0x1A2721EB`, `0x4D877119`).
  - NT36675 computes the same CRC-32 over big-endian words.
  - Stock `nova_0flash_mmi` programs the header values instead, so the
    bootloader never started our firmware.
- **Fix:** [0009](../kernel/phase8/0009-berlna-nt36675-header-golden-crc.patch)
  makes the NT36675 variant use the header values. **Tests:**
  [0010](../kernel/phase8/0010-nt36536-kunit-hw-crc-model.patch) models the
  hardware CRC check in the emulator.
- **Host results:**
  - KUnit 22/22 and 8/8.
  - Negative control without 0009: 7/8 touchdiag cases fail, reproducing the
    phone's signature.
  - P8-T1 regression passes.
  - The clean build at `818ed8c` differs from P8-T1 r2 only in the Image
    (`7bbc5b5e…`), which reproduces.
- **Review:** Codex GO for packaging and one diagnostic boot
  ([review](phase-8-p8-t2-independent-review.md),
  [packet](phase-8-p8-t2-candidate.md)).
- **Next:** owner signs the P8-T2 review record, then package, then the
  owner's written approval for boot #16.
- **Packaged (2026-12-17):** the owner signed the P8-T2 review record
  (verified with `ssh-keygen -Y verify`). `P8_VARIANT=p8-t2` packaging
  passes, including the record's 11 digests.
  - Image `ccd16ce1…`, payload.itb `0ef07a60…`. The package is read-only.
  - The G1 r2 fallback still verifies.
  - Boot #16 awaits the owner's written approval.

### 2026-12-17 · Boot #16 (P8-T2): touchscreen works on physical hardware — milestone

The owner approved one `fastboot boot` (RAM only). The image was
`ccd16ce1…` (payload.itb `0ef07a60…`), slot `a` was unchanged, the
cool-board gate passed (`chg_therm` 30.3 °C) and the rootfs was `6cea4766`.

- **Verified (console):**
  - `BERLNA-TOUCH golden part=0 header=0xC7D7FA8D computed-be=0xC7D7FA8D
    match` and `part=1 … 0x30F08290 … match`.
  - `attempt=1 result=OK verified=yes`, with readback `bad=0`. There was
    no `bring-up failed` and no NVT error lines.
  - The input device is `NVTCapacitiveTouchScreen` (event2). The Denial
    session and the session guard were active.
- **Verified (owner and device):** the owner confirmed that touch works on
  the Denial home screen.
  - A 120 s capture of `/dev/input/event2` recorded 649,056 bytes (27,044
    input events).
  - The touch IRQ counted about 15,300 interrupts while touching. At idle
    it ran about 11/s, far below a storm.
  - chg-skin peaked at 34.9 °C, battery at 27 °C.
- **Return to Android:** `reboot -f` dropped USB and the host saw no device
  for over 6 minutes. The owner found the phone on the Android screen.
  Android's uptime (610 s at the check) shows it booted straight after the
  reboot, on slot `a`; it did not enumerate on USB until the owner woke
  it.
  - **Assumption:** the phone was not on USB while Android sat locked.
    Boot #15's identical reboot enumerated at once.
  - The next boot should ask the owner to wake the phone if ADB does not
    return within 2 minutes.
- **Milestone:** tag `milestone-boot16-touch` marks this commit. The
  private copy `milestone-boot16/` holds the package, the signed record,
  the pins, the harness and rootfs `6cea4766`, with SHA256SUMS.
- **Deferred (nonblocking):** Codex note 6 (the stale 0006 comment). The
  7/3-byte event-buffer writes turned out not to block start-up.

### 2026-12-17 · P8-G2 r1: Adreno 642L GPU candidate (host only)

Packet: [phase-8-p8-g2-candidate.md](phase-8-p8-g2-candidate.md). P8-G2 is
P8-T2 with the following added:
- the Phase 6F GPU node: 315/450 MHz, no speed-bin cell, the device's own
  ZAP;
- GPUCC built in;
- TSENS with only the `gpuss0/1` zones: 6F F6 option A, so
  `NVMEM_QCOM_QFPROM=y` with `efuse@784000` still disabled. This is the
  storage gate's only finding;
- a G2 initramfs: pinned stock ZAP/SQE/GMU, a bounded `msm-gpu-diag
  info`/`submit` probe before the final admission, and 8-zone admission and
  guard (GPU entry ≤ 55 °C, stop at 80 °C).

The probe installs the GPU session only on PASS. Otherwise it keeps the G1
software session, with the render device pinned to the KMS card.

- **Verified (host):**
  - Clean-tree run `20261217T010819Z-c7f68f15590b-thermal-glink-gpu`
    passes. Its masked Image digest equals the dirty build's.
  - `phase8-gpu-dtb.py` passes and rejects 20 mutations.
  - `tests/check-phase8-g2.sh` passes on the built initramfs `8fc3422f…`,
    which reproduces byte for byte. `tests/check-phase8-g1.sh` still passes.
  - `validate` passes for p8-g2 and p8-t2.
- **Bottlenecks (Verified from G1 logs):**
  - llvmpipe composites at 1080×2460@144 on 4 threads.
  - The guard caps all three CPU policies at ≤ 1.8 GHz (policy0 1.80,
    policy4 1.65, policy7 1.77 GHz); it is the only CPU thermal bound.
  - Memory is ample (MemAvailable 4.8–5.3 GB). deniald RSS grew 492 → 586 MB
    in 7 min.
- **Next:** independent Codex review, then the owner's signature, packaging,
  and a boot only with fresh written approval.

### 2026-12-17 · P8-G2 r2–r4: review findings closed; re-review GO (host only)

- **Reviews:** r1 ([verbatim](phase-8-p8-g2-r1-independent-review.md)), r2
  ([verbatim](phase-8-p8-g2-r2-independent-review.md)) and r3
  ([verbatim](phase-8-p8-g2-r3-independent-review.md)) each gave packaging
  GO and boot NO-GO. The r4 re-review
  ([verbatim](phase-8-p8-g2-r4-independent-review.md)) gave **GO for
  packaging and for one temporary RAM-only diagnostic boot**, with no
  blocking findings.
- **Fixes (packet §10):**
  - a symbolic DTB checker;
  - cancel checks around the probe;
  - no software fallback: every unsuccessful GPU probe refuses the switch
    and keeps the shell;
  - a sentinel-bracketed, fail-closed kernel-record scan (GMU watchdog,
    error-level GPU records, SMMU faults, hangcheck, devcoredump);
  - a G2-only gap-aware collector, so records that kmsg overwrote unread
    refuse instead of passing silently;
  - fault-counter read checks in `msm-gpu-diag`.
- **Pins (Verified):**
  - kernel Image and G2 DTB from run
    `20261217T012611Z-1e6f22d1e95c-thermal-glink-gpu`;
  - initramfs r4 `80457d38…`, reproducible;
  - payload.itb `82f33f2e…`.
  - `validate` passes. `check-phase8-g2.sh` (52 probe cases, host and
    initramfs BusyBox) and `check-phase8-g1.sh` pass.
- **Next:** the owner signs the review record; then verification, packaging
  and hash checks. The boot needs separate fresh written owner approval.

### P8-G2 r4 packaged for boot #17 · host only

**Verified** at f2a3ef2 with the [r4 review](phase-8-p8-g2-r4-independent-review.md)
of 1401165. Ran `P8_VARIANT=p8-g2 scripts/host/phase8-package.sh package`
with run `20261217T012611Z-1e6f22d1e95c-thermal-glink-gpu` and the private
r4 REVIEW-RECORD. Owner signature and all 11 digests passed. FIT, placement
(with runtime relocation guard), v3 layout and unpack comparison passed.
GPU enabled, UFS and eFuse disabled. No rebuild or new CI run.

- `chainload-phase8-p8-g2-UNSAFE.img` SHA-256
  `cfaf1cfd281dff0d36fa7af5dc9a89a271e53ac9d4c3c4edc12c7f852861e718`.
- `sha256sum -c` passed for the package, preserved boot #16 manifest and
  RAM rootfs `6cea47662c27d42aebc5ae5f55af7039aacae7267b4b4586a6a668892a806e97`.

**Inaccessible at packaging** — hardware acceleration and temperatures.
Owner authorization and live gates pending. Follow [§9](phase-8-p8-g2-candidate.md#9-boot-plan-needs-owner-signature-and-approval).
Full restore remains NO-GO per [recovery readiness](../docs/recovery-readiness.md).

**Owner priority after the trial** — standalone installation. Start with
UFS discovery under a separate review, prove a rescue path before writes,
then persistent root, independent boot and recoverable kernel updates.
Preserve the boot #16 fallback. Peripheral work can wait.

### 2026-12-17 UTC · Boot #17 · native GPU execution verified

**Verified** on berlna, checkout 4ca714a, r4 package from f2a3ef2 above.
The owner approved the listed operations for one RAM trial. ADB initially
missed the device. Restarting the host server restored access. The first
cool check failed (30735/30191 m°C). At reboot the charger/XO readings
were 29580/29197 m°C, battery 100%, 25 °C. Identity, vbmeta and slot A
matched. One bootloader reboot and one temporary boot on slot A.
No flash, slot change or UFS enablement. No CI run for this physical test.

**Verified** from private ACM capture, USB server log and ADB checks.

- Rootfs SHA-256 verified. Root ready at 02:01:45.762, GPU-PROBE PASS
  at 02:01:46.384, switch at 02:01:46.528. Guard ready at kernel
  uptime 50.05 s, within both §9 deadlines. Chip 0x06030500, 524288 B
  GMEM. CP_MEM_WRITE readback 0xb0d1e5ed, fence 336 µs, fault delta zero.
- Early DPU log said no GPU found. Later deniald fd 39 pointed to
  /dev/dri/renderD128 (msm client 6). Reading that single fdinfo counter
  during touch IRQ growth from 1333 to 5035 showed drm-engine-gpu
  rising from 5414297247 to 12818187065 ns. Final reading 29504567127 ns
  with 9667 NVT interrupts. This proves GPU work by the compositor.
  No renderer string was returned by the journal filter.
- Eight zones at readiness. Through guard t=190 s sampled GPU peaks
  were 38.0/36.8 °C, falling to 34.9/33.7 °C. Observed 315 and 450 MHz.
  Battery peaked at 28 °C in guard samples. No devcd entry at inspection.
  This short run does not establish sustained stability.
- Linux reboot returned to Android, boot completed, same device, slot
  and vbmeta, battery 100%, 29 °C. Private milestone-boot17 package,
  signature, pins and RAM rootfs preserved read-only with verified hashes.

**Inaccessible from telemetry** — visual correctness and perceived latency
require owner confirmation. [Storage follow-up](phase-9-ufs.md).

### Boot #17 owner confirmation

**Verified** by owner report — the desktop was extremely responsive.
Rechecked the private ACM evidence at e33537a, including client 6,
fd 39 and the 29,504,567,127 ns final counter. The preserved archive
passed checksum verification. [Milestone record](phase-8-boot17.md).
No new phone access. Documentation only, no CI requested.

### Phase 9 · host-only storage and update prototype

**Verified** on 664244b with these Phase 9 changes. Boot #17 tagged
`milestone-boot17-gpu`. No phone access, no CI run. No G2 changes.

- [UFS experiment](phase-9-ufs.md) — check-phase9-ufs.sh reproduced
  the G2 DTB and verified the separate discovery composition after
  correcting the TLMM address. check-phase9-objects.sh passed C filters
  and ARM64 compilation of restricted UFS, PHY and SCSI objects.
  test-phase9-layout.py passed 3 positive and 10 negative cases.
  check-phase9-rescue.sh verified the signed RAM fallback and 39 backups.
- [Installer](phase-9-install.md) — check-phase9-releases.sh passed.
  check-phase9.sh initially hit a temporary storage quota and then
  exposed a dirty journal after forced poweroff. Final full ARM64 run
  passed installation, persistence, unconfirmed rollback, retry,
  confirmation, update marker, clean unmount and all five e2fsck passes.
  Final test root IDs started 5bcb2625 and 308100c1.
- **Inaccessible** — physical storage discovery, independent kernel
  loading and recovery after storage damage. Next review the restricted
  discovery path, including rejected management requests, power
  transitions and rescue. No permanent writes authorized.

### P9 discovery r2 and disk handoff · host evidence

**Verified** on 2da22d3 plus this change. [Review packet](phase-9-discovery.md)
and [disk handoff](phase-9-install.md). No physical action or new CI run.

- Built the restricted GPU-enabled ARM64 kernel, private discovery
  ramdisk and FIT. No Android boot wrapper. All seven r2 pins verified.
- Six synthetic UFS LUNs and 77 read-only partitions in QEMU. r1
  refused shutdown START STOP. r2 permits only the exact PM power-down
  command at shutdown on the device WLUN. QEMU shutdown passed with
  writable backing files. Expected WRITE_ATTR refusals remain.
- Host GPT fixture passed with ten negative cases. QEMU test of the
  exact r2 Image and ramdisk without storage refused at 35.88 s.
- Separate ARM64 exercise repaired a broken selector, verified and
  loaded the second kernel and initramfs from disk and reached the disk
  root with saved data. Corrupt initramfs refused in both modes.
- **Inaccessible** — physical UFS and writable rescue, and an independent
  first stage with all other 76 partitions unchanged. Independent review
  required before packaging. The owner must approve any physical trial
  separately. Permanent installation remains blocked.

### Boot #18 · aborted before Linux, recovery confirmed

**Verified** at 158b6c3 plus host packaging. Independent GO and owner
signature verified, all eleven pins and v3 unpack passed. One approved
RAM boot. Owner-reported top white and bottom black maps to U-Boot
fatal 56. No ACM enumeration or UFS evidence. Android returned with
matching slot A and vbmeta. [Trial and r3 packet](phase-9-boot18.md).
No CI run. No permanent changes.

**Verified offline** — the r3 FIT restores boot #17 length, unchanged
r2 kernel and archive contents. FIT placement remains runtime guarded.
QEMU no-storage refusal passed. Expanded [recovery fixture](phase-9-install.md)
restored a missing system image with home retained. Owner accepts boot_a
and userdata as design targets with the other 75 partitions protected.
No permanent write approval. Physical UFS remains unverified.

**Verified** — [r3 review and boot #19 preparation](phase-9-boot18.md#boot-19-preparation--r3)
at candidate `cb5122d`. The independent reviewer cleared one bounded
RAM diagnostic subject to owner approval. Signature, eleven inputs,
v3 unpack, boot #17 geometry and package checksums passed locally.
No CI run for this checkpoint. No r3 device access or permanent writes.

**Verified** — [boot #19](phase-9-boot19.md) at `6ed2149` reached Linux
and UFS initialization. Monitor stopped on storage denials before GPT
inventory. Android recovery confirmed on slot A with matching vbmeta.
Offline capture replay, fault cases and C predicate tests passed. No CI
run. No further boot or permanent write authorized.

**Verified** — [boot #20 monitor review](phase-9-boot19.md#independent-disposition-for-boot-20)
at `fe01f84` cleared one temporary diagnostic subject to fresh owner
approval. Seven offline monitor cases passed. Unchanged signed r3 image
and eleven inputs verified. No device access or CI run for this checkpoint.

**Verified** — [boot #20 and r4 diagnostics](phase-9-boot20.md) at
`bae9183` with one temporary r3 boot. All 35 expected denials matched.
The inspector refused before inventory. Android returned on slot A
with matching vbmeta. New offline r4 FIT passed GPT fault, virtual UFS
and missing-storage tests. No CI run. Physical GPT validation pending.

**Verified** — [r4 independent review](phase-9-boot20.md#independent-review-for-boot-21)
at `4c590f0` gave conditional GO for packaging and one bounded RAM trial.
Five offline monitor cases passed. No CI run or phone access during review.
Owner signature and physical consent are separate gates.

**Verified** — signed r4 package for boot #21 passed eleven-pin, v3
unpack, saved checksum, monitor and offline RAM recovery checks. No
physical operation during packaging. Awaiting explicit trial approval.

**Verified** — [boot #21 and r5 placement tests](phase-9-boot21.md)
at `9a392c2`. First physical UFS disk passed both GPT header checks.
Array location refused before inventory. Android recovery confirmed.
Reproduced one possible explanation offline. Four synthetic layouts,
20 fault cases and QEMU virtual UFS and refusal tests passed. No CI
run. Host-only r5 awaits review. No further device approval.

### Phase 9 r5 handoff · host artifact audit

**Verified on the host** at `18bad5f`. The saved r5 seven-file manifest and
five input hashes pass. FIT embedded kernel, DTB and ramdisk match the saved
components; the saved build Image matches byte-for-byte. The padded zstd
frame decodes to the preserved cpio archive using libzstd first-frame
decoding. No rebuild or emulator run was repeated. See
[the r5 handoff](phase-9-r5-handoff.md).

**At that checkpoint, blocked** — no independent r5 review was available. AGENTS.md assigns Codex
CLI the independent kernel and safety review role, and Codex is unavailable
in this session. An unsigned, pending owner-record draft is prepared outside
Git. The existing Phase 9 packager is r4-only; r5 packaging needs a separately
reviewed, digest-pinned path. No signature, package, or device operation.
Boot #22 has no exact wrapper digest to approve; physical inventory remains
unvalidated. Writable recovery and standalone cold boot remain Inaccessible.

### Phase 9 r5 · independent review and packaging gate

**Verified** — Kimi K3.1 Pro completed separate-session read-only reviews of
the r5 candidate and the packaging fixes. The final review is
[`phase-9-r5-independent-review.md`](phase-9-r5-independent-review.md):
**GO for host packaging only** at `7b23a987a82d0dc19e1b24d6e9ff526f091e4901`.
It found no critical/high issues; the reviewed-source provenance and atomic
no-clobber findings were corrected. The review identified low, non-blocking
test coverage/provenance gaps, which are recorded without claiming exhaustive
GPT predicate coverage.

**Verified host-only gate tests** — the updated pin suite checks source
ancestry, clean tracked state, required committed paths, source equality,
record/report hash changes and no-clobber publication. The existing owner
signature gate tests pass. No r5 build or QEMU investigation was repeated.

**Pending owner action** — the unsigned record is prepared outside Git, and
the source, record and report hashes are pinned in the reviewed packaging
gate. The owner must sign the exact record before the host packager can run.
This signature authorizes packaging only, not boot or device access. No
wrapper exists yet; no physical operation or boot #22 approval is requested
until successful packaging provides the exact wrapper digest.

**Command correction** — the first manual `phase9-review-pins.py` preflight
passed the record path where the three-line pin file was required and failed
closed. The corrected invocation passed the exact source, record and report
pins and Git provenance. No artifacts were changed. The review-report/pin
documentation commit `1f34082` used `[skip ci]`; no hosted CI result is
claimed.

### Phase 9 · recovery-readiness scope reconciliation for boot #22 (preflight checkpoint)

**At this checkpoint, verified:** the earlier blanket **NO-GO to any experimental boot** was
broader than the later Phase 8A distinction and the physical evidence from
boots #18–21. All four returned to Android on slot A with matching vbmeta
records; #18 required owner power-key recovery. Boot #19's monitor requested
return after an unrecognized storage event and saw no inventory/refusal
marker; #20 returned after `P9-REFUSED`, and #21 after `table-location`
refusal. Boot #21 validated only the two GPT headers on the first physical
disk, not either entry array. These returns evidence prior behavior only;
they do not guarantee the next reset or prove no UFS/controller side effects.

**Still NO-GO:** full restoration of the installed Android build, recovery
after ABL loss, and permanent boot/storage modifications. The exact installed
boot, current `super`, device-unique data and trusted blankflash remain
unavailable. The RAM-only results do not guarantee the next return or prove a
side-effect-free UFS probe.

The recovery documents then separated those scopes and marked the Phase 4/5
first-boot material and executable runbook historical. Kimi's independent
operation review (`reports/phase-9-boot22-readiness-review.md`) said **READY TO
REQUEST OWNER APPROVAL**, not authorization to execute. The owner gave
conditional approval for the exact r5 wrapper. Kimi's documentation
follow-up at
`6e71c54f96b400f66973f26ec37c1f830e9fdb18` confirmed the recovery-scope
reconciliation; it did not establish physical preflight or execution GO.
Kimi's earlier review at `8488ac5` found the current
`docs/risk-assessment.md` storage summary and Phase 5 runbook lacked current
Phase 9 scope labels. These were corrected at `0bf1ec4`.

### Boot #22 · r5 entry refusal, Android return verified

**Verified on the host/device in the one owner-approved trial** — exact r5
wrapper SHA-256
`a271057658dd638bef3e22eff1ab19468f1e9c26dcfb65d5236640d38a7c59a6`.
Preflight matched XT2141-2/berlna, installed build, unlocked/orange, slot A,
vbmeta baseline, and battery health. Battery was 100% at 22 °C; charger
24.88 °C and XO 24.53 °C. All four direct Android thermal channels passed
the reviewed range/cool gate. Host ACM capture was armed and no competing
serial consumer was found.

Linux handoff occurred. The inspector emitted one `P9-REFUSED` on the first
enumerated LUN (`stage=entry index=3`). The r5 code reaches this check only
after both GPT arrays are read and mirror/CRC checks pass; the marker does
not identify which entry predicate failed. No full inventory or userdata
offset was produced. Capture replay counted all 35 expected UFS denials and
found no additional monitored warning/error or collector gap. The monitor
returned immediately; no Linux thermal samples arrived before refusal.

**Verified post-return** — monitor confirmed console return; read-only ADB
checks confirmed Android complete, same identity/build, slot A, matching
vbmeta baseline and healthy battery at 100%, 25 °C. No partition write,
flash, erase, format, slot change, filesystem mount, retry, ADB reboot, root
or pstore operation occurred. Raw capture remains outside Git.

The one-boot approval is spent. Full restoration, ABL-loss recovery,
permanent installation and storage writes remain **NO-GO**. No further
physical attempt is authorized by boot #22.

### Phase 9 discovery r6 · host-only candidate and independent review

**Verified** at `17d3683b670ddf185a83c5cb5ab28d1de998aee8`. The r6
inspector follows UEFI's zero-type-GUID unused-entry rule, accepts a
structurally valid empty partition name before the exact Motorola-label
comparison, preserves unique-GUID/range/overlap/CRC/mirror/RO checks, and
emits bounded predicate diagnostics. Focused host fixtures pass. The r6 FIT
reuses the pinned kernel, DTBs, command line, firmware and graphics stack;
the memory contract is `GUARDED`. No wrapper was packaged.

**Verified independent review** — Kimi K3.1 Pro's focused read-only review
returned PASS for the host-only FIT candidate, with one low non-blocking gap
for combined diagnostic masks/conflicts. See
[`phase-9-r6-independent-review.md`](phase-9-r6-independent-review.md).
The exact boot #22 predicate remains inaccessible because r5 did not print it.
No r6 device access, signing, packaging, or boot is authorized.
Commit `17d3683` used `[skip ci]`; `gh run list` returned no hosted run.

### Phase 9 r6 · owner-signed host package and boot #23 plan

**Verified** — the owner signed the exact eleven-digest r6 host-packaging
record. `scripts/host/phase9-package-r6.sh` verified its signature and pins,
created the v3 wrapper, checked the boot #17 size/prefix and unpacked
components, and wrote a package manifest. The package and monitor manifests
pass. Wrapper SHA-256:
`e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072`.

**Verified independent review** — Kimi K3.1 Pro returned **GO for host
packaging only** at `36d3c86454414703c726bb041f2bdb16f1892dcb`. The
owner-record scope explicitly limits the signature to host packaging and
disclaims device authority. See
[`phase-9-r6-package-review.md`](phase-9-r6-package-review.md).

**Conditional owner approval recorded** for one RAM-only boot #23 using the
exact wrapper hash above, subject to readiness gates and current preflight.
Kimi's consolidated review of plan commit
`ef19356eda96f895e0a1a1350ea6d7f923b6e0b2` returned
**PLAN COMPLETE FOR CONDITIONAL APPROVAL**; details are in
[`phase-9-boot23-readiness-review.md`](phase-9-boot23-readiness-review.md).
The prior Phase 4/5 first-boot stop is historical; the active RAM-only gate is
Phase 9 §9 of `docs/recovery-readiness.md`.

**Verified fresh read-only preflight (this session):** XT2141-2/berlna,
installed build `T1RM33.1-110-17-8-2`, Android complete, unlocked/orange,
slot A, HAB identity and vbmeta baseline all matched. Battery was healthy at
100% and 26.0 °C. All four direct Android thermal channels were readable and
in range; charger 28.26 °C and XO 27.48 °C passed the cool gate. Package and
monitor manifests passed, the packaged classifier imported with assertions
enabled, and no known competing serial consumer was present. Identifiers and
raw output remain private. Evidence: read-only ADB property, battery, and
thermal-sysfs queries; `sha256sum -c SHA256SUMS`; packaged Python import check.

**Verified boot #23 outcome:** one approved r6 attempt reached Linux and
emitted the six-LUN/77-partition marker with userdata offset. The host monitor
crashed at startup with `ModuleNotFoundError: No module named 'phase9_events'`.
Offline replay matched the 35 expected UFS denials before the marker but found
two unexpected UFS errors after it, so inventory acceptance is **REJECTED**.
The owner used the physical Power key; read-only post-return identity/build,
boot-complete, slot, vbmeta, and battery checks passed. The one-attempt
approval is spent; no retry or storage write occurred. See
[`phase-9-boot23.md`](phase-9-boot23.md). Raw captures remain outside Git.

### Phase 9 r6 · host packaging review and owner-signing gate

**Verified** — Kimi K3.1 Pro reviewed the new r6 host packager at
`36d3c86454414703c726bb041f2bdb16f1892dcb` and returned **GO for host
packaging only**. No critical/high/medium findings. The low scope-parsing
finding is handled by the prepared owner record's explicit host-only and
device-nonauthorization lines; see
[`phase-9-r6-package-review.md`](phase-9-r6-package-review.md).

**Prepared, unsigned:** the exact 11-digest owner record is outside Git and
its content hash and package-review hash are pinned in
`kernel/phase9/discovery-r6-gate.pins`. No signature or Android wrapper exists.
After the owner signs, the package gate must verify the record and all hashes
before constructing the host-only v3 wrapper. Packaging approval will not
authorize boot #23. No r6 physical access is authorized.

### Phase 9 · boot #24 host candidate and persistent rescue

**Verified** on 9958ff8 plus this change. [Operation delta and source
evidence](phase-9-boot24-operation.md). Reproduced the archived isolated
import failure. The replacement host bundle passed the isolated logger,
FIFO and PTY lifecycle including late RTC rejection, refusal, silence
and replay. The full private #23 capture remains rejected. The initial
test harness placed a Python option after the script during a negative
test. Corrected argument order and reran. The probe fixture now extracts
the exact zstd frame before the FIT padding. ARM64 QEMU ran the r6 shell
probe on synthetic sysfs with a changed disk letter. No phone components
rebuilt. Local tests include test-phase9-monitor.py, test-phase9-events.py,
phase9-discovery.c, check-phase9-probe.sh, check-phase9-releases.sh,
check-phase9-rescue.sh and check-phase9-handoff.sh. No remote CI run.

**Verified** in the ARM64 handoff fixture. A bootstrap containing independent
pinned copies installed a miniature release into an empty stable directory
and restored missing root, damaged second initramfs and missing kernel plus
selector. Repaired images passed e2fsck and booted the second kernel and
disk root with the home marker intact. A symlink target was rejected with
the disk hash unchanged. This supersedes the earlier damaged-initramfs
rescue refusal in phase-9-install.md. The fixture assumes a trusted intact
outer filesystem and externally supplied bootstrap. It does not establish
production image fit, actual Denial desktop recovery or laptop-free boot.

**Inaccessible** — physical acceptance and write-target validation.
Independent delta review and fresh owner approval are pending. No device
interaction. Full recovery and persistent operations remain NO-GO.

### Phase 9 · focused independent review of b81da39

**Verified** — independent Codex reviewer returned NO-GO on
`b81da399c4d8ddd5f132bb7a1dac44d0e3b4c394` against 9958ff8. Three high
findings reproduced in PTY tests. An unterminated RTC error disappeared
at disconnect, a severity-4 UFS warning slipped through keyword checks,
and the #22 prompt prefix prevented watch detection. The reviewer verified
pre-submission RTC refusal, staged lifecycle, policy test, archived Image,
probe and #23 rejection. Rescue review was static. No device operations.

**Correction** — added one-session capture with explicit loss reporting,
a stricter storage check and prompt handling. Tests now simulate both
USB sessions. The initial disconnect mutation hit only the bootloader
disconnect and was corrected to include Linux. Updated [operation pins
and rehearsal](phase-9-boot24-operation.md). Remote CI has not run.

### Phase 9 · boot #24 review closure

**Verified** — independent Codex re-review of
`015d747d6cecbbb5b1593598d758c0a56a6bef77` closed all three findings.
[Review evidence](phase-9-boot24-review.md). Ready to request one
conditional owner approval. No hardware operation or preflight performed.
The staged privacy scan passed. The full-tree scanner rejected the
unchanged 1,676,347-byte Phase 7 home screenshot under its 1 MiB rule
(identical at 9958ff8). No remote CI result claimed. The push uses
`[skip ci]` to avoid rebuilding unchanged components.

### Boot #24 · conditional approval and Android preflight

**Verified** at e4a490c, confirmed on origin/main. The owner approved
one conditional r6 RAM inventory under the reviewed #24 scope. On
2026-12-17 at 16:00 UTC the approved read-only Android preflight matched
the private device baseline, build, HAB, unlocked/orange state, slot A
and vbmeta. Battery healthy and full at 26.0 °C, charger 30.075 °C,
XO 29.489 °C. Fresh wrapper and manifest checks and staged PTY rehearsal
passed. The phone remained in Android pending owner entry into the
bootloader and cable confirmation. Temporary host listeners were stopped.
No boot attempted, no attempt consumed, no new inventory. Recheck
freshness and rearm private capture before proceeding. No persistent
operation authorized.

### Boot #24 · accepted, approval spent

**Verified** at e4a490c. The owner entered fastboot and directed proceeding.
Private capture was rearmed and the single exact r6 operation completed.
[Live and replay evidence, recovery and physical placement](phase-9-boot24.md).
Six LUNs, 77 partitions, 35 denials, four thermal samples, return requested
40 ms after the marker. Android completed on slot A with unchanged build
and vbmeta, healthy battery at 100% and 27 °C. No retry or persistent
operation. Raw evidence archived privately with verified checksums.

**Verified host delta** — the new offline comparator matched the Motorola
17-12 template's userdata start, index and LUN, all 77 labels and 76
fixed sizes. The template cannot supply the installed GUID or capacity.
Target mutation tests, layout regressions and the offline escape kit
passed locally. No remote CI run for this delta. Physical writes, writable
rescue and standalone cold boot remain unverified and unauthorized.

## Standalone installation qualification after boot #24

**Verified** — pushed 6fbcc59 and confirmed origin/main with git ls-remote.
On that baseline plus this host change, prepared the dedicated read-only
boot_a trial FIT, pinned Denial ext4 release and exact-capacity sparse
userdata store. See [build hashes and test evidence](standalone-installation.md).
Corrected fakeroot input, FIT size, console checks and shutdown mount order.
Both ARM64 QEMU paths passed with systemd PID 1 and clean loop release.
The rescue fixture rejected a bad seed and restored the release while
retaining home. The full-size guest booted with read-only media. The phone
kernel refused missing media in QEMU. Offline boundary tests passed.
No remote CI result for these changes.

**Inaccessible** — physical writable rescue and disconnected cold boot.
[Recovery §7](../docs/recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations)
remains incomplete. No phone command, repeat discovery or write approval.

## Standalone recovery qualification after 726944d

**Verified** — independent Codex review of 726944d versus 6fbcc59 returned
NO-GO. Empty read-only home prevented session setup, guard failure lacked
poweroff, bootstrap hashing lacked active supervision, and physical write
and recovery safeguards remained unproven. The host delta tests a tmpfs
home as UID 1000 and guard-triggered shutdown. It keeps the root and store
unchanged, adds bounded thermal sampling and holds the checked descriptor
through read-only mounting. [R1](standalone-recovery-capture.md) pending.
No device access or remote CI result.

**Verified at aad4c92 plus R1 correction** — independent Codex review
confirmed the home and shutdown changes but refused R1 for simulated
battery evidence and late manifest publication. Added frozen-state and
1810-second final-digest regressions. Both passed offline. The initial
envelope test assumed matching embedded boot length. Host inspection
instead confirmed the patched boot footer carries unsigned metadata
and a stale descriptor. tests/check-standalone-envelope.py now verifies
that discrepancy, both FIT hashes and r6 section geometry. Installed and
temporary v3 OS fields differ. Physical ABL acceptance remains unknown.

**Verified at 7fe7b49** — independent Codex re-review closed both R1
findings and cleared requesting owner consent for the read-only capture
alone. [Scope and evidence](standalone-recovery-capture.md). No device
access, destructive authorization or CI run.

## R1 physical recovery capture

**Verified at 570836c** — one owner-approved read-only R1 completed,
23 of 23 images verified, 16732524544 bytes. No retry, boot or partition
write. Approval spent. The host verifier in this delta confirmed the four
active super AVB trees after correcting the lpunpack option and temporary
space issue. Offline negative tests passed. [Evidence](standalone-recovery-capture.md).
No remote CI result. Full recovery and permanent installation remain blocked.

## Standalone UFS qualification after 954f8b3

**Verified** — tests/check-standalone-binding.sh with the bound QEMU
kernel and disposable full store exercised all six LUNs, private UUID,
partition-only write window, unmount, revoke, cache drain, then readback
under the original r6 kernel. The root pin and new home marker survived.
All bytes outside userdata matched across six virtual disks. Initial
negative test missed EREMOTEIO. Initial shutdown denied cache sync.
Limiting the virtual writable disk to LU 4 and permitting one scoped
post-close PM drain fixed the latter. Production activation stays disabled.
R2 fixture tests passed. No phone access or CI run.

**Verified at 66c97fe plus emergency FIT delta** — independent Codex
review cleared requesting [R2](standalone-r2.md) only. The new private
storage-disabled escape FIT SHA-256 is
6eb84a026cf8a52b2635da96cf53ab84b6352e824ef7c72424fec0abfa98384c.
Reused #17 hardware DT with changed boot arguments, r6 kernel and pinned
root. Both UFS nodes disabled, inspector replaced with refusal stub. The
USB transfer through handoff, BusyBox and root helper matched the tested
external trial byte for byte. check-standalone-bootstrap.sh confirmed
no-media admission refusal without a shell. Placement GUARDED. No
wrapper, physical acceptance, writable emergency repair or remote CI.

## R2 target binding

**Verified at d162633** — the single owner-approved [R2](standalone-r2.md)
passed. Approval spent. Host delta binds both UUIDs from the private
record, rejects modified evidence and retains the earlier kernel, DTs,
init and root. Six-LUN QEMU checks rejected wrong identifiers, PCI on
the production checker and modified boot content. Both FITs passed the
envelope test with placement GUARDED. No remote CI or physical boot.

| R2 FIT | SHA-256 |
|---|---|
| Combined read-only trial | 2b4584c315a0c3510dc5b19556c8f7d4c83a254d7f7bc63c19918381eedb8c77 |
| Installed-root read-only trial | 94b1ec80e196c0187b5936d5179c1f8c22a3af68755f86f379c915ba66839386 |

## R3 preflight and interruption recovery after 21e3299

**Verified** — tests/check-standalone-binding.sh using the R2 candidate,
existing virtual kernel and private store copy passed forced QEMU termination
after syncing a pending transaction, read-only refusal, recovery of the
previous intact release, and read-only restart. The durable home marker
and original release hash survived. Protected-region checksums matched
across all six virtual disks. This is a process interruption at one defined
point, not a physical UFS power-loss test. No new kernel or image build.
tests/test-standalone-fastboot.py passed using synthetic command responses.
[Operation R3](standalone-r3.md) remains pending. No device access or CI run.

**Independent Codex review at b84510a** — [R3](standalone-r3.md) ready
for owner approval only. No RAM boot or permanent write cleared.

**R3 at e93e153** — approval spent, no retry. Android and USB selection
passed. Motorola indexed field names caused a stop after getvar all.
[Private replay and proposed R3b](standalone-r3.md) identified three
unsent queries. Corrected parser and mock transport tests passed locally.
Slot A healthy, stored rollback indexes unknown. No image transfer,
write or remote CI.

**Independent Codex review at 4bddfe7** blocked R3b because the launcher
rejected its flag. Corrected the gate and verified the noninteractive main
entry point with mocked transports via python3 -I -B tests/test-standalone-fastboot.py.
No device access or CI during this fix.

**Independent Codex review at f85a904** cleared the [R3b](standalone-r3.md)
launcher for requesting read-only approval only. No phone operation performed.

**R3b at f85a904** — approved but never launched. Host USB registration
changed after R3 and the phone advertised ADB. No queries issued.
[Fresh session R3c](standalone-r3.md) passed mocked main tests including
slot mismatch and duplicate refusal. No CI run.

**Independent Codex review at 320615a** cleared requesting R3c only.
Fresh approval and manual readiness pending.

**Verified on host after 320615a** — python3 -I -B with
scripts/host/standalone_stream.py reconstructed all 237371371520 logical
bytes of the private store against the original SHA-256. The independent
SEEK_DATA path in scripts/host/standalone_index.py matched the dense
stream SHA-256 and size (2284248106 bytes). Explicit zeros still require
full logical coverage. tests/test-standalone-stream.py passed corruption,
ordering, truncation and fail-closed index tests on a synthetic fixture.
No physical receiver, write authorization, device operation or CI run.

**Verified at ba671cb** — [R3c](standalone-r3.md) passed once with the
reviewed 320615a launcher. Boot slot support and both sizes match R2.
Approval spent. No persistent acceptance or rollback evidence. No CI run.

**Host tests after ba671cb** — check-standalone-binding.sh with a fifth
argument (pinned root directory) passed three ARM64 virtual UFS guests.
A deliberately changed virtual boot_a stayed damaged. A test guest
truncated the root and created a home marker. The next restored the full
root from read-only virtio, checked its digest, synced, published and
revoked the scoped lease. The r6 guest without rescue media verified home
and root. All six protected regions matched the pre-test baseline,
including GPTs and 76 non-userdata partitions. This assumes an intact
outer filesystem and selector. No physical transport activation.

**Trial FIT only** — systemd previously sent guard output to the journal.
External qualification now instruments a pinned guard copy in temporary
/etc, transmits eight temperatures each sample and ends at 90 seconds.
Only the changed initramfs and FIT were repacked, final SHA-256
e7c2db3b684cffda4c86a4009bb3c5c7518cc1cd8af9b5f7abf098597344ec1d,
placement GUARDED. tests/check-qualification-guard.sh passed ARM64 BusyBox
installation and synthetic hot GPU, output failure and limit cases after
fixing a test source path. tests/test-standalone-guard.py passed synthetic
post-handoff PTY and timing cases. This receiver covers guard output only.
No integrated boot monitor, production USB qualification, approved
wrapper, physical boot, write or CI run.

**Independent Codex review of 5c786f1 vs 320615a** — host rehearsal
passed, physical qualification NO-GO. Stream, guard, ARM64 tools and
private R3c replay passed. Static QEMU review supports recovery of the
damaged root with intact outer filesystem and selector. The reviewer
demonstrated 22.5 s cumulative skew and identified gaps during systemd
handoff and shutdown. The host receiver now requires a last trusted THERM
clock pair, 3 s freshness including entry, at most 2 s cumulative skew,
the #24 thermal limits and rising GPU abort. A batched PTY fixture tripped
the new check until supplied its simulated time anchor. The timing and
fault regression suite then passed. The guard limit is only a marker.
Systemd transition supervision and independent return evidence are still
missing. A 90 s guest fixture exceeds §9's 55 s return target on its own.
No physical request, no CI.

**Host delta from 2f4cab8** — [R4](standalone-rescue.md) replaces the
overlong physical proposal with initramfs-only rescue rehearsal. Pinned
R2 headers, unchanged r6 hardware inputs. Corrected a multiline inspector
result before final FIT. Integrated virtual UFS fixture, corrupt seed
refusal, guard placement, isolated ACM PTY and replay cases passed.
Projected wrapper only. No phone access, remote CI or persistent approval.

**Independent Codex CLI [review](standalone-rescue-review.md) at 5809661**
cleared host packaging after owner signature and one conditional RAM-only
request. Owner record prepared privately, unsigned. No device operation.

**Persistent check at 5809661** — host-only Python avb_verify parsing and
salted SHA-256 over the signed 54415360-byte boot extent. The #24 v3
prefix, R2 installed-root FIT and #24 padding fail the active descriptor
with both retained and zero tails. Signed rollback locations 0 and 2
both carry 34. Stored values remain unknown. The existing patched boot
also differs from the signed descriptor. Unlocked persistent acceptance
cannot be inferred from either comparison. No persistent clearance or CI.

**Verified at 2861d01 on 2026-12-17** — owner signature, projected
wrapper digest and packaged monitor rehearsal passed. Earlier attempts
at preflight stopped for absent ADB or high charger temperature. Fresh
preflight passed at 99%, battery 26 °C, charger 30.453 °C, XO 28.869 °C.
One owner-approved [R4](standalone-rescue.md) RAM boot, approval spent. Handoff 18:36:14.009 UTC, rescue success
+5.127 s, return request +5.138 s and ACM disconnect +5.428 s. Live
monitor and full replay passed, four thermal samples, maximum gap 1.16 s,
peak GPU 33.3 °C. Both exclusive read-only target bindings, WP0, RAM
recovery and simulated boundaries passed. Private userdata UUID matched
R2. Android boot completion, identity, build, slot A and vbmeta passed,
battery 99%, 27 °C. Private milestone-r4 manifest SHA-256
fb679c99c9a79728b43b4bf79d7aec949bcdf8a9703de997f99cf13b5a1e750e.
No partition write requested. No physical writer or persistent acceptance
demonstrated.

**Host-only delta** — qualification-window.h predicate now limits
a candidate to one preselected 4 KiB FUA request, consuming the permit
even on refusal. tests/qualification-window.c passed with UBSan. ARM64
Clang syntax passed against the virtual UFS source after retaining the
fixture header needed by the reset hook. No driver hook, permit issuer,
payload authentication, hardware enforcement or remote CI. §7 remains
closed.

**Host-only delta after bc8aecd** — Integrated the one-shot qualification
window into the disposable virtual PCI UFS fixture with SHA-256 payload
authentication, partition/controller/diskseq pinning, lock-serialized
revocation on host reset, and exact 4 KiB FUA request enforcement.
`tests/check-standalone-window.sh` passed three QEMU boots: stale thermal
witness, single-bit wrong payload, and one admitted write followed by
flush, readback, denied retry and adjacent request; all protected regions
and both GPTs matched the baseline. `tests/qualification-window.c`,
`tests/standalone-window.c` under UBSan and the existing durable
`tests/check-standalone-binding.sh` path passed. New kernel fixture Image
SHA-256 `dc870641b03eb81cf8167961fa3c483e21ef1b6c452ae3d2ca23aad07130b3a7`.
No platform controller activation, physical operation, new package or
recovery-authority claim; §7 remains closed.

**Host-only physical confinement candidate** — Compiled the physical
SM7325 platform UFS driver with the one-shot window enabled only through
existing `qualification-window.h`/`ufs-bound.h` code, leaving activation
disabled: no sysfs/debugfs/module-parameter/command-line/exported arming
path exists, the window is initialized disarmed, and the thermal witness
stays zero. The candidate makes only the platform UFS LUN 4 disk writable
at the SCSI disk layer; every write still hits the default-deny driver
filter before DMA, with reset/error/host-reset/suspend/resume/shutdown/
remove revocation and exact CDB/partition/UUID/payload checks. Build
`scripts/host/phase9-physical-confinement.sh` using the first 4 KiB block
of the verified private store (payload SHA-256
`cff7b666e0e02ef7a4af655a98fad11ba25ff956736d1b429f4bbef9099b9c00`)
produced `p9-physical.BhidGcsV`:
`UNREVIEWED-Image` SHA-256
`e96c16f716a46bba8e41089bfc3d8aa5af5a0cdd333ed6ce9174196368d2eae7`,
`ufshcd.o` `08c562fa...`, `sd.o` `74555ac8...`; config unchanged from
`p9-discovery`. Object inspection confirms `berlna_physical_window`,
`berlna_physical_revoke`, `qualification_request` and linked SHA-256
symbols are present. No image was packaged, signed, booted or approved.

**Software confinement assessment** — Under the assumed trusted single
initramfs and with BSG/RPMB/SG/PCI/UFS-crypto excluded by compile-time
assertions, every sector write must traverse `ufshcd_queuecommand` and
match the exact userdata partition/UUID and one-shot 4 KiB FUA CDB;
discard, write-zeroes, write-same, raw-parent and management WRITE_ATTR
commands are denied. This is not a hardware security boundary: LUN 4
still contains `super`; firmware/controller background operations,
memory corruption, a filter regression, or malicious root unloading a
module/patching kernel memory can bypass it. There is no verified
hardware range isolation.

**Emergency recovery assessment** — Existing private artifacts give an
independent non-persistent Denial RAM startup path (`standalone-fit`
escape FIT plus pinned root) that can run with missing store or damaged
`boot_a` while ABL/USB works, but it keeps UFS disabled and cannot repair
the store. Persistent repair still requires a reviewed multi-request
write policy; the current physical candidate deliberately authorizes
only one 4 KiB request. The official Motorola 17-12 package is a complete
internal restore set for 17-12, but its `flashfile.xml` and
`servicefile.xml` both flash `gpt.bin` and `bootloader.img` (one-way
rollback 34→37, new bootloader, no blankflash, no userdata image), so it
is not a low-risk independent repair path; the private archive covers all
three standalone targets but omits active auxiliary partitions
`apdp/connsec/limits/limits-cdsp/misc/pad4/qmcs/ssd/tzsc/metadata` and
whole-disk images, which the standalone design leaves untouched. No
physical recovery was run.

**Host-only bounded multi-request installer** — Replaced the physical
single-request policy with `tools/standalone/install-window.h`: bounded
userdata range `[3903744, 61855739)`, 4 MiB maximum request, per-session
byte/request/time ceilings, fresh thermal witness deadline, exact
controller/partition/diskseq/generation/request checks, refusal latch
closing the session, auto-close on full accepted span, flush gating after
acceptance, and existing reset/error/suspend/resume/shutdown removal of
the window. Physical activation remains disabled: `physical-window.h`
has no sysfs/debugfs/module-param/command-line/exported arming path and
its thermal witness remains stale. Rebuilt the physical candidate:
`p9-physical.WDhR5AR6` `UNREVIEWED-Image` SHA-256
`3f1a0fec325b9f1c7ba4073789b45f1cfad6d2fe34c3a3219fcffadb9f7cdffe`,
`ufshcd.o` `59859781...`, `sd.o` `f824723a...`, config unchanged.
No physical image was packaged, signed, booted or approved.

Added the installation stream implementation: host
`scripts/host/standalone_install.py` verifies the existing store table
and wire pins (`0bd5f437...`, `d1257687...`, `2284248106` wire bytes) and
serves only `/table` and `/stream`; ARM64 static installer
`tools/standalone/install.c` plus `install-core.c`/`sha256.c` verifies
the pinned 45-byte frame table, per-frame payload digests, explicit zero
runs, target geometry/UUID-facing sysfs binding, sequential frame writes,
progress, fsync and full readback verification, and refuses on any
mismatch or write failure. Host server check-only and HTTP table/stream
header test passed; `tests/install-window.c` passed with UBSan;
`tests/install-core.c` passed with UBSan including SHA-256 test vector;
static ARM64 installer compiled (`f000bd06141a9bdc45268858e852cd2fc5a4d455dd508fcdda00142f873c9d95`).
The existing `standalone-fit --escape` image still has UFS disabled in
the r6 kernel config and payload DTB and contains no installer, so it
cannot support persistent repair through this mechanism; it remains the
non-persistent RAM emergency path. No device access or write occurred.

**Approval-gated interface, thermal witness and RAM installer image** —
Added `physical-abi.h` and `thermal-witness.c`: the misc device
`/dev/berlna_physical` is registered only when the exact compiled
64-hex gate token is present as `berlna.physical_gate=` on the kernel
command line; arming requires the same token, an exclusively opened
verified userdata handle and fresh kernel-validated eight-zone thermal
heartbeat (3 s staleness, board/battery/GPU/pm7325 limits and rising-GPU
4-sample latch). Reset/error/refusal closes and latches the session;
clean disarm/restart supports interruption recovery before completion.
The latest corrected physical kernel candidate compiled at `p9-physical.95xavpcm`:
`UNREVIEWED-Image` `8e3f9b80...`, `ufshcd.o` `656fc203...`,
`sd.o` `301c5bcf...`, config unchanged; the gate token file is private
outside Git. Added `tools/standalone/installer-init` and
`scripts/host/standalone-installer-image.sh`, which reuse the r6
inputs/DT/U-Boot/mkbootimg toolchain and the unchanged verified store
pins to build the dedicated RAM installer/repair image candidate.
Package `../denial-berlna-out/UNSAFE-standalone-installer` has
`installer.img` SHA-256
`36594db023b6aa3c1ea1b0c33444a7b6244b3477b13c413ae7cdcbc49108e096`,
`payload.itb` `4fdd628d...`, `kernel.gz` `c4dd8145...`, `payload.dtb`
`6fe2f85c...`, `cmdline` `233e585c...`, `ramdisk.cpio.zst`
`20be0b0e...`, `archive.cpio` `8514c81a...`, `contract.log`
`cc731e2d...` (contract GUARDED; placement runtime guard required as
before). The image verifies six LUN GPTs/userdata UUID, starts the
thermal witness, arms the bounded userdata session, streams the
authenticated sparse-store table/stream, writes only userdata, flushes,
readback-verifies every frame and powers off; no approval or operation
exists yet. Built ARM64 installer `af4491dd...` and witness
`88669df9...`. Tests passed with UBSan: `install-window`, `install-core`,
`install-end-to-end` (interrupted stream restart, bounded writes,
readback, protected-range preservation) and host server actual table/wire
pins. Duration model (Assumption, no physical write measured): 237.37 GB
logical write at 100–400 MB/s = 9.9–39.6 min; readback at 200–400 MB/s =
9.9–19.8 min; 2.284 GB wire transfer ~46–114 s; kernel session max
3600 s, init wall-clock 4500 s. No physical activation, boot or write.

**Independent reviews and follow-up fixes** — Codex CLI reviewed
`1e801a2` and returned NO-GO with six critical integration defects
(recorded in [review](standalone-installer-review-1e801a2.md)); a second
read-only review of `7d23318` confirmed five fixed and one partial, and
returned NO-GO with remaining critical findings C7 (binding continuity),
C8 (live kernel/UFS monitor and abort), C9 (thermal-expiry race), plus
high findings on shared RO regression, shutdown flush, FUA physical
qualification, false-positive fault tests, one-attempt semantics and
watchdog behavior. The current source addresses C7 (repeat binding under
held exclusive fd plus reset-epoch ABI), C9 (expired-heartbeat rejection
and retained rising history), H1 (conditional read-only target states),
H2 (shutdown drain after completed session), H4 (real readback/flush
failures and post-write interruption), M1/L1/L3/M5; it is not yet
re-reviewed. [Review of 7d23318](standalone-installer-review-7d23318.md)
and the exact physical qualification request remain pending fresh
independent review and owner approval; §7 recovery readiness items
remain open before any physical write.

**Official Phonewave host adaptation (2026-12-17, host-only).** Added
`denial/phonewave/devices/berlna/boot/tail/{phone.conf,denial/outputs.conf}`,
`scripts/host/phonewave-berlna-boot.sh` and
`tests/check-phonewave-bootimg.py`. The script built the private, unapproved
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/` candidate:
`phonewave-berlna-boot-UNSAFE.img` 46,309,376 bytes SHA-256
`25aa91a58457436e16685d293c435af37f567cbcd715ad86f8ac12d731c6459b`
(reusing the unchanged r6 Image, DTB bootargs-only delta and U-Boot
chainloader; official `init_boot.img` early userspace plus private firmware
in the ramdisk; official `image/boot-tail` erofs after the v3 ramdisk).
Memory contract `GUARDED`, v3/tail layout and erofs fsck/extraction passed;
QEMU reached Phonewave rescue and FunctionFS fastboot descriptors. Official
sparse `userdata.img` verified offline (7.63 GB logical <= 237.37 GB
partition). No physical operation, independent review or approval exists;
see [assessment](phonewave-berlna-assessment.md).

**Phonewave focused readiness review (2026-12-18, host-only).** Added
`reports/phonewave-berlna-readiness-review.md`, the minimal adapted-ramdisk
monitor hook (`tools/phonewave/phonewave-watch` plus the reviewed
`tools/boot-watch` helpers behind one added init line), the Phonewave monitor
bundle (`scripts/host/phonewave_monitor.py`) and its PTY/replay test.
Current private candidate
`../denial-berlna-out/phonewave-berlna/UNSAFE-adapted-boot/` has
`phonewave-berlna-boot-UNSAFE.img` 46,313,472 bytes SHA-256
`ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577`
(previous candidate preserved as `UNSAFE-adapted-boot-3203059/`). Memory
contract remains `GUARDED`; QEMU reached Phonewave rescue, watch markers and
FunctionFS fastboot descriptors; monitor PTY/replay/refusal tests passed.
Review confirms r6 forced read-only storage, identifies the minimum normal
writable-userdata kernel delta, and prepares the exact one-attempt RAM-only
`fastboot boot` request. Independent review, fresh owner approval and all
physical checks remain pending; no device operation occurred.

**Boot #25 independent review and host-monitor corrections (2026-12-18).**
Codex CLI reviewed commit `15fcba6` and returned NO-GO for the initial
operation plan: critical C1 (rescue queries and owner confirmation not
coordinated with automatic return), high H1 (delayed ext4 ordering race), H2
(premature `SHELL-READY`), H3 (host orchestration/in-scope automatic actions
incomplete), medium M1/M2 (LUN 4 and poweroff marker) and low L1. The boot
image remains unchanged (`ac1ec914…`); only the host monitor bundle and plan
were corrected. The monitor now runs bounded identity-first `fastboot getvar`
queries with process-group cleanup, requires actual shell command output,
fresh post-handoff `SCREEN-OK` owner confirmation, session-bound qualification
evidence, LUN 4 enforcement and poweroff-marker abort, and starts the
three-second window only at actual shell readiness while queries run
concurrently. `tests/test-phonewave-monitor.py` covers all corrected paths.
Delta review at `d06dcfc` found remaining C1/C1a/C1b/H1/H2/H3 issues; the
host monitor/plan were corrected again without changing the boot image:
abort exits immediately (owner Power if no verified shell, else monitored
return), queries require one unambiguous response with deadline-enforced
process-group cleanup, the observation deadline is absolute from actual shell
readiness with session/timing/owner-file replay validation, ext4 evidence is
bound to the mapped disk, and the plan uses pre-transfer logger arming,
post-disconnect monitor activation and atomic owner evidence. Updated package
`SHA256SUMS` `ba458a3e…`, monitor `SHA256SUMS` `54cd8310…`, `monitor.py`
`c02a1a71…`; final delta re-review pending before owner approval.

Delta review at `03eda10` (recorded in
[`phonewave-berlna-boot25-delta-review-03eda10.md`](phonewave-berlna-boot25-delta-review-03eda10.md))
returned NO-GO for remaining critical/high findings: same-read abort could
select the wrong emergency response; a prefixed contradictory `fastboot`
response could bypass validation; live monotonic shell-response/observation
deadlines could be bypassed; replay accepted premature/late return and
confirmation delay; and live success did not reload/validate qualification
contents while temporary-file cleanup could delete a pre-existing file. The
host monitor and tests were corrected without changing the boot image: the
first abort latches contemporaneous shell-verification state, query output
uses an exact accepted grammar across all four names, shell and observation
deadlines are enforced before accepting evidence and apply to query start/
completion, return dispatch and five-second confirmation timing are validated
live and in replay, qualification contents are reloaded and validated after
write and at disconnect, and temporary cleanup is invocation-owned. The plan
documents the allowed owner publication interval, exact orchestration and
timing contract. Package at `5042e9f` was `SHA256SUMS` `64147e4f…`, monitor
`SHA256SUMS` `e50193b1…`, `monitor.py` `87bcfd88…`; boot image remains
`ac1ec914…` unchanged. Final independent delta re-review is required before
any owner approval request; no physical operation has occurred.

Delta re-review at `5042e9f` (recorded in
[`phonewave-berlna-boot25-delta-review-5042e9f.md`](phonewave-berlna-boot25-delta-review-5042e9f.md))
returned NO-GO for remaining host-side findings: a malformed timing line could
smuggle contradictory/failure output past query validation; query
launch/completion used a caller timestamp that could be stale at actual
observation; the global return deadline bypassed the verified-shell emergency
return path; qualification revalidation tolerated 9 ms timestamp changes; and
the inclusive 2.999 s dispatch boundary had a floating-point discrepancy. The
host monitor, tests and plan were corrected without changing the boot image:
strict full-line query grammar validates the timing line format and rejects
failure markers/contradictory output, QueryRunner refreshes the monotonic clock
before launch, completion observation and acceptance and rechecks both
deadlines after collection, global deadline expiry routes verified shells
through the monitored return and unverified shells to owner Power recovery,
qualification timestamps use exact canonical six-decimal comparisons and
owner-mtime validation, and dispatch bounds use inclusive integer-millisecond
comparison `[2.999 s, 3.500 s]`. New deterministic regressions cover each
case, and the full isolated PTY/replay suite passes (`rc=0`). Commit
`6130871` recorded those corrections. A follow-up host-only delta after the
same `5042e9f` review completed the remaining conditions: live queries and
owner evidence now evaluate both the monotonic and host wall-clock absolute
observation deadlines freshly around launch, blocking I/O, completion
collection and each intermediate/final acceptance; owner metadata is validated
once through an exception-safe retaining helper so removal/replacement/read
failure enters the latched abort and emergency-return path; qualification
integrity uses exact canonical six-decimal serialization for all timestamps and
owner mtime; and strict query footer/response grammar plus post-collection
deadline checks cover all four query names. New deterministic tests cover the
wall-clock mismatch, query launch/commit guard, owner metadata removal and
canonical timestamp tampering; `python3 -I -B tests/test-phonewave-monitor.py`
passes (`rc=0`, ~72 s). Current package `SHA256SUMS` `78aede5d…`, monitor
`SHA256SUMS` `3bc7b1ac…`, `monitor.py` `ee6e4d05…`; boot image remains
`ac1ec914…` unchanged. Fresh independent delta re-review is required before
any owner approval request; no physical operation has occurred.

**Verified, boot #25 handoff.** Recovered independent Codex CLI NO-GO
verdicts on `6130871` and `faefbff` from the private review outputs.
The latter reproduced command acceptance races, buffered late evidence,
global expiry bypass and grammar defects despite passing host tests.
Preserved the concurrent host fixes and reproduced discarded emergency
confirmation in a combined read. The merged host delta also protects
deadline precedence, tracks emergency return after abort and cross-checks
query completion against a separate session record. Isolated
`python3 -I -B tests/test-phonewave-monitor.py` passed on the merged sources.
Both private manifests passed `sha256sum -c` (package `331cb259…`, monitor
`2bb2f343…`, image unchanged `ac1ec914…`). Independent delta review pending.
CI unverified. No device access or boot by this session.

**Verified, boot #25 host delta.** Independent Codex CLI review of
`fbd8f9f` returned NO-GO for automated return past 60 s and retryable
malformed query output. The revised monitor guards command dispatch and
FIFO writes on both clocks and restricts failed-process retries to the
exact no-device diagnostic. An initial deadline fixture also saw a thermal
gap, then reused stale capture evidence. Separate synthetic captures now
pass the focused boundary tests. Package `7aa05570…` and monitor `97098ec6…`
passed both manifest checks with the same image. No device access or CI run.
The full `python3 -I -B tests/test-phonewave-monitor.py` suite passed.

**Verified, boot #25 serial cutoff.** Independent Codex CLI review of
`41e34d4` cleared the monitor guards and query grammar but returned NO-GO
after reproducing late serial delivery at 60.1 s. The Phonewave bundle now
checks both handoff clocks at every serial write. Blocked and partial write
tests and the full `python3 -I -B tests/test-phonewave-monitor.py` suite
passed. Both manifests verified with `sha256sum -c` (package `be4521d7…`,
monitor `623659ef…`). No CI or physical operation by this session.

**Verified, boot #25 review gate.** Independent GPT-6 Codex CLI read-only
review of `35ded9a93cd73aa0c137aa643e6233a34e253f69` against `41e34d4`
returned **READY TO REQUEST OWNER APPROVAL**. The reviewer matched all
10 plan pins, 20 package entries and three monitor entries, reproduced
the bundle byte-for-byte and passed 10 in-memory operation-mode tests
including blocked and partial writes at cutoff. Prior unchanged reviews
were reused. Owner approval requested for the exact image in the
[operation record](phonewave-berlna-readiness-review.md). No authorization
or device access is implied.

**Verified, physical boot #25 on 2026-12-18 — qualification failed,
Android return verified.** The owner approved one conditional RAM-only
operation on XT2141-2 RETUS berlna at `35ded9a`, image SHA-256
`ac1ec9148eee055df44f40961d4783551ec0159065082be1bb430b37e48ad577`.
Approval is spent. Private evidence in `milestone-boot25` passed
`sha256sum -c SHA256SUMS`. At 15:02:58 UTC read-only ADB checks matched
identity, Android build, boot completion, unlocked/orange, HAB, slot A
and vbmeta. Battery healthy 94% at 21 °C, charger 30.377 °C, XO 27.805 °C.
Host exclusivity, private logger, manifests and single matching fastboot
target passed. At 15:05:16 UTC one transfer began. Fastboot reported
OKAY for sending and booting. The host observed disconnect at 15:05:28.
The monitor armed and expired at the 20 s handoff limit. ACM log contained
only its two headers. The owner reported a stuck black screen with a
stripe at the bottom. No shell, rescue queries or automated return.
Owner Power recovery was requested. Initial ADB polling hit an empty-list
parsing error, corrected host-side. At 15:08:20 UTC read-only Android
postchecks passed on the same device, boot complete, build
`T1RM33.1-110-17-8-2`, slot A, matching vbmeta digest and size, healthy
battery 95% at 25 °C. No retry or persistent write command was issued.

**Inaccessible:** execution stage at failure, cause of the stripe and
Phonewave rescue readiness. No further device operation is authorized.

**Verified, host-only [boot #26 candidate](phonewave-boot26.md).** At
baseline `35ded9a`, #19 and #24 logs matched. #25's larger FIT models a
143,360-byte ramoops overlap under that layout. The cause remains unknown.
`scripts/host/phonewave-boot26.sh` restored the exact #24 wrapper geometry,
omitted the EROFS tail and retained the #25 CPIO, DTB and monitor.
Reproducible image `f28741ac…`, guarded contract, manifest checks and
diskless QEMU rescue passed. No new device access or CI run.

**Verified, boot #26 review.** Separate GPT-6 Codex CLI read-only review
of `170d04de8fe68882f5b5275aa295278a9a365b6b` against `35ded9a` returned
**READY TO REQUEST OWNER APPROVAL**. All four report pins, 15 package
entries and three monitor entries passed. The reviewer verified #24's v3
envelope, FIT hashes and geometry, tail removal, Zstd window and padding,
#25 CPIO identity and unchanged controls. No critical blocker identified.
Actual #25 placement, ABL tail handling and #26 physical behavior remain
unknown. The memory contract remains GUARDED. Host rehearsal
`python3 -I -B tests/test-phonewave-monitor.py` passed at `170d04d`.
Fresh approval requested. No #26 device operation performed.

**Verified, #26 preflight hold at `170d04d`.** The owner conditionally
approved one monitored RAM-only boot of `f28741ac…`. Commit, review, image,
both manifests, isolated monitor import, tool version and host exclusivity
checks passed. The read-only ADB device-list gate did not establish a
single matching authorized target. The host kernel journal showed a
disconnect on the previous USB port. Stopped before Android property,
battery and thermal checks. No transfer, attempt marker or automatic retry.

**Verified, #26 owner-requested preflight recheck at `170d04d`.** ADB
matched one authorized target, completed Android boot, build, slot A,
vbmeta, HAB and unlock state. Battery healthy at 94% and 27.0 °C.
Charger measured 32.024 °C against the 30.5 °C ceiling. Stopped before
XO validation. No transfer, persistent write or automatic retry.

**Verified, #26 requested recheck at 15:25 UTC (`170d04d`).** Read-only
Android identity and boot checks passed. Healthy battery 94%, 26 °C.
Charger 30.933 °C still exceeded 30.5 °C. Stopped before XO validation
and transfer. No attempt consumed.

**Verified, physical boot #26 on 2026-12-18, reviewed `170d04d`.**
Phonewave rescue reached, qualification rejected, Android return verified.
Approval spent for image
`f28741ac05b065b8bc61491e526af76b32a676566977a40d5fa25a3f7d41a8db`.
Private `milestone-boot26` capture and independent review verified with
`sha256sum -c SHA256SUMS`. Fresh 15:30:28 UTC preflight passed (identity,
build, boot, slot A, HAB, unlock, vbmeta, healthy 95% battery at 25 °C,
charger 30.235 °C, XO 28.548 °C). Both manifests, host exclusivity,
logger, terminal, bootloader identity and product passed. One transfer at
15:31:21 UTC, both stages OKAY. Monitor armed after disconnect. U-Boot
reported #24's initrd extent 0xae2f4000..0xafffe42e and FIT copy at
0x258800000. Handoff at 15:31:37.464, Linux ACM at 15:31:40.190.
KERNEL-OK and Phonewave rescue (no system installed) recorded.

**Verified failure.** Shell-ready marker had a duplicate prefix. Live abort
before verified shell, no FIFO command or automated return. Replay
(`python3 -I -B monitor.py CAPTURE --replay`) rejected invalid evidence.
First rejection in offline Monitor.feed at ACM line 161, 15:31:40.897,
where a malformed thermal record contained part of the kernel watch header.
Owner SCREEN-OK file present after abort. No valid qualification record.
Power recovery requested immediately. Linux ACM disconnected at
15:32:42.499, 65.035 s after handoff, beyond the 60 s operator deadline.
Android postchecks at 15:33:23 UTC matched device, completed build, slot A,
vbmeta digest and size, healthy 95% battery at 27 °C. No retry or
persistent write command. No further operation authorized.

**Inaccessible** exact cause of the mixed console bytes and physical
Power-key timing. Resolve capture integrity and recovery timing before
another trial. No evidence establishes #25's exact failure cause.

**Verified, [#27 host candidate](phonewave-boot27.md) from `170d04d`.**
Owner confirmed #26 reached rescue. Preserved #26 package and capture
manifests passed. The new console serializes marker, kernel and fixed
probe output. Only two CPIO members changed. Repack reproduced image
`6e966e51…` with identical FIT geometry and identical GUARDED contract.
Initial test fixtures missed the logger's real handoff, matched a UFS
function name as a shell prompt and injected an RTC fault before probe
verification. Corrected the fixtures and retained separate early and
late RTC cases. `python3 -I -B tests/test-phonewave-boot27.py` and
`python3 -I -B tests/test-phonewave-monitor.py` passed, including rejection
of the real capture, monitored returns and strict refusal paths. No
device access, kernel rebuild or CI run for #27. Delta review pending.

**Verified, #27 independent review.** Separate read-only GPT-6 Codex CLI
review of `1ae25b71a5bd772efa87102170dc85fe1f706760` against `170d04d`
returned **READY TO REQUEST OWNER APPROVAL**. All pins, manifests, FIT
hashes, #26 geometry, the two CPIO changes and fixed probe matched.
The reviewer reproduced the real capture refusal and tested RTC, thermal,
missing ext4, acknowledgement and disconnect cases in memory. No critical
blockers identified. The reviewer did not rerun the lead's PTY or ARM
QEMU tests. Physical ACM timing and Android return remain unverified.
Fresh owner approval requested for #27. No device access for #27.

**Verified, boot #27 preflight hold, 2026-12-18 18:08 UTC.** The owner
conditionally approved one monitored RAM-only operation at `1ae25b7`
with image `6e966e51…`. Commit, review, pins, both manifests, isolated
monitor import, host tool and exclusivity checks passed. The initial
read-only ADB device-list check did not establish a single matching
authorized target. The previous USB port had disconnected. Stopped
before property and thermal checks. No boot command, attempt or retry.

**Verified, physical boot #27 at `1ae25b7`, 2026-12-18 UTC.** Rescue,
serialized shell and monitored return worked. Qualification rejected
for missing evidence. Approval spent on one RAM transfer of
`6e966e5170aaaf3ade9f77b93676986b979bf8c06aaef957df54b89ac388952f`.
Private `milestone-boot27` evidence passed `sha256sum -c SHA256SUMS`.
After USB reconnection and owner direction, fresh 18:09:26 preflight
matched identity/build, boot, slot A, vbmeta, HAB and unlock state.
Healthy battery 90% at 24 °C, charger 29.023 °C, XO 27.489 °C. Both
manifests, host exclusivity, local alerts, logger and single matching
bootloader target passed. Transfer at 18:10:16 reported both stages OKAY.
Monitor armed. U-Boot reported the same 0xae2f4000..0xafffe42e extent.
Handoff 18:10:31.781, Linux ACM 18:10:34.526 and Phonewave rescue logged.

**Verified from ACM, owner and query files.** One readiness hint, fixed
probe at 18:10:35.264, P9BAT at 35.271, P9MAP and P9END at 35.272.
Owner token and four session-bound query results checked in-window.
Offline Monitor.feed through the pre-return records verified five thermal
samples, both supply notices, 35 expected denial records, LUN 4 and
read-only mapping. No prior parser error. Zero expected ext4 rejections,
so the live monitor rejected missing evidence. One return at 18:10:38.341
(+3.070 s), acknowledgement at 38.358, disconnect at 38.778 (+0.437 s
from dispatch). No qualification file. Replay rejected as early return
because successful qualification was incomplete. Read-only Android
postchecks passed at 18:11:19 on the same device, completed build
T1RM33.1-110-17-8-2, slot A, matching vbmeta digest and size, healthy
battery 91% at 25 °C. No persistent write command or retry issued.
**Inaccessible** why the ext4 diagnostic was absent. No further device
operation authorized.

## Standalone Phonewave transition after #27

**Verified on the host against 1ae25b7.** The historical rejection stands.
`tests/check-phonewave-permanent.sh` reproduced the missing diagnostic
with #27's kernel and BusyBox in diskless ARM64 QEMU. Blank ram0 returned
EINVAL twice. Only adding `loud` emitted the ext4 line. BusyBox mount
defaults to MS_SILENT, Phonewave init line 129 redirects stderr, and
the pinned Linux fs/ext4/super.c:5202,5341 checks !silent. **Assumption**
the same suppression explains #27. Its exact mount errno is inaccessible.
The positive #24/#27 mapping and R2 private identity agree across different
disk letters. No error string is required for that comparison. No new
physical qualification or write authority follows.

**Verified locally** on the working tree following 1ae25b7. Built two
isolated kernels with unchanged r6 config, checked the official ext4,
image hashes, #27 envelope, FIT and guarded memory contracts. Focused
tests passed for mapping, UUID, ranges, CDB, thermal timeout, stream,
flush failure, readback and neighboring regions. Diskless negative boots
of both packed kernel/ramdisk pairs powered down on missing binding or
missing installer mode. No positive physical write or installed boot test.
CI not run. [Candidate and remaining gates](phonewave-install.md).

**Verified, 33761e9 independent Codex CLI review NO-GO** —
[findings and revised artifacts](phonewave-install.md). Host-only follow-up
added a final monitored kernel check, guarded shutdown sync and an
independent tail-free bootstrap. Same r6 config and #27 geometry.
The extended check-phonewave-permanent.sh ARM64 read-only fixture passed
official ext4 mount and FIT firmware publication without boot_a. It calls
the mount function on virtio, bypassing the physical GPT path. Local
test-phonewave-install-monitor.py passed. No CI or device operation.
Host AVB descriptor comparison of three available Android boot candidates
found zero exact matches for the signed 54415360-byte slot-A extent.

**Verified, 07335a1** — independent CLI re-review passed the four host
corrections only. ARM64 guest challenge/ACK fixture exposed CRLF framing.
Subsequent host monitor regression passed with #27's actual 35 denials
crossing init, CRLF, missing and altered records, gap, thermal fault,
duplicate ACK challenge and private socket capture. Images unchanged.
No CI, physical qualification, phone access or persistent write.

**Verified, c323f36** — independent host parser delta PASS. Both private
image manifests and #27 package and capture manifests rechecked. See
[scope and limits](phonewave-install.md). Recovery §7 remains open.

**Verified host checks, 2026-12-18** — both `installer/` and `boot_a/`
manifests passed `sha256sum -c`, direct image hashes matched the reviewed
pins, and `standalone_install.py --phonewave --check-only` passed the
authenticated table/wire pins (`bytes=4838579242`) with the full logical
store digest pinned. No phone access. Owner accepted loss of Android,
Magisk and userdata and does not require 17-8-2 restoration; the configured
exact stock boot is not a brick-prevention blocker for standalone Denial.
The unchanged official 17-12 package is a verified one-way emergency
Android restore target with documented limitations. Forced-reset and manual
bootloader-entry timing are resolved from existing physical boots 1–3,
#18, #23, #24, #26 and #27. The staged operation and exact stage 1
userdata-write approval request are in
[phonewave-permanent-operation.md](phonewave-permanent-operation.md).
No approval or device operation occurred yet for the staged request.

**Attempt 1, 2026-12-18 18:55 UTC — stage 1 incomplete, approval spent.**
Owner approved the exact `installer.img` stage 1 request. Fresh read-only
preflight matched identity/build/slot A/vbmeta/HAB/unlocked/boot and cool
gate (charger 30.136, XO 29.121 °C, battery 91 % at 26 °C). Fastboot preflight
matched slot A, unlocked, boot slot health, `boot_a` 100663296 bytes and
`userdata` 237371371520 bytes. One `fastboot boot` returned transfer/Booting
OKAY. Host prebound server served `/table` and `/stream`; guest reached
`INSTALL READY` and `P10 BINDING ... verified under lock`. The reviewed
monitor rejected the expected one-shot r6 UFS RTC filter-denial pair at
11.241/11.243 s after 10 thermal LEASE cycles (it treats any post-ACK error
record as a fault), stopped ACKs, witness timed out, init killed installer
and powered off. Server sent 54,526,987 wire bytes before client close, so
only a prefix of userdata may have been written; no non-userdata write path
was active. Phone enumerated off-mode (no ADB/fastboot). Private capture
`stage1-permanent-20261218T185515Z.eTDBF6` has verified checksums. Host-only
monitor fix whitelists exactly that ordered pair once and rejects mutations;
tests and actual-capture parse pass. No image rebuild, no automatic retry;
fresh approval required for attempt 2. Details in
[phonewave-permanent-operation.md](phonewave-permanent-operation.md).

**Attempt 2, 2026-12-18 20:00–20:10 UTC — stage 1 interrupted at 118 GB by
thermal guard, approval spent.** Owner-approved stage 1 used the same
`UNREVIEWED-w8gsii1k/installer/installer.img` (`713f524f...`) with the
host-only RTC-pair correction. The monitor opened `/dev/ttyACM0` at 20:00:49
UTC; `INSTALL INIT` appeared at kernel 1.2477 s, binding at 3.4393 s, and
the guest reached frame 28,144 / 56,594 (`bytes=118044491776`, 118.0 GB,
49.7 % of logical userdata) at 603.751 s. The guest emitted 593 LEASE lines;
the monitor accepted 592 and refused the 593rd at
`xo=37855 quiet=31625 sdm-skin=40022 chg-skin=40978 pm7325=37000 batt=31000
gpuss0=39900 gpuss1=39500` raw ADC7 counts. Only `chg-skin-thermal` exceeded
the old 40960 ceiling (40.000 °C; 40978 raw = 40.018 °C using the 1024
counts/°C table unit, so the earlier "40.960/40.978 °C" labels were the raw
counts read as milli-°C). The host monitor wrote `SUPERVISE_FAIL` at
20:10:51 UTC without ACK; the witness lease was not renewed. The monitor
stopped capturing before the guest-side STOP/power-off; that power-off is
the reviewed fail-closed path but was not host-captured this attempt. The
armed write window was only userdata `[3903744, 61855739)`; no protected
partition was in any write window. Private attempt log/monitor evidence is
`../denial-berlna-out/denial-install.iKML7D/`, not committed.

**Sensor and hardware evidence.** `chg-skin-thermal` is the PM7325B /
PM8350B-class ADC7 GPIO2 channel `0x34b`, stock label
`pm7325b_chg_skin_therm` / stock zone `chg_therm`, not the PM7325 temperature
alarm or `pm7325b_chg_temp`. Stock `thermal-engine-berlna.conf` uses
`chg_therm` only as a weighted input to virtual `BACK_TEMP` for staged
battery current actions (no 40 °C hard limit); the stock zone is a
`user_space` placeholder. The permanent kernel DTB has four board zones with
passive `45000` and critical `60000` raw ADC7 trips; `chg-skin` additionally
has the stock-table charge-current trips `37888` (3.0 A), `39936` (1.5 A)
and `41984` (0.5 A) in `kernel/phase8/berlna-glink.dtsi`. The old 40960
installer guard was below the chg-skin charge trips and the passive trip, not
a hardware-derived limit.

**Host/kernel thermal fix and new host candidate.** `tools/standalone/physical-abi.h`
and `kernel/phase9/physical-window.h` now define/use
`BERLNA_PHYSICAL_BOARD_MIN=10240` and shared per-zone board ceiling
`BERLNA_PHYSICAL_BOARD_MAX=45000`; `scripts/host/phonewave_install_monitor.py`
uses the identical `BOARD_MIN=10240` and `BOARD_MAX=(45000,45000,45000,45000)`
order. Samples above 45000 fail closed. Battery remains `10000–<40000`, the
PM7325 sentinel remains `37000`, GPU zones remain `10000–<55000` with the
rising-four-sample refusal, the kernel critical trip remains `60000`, and the
exact LBA range/FUA/session/epoch checks are untouched.
`tests/test-phonewave-install-monitor.py` passes with the attempt-2 values
and boundary/mutation cases; replaying the actual 593-LEASE attempt-2 capture
passes with the new ceiling. Rebuilt physical kernel
`p9-physical.O8jGq33F/UNREVIEWED-Image` (`dbbb25a3...`), then fresh host
package `permanent-host/UNREVIEWED-dgcirx7i/`: `installer.img`
`f453cb2cdcc6ad769773c424d38474c556659bb56840b5774936c97a9f806128`,
`boot_a.img` unchanged `f6413505...`; manifests, `phase9-installer.sh`,
`phase9-physical-confinement.sh`, `tests/check-phonewave-permanent.sh` and
store checks pass. No independent review or new physical approval yet.

**Resume determination.** No incremental-resume development is required or
justified. The installer always starts at offset 0, authenticates the full
frame table and stream, writes only exact userdata with O_DIRECT/O_DSYNC/FUA
and verifies every readback frame; `tests/install-end-to-end.c` already
exercises interruption after the first frame followed by a fresh generation
rewriting from zero while preserving protected bytes. A fresh full rewrite
from byte 0 on the new candidate (after independent review, fresh preflight
and exact owner approval) safely overwrites the partial prefix; attempt 2
averaged about 196 MB/s during write progress so its full write projects near
20 min, within the 3600 s kernel write session and 4500 s total deadline
(readback duration still unmeasured). Do not treat the partial userdata as
resumable state.

**Final software preparation and handover (2026-12-18).** The final private
release is packaged at
`../denial-berlna-out/phonewave-berlna/release/berlna-standalone/` with
`installer.img` (`f453cb2c...`), preserved working `boot_a.img`
(`f6413505...`), full logical official `userdata.ext4` (`fe8caf88...`), the
manual host runner `install-berlna.py`, helper modules, `README.md` and
`SHA256SUMS` (`d192f9cfcf8f1c39760a9c328343db369ec3a5dd2b2e70d89b71bb29bce54002`).
Thermal policy is consistent between host and kernel (board 10240–45000 raw
inclusive, PM7325 37000, battery 10000–<40000, GPU 10000–<55000, critical
60000); physical confinement, FUA/session/epoch checks and the working
kernel/touchscreen/GPU/firmware/storage protections are unchanged. The manual
procedure, exact copy-and-paste commands and emergency recovery steps are in
[docs/install-berlna.md](../docs/install-berlna.md).

**Independent software review.** At final source commit `ab99edf8` the
AGENTS.md-authorized separate Kimi K3.1 Pro OpenCode session returned **GO for
software preparation/handover only** after focused re-review of all prior
findings; the report is
[phonewave-installer-final-review.md](phonewave-installer-final-review.md). It
verified release manifests, FIT/kernel identity, preserved boot image,
thermal/confinement consistency, host supervision evidence/HTTP/USB/timing
controls, and the operator command/recovery guide. The review grants no
physical-operation authorization; the owner performs all phone operations
manually. No physical test, device access, ADB/fastboot command, flash, mount
or retry was performed by the developer.

**Post-handover USB discovery fix (2026-12-18).** The first manual run of the
final release (`../denial-berlna-out/phonewave-berlna/release/install-runs/stage1-20261218T220709Z-yienu14a/run.log`)
stopped before opening any serial device with
`FAILED: STOP: unexpected new ACM device /dev/ttyACM0: usb=('18d1', '4ee0')`.
`18d1:4ee0` is the known U-Boot intermediate USB stage before the Linux
installer gadget (`1d6b:0104`), so no acknowledgement, NCM command or write
was sent and no kernel or installer image rebuild was needed.
`scripts/host/phonewave_install_run.py` now reuses the prior physical-attempt
USB lifecycle (`scripts/host/acm-log.py --phase9 --reconnect` semantics):
recognize `18d1:4ee0`, never open or acknowledge it, wait within the existing
bounded timeout for its disconnection (including same `ttyACM` name reuse),
then require the exact Linux `1d6b:0104` identity/parent and exclusive open.
Unexpected ACM identities remain fatal, a still-present intermediate blocks
discovery, pre-existing intermediate baselines are rejected, and thermal
supervision starts only after the Linux ACM is opened. The focused regression
test in `tests/test-phonewave-install-run.py` covers the transition,
same-name reuse, no-open timeout while U-Boot remains, baselines and
unexpected identities. The release `install-berlna.py`/`README.md` were
updated and release `SHA256SUMS` regenerated for host-only handover; no
physical operation was performed by the developer.

**Stage 1 attempt 3 stall root cause (2026-12-18T22:22Z run `stage1-20261218T222202Z-ywt8t724`).**
**Verified** from the private ACM log and host journal: the write reached
frame 363 / 56,594 (1.52 GB) with healthy temperatures and no UFS error, then
stopped. At 22:23:30.94 UTC NetworkManager's 45 s DHCP attempt on its
auto-created "Wired connection" for the new `cdc_ncm` interface timed out and
NetworkManager reset the device, removing `172.16.42.2/24`. The TCP stream
stalled; the phone's `recv` reached its 30 s `SO_RCVTIMEO`, `install`
exited, init sent `P10 STOP install`, and the host monitor refused that line
(reported only as `installer supervision refused`). No phone-side or
write-confinement defect was involved; the partial userdata prefix is
discarded by the next full write from byte 0.
Fix (host-only; `installer.img`, `boot_a.img` and `userdata.ext4` unchanged):
`phonewave_install_run.py` preflights NetworkManager before phone boot, sets
the installer interface runtime-unmanaged (`nmcli device set IFACE managed
no`, verified `unmanaged`) before addressing it, checks the address on every
ACK (stopping within one lease if it disappears), and reports the phone's
`P10 STOP` reason, the offending line and stream-server errors.
Regression tests: `tests/test-phonewave-install-run.py`.

**Stage 1 completed (2026-12-18T22:43–23:10Z, run `stage1-20261218T224258Z`).**
**Verified** (private run log): ordered binding, write 56,594/56,594 frames
and readback 56,594/56,594 frames, `P10 INSTALL COMPLETE readback=verified`.
Maximum `chg-skin` 40.01 °C against the 43.95 °C ceiling. The host fixes
above were in use: NetworkManager released the NCM interface (state 10) and
the transient udev ACM permission race was absorbed. The two preceding
attempts stopped before any write (one early installer power-off at 22:34,
one host ACM permission STOP at 22:41).

**Stage 2 root cause: `boot_a` initramfs entry order (fixed).** The
released `boot_a.img` `f6413505...` powered off ~1.5 s after the kernel
started on every attempt (warm, cool and cold start; diagnostic copy with
early USB kmsg streaming could not enumerate in time). The phone screen
showed `cp: can't stat` from installed init, i.e. `stop firmware`.
**Verified** offline: `phonewave-permanent.py` renamed `bin/key-held` to
`usr/lib/berlna/phone.conf` in place, leaving it as archive entry 5 while
`usr/lib/berlna` is created at entry 77. The kernel's initramfs unpacker
drops a file whose parent directory does not yet exist (host `cpio -d`
hides this), so `/usr/lib/berlna/phone.conf` was absent at boot. The
builder now emits relocated entries right after their parent and fails the
build if any entry precedes its directory
(`tests/test-phonewave-permanent-archive.py`). The rebuild reproduced
`installer.img` byte-identically (`f453cb2c...`); the new `boot_a.img`
`ae09ebe1cfb5923ac7681004329c05f3462a11daf31200c42988d5974cecc32f` has the
same 81 entries, contents and metadata, reordered only.

**Stage 2/3 outcome (owner-approved).** RAM `fastboot boot` of `ae09ebe1...`
reached the Denial session from installed userdata (owner observed;
gadget `1d6b:0104` enumerated). Read-only checks (product berlna, slot a,
has-slot boot, `partition-size:boot_a 0x6000000`, artifact hash) passed and
`fastboot flash boot_a` succeeded at 23:39Z. With USB disconnected the phone
cold-booted to Denial from internal storage (owner observed).

## 2026-12-18 · Phase 10: Wi-Fi in boot_a, chg-skin boot holdoff, Bluetooth open

**Second-boot report resolved.** The "won't boot again" after the first
standalone boot was not a defect: the installed Denial image sets
`HandlePowerKey=ignore`, so Power only blanks the display. Restarts from
Denial's own menu boot cleanly (owner observed).

**Wi-Fi works (verified, owner observed, standalone).** Radio kernel
`7.3.7-berlna-radios` (`kernel/phase10/radios.config`: ath11k AHB, hci_qca and
their stacks built in; module loading stays disabled). DT
`kernel/phase10/installed-wifi.dts`: WPSS and the WCN6750 Wi-Fi node enabled
over the stock reserved-memory map (checked equal). Firmware is read from the
phone's own `modem_a` (`wpss.*`, berlna BDF `bdwlan.elf.berlna.ipa`, the name
Motorola's icnss2 picks for berlna) and `bluetooth_a`, each set read-only at
the block layer and mounted `ro,noload` by installed-init, then linked into
the firmware path, which now names `/run/berlna-modules/...` so it resolves
before and after switch_root. installed-init re-probes `17a10040.wifi`, whose
first probe found no firmware. Nothing proprietary is in the repo or image.
dropbear (unused by boot_a) left the initramfs for the larger kernel inside
the fixed FIT envelope. `boot_a` `f2c47d0995c0e89865a6f005113dcfd2f3e756c4d743e5d2b640e562f3117b92`
was RAM-tested, then flashed after the same read-only checks (owner-approved,
20:05 local); WPSS up, Wi-Fi connected with USB disconnected and after a
restart. Rollback image `ae09ebe1...` is kept privately.

**Warm-boot power-off fixed in the kernel (owner decision A).** Back-to-back
test boots warmed the board until every image, including the known-good
`ae09ebe1` diagnostic copy, died before userspace and the phone boot-looped;
it booted again after cooling. Cause (recorded earlier, boots 9-12): chg-skin
reads a bogus near-trip value until the ADSP releases GPIO2, so the 60000
critical trip fired on a warm board. `0001-berlna-thermal-critical-holdoff`
plus `berlna,critical-holdoff-ms = <10000>` on chg-skin only ignores that
zone's critical trip for the first 10 s after boot (logged as
`BERLNA-THERMAL`); afterwards it acts as before. All other trips and zones
are unchanged. **Not yet observed** acting on a warm boot.

**Bluetooth: open.** RAM bisection: the radio kernel alone, and Wi-Fi alone,
boot; adding the six WCN6750 rails as RPMh regulators reset the phone before
userspace even with every rail pinned to its downstream init voltage and
always-on (a Linux apps vote replaces the bootloader's), so `berlna-bt.dtsi`
now describes no rails. The later UART-only and rail-free results came after
the board had warmed (the known-good image failed too), so they are not
trustworthy; Bluetooth is left out of the flashed DT until re-tested cool.

## 2026-12-18 · Phase 10: Bluetooth works; boot_a with Wi-Fi and Bluetooth flashed

**Thermal holdoff observed on hardware.** `BERLNA-THERMAL chg-skin-thermal:
critical trip at 62763 ignored 547 ms after boot (holdoff 10000 ms)`; the
board then booted normally. The earlier "UART resets the phone" bisection
results were the warm-board power-off: the same rail-free Bluetooth DT
booted once the holdoff was in.

**Two Bluetooth defects found and fixed (owner observed devices listed).**
- `qcom_geni_serial 99c000.serial: Invalid line -19`: with no `serial` alias
  the driver computes a negative port line. `berlna-bt.dtsi` adds
  `serial1 = &uart7` (as sm7325-motorola-dubai).
- The controller then came up (`QCA setup on UART is completed`, firmware
  `BTFW.MOSELLE.1.1.0-00477` from the phone's own bluetooth_a) but
  unconfigured: ABL, which passes the factory address on Android, is not in
  this boot chain, so there was no mgmt index and bluetoothd could not power
  it. `tools/phonewave/bt-address/` sets a stable, locally administered
  address derived from the phone's machine-id at each boot (udev on hci0 →
  `berlna-bt-address@hci0.service`); nothing about the address is stored.
  Installed on the phone's root over SSH. Powered on and found 13 devices.

**SSH for diagnostics.** The owner approved root SSH over the USB link with
a dedicated key. A test-only boot image wrote the public key to
`/root/.ssh/authorized_keys` (root's password field is `*`, key-only;
`PasswordAuthentication no` unchanged). The kernel-cmdline credential route
did not work because an empty file already existed.

**boot_a** `82c237798a386c16737437d1f9210ba07fb0fd55f7218bfd1c3511d828ff5d64`
(Wi-Fi, Bluetooth, chg-skin holdoff; no diagnostic or test-only content) was
flashed after the same read-only checks (owner-approved, 20:42 local).

## 2026-12-19 · Phase 11: berlna as a Denial device (linux-perpetua + phonewave)

The owner asked for the port to follow Denial's own instructions. The U-Boot
chain and the fixed 28.7 MB FIT existed because ABL takes the device tree
from `vendor_boot`; upstream linux-perpetua now has `ARM64_FDT_HANDOFF` and
a version 3 `android-gki` writer (6f05db892), which remove that reason.

- linux-perpetua `perpetua/v7.3` at `538e1ecdc` + 8 commits
  (`kernel/perpetua/`): the display reset deferral, Tianma panel, NT36675
  touch, ADC7 timeout fix and chg-skin holdoff carried over; UFS write
  confinement and diagnostics dropped. berlna registered as a device;
  `devices/check berlna` passes. Release `7.3.7-devices1-berlna`, drivers as
  modules (touch too: it loads its firmware into the controller).
- Host handoff test against the captured ABL tree: built-in tree boots,
  slot suffix and initrd kept, memory map carried, factory Wi-Fi and
  Bluetooth addresses taken from ABL's bootargs.
- phonewave `devices/berlna`: `build-boot.sh` (as vili), tail
  `stock-firmware.conf` binding ADSP, WPSS, GPU and Bluetooth firmware from
  the slot's own `modem`/`bluetooth` partitions (hashes from this phone),
  touch firmware in the private vault. Denial's published 2026.12.06
  init_boot ramdisk is used unmodified.
- `boot-1.img` (96 MiB, for `boot_b`) packed; not yet on the phone.

Fingerprint: `modem_a` carries both Egis (`egtzappf`) and Goodix
(`goodixfp`) trusted apps; which sensor berlna has is still to be read.

## 2026-12-19 · Phase 11b: Denial-standard boot on slot B, loudspeaker

- `boot-1.img` RAM-tested, then `boot-2.img` (touch module autoload, patch
  0009) flashed to `boot_b` and `set_active b`: the phone boots
  linux-perpetua `7.3.7-devices2-berlna` on its own, `slot-success` marked
  slot B successful. Touch, Wi-Fi, Bluetooth (factory address through the
  FDT handoff; the old derived-address helper was removed from the phone)
  work. Droidloom set itself up and reports "Android is ready"; Play Store
  and Chrome were installed and run. Slot A keeps the old U-Boot chain as
  fallback.
- Loudspeaker: the stock amplifier at I2C1 0x34 reads product ID 0x1852
  (not AW88261; `boot-3.img` showed `unsupported device id = 1852`).
  Patches 0010-0014: q6routing senary MI2S mixer, sm8250 senary MI2S clock
  and `motorola,berlna-sndcard`, the DT speaker link on the LPASS I2S2 pads,
  and a small `aw882xx-1852` codec driver following Motorola's stock
  aw882xx driver (stock register list loaded unchanged; no battery or
  temperature monitor). `boot-4.img` (`7.3.7-devices4-berlna`) on `boot_b`:
  card `Motorola-Edge-2021`, PipeWire "Speakers"; the owner heard a clean
  test tone after a WirePlumber rule raised the speaker headroom (the
  default 10 ms periods ran the q6asm buffer nearly dry: stutter).
- Still open: microphones, earpiece and headset jack (WCD9370 over
  SoundWire), fingerprint, camera, modem/SIM.

## 2026-12-19 · Phase 11c: earpiece and main microphone

- Patches 0015-0016: WCD9370 on the LPASS RX/TX macros (clocked through
  q6afecc, as Elite owns the ADSP), its supplies, reset and both SoundWire
  slaves, the earpiece and capture DAI links (`boot-5`/`boot-6`).
- Captures were all-zero with the whole DAPM path, the SoundWire ports and
  the decimator up. Setting TX macro `SWR_CTRL` bit 0 and the AMIC0/1 clock
  select (as downstream bolero does on codec 2.0) through `/dev/mem` during
  a capture brought the signal in; patch 0017 does it in `lpass-tx-macro`.
  `boot-7.img` (`7.3.7-devices7-berlna`) flashed to `boot_b`.
- UCM: Speaker, Earpiece (the owner heard a test tone) and Mic (AMIC1, the
  owner heard their own recording; +12 dB decimator gain). The second
  microphone (AMIC3: ADC2 on INP3) powers up but delivers no signal yet and
  is left out of the profile.
- Still open: second microphone, USB-C headset, fingerprint (Egis), camera,
  modem/SIM (deferred by the owner).

## 2026-12-19 · Phase 11d: second microphone, fingerprint kernel side

- Second microphone: the SoundWire master opens each port with the codec
  port's own channel mask, so ADC2 (WCD937x port 2 mapped to master port 1)
  arrives on master port 1 channel 1, TX macro input SWR_MIC0, like ADC1.
  Patch 0018 routes ADC2_OUTPUT to "TX SWR_ADC0"; UCM Mic2 reads "ADC0".
  Both microphones record (one at a time).
- Fingerprint: berlna's sensor is an Egis ET5xx (stock `egistec,et516`,
  Android ran `ets_hal`; trusted app `egtzappf` in `modem_a`). Patches
  0019-0020 add it to `tee-fp` with Motorola's reset timing (30 ms low,
  20 ms settle) and the DT node (reset gpio35, interrupt gpio34, L9C 3.0 V).
  `boot-8.img` (`7.3.7-devices8-berlna`) on `boot_b`: `/dev/tee_fp` present.
- Next: an Egis worker for Denial's fingerprint stack, speaking the
  trusted app's command format (read statically from the vendor HAL).

## 2026-12-19 · Phase 11e: the fingerprint app answers

- The QTEE object path (`/dev/tee0`, IQSEEComCompatApp) cannot drive
  `egtzappf`: the app requires a request of at least 0x85c bytes and a
  response of at least 0x814, and QTEE refuses inbound messages over about
  4 KiB (the compat call also needs full-size echo copies of both).
- Patch 0021 gives the SCM a QSEECOM heap (20 MiB no-map at 0xe4000000,
  in plain RAM below 4 GiB, 4 MiB aligned, like stock's 32 MiB
  `qseecom_region`), so the legacy QSEECOM interface can load the app.
  `boot-9.img` (`7.3.7-devices9-berlna`, sha256 `5bc16f2c…ac88`) on `boot_b`.
- A one-shot test module (private, not in the repo) loaded the stock app
  over the legacy interface with the sensor powered through `/dev/tee_fp`:
  `data_init` returns 0 with two bytes of sensor information. The app asks
  the GP file listener for its state files under
  `/data/vendor_de/0/fpdata/`; the test answered "not found" and nothing
  was written.
- Next: an `egis-qsee` driver (after `fpc-qsee`) and a phonewave worker.

## 2026-12-19 · Phase 11f: fingerprint app over /dev/qseecom_app

- Patch 0022 adds `QCOM_QSEECOM_IOC_LOAD` (start an app from a user image;
  unloaded when the file closes) and `QCOM_QSEECOM_IOC_SEND_DATA` (request
  plus a side buffer whose 32-bit physical address is written into the
  request) to `qcom_qseecom_app`, and enables it for berlna.
  `boot-10.img` (`7.3.7-devices10-berlna`, sha256 `37f6b632…a821`) on `boot_b`.
- `denial/phonewave/services/fingerprint/egis/`: transport, listeners and a
  bring-up CLI. Verified on the phone: load, `data_init`, prepare, template
  list (0), cleanup, unload, in 0.4 s.
- Enrollment stops at the trusted app's auth-token check (`init_enroll`
  code -59): it needs a hardware auth token signed by the TEE Gatekeeper.
  Next: Gatekeeper and secure storage over QSEECOM, as Denial does on vili.

## Phase 11g: TEE Gatekeeper over QSEECOM (2026-12-19)
- Stock gatekeeper HAL (android.hardware.gatekeeper@1.0-impl-qti) uses the same CBOR commands
  (0x21001 enroll, 0x21002 verify) as Denial's gatekeeper-qseecom; Denial's uid 941003 is
  separate from Android's user 0, and Denial sends no delete commands.
- Dry run with RPMB writes refused: one authenticated 2-block write (address 1316) per enroll.
  Gatekeeper RPMB blocks 1312-1359 and persist/data were backed up first (private vault).
- First attempt: with the TEE socket up, the existing software-PIN record could not be
  verified or changed (handle belongs to the software provider). Rolled back, then moved the
  owner's lock-pin record aside (backup kept on the phone) and set a new PIN: TEE enrollment,
  self-verification and unlock verify succeeded; RPMB commits result 0.
- phone.conf: gatekeeper=qseecom, secure-storage=qseecom (units also enabled in /etc for boot-10).
- Recovery: `systemctl disable --now qseecom-gatekeeper.socket qseecom-secure-storage.service`
  returns PIN checks to the software provider; restore the backed-up lock-pin record or unlock
  with the account password and set a new PIN.

## Phase 11h: fingerprint enroll and unlock (2026-12-19)
- Enrollment and verification work on Motorola's egtzappf through Denial's stack
  (Settings -> fprintd -> uff driver -> helper -> egis-worker). The owner's PIN is
  verified by keymaster64; its signed token authorizes enrollment; keymaster64's
  auth-token key reaches the app only as keymaster returns it (stock HAL flow).
- Verified: two prints enrolled; enrolled finger unlocks; a different finger is rejected.
- On the phone (rootfs, until packaged): libfprint with the egistec entry, egis-worker,
  qseecom-secure-storage with the Egis file commands; build tools (gcc, meson, glib2-devel)
  installed. Test tail at /var/lib/berlna-fp-tail via a fprintd drop-in until a boot image
  carries fingerprint/sensor.conf and firmware/egis/egtzappf.elf.
- Recovery: remove /etc/systemd/system/fprintd.service.d/60-berlna-egis-test.conf and
  restore the backed-up libfprint and qseecom-secure-storage (root's berlna-fp-backup);
  prints live in /var/lib/qseecom-secure-storage/egis; the PIN falls back to the software
  provider with `systemctl disable --now qseecom-gatekeeper.socket qseecom-secure-storage.service`
  (then set a new PIN, or unlock with the account password).
- boot-11 (tail: fingerprint/sensor.conf, firmware/egis/egtzappf.elf, phone.conf
  gatekeeper/secure-storage=qseecom) flashed; PIN, prints and fingerprint unlock survive reboot.
- The session starts locked: /etc/systemd/system/denial.service.d/50-start-locked.conf runs
  `denial-session --start-locked` (deniald's option; the environment variable is overwritten).
- Not yet tested: deleting a print from Settings.

## Phase 12a: main camera (2026-12-19)
- Stock cameras (dtbo "Berlna", vendor sensor modules): main S5KHM2 108 MP (CCI0 master 1 at 0xac,
  3-trio C-PHY on CSIPHY2, MCLK2, reset GPIO 21), ultrawide S5K4H7 (CSIPHY1, 4-lane D-PHY),
  front OV32B40 (CSIPHY0), depth OV02B1B (CSIPHY3, 1 lane); rails from a WL2864C camera PMIC on
  QUP SE1 at 0x29 (enable GPIO 62) plus GPIO switches (main vdig GPIO 63, front vana GPIO 79).
- Kernel patches 0023-0025: CAMSS C-PHY lane settings for the SM7325's CSIPHY 1.2.1 (from Motorola's
  camera driver, tag MMI-S1RMS32.68-43-16-3), the main camera and its DW9800 focus motor.
  The sensor runs at 19.2 MHz MCLK with the existing s5khm2 driver (11T Pro settings).
- devices-12 / boot-13 (sha256 09c2560d...d466) on boot_b: the sensor answers (id 0x1ad2), braun streams
  4000x3000 at about 20 fps, upright (rotation 270), focus sweeps; the Camera app works (user).
- Not done: tuning, module EEPROM, flash LED; ultrawide, front and depth need new sensor drivers.
- Ultrawide (Phase 12b): new S5K4H7 driver (patch 0026, register settings from the stock module)
  and its DT (0027): CCI1 master 1 at 0x2d (stock fragment@86 targets cam_cci1), 4-lane D-PHY
  CSIPHY1, MCLK1 24 MHz. devices-14 / boot-15 (sha256 33e135ba...8a55): braun streams 3264x2448
  upright, GRBG colours right. Tail braun/ marks main and ultrawide (zoom 0.5).
- Lesson: CAMSS completes its graph only when every DT sensor probes; boot-14 put the ultrawide on
  CCI0 and hid the main camera too.
- Front (Phase 12c): new OV32B40 driver (patch 0028, 3264x2448 binned, stock module settings) and
  DT (0029): CCI0 master 0 at 0x10, CSIPHY0 4-lane, MCLK3 24 MHz, vana GPIO 79 switch.
  devices-15 / boot-16 (sha256 5358d450...5f14) on boot_b: all three cameras probe; the front
  streams 3264x2448 upright, mirrored as a front camera. Depth OV02B1B still has no driver.
- Fingerprint "sometimes no prompt" (2026-12-19): fprintd logged "Device disabled to prevent
  overheating": libfprint's simulated heat model (3 min hot / 9 min cold) tripped because the Egis
  worker keeps the device active while locked. uff now sets temp_hot_seconds = -1 (patch updated;
  libfprint rebuilt and installed on the phone).
- Camera independence: patch 0030 links each sensor to its CSIPHY and registers its nodes when it
  binds, so one sensor that fails to probe no longer hides the others. devices-16 / boot-17
  (sha256 adeef6f3...9d78) on boot_b: all three cameras stream, main focus present.
- Depth OV02B1B deferred: 8-bit paged registers (0xfd), 0x7a (8-bit), id 0x2b at 0x03, 1 lane,
  1600x1200; init/mode/stream lists decode from the module, but exposure and gain registers live
  in com.qti.sensor.mot_ov02b1b.so (not in the module), so a driver needs that library read first.
- Fingerprint parts survive updates (2026-12-19): stash in /usr/local/lib/berlna-fingerprint +
  pacman PostTransaction hook restoring libfprint and qseecom-secure-storage after their packages
  change (restore path tested on a scratch copy). User confirmed the heat-model fix.
- Depth OV02B1B (patches 0031-0032, braun ov02b1b.toml role auxiliary): driver derived from
  ov02a10. From the stock sensor library (static disassembly, not executed): exposure 0x0e/0x0f,
  gain 0x22 (real x16, 0x10-0xf8), frame length 0x14/0x15 = lines - 1220 (min 28), apply 0xfe=2;
  module: 67.2 MHz pixel clock, 1 lane at 336 MHz, 1792 x 1248, soft reset 0xfc, stream lists.
  DT: cci1_i2c0 @0x3d, CSIPHY3, MCLK0 24 MHz, reset GPIO 77, avdd LDO4, dovdd LDO7.
  devices-17 / boot-18 (sha256 0c25bd6c...a339) on boot_b: depth probes and streams real image
  (800x600 preview, mean 68 / stdev 38); main, ultrawide and front still stream.

## Phase 13: vibration, NFC, sensors, GPS (2026-12-19)
- Survey on boot-18: hapticd 0 actuators, steinerd up but every sensor "none", no NFC device,
  GPS absent (modem not started; deferred with SIM/modem).
- Vibration: stock AW8695 on i2c1 @0x5a (reset GPIO 46). Denial's aw8697 driver uses only
  registers the AW8695 shares (checked against Awinic's aw8695_reg.h); patch 0033 accepts id 0x95
  and reads the LRA tuning from DT (stock: f0 235.0 Hz, drv 0x6e/0x78, TD 0x6c, ZC 0xff1, brk 3).
- NFC: stock ST21NFC on i2c9 @0x08 (irq GPIO 41, reset GPIO 38): mainline st-nci I2C (patch 0034).
- devices-18 / boot-19 (sha256 60e9e53d...169f) built, superseded before flashing by boot-20.
- Sensors: tail phone.conf sensors=adsp + hexagonrpcd/socinfo (MTP; stock configs need hw_platform
  MTP/Surf/RCM/IDP and soc_id 475). boot-20 (devices-18 kernel, sha256 5a51832f...ae17) on boot_b:
  hapticd 1 actuator (aw8695 at 1-005a, three 400 ms pulses played without faults); nfc0
  registered; steinerd lists icm4x6xx accel/gyro, mmc5603x mag, stk3a5x proximity + light,
  icp101xx pressure and fused sensors; accel ~9.1 m/s2 on +y, pressure 1008 hPa, light ~8 lux.

## Production-readiness scan (boot-20, 2026-12-19)
- Healthy: no failed units, thermals 33-37 C, charging via battmgr, slot-success marks the slot,
  GPU (adreno) bound, Bluetooth powers on (off by default), Wi-Fi, 7% of rootfs used. Package
  updates cannot replace the kernel: modules come from the boot image tail, no hook writes boot.
- Gaps: no backlight device (stock PM7325B WLED at 0xfb00/0xfc00, OVP 23.5 V, 3 strings, 25 mA
  full scale; brightness fixed); sleep.conf AllowSuspend=no (never suspends; drain unmeasured);
  no flash LED (stock PM8350C flash at 0xee00); NFC "SE discovery failed" and NCI timeouts at
  dev up; modem/SIM/GPS pending; call audio untested; camera tuning, ultrawide DW9714, EEPROMs.
- Backlight + flash (patch 0035): PM7325B WLED5 (qcom-wled built in, stock limits) and PM8350C flash
  channels 1+2 ganged (1.5 A flash / 500 mA torch total, below stock). Panel not yet linked to the
  backlight, so a WLED failure cannot blank the display. devices-19 / boot-21 (sha256 947cf769...a36c)
  on boot_b: /sys/class/backlight/backlight 0-4095 follows writes (300, 4095), Denial registers it
  as its brightness provider; white:flash torch pulsed 2 s; no OVP or flash faults. User: the
  screen dimmed and brightened, and the Settings slider works.
- Patch 0036: the panel takes `backlight = <&backlight>`, so the DRM core switches the WLED off with
  the panel. devices-20 / boot-22 built, not yet flashed.
- Sleep: phonewave-system ships AllowSuspend=no until the kernel proves resume; the tail's
  systemd/sleep.conf.d/70-phone-sleep.conf turns it on. Needs a rtcwake suspend/resume test first.
- boot-22 (sha256 835eb0e5...58c9) on boot_b: panel takes the backlight, display and touch fine.
  No RTC device, so suspend tests wake on the power key. Two `echo mem` tests: both aborted in
  0.2 s, tee-fp -EBUSY (qseecom-secure-storage holds /dev/tee_fp open, so the Egis sensor is always
  powered and its data refused suspend); everything else froze and came back (Wi-Fi, sensors,
  haptics, ADSP/WPSS). A touch firmware load cancelled by display-off at 187 s recovered at 191 s.
- Patch 0037: Egis retained through suspend, interrupt a wakeup source. devices-21 / boot-23 built.
- boot-23 (sha256 808e6ec9...8e24) on boot_b: first real deep suspend (success=1; entry 16:59:10,
  exit 16:59:15, woken over USB); display, touch, Wi-Fi, 7 sensors, haptics, ADSP/WPSS fine after.
  st-nci wrote over i2c-9 while suspended (WARN in __i2c_transfer), NCI timeouts after resume.
- Patch 0038 disables the NFC node; tail systemd/sleep.conf.d/70-phone-sleep.conf AllowSuspend=yes.
  devices-22 / boot-24 (sha256 7a8871db...a0e5) on boot_b: AllowSuspend=yes from the tail, NFC off,
  no failed units or warnings; deniald idle_sleep=Suspend after DPMS (30 s), inhibitors in place.

## Camera tuning (2026-12-19)
- Stock Chromatix (vendor lib64/camera/com.qti.tuned.mot_berlna_<sensor>.bin): lens shading is
  three CCT sets (2000-3200, 3600-4400, 4800-10000 K) of four 17x13 float grids (R, Gr, Gb, B),
  each set after its [start, end] trigger; the ultrawide's file has more grids after the first 12.
  Colour matrices: five CCT-triggered 3x3 (2000-2400 ... 6300-10000 K) at ~0x1e8db4 in the main
  file. AWB reference points were not found by pattern search, so braun has no locus and keeps
  grey-world white balance (it applies matrices only with a locus).
- scripts/host/chromatix_lsc.py writes braun [[shading]]; tail braun/{s5khm2,s5k4h7,ov32b40}.toml
  carry it (also /etc/braun on the phone until the next boot image). braunctl: 3 shading maps
  each. Front corners rose from 0.56 to 0.72 of the centre on the same scene.
- White balance calibrated on the phone: scripts/host/braun_raw.py (runs on the phone, keeps a
  shot's raw + notes through braun's socket) and braun_raw_ratio.py (R/G, B/G of the middle,
  unclipped cells). Warm-white lamp on paper (2700 K) / laptop screen white (6500 K):
  main 0.9817/0.3587 and 0.5391/0.7231; ultrawide 0.8591/0.3946 and 0.4930/0.7791;
  front 0.9405/0.3284 and 0.5161/0.6795. Stock matrices (scripts/host/chromatix_ccm.py): main 5,
  front 4; none found in the ultrawide's file (neutral matrix). braunctl: main 2 locus/5 ccm/3
  shading, ultrawide 2/1/3, front 2/4/3; under the room lamp braun estimates ~3000 K.

## Diagnostics (boot-24, 2026-12-19, phone flat on a table, on charge)
- Wi-Fi 5 GHz ch44 80 MHz, -63 dBm, HE-MCS 3 x2 streams (tx 288 Mbit/s), power save off;
  router 7.5 ms avg, internet 20.6 ms avg, 0% loss; DNS 6 ms cached; download 187 Mbit/s,
  upload 69 Mbit/s (Cloudflare).
- Bluetooth 5.2 (BR/EDR + LE), powers on; a 15 s scan saw 5 devices (one at -64 dBm).
- Sensors: accel |g| 9.846 m/s2 (0.4% high), noise 0.007; gyro raw bias 0.017 rad/s, noise
  0.0005; mag raw 184 uT, hard-iron offset from mag_cal (-6.4, 10.3, -148.3) leaves ~37 uT (Earth
  25-65); pressure 1008.5 hPa, noise 0.006; gravity 9.80; light 166 lux (lamp); proximity far.
- Battery Full 100%, 4.459 V (max 4.48), 30 C, health Good, SoH 100%, 5178 mAh design = full.
  Thermal zones 30-37 C. CPU 4x 300-1804, 3x 691-2400, 1x 806-2400 MHz (cpufreq-hw LUT),
  schedutil; GPU devfreq 315-450 MHz; RAM 7.1 GiB + 3.5 GiB zram. UFS direct I/O: write
  447 MB/s, read 819 MB/s. Panel 1080x2460.
- GPU: OPPs were 315/450 MHz (lowest stock bin, fuse unread). Stock Android on this phone
  reported 550 MHz max (docs/hardware-audit.md), Qualcomm's SM7325 rating. Patch 0039 adds
  opp-550000000-0 at SVS_L1 (stock level 192); qfprom stays disabled. Built devices-23,
  boot-25 (sha256 a966c34b...4cf0) flashed 2026-12-19: devfreq lists 315/450/550, the GPU
  reached 550 MHz under the desktop at 39 C max, no GPU faults, no failed units.
- Flash LED dark (2026-12-19): torch enabled cleanly (MODULE_EN 0x80, CHAN_EN 0x03, ITARGET
  0x31 x2, no faults) but no light. BOB idled at 3.032 V; stock starts it at 3.296 V and the
  upstream flash driver votes none. Patch 0040 makes 3.296 V BOB's minimum. devices-24,
  boot-26 (sha256 127ef060...452f), not yet flashed.
- boot-26 (BOB 3.32 V) on the phone: torch still dark, but flash strobes (1 A, 12.5 mA IRES)
  light the LED. Only difference: torch's 5 mA IRES; stock torch uses 12.5 mA. Patch 0041 adds
  qcom,torch-ires-12p5ma to leds-qcom-flash and sets it on berlna. devices-25, boot-27
  (sha256 ea896c6e...3e45) flashed 2026-12-19: owner confirms the flashlight works.

## Userspace on boot-27 (2026-12-19), installed by hand: carry into the final image

Lock screen (`berlna_desktop`, a renamed copy of Denial 0.7.5's `denial_desktop` built with
`denial-plugin-manager`; source and steps in `denial/phonewave/shell/lock-shortcuts/`):
- **Shortcuts:**
  - Flashlight (bottom left) toggles while locked. deniald drops flashlight writes and app
    launches while locked, so the shell writes sysfs itself.
  - Camera (bottom right) opens after unlock.
- **Clock:** the battery line is hidden. Keep `lockScreen.showSystemStatus` on: it also hides the
  status bar.
- **PIN keys:** about 20% larger.
- Owner confirmed all of it works. Rebuild the copy whenever `denial` updates.

Owner settings (`~/.config/denial/settings.json`):
- weather manual, US / Bartow (FL)
- `localization.temperatureUnit` fahrenheit

Quick tiles, verified with the owner:

| Tile | Result |
|---|---|
| Flashlight, DND, airplane (Wi-Fi + Bluetooth off and on) | work |
| Rotation lock / auto-rotate | works |
| Screen recording | encodes after the x265 fix, but freezes (see below) |

Screen recording:
- **Encoder fix:** ffmpeg-denial 2:9.1-4 links `libx265.so.217`, while the system has x265 4.4
  (`.so.224`). x265 4.3 (GitHub Multicorewareinc/x265 tag 4.3, `X265_BUILD 217`, tarball sha256
  fb157f80...f7ac) was built on the phone, and only `/usr/local/lib/libx265.so.217` was installed,
  plus `/etc/ld.so.conf.d/berlna-x265-compat.conf`.
- **Quality wrapper:** `/usr/local/bin/ffmpeg` touches only screen-record's call: 4 threads,
  CRF 16.
- **OPEN: capture delivers only ~1.7 fps.** Test: a 60 fps mpv test pattern, about 8 s.
  - Original settings: 14 frames captured, 485 written.
  - Wrapper: 12 captured.
  - So the bottleneck is the screen-record/deniald capture path, not the encoder. Next session.

USB (`denial/phonewave/devices/berlna/rootfs-extras/usb/`):
- **USB link:** the ECM link, with SSH key-only and no passwords, is kept by owner choice. No
  getty runs on the ACM serial port.
- **Notification:** "Connected to a computer" while the UDC state is `configured`.
- **MTP:** uMTP-Responder sits beside the gadget. `/home/xphone` is visible to the computer only
  while the phone is unlocked (logind LockedHint). Verified from the laptop, locked and unlocked.

Apps and packages:
- **Apps:** `mpv` is the default for `video/*`, with a light profile in `rootfs-extras/mpv.conf`
  (`~/.config/mpv/`). `nautilus` is the default for `inode/directory`; the Android Files app
  cannot open Linux apps.
- **Build tools to remove before the final image:** `cmake` and `denial-plugin-manager`, along
  with gcc, meson, ninja, pkgconf and glib2-devel.

Kernel on the phone: boot-27 (devices-25). Its patches:
- 0039: GPU 550 MHz
- 0040: BOB 3.296 V
- 0041: torch 12.5 mA resolution

Boot-26 is the rollback.

## 2026-12-20 · Boot-27 overnight battery drain

- **Verified** on `7.3.7-devices25-berlna` with repository HEAD
  `2ee26cf7d2769bcc697b94953d383a9d96e423d3`. UPower and the compositor
  journal show battery operation from 21:57 to 15:23 and the display off
  from 22:24 to 15:21. The 15 complete screen-off hours from midnight
  to 15:00 used 10.46 Wh (697 mW average) and dropped from 89% to 38%
  according to battery-statsd.
- **Verified** with `journalctl -b _COMM=deniald`, `/sys/power/suspend_stats`
  and `/sys/power/mem_sleep`. The battery policy logged a 30-second display
  timeout and no suspend timeout. Deep sleep was selected, with zero
  successes and zero failures. The earlier boot-24 note conflated the
  selected sleep action with an enabled timer. The Denial SDK defaults
  idleSuspendEnabled to false. See [Denial main at bff99b7](https://github.com/denialwm/denial/blob/bff99b71668d78f6d4c0665a8b4d825640a3cf39/packages/denial_flutter_sdk/lib/src/settings/shell_settings.dart).
- **Verified** live settings change after a private backup. Set only
  `power.onBattery.idleSuspendEnabled=true` and
  `power.onBattery.idleSuspendTimeoutSeconds=120` in the desktop settings.
  Readback preserved other preferences. The compositor accepted the new
  revision and retained the 30-second display timer and disabled suspend
  timer on USB. To revert, remove those two overrides. No kernel or image
  change. No CI run.
- **Verified** unplugged test on the same boot via the compositor and
  kernel journals. Battery policy activated at 15:27:29, deep suspend
  began at 15:29:29 and resume completed at 15:33:05. Suspend stats
  showed one success and zero failures. BOOTTIME minus MONOTONIC was
  214.34 seconds. USB restored the plugged-in policy at 15:33:13 and SSH
  worked. The kernel logged USB and Wi-Fi warnings during the cycle.
- **Inaccessible** exact wake IRQ. A power button event coincided with
  resume. No RTC was present under `/sys/class/rtc`. Longer-term drain,
  scheduled wake and notification delivery during sleep remain unverified.

## 2026-12-20 · Boot-27 networking and host follow-up

- **Verified** on the same kernel and repository HEAD as above. The
  networkd wait unit timed out at 15:35:05, two minutes after the first
  wake. The earlier immediate check missed this. `networkctl` showed
  networkd manages only the optional USB gadget. NetworkManager manages
  WLAN. Disabled only systemd-networkd-wait-online and cleared that
  failure. `nm-online -s -q -t 5` passed. `systemctl show network-online.target
  -p Wants` now lists only NetworkManager-wait-online. Both network
  daemons stayed active. See the [image notes](../denial/phonewave/devices/berlna/rootfs-extras/power/README.md).
- **Verified** second battery timer at 15:43:21, deep suspend at 15:45:21
  and exit at 15:46:59 via the compositor and kernel journals. Two
  successes, zero failures. USB warnings recurred. SSH recovered and
  there were no failed units beyond the two-minute mark. The online
  target was already active, so a fresh activation still needs testing.
- **Verified** local gateway pings via wlan0. Eight samples per mode
  averaged 2.41/17.62/3.23 ms with power saving off/on/off. Tried a
  locked-on-battery service. Post-wake average latency exceeded 97 ms
  even with the flag off. Re-enabling it lost 2/7 packets. Disabled and
  removed the trial, restored off and reconnected the existing profile.
  Initial spikes subsided. Final 25 and 12 packets averaged 4.53 and
  2.93 ms with zero loss. **Inaccessible** definitive cause of the spikes,
  exact flag state during disconnection and overnight savings.
- **Verified on host** [kernel candidates](../kernel/perpetua/standby/README.md)
  against the boot-27 source. Built both ARM64 device trees, PM8xxx RTC,
  alarmtimer, ST NCI I2C and DW9714 objects with LLVM 23.1.3 after
  supplying the missing LLD from the local toolchain. Checked the
  compiled RTC IRQ against the private stock reference. The base
  candidate leaves NFC disabled and the lens absent. Only the RTC
  change was subsequently packaged, as recorded below.
- **Verified on host** [Denial 0.7.5 primary plane fix](../denial/phonewave/shell/scanout/README.md).
  Stock logs paired AB4H covers with unsupported XB4H framebuffer
  attempts. The new format/modifier test passed. The first full suite
  had 26 failures under socket restrictions. The same executable outside
  the sandbox passed 698 tests with one ignored. No hosted CI run.
- **Inaccessible** physical RTC wake, NFC transactions, lens control,
  image quality and patched ARM64 compositor behavior. No boot or flash.
  SIM, modem, modem-dependent GPS and call audio deferred per owner.

## 2026-12-20 · Boot-27 background notifications

- **Verified** against repository HEAD `2ee26cf7d2769bcc697b94953d383a9d96e423d3`
  with local changes. The user bus reported phonewave-pushd enabled and
  idle with zero registrations. The notification service accepted a
  local D-Bus Notify request. No external registration was created.
- **Verified** installed the [Wi-Fi wake hook](../denial/phonewave/devices/berlna/rootfs-extras/power/README.md).
  The driver accepted an exact connection pattern. Five host tests
  passed after fixing a tuple/list mismatch in a mock assertion.
  The first temporary SSH rule armed one pattern, but suspend lasted
  only from 15:57:04 to 15:57:05. The 15:57:35 notification therefore
  did not demonstrate wake. A second suspend without patterns lasted
  from 15:59:05 to 16:00:36. Removed the temporary SSH rule. A separate
  phone-initiated local test connection timed out before message delivery.
- **Verified** the RTC-only DTB differs from the DTB inside boot-27 only
  in the RTC status. The full schema check failed with the same 38
  findings on both DTBs, none specific to the RTC. The schema generator
  also reported a vendor-prefix parsing warning and duplicate panel ID.
  No hosted CI run.
- **Verified on host** built `7.3.7-berlna-rtc-test` (Perpetua
  `69978605247c576736d13e81a2416673aad03930` plus 0042 only, LLVM
  23.1.3, `devices/config berlna`, Image, modules and berlna DTB).
  No compiler warnings. `devices/check` confirmed the embedded DTB.
  Cross-device checks skipped absent DTBs and the separate schema
  comparison above remains a failure. All 958 module paths match
  boot-27. Retained its ramdisk, firmware, helper and userspace tail.
  The EROFS round trip, android-gki payload comparisons, unsigned AVB
  hash verification and six-entry SHA256SUMS check passed.
- **Host only, NO-GO for installation.** Private output under
  `p11-perpetua/rtc-only.nwteI04T/rtc-only-host.img`, 100663296 bytes,
  SHA-256 `29653c4156bb42f54349a247389a9626443e79cd0cc70d20590ccb2c92ad3579`.
  Known boot-27 template and fallback SHA-256
  `ea896c6e69da41ca331893cd5148a63a36bb9b9b31ab89c04a21db00ce5a3e45`.
  **Inaccessible** RTC probe, timed wake and app alarm delivery on
  hardware. No independent review, operation-specific readiness or
  owner authorization for a physical boot or write. No boot or flash.
- **Verified** for the installed rule, the laptop opened a pinned Wi-Fi
  SSH connection using source port 5228 to simulate an eligible flow.
  The laptop sent the test at 16:05:17. At 16:05:18 the phone reported
  five successful suspends, zero failures and a D-Bus notification ID.
  **Inaccessible** wake attribution and presentation pending USB return.
  This synthetic test did not exercise an actual external push provider.
- **Verified after USB return** the owner observed no visible wake.
  The kernel exited deep sleep at 16:05:03, 14 seconds before the
  16:05:17 probe. Both packet wake trials are inconclusive. The later
  16:07:03–16:11:14 sleep cycle brought totals to six successes and
  zero failures.
- **Verified screen wake fix** Denial used the default false value of
  `notifications.wakeScreen`. After a private backup set it true,
  preserving all other preferences. With USB attached and the session
  locked, a local D-Bus Notify request changed backlight bl_power from
  4 to 0 within 0.4 s. The compositor journal recorded display on at
  16:12:02 and logind still reported LockedHint=yes. This establishes
  display wake while running. Wake from deep suspend by an incoming
  notification remains unverified.
- **Verified** owner saw the local "Hello from Codex!" notification after
  the screen wake change. A later synthetic Wi-Fi test armed one pattern.
  Kernel timestamps show deep sleep from 16:15:37.569 to 16:15:42.222,
  followed by the laptop probe at 16:15:43.375 and phone response at
  16:15:43.414. Notify returned ID 16 and bl_power was 0 one second
  later. The owner confirmed the Wi-Fi test notification appeared.
  Seven successful suspends and zero failures. All three tests
  with a pattern resumed before the test packet. **Inaccessible** the
  early wake source and actual deep-sleep push delivery.

### Remaining checks

- **Inaccessible** unattended battery savings. Compare the next
  unplugged screen-off interval with the 697 mW baseline and check
  suspend duration alongside battery level.
- **Inaccessible** whether push traffic itself triggers resume.
  Compare idle connections with and without a wake pattern, record
  the actual wake source, then verify delivery with a registered app.
  Check for excessive wakes from HTTPS keepalives.
- **Inaccessible** scheduled alarms. Keep the RTC-only image offline
  pending the [recovery checklist](../docs/recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations)
  and independent review. The installed boot-27 image is unchanged.

### Pre-push verification

- **Verified** five tests passed with `python3 -I -B tests/test-berlna-push-wake.py`.
  A single combined patch check failed on the ultrawide config hunk,
  which needs 0042 applied first. Applying each diff separately in
  order with `git apply --whitespace=error` passed on clean copies of
  the affected files at Perpetua `69978605247c576736d13e81a2416673aad03930`.
  Git's outer whitespace check flags unified-diff context prefixes.
  The staged privacy scan and private device identifier check passed.
  Hosted CI status is reported separately for the pushed commit.
