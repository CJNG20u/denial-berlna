# P8-1T-ADC r1 independent review

**Host packaging GO subject to owner signature and existing package checks.
Physical diagnostic boot NO-GO. Graphical execution NO-GO.**

Verified by Codex CLI against the clean 8d48b35 checkout with
`git diff 2b2a6c1 8d48b35`, kernel inputs 9242142 and the
[candidate evidence](phase-8-p8-1t-adc-candidate.md). No blocking
packaging defect found. No new build, simulation, CI, signature, package
or device operation.

## Verified

- Compared kernel/phase8/0001 and 0002 and berlna-adc-diag.h with
  [Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
  via git show. The SPMI core and GPIO driver confirm reference handling
  and 0x100 stride. Given the owner-reported SID 3 base 0x8800, the
  unregistered handle reads only 0x8904–05 and, after identification,
  0x8940/42/46. Parent lookup checks identity and SID 0. References
  balance, including null-safe put. Errors stop that read sequence
  without preventing IIO registration.
- The pre-registration ADC7 snapshot and first two locked attempts on
  044/144/146/34b preserve conversion results, timeout, fault and EOC
  checks. Only successful 34b samples trigger configuration readback.
- sha256sum -c passed for the candidate run manifest with digest
  1c4211ba50ef29910da2642c8c76d70a59d4c35b8e976da4ffd2d4cbd38633fb.
  cmp matched r2 (770dbdd) config and all four DTBs. Native DSI/refgen,
  45000 cooling, 60000 critical and 5000 ms emergency fallback remain.
  fdtget confirmed disabled UFS, GPU, eFuse and SPI13 on display-thermal.
  SCSI_UFSHCD is unset. No RAM root or USB network selection.
- In-memory newc comparison matched 397 common entries by content,
  mode, ownership and device numbers including init, boot-watch and
  poweroff. Emergency markers and ACM output remain best effort.
  Renderer content matched after relocation. Launcher matched admit-adc.
  One manual ACM attempt checks history, ADC, native display and five
  zones twice around confirmation. Runtime thermal failure or 45000
  triggers termination. Post-check requires 40960 or lower on board zones.
- SHA-256 matched seven files and newline-free cmdline. All eleven
  entries agree with the handoff and draft. For payload.dtb, kernel.gz
  and payload.itb the temporary bytes were discarded. Verification relies
  on frozen pins and two reported validation passes. phase8-package.sh
  rechecks all three, FIT contents and guarded placement before packaging.
  ABL FDT location remains subject to the runtime relocation guard.
- review-record.py parse and allowed-signers checks passed. The trusted
  owner identity verified the prior r2 signature with ssh-keygen -Y verify.
  Unsigned p8-1t-adc-review SHA-256
  `2999b3fada49e2fb8802de50ed31a7dd52cc05c47dc99801b1ef1a51e8070063`.

## Inaccessible and outstanding

Reconcile recovery-plan §7 with recovery-readiness before any trial.
Exact 17-8-2 stock boot, super and remaining restore material, unique
device backups and trusted fallback remain unresolved. Confirm current
baseline, rollback state, forced return, battery, cable, tools and data
backup. Require human and independent operation review and fresh owner
approval bound to the final v3 image hash.

GPIO bias and actual heat remain unknown. Require live evidence, resolved
thermal discrepancy, stable trend and separate owner review before KMS.
The launcher cannot authenticate root, prove ACM liveness or bound kernel
hangs. Retain the [manual abort rules](phase-8-kms-operation-review.md)
including the 45 s limit.
