# P8-1T-ADSP r2 · Independent review packet

**Pending independent review (Codex). Physical boot, packaging, manual
start and graphics are NO-GO.**

r2 answers every finding of the
[r1 independent review](phase-8-p8-1t-adsp-independent-review.md).
The question and the evidence-only design are unchanged from
[r1](phase-8-p8-1t-adsp-candidate.md). The question is whether the phone's
own 17-8-2 ADSP charger firmware (the likely GPIO2 write owner) removes the
10 µA sink and restores normal `chg-skin` codes. KMS stays refused in this
boot by the unchanged `admit-adc` history rule.

Background and the full r2 rationale are in
[phase-8-adsp-ownership.md §9](phase-8-adsp-ownership.md#9-revision-2-after-the-r1-independent-review).

## Findings and their correction

| r1 finding | r2 correction | Where |
|---|---|---|
| 1. Helper and parser expect `3700000.remoteproc`. The kernel names the processor `adsp` | Exactly one ADSP candidate, matched by name **or** parent. It must be name `adsp`, parent `3700000.remoteproc`, driver `qcom_q6v5_pas`, compatible `qcom,sc7280-adsp-pas`. The parser accepts only `remote processor adsp is now up` and refuses any other name. The fixtures use the kernel's exact strings | [berlna-adsp-start](../tools/adsp/berlna-adsp-start), [phase8-adsp-result.py](../scripts/host/phase8-adsp-result.py) |
| 2. PAS auto-boot on; offline proves nothing; MDT published before recovery is verified; the claim is not atomic; the write is unbounded | [0005](../kernel/phase8/0005-berlna-adsp-manual-start.patch) sets `auto_boot = false` and `recovery_disabled = true` before `rproc_add`, so nothing is queued at probe. The helper then: refuses unless recovery is already disabled; claims the attempt with `mkdir`; writes and verifies recovery before any firmware is visible; publishes segments, then `adsp.mdt` last, by rename; writes `start` once in the background under an independent 30 s deadline. After the claim every failure is terminal and nothing is retried | 0005, helper, [check-phase8.sh](../tests/check-phase8.sh) |
| 3. Parser false positives (`good[-5:]`, reordered change) | Every evidence line must be stamped, in time order and not duplicated. The ownership table must be complete: one header, one bus, increasing PPIDs, distinct APIDs, not cut off. The 0005 line is required. A supporting verdict also needs valid pre-start codes outside 5511–11088 and `up < change < after1 < after2`, with both later codes inside. Both r1 constructions are regression fixtures | [check-phase8-adsp-log.py](../tests/check-phase8-adsp-log.py) |
| Packaging test omitted | [check-phase8-package-variant.sh](../tests/check-phase8-package-variant.sh) runs in an isolated `OUT_DIR` with seeded existing and `.partial` packages, fingerprints the real ones, and refuses four signed wrong-variant records, including ADSP r1 → r2 and GPIO → ADSP. Run in full | test |
| Return and charging unresolved | Investigated. The safe-return claim is downgraded to **Assumption**, and the gates are unchanged ([§9e](phase-8-adsp-ownership.md#9e-return-to-android-pmic-state-and-charging)) | report |

## Frozen inputs

**Pins:** [kernel/phase8/p8-1t-adsp.inputs](../kernel/phase8/p8-1t-adsp.inputs)
(SHA-256 `29d89414954f289e051d86c47a5a46a9e0577fd9f30e1ee4b8eae0d3e7111747`).

**Build:** source commit `cd6fec2cbdf2f3e3c5fbcb8ad667318391142212`, clean tree
(`repo_changes=0`). Run `20261216T161206Z-cd6fec2cbdf2-thermal-adsp`,
`verdict=PASS`, Image built in 407 s. The run manifest `SHA256SUMS` is
`56ca42ab3c70fcf7016e2f6dd1bc2c5e821c798c296e19b42c6f7b44507978be`.
`TMPDIR=/var/tmp`.

| Input | SHA-256 | Note |
|---|---|---|
| Image | `205f8c570f0b85773eeabf1a99b1e0eb3fc1991409d684f3a1db914f581e0145` | masked `38a9b6588f4dc02524284b6cd79ffe6eaab3fe0c785738b0481cbb057ccacc71`. Differs from r1 by 0005 only: the kernel config is byte-identical to r1, and `System.map` differs only in the PAS initcall's line-number suffix and one linker erratum veneer. The 0005 string is present (r1: absent) |
| DTB `display-thermal-adsp` | `66d6134d66cd6b279bb7e2d39d0294695123f4528dd106f0629c36f67984f519` | unchanged from r1 (= `display-thermal` `daf2c522…` + ADSP `status`/`firmware-name`) |
| initramfs `display-adsp-r2` | `2cc5df00a5e082e4f315110db71de0f37e36d0a1827db4c3a4fdb88fe4ba6b19` | r1 layout with the r2 helper (`73232a63…`). The archive `MANIFEST` is `924a5269…`. Rebuilt independently to the same digest |
| U-Boot, config, control DTB, ABL FDT | unchanged 5H / Phase 3.6 pins | `0f403ed2…`, `cd47e171…`, `7e638842…`, `e7a1b574…` |
| cmdline `p8-1t-adsp.cmdline` | `b10ac1100cdb1df611a8812a993ed470882f69bd4c730651e70270318712cdb1` | unchanged |
| derived `payload.dtb` | `09507bae094018b4e52e251356c26041e7f668374d598f2817a00f0e3374fc03` | unchanged (same DTB and cmdline) |
| derived `kernel.gz` | `15ff90e730cfc9299e5f0b0802de9cbeb096f351bb73b7f014c43010fa44799c` | |
| derived `payload.itb` | `b096e813578e1039e0d5e0ab5f42a84a2f989acfd6d8555e5ab6440be9e16a3a` | |

Reviewed sources at `cd6fec2`:

| File | SHA-256 |
|---|---|
| `kernel/phase8/0005-berlna-adsp-manual-start.patch` | `4972fb8961ba1bf1e309f2d3ba04d3584cd10d0aaf7a685c663d35a294e82493` (base `qcom_q6v5_pas.c` `69572506…`) |
| `tools/adsp/berlna-adsp-start` | `73232a63b0e16c346240aadf107452926a63d0b7285368882c0b3b809ed49262` (byte-identical in the initramfs) |
| `scripts/host/phase8-adsp-result.py` | `02ab34019291b04f60b65d7d9fda901d569e444f94951a0acc2442b0f5497781` |
| `tests/check-phase8-adsp-start.sh` | `3541657792f89b47b54e49a0b3e222ffee472d4b67d9c0772cd086799c624d7f` |
| `tests/check-phase8-adsp-log.py` | `61ce8707140bee4f4dfb28a6534bfc5f94c94be27ad78a1dc4c15a00032405b9` |
| `tests/check-phase8-package-variant.sh` | `1cf50cc62f0da85be31d7e5d20250bf4b6d0964a44dbcf3fc5dcd0f2aeb44a48` |
| `scripts/host/phase8-adsp-pin.sh` | `debd665665c5fda4eb7c192cc5b69a8e0b82f67fa6ec0ddf9ff3dfc7f0168661` |
| unchanged: 0004 watch, boot-watch filter, `adsp.config` | `2b25be88…`, `3afdea1f…`, `b91df7d5…` |

The exact 17-8-2 firmware is unchanged. Its 38 files match
[adsp-17-8-2.sha256](../tests/fixtures/adsp-17-8-2.sha256), and the staged
`MANIFEST` is that file. No firmware is in Git.

No review record exists for r2. The r1 draft `p8-1t-adsp-review-DRAFT`
(`fa91f24a…`) is superseded, and nothing touched it.

## What to review

The diff is `git diff 59197a0 cd6fec2 -- kernel tools scripts tests`
(10 files).

1. **0005.** It changes one file and adds only the `if` with two
   assignments and one `dev_info`. It sits after the table value and before
   `rproc_add`. `check-phase8-adsp.sh` checks the scope, the pinned base and
   the placement. `check-phase8.sh` checks the Image string in this variant
   and in no other.
2. **Helper ordering:** read-only checks, then `mkdir` claim, recovery
   write and readback, segment publication, `adsp.mdt` last, `start` under a
   deadline. Exit codes are 0 running, 1 refused (nothing written), 2
   terminal before start, 3 terminal after start, 4 write blocked at the
   deadline. Test-only hooks (`BERLNA_TEST_KERNEL`, `BERLNA_TEST_DEADLINE`)
   are honoured only when `BERLNA_ROOT` is non-empty. It is empty on the
   phone.
3. **Parser rules**: see its docstring and §9c.
4. **Isolation** of the packaging test, and the case it deliberately does
   not run (an exact-output record).

## Host checks (Verified, at cd6fec2 + these pins)

| Check | Result |
|---|---|
| `TMPDIR=/var/tmp PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1 tests/check-phase8.sh` | PASS, clean tree. DT mutation campaigns, ADSP DTB delta, schema, production config, 33-line config delta, 14 display suppliers in all five DTBs, 0005 present only here, display/touch/thermal DTB digests unchanged |
| `scripts/host/phase8-adsp-pin.sh RUN r2` | First derivation refused incomplete pins as designed. Final validate passed: 7 inputs, cmdline, payload delta = bootargs, FIT, placement contract, 3 derived digests. `display-adsp-r1` unchanged |
| Independent initramfs rebuild | `2cc5df00…` again, `MANIFEST` identical. Helper bytes = repository |
| `tests/check-phase8-adc.sh --adsp 17-8-2 …` | PASS. Two identical repacks, archive delta limited as in r1, nothing in `lib/firmware`, QEMU ARM64 guest admission including the ADSP refusals |
| `tests/check-phase8-adsp-start.sh` | PASS, **48 cases × 2 shells** (host `sh` and the initramfs busybox `63884c8e…` via qemu-user, applets only). Covers 4 concurrent calls (1 claim, 1 start, 3 refusals); failed, crashed, stuck-offline, unexpected-state and blocked starts (all terminal, one start, refused on repeat); recovery write refused or reverted (terminal, nothing published or started); 7 wrong states, r1 name, MPSS parent, missing parent, 3 duplicate identities, CDSP only, wrong driver, wrong compatible, wrong firmware name and 11 manifest and path cases (refused, nothing written). Mutations of the claim (`mkdir -p`) and a retry path were caught |
| `tests/check-phase8-adsp.sh` | PASS: 12 watch cases, the 0005 checks, 4 variant refusals, **61 log cases** (44 refused logs, both r1 false positives, ninth and tenth private logs refused), 10 firmware mutations, both releases re-verified |
| `adsp-firmware.py check --release 17-8-2` | PASS. 38 files, SHA-384 table, RSA-PSS, Root CA 723, production SM7325/OEM 02E8, span fits `0x86700000+0x2800000` |
| `tests/check-phase8-package-cmdline.sh RUN display-adsp-r2` | PASS. The pins validate; a wrong or duplicate pin, an outside path, a missing file and the default cmdline are refused |
| `tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2 20261216T031952Z-770dbdde7263-thermal RUN` | PASS, in full. Isolated validate for default, p8-1, p8-1t and p8-1t-adsp; 5 refusals; 4 signed wrong-variant records refused at the record gate; seeded and 4 real packages unchanged; nothing new in either tree |
| Cross-runs | ADSP r2 pins on the r1 run and GPIO pins on the r2 run are refused (image differs) |
| Existing variants | `validate` for p8-1, p8-1t, p8-1t-adc and p8-1t-gpio reproduces every pin. `check-phase8-adc.sh` (plain, `--gpio2`), `check-phase8-gpio.sh`, `check-phase8-guard.sh` and `check-phase8-charging.py` pass |
| `tests/check-phase8-thermal.sh` | PASS 5/5 after a harness fix in this commit. It failed 3 of 4 runs before: `git show | grep -q` under `pipefail` lost a SIGPIPE race. The checks now use `grep -c`. No thermal logic changed |
| Preservation | r1 run and r2 run `SHA256SUMS` verify; `display-adsp-r1` `SHA256SUMS` verify; draft `fa91f24a…` unchanged; the 4 `UNSAFE-chainload-phase8-*` packages unchanged |
| Privacy | `tests/privacy-scan.sh --staged` clean. The full-tree scan fails only on the pre-existing `reports/phase-7-screens/home.png` size rule (957749a, untouched). `git diff --check` flags only unified-diff context lines inside `.patch` files, as for the existing kernel patches |

No CI, signing, packaging, boot or device operation was performed.

## Unchanged protections

- Native display: the DTB is unchanged, as are the 14 suppliers, the panel
  command digest and the display/touch/thermal DTBs. Graphical execution
  stays prohibited: this boot is evidence-only, and the `admit-adc`
  full-history rule refuses KMS.
- USB ACM: the gadget config is equal to 5H, and there is no `pmic-glink`
  client. **Inaccessible:** runtime ACM continuity once the ADSP owns
  Type-C/APSD.
- Thermal: the DTB is byte-identical to r1, so every thermal zone is
  unchanged. Passive trips are at or below
  45000, critical at or below 60000, and the emergency power-off delay is
  5000 ms. Admission entry is 10240–40960, abort 45000, with the
  full-history rule. Nothing raises a threshold or substitutes a sample.

## Remaining blockers (in order)

1. **Independent host review of r2** (Codex): this packet.
2. **Recovery-plan §7 is NOT READY** and is not reconciled with
   [recovery-readiness](../docs/recovery-readiness.md). Exact `super`,
   device-unique backups and trusted blankflash are unavailable. Required
   before any ADSP trial:
   - a reviewed loss-of-console and forced-reset plan;
   - external time and thermal limits;
   - owner confirmation afterwards of a normal Android return, slot A and
     vbmeta unchanged, USB, battery temperature and charging compared
     with the A/B/A2 captures. No slot change.
3. **Return from an ADSP-configured PMIC state is unproven.** No sources
   establish that a reset or Android's next boot restores it. Android sends
   `BC_SHUTDOWN_NOTIFY`, and r2 cannot. The reset type is left to firmware.
   PMIC reset behaviour is **Inaccessible**.
4. **Charging under the stock ADSP without the AP client is Inaccessible**
   (no `SB18D10749` profile, firmware defaults). No charging-safety claim.
5. The exact-output `$pkg exists` guard is verified by source review only.
   Testing it would need an exact-digest signed record and is not
   authorized.
6. Owner signature of a review record, then `package`. **Not authorized.**
7. Independent operation review of the single boot and of the single
   `berlna-adsp-start` run, then fresh written owner approval naming the
   exact image and that one start.

## Recheck commands (host only)

```sh
R=20261216T161206Z-cd6fec2cbdf2-thermal-adsp
FW=../denial-berlna-out/firmware-adsp/17-8-2
export TMPDIR=/var/tmp
python3 -I scripts/host/adsp-firmware.py check --release 17-8-2 $FW
tests/check-phase8-adsp.sh
tests/check-phase8-adsp-start.sh
tests/check-phase8-adc.sh --adsp 17-8-2 $FW
tests/check-phase8-package-cmdline.sh $R ../denial-berlna-out/phase8-initramfs/display-adsp-r2
tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2 20261216T031952Z-770dbdde7263-thermal $R
P8_VARIANT=p8-1t-adsp scripts/host/phase8-package.sh validate $R
(cd ../denial-berlna-out/phase8-runs/$R && sha256sum -c SHA256SUMS)
```
