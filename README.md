# denial-berlna

> **⚠ Experimental research project. This is NOT a working ROM, NOT installable, and contains NO flashing
> instructions.** Don't run anything from this repository on a phone you care about.

Research toward a native mainline Linux port of the **Motorola Edge (2021)**, codename **berlna**
(XT2141, Qualcomm SM7325 / Snapdragon 778G), with the goal of running
[Denial Mobile](https://denialwm.org/mobile/) on [Linux Perpetua](https://github.com/denialwm/linux-perpetua).

This project isn't affiliated with Motorola, Qualcomm, or the Denial project.

## Status

**Verified on physical berlna, 2026-12-20** · The owner's phone runs
Denial Mobile on boot-27 (`7.3.7-devices25-berlna`). The phone completed
seven deep-sleep cycles with zero recorded failures. The owner saw local
and Wi-Fi test notifications light the locked display. All three network
probes arrived after the kernel had resumed. Wake from an incoming
packet and overnight battery savings remain unverified.

See the [battery and notification results](reports/phase-4-progress.md#2026-12-20--boot-27-overnight-battery-drain)
and [power settings and rollback](denial/phonewave/devices/berlna/rootfs-extras/power/README.md).
The [RTC, NFC and camera candidates](kernel/perpetua/standby/README.md)
and [display format patch](denial/phonewave/shell/scanout/README.md)
have only been tested on the host. The phone still lacks verified
scheduled wake alarms.

### Earlier RAM milestone

**Verified on physical berlna** · [Boot #17](reports/phase-8-boot17.md)
ran Denial Mobile with native display, touch activity and Adreno 642L
acceleration. The owner reported an extremely responsive desktop. This was
a temporary RAM session with the root filesystem delivered over USB.

The next phase investigated [independent boot and persistent storage](reports/phase-9-ufs.md).
Internal storage remained disabled throughout boot #17. Full restoration
remains unverified. See [recovery readiness](docs/recovery-readiness.md).

| Phase | State |
|---|---|
| 1. Read-only hardware & upstream research | ✅ Done |
| 2. Host-side stage-1 kernel (DTS, config, initramfs, scripts, CI) | ✅ Compiled and host-validated before the 5H diagnostic trial |
| 3. RAM-only bootloader (U-Boot chainload), stage-1 audit, recovery prep | ✅ Built, structurally validated, QEMU-emulated before 5H. Installed stock boot still missing |
| 3.5 Stock firmware analysis (`T1RMS33.1-110-17-8`, third-party, older build) | ✅ Analysed; DT verified against stock; **not** the installed build, so analysis firmware only |
| 3.6 Installed firmware, read-only ADB-root extraction | ✅ 39/39 copies verified against the device; slot-A vbmeta chain matches the phone; DT identical; **stock slot-A boot missing** (Magisk); recovery NOT READY |
| 4–5G. Safety and chainload investigation | Four attempts documented through [the fourth boot](reports/phase-5h-progress.md) |
| 5H. Diagnostic boot | Verified physical Linux session, private baseline preserved |
| 6A. [Dependency inventory](docs/phase-6a-inventory.md) and regression checks | Host checks passed against 5H |
| 6B. [PM7325B bias and backlight](reports/phase-6b-progress.md) | RAM model tested, Linux adapter compile-checked, hardware disabled |
| 6C. [Tianma panel and DSC](reports/phase-6c-progress.md) | Offline replay, PPS comparison and ARM64 compile passed. Physical throughput unverified |
| 6D–6H. [Native graphics, input and userspace](docs/phase-6-plan.md) | Host development followed by physical tests in Phase 8 |
| 7. [Denial Mobile graphical session](reports/phase-7-graphics.md) | QEMU RAM transfer and software GLES on Bochs |
| 8. [Physical graphical session](reports/phase-8-boot17.md) | Boot #16 touch baseline and boot #17 GPU milestone preserved |
| 9. [Persistent installation](reports/phase-9-install.md) | ARM64 QEMU root, shared home and update rollback tested. [Virtual UFS](reports/phase-9-discovery.md) passed. Physical UFS pending |
| Further device experiments | **NO-GO**: see [docs/boot-blockers.md](docs/boot-blockers.md) and [docs/recovery-plan.md](docs/recovery-plan.md) §7 |

Build instructions and handoff: [docs/BUILDING.md](docs/BUILDING.md). Historical build results: [reports/build-report.md](reports/build-report.md).

Key findings:
- No native Linux port for berlna existed. This repo contains a first stage-1 mainline DTS (`device/berlna/`).
- SM7325 is supported in mainline, and the **Motorola Edge 30 (dubai)** DTS was the structural template.
- The stock Android 5.4 kernel can't host Denial (no `DRM_MSM`, `FHANDLE`, `USER_NS`, `DEVTMPFS`).
- The [U-Boot chainloader](bootloader/README.md) carries the Linux DTB in a FIT inside the RAM-only image.

## Documents

| File | Contents |
|---|---|
| [reports/initial-audit.md](reports/initial-audit.md) | Summary, deliverables, GO/NO-GO, review checklist |
| [docs/hardware-audit.md](docs/hardware-audit.md) | Verified host + device facts, reproduction commands |
| [docs/upstream-research.md](docs/upstream-research.md) | Repos, branches, SHAs, licensing |
| [docs/kernel-analysis.md](docs/kernel-analysis.md) | Stock kernel config vs requirements |
| [docs/denialos-compatibility.md](docs/denialos-compatibility.md) | What Denial Mobile actually needs |
| [docs/hardware-compatibility.md](docs/hardware-compatibility.md) | Component matrix |
| [docs/boot-feasibility.md](docs/boot-feasibility.md) | Boot chain, strategy comparison, recommendation |
| [docs/recovery-plan.md](docs/recovery-plan.md) | Never-touch partitions, brick scenarios, readiness checklist |
| [docs/risk-assessment.md](docs/risk-assessment.md) | Blockers, open questions, assumptions |
| [docs/development-roadmap.md](docs/development-roadmap.md) | Phased plan with review gates |
| [reports/phase-3-build-report.md](reports/phase-3-build-report.md) | Phase 3 results, checksums, blockers |
| [reports/phase-3.5-firmware-analysis.md](reports/phase-3.5-firmware-analysis.md) | Phase 3.5 stock firmware analysis, fixes, current checksums |
| [reports/phase-3.6-installed-firmware.md](reports/phase-3.6-installed-firmware.md) | Phase 3.6 read-only extraction of the installed firmware, verification, recovery inventory |
| [bootloader/README.md](bootloader/README.md) | RAM-only U-Boot chainload design and safety properties |
| [docs/stage1-audit.md](docs/stage1-audit.md) | Stage-1 kernel/DT audit against downstream |
| [docs/firmware-analysis.md](docs/firmware-analysis.md) | Stock firmware status and verification method |
| [docs/boot-blockers.md](docs/boot-blockers.md) | Open boot blockers |
| [docs/abl-memory-contract.md](docs/abl-memory-contract.md) | Host-verified ABL/U-Boot/Linux memory placement contract and its runtime guards |
| [docs/recovery-strategy.md](docs/recovery-strategy.md) | Phase 5A comparison of retaining 17-8-2 versus upgrading to 17-12 before the first boot |
| [docs/host-monitoring.md](docs/host-monitoring.md) | USB ACM identities, host requirements and the timestamped logger for the first boot |
| [reports/phase-4.5-progress.md](reports/phase-4.5-progress.md) | Phase 4.5 placement verification, hardening and recovery re-check |
| [reports/phase-4.6-progress.md](reports/phase-4.6-progress.md) | Phase 4.6 offline audit of the official `T1RMS33.1-110-17-12` recovery package |
| [reports/phase-5c-final-review.md](reports/phase-5c-final-review.md) | Phase 5C independent safety review and conditional first-boot decision |
| [docs/first-boot-runbook.md](docs/first-boot-runbook.md) | Owner-operated first-boot commands, timeouts, abort and return plan |
| [reports/phase-5d-progress.md](reports/phase-5d-progress.md) | Phase 5D preparation: artifact re-verification and runbook |
| [reports/phase-5d-first-boot-results.md](reports/phase-5d-first-boot-results.md) | First physical boot attempt results, host USB evidence and Phase 5E debugging plan |

## Rules for contributors and AI agents

See [AGENTS.md](AGENTS.md). In short: no device modification without per-operation human approval, no agent
approves its own risky operations, no personal identifiers or proprietary firmware in the repo.

## License

The documentation in this repository is provided for research. Referenced upstream projects keep their own
licenses (Linux: GPL-2.0; Denial: see upstream).
