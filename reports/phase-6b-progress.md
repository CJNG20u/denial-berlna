# Phase 6B · PM7325B LCD power and backlight model

**Verified on host** against the Phase 6A base
`eb665ec3d229c6f5d4e23c747ea63bcd322461c7`. The C state machine runs on a
RAM register bank. The Linux regulator and backlight adapter compiled into
an isolated ARM64 relocatable object. Neither was linked into the diagnostic
kernel. There is no physical bus backend, device binding to SPMI, IRQ
registration, real supply handle or bootable DT change. No device access,
new boot, storage enablement or image rebuild was performed.

**Recommendation** — GO for 6C host-only panel timing, DSC packetization
and encoder feasibility work. NO-GO for physical transitions or native
takeover. [Recovery](../docs/recovery-readiness.md) remains NO-GO. Follow
the [independent review gate](../docs/first-boot-checklist.md) before any
device access. This implementation report grants no approval.

## Verified implementation

Use the [source revisions](../docs/phase-6-plan.md#verified-source-map)
and [6A electrical inventory](../docs/phase-6a-inventory.md) for S (effective
stock DT), M (Motorola), L (LineageOS) and P (Perpetua). Rechecked S with
the 6A verifier. The board values below are constraints from those sources.
They are not measurements on the running device.

- [Shared C implementation](../kernel/phase6b/pm7325b.c) and
  [fixture interface](../kernel/phase6b/pm7325b.h). Probe samples before
  publishing any state. It refuses missing power, ambiguous hardware enable,
  inconsistent enable/ready status, unsupported symmetry, fault indications
  and unreviewed selectors. Inherited bias has a permanent hold. Inherited
  illumination is read-only, including on blank requests. An inconsistent
  or unknown snapshot fails without a corrective write.
- [Linux adapter](../kernel/phase6b/linux.c). Two voltage regulators use
  devm_regulator_register, per-output regulator_ops and a shared mutex.
  Each reports a logical vote or inherited hold. Reporting the shared
  enable bit as both logical votes could suppress the second consumer's
  enable callback. The core aggregates consumers within a regulator.
  The model counts both outputs and reserves the panel's votes. Only the
  last local release can stop a locally started pair. Cleanup cannot drop
  another owner's reference. Only the validated fixed voltage is exposed.
  There is no live voltage setter.
- The backlight uses devm_backlight_device_register, backlight_ops and
  backlight_get_brightness. Only the synthetic platform device
  `berlna-pm6-mock` with explicit RAM platform data can request simulated
  scanout. There is no OF driver match for either PMIC compatible. Linux
  API use is compile-checked against P `include/linux/regulator/driver.h`,
  `regulator/of_regulator.h` and `backlight.h`. Host tests exercise the
  shared logic. Linux probe, locking and devres lifetime are untested at runtime.
- [LCDB](../kernel/phase6b/bindings/regulator/qcom,pm7325b-lcdb.yaml)
  references P regulator.yaml. [WLED](../kernel/phase6b/bindings/leds/backlight/qcom,pm7325b-wled.yaml)
  follows the WLED5 property vocabulary. These local profiles constrain
  the [standalone fixture](../kernel/phase6b/fixture.dts) to disabled nodes.
  Their maintainer addresses are placeholders for review. Integrating a
  production PMIC parent and upstreaming the schemas remain separate work.

| Input | Accepted model | Evidence |
|---|---|---|
| LCDB 0xfd00 | Boost 4.7–6.4 V, at least 150 mV over the larger magnitude. Each panel bias magnitude 5.6–6.0 V, within hardware range 4.4–6.0 V. Delay fields both encode 8 ms. | S panel supply table and PM7325B children, M `drivers/regulator/qpnp-lcdb-regulator.c` lines 1312–1427, 1530–1565, 2017–2025, 2443–2456, 2560–2578 |
| LCDB enable | Shared bit, bounded ten readiness samples, short circuit overrides ready, no automatic retry | M same file lines 1025–1102, 1599–1627 and 1678–1705. Ten samples are a simulation budget, with no invented polling delay. |
| WLED | Control 0xfb00 and sink 0xfc00 from reg in that order. Reject 0xd800 derived from the misleading node name. Strings 0–2, 25,000 µA each, boost 1,050 mA, OVP 23,500 mV. | S merged overrides, L `berlna-sde-display.dtsi`, M `drivers/video/backlight/qcom-spmi-wled.c` register definitions, WLED5 tables and per-string setup |
| WLED normal brightness | Off or 26–4095, 12-bit modulator A only. Upward crossings of 490 and 2047 insert 5 and 6 ms respectively. No automatic 2048 default write. | S selected panel, M `wled5_set_brightness` and `wled_set_brightness_step` |
| L10C | Exactly 880,000 µV. Read-only model input. No regulator writes or DSI vote. | Both preserved DTBs pin the USB HS PHY PLL supply. The test checks its sole supply consumer and the 6A voltage constraints. |

**Assumptions modeled for testing.** The synthetic cold fixture uses the
lower panel bound plus minimum boost headroom. No claim is made about
actual inherited values. The model validates preconfigured selectors and
protection thresholds. It never programs the boost, bias voltage, OVP,
current, calibration or delay registers. The register write allowlist is
limited to the simulated module enables, brightness pair and sync.

Cold prepare models VDDIO 1.8 V, 20 ms post-on, paired votes, 20 ms after
IBB, reset high/low/high for 10/2/10 ms and 80 ms sleep-out. Internal LCDB
8 ms settings are checked independently. The mock clock tracks only explicit
panel and WLED waits. Backlight increases require simulated scanout.
Shutdown blanks owned light, models display-off and sleep-in waits of
16/70 ms, then releases IBB, LAB and owned VDDIO. Inherited bias skips
reset and sleep commands. No actual DCS or GPIO operation exists.

**Verified fault policy in RAM.** Probe failure publishes nothing. A failed
first enable or panel initialization unwinds local acquisitions. A failed
disable retains the upstream supply and latches a fault. Failed blanking
or sleep prevents bias release. Overcurrent, OVP, short circuit, pre-alarm
and read errors prevent relighting. The simulated monitor blanks locally
owned light and leaves shared or inherited rails held. No interrupt handler
or thermal response on a phone has been demonstrated.

## Verification and failures

From the repository root, `tests/check-phase6b.sh --model-only` runs the
sanitized C tests with a host compiler. `tests/check-phase6b.sh` additionally
requires the private 5H snapshot, 5H-configured prepared Kbuild tree,
pinned Perpetua sources, LLVM tools and dt-schema environment used in 6A.
It builds only scratch objects and a standalone fixture DTB.

| Host test | Result |
|---|---|
| Eight [C groups](../tests/phase6b.c) under ASan and UBSan | PASS including inherited-on, counter balance, all probe/prepare read positions, ramp write failures, timeouts, fault containment, rollback, drift and L10C |
| Kbuild W=1 with warnings as errors | PASS ARM64 object. Both managed Linux APIs referenced, no direct PMIC or supply programming symbols found |
| dt-schema 2026.12 | Both binding documents and positive fixture clean, 22 invalid mutations rejected. Both archived trees clean using the prepared upstream schema |
| [6A reproduction suite](phase-6a-progress.md#reproduce-without-rebuilding) | 101 Python tests passed, storage and initramfs gates passed, eight DT mutation rejections, placement GUARDED |
| Generic QEMU with preserved inputs | All eight initramfs markers, chainload including fault cases and 20/20 framebuffer checks passed |
| [5H snapshot](phase-5h-physical-boot.md) | Pinned manifest and all 32,196 regular files verified before and after host work. Image SHA-256 remains `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` |

Initial Kbuild failed on const qualification, then lacked ld.lld on the
default path. Fixed the initialization-data handling and used the project
tool prefix. Corrected WLED schema cell shape and brightness type.
The dt-validate CLI suppressed a missing IBB child on a disabled node.
Calling the schema validator directly now tests required properties too.
LeakSanitizer could not run under sandbox tracing. Disabled only leak
detection for the allocation-free C harness. A shell variable error before
QEMU startup was corrected and both suites rerun. The push requests CI
skip to keep the automatic diagnostic packaging workflow idle.

**Inaccessible and blocking physical use.** Actual PMIC handoff, soft-start
and debounce timing, VREG_OK semantics under load, symmetry, current margin,
fault IRQ handling, short-circuit recovery, panel and touch ownership,
WLED routing, calibration and CABC remain unverified. No real bus backend
or usable native scanout exists. Keep 5H as the only physical baseline.
