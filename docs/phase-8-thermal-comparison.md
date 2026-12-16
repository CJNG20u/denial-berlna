# Eighth boot follow-up · Android thermal comparison

**Review draft only. NO-GO pending independent review and separate written
owner approval of each read-only observation.** No Android data was
collected in this follow-up. Use the installed berlna Android build,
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
