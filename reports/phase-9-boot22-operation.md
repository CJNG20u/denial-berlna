# Boot #22 · conditional operation record

**Status: EXECUTED ONCE; no retry.** The reviewed r5 wrapper was booted once
under the owner's conditional approval. See
[`phase-9-boot22.md`](phase-9-boot22.md) for the read-only preflight, refusal,
capture replay, and Android return verification. This document provides no
executable device command line and grants no authorization for another
operation.

## Operation identity

- **Device:** Motorola Edge (2021), XT2141-2 RETUS, `berlna`
- **Operation:** one temporary RAM-only diagnostic boot to attempt bounded,
  read-only GPT inventory and immediate return
- **Wrapper:** `chainload-phase9-discovery-r5-UNSAFE.img`
- **Size:** 29,609,984 bytes
- **SHA-256:** `a271057658dd638bef3e22eff1ab19468f1e9c26dcfb65d5236640d38a7c59a6`
- **FIT SHA-256:** `bc6bcc11cb139abd2bbf337df8f046bedc62f2bc93adb44783f887f0d3c1d209`
- **Owner review-record SHA-256:**
  `c9a130b9a1912ca3ab4071e0c0579443449cc6924da531e7bf1ba796b24409ee`
- **Monitor SHA-256:**
  `e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871`
- **Classifier SHA-256:**
  `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708`

## Authorization and review

**Verified:** the owner signature over the eleven-digest host-packaging
record passed `scripts/host/review-record.py`. That record authorizes host
packaging only and does not authorize device access.

**Verified:** Kimi K3.1 Pro independently returned **READY TO REQUEST OWNER
APPROVAL** for this exact operation. It did not authorize execution. See
[the readiness review](phase-9-boot22-readiness-review.md).

**Owner conditional approval (current session):** the owner explicitly
approved one temporary RAM-only boot of the exact wrapper above on XT2141-2
for read-only GPT inventory, conditional on Kimi readiness and the recovery
gate being satisfied. The owner also stated that no permanent flashing or
storage writes are authorized. Do not request duplicate approval for this
same operation.

**Verified owner risk acknowledgment:** the owner has acknowledged the
listed residual risks, explicitly including failed recovery and UFS
controller state changes. The acknowledged scope also includes incomplete
event monitoring, unknown physical entry-array contents/userdata offset, and
full Android restoration and recovery after ABL loss remaining NO-GO. This
acknowledgment is not a new approval and does not expand the operation scope.

## Recovery decision

The former blanket `NO-GO to any experimental boot` wording was too broad
for the distinct RAM-only trial scope, given verified returns after boots
#18–21. It is corrected in
[`recovery-readiness.md`](../docs/recovery-readiness.md) and
[`recovery-plan.md`](../docs/recovery-plan.md):

- Prior returns evidence the path but do not guarantee the next return.
- UFS initialization/controller effects and incomplete event coverage remain
  residual risks.
- Full restore, permanent writes, and recovery after ABL loss remain
  **NO-GO**: exact installed-build boot, current `super`, device-unique data,
  and trusted blankflash/recovery are missing.
- This operation cannot establish physical partition identity for later
  writes or a userdata offset.

The Phase 4/5 checklist, procedure, and executable runbook are explicitly
historical; their generic artifact and timing text must not be used for this
operation.

## Physical result

See the detailed [boot #22 result](phase-9-boot22.md). The monitor observed
Linux handoff and one `P9-REFUSED` on the first enumerated LUN at
`stage=entry index=3`; it returned via the reviewed ACM path with
`RETURN storage abort`. Source order establishes that this stage follows both
entry-array reads and their mirror/CRC checks. The output does not identify
which entry predicate failed. No full inventory or userdata offset was
produced; the inventory result is rejected.

The complete ACM replay contained all 35 expected UFS denials and no extra
monitored storage error, warning, or collector-gap signature. No Linux
thermal sample arrived before the immediate refusal return. The logger was
stopped after return and capture replay; its host process received SIGTERM.
No retry was attempted.

## Preflight and return verification

**Verified read-only preflight:** device/build, unlocked/orange, slot A,
vbmeta baseline, HAB values, Android complete, battery health/level/temp,
and direct Android thermal cool gate all passed. The owner confirmed physical
presence and a known-good cable. The host monitor/classifier import, Python
assertions, package hashes, and no-conflicting-serial-consumer checks passed.
Raw output remains outside the repository.

**Verified post-return:** Android completed on the expected device/build,
slot A and vbmeta matched the private baseline, battery health was good and
charging. No device ID or vbmeta digest is recorded.

The Linux monitor required eight thermal zones and did not receive a thermal
sample before the refusal. That missing Linux-session evidence is recorded;
the monitor returned immediately and did not accept the inventory.

## Limits and immediate abort

- Cool gate: charger ≤30.5 °C and XO ≤30.0 °C.
- Battery above 60%, below 40 °C, and healthy.
- Eight thermal zones required; preserve the reviewed GPU, rising-temperature,
  ADC, and PM7325 sentinel checks.
- 20-second handoff window; target return by 55 seconds after handoff;
  operator deadline 60 seconds. These are limits, not guarantees against
  uninterruptible I/O.
- The packaged monitor's `reboot -f` request is sent only over the reviewed
  ACM diagnostic channel after a result or abort. Do not substitute an ADB
  reboot or an unreviewed host-side reboot action.
- One attempt only. Immediate return on inventory, refusal, unexpected
  storage event, incomplete/altered denial sequence, capture gap, additional
  error, filesystem activity, writable node, thermal/battery violation,
  warning, SMMU fault, or console loss. No retry or peripheral troubleshooting.
- After return, replay the full capture before accepting inventory and verify
  Android completion, identity, slot, vbmeta, battery and health.

The only partition-level reads were the bounded GPT metadata arrays for the
requested inventory; no partition payload was read or mounted. No slot change,
flash, erase, format, write, installation, or repair was authorized. The
owner's one-boot approval is spent; any later physical attempt needs new
independent review and exact owner approval.
