# P8-1T-GPIO r1 · Independent review packet

**Pending independent review. Physical boot and graphics NO-GO.**
Scope is one isolated kernel change on top of P8-1T-ADC r1 at
`8d48b350747a59c9271ba29a66f1fa2714f9dbf5`, plus stricter admission.
The [ninth boot](phase-8-ninth-boot.md) established an enabled MV
digital input with a nominal 10 µA sink and two initial codes of 3349.
**Hypothesis** removing this load allows the existing ADC pull-up to
measure the NTC correctly. A cool exterior cannot rule out local heating.

## Verified source and write boundary

Kernel commit `f9bda214cd7995fcfe8c534e66a4c99043913555`, run
`20261216T045835Z-f9bda214cd79-thermal-gpio`. Only the explicit combination
`PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_GPIO2=1` selects this
path in tests/check-phase8.sh. Review 0003-berlna-gpio2.patch and
berlna-gpio2.h against the unchanged 0002 ADC hook.
[Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
drivers/iio/adc/qcom-spmi-adc5.c parses the channel table and acquires
IRQ resources before the hook. IIO registration follows it. Consequently
normal Linux thermal consumers see the resulting configuration from the
first conversion. No additional ADC conversions or sample substitutions.

1. Require motorola,berlna, PMK8350 parent, ADC7 at 0x3100 and successful
   inherited ADC register snapshot. Match the actual parent on SID 0.
   Use the same SPMI controller, fixed SID 3, base 0x8800 plus one
   0x100 stride for GPIO2. Require exactly one parsed SID 3 channel 0x4b.
   PM7325B identity relies on this pinned board mapping and the stock
   controller identification. The GPIO type identifies the peripheral
   class, not a unique silicon part number.
2. Require 0x8904–05 = 10/11, 0x8940 = 00, 0x8942 = 04 and 0x8946 = 80
   in hex. Reject even a pre-existing 05 or unexpected upper bits. Re-read
   the full pull byte immediately before the update. Only then write
   `(value & ~0x07) | 0x05` once to SID 3 address 0x8942. Of the observed
   bits only bit zero changes. See the [Motorola MMI-T1RM33.1-110-17-8-2
   driver](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/78c86034c0606de627dd3592d889543749703f4d/drivers/pinctrl/qcom/pinctrl-spmi-gpio.c#L70-L75).
3. Require full pull readback 05 and unchanged type, subtype, mode and
   enable. Only then emit the verified marker. A mismatch or failed
   transaction terminates the correction. No fallback write, retry loop,
   forced ownership, GPIO binding, mode change or charger policy change.
   IIO registration continues so a failed correction cannot remove
   monitoring. Absent, conflicting or failed verification blocks KMS.

**Review risks.** Perpetua drivers/spmi/spmi.c and spmi-pmic-arb.c
serialize individual transactions. Read/check/write is not atomic with
respect to other firmware. AP write permission, remote ownership,
sustained pull state and reset behavior remain **inaccessible** on the
host. A failed write or readback can leave state uncertain. No rollback
write is attempted. Review persistence across warm return and the
approved recovery path before authorizing this change to a live PMIC.
If ownership or safe return is unresolved, stop.

## Verified host checks

- `tests/check-phase8-gpio.sh` passed 36 probe cases against the
  actual patched header with fake SPMI and 9 saved-log cases. Includes
  wrong identities, channel mismatch and duplicate, all 12 transaction
  failure positions, stale pull byte, corrupt readback and success.
  An initial test-only logging macro did not accept messages without
  formatting parameters. Corrected before the passing run.
- `tests/check-phase8-adc.sh --gpio2` passed two identical repacks,
  archive comparison, ARM64 renderer self-test and BusyBox guest
  admission with fixture sensors and a mock renderer. Ten additional
  refusals cover absent/duplicate/bad verification, wrong initial
  signature, 3349, out-of-range endpoints, status fault and an error
  marker. Both valid endpoints reached confirmation. Prior history,
  live and runtime abort checks remain. Comparison with display-adc-r1
  showed 398 common entries unchanged, including renderer, USB init,
  watch and emergency recorder. Only the manual launcher differs.
- Three invalid variant selections were refused. The old ADC package
  manifest verified, including the prior boot image
  `d90107a042fec325e5f5a07cb1eca0e30c48d2304e399d9b1f2f35e3dc51319f`.

## Physical acceptance remains open

From a separately authorized saved log, run the host-only comparison

```sh
python3 -I scripts/host/phase8-gpio-result.py SAVED_LOG
```

The ninth-boot control gave 3349 twice, zero delta and 3780 codes
below the estimated interval. It correctly failed verification (exit 1).
**Inaccessible** until a new capture is available whether both codes
rise toward 7129–7304 under comparable conditions. This reference is
inferred from Android temperatures, not directly measured stock codes.
Require matching before and verified records, both 34b status 01,
unchanged configuration including mux 4b, plausible readings and a
responsive temperature trend against peer channels. Investigate a
stuck reading, overshoot, inconsistent change or any signs of real heat.
A favorable code comparison alone cannot clear graphics.

The launcher additionally requires both initial codes in 5511–11088.
These conservative inward-rounded endpoints use 16384 R / (100000 + R)
for the stock 40 °C and 10 °C resistances of 50681 and 209390 Ω.
Existing limits remain in native units. Preserve five enabled zones,
alarm 37000, board entry 10240–40960, abort at 45000, critical 60000
and emergency delay 5000 ms. Preserve all [ADC operation rules](phase-8-p8-1t-adc-candidate.md#separate-operation-decisions)
including independent thermal clearance, separate owner permission for
one manual card1 run, 20 s / 300 flips, external 45 s limit, visible
console return and ACM checks. The trusted root shell interlock cannot
authenticate the owner. No direct renderer invocation.

Reconcile [recovery plan §7](../docs/recovery-plan.md) with
[readiness](../docs/recovery-readiness.md), including exact-build
restoration, device-specific data, trusted fallback, current baseline
and safe return. Require independent host review, owner signature,
packaging verification and independent operation review before fresh
written owner authorization naming the exact final image and PMIC
update. Prior approvals do not transfer. No signing, packaging, CI or
phone operations performed for this candidate.

## Frozen host inputs for the reviewer

**Verified** one ARM64 build passed in 401 s with 14 display suppliers.
Run manifest SHA-256
`cfb012c2aedc2571c698fb1d4d276875733965d094ccc6c6c4f1b6e0564c8227`
passed. The existing dpu_crtc.c:768 dangling-else warning persists.
The ninth-boot config, generated panel command digest and selected display
DTB matched exactly. The preserved DTB avoids a new DT mutation campaign.
The 100 kΩ mux, calibration, display, DSI, refgen and thermal configuration
remain unchanged. No new GLINK, USB, GPU, touch, storage or slot behavior.

[Input and derived pins](../kernel/phase8/p8-1t-gpio.inputs) plus
newline-stripped p8-1.cmdline SHA-256
`2e578f2cbb356eb859e967da96137636408d7bcbfd5276bd8606ab53af217f10`
match the external unsigned `p8-1t-gpio-review-DRAFT` with SHA-256
`002e9999a92ab0d99d243e6c3cd38abbb2802394ec86f42d47c4eebe06594c00`.
The first derivation refused incomplete pins as expected. Final validation
passed seven file hashes, FIT contents, disabled nodes, guarded ABL
placement and three derived hashes. ADC and GPIO variants rejected
each other's kernel. No v3 boot image exists for this variant.

Host-only rechecks without a kernel rebuild

```sh
tests/check-phase8-gpio.sh
tests/check-phase8-adc.sh --gpio2
P8_VARIANT=p8-1t-gpio scripts/host/phase8-package.sh validate 20261216T045835Z-f9bda214cd79-thermal-gpio
```
