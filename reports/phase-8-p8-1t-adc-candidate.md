# P8-1T-ADC r1 · Early charging thermistor evidence

**Host checks PASS. Independent candidate review pending. Physical boot
and KMS NO-GO.** The owner identified the Android controller as PM7325B
SID 3 pinctrl@8800. Pin configuration remains inaccessible. Android
discovery is closed. The [charging investigation](phase-8-charging-path.md)
and [eighth boot](phase-8-eighth-boot.md) motivate measurement only.

## Verified source and scope

Kernel input commit `9242142f62428c4382e2f603ea40cb1388bb1319` on
[Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8).
Review `kernel/phase8/0002-berlna-adc-diag.patch` and
`berlna-adc-diag.h` against drivers/iio/adc/qcom-spmi-adc5.c,
drivers/spmi/spmi.c and drivers/pinctrl/qcom/pinctrl-spmi-gpio.c.

- The built-in ADC7 probe snapshots before IIO registration, after IRQ
  setup. Machine, PMK8350 parent, ADC7 and base 0x3100 qualify the hook.
  Inherited SID and digital parameters are read at 0x3140 and 0x3142–45.
  This is a probe-time observation. Earlier firmware and other clients
  may already have changed state.
- Require the same SPMI parent on SID 0. Allocate an unregistered handle
  on its controller for SID 3. GPIO2 starts at 0x8900. Read type/subtype
  0x8904–05, then only for type 0x10 and listed subtypes read mode 0x8940,
  digital pull 0x8942 and enable 0x8946. Stop on error or unknown type.
  No controller binding, scan, GPIO writes, retry or user register API.
  A read may be denied or perturb timing. Unknown subtypes including
  0x12–15 are intentionally left uninterpreted.
- Under the existing lock, log the first two normal attempts per channel
  044, 144, 146 and 34b with status and raw result or errno. Read back
  configuration after successful 34b conversions. No extra kernel
  conversion, change to error handling, charger service or trip change.
  The launcher reads the normal thermal interfaces for safety.
- Inspect timestamped `BERLNA-ADC` lines in the existing private kernel
  watch alongside THERM, power-off and ACM records. For 34b verify SID
  low nibble 3, DIG_PARAM & 0x7c = 0x18 (ratiometric timer calibration
  and decimation), AVG & 7 = 0, mux 0x4b and settle low nibble 2.
  This records calibration selection only. Actual trim coefficients,
  physical resistance, bias voltage and charger power remain inaccessible.

**Interpretation for review.** A differing configuration or active
digital pull warrants a targeted electrical review. Correct fields with
a low raw divider ratio still permit bias or real heating. Compare first
and subsequent codes against peer channels and elapsed time. Independent
localized temperature and input-power evidence would help discriminate
those causes. No GPIO or GLINK fix is justified yet. Treat heat as real.

## Verified host evidence

Run `20261216T042925Z-9242142f6242-thermal-adc` with
`PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 tests/check-phase8.sh` passed in
396 s. Manifest SHA-256
`1c4211ba50ef29910da2642c8c76d70a59d4c35b8e976da4ffd2d4cbd38633fb`
verified. The prior dpu_crtc.c:768 dangling-else warning persists.
17 display, 23 touch and two sets of 25 thermal mutations rejected.
14 display suppliers passed for each tree. Resolved config and four
DTBs matched revision 2 byte for byte. Only display-thermal is selected.
Refgen, DSI PHY, panel, USB, ADC timeout fix, thermal cooling and 5000 ms
emergency power-off delay remain. GPU, UFS, eFuse and touch SPI remain
disabled. Diagnostic selection without thermal exited 1.

`tests/check-phase8-adc.sh` passed after correcting a source check
that initially counted a comment as a function call. Two deterministic
repacks matched the saved display-adc-r1 archive. Entry comparison
preserved r4 including init, watch and emergency recorder. The original
renderer moved intact behind the launcher. ARM64 virt ran its selftest
and rejected non-ACM use. A fixture copy with mock display, tty, sensors
and renderer exercised the real watch filter, cancellation, future
timestamp, missing watch and temperature, 40961, ERR, disabled zone,
hot history, bad calibration, disconnected DSI, runtime 45000 abort,
success with exact arguments and repeat refusal. No physical flips tested.

[Exact pins](../kernel/phase8/p8-1t-adc.inputs) cover seven files and
three derived outputs. Command line SHA-256 without trailing newline
`2e578f2cbb356eb859e967da96137636408d7bcbfd5276bd8606ab53af217f10`.
Initial derivation refused incomplete pins. Final validation passed twice
including FIT hashes, storage isolation and guarded ABL placement.
Revision 2 still validates. Both cross-variant substitutions failed.
The preserved eighth-boot manifest passed. Host-only recheck from repo root

```sh
tests/check-phase8-adc.sh
P8_VARIANT=p8-1t-adc scripts/host/phase8-package.sh validate 20261216T042925Z-9242142f6242-thermal-adc
```

The external `p8-1t-adc-review-DRAFT` has 11 digests and pending status.
No signature or boot image. Independent review must verify exact inputs,
SPMI address and lifetime, error paths, admission and existing runtime
relocation guard before any signature. CI was not run.

## Separate operation decisions

**NO-GO.** Close [recovery](../docs/recovery-readiness.md) including
the exact restore set, device-specific backups and trusted fallback.
Require independent operation review, approved return plan and fresh
written owner authorization tied to the exact packaged image. A diagnostic
boot decision cannot authorize graphics. No automatic graphical start.

Retain [KMS review](phase-8-kms-operation-review.md) admission, trend,
abort, acceptance and return requirements. Its old argument list applies
only to r2. For this variant the proposed manual entry is
`/usr/bin/berlna-kms-test` without arguments on ttyGS0, only after thermal
clearance and separate written authorization. One attempt including
cancellation. The KMS-ONCE prompt expires after 30 s. It is a procedural
interlock on a trusted root shell. It cannot authenticate the owner or
prevent direct root execution. Do not bypass it.

Require complete ADC evidence, two or more safe THERM records with the
latest within 15 s, five enabled live zones, alarm 37000, thermistors
10240–40960, refgen enabled with two users, native framebuffer and
connected card1 DSI before and after confirmation. Eighth-boot readings
would refuse. Fixed 20 s / 300 flips. Poll about once per second and
terminate on thermal failure or board value >=45000. Require healthy
post-check, visible bars, motion, console restoration and ACM. Abort on
heat, corruption, ACM loss or missing terminal result by 45 s using only
the approved return plan. USB readiness is a marker, no proof of link
liveness. Userspace cannot bound a kernel hang. Denial Mobile via Phase 7
remains a separate review after physical KMS success.
