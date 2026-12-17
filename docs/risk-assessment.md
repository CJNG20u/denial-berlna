# Risk Assessment, Open Questions & Blockers

## Phase 9 · Current storage and recovery gate

**Verified** — [boot #17](../reports/phase-8-boot17.md) established
hardware rendering and short-session thermals. Physical discovery later
reached UFS on boots #19–22. Boot #19 aborted on an unrecognized storage
event; #20 refused with `P9-REFUSED`; #21 validated both GPT headers on the
first enumerated disk and refused before reading either entry array. Boot
#22 read and CRC/mirror-validated both entry arrays on the first enumerated
LUN, then refused at entry index 3. No full inventory or userdata offset was
produced; the exact failing entry predicate is unknown. Boot #22 returned to
Android with slot A and vbmeta matching the private baseline; no Linux thermal
sample was captured before the immediate refusal return. See
[#19](../reports/phase-9-boot19.md), [#20](../reports/phase-9-boot20.md),
[#21](../reports/phase-9-boot21.md), and [#22](../reports/phase-9-boot22.md).

**Inaccessible** — raw per-entry GPT contents, physical-LUN/write-target
mapping, UFS/controller side effects, device-specific backup and full
restoration, writable rescue, and independent cold boot. Boot #23's marker
reports userdata offset `15,989,735,424` bytes and a reference-matched
capacity, but the raw entry arrays were not captured and the inventory is
rejected for operation acceptance. These gaps block permanent installation
and write-target inference. Linux disk letters do not identify physical
userdata. Peripheral completeness is outside the installation gate.

**Scope distinction** — Phase 9 permits a bounded RAM-only trial under the
separate, exact operation gate in the
[boot #23 record](../reports/phase-9-boot23-operation.md). The owner has
conditionally approved the r6 wrapper, and Kimi's plan review is recorded in
[`phase-9-boot23-readiness-review.md`](../reports/phase-9-boot23-readiness-review.md).
Boot #23 ran once; its inspector emitted an inventory marker, but host-monitor
startup failed and offline replay rejected acceptance after unexpected
post-marker UFS events. The owner recovered Android with the Power key.
Full-recovery gaps remain; see the [boot #23 result](../reports/phase-9-boot23.md).
The following historical assessments describe evidence available at earlier trials.

## Phase 8 · Eighth boot thermal gate

**Verified** native console takeover on card1. Charging skin reached
59584 against a 60000 critical trip. **Inaccessible** whether local heat,
USB charging or electrical bias explains it. See the [comparison](phase-8-thermal-comparison.md)
and [pending operation review](../reports/phase-8-kms-operation-review.md).
Physical KMS remains NO-GO pending thermal and recovery clearance.

## Historical gate after Phase 5H

**Verified** — the [diagnostic chainload](../reports/phase-5h-physical-boot.md)
reached Linux despite the earlier B1/B2 concerns. [Recovery](recovery-readiness.md)
and all further device access remain NO-GO.

**Inaccessible** — safe PM7325B takeover, DSC throughput, touch firmware
selection, signed berlna ZAP, sustained thermal behavior and userspace fit.
**Assumption** — missing GPUCC explains the late Adreno SMMU timeout.
See [Phase 6](phase-6-plan.md) for the evidence needed to close each risk.

**Verified in [6A](phase-6a-inventory.md)** — stock WLED register ranges
differ from the node suffix. LCDB enables are shared and DSI uses the USB
PHY supply L10C. GPU OPP selection references a disabled eFuse provider.
**Inaccessible** — safe handoff and shutdown order, dedicated touch power
wiring, authenticated firmware and a safe speed-bin strategy. Keep these
consumers off pending review.

**Verified in [6B](../reports/phase-6b-progress.md)** — simulated faults
and regulator ownership tests passed. **Inaccessible** — physical readiness
timing, actual PMIC state and fault recovery, kernel runtime and safe handoff.
A host test cannot authorize real power transitions.

**Verified in [6C](../reports/phase-6c-progress.md)** — both DSC serializers
agree and an even pingpong can use the single SC7280 encoder for two soft
slices in the model. **Inaccessible** — sustained encoder throughput,
rounded PHY rates, panel acceptance of the derived 60 Hz cold start,
touch power retention and safe framebuffer handoff. Keep native scanout off.

**Verified in [6D](../reports/phase-6d-progress.md)** — unpatched SC7280
MSM resets MDSS at probe under simpledrm; the candidate defers it. The
splash needs an identity SMMU map. The DSI PHY needs its own fixed L10C
reference. Restart-path PHY timing differs from stock, with a shorter
T_LPX. **Inaccessible** — ABL's stream parameters, takeover fit, SMMU
behaviour at attach, DSC sustained rate and underrun margin.

**Verified in [6E](../reports/phase-6e-progress.md)** — after a takeover P
reuses ABL's PHY bytes at the same bit rate, so the short T_LPX (53 ns,
50 ns minimum) applies only to a cold start. The berlna touch firmware
reports 12-bit packed coordinates with a checksum, unlike P's tablet
format. The unpatched P firmware parser overreads on a crafted header.
**Inaccessible** — the live report, trim id, TLMM 105 level and the
first download's effect on the display.

## Historical research blockers

| # | Blocker | Resolution path |
|---|---|---|
| B1 | DTB/board-id selection by Moto ABL for a mainline DTB (header v3, DTB in `vendor_boot`) | Study the Edge 30 mainline port's boot packaging (pmaports `device-motorola-dubai`, Val Packett's notes). Ask upstream |
| B2 | `fastboot boot` behaviour with header v3 | **Observed for the exact wrapper family used in boots #18–22.** See the Phase 9 reports; this does not establish support for arbitrary v3 images or authorize another operation. |
| B3 | No verified stock firmware package / backup of current images | Recovery checklist |
| B4 | Host lacks `lld`, `bc` (`dtc`, `aarch64-linux-gnu-gcc` optional) | Owner approves `pacman -S` |
| B5 | Production `qcom,board-id` and full reserved-memory map | Downstream DTS at tag `MMI-T1RM33.1-110-17-8-2`; root read of `/proc/device-tree` would confirm (needs approval) |

## Open questions

1. Exact Awinic amplifier part (aw88261? aw88399? other) behind `aw882xx_smartpa@34`.
2. Panel init sequence and timings for 144/120/90/60 Hz modes (from `berlin-sde-display-common.dtsi`).
3. Whether `qcom-wled` WLED5 code works with PM7325B, and whether LCDB needs a new driver or can be modelled as fixed regulators.
4. Novatek SPI touch: port the downstream driver or extend `novatek-nvt-ts` with an SPI transport? It's a 0-flash part, so firmware is loaded from the host.
5. Is `/proc/config.gz` exposure stable? (It is world-readable on this build.)
6. Does the berlna DT share board files with `berlin` (Edge 20)? The downstream display includes `berlin-sde-display.dtsi`. A shared DTSI could serve both.
7. Whether Denial's `userdata.img` contains per-device assumptions.
8. Wireless-charging receiver chip identity (not found in modules).

## Assumptions in use

- SM7325 (non-AE) works with the mainline `sm7325.dtsi` that was written for SM7325-AE. **A**
- Firmware is OEM-signed. The Moto signing key may or may not be shared between berlna and dubai. Either way, use berlna's own firmware. **A**
- The device is a spare. Loss of Android data is acceptable, but loss of `persist`/modem calibration isn't.

## Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Hard brick from bootloader-chain modification | Low if rules followed | Severe | AGENTS.md forbids it; never flash xbl/abl/tz |
| Loss of IMEI/calibration | Low | Severe | Never touch persist/modemst/fsg; back up when root is approved |
| Peripheral damage from wrong regulator voltages | Medium during bring-up | High | Copy exact downstream constraints; keep `regulator-always-on` minimal; staged enablement |
| Privacy leak in repo | Medium | Medium | `.gitignore`, privacy grep, review of staged diff |
| Upstream churn (kodiak rename, Perpetua rebases) | High | Low | Pin SHAs, rebase regularly |
| Agent over-reach (agent self-approves an operation) | Medium | Severe | Approval only from the human owner, per operation |

## Phase 3.6 independent review

**Verified by source inspection.** The ABL FDT and initrd checks, late LMB reservation,
FIT extraction capacities, privileged diagnostic shell, and firmware-verifier exit
status have open findings in the [independent audit](../reports/phase-3.6-independent-audit.md).
**Inaccessible in the host audit.** ABL acceptance, the real handoff memory map, USB
behavior, active-slot stock recovery coverage and rollback enforcement remain unresolved.
Recovery remains **NO-GO**.
