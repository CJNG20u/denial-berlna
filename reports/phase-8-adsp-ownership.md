# P8-1T-ADSP · GPIO2 owner and the stock ADSP charger firmware

**Host candidate, pending independent review. Physical boot and graphics NO-GO.**
Investigation after the [tenth boot](phase-8-tenth-boot.md) refusal of
the Linux GPIO2 write. No SPMI ownership override, no ownership table
change, no thermal threshold change, no reading compensation.

## Conclusion

**Verified**, host only.

- The write owner of PM7325B GPIO2 is not Linux EE0.
- The stock ADSP image contains a charger protection domain with its own
  PM8350B-class VAdc device, which configures static GPIOs.
- Android boots that ADSP. The stage-1 Linux image does not.
- Both kernels see the same post-ABL PMIC state, because they boot through
  the same XBL and ABL.

**Assumption, to be tested.** The ADSP charger firmware is the agent that
removes the 10 µA sink under Android. If so, the legitimate correction is to
boot the stock ADSP, the owner, under Linux, as the mainline SM7325 ports
already do. Linux then never writes the pin. The candidate below tests this
with one owner-started ADSP boot and read-only evidence. That boot is
evidence-only by construction: KMS admission stays refused in it.

## 1. APID mapping and scan boundaries

**Verified** in the pinned sources. These are
[Perpetua perpetua/v7.3 `0c4e7e76`](https://github.com/denialwm/linux-perpetua/blob/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/drivers/spmi/spmi-pmic-arb.c#L1251-L1427)
and [Motorola MMI-T1RM33.1-110-17-8-2 `78c86034`](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/78c86034c0606de627dd3592d889543749703f4d/drivers/spmi/spmi-pmic-arb.c#L954-L1094).

| | Motorola v5 | Perpetua v5 |
|---|---|---|
| Scan start | APID 0 | APID 0 (`base_apid`) |
| Scan end | `0x900 + 4n < core_size` | the same, **and** `n < PMIC_ARB_FEATURES[10:0]` |
| Duplicate PPID rule | prefer the entry whose write owner is this EE | identical |
| Write check | `write_ee != ee` gives `-EPERM` | identical |
| `core` region | `0x1100` (512 entries) in the stock live tree | `0x1100` in kodiak.dtsi |

The only difference is Perpetua's extra FEATURES bound. It could hide an EE0
entry only if one existed beyond the hardware's declared APID count. That is
**unproven** and **irrelevant to the discrepancy**:

- The stock kernel has no GPIO2 consumer or pin state
  ([charging path](phase-8-charging-path.md)), so stock Linux never attempts
  this write, whatever its scan range.
- The discrepancy cannot come from an AP mapping difference, because the AP
  writes nothing under either kernel.

No mapping correction is justified.

## 2. Who configures GPIO2 under Android

**Verified** by offline inspection of the stock 17-12 split ADSP image
(`radio.img → NON-HLOS.bin → image/adsp.*`, read with `debugfs` and `strings`;
never executed). Private copies are outside the repository.

- `battmgr.jsn` declares the service-registry domain `msm/adsp/charger_pd`,
  QMI instance 74. The pinned in-kernel `qcom_pd_mapper.c` lists the same
  domain for `qcom,sm7325`.
- The charger domain carries its own VAdc devices `/vadc/pmk8350` and
  `/vadc/pm8350b` (PM7325B is a PM8350B-class part, see the
  [Nothing spacewar DTS](https://github.com/denialwm/linux-perpetua/blob/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/arch/arm64/boot/dts/qcom/sm7325-nothing-spacewar.dts)).
- Its VAdc init has the error path `VAdc - failed to configure static GPIO`,
  plus `battmngr_plat_*_pmic_gpio_init` and `ADC_BSP_WITH_CHARGERS`.
- Its thermal input-current manager names `chg_therm`, and it logs
  `skin_adc` and `SkinTempLow/High` thresholds.

**Inference.** The ADSP charger firmware reads the same thermistor and
configures PMIC GPIOs that serve as ADC inputs, from its own EE. That matches
a write owner other than EE0.

The binary BSP table that holds the exact GPIO list and target values is
**Inaccessible**. Strings alone do not prove that GPIO2 is in it, or that the
target is bias-off.

**Elimination.** XBL and ABL run identically before both kernels. The state
read at 0.34 s is `10/11/00/04/80` (the ninth and tenth boots). Android's AP
kernel cannot write the pin either (same check). The remaining Android-only
writers are therefore the remote processors that Android starts and Linux
does not. The ADSP charger domain is the one with documented VAdc and GPIO
duties.

**Quantitative fit.** The ninth-boot model predicts 3168–3246 for a 10 µA
sink at stock-equivalent temperature. The tenth boot read **3197** twice,
inside that interval. The ninth boot read 3349. Under Linux, chg-skin held
59060–59289 for 44 s while the other thermistors moved normally. That is
consistent with a fixed electrical offset, and it cannot by itself exclude
heat.

## 3. Existing Qualcomm and Motorola interfaces considered

| Path | Verdict |
|---|---|
| Linux pinctrl `bias-high-impedance` (mainline pattern for thermistor GPIOs, e.g. hamoa, sm6125) | Same write path, refused by the arbiter. Not usable |
| Motorola `spmi-glink-debug.c` (`REG_DUMP_REG_WRITE_REQ` 0x38 via pmic_glink) | Asks the ADSP to write on the AP's behalf. **Rejected:** it would get around ownership enforcement |
| Motorola `spmi-pmic-arb-debug.c` (separate debug bus master) | **Rejected:** a debug back door, not an ownership-respecting path |
| `qti_glink_charger` / battmgr policy messages | Charge current and voltage policy only. No pin configuration message found |
| **Boot the stock ADSP (owner) with mainline `qcom_q6v5_pas`, in-kernel pd-mapper, QRTR** | **Chosen.** This is what the owner does under Android, and how mainline SM7325/QCM6490 phones run |

**Mainline precedent, verified in the pinned tree.**
`sm7325-nothing-spacewar.dts` reads the **same** channel
(`PM8350B_ADC7_GPIO2_100K_PU`, chg-skin, 0x34b). It enables
`remoteproc_adsp` and `pmic-glink`, and has no AP pin state for that GPIO.
The sister Motorola Edge 30 (`sm7325-motorola-dubai-common.dtsi`) and the
Fairphone 5 do the same. No mainline port found that writes this pin from
the AP or compensates the reading.

## 4. Candidate P8-1T-ADSP r1 (host only)

> **Superseded in part by [§9 (r2)](#9-revision-2-after-the-r1-independent-review).**
> The r1 [independent review](phase-8-p8-1t-adsp-independent-review.md)
> found that the kernel registers this processor as `adsp`, not
> `3700000.remoteproc`; that PAS auto-boot was on; and that the result parser
> accepted two false positives. The r1 text below is kept as the record of r1.

`PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh`

The ADSP and the refused GPIO2 write variant are mutually exclusive.

**Kernel**
- **0002 unchanged, plus [0004](../kernel/phase8/0004-berlna-gpio2-watch.patch)**,
  a read-only GPIO2 watch. On each successful 34b conversion it reads mode,
  pull and enable through the observer path. On a change it logs
  `gpio2 changed type=.. subtype=.. mode=.. pull=.. enable=.. raw=..` and the
  next two codes. A read failure, or more than eight changes, stops the watch
  with an ` rc=` line that blocks admission.
- There is no SPMI write symbol in the header, and the host harness has none
  to link against. The 0003 write path is excluded.
- **[adsp.config](../kernel/phase8/adsp.config)** builds in PAS, Q6V5, SYSMON,
  GLINK SMEM, QRTR, QRTR SMD and the pd-mapper. Resolved side effects are
  `QCOM_PIL_INFO` and `QCOM_QMI_TMD`. TMD only registers when the node has
  `#cooling-cells`, which the ADSP node lacks.
- **DTB** = the ninth- and tenth-boot `display-thermal` DTB
  (`daf2c522…`, checked) plus [berlna-adsp.dtsi](../kernel/phase8/berlna-adsp.dtsi).
  The decompiled delta is exactly `status` and `firmware-name` on
  `remoteproc@3700000`. MPSS, CDSP and WPSS stay off, and there is no
  `pmic-glink`. The USB role and the ACM console are left to the existing
  DWC3 configuration.
- `adsp_mem` is `0x86700000 + 0x2800000`, equal to the stock reserved map.
  SMEM, SMP2P-ADSP, IPCC, AOSS QMP and RPMh PD were already enabled.
- **[p8-1t-adsp.cmdline](../kernel/phase8/p8-1t-adsp.cmdline)** is `p8-1.cmdline`
  plus two read-only diagnostic tokens:
  - `dyndbg="func _pmic_arb_read_apid_map +p"` dumps the arbiter's own
    PPID→APID/write-EE table once at probe. **Verified:** that function emits
    both the header and the `%#03X` rows; `DYNAMIC_DEBUG=y`.
  - `log_buf_len=1M`, because `LOG_BUF_SHIFT=17` (128 KiB) and
    `initcall_debug` let the tenth boot lose everything before 0.2638 s. The
    arbiter probes at about 0.3 s, so the table would sit at the edge of the
    ring.
- **Packaging** reads a pinned per-variant command line. A pin file may carry
  one line `cmdline NAME SHA256`. Without it, `p8-1.cmdline` is used, and
  the P8-1, P8-1T, ADC and GPIO pins reproduce their derived digests
  unchanged. `P8_VARIANT=p8-1t-adsp` must name `p8-1t-adsp.cmdline`.
  - That file must equal `p8-1.cmdline` plus exactly these two tokens.
    No other variant may name it.
  - The quoted `dyndbg` value round-trips through `fdtget`, and the payload
    DTB delta is still only `bootargs`.
  - [`phase8-adsp-pin.sh`](../scripts/host/phase8-adsp-pin.sh) writes
    `p8-1t-adsp.inputs` from a clean run and the owner's 17-8-2 copy.

**Initramfs**, via `scripts/host/phase8-adc-initramfs.sh OUT --adsp RELEASE PRIVATE_DIR`
- The display-adc-r1 base. `admit-adc` is unchanged, the
  [boot-watch filter](../tools/boot-watch/boot-watch-adsp.patch) also keeps
  the ownership table and the remoteproc, QRTR and GLINK lines, and
  [`berlna-adsp-start`](../tools/adsp/berlna-adsp-start) is added.
- The split files are staged under `/usr/lib/berlna/adsp`, never at the
  DTB firmware path. The `MANIFEST` is the release pin file itself, and the
  repack refuses anything that does not verify against it. The probe-time auto-boot therefore finds nothing, and
  the ADSP stays offline.
- `berlna-adsp-start` is never run by init. It first checks the manifest:
  well-formed `adsp.mdt`/`adsp.bNN` names only, `adsp.mdt` present, every
  digest matching. It then requires exactly one `3700000.remoteproc` that is
  offline, has the expected firmware name and has a recovery control.
  - One attempt per boot.
  - It copies the files and sets `recovery` to `disabled`, so a crash stays
    visible and the firmware is not silently restarted.
  - It writes `start` once and waits up to 30 s.
  - No stop, no retry, no PMIC access.
- **Evidence-only:** `admit-adc` rejects any THERM row above 40960 since boot.
  The pre-ADSP rows (about 59000) therefore refuse KMS for the whole boot.

## 5. Host tests run

| Check | Result |
|---|---|
| `tests/check-phase8-adsp.sh` | 12 watch cases against the patched header (no change, change, after-codes, other channels, analog mode, 4 read-failure positions, limit, 3 probe refusals). 4 invalid variant selections refused, the valid one selected. 21 log-parser cases. The private tenth-boot log was refused. Verifier: genuine 17-12 accepted, 10 mutations refused (segment, hash table, signature, attestation and root certificates, header, missing, extra and symlinked segments, missing `.mdt`), and pins are never overwritten. Every pinned release present in the private store re-verified (17-12; 17-8-2 skipped, not yet copied) |
| `tests/check-phase8-adsp-start.sh` | 1 start, 1 repeat refusal, 12 refusal fixtures, including a malformed manifest, a foreign file name, a manifest without `.mdt` or with two lines, and a missing recovery control. No state, recovery or firmware write on refusal. Recovery is `disabled` before `start` |
| `tests/check-phase8-adc.sh --adsp 17-12 DIR` | Two identical repacks. The archive delta is exactly boot-watch plus helper plus the pinned files plus `MANIFEST` (equal to the pin file), with nothing under `lib/firmware`. QEMU ARM64 guest admission, including two ADSP refusal scenarios |
| `tests/check-phase8-package-cmdline.sh RUN HOSTTEST-initramfs` | Validate with a scratch pin file built on the 17-12 **host-test** initramfs (never for packaging). The ADSP cmdline is pinned, the quoted `dyndbg` round-trips, and the derived digests are enforced. Refused: wrong cmdline pin, two cmdline lines, a path outside `kernel/phase8`, a missing file, the ADSP derived pins with the default cmdline, and `P8_VARIANT=p8-1t-adsp` without pins |
| `phase8-package.sh validate` for p8-1, p8-1t, p8-1t-adc and p8-1t-gpio | All four reproduce their pinned `payload.dtb`, `kernel.gz` and `payload.itb`, so the cmdline change is byte-neutral for them. `check-phase8-package-variant.sh` was not run: it requires that no P8-1T package exist, and the owner's earlier one is present and was left in place. Its refusals (unknown variant, `P8_INPUTS` in package mode) were checked directly |
| Regressions `check-phase8-adc.sh`, `--gpio2`, `check-phase8-gpio.sh` | Passed. ADC r1 and GPIO r1 initramfs repacks reproduce `271d7340…` and `900aa7fa…` |
| `check-phase8.sh` ADSP build | **PASS** run `20261216T143408Z-d79cffaf0bab-thermal-adsp-dirty`, built with `TMPDIR=/var/tmp` (387 s). Config delta 33 lines, equal to the new `config-delta-thermal-adsp.expected`. ADSP DTB `66d6134d…`, schema adds nothing, 14 display suppliers. The `display`, `display-touch`, `display-thermal` (`daf2c522…`) and `display-touch-thermal` DTBs and the panel command digest are identical to ADC r1. Image `5b83c75b…`, masked `3abe5ea9…`. No new warnings. A no-build rerun after the packaging and cmdline changes passed. Clean rebuild at `d3d5f10`: run `20261216T153037Z-d3d5f10bd938-thermal-adsp` PASS, Image `9ec53714…` with the same masked digest, all DTBs identical. Pinned in `p8-1t-adsp.inputs` ([review packet](phase-8-p8-1t-adsp-candidate.md)) |
| No-build regressions of the display, thermal and GPIO variants | PASS |
| Earlier ADSP runs `141901Z` and `142659Z` | **FAILED**: linker SIGBUS on a full shared `/tmp` tmpfs, but they recorded `verdict=PASS` with no Image. Pre-existing harness defect, fixed: PASS now requires the final marker. Do not use those runs |

## 6. Firmware provenance and verification

**Owner decision (2026-12-16):** use the exact stock ADSP of the installed
**17-8-2**, copied read-only from `/vendor/firmware_mnt/image` by the owner
([procedure](../docs/phase-8-adsp-firmware.md)). The candidate is pinned to
17-8-2 only ([`phase8-adsp-pin.sh`](../scripts/host/phase8-adsp-pin.sh)).
The 17-12 package copy serves only for host tests and the documentation
comparison. Firmware stays in `../denial-berlna-out/firmware-adsp/` (0700,
files 0400) and never enters Git.

[`adsp-firmware.py`](../scripts/host/adsp-firmware.py) `inspect` checks the
following (**Verified** on 17-12):

| Property | 17-12 result |
|---|---|
| Completeness | 38 program headers; `.b00`–`.b36` present at their exact sizes; segment 37 is zero-fill (no file); no extra file; `.mdt` = `.b00`+`.b01` |
| Integrity | Signed SHA-384 table matches every segment |
| Signature | RSA-2048 PSS, SHA-256, over header + 120-byte OEM metadata + hash table, verified with the attestation key |
| Chain | Motorola Attestation 723-1-4 → Attestation CA 723-1 → Root CA 723 (`openssl verify` OK). The root's SHA-256 `ab8c46a4…` is pinned and is the root in the phone's own backed-up `abl_a`/`abl_b` and in 17-12 XBL, TZ and HYP |
| Attestation | HW_ID `001920E102E80000` (SM7325, OEM 0x02E8), SW_ID 2 (ADSP), DEBUG 0, APP_ID 0 |
| Placement | All loadable segments relocatable; span `0x2800000` at `0x86700000` = `adsp_mem` = stock `pil_adsp_mem` |
| Version | `ADSP.HT.5.5-01012-LAHAINA-1.33843.2`, `kodiak.adsp.prodQ`, OEM `mmi` |
| Evidence strings | `/vadc/pm8350b`, `VAdc - failed to configure static GPIO`, `chg_therm` |

Dependencies: the image is self-contained. TZ authenticates it (PAS ID 1),
and Linux only loads segments. The `.jsn` files are servreg locator data
read by AP userspace and are not needed by the kernel pd-mapper (its
`sc7280_domains` table already names `msm/adsp/charger_pd`). They are copied
for completeness and not staged. **Assumption:** the 17-8-2 image, signed by
the same Motorola root, is the one the installed TZ already authenticates
on every Android boot. That makes rollback and compatibility questions moot.
`compare 17-12 17-8-2` records what differs once the copy exists.

**17-8-2 copy (owner, 2026-12-16), Verified.**
- `inspect` and `check --release 17-8-2` PASS on all of the properties
  above. The fingerprint names `T1RM33.1-110-17-8-2`.
- The listing has no `adsp2*`, so the stock loader can only boot `adsp`.
- The pins in `tests/fixtures/adsp-17-8-2.sha256` were independently
  recomputed with `sha256sum`.

`compare 17-12 17-8-2` (documentation only):

| | 17-12 (package) | 17-8-2 (phone, used) |
|---|---|---|
| Qualcomm base | `ADSP.HT.5.5-01012-LAHAINA-1.33843.2`, built 2024-01-19 | identical |
| Motorola link | `T1RMS33.1-110-17-17`, 2024-07-17 | `T1RM33.1-110-17-8`, 2024-05-29 |
| Segments | 38, same addresses, sizes and flags | same |
| Files | 19 identical, 19 different (`.mdt`, `.b00`, `.b01` and 16 code/data segments) | |
| `.jsn` locator files | | all four identical |
| Signature root | Motorola Root CA 723 | same |

**`adsp2` check.** The stock `qcom,msm-adsp-loader` chooses `adsp2` instead
of `adsp` when the `adsp_variant` eFuse field equals 4. The 17-12 package
holds no `adsp2*`, so the owner procedure stops if the phone has one.

## 6a. Integration review

| Item | Stock (effective DTS) | P8-1T-ADSP | Status |
|---|---|---|---|
| Firmware carve-out | `pil_adsp_mem` `0x86700000+0x2800000`, no-map | kodiak `adsp_mem`, identical; already reserved in every Phase 8 DTB | **Verified** |
| `adsp_region` (0xc00000 dynamic CMA) | used only by `qcom,msm-adsprpc-mem` (FastRPC remote heap) | not declared; FastRPC is a module and is not loaded | **Verified** not needed |
| IOMMU | the `qcom,lpass@3700000` PIL node has no `iommus` | kodiak node has none. TZ loads and authenticates; the AP SMMU is not involved | **Verified** |
| Power | CX/MX = `lcx.lvl`/`lmx.lvl` (L5B/L4B level) proxy votes | `power-domains` LCX/LMX via RPMh PD, proxy-dropped after handover | **Verified** equivalent |
| Interrupts and SMP2P | PDC 6 wdog, smp2p-adsp fatal/ready/handover/stop-ack | identical mapping in kodiak | **Verified** |
| QMP, IPCC, SMEM | `qcom,signal-aop`, IPCC mbox, SMEM 423 crash reason | `qcom,qmp = <&aoss_qmp>`, IPCC LPASS, `crash_reason_smem` 423 | **Verified** |
| SSR and sysmon | sysmon id 1, SSCTL 0x14 | `sysmon_name` adsp, `ssctl_id` 0x14 (built in) | **Verified** |
| Charger domain | `qcom,pmic_glink` with `msm/adsp/charger_pd`, Motorola `qti-glink-charger` | pd-mapper serves `charger_pd`; no `pmic-glink` client | By design |
| Shutdown | Android stops subsystems | `qcom_q6v5_pas` has no `.shutdown`. `poweroff -f` and the thermal path end in PSCI SYSTEM_OFF/RESET, which power the whole SoC down | **Assumption**: no AP stop is needed. The ADSP's PMIC writes persist until the next boot reprograms them |

**Charging behaviour.** **Inaccessible** offline:
- Before start, the PM7325B charger runs on its boot-loader configuration,
  as on every Phase 8 boot so far.
- After start, `charger_pd` runs its own policy (JEITA, input limits) without
  the AP's Motorola profile ("SB18D10749"). It may therefore pick firmware
  defaults.
- The result reports charging only from the existing read-only VADC rows.
  Nothing on the AP changes charging.
## 7. Risks and gates before any boot

- **USB console.** The charger firmware controls PM7325B Type-C, APSD and
  input current. Starting it may renegotiate the port, rerun BC1.2 or drop
  ACM briefly. Start it only from the ACM shell with the visible console
  and the external timer running. If ACM is lost, use the existing recovery
  path and stop.
- **Charging policy.** It becomes stock ADSP policy, as under Android. No AP
  battmgr client exists, so firmware defaults apply. Behaviour without an
  AP client is **Inaccessible**.
- **Safe return** (r1 wording; downgraded to **Assumption** in
  [§9e](#9e-return-to-android-pmic-state-and-charging)). Linux writes nothing
  to the PMIC. Android's own ADSP sets its intended state on every boot. A warm reset leaves whatever state the
  ADSP chose, which Android then re-establishes. This is safer than the
  refused AP write.
- Linux-side consumers stay minimal. `QCOM_APR=y` was already in 5H, so the
  APR bus binds the ADSP `apr` edge. Its q6core and q6afe children
  (`SND_SOC_QDSP6=m`) and fastrpc (`=m`) stay unbound, because the RAM image
  loads no modules.
- A crash or restart in the ADSP aborts the evidence (the parser refuses it).
  The kernel 60000 critical trip and the 5 s forced power-off remain.

Open gates:
- independent host review
- recovery-plan §7 and readiness
- the owner's read-only 17-8-2 copy, its `inspect` PASS and `pin`
- a clean committed-tree `check-phase8.sh` ADSP run, then
  `phase8-adsp-pin.sh RUN` (writes `p8-1t-adsp.inputs`)
- independent operation review
- fresh written owner approval naming the exact image and the single
  `berlna-adsp-start` run

## 8. Reading the result

```sh
python3 -I scripts/host/phase8-adsp-result.py SAVED_LOG
```

| Result | Meaning |
|---|---|
| `0x389 write_ee=N` (N ≠ 0) sharing its EE with charger-domain SID 3 peripherals, ADSP up once, one change to `type=10 subtype=11 mode=00 pull=05 enable=80` after up, two later codes in 5511–11088 | Supports the hypothesis. Then confirm chg-skin moves with its peers over several minutes. Thermal clearance and an r2 admission window (rows after a verified change only) are separate reviewed steps |
| ADSP up, no change | Hypothesis not supported. Next: an external surface trace and an Android-side read of the pin through an owner-approved method |
| Any other new state, a change before up, or a crash | Stop and review. No admission |

## Pinning after the owner's copy

1. `python3 -I scripts/host/adsp-firmware.py inspect` / `compare` / `pin --release 17-8-2`
   on `../denial-berlna-out/firmware-adsp/17-8-2`
2. commit, then `TMPDIR=/var/tmp PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh`
3. `scripts/host/phase8-adsp-pin.sh RUN REV` (clean run only), producing a new
   `phase8-initramfs/display-adsp-REV` and `kernel/phase8/p8-1t-adsp.inputs`
   (an earlier committed revision is replaced in Git only; its run and
   initramfs directories stay)
4. `tests/check-phase8-adc.sh --adsp 17-8-2 ../denial-berlna-out/firmware-adsp/17-8-2`,
   `tests/check-phase8-package-cmdline.sh RUN ../denial-berlna-out/phase8-initramfs/display-adsp-REV`
   and `tests/check-phase8-package-variant.sh P8_1_RUN P8_1T_RUN RUN`
5. independent review, then a signed review record. Only then
   `P8_VARIANT=p8-1t-adsp phase8-package.sh package`.

No device operation, CI, signing or packaging was performed.

## 9. Revision 2 (after the r1 independent review)

Host only. Each r1 finding and its r2 correction. The candidate packet is
[phase-8-p8-1t-adsp-r2-candidate.md](phase-8-p8-1t-adsp-r2-candidate.md).

### 9a. Identity

**Verified** in pinned Perpetua `0c4e7e76`: the DTB's `qcom,sc7280-adsp-pas`
selects `sm8350_adsp_resource` (`qcom_q6v5_pas.c:2029`, `1203–1216`), whose
`sysmon_name` `adsp` is passed to `devm_rproc_alloc` (`:932`). sysfs `name`
and the "remote processor %s is now up" line use that name
(`remoteproc_core.c:1318`). The rproc device's parent is the platform device
(`remoteproc_core.c:2519`), which sysfs exposes as the class device's
`device` link.

[berlna-adsp-start](../tools/adsp/berlna-adsp-start) now treats every
remoteproc that is named `adsp` **or** whose parent is
`3700000.remoteproc` as an ADSP candidate. It requires exactly one, and
that one must have name `adsp`, parent `3700000.remoteproc`, driver
`qcom_q6v5_pas` and compatible `qcom,sc7280-adsp-pas`. It still checks the
firmware name, offline state and the manifest. The parser accepts only
`remote processor adsp is now up` and refuses any other processor's up line,
including the r1 string.

### 9b. Manual-only start

**Verified** in the same source: PAS sets `auto_boot = true` for this table,
and `rproc_add` then calls `request_firmware_nowait`, whose callback runs
`rproc_boot` even without firmware (`remoteproc_core.c:1672–1703`, `2351`).
Recovery is enabled by default and runs from the crash worker
(`:1917`). In-kernel `rproc_boot` callers in the pinned tree are sysfs
`state`, the remoteproc character device and unrelated SoC drivers.

- [0005-berlna-adsp-manual-start.patch](../kernel/phase8/0005-berlna-adsp-manual-start.patch),
  in the ADSP variant only, sets `auto_boot = false` and
  `recovery_disabled = true` for `qcom,sc7280-adsp-pas` before
  `rproc_add`. No firmware request or boot work is ever queued at probe.
  It logs `BERLNA-ADSP manual start only: auto_boot=0 recovery=disabled`.
  `check-phase8.sh` requires that string in the ADSP Image and in no other
  variant.
- The helper's read-only checks write nothing. It then claims the attempt
  atomically (`mkdir /run/berlna-adsp-attempt`). After the claim, every
  failure is terminal for the boot: the claim stays and nothing retries.
- It writes `recovery=disabled` and reads it back **before** any firmware
  is visible. It refuses outright if recovery is not already disabled at
  probe, which shows a kernel without 0005.
- It publishes the segments by renaming a verified private directory, then
  `adsp.mdt` last by rename. It verifies the published set.
- It writes `start` once, from a background writer. A deadline of 30 s,
  counted from before the write, also bounds a write that never returns.
  `running` counts only if the write returned success. `crashed`, any other
  state, a failed write or a blocked write are terminal (exit 3 or 4).
- **Verified limit.** PAS waits 5 s for the ready interrupt. On timeout it
  calls `qcom_pas_shutdown` and does not check the result
  (`qcom_q6v5_pas.c:363–367`). A failed start therefore cannot establish a
  safe PMIC state. The helper says so and stops. No stop or restart.

### 9c. Result parser

See the module docstring in
[phase8-adsp-result.py](../scripts/host/phase8-adsp-result.py). Every
evidence line needs a kernel stamp. File order must be time order, and a
duplicated line is refused. The ownership table must be one header on one
bus, followed by a block of rows in increasing PPID order with distinct APIDs
and a later line. A supporting verdict needs that table, the 0005 line, the
baseline, valid pre-start `0x34b` codes and exactly one expected change
after up, then two following codes. The order must be
`pre-start < up < change < after1 < after2`. Pre-start codes must lie
outside 5511–11088 and both later codes inside it. A shared write EE is
reported as a correlation only. "No change" is not proof of absence,
because the watch samples only at `0x34b` conversions.

Both r1 false positives are fixtures. On the r1 fixture with the
kernel's up string, `good[-5:]` (no table) and
`good[:-3] + good[-2:] + good[-3:-2]` (change after its samples) are both
refused, and so are the same constructions on the r2 fixture.

### 9d. Packaging regression

[check-phase8-package-variant.sh](../tests/check-phase8-package-variant.sh)
now runs `phase8-package.sh` with `OUT_DIR` set to a private scratch tree.
That tree holds copies of the pinned inputs and `mkimage`, a seeded
"existing" package and a seeded `.partial` directory. Every real
`UNSAFE-chainload-phase8-*` tree is fingerprinted before and after each
call. Signed wrong-variant records come from a throwaway key and must be
refused: P8-1→P8-1T, P8-1T→P8-1, ADSP r1→current ADSP pins and
GPIO→ADSP. **Not exercised:** a record for the exact outputs, which
would pass the record gate and reach `mkbootimg`. That is real packaging
and is not authorized. The `$pkg exists` guard therefore remains verified
by source review only.

### 9e. Return to Android, PMIC state and charging

| Question | Finding | Label |
|---|---|---|
| Does Android stop the ADSP before reset? | Motorola `msm_subsystem_restart.c` only suppresses SSR during `SYSTEM_RESTART`/`SYSTEM_POWER_OFF` (lines 693, 960, 1093). No reboot notifier there or in `subsys-pil-tz.c` shuts subsystems down. | **Verified** for these two files only. Userspace or other paths are **Inaccessible** |
| Does Android tell the ADSP it is going down? | Yes. `qti_battery_charger.c:1910–1940` registers a reboot notifier (priority 255) that sends `BC_SHUTDOWN_NOTIFY` over PMIC GLINK. On power-off with `ship_mode_en`, it also requests PMIC ship mode. | **Verified** (Motorola `78c86034`) |
| Does Linux r2 do the same? | No. There is no `pmic_glink` client, so the ADSP gets no shutdown notification, and PAS has no `.shutdown`. What `charger_pd` does without it is unknown. | **Verified** absence. Effect **Inaccessible** |
| Who selects warm or hard PMIC reset? | Android's `msm-poweroff.c:399–432` would choose through `qpnp_pon_system_pwr_off`. The stock effective DT, however, has its only `qcom,system-reset` PON (`pon_pbs@800`) disabled, so that call returns `-ENODEV` (`qpnp-power-on.c:721`). The grep found no `qcom,pshold` restart node. Mainline `qcom-pon.c` registers only reboot-mode. On this phone neither kernel appears to program the reset type, which is left to firmware. | **Verified** in the sources and stock DT. The resulting reset type is **Inaccessible** |
| Does a reset return PM7325B GPIO and charger registers to defaults? | No PMIC register or PBS documentation is available. | **Inaccessible** |
| Indirect evidence | The ninth and tenth boots read GPIO2 `pull=04` at 0.34 s after Android had run with its ADSP. **If** Android's ADSP sets `pull=05` (the hypothesis under test), that setting did not survive the reset into the bootloader. This would say nothing about current limits, JEITA or Type-C state. | **Assumption**, conditional on the unproven hypothesis |
| Does Android re-establish ADSP state on its next boot? | Android loads the same 17-8-2 ADSP at every boot, and `battmgr` initializes its domain then. Whether it rewrites every register that an earlier ADSP session left set is unknown. | **Assumption** |
| Charging without the Android client | The stock ADSP charger runs its own policy without `qti_battery_charger` and `mmi_charger`, and without the Motorola profile (`SB18D10749`). Limits, JEITA and Type-C role are firmware defaults. Linux reads only VADC rows and writes nothing. Type-C/APSD renegotiation could drop ACM. | **Inaccessible**. No charging-safety claim |

**Consequences (gates unchanged or tightened, none relaxed).**
- Nothing above guarantees that returning to Android restores
  ADSP-configured PMIC state. The safe-return claim of §7 ("Android's own
  ADSP sets its intended state on every boot") is downgraded to
  **Assumption**.
- Recovery §7 stays open. Before any ADSP trial the owner needs:
  - a reviewed loss-of-console and forced-reset plan;
  - external time and thermal limits;
  - after the trial, confirmation of a normal Android return, unchanged
    slot A and vbmeta, USB online, battery temperature, and charging
    current sign and magnitude compared with the A/B/A2 captures in
    [phase-8-charging-path.md](phase-8-charging-path.md).
- No slot change. Separate operation reviews and fresh owner approval are
  required.
