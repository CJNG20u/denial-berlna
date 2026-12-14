# First temporary boot review gate

**NO-GO.** This document records conditions for review. It grants no authorization and contains no device commands.

| Gate | Phase 4 / 4.5 status |
|---|---|
| Exact device, channel, installed build and boot state | **Verified from prior evidence**, with no current-session device confirmation. Check freshness during a separately authorized owner review. |
| Artifact identity and assembly | **Verified on host.** Require the exact commit, privately recorded SHA-256, signed-off build logs, passed DTB and storage-policy checks, v3 image layout, and both QEMU scenarios and negative fixtures. |
| Storage and peripheral isolation | **Verified on host** for the specific DT and effective-config assertions. **Inaccessible** for ABL side effects, firmware behavior, SoC resource interactions, and physical USB attach. Proposed first boot uses USB ACM only. UFS, host storage, GPU, display, modem, WLAN, Bluetooth, audio and charging control must have no intended activation. |
| Memory and relocation | **GUARDED on host, open on hardware.** `scripts/firmware/memory_contract.py` models banks, carveouts, ABL initrd/splash, LMB allocations, `booti` placement and the relocation window; the captured map returns `GUARDED` because ABL's load address is not observable offline. Patch 0004 makes malformed maps, failed ABL reservations and relocation overlaps fatal (the check runs through `INITCALL`, so a failure hangs instead of relocating). 26 contract tests cover it. The captured map is from the **installed** ABL; the official 17-12 package carries a different ABL, so the map must be re-captured after any update (Phase 4.6). QEMU exercises generic virt only; ABL acceptance and the real load address still need hardware. See [the memory contract](abl-memory-contract.md). |
| Android restoration | **Open.** Exact stock active boot, complete trusted recovery package, verified rollback state, transport and reset behavior, user-data backup, and an escalation path are missing. See [recovery readiness](recovery-readiness.md). |
| Diagnostics and abort | **Proposed.** Identify baseline USB enumeration on the host. Document expected ACM milestones and a single timed trial. Confirm safe physical controls and escalation with the owner outside Phase 4. |
| Independent sign-off and authority | **Open.** Record human independent review, owner review and explicit written authorization for one exact operation and artifact. Phase 4 ends before any physical device operation. |

Persistent installation and Denial Mobile deployment require separate gates after first boot and recovery verification.
