# P8-1T-ADSP r1 independent review · 2026-12-16

Codex reviewed d3d5f10 and 59197a0, run
`20261216T153037Z-d3d5f10bd938-thermal-adsp`, against Perpetua
`0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`. Host-only review.

| Gate | Decision | Reason |
|---|---|---|
| Host packaging | **NO-GO** | The pinned helper cannot identify this kernel's ADSP. Replace the initramfs and refresh pins before review. |
| One temporary diagnostic boot | **NO-GO** | The experiment cannot answer its question. Recovery §7 remains open. |
| One manual ADSP start | **NO-GO** | Identity mismatch, startup ordering and unresolved charger and return risks. |
| Graphical execution | **NO-GO** | Evidence only. No trustworthy full thermal history established. |

## Findings for Claude

1. **Verified blocker.** The compiled DTB selects qcom,sc7280-adsp-pas.
   In drivers/remoteproc/qcom_q6v5_pas.c:2029,1203–1216,932 this maps to
   sm8350_adsp_resource and passes sysmon_name **adsp** to devm_rproc_alloc.
   remoteproc_core.c:2670,2532,1318 and remoteproc_sysfs.c name_show use
   that name for sysfs and “remote processor adsp is now up”.
   tools/adsp/berlna-adsp-start:33 and scripts/host/phase8-adsp-result.py:24
   expect the platform device name instead. Replayed the start fixture with
   only name changed to adsp. Result was “REFUSED: no 3700000.remoteproc”,
   state offline. Substituting the real up string in the positive log fixture
   produced “GPIO2 changed without the ADSP: another writer”.
   Require exactly one adsp, verify its platform parent separately through
   sysfs and retain the firmware and offline checks. Correct both fixtures
   and reject wrong parents. Recheck the archived helper, refresh affected
   initrd/FIT pins and replace the draft. No manual workaround.
2. **Verified ordering gaps.** PAS auto_boot is true. The absent firmware
   path and disabled user helper normally prevent probe startup. Even a null
   firmware callback invokes rproc_boot (remoteproc_core.c:1672–79).
   Offline alone does not prove that work has completed. The helper publishes
   the MDT before disabling and reading back recovery. Its existence check
   and marker creation are separate. **Assumption** that probe work always
   finishes first is unnecessary. Make auto-boot explicitly false for this
   target or establish completion before publication. Claim the attempt
   atomically, disable and verify recovery before exposing firmware, publish
   MDT last and test overlapping calls and failed recovery writes. Repin
   any changed kernel. The 30 s poll starts after synchronous state_store
   returns. It cannot bound that write. PAS waits 5 s for ready and requests
   shutdown on timeout without checking that shutdown result (lines 363–367).
   Treat failure, crash or loss of ACM as terminal with an independent
   deadline and no retry. A failed write cannot establish a safe PMIC state.
3. **Verified evidence defect.** In tests/check-phase8-adsp-log.py fixture
   terms, inspect(good[-5:]) and inspect(good[:-3]+good[-2:]+good[-3:-2])
   both returned “supports” in independent probes. Require a unique table
   and 0x389 row for positive evidence, valid timestamps and ordered baseline,
   up, change and two following samples. Test missing table, reordered and
   stale samples. Report correlation only. Nonzero write EE alone does not
   identify the writer. Sampling can miss transient changes. This parser
   does not authorize graphics.

## Independent checks

- **Verified** with adsp-firmware.py check, the saved owner fingerprint and
  listing, and direct DER comparison. T1RM33.1-110-17-8-2, no adsp2 listed,
  38 pinned split files, MDT reconstruction, SHA-384 table, RSA-PSS SHA-256,
  production SM7325/OEM 02E8 and Motorola Root CA 723. The exact root DER
  also occurs in the private slot-A ABL backup. The signed image spans
  [0x86700000,0x88f00000), exactly the no-map reservation ending at CDSP.
  **Inaccessible** independent proof of the original pull or Android's live
  selection. Release attribution relies on owner capture. The signature
  authenticates the firmware, not the Android release label.
- **Verified** by dtc diff against daf2c522… and pinned PAS and pd-mapper
  sources. Only ADSP status and firmware-name changed. No ADSP IOMMU
  property. PAS 1, XO, LCX/LMX, QMP, PDC/SMP2P interrupts, stop state,
  GLINK, lpass SSR and sysmon 0x14 match. SM7325 selects sc7280_domains
  including charger_pd. Other DSPs remain disabled. No PMIC GLINK client
  node. No PAS platform shutdown callback guarantees orderly stop on reset.
  **Inaccessible** actual TZ acceptance, service readiness and PMIC reset.
- **Verified** by 0004 review, Image strings, variant exclusions and watch
  harness. The AP watch reads 8940/42/46 and 8904 through normal SPMI
  access. No 0003 unbias path or ownership bypass found. Firmware effects
  remain **Inaccessible**. The 33-line config delta, 14 suppliers, unchanged
  display/USB DT, built-in ACM gadget and archive comparison preserve native
  display and shell setup. **Inaccessible** runtime continuity. Without
  Android's SB18D10749 profile, charge limits and thermal policy are unknown.
  Type-C/APSD renegotiation could remove ACM and observation together.
- **Verified** unchanged admit-adc and thermal DT. Five zones, 10240–40960
  entry for four thermistors, PM7325 sentinel 37000, history and ADC checks,
  abort at 45000, critical trips at or below 60000 and 5000 ms
  emergency delay. A recorded pre-start value near 59000 fails history
  even after normalization. This is conditional admission logic, not an
  unconditional graphics lock. Do not clear history or infer charging safety.
- **Verified** run INPUTS clean at d3d5f10, RESULT and final runner marker,
  sha256sum -c SHA256SUMS (manifest 4c4d23e5…), all eleven draft entries
  (draft fa91f24a…) against the pins, and phase8-package.sh validate,
  including placement and all three derived hashes. The archive assertions
  from check-phase8-adc.sh ran directly against display-r4 and the pinned
  display-adsp-r1. Helper, watch patch, manifest, every firmware byte and
  gate matched, no lib/firmware payload. Reran check-phase8-adsp.sh,
  check-phase8-adsp-start.sh and check-phase8-package-cmdline.sh successfully.
  Fixture limitations above apply. Build, QEMU, repacks and legacy positive
  validations are prior evidence only. No CI, signing, packaging or boot.
- **Verified partial coverage only.** Both ADSP/GPIO crossed validates
  refused at image comparison. The omitted check-phase8-package-variant.sh
  also checks default selection, invalid options, package-mode override
  rejection, a valid wrong-variant signature, no partial output and unchanged
  old package. It targets P8-1/T and requires an absent T directory.
  Source review confirms exclusive overrides, eleven expected digests before
  output and variant-specific paths. Early input failures cannot exercise
  signed-record rejection or prove output isolation. Parameterize the test
  for an isolated output tree and include ADSP with a foreign valid record
  in a separately authorized test. Preserve earlier packages.

## Return gate

**Verified** docs/recovery-plan.md §7 remains unreconciled with
docs/recovery-readiness.md. Exact super, device-unique backups and trusted
blankflash remain unavailable. Prior RAM returns do not test an ADSP-altered
PMIC. **Assumption** that reset and Android restore charger state remains
unproven. Require a reviewed loss-of-console and forced-reset plan, external
time and thermal limits, and owner confirmation of normal Android return,
unchanged slot A and vbmeta, USB, battery temperature and charge behavior
before further trials. No slot change. Separate operation reviews and fresh
owner approvals remain required. The unsigned draft is superseded for review
purposes and was left untouched.
