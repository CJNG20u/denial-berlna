# Risk Assessment, Open Questions & Blockers

## Phase 9 · Current storage gate

**Verified** — [boot #17](../reports/phase-8-boot17.md) established
hardware rendering and short-session thermals. The [discovery
experiment](../reports/phase-9-ufs.md) is limited to host tests.

**Inaccessible** — UFS probe behavior with management writes refused,
live GPT boundaries, device-specific backup and restoration, rescue with a
damaged system volume, signed release selection and independent cold boot.
These block permanent installation. Peripheral completeness is outside
the installation gate. The following historical assessments describe the
evidence available at each earlier trial.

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
| B2 | `fastboot boot` behaviour with header v3 (does a RAM-booted `boot.img` pair with the flashed stock `vendor_boot` DTB?) | Same research. Then a single approved test with a **stock** image |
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
