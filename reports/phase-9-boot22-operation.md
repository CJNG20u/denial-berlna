# Boot #22 · conditional operation record

**Status: NOT EXECUTED.** The package is verified, but current physical
preflight is not recorded. This document provides no executable device
command line and grants no authorization beyond the owner's existing
conditional approval.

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

**Risk acknowledgment still outstanding:** the approval message does not
explicitly acknowledge that (a) UFS/controller initialization may have
side effects despite read-only block access, (b) event monitoring is
incomplete, (c) no physical entry-array contents or userdata offset are
known, and (d) full Android restoration and recovery after ABL loss remain
NO-GO. The owner must confirm awareness of these disclosed limitations before
execution. This is a risk acknowledgment/preflight gate, not a request for a
second approval of the same operation.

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

## Preconditions still to be completed

**Inaccessible / not performed by the lead:** fresh owner-side read-only
preflight confirming device/build identity, unlocked/orange state, slot A,
unchanged vbmeta, battery health and temperature, known-good cable, and
monitoring setup. The owner must report the result without committing raw
device logs. No ADB reboot, root, pstore, or other out-of-scope device action
is included.

Before any operation, retain exclusive host control; invoke the packaged
monitor from its `monitor/` directory with Python assertions enabled; confirm
the packaged classifier is imported; arm private ACM and host USB capture;
and have the owner present with physical power-key recovery available.

The planned entry is owner-operated bootloader mode followed by the single
RAM-only transfer of the named wrapper. On inventory, refusal, or abort, the
packaged monitor requests Linux return over the ACM diagnostic shell. If no
verified Linux console is available, the monitor sends no reboot request and
the owner uses the physical power key. No ADB reboot, root, or pstore action
is included. This return path is part of the one approved temporary trial;
it does not authorize retries or additional device commands.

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

No partition-content read, mount, slot change, flash, erase, format, write,
installation, or repair is authorized. The owner’s approval is conditional:
if preflight, monitoring, recovery, or review conditions fail, do not boot.
