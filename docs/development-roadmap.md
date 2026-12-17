# Development roadmap

## Verified through Phase 5H

- **1–3** · [Board research](hardware-audit.md), [stage-1 build](../reports/build-report.md)
  and [RAM-only chainloader](../bootloader/README.md). The FIT supplies Linux with
  its own DTB. The old direct-boot limitation no longer blocks this route.
- **4–5C** · [Host safety work and CI history](../reports/phase-4-progress.md).
  [Recovery readiness](recovery-readiness.md) remains **NO-GO**. The exact
  installed stock boot image and a verified emergency recovery path are missing.
- **5D–5G** · Three early stops, [U-Boot allocation fix](../reports/phase-5g-progress.md),
  then a fourth attempt that reached kernel handoff and reset.
- **5H** · [Firmware protections and console diagnostics](../reports/phase-5h-progress.md)
  followed by the [first interactive native Linux session](../reports/phase-5h-physical-boot.md).
  Keep this exact private image and its manifest as the reference.

## Phase 6 · Host checks and proposed order

**Verified** — [6A results](../reports/phase-6a-progress.md) and
[resource inventory](phase-6a-inventory.md). [6B mock tests](../reports/phase-6b-progress.md)
and ARM64 adapter compile passed. [6C panel tests](../reports/phase-6c-progress.md)
verified packet replay, PPS agreement and a single-encoder route on host.
[6D](../reports/phase-6d-progress.md) built a scratch-only MSM display
candidate and simulated the handoff. [6E](../reports/phase-6e-progress.md)
adapted the Perpetua Novatek driver for NT36675 and built it for ARM64.
Hardware access remains NO-GO.

[Implementation plan, evidence and exit tests](phase-6-plan.md). Steps
6F onward are proposals. The next recommended work is independent review
of the 6D and 6E candidates, then 6F host-only inventory. This roadmap grants no build or
device approval.

| Step | Depends on | Exit criterion |
|---|---|---|
| 6A · Host baseline | 5H | Resource inventory, negative tests, placement and storage gates |
| 6B · PM7325B | 6A | Host model passed. Physical sequencing and WLED behavior unverified |
| 6C · LCD | 6A + 6B RAM model | Host feasibility passed. Sustained DSC rate and panel cold start remain open |
| 6D · DRM/KMS | 6B + 6C | Host candidate and simulated handoff passed. ABL stream fit, SMMU attach, cold-start PHY timing and sustained DSC remain open |
| 6E · Novatek | 6A, then stable panel power | Host driver, DT and decoder passed. Live report format, trim id and first download remain open |
| 6F · Adreno | 6A and verified firmware | GPUCC/SMMU probe, render node and hardware GLES readback |
| 6G · Wayland | 6D, then 6E + 6F | Software composition first, then accelerated input and explicit sync |
| 6H · Userspace | 6G | Denial Mobile session, then isolated Droidloom app |

**Review gate for every milestone.** Record evidence, failures and exact
artifact hashes. Use the current phase-specific approval gate, not the
historical Phase 4/5 [first-boot checklist](first-boot-checklist.md). For
Phase 9 RAM-only diagnostics, follow [recovery readiness §9](recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-23)
and the exact operation plan: independent review, approval-scoped read-only
preflight, and written approval for the exact target/artifact/operation.
For persistent installation or destructive operations, first satisfy the
full recovery checklist in `recovery-plan.md`, then obtain independent review
and explicit owner approval for each exact write. A successful RAM-only trial
does not satisfy that recovery gate.
Internal storage stays disabled. Later work on battery management, networking,
audio, suspend and upstream submissions requires separate plans.
