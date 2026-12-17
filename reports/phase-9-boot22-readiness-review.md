# Boot #22 · independent readiness review

## Review identity and disposition

- **Reviewer/model:** Kimi K3.1 Pro, `opencode-go/kimi-k3.1-pro`
- **Session:** separate model-specific OpenCode agent session
  `ses_d7dde8326ffet8Hi8lHOzFreJl`
- **Reviewed repository checkpoint:** `863ddc9fe4898879eb6fccc45c047d5c1f178643`
- **Host-packaging source review:** `7b23a987a82d0dc19e1b24d6e9ff526f091e4901`
- **Mode:** independent and read-only; no files, keys, packages, or device
  state changed.

**Disposition: READY TO REQUEST OWNER APPROVAL.** This is not boot approval,
execution authorization, or a GO to execute. The review found that the
recovery documentation was internally inconsistent and that physical
preflight and risk controls must still be completed before any boot.

## Exact operation reviewed

One temporary RAM-only diagnostic boot on Motorola Edge (2021) XT2141-2
RETUS, codename `berlna`, to attempt bounded read-only GPT inventory and
immediate return:

- Wrapper `chainload-phase9-discovery-r5-UNSAFE.img`, 29,609,984 bytes,
  SHA-256 `a271057658dd638bef3e22eff1ab19468f1e9c26dcfb65d5236640d38a7c59a6`
- FIT SHA-256
  `bc6bcc11cb139abd2bbf337df8f046bedc62f2bc93adb44783f887f0d3c1d209`
- Monitor SHA-256
  `e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871`
- Classifier SHA-256
  `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708`

Out of scope: retry, flashing, erasing, formatting, slot change, installation,
repair, filesystem mount, partition-content read, or intended partition or
userdata write. Linux disk letters do not identify physical write targets.
The reviewer expressly did not authorize any physical operation.

## Recovery-readiness finding

**Verified:** the blanket opening `NO-GO to ... any experimental boot` in
`docs/recovery-readiness.md` conflicted with its later, more specific
assessment separating RAM-only return evidence from full restore readiness.
`docs/recovery-plan.md` §7 and the Phase 4/5 first-boot documents also retained
historical, broader wording.

**Verified from reports:** boots #18–21 returned to Android on slot A with
matching vbmeta records. Boot #18 needed owner power-key recovery after
U-Boot fatal 56; #19–21 returned after monitored Linux refusal/result. Boot
#21 validated two GPT headers on the first physical disk, but stopped before
either entry array. No partition modification was reported.

**Disposition:** these trials provide evidence of prior return, not a
guarantee for #22, not evidence of full restore, and not proof of zero UFS or
controller side effects. Full restore and permanent modifications remain
**NO-GO** because the exact installed-build boot, current `super`,
device-unique data, and trusted blankflash/recovery path remain missing.

## Residual hazards and required controls

- A read-only disk policy does not prove a side-effect-free UFS probe:
  device initialization and controller behavior may change internal state.
- Event filtering and asynchronous delivery leave incomplete coverage.
  Any unexpected storage event, missing/altered member of the reviewed
  35-denial sequence, collector gap, additional storage error, filesystem
  activity, writable node, warning, SMMU fault, or console loss requires
  immediate return and rejection of the result.
- Use the **packaged** monitor and classifier from the package's `monitor/`
  directory, with Python assertions enabled. Verify the import resolves to
  the packaged sibling classifier; do not silently fall back to a repository
  copy. Use the reviewed monotonic fastboot-disconnect baseline.
- Maintain exclusive host control. Arm private ACM and host USB monitoring
  before bootloader entry. The monitor has a 20-second handoff window, a
  55-second return target after handoff, and a 60-second operator deadline;
  these are limits, not guaranteed kernel I/O completion times.
- Require the reviewed cool gate (charger ≤30.5 °C, XO ≤30.0 °C), battery
  above 60% and below 40 °C, all eight thermal zones, the GPU/rising-
  temperature checks, and the reviewed ADC bounds. PM7325 `37000` is an
  alarm sentinel. Owner must be present and able to use the physical
  power-key recovery.
- Return immediately on inventory, refusal, or abort. No peripheral
  troubleshooting, retry, or extension. Replay the complete retained
  capture after return before accepting any result.
- Confirm Android completion, identity, slot, vbmeta, battery and health
  after return. Any extra ADB reboot, root/pstore access, or other device
  action is outside this scope.

## Owner authorization and remaining gate

The owner has supplied this written **conditional approval** in the current
session: one temporary RAM-only boot #22 on XT2141-2 using the exact wrapper
SHA-256 above for read-only GPT inventory, conditional on Kimi readiness and
the recovery gate being satisfied; no permanent flashing or storage writes.
Do not request a duplicate approval for this exact operation.

The owner approval does not override the remaining execution conditions:

1. Reconcile the recovery-readiness, recovery-plan, and historical first-boot
   documents so they distinguish this RAM-only scope from full restoration
   and modifying operations.
2. Record current owner-side preflight results: device/build identity,
   unlocked/orange state, slot A, unchanged vbmeta, healthy battery and
   temperature, cable, host monitoring, and recovery readiness. No such
   physical preflight was performed by this review or the lead.
3. Use the exact packaged monitor/classifier, limits, and abort rules above.
4. Preserve the owner’s approval as conditional on Kimi’s readiness review
   and the scoped recovery gate. If any condition fails, do not boot.

The Kimi disposition is **ready to request owner approval**, not an execution
GO. The owner’s conditional approval is recorded; execution remains blocked
until the documentation and current preflight conditions are satisfied.

## Follow-up documentation review

- **Reviewer/model:** Kimi K3.1 Pro, `opencode-go/kimi-k3.1-pro`
- **Session:** `ses_d7dc662e2ffeqp70fJyjQpHWwg`
- **Reviewed commit:** `6e71c54f96b400f66973f26ec37c1f830e9fdb18`
- **Disposition:** **Documentation reconciliation PASS** for the existing
  conditional owner approval. No files or device state changed; no device
  commands were run.

Kimi confirmed the Phase 9 physical outcomes are distinguished correctly:
#19 was a monitored abort after an unrecognized storage event with no
inventory/refusal marker; #20 was `P9-REFUSED`; #21 was `table-location`
after header validation and before entry-array reads. The stale Phase 4/5
first-boot documents are clearly quarantined as historical, and the risk
assessment now records physical Phase 9 discovery without implying complete
inventory.

**This is documentation readiness only**, not physical preflight or execution
GO. Full restore, ABL-loss recovery and permanent modifications remain
**NO-GO**. Current owner-side preflight and monitoring setup still must pass;
the owner's existing conditional approval is not repeated or expanded.
