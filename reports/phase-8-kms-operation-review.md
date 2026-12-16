# P8-1T revision 2 · Independent operation review packet

**Decision pending. Physical NO-GO.** Prepared by Codex for an independent
reviewer and the owner. The earlier signature covers packaging. No new
authority follows from the eighth boot. This packet excludes a boot
command, device mutations, retries, touch, GPU work and RAM-root launch.

## Evidence and unresolved thermal question

**Verified** on 1ec1882 with the [eighth-boot tests](phase-8-eighth-boot.md).
The archived image SHA-256 is
`37cd371172d26d02232bfb1fe2f8fe501179adefeff867d852b629d506d6a11a`.
The preserved manifest still matches all ten entries. No kernel or image
rebuild. The [original review](phase-8-p8-1t-r2-independent-review.md)
documents the thermal failure path and packaging scope.

The [Motorola 17-8-2 release](https://github.com/MotorolaMobilityLLC/kernel-msm/tree/78c86034c0606de627dd3592d889543749703f4d)
(tag MMI-T1RM33.1-110-17-8-2) and
[Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
both select ratiometric timer calibration in drivers/iio/adc/qcom-spmi-adc5.c.
The effective Motorola VADC and Linux PMK8350 use qcom,spmi-adc7.
Motorola's separate software-calibrated compatible is absent. The ADC7
settle tables select index 2 for 200 µs. Both use SID 3 GPIO2 and the
100 kΩ pull-up for charging skin. The matched conversion maps a lower
divider ratio to a lower NTC resistance and higher indicated temperature.
At peak the implied resistance is about 23.86 kΩ. This explains the
reported number, without determining whether the physical cause is a
hot component or an electrically biased reading. The 1024 scale correction
applies to the peer channels too and cannot remove the large difference.

**Inaccessible** from the capture are charging current, a matched
unplugged comparison and actual local temperature. ACM was configured,
but the first sample was already 58431 at 0.86 s. Prior heating is
possible. No evidence attributes the offset to USB. Review the
[read-only comparison](../docs/phase-8-thermal-comparison.md) separately.
All 101 recorded charging samples fail admission.

**Follow-up** The [Android result and register replay](phase-8-charging-path.md)
confirm a shared channel. The unmatched 7 W observation cannot establish
USB causality. The physical hold remains in force.

## Required decisions before execution

- Reconcile all twelve items of [recovery plan §7](../docs/recovery-plan.md)
  with [recovery readiness](../docs/recovery-readiness.md). Record the
  independent technical and human reviews, exact 17-8-2 stock boot and
  restore set, descriptor and carveout checks, bootloader compatibility,
  rollback state, official service coverage and a verified fallback if
  ABL or transport fails. The 17-12 package advances rollback 34 to 37.
  The older other slot is excluded. Record owner data coverage.
- Verify the forced return path, timing, cable, host tools, battery above
  60%, fresh authorized baseline, slot, lock and verified boot state.
  Resolve thermal discrepancy and confirm healthy modes, stable readings
  and adequate margin. No automatic progression from a successful sample.
- Reviewer records name, date, exact image digest, evidence, remaining
  risks and GO or NO-GO for each operation. Owner approval must name
  each operation and target separately, including the baseline, RAM-only
  trial, interactive test, return and post-check. No existing approval
  carries over. Do not proceed with any open item.

## Proposed ACM interaction after all gates

**Review only.** These are stage-1 shell commands for a separately
authorized session. They do not start a boot. Keep an external clock,
private ACM recording and a camera on the panel. Confirm the console
is stable, refgen enabled with two users, DSI bound with no pending
display dependency and native fb0. Stop if topology differs.

```sh
cat /sys/kernel/debug/devices_deferred
ls /sys/bus/platform/drivers/qcom-refgen-regulator/
ls /sys/bus/platform/drivers/msm_dsi/
cat /proc/fb
ls -l /dev/dri /sys/class/drm
cat /sys/class/drm/card1-DSI-1/status
for r in /sys/class/regulator/regulator.*; do
    [ "$(cat "$r/name")" = refgen ] || continue
    cat "$r/state" "$r/num_users"
done
```

Define the check below in the same interactive shell. It rejects missing,
duplicate, disabled, unexpected, malformed or out-of-range zones.

```sh
check_berlna_zones() (
    seen=" "
    count=0
    for z in /sys/class/thermal/thermal_zone*; do
        name=$(cat "$z/type") || exit 1
        [ "$(cat "$z/mode")" = enabled ] || exit 1
        value=$(cat "$z/temp") || exit 1
        printf '%s %s\n' "$name" "$value"
        case "$seen" in *" $name "*) exit 1 ;; esac
        case "$name" in
            pm7325-thermal) [ "$value" = 37000 ] || exit 1 ;;
            xo-thermal|quiet-thermal|sdm-skin-thermal|chg-skin-thermal)
                case "$value" in [1-9][0-9][0-9][0-9][0-9]) ;; *) exit 1 ;; esac
                [ "$value" -ge 10240 ] && [ "$value" -le 40960 ] || exit 1 ;;
            *) exit 1 ;;
        esac
        seen="$seen$name "
        count=$((count+1))
    done
    [ "$count" -eq 5 ]
)
check_berlna_zones && echo 'sample passed'
```

Only after explicit review of those results and the live trend, the
proposed single bounded operation is

```sh
(
    [ -c /dev/dri/card1 ] || exit 1
    [ "$(cat /sys/class/drm/card1-DSI-1/status)" = connected ] || exit 1
    check_berlna_zones || exit 1
    /usr/bin/berlna-kms-test --card /dev/dri/card1 --seconds 20 --frames 300
    rc=$?
    echo "KMS exit=$rc"
    check_berlna_zones || exit 1
    exit "$rc"
)
```

**Acceptance** requires msm-kms, connected DSI, kept 1080×2460, eight
bars, moving band, 300 completed flips, KMS-DONE, exit 0, visible text
console restored, healthy post-check and working shell. Inspect the
private kernel watch for faults. Reject static frames or success markers
without visible motion. No permissive override or second attempt.

**Abort** on heat, a board reading at least 45000, a changed alarm, a
missing or failed sensor, display corruption, loss of ACM, KMS failure
or no terminal result by 45 s. Use only the previously reviewed and
authorized return plan. The 35 s process alarm cannot clear a kernel
hang. The stage-1 watcher can sample ten seconds apart after its first
minute. The RAM-root guard below is absent during this test. Preserve
evidence and require the separately authorized post-return comparison.

## Subsequent graphical root

**Proposed** after physical KMS success, use the reviewed Phase 7
transfer with the updated display-only overlay and software renderer.
Repack the root and verify its manifest and trust path. Reject the old
root with the 70000 guard. Review root transfer bootargs, new FIT pins,
USB networking, PID 1 handoff and console access separately. No GPU,
touch or storage changes are needed for this display milestone.
