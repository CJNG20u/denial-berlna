# P8-G1 r2 · Packaging review packet

**Pending independent packaging review (Codex). Packaging and the physical
boot of r2 are NO-GO until that sign-off, the owner's signature and the
owner's written approval of one boot.**

r2 changes one admission constant. The first G1 boot (r1) brought up the ADSP,
PMIC GLINK and battery reporting, and its interlock correctly printed
`KMS-REFUSED`. GPIO2 changed to a state other than the one predicted. Full
background is in [§10 of the G1 doc](../docs/phase-8-g1-graphical-boot.md#10-r2-gpio2-state-observed-on-the-first-g1-boot).

## The change

Commit `2f4d35a` *fix(berlna): accept hardware-confirmed ADSP GPIO2 state*.

| File | Change |
|---|---|
| `tools/g1/g1-admission` | `g1_valid_gpio2`: `pull=05 enable=80` (predicted) → `pull=04 enable=00` (observed); comment explains the meaning of `enable=00`. Nothing else |
| `tests/check-phase8-g1.sh` | Static pin of the new constant; good fixture uses it; refusal fixtures for the old prediction, `pull=04 enable=80` (still enabled), wrong pull, wrong enable, wrong subtype; the first G1 boot's four lines as an acceptance fixture (`since = 3.958867`) |
| `kernel/phase8/p8-g1.inputs` | `initrd` → `display-glink-r2`; derived `payload.itb` → `d7307d3b…` |
| `docs/phase-8-g1-graphical-boot.md`, `reports/phase-4-progress.md` | Record of the boot evidence and r2 |

Review with `git diff c2702fd 2f4d35a`.

## Evidence for the new constant

**Hardware (owner report, first G1 boot, raw log private):**
`0.721810 remote processor adsp is now up`;
`0.958867 gpio2 changed type=10 subtype=11 mode=00 pull=04 enable=00 raw=6940`;
after-change `raw=6938` (0.996535) and `raw=6914` (1.501229).
chg-skin ≈32.8 °C, battery 27 °C.

**Semantics, Verified (source).** `enable` is `EN_CTL` (0x46), and
`PMIC_GPIO_REG_MASTER_EN_SHIFT` = 7. Bit 7 clear disables the peripheral,
which `pinctrl-spmi-gpio.c` reports and sets as `PIN_CONFIG_BIAS_HIGH_IMPEDANCE`
(`is_enabled = false`). The definitions are identical in Perpetua
`0c4e7e76fc3d54fdea38b6994f89443a24aa73b8` and LineageOS
`android_kernel_motorola_sm7325` `78ec2cb07da62f0828ee33b28d98ed8a7d40d43c`.
The post-ABL `pull=04` bits therefore remain in `DIG_PULL_CTL` but no longer
drive the pin. The codes (≈6900–6940, against 3197 with the sink) are inside
the unchanged 5511–11088 band.

## Unchanged protections (please confirm)

The admission still requires: exactly one `remote processor adsp is now up`;
the change after it; exactly two after-change codes, each within 5511–11088;
no crash, fatal, watchdog or recovery line; no stopped watch; and the ADC7
diagnostics (8 samples, 2 post-charge configs, no fault strings). It also
keeps the full six-zone THERM history, with only the 3 s chg-skin exemption
after the change; `pm7325-thermal` = 37000; battery 10–40 °C, valid once
seen; no `POWEROFF-REQUEST`; history fresh within 15 s; and the six live
zones. The KMS interlock (`admit-glink`), session guard, rootfs step, kernel,
DTB, thermal trips, charge-current table and cmdline are byte-identical to r1.

## Frozen inputs

**Pins:** `kernel/phase8/p8-g1.inputs` at `2f4d35a`
(SHA-256 `d16f0204cc05ddcfb654c3fdfb4b2c968a9865e7cd65f6118965696535512eba`).

| Input | SHA-256 | vs r1 |
|---|---|---|
| Image (run `20261216T165156Z-73ede35455a5-thermal-glink`) | `494407449e4bde435a22ff95e3ad1d48b6b409807165ef32af4740ffcda1602f` | same |
| DTB `display-touch-thermal-glink` | `056ce90f10ab01e1fd63c1656d106b9eae2871d4f7606c8a7c9c0b6588a5f1b3` | same |
| initramfs `display-glink-r2` | `19827fbe2a346a9dd8c829b1026bfa0e4dd1b6397700a9b6aa55b8e6bb34cd02` | r1 `61689210…`; MANIFEST differs only in `usr/lib/berlna/g1-admission` (`d3a11866…` → `0904c213…`) |
| cmdline `p8-g1.cmdline` | `f9d8d8dbe088a91bcdb16e5dceacfa997cb68325ca9aa667f0a6bc629fb79680` | same |
| derived payload.dtb | `d37fd4ec33edd1d3774c5012f874f0267955d4bd0bf9fc582e98bb0114f81d29` | same |
| derived kernel.gz | `8bb893f45f7913fa4f0e23940a921bdc5476fd6ee26df0d282c3ba224feb82cf` | same |
| derived payload.itb | `d7307d3b336f720397ae687196a1b6f21aca534247140adf40b473c7ece39e93` | r1 `a4fe57c9…` |

U-Boot, its config, the control DTB and the ABL FDT pins are unchanged.

## Reproduce (host only)

```sh
scripts/host/phase8-adc-initramfs.sh NEW_DIR --glink 17-8-2 PRIVATE_ADSP_DIR TOUCH_FW_CPIO
tests/check-phase8-g1.sh "$OUT_DIR/phase8-initramfs/display-glink-r2"
P8_VARIANT=p8-g1 scripts/host/phase8-package.sh validate 20261216T165156Z-73ede35455a5-thermal-glink
tests/check-phase8-guard.sh
tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2 20261216T031952Z-770dbdde7263-thermal 20261216T161206Z-cd6fec2cbdf2-thermal-adsp
tests/check-phase8-package-cmdline.sh 20261216T161206Z-cd6fec2cbdf2-thermal-adsp "$OUT_DIR/phase8-initramfs/display-adsp-r2"
```

**Verified at 2f4d35a by Claude Code (not independent):** two builds of the
initramfs both gave `19827fbe…`. `check-phase8-g1.sh` passes (51 admission
cases under the host sh and the r2 BusyBox; archive contents equal the
sources). The guard, package-variant and package-cmdline suites pass, and
`validate` passes with nothing written. CI was not run.

## r1 artifacts preserved

- initramfs `phase8-initramfs/display-glink-r1/` (`61689210…`), unchanged;
- package `UNSAFE-chainload-phase8-p8-g1/` (payload.itb `a4fe57c9…`, boot
  image `4db7553e…`), the image of the first G1 boot, unchanged;
- the r1 packaging review record (`reports/phase-8-g1-review.md`), left
  untracked and not edited. It does **not** cover r2.

`phase8-package.sh package` refuses while `UNSAFE-chainload-phase8-p8-g1`
exists (line 261). The owner must move the r1 package aside (not delete it)
before packaging r2. No agent has done this.

## Questions for the reviewer

1. Is replacing the prediction (rather than accepting both) the right
   strictness?
2. Does high-Z GPIO2 with the 100 kΩ ADC pull-up give a trustworthy chg-skin,
   given the peer agreement the owner reported (≈32.8 °C)?
3. Is the packaging sign-off for r2 GO for `d7307d3b…` only?

Touch and GPU issues are deferred and not in scope.
