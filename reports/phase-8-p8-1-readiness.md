# P8-1 readiness after the thermal layer (2026-12-15, host only)

**Verdict: not ready to boot.** Every remaining blocker is a review, an
owner decision or a signature. None is host engineering work. There was no
device operation, no flashing, no partition change, no packaging and no
review record.

> **Update 2026-12-16, sixth boot.** The owner booted the packaged P8-1. It
> reached `SHELL-READY` with no KMS takeover. Cause: the DSI refgen
> regulator was `=m` ([sixth-boot report](phase-8-sixth-boot.md)). P8-1 cannot
> demonstrate native display. **P8-1T (repinned at `60a2584`, refgen built in)
> is the next candidate.** It needs independent review of
> [packet §9 and §10](phase-8-review-packet.md), a signed record for its
> digests, review of the `P8_VARIANT=p8-1t` packaging change (§11), and
> fresh written owner approval. Procedure:
> [seventh-boot procedure](../docs/phase-8-p8-1t-seventh-boot.md). The P8-1T artifact row below refers to the
> earlier `cebdcaf` pins.

## Closed in this step

| Item | Evidence |
|---|---|
| Fresh Android baseline | **Owner-reported** 2026-12-15: boot completed 1, slot `_a`, vbmeta digest unchanged, battery 78 %, 28 °C, good health. Recorded in [recovery readiness](../docs/recovery-readiness.md). It supplies the slot and vbmeta record that the fifth boot lacked |
| Real temperature source | **Verified** (host): PMK8350 ADC7 and ADC-TM5 gen2 with the four stock thermistors, as variant P8-1T. See [packet §9](phase-8-review-packet.md#9-thermal-layer-option-t1-cebdcaf-as-variant-p8-1t) |
| Thermal safeguards without userspace | Passive 45000 (43.9 °C) caps all three cpufreq domains. Critical 60000 (58.6 °C) forces a power-off after 5 s; without the configured delay the stage-1 init would ignore the power-off request. Runbook: pre-start gate and abort rules |
| Artifacts | Run `20261216T012049Z-cebdcaff34a3-thermal` (clean, rc 0). Pins in `kernel/phase8/p8-1t.inputs`. `validate` passes and is deterministic. The P8-1 pins and their `validate` are unchanged |
| Recovery gaps re-checked | Backups (39 images) and the official 17-12 package verify. The package has no programmer or blankflash. Its `super` is 17-12. No host material closes a gap |

## Genuine remaining blockers

1. **Independent review** by a reviewer other than Claude Code: packet §8
   (`196e1b8..f9d3021`) for either variant, and §9 (`c039542..cebdcaf`,
   with a rebuild) if P8-1T is chosen. The
   [author re-check](phase-8-p8-1-author-recheck.md) is not a review.
2. **Owner thermal choice:** P8-1 without a sensor (operator time bound
   and hand on the phone) or P8-1T. Since the sixth boot, P8-1T is the
   candidate. `P8_VARIANT=p8-1t` (packet §11) still needs review.
3. **Owner recovery decision** for RAM-only trials. Full restore stays
   NO-GO: the installed 17-8-2 `super`, the device-unique partitions and a
   trusted blankflash are missing. The partitions can only be read on the
   phone with root and `dd`, a separately approved operation. 17-12 is a
   one-way move. None of these is on the RAM-only return path.
4. **Signed review record** by the owner's own key, then `package`.
5. **Written owner approval** of one `fastboot boot` of the exact packaged
   image digest.

## Not blockers, Inaccessible until a trial

MSM takeover, DSI timing, panel orientation, owned-bias parking
(**Assumption:** one persistent panel device), the ADC probe, real
readings, ADC-TM interrupts, and PSCI power-off on this unit.
Firmware-side LMh/TSENS protection is still an **Assumption**.

## Reproduce

    tests/check-phase8-thermal.sh
    TMPDIR=<private scratch> PHASE8_THERMAL=1 tests/check-phase8.sh
    P8_INPUTS=kernel/phase8/p8-1t.inputs scripts/host/phase8-package.sh validate RUN
    scripts/host/phase8-package.sh validate 20261216T003124Z-434ceb1962b2   # P8-1, unchanged

Not repeated, because their inputs are unchanged: the KMS test, initramfs,
review-record suite (re-run only for the message change: rc 0), RAM root
and Phase 7 tests.
