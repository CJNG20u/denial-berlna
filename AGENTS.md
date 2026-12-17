# AGENTS.md — Permanent rules for every AI agent and contributor

This repository researches a native Linux port to the **Motorola Edge (2021)**, codename **berlna**
(SKU XT2141-x, Qualcomm SM7325 / Snapdragon 778G, platform `lahaina`, Qualcomm SoC codename `yupik`).
Do not confuse it with the Edge 2020 (`racer`), the Edge 20 (`berlin`), or the Edge 30 (`dubai`).
The Edge 30 is a *reference* device, not the target.

## 1. Hardware safety (non-negotiable)

No agent may run, script, or suggest running any of the following against the phone **without explicit,
written, per-operation approval from the human owner in the current session**:

- `fastboot flash`, `fastboot erase`, `fastboot format`, `fastboot boot`, `fastboot set_active`,
  `fastboot oem *`, `fastboot flashing *`, `fastboot --set-active`, `fastboot update`
- `adb reboot` (any target), `adb root`, `adb remount`, `adb disable-verity`, `adb install`, `adb push`
  to system locations, `adb shell setprop`, `adb shell settings put`, `adb shell pm ...` mutations
- Any `dd`, `blkdiscard`, `sgdisk`, or write to `/dev/block/*`
- Rooting, Magisk patching, EDL / Sahara / Firehose / blankflash tooling
- Any change to bootloader, AVB/vbmeta flags, active slot, or verified-boot state

Approval rules:

1. **No AI agent may approve its own risky hardware operation**, nor one proposed by another AI agent.
   Only the human owner approves, after an independent review (see `docs/development-roadmap.md`, review gate).
2. Approval covers one named operation on one named target. It doesn't carry over to later operations.
3. Before any modifying operation, the recovery readiness checklist in `docs/recovery-plan.md` must be
   fully satisfied and recorded.

**Phase 4 is host-only.** The project requires a review gate before any device
operation, including read-only access. Stop at the [first-boot checklist](docs/first-boot-checklist.md).
No device command, reboot, flash, slot change, or hardware trial is authorized by this phase.
Before leaving the gate, verify [recovery readiness](docs/recovery-readiness.md) and obtain
fresh written approval from the human owner for the exact operation and artifact.

Keep [the progress checkpoint](reports/phase-4-progress.md) current after each
meaningful milestone. Record failures, tested commits and actual CI outcomes.

## 2. Privacy

Never commit: device serial numbers, IMEI/MEID, MAC addresses, account data, ADB keys, credentials,
unredacted logs (`getprop`, `dmesg`, `logcat`, `bugreport`), partition dumps, extracted proprietary
firmware, or private host details (usernames, home paths, hostnames). Raw artifacts live **outside** the
repository. Run `git diff --cached` and the privacy grep in `scripts/README.md` before every commit.

## 3. Engineering honesty

- Label every claim as **Verified** (with command or source + commit), **Assumption**, or **Inaccessible**.
- Don't invent compatibility claims or numeric success probabilities.
- Android device trees aren't mainline device trees. Downstream DTS files are *reference data* only.
- Record upstream URLs with branch and commit SHA so a reviewer can reproduce the evidence.

## 4. Redistribution

Don't add proprietary firmware or vendor binaries to this repo. Reference them by path and name only.

## 5. Multi-agent workflow

| Agent | Role |
|---|---|
| GPT-6 Luna (OpenCode) | Lead development for this assignment |
| Claude Code | Primary research and development |
| Codex CLI | Preferred independent kernel and safety review |
| Kimi K3.1 Pro (separate OpenCode model-specific session) | Authorized independent-review fallback when Codex is unavailable |
| ChatGPT | Architecture, feasibility, and repository audit |
| Others | Optional independent review |

Each reviewing agent should challenge the claims in `docs/` and add findings under
`reports/`. Unresolved questions are tracked in `docs/risk-assessment.md`.

When Codex CLI is unavailable, Kimi K3.1 Pro may perform the independent
review in a separate OpenCode agent session explicitly configured to use that
model. The reviewer must receive the exact commit and scope, inspect and test
read-only, and return its model, reviewed commit, evidence, findings, and
verdict. The lead developer may record that returned review under `reports/`,
attributing it to the separate session and preserving its conclusions. The
lead developer must not review or approve their own changes. If the required
separate model-specific session is unavailable, stop and report the blocker;
do not claim independent approval.

This fallback changes only reviewer availability. It does not replace the
human owner's signature, recovery-readiness checks, or fresh written approval
for one exact physical operation and artifact. No review or packaging
authorization grants device-operation approval.
