# Boot #23 · r6 operation plan (not authorized)

**Status: PLAN ONLY — NOT AUTHORIZED.** The owner explicitly stated that no
physical boot or permanent storage write is authorized yet. This record
contains no executable device command. Boot #22's one-boot approval is spent
and does not transfer to r6.

## Proposed scope

One temporary RAM-only diagnostic boot on Motorola Edge (2021), XT2141-2
RETUS, codename `berlna`, using the separately reviewed r6 package:

- Wrapper: `chainload-phase9-discovery-r6-UNSAFE.img`
- Size: 29,609,984 bytes
- SHA-256: `e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072`
- FIT SHA-256: `3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6`
- Monitor SHA-256: `e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871`
- Classifier SHA-256: `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708`

Purpose: bounded, read-only GPT inventory. No retry, flashing, erasing,
formatting, slot change, filesystem mount, partition-payload read,
installation, repair, or intended storage write. No disk letter may be used
to infer a physical write target.

## r6 change relevant to this trial

The r6 inspector treats zero `PartitionTypeGUID` entries as unused per UEFI
2.10 §5.3.3, even if stale bytes remain in other unused fields. It accepts a
structurally valid empty partition name but still requires exact Motorola
reference labels before accepting inventory. Unique GUID, range, mirror, CRC,
overlap, count, transport, block-read-only and sysfs checks remain. Refusals
identify the failed predicate using fixed labels and bounded metadata only.

Boot #22's exact failed predicate remains **Inaccessible**: r5 reported only
`stage=entry index=3`; it did not retain the entry bytes or identify the
specific predicate. The Motorola reference LUN with an unused entry 3 is a
plausible comparison, not proof that the physical LUN in #22 had that layout.
r6 has not been physically tested.

## Reused operation safeguards

Reuse the reviewed boot #20/22 monitor and abort limits without relaxation:

- Owner performs the physical bootloader entry; no ADB reboot or other
  unapproved device action.
- Confirm target identity/build, unlocked/orange state, slot A and unchanged
  vbmeta using permitted read-only preflight; battery healthy and above 60%,
  battery temperature below 40 °C, charger ≤30.5 °C, XO ≤30.0 °C.
- Use a known-good cable, exclusive host control, private ACM/USB capture,
  and the packaged monitor/classifier from `monitor/` with Python assertions
  enabled and the packaged classifier import confirmed.
- Require the reviewed handoff/return windows, eight valid Linux thermal
  zones, battery/GPU/ADC and PM7325 sentinel conditions. Return immediately
  on inventory, refusal, unexpected storage event, incomplete/altered
  35-denial sequence, capture gap, additional error, writable node,
  filesystem activity, warning, SMMU fault, thermal/battery violation, or
  console loss.
- The monitor's reviewed ACM return request is part of the one-shot
  temporary operation. If no verified Linux console is available, the owner
  uses physical Power-key recovery. No ADB reboot, root, or pstore access.
- Replay the complete capture and verify Android, slot, vbmeta and battery
  after return. No retry.

These are preflight conditions for a future owner decision, not an
authorization. The owner has not approved boot #23. No current preflight was
performed for r6.

## Recovery distinction

Prior returns #18–22 are evidence of a RAM-only return path, not a guarantee.
Full Android restoration, recovery after ABL loss, permanent installation,
and storage writes remain **NO-GO** because the exact installed-build boot,
current `super`, device-unique data, and trusted blankflash/recovery path are
missing. Writable emergency recovery, complete physical inventory, and
userdata offset remain **Inaccessible**.
