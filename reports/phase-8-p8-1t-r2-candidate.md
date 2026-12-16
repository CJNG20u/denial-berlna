# P8-1T revision 2: candidate for independent review

**Status: HOST-READY, UNREVIEWED, NOT PACKAGED, NOT AUTHORIZED.** This is the
next P8-1T after the [seventh-boot reset](phase-8-seventh-boot.md). The author is
Claude Code, so the independent reviewer must be someone else (AGENTS.md §5).
No signing, packaging, flashing or device access was done.

## 1. What changed from the seventh-boot P8-1T

| Part | Seventh boot | Revision 2 | Why |
|---|---|---|---|
| Kernel | `353ed214…` (60a2584) | `4726e4fc…` (770dbdd), masked `ab299ec5…` | ADC7 conversion-timeout fix, thermal build only |
| Initramfs | r3 `490e072c…` | r4 `0d7dc285…` | Boot watch and `/sbin/poweroff` recorder |
| DTB, cmdline, U-Boot, control DTB, ABL FDT | — | unchanged (`daf2c522…`, `2e578f2c…`, …) | — |
| Trips, delays, refgen hold, MSM/DSI/panel | — | unchanged | — |

The kernel config is identical to the seventh-boot build. Against the
seventh-boot System.map, the only symbol differences are the ADC5 initcall's
source line (936 → 956, the 20-line patch) and compiler literal numbering.
The new Image contains the patch's message string; the old one does not.

## 2. ADC7 fix: validated against the stock driver

`kernel/phase8/0001-iio-adc-qcom-spmi-adc5-fail-adc7-conversion-timeouts.patch`
is applied by `tests/check-phase8.sh` to the thermal variant only. The P8-1
Image is checked to lack it. `tests/check-phase8-thermal.sh` ADC7 extracts
`adc7_do_conversion` unedited from three sources and runs them against one
mocked PMIC:
- pinned Perpetua `0c4e7e76`;
- that file with the patch;
- stock LineageOS `android_kernel_motorola_sm7325` `78ec2cb0`.

| Case | Pinned (seventh boot) | Patched | Stock |
|---|---|---|---|
| Normal, 2 ms | 0, value | 0, value | 0, value |
| Late but valid, 40 ms (arbiter contention) | **0, stale code 0** | 0, value | 0, value |
| Never finishes | **0, stale code 0** | -ETIMEDOUT | -ETIMEDOUT |
| Conversion fault | -EIO | -EIO | -EIO |
| Completion without EOC | **0, stale code 0** | -EIO | -EIO |
| Configure fails | -EIO | -EIO | -EIO |

In every case the patched result equals stock: return code, result-register
read and value. Both wait 501 ms, the pinned version 10 ms. The lock is
balanced. Stale code 0 maps to 130048 (about 127 °C), above the 60000 critical
trip (`phase8-thermal-scale.c`). With the fix, a failed read makes the thermal
core keep the zone's previous temperature and log the failure. Valid readings
trip at the same 45000 and 60000 limits. The 5000 ms forced power-off is
unchanged.

## 3. Early diagnostics (initramfs r4)

As in [the seventh-boot report §4](phase-8-seventh-boot.md#4-changes-in-this-commit-host-only).
r4 rebuilds byte-for-byte. `tests/check-phase8-initramfs.sh` passes, static and
QEMU. On the phone, expect these lines on the ACM log, and on the panel console
for markers:
- `WATCH-START`;
- `THERM up=… xo-thermal=… quiet-thermal=… sdm-skin-thermal=… chg-skin-thermal=… cdev=…`
  every second;
- `WATCH t0/t3/t10/t30/t60` lines (refgen, bound MSM devices, DRM, deferred);
- after `SHELL-READY`, `=== BERLNA kernel watch (since boot) ===`, followed by
  `K[…]` kernel records.

A kernel power-off request prints `POWEROFF-REQUEST` and `POWEROFF-STATE`
before the phone goes off.

## 4. MSM DRM and DSI binding: remaining blockers (host evidence)

- **Supplier gate (first level):** all 14 suppliers of every enabled display
  node have built-in drivers and enabled nodes, in all four DTBs of run
  `20261216T031952Z-770dbdde7263-thermal`. This covers clocks, power domains,
  resets, interconnects, IOMMU, PHY, regulators including refgen, and pins.
- **Second level, Verified on hardware:** the 5H live boot log shows these
  probes returning 0: `gcc-sc7280`, `arm-smmu` 15000000, the four `qnoc-sc7280`
  interconnects, `bcm_voter`, both `qcom-rpmh-regulator`s, `disp_cc-sc7280` and
  `sc7280-pinctrl`. It also lists `clk-rpmh` and `qcom-rpmhpd` bound.
- **Disabled suppliers:** dispcc also references the DP (`88e8000`) and eDP
  (`aec2a00`) PHYs, which are disabled and whose drivers are `=m`. **Verified:**
  fw_devlink creates no link to an unavailable supplier
  (`drivers/of/property.c:1257–1274`), so they cannot hold dispcc or MSM back.
- **Conclusion:** no remaining static binding blocker is known. Never run on
  hardware: refgen and MSM's own MDSS, DPU, DSI, DSI PHY and panel devices.
  The runtime takeover risks H1–H6 of [packet §3](phase-8-review-packet.md)
  remain **Inaccessible** on the host. Revision 2's watch records the bind
  state at 0, 3, 10, 30 and 60 s and every MSM/DSI kernel record, so the next
  boot can tell a thermal power-off from a display failure.

## 5. Regression results at 770dbdd plus repin

| Check | Result |
|---|---|
| `PHASE8_THERMAL=1 tests/check-phase8.sh` | rc 0, 460 s. 5H baseline unchanged. Base equals 5H control DTB. 17, 23 and 25×2 mutations rejected. Schema clean. Config delta of 23 lines equal to the record. Supplier gate 14/14 ×4. ADC7 patch in the Image |
| `tests/check-phase8-thermal.sh` | rc 0, including ADC7 (6 cases) and SCALE |
| `tests/check-phase8-initramfs.sh` | rc 0. Watch started in all QEMU runs. PID 1 `poweroff -f` still powers down |
| `P8_VARIANT=p8-1t phase8-package.sh validate 20261216T031952Z-770dbdde7263-thermal` ×2 | rc 0, identical output. Placement PASS, ABL guard GUARDED as before |
| `tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2 20261216T031952Z-770dbdde7263-thermal` | rc 0. P8-1 package unchanged |
| Seventh-boot run against the new pins | refused (`input image differs`), as intended |
| `scripts/host/phase8-initramfs.sh` twice | byte-identical r4 |

## 6. For the reviewer and the owner

**Review asked:**
- Read `git diff cbdc312 HEAD -- kernel/phase8 tools/boot-watch scripts/host/phase8-initramfs.sh tests`.
- Rerun the checks in §5.
- Compare `$OUT_DIR/p8-1t-r2-review-DRAFT` with your own results. It is
  unsigned, decision `pending`, and the verifier refuses it.

**Owner, after an approving review:**

```sh
cp "$OUT_DIR/p8-1t-r2-review-DRAFT" "$OUT_DIR/p8-1t-r2-review"   # edit the three header lines
ssh-keygen -Y sign -f OWNER_KEY -n denial-berlna-p8-1-review "$OUT_DIR/p8-1t-r2-review"
P8_VARIANT=p8-1t P8_ALLOWED_SIGNERS=/path/owner-allowed-signers \
  scripts/host/phase8-package.sh package 20261216T031952Z-770dbdde7263-thermal "$OUT_DIR/p8-1t-r2-review"
```

The seventh-boot package was moved aside, with checksums verified, to
`$OUT_DIR/preserved-phase8-p8-1t-seventh-boot/` with a copy of its signed
record, so `package` can create `UNSAFE-chainload-phase8-p8-1t` again. The new
image digest exists only after `package` has run.

**On the phone**, follow [the P8-1T procedure](../docs/phase-8-p8-1t-seventh-boot.md)
§3, with these U-Boot hashes:
- kernel-1 `0932fb8241712c4098583fa99252ef8e8565bd447b482a6334276996fcc7ad5c`
- fdt-1 `f2e26acee3f6beb49e32963ffec46a61c17bb873bc5cceb67772be13f732a048`
- ramdisk-1 `0d7dc285f9d9a847479ec6e95a3dcf8f942bf5380d9cac573e0ef980635ea2c7`

Kernel `1d1b9f45…` means the seventh-boot image: return. Film the panel from
power-on. Expect `THERM` lines every second for 60 s on the ACM.

## 7. Readiness and blockers

| Gate | State |
|---|---|
| Host build, pins, regression tests | **Ready** |
| Independent review (not Claude Code) | **Open** |
| Owner signature, `package` | **Open** |
| Recovery decision, fresh read-only baseline, written approval of the exact image digest | **Open** (owner, at the time) |
| Full-restore recovery | **NO-GO**, unchanged |
| Cause of the seventh-boot reset | **Unconfirmed.** Revision 2 removes the leading suspected cause and records evidence for both hypotheses |
| Stable native graphical output | **Unproven.** MSM has never bound on hardware (H1–H6) |
| Denial Mobile | Not yet. It needs P8-1 success, then touch (P8-2) and the RAM root (P8-3) |
