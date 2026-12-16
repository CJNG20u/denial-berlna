# Eighth boot follow-up · Android thermal comparison

> **Closed.** The owner confirmed SID 3 pinctrl@8800. Bias remains inaccessible.
> Retain these steps as history. Stop Android discovery. See the
> [Linux candidate](../reports/phase-8-p8-1t-adc-candidate.md).

**Review draft only. NO-GO pending independent review and separate written
owner approval of each read-only observation.** No Android data was
collected by the agent. An owner sample is recorded below. Use the installed berlna Android build,
an already authorized shell and private host capture outside Git. No
privilege changes, app installation, USB configuration changes or charging
overrides. Stop on access denial. Never substitute a battery reading or
a virtual skin estimate for a missing direct sensor.

## What to compare

**Verified** from the private effective Motorola DT for 17-8-2 and
[the eighth-boot analysis](../reports/phase-8-eighth-boot.md).

| Android thermal type | P8-1T type | ADC7 channel |
|---|---|---|
| chg_therm | chg-skin-thermal | 0x34b |
| msm_therm | sdm-skin-thermal | 0x146 |
| quiet_therm | quiet-thermal | 0x144 |
| xo-therm-usr | xo-thermal | 0x044 |

The stock charger-therm-usr alias is disabled. Identify zones by type,
never by their numeric index. Verify exported names on the installed
build. The raw processed thermistor values scale by 1024 per °C in both
source trees. Retain the integers. Android battery temperature has its
own units. The PM7325 alarm default of 37000 cannot corroborate a skin
temperature.

## Proposed single sample

The following is for an existing Android shell after approval. Each block
takes one observation. Capture output on the host only. A missing field,
permission error, duplicate or disabled zone makes that comparison
inconclusive. If a class entry lacks mode, record that limitation.

```sh
cat /proc/uptime
for z in /sys/class/thermal/thermal_zone*; do
    t=$(cat "$z/type") || continue
    case "$t" in
        chg_therm|msm_therm|quiet_therm|xo-therm-usr)
            printf '%s %s mode=' "${z##*/}" "$t"
            cat "$z/mode" || echo unavailable
            printf 'raw='
            cat "$z/temp" || echo unavailable
            ;;
    esac
done
for p in /sys/class/power_supply/*; do
    for k in type online usb_type status capacity temp current_now voltage_now; do
        [ -e "$p/$k" ] || continue
        printf '%s/%s=' "${p##*/}" "$k"
        cat "$p/$k" || echo unavailable
    done
done
dumpsys battery | grep -E 'powered:|status:|level:|temperature:|voltage:'
cat /proc/uptime
```

## Comparison design

**Proposed** use a passive comparison at idle. Record ambient temperature,
case, prior cool-down, time since boot, battery level, display state and
brightness, workload, cable, host port and elapsed time since connection.
Match the eighth boot where known. Keep the same observation transport
across conditions. Use an already available independent shell for an
unplugged observation. A USB-only shell loses the control condition on
disconnect. Do not change settings to obtain it.

1. Establish a cool, stable unplugged baseline. Record all four channels
   and an independent local surface reference if available.
2. In a separately approved observation compare ordinary USB-connected
   idle with verified charging state, then a matched unplugged observation
   after recovery. If naturally available, include connected but noncharging
   idle to separate connection effects from charging. Never force charging.
3. For an approved series, sample at matched elapsed times (initial,
   10, 30 and 60 seconds), with fresh approval for any extension.
   Stop the series on discomfort, an alarm, rapid warming, invalid data
   or any direct channel outside 10240–40960. Do not seek the peak.
4. Compare chg_therm against its own baseline and its difference from
   quiet_therm. Check whether a repeatable rise tracks measured charging
   and subsides off power. Verify current units and sign for that supply.
   USB enumeration alone proves neither charging nor its rate. Battery
   current includes system load and cannot isolate connector dissipation.

**Inaccessible** until matched measurements exist. A reversible change
specific to charging would support a contribution. A high disconnected
baseline points to another heat source or sensor bias. A stock-only low
value warrants comparing electrical state, bias and sampling across boots.
Android policy differs from the diagnostic kernel, so even a positive
Android comparison cannot quantify Linux charging without matched Linux
power evidence. Keep physical KMS blocked while the discrepancy persists.

## Follow-up after the first Android sample

**Owner observation** at 100% and a reported 7 W gave chg_therm 36280.
The corresponding Linux observation was 59450. See the
[signal-path investigation](../reports/phase-8-charging-path.md).
These samples lack matched history. Treat the first Android result as a
reference. Do not infer charge current from the power label at full charge.

**Proposed paired observations** under the approval rules above. Use the
same pre-existing independent shell for A, B and A2. Keep Android running
throughout. Record each authorized sample with the preceding block and
its uptime. Where available record which supply reported current and
whether the battery was full, charging or discharging.

| Window | Conditions | Evidence |
|---|---|---|
| A | Cool unplugged idle | Initial, 10, 30, 60 s, four direct channels and battery state |
| B | Same host port and cable as Linux, ordinary USB power | Same offsets, USB online, actual current and status |
| A2 | Unplugged after return to the original idle conditions | Same offsets, check return toward A |

If the only existing access is wired ADB, a disconnected control is
inaccessible through it. Do not enable another transport. If B is full
with negligible battery current, it controls for connection only. A
naturally occurring charging window at a comparable battery level would
need a separate comparison. No deliberate battery drain or forced load.

Optional extra observation for **separate read-only review**, only if
the existing Android shell exposes this per-channel processed IIO file.
It samples the physical mux again, so record the time and compare with
the immediately adjacent thermal reading. No direct register access.

```sh
cat /proc/uptime
for f in /sys/bus/iio/devices/iio:device*/in_temp*pm7325b_chg_skin_therm_input; do
    [ -r "$f" ] || continue
    printf '%s ' "$f"
    cat "$f" || echo unavailable
done
cat /proc/uptime
```

No matching readable file means this cross-check is unavailable. The
stock temperature channel advertises processed data. Do not treat it
as raw ADC codes or substitute chg_temp. A close match checks naming
and timing, not independent sensor calibration. If only nominal charging
power or no unplugged control is available, USB causality remains open.

## Owner Fish commands for one observation at a time

**Pending approval.** From the repository in Fish, load the helper and
inspect existing transports. The helper contains no automatic calls.

```fish
source tools/berlna-thermal.fish
adb devices -l
adb mdns services
```

Use an already authorized wireless entry listed as `device` for berlna.
A discovery advertisement alone does not establish authorization. Enter
the exact first field from the device list, excluding USB transport IDs.

```fish
read -P 'Wireless ADB transport: ' target
```

After the corresponding approvals, take each sample separately in the
same Fish window. A is unplugged, B is ordinary USB power, A2 is unplugged
again after recovery. Repeat individual observations only as approved
at the offsets above. Each call makes a separate private host directory.
A STOP, denied read or unknown mode leaves clearance open. Do not
continue on heat or a failed check.

```fish
berlna_sample "$target" A
```

```fish
berlna_sample "$target" B
```

```fish
berlna_sample "$target" A2
```

For an approved plugged-only sample with no wireless session, select the
already authorized USB entry instead and take B only. No transport
reconfiguration. Keep identifiers and unfiltered output private.

**Separate optional observation** for stock PM7325B GPIO2.

```fish
berlna_gpio2 "$target"
```

The helper checks the platform device's OF path to PM7325B at SID 3,
pinctrl@8800, before reading its pinconf-groups. Motorola
pinctrl-spmi-gpio.c pmic_gpio_config_dbg_show reads enable, may read
input status, and formats cached pull and function. The output is a
driver snapshot. A dashed entry can mean disabled or an unsuccessful
read. A missing report, unavailable controller or access denial is
inconclusive. Stop there without mounting debugfs or changing access.

### A/B/A2 completed

**Verified** the [three captures and decision](../reports/phase-8-charging-path.md#owner-aba2-captures--2026-12-16-utc)
showed only a small Android charging change. No repeat series requested.
The first GPIO helper could not verify the controller. The updated version
uses a direct OF symlink or driver-bound uevent identity. If a separate
read-only retry receives independent review and owner approval, reload
the helper in Fish before invoking it with the existing authorized target.

```fish
source tools/berlna-thermal.fish
berlna_gpio2 "$target"
```

No verified identity means no pin conclusion. An inaccessible report
after successful identification is a permissions or availability limit.
Do not change privileges or debugfs state.
