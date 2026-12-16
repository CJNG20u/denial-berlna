# Tenth boot · PM7325B GPIO2 write ownership

**Decision.** No exception to the SPMI ownership check. Hold direct GPIO2
writes and graphics. No rebuild or device operation.

**Verified** in the private tenth-boot log dated 2026-12-16 05:12:25 UTC.
At 0.342749 s the GPIO2 signature matched 10/11/00/04/80. At 0.342774 s
spmi-0 rejected SID 3 address 0x8942 with "disallowed SPMI write".
At 0.342785 s the ADC hook reported unavailable rc=-1. Probe completed.
Both 34b attempts had status 01 and code 3197, below the ninth boot's
3349. Both post-charge readbacks reported 03/18/80/4b/02. The first
THERM row showed 59170. SHELL-READY, refgen enabled with two users,
card1 DSI-1 and msm-kmsdrmfb were present. No verified pull change.

## Source trace

**Verified** from GPIO r1 d79cffa, kernel f9bda21 and its saved INPUTS.
No project patch changes the SPMI core or PMIC arbiter. The earlier
private fifth-boot log identifies c440000.spmi on this Motorola Edge
(2021) as v5 (0x50020000). **Assumption** the same controller remains
in use. The tenth-boot filter omitted its version. Other implementations
emitting this message in the pinned source check the same ownership rule.

- [GPIO helper](../kernel/phase8/berlna-gpio2.h#L28) calls the standard
  SPMI write API. [Perpetua perpetua/v7.3 write path](https://github.com/denialwm/linux-perpetua/blob/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/drivers/spmi/spmi-pmic-arb.c#L540-L616)
  resolves the write channel before issuing any bus transaction.
- [pmic_arb_offset_v5 lines 1400–1427](https://github.com/denialwm/linux-perpetua/blob/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/drivers/spmi/spmi-pmic-arb.c#L1400-L1427)
  resolves peripheral ID 0x389. Observer reads use a separate path.
  The selected arbiter channel's write_ee differs from pmic_arb->ee,
  producing the exact error and -EPERM. A missing mapping would instead
  yield -ENODEV. No write command was submitted to the PMIC.
- [Mapping logic](https://github.com/denialwm/linux-perpetua/blob/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/drivers/spmi/spmi-pmic-arb.c#L1251-L1311)
  reads hardware ownership and prefers a mapping writable by this
  execution environment. IRQ ownership is separate. The saved display
  DTB and stock live ABL tree both specify qcom,ee = 0 and channel 0 at
  c440000 with the same controller register regions.
- [Motorola MMI-T1RM33.1-110-17-8-2](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/78c86034c0606de627dd3592d889543749703f4d/drivers/spmi/spmi-pmic-arb.c#L1066-L1094)
  uses the same write-owner comparison, diagnostic and errno. A direct
  pinctrl request using this mapping would face the same restriction.

**Inaccessible** numeric owner, selected arbiter channel ID, any separate
firmware policy and stock runtime pull state. The refusal establishes
the driver's hardware-derived ownership mismatch. It cannot establish
which remote service, if any, manages this pin or whether removing the
pull would correct the measurement.

**Proposed next step.** Seek existing authoritative ownership or firmware
interface evidence for peripheral 0x389. A mapping correction requires
evidence that a valid Linux-owned mapping exists and was missed. Otherwise
require a documented owner-mediated operation before pursuing a change.
Do not override the driver, reassign ownership or infer permission from
successful reads. No thermal clearance or further hardware authorization.
