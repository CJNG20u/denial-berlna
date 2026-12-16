# Ninth boot · PM7325B GPIO2 loading

**Verified** from the private ninthboot capture dated 2026-12-16 04:48:30 UTC
and instrumentation at 9242142 in the 8d48b35 candidate. At 0.342578 s
SID 3 GPIO2 read type 10, subtype 11, mode 00, pull 04, enable 80
(hex). The exact [Motorola MMI-T1RM33.1-110-17-8-2 GPIO driver](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/78c86034c0606de627dd3592d889543749703f4d/drivers/pinctrl/qcom/pinctrl-spmi-gpio.c)
defines the fields at lines 31–102, decodes MV mode and pull at 821–893
and names the biases and checks enable at 635–653.

| Field | Stock interpretation |
|---|---|
| 10 / 11 | GPIO, medium voltage |
| 0x8940 & 3 = 0 | Digital input, output off |
| 0x8942 & 7 = 4 | Nominal 10 µA pull-down. Code 5 disables bias |
| 0x8946 bit 7 = 1 | Peripheral enabled |

**Verified** at 0.499539 and 0.789244 s both 34b reads completed with
status 01 and code 3349. Probe ADC state 03/18/80/44/01 became
03/18/80/4b/02 following both reads (SID/digital/average/mux/settle).
The expected 100 kΩ ADC pull-up can coexist with a separate GPIO sink.
The earlier mux 44 was no longer selected at readback. GPIO was sampled
once before conversions. The capture cannot identify who set it.

All 72 THERM rows through 183.36 s exceeded 40960. Range 57655–58400,
first 57674 at 0.79 s. At 60 s refgen remained enabled with two users,
card1 DSI-1 and Writeback-1 present and fb0 msm-kmsdrmfb. Separate
arm-smmu 3da0000 probe error -110 at 11.26 s. No display changes.

## Quantitative check

**Assumption** of comparable sensor temperature to the existing
[stock A/B/A2 observations](phase-8-charging-path.md), nominal 100 kΩ
excitation resistor, illustrative 1.8 V and constant sink current.
Use the [stock NTC points at lines 410–412](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/78c86034c0606de627dd3592d889543749703f4d/drivers/iio/adc/qcom-vadc-common.c#L410-L412).
Linear interpolation gives 77.03–80.44 kΩ, equivalent unloaded code
C0 = 16384 R / (100000 + R) of 7129–7304. These are estimates from
stock temperatures. The measured Linux code gives 25.69 kΩ apparent.

Kirchhoff's current law gives C = C0 (1 − I × 100000 / Vexc).
Solving for I at C = 3349 yields 9.54–9.75 µA. Conversely, a nominal
10 µA sink predicts 3168–3246 under those assumptions. This is close
in direction and magnitude without an exact match. The discrepancy
was present before framebuffer takeover at 0.55 s. A cool exterior is
consistent with loading but cannot exclude internal heat.

**Inaccessible** actual excitation, sink current during sampling,
stock live bias and local temperature. The driver describes the field.
It does not prove analog loading under every mux state.

## Proposed correction for separate review

**Recommendation** for a distinct candidate only. At the existing
pre-IIO hook require the exact board, controller, SID, type, subtype,
mode, pull and enable signature. Change only GPIO2 DIG_PULL_CTL bits
2:0 from 4 to 5 with a masked update preserving other bits. Verify
readback and unchanged mode and enable. Review ownership and safe
return to firmware before implementing. No blind writes, broad pinctrl
setup, mode switch, charger policy, conversion offsets or trip changes.
Retain original thermal monitoring and refuse graphics on any failure.

Compare the same first two 34b readings and subsequent trend with peers.
A substantial rise towards the stock-equivalent range at comparable
temperature supports loading. Verify the channel remains responsive and
protection works before clearance. Persistent low codes, a stuck value,
unexpected configuration or missing evidence require stopping and
reassessment. No physical or graphics authorization. No build or CI.
