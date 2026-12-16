# P8-1T-ADSP r1 · Independent review packet

**Superseded by [r2](phase-8-p8-1t-adsp-r2-candidate.md) after the
[independent review](phase-8-p8-1t-adsp-independent-review.md) (NO-GO).**
Kept as the r1 record. Physical boot, packaging and graphics NO-GO.

The candidate boots the existing P8-1T thermal display stack once more,
adding two things:
- the stock **17-8-2** ADSP, started once by hand from the ACM shell;
- a read-only watch on PM7325B GPIO2.

**Question it answers.** Does the phone's own ADSP charger firmware (the
GPIO2 write owner) legitimately remove the 10 µA sink and restore normal
`chg-skin` codes?

The boot is **evidence-only**. The unchanged `admit-adc` history rule refuses
KMS for any boot whose THERM rows ever exceeded 40960, and the pre-ADSP rows
are about 59000. Graphical admission is not relaxed.

The background and the investigation are in [phase-8-adsp-ownership.md](phase-8-adsp-ownership.md).
The [tenth boot](phase-8-tenth-boot.md) recorded the refused AP write
(-EPERM).

## Frozen inputs

**Pins:** [kernel/phase8/p8-1t-adsp.inputs](../kernel/phase8/p8-1t-adsp.inputs).

**Build:** source commit `d3d5f10bd93804db33bd29a65b2ae1c2e7024675`, clean tree
(`repo_changes=0`). Run `20261216T153037Z-d3d5f10bd938-thermal-adsp`,
`verdict=PASS`, 390 s, run manifest `SHA256SUMS` `4c4d23e5…`.

| Input | SHA-256 | Note |
|---|---|---|
| Image | `9ec53714fb89ff5c26470855ab9fd369fad4c569cb8e06bae6a2b77f128e47ec` | masked `3abe5ea9…`, identical to the earlier dirty-tree build (only the build ID differs) |
| DTB `display-thermal-adsp` | `66d6134d66cd6b279bb7e2d39d0294695123f4528dd106f0629c36f67984f519` | = ninth/tenth-boot `display-thermal` `daf2c522…` + `remoteproc@3700000` `status`/`firmware-name` |
| initramfs `display-adsp-r1` | `080cc3d8947f8a0f74945ee15fa308f751757b71df6987947933845459f3acd0` | display-adc-r1 + boot-watch filter + helper + 38 stock 17-8-2 files; reproducible |
| U-Boot, its config, control DTB, ABL FDT | unchanged 5H/Phase 3.6 pins | |
| cmdline `p8-1t-adsp.cmdline` | `b10ac1100cdb1df611a8812a993ed470882f69bd4c730651e70270318712cdb1` | `p8-1.cmdline` + `dyndbg="func _pmic_arb_read_apid_map +p" log_buf_len=1M` |
| derived `payload.dtb` | `09507bae094018b4e52e251356c26041e7f668374d598f2817a00f0e3374fc03` | |
| derived `kernel.gz` | `f4dbb985185a7e23e9d68cfc0223bf41c3fbc66d28576c9a10a9c4b1339f31e0` | |
| derived `payload.itb` | `837a1ea4aa103a05df473cfd179b1ddb37439036e36cc966cfdadea695224925` | |

The unsigned external record `p8-1t-adsp-review-DRAFT` (SHA-256 `fa91f24a…`)
carries exactly these eleven digests. It is not signed. No boot image exists.

The config delta over 5H is 33 lines, equal to
`config-delta-thermal-adsp.expected`. These are unchanged from the ADC r1
run:
- the `display`, `display-touch`, `display-thermal` and
  `display-touch-thermal` DTBs;
- the panel command digest;
- the 14 display suppliers;
- the build warnings (the existing `dpu_crtc.c:768` and the lavender DTS).

## What to review

The diff is `git diff d79cffa d3d5f10`.

1. **No SPMI write path.**
   [0004-berlna-gpio2-watch.patch](../kernel/phase8/0004-berlna-gpio2-watch.patch)
   only reads `0x8940/42/46` (and `0x8904` on change), through
   `spmi_ext_register_readl`.
   - The harness `tests/phase8-adsp-watch.c` defines no write symbol.
   - 0003 is excluded by the variant gate in `tests/check-phase8.sh`.
2. **DT delta.** [berlna-adsp.dtsi](../kernel/phase8/berlna-adsp.dtsi).
   - Only `remoteproc_adsp` is enabled. It has no `pmic-glink` or
     `#cooling-cells`.
   - MPSS, CDSP and WPSS stay disabled.
   - The integration table (carve-out, IOMMU, LCX/LMX, interrupts, QMP,
     SSR, shutdown) is in [§6a](phase-8-adsp-ownership.md#6a-integration-review).
3. **Kernel config.** [adsp.config](../kernel/phase8/adsp.config) builds in
   PAS, Q6V5, sysmon, GLINK SMEM, QRTR, QRTR SMD and pd-mapper.
   `QCOM_QMI_TMD` is built but inert without `#cooling-cells`.
4. **Manual start only.** Firmware is staged at `/usr/lib/berlna/adsp`, not
   at the DTB path. The probe-time auto-boot therefore finds nothing, and
   `FW_LOADER_USER_HELPER` is off.
   [berlna-adsp-start](../tools/adsp/berlna-adsp-start) runs only when the
   owner invokes it:
   - it checks the manifest, the single offline `3700000.remoteproc` and
     its firmware name;
   - it sets `recovery` to `disabled`;
   - it copies the files and writes `start` once;
   - it allows one attempt per boot, with no stop, retry or PMIC access.
5. **Firmware.** [adsp-firmware.py](../scripts/host/adsp-firmware.py)
   checks completeness, the SHA-384 table and the RSA-PSS signature, with a
   pinned Motorola Root CA 723 that is also the phone's ABL root. The
   17-8-2 pins are in
   [adsp-17-8-2.sha256](../tests/fixtures/adsp-17-8-2.sha256), and the
   initramfs `MANIFEST` is byte-identical to that file. No firmware is in
   Git. The 17-12 copy is for host tests only.
6. **Command-line pinning.**
   [phase8-package.sh](../scripts/host/phase8-package.sh) handles a pinned
   `cmdline` line:
   - only `p8-1t-adsp` may name another file, and it must be `p8-1.cmdline`
     plus exactly the two tokens;
   - the quoted `dyndbg` value round-trips through `fdtget`;
   - the four existing variants reproduce their derived digests.
7. **Boot-watch filter.**
   [boot-watch-adsp.patch](../tools/boot-watch/boot-watch-adsp.patch) keeps
   the ownership-table lines (kmsg keeps the `spmi spmi-0:` prefix) and the
   remoteproc, QRTR and GLINK lines. It removes nothing.
8. **Result reading.**
   [phase8-adsp-result.py](../scripts/host/phase8-adsp-result.py) refuses:
   - missing, duplicate or pre-header table rows, and `write_ee` 0;
   - a missing or duplicated GPIO2 baseline;
   - watch errors or the watch limit;
   - more than one "is now up", crashes, and changes before up.

   Only `type=10 subtype=11 mode=00 pull=05 enable=80` after up, with two
   codes in 5511–11088, is read as supporting.
9. **Harness defect fix.** `check-phase8.sh` now records PASS only after its
   final marker. A tmpfs SIGBUS had produced false PASS runs `141901Z` and
   `142659Z`.

## Host checks (Verified, at d3d5f10 + these pins)

| Check | Result |
|---|---|
| `tests/check-phase8.sh` (`PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1`, `TMPDIR=/var/tmp`) | PASS, clean tree. DT mutation campaigns (17 + 23 + 25), the ADSP DTB delta, schema, the production config check, the 33-line config delta and gated symbols all pass |
| `scripts/host/phase8-adsp-pin.sh RUN` | First derivation refused incomplete pins as designed. Final validate: 7 input hashes, cmdline pin, payload DTB delta = bootargs only, FIT, placement contract, 3 derived hashes |
| `adsp-firmware.py check --release 17-8-2` | PASS. Fingerprint `T1RM33.1-110-17-8-2`, no `adsp2*` on the phone, digests independently recomputed |
| `tests/check-phase8-adsp.sh` | 12 watch cases, 4 variant refusals, the tenth-boot log refused, 21 log cases, 10 firmware mutations refused, both pinned releases re-verified |
| `tests/check-phase8-adsp-start.sh` | 1 start, 1 repeat, 12 refusals, with no state or recovery write on refusal |
| `tests/check-phase8-adc.sh --adsp 17-8-2 DIR` | Two identical repacks equal to the pinned `080cc3d8…`. Archive delta limited to boot-watch, helper, 38 files and `MANIFEST`, with nothing in `lib/firmware`. QEMU ARM64 guest admission, including two ADSP refusals |
| `tests/check-phase8-package-cmdline.sh RUN display-adsp-r1` | Valid pins pass. Wrong or duplicate cmdline pins, an outside path, a missing file and the default cmdline are refused |
| Regressions | `check-phase8-adc.sh` (plain, `--gpio2`) and `check-phase8-gpio.sh` pass. P8-1, P8-1T, ADC and GPIO `validate` reproduce their derived pins. ADSP and GPIO pins reject each other's runs |
| Firmware comparison | 17-8-2 and 17-12 share the Qualcomm base `ADSP.HT.5.5-01012-LAHAINA-1.33843.2`, the layout and the `.jsn` files. 19 of 38 files differ (Motorola relink 2024-05-29 vs 2024-07-17). 17-8-2 is the build Android runs |

`check-phase8-package-variant.sh` was not run, because it needs no P8-1T
package to exist and the owner's earlier one is present. Its refusals were
checked directly.

## Risks and Inaccessible items

- **Inaccessible: GPIO2 ownership and behaviour.**
  - Whether `charger_pd` configures GPIO2 at all without an AP
    `pmic_glink` client.
  - What it writes.
  - When it writes.
- **Inaccessible: charging after start.** It follows firmware defaults
  without the Motorola profile (`SB18D10749`).
- **USB console.** The ADSP owns Type-C, APSD and input current. ACM may
  drop or renegotiate. Start only from a visible ACM shell with the
  external timer running. If ACM is lost, use the existing recovery path
  and stop.
- **Assumption: shutdown.** Shutdown needs no AP stop:
  - `qcom_q6v5_pas` has no `.shutdown`, and PSCI off/reset powers the SoC
    down;
  - the ADSP's PMIC state persists until the next boot reprograms it, and
    Android's own ADSP re-establishes it.
- **Watch limits.** The watch samples only around 0x34b conversions, so a
  configuration that changes and reverts between samples is invisible.
  More than 8 changes or a read error stops it, and the parser refuses that
  log.
- **Thermal protection is unchanged:**
  - the DT thermal zones unchanged from `display-thermal` (`daf2c522…`):
    passive at or below 45000, critical at or below 60000, 5000 ms emergency
    power-off;
  - admission entry 10240–40960, abort at 45000, full-history rule.

  Nothing raises thresholds or substitutes samples.

## Recheck commands (host only)

```sh
python3 -I scripts/host/adsp-firmware.py check --release 17-8-2 ../denial-berlna-out/firmware-adsp/17-8-2
tests/check-phase8-adsp.sh
tests/check-phase8-adsp-start.sh
TMPDIR=/var/tmp tests/check-phase8-adc.sh --adsp 17-8-2 ../denial-berlna-out/firmware-adsp/17-8-2
TMPDIR=/var/tmp tests/check-phase8-package-cmdline.sh 20261216T153037Z-d3d5f10bd938-thermal-adsp ../denial-berlna-out/phase8-initramfs/display-adsp-r1
TMPDIR=/var/tmp P8_VARIANT=p8-1t-adsp scripts/host/phase8-package.sh validate 20261216T153037Z-d3d5f10bd938-thermal-adsp
```

## Open gates (in order)

1. Independent host review of this packet (Codex).
2. Recovery plan §7 reconciled with readiness, including safe return from
   an ADSP-configured PMIC state.
3. Owner signature of the review record, then
   `P8_VARIANT=p8-1t-adsp phase8-package.sh package`. This is **not
   authorized**.
4. Independent operation review of the single boot and of the single
   `berlna-adsp-start` run.
5. Fresh written owner approval naming the exact image and that one start.

No signing, packaging, CI or device operation was performed.
