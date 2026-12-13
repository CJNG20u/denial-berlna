# denial-berlna

> **⚠ Experimental research project. This is NOT a working ROM, NOT installable, and contains NO flashing
> instructions.** Don't run anything from this repository on a phone you care about.

Research toward a native mainline Linux port of the **Motorola Edge (2021)**, codename **berlna**
(XT2141, Qualcomm SM7325 / Snapdragon 778G), with the goal of running
[Denial Mobile](https://denialwm.org/mobile/) on [Linux Perpetua](https://github.com/denialwm/linux-perpetua).

This project isn't affiliated with Motorola, Qualcomm, or the Denial project.

## Status

| Phase | State |
|---|---|
| 1. Read-only hardware & upstream research | ✅ Done, awaiting independent review |
| 2. Host-side kernel/DTS development | Not started (GO after review) |
| Device experiments | **NO-GO** (recovery checklist incomplete) |

Key findings:
- No native Linux port for berlna exists yet.
- SM7325 is supported in mainline, and the **Motorola Edge 30 (dubai)** mainline DTS is the closest template.
- The stock Android 5.4 kernel can't host Denial (no `DRM_MSM`, `FHANDLE`, `USER_NS`, `DEVTMPFS`).
- New work is needed for the NT36672E 144 Hz panel, Novatek SPI touch, PM7325B WLED/LCDB, and the audio amp.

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

## Rules for contributors and AI agents

See [AGENTS.md](AGENTS.md). In short: no device modification without per-operation human approval, no agent
approves its own risky operations, no personal identifiers or proprietary firmware in the repo.

## License

The documentation in this repository is provided for research. Referenced upstream projects keep their own
licenses (Linux: GPL-2.0; Denial: see upstream).
