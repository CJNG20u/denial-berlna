# P8-1T r2 · Charging skin signal path

**Decision at 2b2a6c1 plus host tests. Physical NO-GO.** The observed
difference is in the indicated divider ratio. No demonstrated channel,
calibration or register programming defect warrants a kernel change.
Keep the [signed eighth-boot image](phase-8-eighth-boot.md), trip settings,
display, USB and return plan unchanged.

## Observations

**Verified from the owner-supplied Android observation and private eighth
boot log.** Android reported full battery, good health, 7 W charging,
battery 26000 and PM7325 / PM7325B readings 35330 / 34695. No synchronized
current, elapsed time, ambient conditions or unplugged control accompanied
the sample. The table compares it with the Linux record at uptime 173.67 s.
The PM7325 alarm-only fallback under Linux is unsuitable as a thermometer.

| Android sensor | Stock | Linux | Linux minus Android, °C |
|---|---:|---:|---:|
| xo-therm-usr | 31973 | 31996 | +0.02 |
| quiet_therm | 27446 | 29327 | +1.84 |
| msm_therm | 36823 | 33107 | −3.63 |
| chg_therm | 36280 | 59450 | +22.63 |

**Verified arithmetic** using the previously established ADC7 units.
23170 / 1024 = 22.627 °C. The two charging values are 35.43 and
58.06 °C. Inverting just those points gives compatible ADC codes 6270
and 3169 out of 16384, or 38.27% and 19.34% of full scale. With the
nominal 100 kΩ divider these imply 61993 and 23980 Ω. These are
inferences from processed values, not captured register readings.
The first Linux sample was already 58431 at 0.86 s. The peak of 59584
left 416 units to critical. No Linux sample met the 40960 entry ceiling.

## Evidence and reproducible host check

**Verified** with `python3 -I -B tests/check-phase8-charging.py`. The test
uses the private captured ABL FDT, reconstructed effective DTB and
hash-checked archived eighth-boot payload. It compiles the two drivers'
direct configuration routines and the ADC-TM selection portions into
memory-only harnesses. No conversion-table sweep. Sources are
[Motorola tag MMI-T1RM33.1-110-17-8-2](https://github.com/MotorolaMobilityLLC/kernel-msm/tree/78c86034c0606de627dd3592d889543749703f4d)
and [Perpetua branch perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8).
The r2 timeout patch changes adc7_do_conversion after configuration.

- Motorola chg_therm references the PMK8350 ADC-TM7 phandle and virtual
  channel 0x34b. The TM driver matches both SID and low channel byte
  in drivers/thermal/qcom/adc-tm.c. It assigns monitor slots by DT
  child order. Charging is slot **4** in the captured tree and **2** in
  the reconstructed tree. It is the seventh IIO list entry in both.
  The order discrepancy means a reconstructed slot number is unreliable
  for diagnosing live IRQs. The Android observation has no concurrent DT dump.
- Linux chg-skin-thermal selects slot **3** of PMK8350 ADC-TM5 gen2.
  That child's io-channels resolves to the same VADC and 0x34b. The
  PM8350B binding macro encodes the same SID 3, GPIO2 selector 0x4b
  as Motorola's PM7325B binding. The separate pm7325b_chg_temp at
  0x310 and disabled charger-therm-usr alias must not be substituted.
- Both thermal sysfs readers call thermal_zone_get_temp. Motorola
  adc-tm-common.c adc_tm_get_temp_vadc and Linux qcom-spmi-adc-tm5.c
  adc_tm5_get_temp both request processed IIO samples. Both ADC7
  translators match the full SID and channel. On threshold interrupts
  stock adc-tm7.c uses held monitor codes, while Linux requests a zone
  update and another ADC conversion. Linux also polls every second
  and the watch reads sysfs. These change request timing and load.
  A different slot alone cannot redirect a normal direct read.

### Register programming

**Verified** against both drivers/iio/adc/qcom-spmi-adc5.c files and
the two monitor drivers. Values below describe intended writes at PMK8350
base 0x3100 or 0x3400 plus offset. They are not PMIC readbacks.

| Offset | Direct ADC7 | ADC-TM7 / gen2 |
|---|---|---|
| 0x40 | low nibble 3 | SID 3 |
| 0x41 | untouched | slot in bits 7:5, one-second interval in 3:2 |
| 0x42 | 0x18 under mask 0x7c | 0x18 under mask 0x3c |
| 0x43 | low three bits zero, upper bits preserved | 0x80 |
| 0x44 | 0x4b | 0x4b |
| 0x45 | low nibble 2 | 0x02 |
| 0x47 | request 0x80 | separate monitor handshake |

The direct path selects timer calibration, ratiometric method 1,
decimation index 2 (1360), one sample, settle index 2 (200 µs).
The stock compatible is qcom,spmi-adc7, excluding the separate
software calibration path. GPIO2 selectors for no pull, 30 kΩ,
100 kΩ and 400 kΩ are 0x0b, 0x2b, 0x4b and 0x6b. The full channel
byte is overwritten on every request. Inheriting a stale selector
cannot by itself explain a sustained difference after successful writes.

**Test limits.** The harness supplies the source-checked parser defaults
and models each register initially filled with the same byte from 0 to
255. All 768 cases passed. This exercises every initial value of each
independently masked field. It does not model analog loading, external
writers, timing, SPMI arbitration, calibration contents or all combinations
of different prior bytes. Direct 0x43 bit 7 and monitor 0x42 bit 6
survive read-modify-write. No evidence establishes different values there.

### GPIO2, inherited state and charger policy

**Verified** in Motorola drivers/pinctrl/qcom/pinctrl-spmi-gpio.c.
The SID 3 controller starts at 0x8800 with one-based pins spaced by
0x100. GPIO2 mode, digital pull and enable are at 0x8940, 0x8942 and
0x8946. These are distinct from the ADC mux pull-up. The driver reads
existing mode and pull in pmic_gpio_populate. Neither stock tree has
pin states below this controller or a matching GPIO consumer property
in the scan. Both 5H U-Boot control and Linux payload trees omit a
PMIC@3 GPIO controller. There is no evidence of an explicit GPIO2 bias
assignment by these trees. This cannot exclude earlier firmware or
remote PMIC writes.

**Assumption for diagnosis only.** If the thermistor stayed at 61993 Ω,
the Linux ratio would require about 39.1 kΩ additional parallel loading,
or an effective pull-up near 259 kΩ with no shunt. None of the three
discrete ADC pull-up choices is 259 kΩ. For an ideal constant current
sink the equivalent current is (1 − 3169/6270) × Vref / 100000.
At an illustrative 1.8 V that is 8.90 µA. The stock GPIO driver's
diagnostic decoder lists a 10 µA pull-down (pull field 4) and no pull
(5). Similar magnitude motivates checking bias. It does not establish
the pin mode, actual excitation, pull tolerance or equal temperature.
Do not compensate the readings or program a pull based on this model.

**Verified** Motorola adc_tm7_init and Linux adc_tm5_gen2_init check
monitor capacity without a full slot wipe. Motorola adc_tm7_shutdown
is called from adc_tm_remove. The platform driver has no shutdown
callback there. An earlier slot 4 could in principle overlap later
monitoring **if** retained through reset. The ABL FDT contains topology,
not the slot-enable state. No evidence of such retention exists.

**Verified** stock DT has mmi,charger, mmi,qti-glink-charger and
qcom,battery-charger. Motorola drivers/power/supply/qti_battery_charger.c
registers a PMIC GLINK client. The no-conn-therm flag sets the USB
supply's no_thermal property. It does not select chg_therm. Offline
`nm -u` on the private mmi_charger.ko and qti_glink_charger.ko showed
power supply interfaces and, for the latter, GLINK registration and
writes. Neither imported direct GPIO, pinctrl, IIO, SPMI or regmap
interfaces in that scan. Linux has no corresponding charger client
nodes in this payload. Remote initialization, charging policy and
dissipation can therefore differ. A missing import cannot rule out
indirect effects. The reported Android 7 W and 100% charge give no
measurement of actual Linux charge current.

## Discriminating evidence

**Inaccessible** from the saved artifacts are the live GPIO and monitor
state and a temperature reference. Prioritize the [paired Android observations](../docs/phase-8-thermal-comparison.md).
An already available, authorized pin state report identifying the exact
PMIC and pin would be valuable. No raw PMIC access, unbinding, forced
charging or thermal writes are proposed. If matched readings remain
separated, seek an independently reviewed early diagnostic comparing
direct channel values before and after monitor setup, with protection
active throughout and comparable power data. A cause must predict both
the magnitude and channel specificity before a change is justified.

**Decision.** No proven programming defect. No new build or hardware
operation. The [KMS packet](phase-8-kms-operation-review.md) remains
pending thermal clearance, recovery and independent operation approval.

## Owner collection and charger follow-up

**Verified from source** the [Motorola pinctrl implementation](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/78c86034c0606de627dd3592d889543749703f4d/drivers/pinctrl/qcom/pinctrl-spmi-gpio.c)
names the controller after its platform device and displays one-based GPIO
numbers through pinconf-groups. Its bias description is cached. See
[Fish collection instructions](../docs/phase-8-thermal-comparison.md#owner-fish-commands-for-one-observation-at-a-time).
Availability under stock Android shell permissions is **Inaccessible**.

**Verified reference only** in [LineageOS lineage-24.0 qti_glink_charger.c](https://github.com/LineageOS/android_kernel_motorola_sm7325/blob/78ec2cb07da62f0828ee33b28d98ed8a7d40d43c/drivers/power/qti_glink_charger/qti_glink_charger.c).
Setup runs when ADSP GLINK comes up. The charger configuration path
sends target charge current, float voltage, suspend and disable policy
to the remote service. This is a plausible way to change local power
loss. The stock module imports support the communication path, without
establishing identical policy or any specific Linux fallback. Remote
firmware may continue autonomous control. No charging current or heat
can be inferred solely from absence of the Linux client.

**Decision** neither a GPIO write nor a charger port is justified yet.
A stock pin snapshot alone cannot demonstrate a Linux mismatch. Require
matched thermal and power evidence, then a reviewed Linux-side comparison
if needed, before choosing a fix. No change to the KMS candidate.

## Owner A/B/A2 captures · 2026-12-16 UTC

**Verified** from three private Android captures. All four reported
thermistors were enabled. Start uptimes were 1867.21, 1946.62 and
1999.10 s. These are individual observations separated by 79.41 and
52.48 s. Connection times and thermal equilibrium are unknown.

| Reading | A unplugged | B connected | A2 unplugged |
|---|---:|---:|---:|
| chg_therm | 30529 | 31356 | 30388 |
| xo-therm-usr | 30070 | 30702 | 29976 |
| quiet_therm | 26306 | 26390 | 26253 |
| msm_therm | 30366 | 30905 | 30235 |
| chg_therm °C | 29.81 | 30.62 | 29.68 |
| USB online | 0 | 1, CDP | 0 |
| Battery current, mA | −308.842 | +335.698 | −364.079 |
| Battery temperature, °C | 25.0 | 25.0 | 25.0 |

B USB input was 669 mA × 4.881 V = 3.265 W. The battery channel
reported 335.698 mA × 4.478825 V = 1.504 W. These sequential samples
cannot partition the difference into device load and charger losses.
The Android framework classified B as AC powered, while the USB supply
reported CDP online. The battery changed from discharging to charging
and back. Use the measured supply values rather than the earlier 7 W
label. USB temp −400 throughout is unsuitable as a local reference.

**Interpretation.** Charging skin rose 0.81 °C from A and fell 0.95 °C
to A2. XO rose 0.62 °C and MSM 0.53 °C. Relative to XO the charging
channel changed by only 0.19 °C from A to B. Linux was already 26.44 °C
above B at the first sample and 27.57 °C above B at the archived peak
59584. Its rise from first sample to peak was 1.13 °C. Most of the gap
therefore existed before the observed Linux warm-up. This stock charging
condition did not reproduce it. Linux input power, pre-boot heat, and
a local hot spot beneath the case remain **Inaccessible**. The old
39.1 kΩ example used an earlier, warmer stock observation. It is not
a measured shunt or a calibration correction.

### Engineering decision

1. **Resolve visibility first.** The original helper silently skipped
   canonicalization failures. An unavailable result cannot distinguish
   permissions from missing hardware. The revised Fish helper reads the
   OF symlink without resolving its target and can match the bound
   qcom-spmi-gpio device's uevent OF_FULLNAME and OF_COMPATIBLE fields.
   Motorola drivers/base/core.c and drivers/of/device.c supply those
   fields. It restricts the pin report to the PM7325B path. Even a valid
   bias report is a cached stock observation. No privilege escalation.
2. **Do not add a controller merely to match the stock node.** The
   stock driver's pmic_gpio_populate reads existing pin state. There
   is no demonstrated GPIO2 bias assignment to reproduce. The pinned
   Perpetua pinctrl match table lacks qcom,pm7325b-gpio. Aliasing a
   different PMIC or changing pin state would confound the investigation.
3. **Separate thermal and electrical evidence.** For a future separately
   reviewed observation, use a passive USB power meter compatible with
   the data link and an independent surface-temperature trace at a
   repeatable location near the charging circuitry, plus a nearby control.
   Establish the meter and surface baseline on Android first. If and only
   if recovery and operation gates later close, align a continuous trace
   across the pre-boot interval, handoff and first Linux sample with ACM
   time. No KMS workload, extra dwell or unplugging the recovery console.
   The existing stop rules apply immediately. A sharp indicated jump at
   handoff without a power or temperature trend favors electrical state.
   Elevated power preceding a physical hot spot supports genuine heating.
   A cool exterior alone cannot exclude internal heat or thermal lag.
4. **Only if external evidence is insufficient**, independently review
   a minimal read-only observation of SID 3 GPIO2 mode, pull and enable
   at first acquisition, paired with its direct sample and corresponding
   stock evidence. Confirm safe access, ownership and read semantics first.
   Do not bind a new pin controller, write registers or delay protection.
   If the physical trace indicates excess input power, investigate remote
   charger state and policy before considering GLINK support. The
   existing image has no client telemetry capable of answering this.
   No diagnostic kernel or charger change is justified now.

**Host checks** Fish and embedded shell syntax passed. Seven isolated
filesystem cases checked hidden metadata, wrong SID, wrong compatible,
unavailable debugfs, metadata-only identity, a readable symlink with an
inaccessible target, and another controller. No physical query or ADC
simulation was run. Keep physical rendering NO-GO.
