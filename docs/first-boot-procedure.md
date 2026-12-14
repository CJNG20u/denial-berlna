# Proposed first temporary boot

**Status: NO-GO. Review draft only.** The owner must first close the [checklist](first-boot-checklist.md) and separately authorize a single operation. This plan is deliberately non-executable.

## Trial design

- **Assumption to prove first.** This exact ABL accepts a RAM-only header-v3 boot image containing U-Boot and a FIT. Review the stock-header and verified-memory evidence before selecting any image. The inspection images carry unsafe labels and must remain private.
- **Verified host configuration.** FIT contains the audited Linux Image, the board DTB and static BusyBox initramfs. Use peripheral-only, high-speed USB diagnostics with networking disabled. Keep the framebuffer and unverified hardware disabled. The successful generic-QEMU markers are separate from the hardware-only USB milestones.
- **Verified limits of the plan.** A RAM-delivered image can avoid a host-requested partition write. Code running from RAM can still modify persistent state through firmware interfaces, drivers, reset callbacks, or a privileged shell. ABL's own behavior is opaque. PMIC effects, memory overlap, lockups, watchdog behavior and changes visible to Android remain possible. Treat storage isolation as a layered policy whose hardware behavior still needs independent evidence.

## Proposed observations and stop conditions

| Window or event | Expected evidence and review response |
|---|---|
| Artifact accepted | Record timestamp and transport outcome. A rejection stops the trial. Preserve the error privately and use the verified owner return path if ABL remains responsive. No retry, slot change, or substitute image is part of this trial. |
| First 60 seconds after acceptance | **Assumption.** The Linux gadget may appear as high-speed CDC ACM with VID:PID `1d6b:0104` and a host serial endpoint. Distinguish this from ABL or U-Boot console enumeration. No display output is expected. |
| Diagnostics, if USB is available | Correlate `KERNEL-OK`, `USB-OK`, `USB-CONFIGURED`, `SHELL-READY` and `DIAG-SUMMARY`. Keep evidence private. The shell may expose only the pre-agreed diagnostic collection for this trial. |
| No expected enumeration or markers by 60 s | **Abort.** Linux may have started without USB, or a previous stage may have hung. Neither silence nor early enumeration establishes the last executed stage. Discuss timing with the owner before the trial. Recovery relies on the separately verified physical return procedure only. |
| Unexpected storage interface, repeated resets, abnormal heat, or incorrect USB identity | Stop observations that require further interaction, record symptoms, and invoke the verified owner recovery plan. No experimental troubleshooting on the phone. |
| Return to Android | If ABL is responsive, the owner uses the previously verified stock boot path. For a hang, the owner uses the independently verified physical reset procedure. Keep the same slot and bootloader state. Confirm the expected Android build and normal behavior privately. If the normal path is unavailable, stop and use the planned Motorola support escalation. |

**Inaccessible in Phase 4.** This unit's exact USB timing, forced-reset timing, firmware watchdog, ABL acceptance and Android return have not been observed under this plan. The proposed 60-second observation window is an abort criterion, not a measured boot time. Generic QEMU and advance recovery preparation cannot establish any of these hardware outcomes.
