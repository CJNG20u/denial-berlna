# P8-G1 · First graphical Denial Mobile boot on berlna

**Host candidate. Pending independent review; no device operation is
approved by this document.** It replaces further diagnostic-only revisions
(P8-1T-ADSP r1/r2, preserved and superseded) with the configuration that
mainline SM7325/QCM6490 phones already run.

## 1. Strategy change in one paragraph

Every mainline port of this SoC family boots the stock ADSP with the upstream
PAS auto-boot and recovery and enables `pmic-glink` (battery manager, UCSI,
altmode): `sm7325-nothing-spacewar.dts`, `sm7325-motorola-dubai-common.dtsi`
and `qcm6490-fairphone-fp5.dts` in pinned Perpetua `0c4e7e76` (**Verified**).
Our r1/r2 kept the ADSP off by default, started it by hand, disabled recovery
and enabled no client. That is safe for a single experiment but unnecessarily
incomplete for a running system:

- it never lets the charger firmware run through a whole session;
- it exposes no battery temperature;
- it leaves charge current without thermal control.

G1 adopts the reference configuration. It keeps berlna's two deliberate
differences: USB stays peripheral-only, preserving the ACM console, and the
Phase 8 thermal layer is kept.

## 2. Findings that justify it

| # | Question | Answer | Label |
|---|---|---|---|
| 1 | How do comparable devices bring up the ADSP, charger, PMIC GLINK and USB? | `remoteproc_adsp` is `okay` with a device firmware path and auto-boots at probe. `pmic-glink` sits on the ADSP's GLINK edge with compatible `qcom,sm7325-pmic-glink`, `qcom,qcm6490-pmic-glink`, `qcom,pmic-glink` (spacewar, dubai), which gives BATT, ALTMODE and UCSI clients. The charger PD is found through the in-kernel pd-mapper (`msm/adsp/charger_pd`). USB is OTG with a Type-C `connector` whose role switch is driven by UCSI. | Verified (sources) |
| 2 | Is our diagnostic-only ADSP incomplete? | Yes. Patch 0005 (`auto_boot=0`, `recovery_disabled`) and the manual helper exist only to make one evidence boot. With no pmic-glink node the charger service has no Linux client, so no battery data and no charge-current control. | Verified |
| 3 | Upstream battery manager and shutdown? | `qcom_battmgr` (SM8350 path for our compatible) reports status, capacity, current and temperature (tenths °C). It registers the `qcom-battmgr-bat` thermal zone. With `qcom,charge-current-limits-microamp` it also registers a cooling device that sets `BATT_CHG_CTRL_LIM`, the property Android's `qti_battery_charger` uses for its thermal table. It sends **no** shutdown or reboot notification; Android's `BC_SHUTDOWN_NOTIFY` has no upstream counterpart, and the reference ports run without one. | Verified (sources); on-device behaviour Assumption |
| — | Who fixes the GPIO2 sink? | The stock ADSP image carries a charger PD with its own PM8350B-class VAdc that configures static GPIOs. spacewar reads chg-skin on our exact channel (`PM8350B_ADC7_GPIO2_100K_PU`) and never configures GPIO2 from Linux. | Image strings Verified; effect on GPIO2 an **Assumption** tested by G1 itself |

## 3. What G1 is (minimum configuration for a safe graphical session)

| Area | G1 | Source |
|---|---|---|
| Kernel | P8-1T-ADC/ADSP tree **without** 0005: upstream PAS auto-boot and recovery. It keeps the ADC7 timeout fix, the refgen regulator and the read-only GPIO2 watch (0004). It adds `CONFIG_BATTERY_QCOM_BATTMGR=y`. Config delta: 34 lines, equal to `config-delta-thermal-glink.expected` | `tests/check-phase8.sh` with `PHASE8_GLINK=1` |
| DT | `display-touch-thermal` (the reviewed P8-2/P8-3 base), plus: `remoteproc@3700000` `okay` with the berlna firmware path; a `pmic-glink` node with the stock berlna charge table (6.0/5.0/4.0/3.0/1.5/1.0/0.5 A) and **no connector**; and three chg-skin passive trips (37888/39936/41984) that limit charging to 3.0/1.5/0.5 A. The CPU trips (45000) and critical trips (60000) are unchanged. MPSS, CDSP, WPSS and GPU stay off. USB stays peripheral-only | `kernel/phase8/berlna-glink.dtsi`, checked node by node by `scripts/host/phase8-glink-dtb.py` |
| Initramfs | r4 lineage, with: the 38 pinned 17-8-2 ADSP files at `lib/firmware/qcom/sm7325/motorola/berlna/`; the pinned touch firmware; the G1 admission library; the G1 KMS interlock; the read-only ADSP kwatch lines; the patched rootfs step; and the G1 session guard. No manual helper | `scripts/host/phase8-adc-initramfs.sh OUT --glink 17-8-2 FW TOUCH_FW` |
| Root | The existing display-only RAM root, unchanged and served over USB NCM. The rootfs step installs the G1 guard and copies the ADSP firmware for remoteproc recovery | `tools/g1/rootfs-step-g1.patch` |
| cmdline | `p8-1t-adsp.cmdline` plus exactly `berlna.usbnet=1 berlna.rootfs=1 berlna.rootfs_wait=1800` | `kernel/phase8/p8-g1.cmdline`, enforced by `phase8-package.sh` |

Not needed for the first graphical session: GPU (Denial renders with
llvmpipe), Wi-Fi/modem (MPSS, WPSS), CDSP, audio, UFS/storage, OTG/host
mode, DisplayPort altmode and suspend.

### Thermal and charging protection in G1

- **Kernel, always on.** Four ADC7 board zones keep their 45000 CPU and 60000
  critical trips. chg-skin also limits charge current. ADSP firmware enforces
  its own JEITA and charger protection, as under Android: this is the main
  gain over P8-1T, where no charger firmware ran.
- **Admission** (`tools/g1/g1-admission`, read-only), used by the KMS
  interlock and the rootfs step:
  - **chg-skin counts** only after the 0004 watch sees GPIO2 change, after
    exactly one `remote processor adsp is now up`, to
    `type=10 subtype=11 mode=00 pull=04 enable=00`, with both later raw codes
    in 5511–11088. r2: this is the state the ADSP set on the first G1 boot
    (§10). r1 required the predicted `pull=05 enable=80` and refused KMS. chg-skin rows within 3 s of that change are exempt; every
    other zone keeps the full-history rule.
  - **Battery.** `qcom-battmgr-bat` must report 10–40 °C and stay valid.
  - **Refusals.** Admission is refused on any ADSP crash, fatal, watchdog or
    recovery line, a stopped watch, a POWEROFF-REQUEST, an ADC fault, or a
    stale history.
  - **No evidence, no session.** Without the evidence, chg-skin never counts
    and nothing graphical starts.
- **Session guard** (G1 patch of the reviewed guard). It applies the existing
  limits plus battery 10–44 °C, entry at most 40 °C. ERR, which means the
  charger service is down, stops the session. The 15-minute limit is unchanged.

## 4. Outstanding issues, classified

| Class | Issue | G1 handling |
|---|---|---|
| **Hardware-safety blocker** | chg-skin invalid (≈59000) while GPIO2 keeps the post-ABL 10 µA sink | Fixed by the owner (ADSP), never by Linux. Admission and guard refuse until verified |
| Hardware-safety blocker | No charger firmware or charge thermal control under Linux | ADSP charger PD running; battmgr charge-current cooling on chg-skin |
| Hardware-safety blocker | Independent review of G1 and owner approval of one boot | Open: §6 |
| **Boot blocker** | KMS never exercised on hardware (P8-1 was refused by the history rule) | G1 step 3: the bounded KMS test in the same boot |
| Boot blocker | ADSP auto-boot never exercised; Type-C may renegotiate when the charger PD starts | G1 step 2; abort if ACM does not come back |
| **Non-critical limitation** | No shutdown notification to the charger firmware (upstream gap) | Return path is `reboot -f` or a long power press, as in boots 1–10. ABL/XBL reinitialise the PMIC (Assumption, §9e of the ownership report) |
| Non-critical | No Type-C connector or role switch (peripheral only); no altmode | Deliberate for G1 (ACM console) |
| Non-critical | llvmpipe rendering, CPU capped at 1.8 GHz | Acceptable for the first session |
| **Later features** | GPU (Adreno 642L + zap), OTG/host and DP altmode, Wi-Fi/modem, audio, suspend, storage root, upstreaming the berlna DT | Out of G1 |

## 5. Bounded physical test (one boot, about 20 minutes)

The phone sits on a hard, ventilated surface, charged above 50 %, on the
owner's own USB port. Nothing is written to the phone.

| Step | Action (owner) | Success, measured | Abort if |
|---|---|---|---|
| 1 | `fastboot boot` the reviewed `UNSAFE-chainload-phase8-p8-g1` image | ACM within 60 s; `KERNEL-OK`; panel console | No ACM in 60 s |
| 2 | Wait at most 120 s. On ACM: `grep -E 'is now up\|gpio2 changed\|gpio2 after' /run/kwatch; tail -3 /run/markers; cat /sys/class/power_supply/qcom-battmgr-bat/{status,capacity,temp}` | One `remote processor adsp is now up`. One `gpio2 changed … pull=04 enable=00` (r2) with 2 after-change codes in 5511–11088. chg-skin within 1–2 °C of sdm-skin/quiet within 10 s. Battery temperature 15–40 °C; status `Charging` or `Not charging`/`Full` | ACM lost and not back in 60 s; any crash or recovery line; chg-skin still ≈59000 at 120 s (**stop here: hypothesis false**, §7); battery ERR after 120 s |
| 3 | `berlna-kms-test` (KMS-ONCE, 20 s, 300 frames) | `KMS-DONE`, visible pattern, console returns, ACM alive | Any `KMS-REFUSED`/`KMS-FAIL`; panel white or noisy |
| 4 | On the host: `python3 -I tools/rootfs-transfer/serve.py "$OUT_DIR/phase8-rootfs/image" 172.16.42.2 8080` | `ROOTFS-FETCH`, `SHA-256 verified`, `ROOTFS-FIRMWARE`, `ROOTFS-GUARD`, `ROOTFS-SWITCH` | `ROOTFS-REFUSED`, `ROOTFS-FAIL` |
| 5 | Use Denial for at most 10 minutes: open and close an app, show the keyboard | Home screen on the panel; touch works; `BERLNA-GUARD: t=…` every 10 s with all six zones; board zones below 43 °C (44032); battery below 42 °C | Any `BERLNA-GUARD: STOP`; noticeable heat; any PMIC alarm other than 37000 |
| 6 | `reboot -f` on the ACM shell (systemd) | Phone restarts to Android | — |

Record the ACM log privately. Keep raw logs out of the repository (AGENTS.md).

## 6. Recovery and return

- **Return to Android.** Nothing is written, so a reset ends the trial:
  `reboot -f` on the ACM shell, or hold Power until the phone restarts. Then
  run the read-only Android check of `first-boot-runbook.md` §8 (slot,
  vbmeta digest, unlocked state, battery).
- **Critical trip.** If the phone powers itself off, the critical trip
  (60000) has fired. Let it cool, then power it on into Android.
- **ADSP crash.** Upstream recovery restarts the ADSP from the firmware
  copied into the root. Admission and the guard treat any crash as a stop, so
  the session ends and the console stays.
- **Charger state after Linux.** After the reset, Android's ADSP
  re-initialises charging from XBL/ABL state, as after boots 1–10
  (**Assumption**: there is no upstream shutdown notification). Check the
  battery level and charging in Android.
- **Damaged Android.** Still the unresolved full-restore path of
  `recovery-readiness.md`. G1 adds no write path.

## 7. If step 2 shows GPIO2 unchanged

The hypothesis that the ADSP owns and fixes GPIO2 is then false.

- **Without a further change, nothing graphical starts.** Admission and the
  guard refuse.
- **What G1 still yields.** One reviewed boot with the reference ADSP and
  PMIC GLINK stack, giving battery temperature, charger state and UCSI
  evidence.
- **The next decision belongs to the owner.** Either substitute the fuel
  gauge battery temperature for chg-skin in the admission rule, keeping the
  kernel critical trip and the charge-current trips, or keep searching for
  the GPIO2 owner. Neither is implemented here.

## 8. Pins (clean build at 73ede35; initramfs r2)

| Input | SHA-256 |
|---|---|
| Image (run `20261216T165156Z-73ede35455a5-thermal-glink`) | `494407449e4bde435a22ff95e3ad1d48b6b409807165ef32af4740ffcda1602f` (build-ID-masked `a65d1af8…`, equal to the trial build) |
| DTB `display-touch-thermal-glink` | `056ce90f10ab01e1fd63c1656d106b9eae2871d4f7606c8a7c9c0b6588a5f1b3` |
| initramfs `display-glink-r2` | `19827fbe2a346a9dd8c829b1026bfa0e4dd1b6397700a9b6aa55b8e6bb34cd02` (reproduced 2×; only `g1-admission` differs from r1 `61689210…`, preserved) |
| cmdline `p8-g1.cmdline` | `f9d8d8dbe088a91bcdb16e5dceacfa997cb68325ca9aa667f0a6bc629fb79680` |
| payload.dtb / kernel.gz / payload.itb | `d37fd4ec…` / `8bb893f4…` / `d7307d3b…` (r1 `a4fe57c9…`) |

The other DTBs equal earlier runs (`display-touch-thermal` `8850d7b7…`).
`P8_VARIANT=p8-g1 phase8-package.sh validate RUN` passes and writes nothing.
It is refused for a G1 cmdline on a DTB without touch, for a tampered or
cross-named cmdline, and for another run.

## 9. Shortest path from here

1. Independent review of this host candidate: the G1 pins
   (`kernel/phase8/p8-g1.inputs`), the run log, and `tests/check-phase8-g1.sh`.
2. The owner signs the review record. Then
   `P8_VARIANT=p8-g1 scripts/host/phase8-package.sh package RUN RECORD`.
3. The owner's written approval of one `fastboot boot` of that image, then §5.

## 10. r2: GPIO2 state observed on the first G1 boot

The owner's first G1 boot (2026-12-16, owner report; raw log private) brought
up the ADSP, PMIC GLINK and battery reporting. chg-skin settled near 32.8 °C,
battery 27 °C. The interlock printed `KMS-REFUSED`: GPIO2 did not reach the
predicted signature.

| Time (s) | Line |
|---|---|
| 0.721810 | `remote processor adsp is now up` |
| 0.958867 | `gpio2 changed type=10 subtype=11 mode=00 pull=04 enable=00 raw=6940` |
| 0.996535 | `gpio2 after-change raw=6938` |
| 1.501229 | `gpio2 after-change raw=6914` |

**Semantics, Verified (source).** `enable` is `EN_CTL` (0x46).
`PMIC_GPIO_REG_MASTER_EN_SHIFT` is 7. With bit 7 clear, the GPIO peripheral is
disabled. `pinctrl-spmi-gpio.c` treats that state as `bias-high-impedance`:
`pmic_gpio_config_get` reports it only when `!pad->is_enabled`, and
`pmic_gpio_config_set` sets `is_enabled = false` for it. The definitions match
in Perpetua `0c4e7e76` and in the Motorola/Lineage `android_kernel_motorola_sm7325`
`78ec2cb0`. The ADSP therefore turned the pad off rather than rewriting
`DIG_PULL_CTL`, so the post-ABL `pull=04` bits remain but no longer drive the pin.
The raw codes are consistent with this: they read about 6900–6940 against 3197 with
the sink, inside the 5511–11088 band.

**Change (r2).** Only `g1_valid_gpio2` in `tools/g1/g1-admission`. It now names
the exact observed tuple. The predicted `pull=05 enable=80`, the unchanged
`pull=04 enable=80`, and any other near miss are refused (fixtures in
`tests/check-phase8-g1.sh`, plus this boot's four lines). Everything else is
unchanged: the single-ADSP-up rule, crash/recovery refusal, watch-stop
refusal, two after-change codes, ADC7 diagnostics, six-zone history, battery
10–40 °C, live-zone checks, the session guard and the kernel trips. Kernel, DTB, cmdline and
run are r1's. The r1 packaging review covers payload `a4fe57c9…`. r2
(`d7307d3b…`) needs its own packaging sign-off and the owner's approval of
one boot.

Touch and GPU issues are deferred.

