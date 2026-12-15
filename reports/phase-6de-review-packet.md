# Phase 6D and 6E · Independent review packet

**Status: NOT independently reviewed.** Claude Code wrote 6D, 6E 0001 and the
[6D/6E self-audit](phase-6de-audit.md). The [6E.1 review](phase-6e1-review.md)
covers only Codex's 0002 and 0003. Under AGENTS.md §1 and §5 neither counts as an
independent review of this work. This packet is a map for the reviewer. It grants
no approval and changes no verdict. **Recovery remains NO-GO. Phase 6F has not
started.**

## What needs review

| Item | Commit | Author | Files |
|---|---|---|---|
| 6D display candidate | `cf8bd9178c6457bfb3242048800ec666cb791f45` | Claude Code | [MDSS patch](../kernel/phase6d/0001-drm-msm-mdss-defer-sc7280-boot-display-reset.patch), [panel driver](../kernel/phase6d/panel-motorola-berlna-tianma.c) and [`tianma.h`](../kernel/phase6d/tianma.h), [board DTSI](../kernel/phase6d/berlna-display.dtsi), [candidate](../kernel/phase6d/candidate.dts), [config](../kernel/phase6d/display.config), [binding](../kernel/phase6d/bindings/display/panel/motorola,berlna-tianma-nt36672e.yaml) |
| 6E touch variant (0001) | `f02adbd9a7337acb97d6720ca99e3d10c2795eda` | Claude Code | [0001 patch](../kernel/phase6e/0001-input-nt36536-add-berlna-nt36675-variant.patch), [touch DTSI](../kernel/phase6e/berlna-touch.dtsi), [candidate](../kernel/phase6e/candidate.dts), [module config](../kernel/phase6e/touch.config) |
| 6E.1 lifecycle (0002, 0003) | `6553349bb6d98b0ef0148b2cfa6d1da0636d0f13` and the maintenance commit | Codex CLI, then Claude Code (R2, R3) | Already reviewed against Codex's original. Claude Code's R2 and R3 changes still need a second reviewer |

The following are **simulations or host helpers, not kernel code**:
- [`kms-sim.c`](../kernel/phase6d/kms-sim.c) and [`tests/phase6d.c`](../tests/phase6d.c)
- the 6E decoder and parser harnesses in [`tests/phase6e.c`](../tests/phase6e.c) and [`tests/phase6e1.c`](../tests/phase6e1.c)

Only the 6E.1 KUnit suite runs driver code, in QEMU `virt` and not on SC7280.

## Pinned sources

All from [`scripts/sources.lock`](../scripts/sources.lock):

| Letter | Tree | Ref | Commit |
|---|---|---|---|
| **P** | [Perpetua](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8) | `perpetua/v7.3` | `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8` |
| **L** | [Lineage kernel](https://github.com/LineageOS/android_kernel_motorola_sm7325/tree/78ec2cb07da62f0828ee33b28d98ed8a7d40d43c) | `lineage-24.0` | `78ec2cb07da62f0828ee33b28d98ed8a7d40d43c` |
| **D** | [Lineage berlna device](https://github.com/LineageOS/android_device_motorola_berlna/tree/88e9c7a895e47e40700008c9f9a27530516d38fe) | `lineage-24.0` | `88e9c7a895e47e40700008c9f9a27530516d38fe` |
| **M** | [Motorola kernel-msm](https://github.com/MotorolaMobilityLLC/kernel-msm/tree/78c86034c0606de627dd3592d889543749703f4d) | `MMI-T1RM33.1-110-17-8-2` | `78c86034c0606de627dd3592d889543749703f4d` |
| **S** | Effective stock DT | — | Private, reference only. Never in Git. The owner can share redacted excerpts |

## Reproduction (host only)

Fetch with `scripts/fetch-sources.sh`, then run each command from the repository root.
None of them touches a device.

| Command | Expected | Cost |
|---|---|---|
| `tests/check-phase6d.sh` | rc 0, 19 PASS lines | Minutes (ARM64 `DRM_MSM` build) |
| `tests/check-phase6e.sh` | rc 0, 23 PASS lines | Minutes |
| `TMPDIR=<scratch outside repo> tests/check-phase6e1.sh` | rc 0, KUnit `pass:22` FIXED, `fail:4 skip:18` LEGACY | About 4 min on 16 cores |

Each 6E.1 run leaves private evidence in `$OUT_DIR/phase6e1-runs/<UTC>-<commit>/`:
transcripts, configs, input hashes, tool versions, `RESULT` and `SHA256SUMS`. Cite
that digest, never the logs themselves. Every runner also checks the 5H baseline
(32,196 entries, image `f41bdd3a…c77ae1`) before and after.

## Outstanding findings to challenge

From the [self-audit](phase-6de-audit.md). Line references are given there.

| ID | Area | Self-assessed state | What to check |
|---|---|---|---|
| **M3** | 6D: splash IOMMU mapping and running-stream takeover | Open. Highest hardware risk | P's local `arm_smmu_map_direct_regions()` path on SC7280. `msm_kms_vm_end()` cap. `dpu_kms_take_over()` running detection. Fallback leaves the screen dark |
| **M4** | Shared rails | Open (rules tested on the candidate DT only) | L6B co-consumers (UFS, PCIe and QMP PHYs). L10C held by the USB HS PHY beside the DSI PHY. Any undescribed consumer |
| L6 | 6D: VDDI leak on unbind | Accepted for diagnostics | Acceptable without LCDB ownership? |
| L7 | 6D: PHY timing inherited from ABL | Units inferred (**Assumption**) | T_CLK-TRAIL margin of +1.9 ns |
| L8 | 6D: panel "lit" detection from GPIO 44 only | Fails safe (believed) | Confirm a misjudgement never cold-starts without bias |
| L9 | 6E: pins 81 and 105 without pinctrl, reset `ASIS` | Matches stock | GPIO 105 audio states. Must never be driven |
| L10 | 6F: GPU in the same MSM master | Constraint for 6F | `separate_gpu_kms` or GPU and GMU `disabled` |
| 6D patch | MDSS late reset keyed on `sc7280-mdss` and `memory-region` | Upheld in self-audit | Any SC7280 board that has `memory-region` but no running splash |
| 6E 0001 | SHA-256 gate before parse. SRAM-only download. Read-only trim | Upheld in self-audit | Erase or program paths. Header parser bounds. Trim table entries |
| H1, M1, M2, L1–L5 | Touch lifecycle | Fixed in 6E.1. Reproduced by Claude Code | A second reviewer may sample `nvt_quiesce`, devres order and the KUnit fault sweep |
| R2, R3 | Identification retry. KUnit default and production guard | New maintenance commit by Claude Code | Needs a reviewer other than Claude Code |

## What satisfies the review gate

The reviewer adds `reports/phase-6de-independent-review.md`. The report:
1. Names the reviewer and confirms that they are not Claude Code. Codex qualifies for
   6D and 0001. A human or DeepSeek qualifies for everything.
2. Names the reviewed commit and the evidence digest, if they ran the tests.
3. Gives a verdict per row above: **upheld**, **disputed** with reasons, or
   **not reviewed**.
4. Labels claims **Verified**, **Assumption** or **Inaccessible**, as in AGENTS.md §3.

Phase 6F host-only work may start only after that report exists and has no unresolved
**disputed** High or Medium item. Then the [audit's 6F limits](phase-6de-audit.md#go--no-go)
apply. Any device step still needs recovery readiness and fresh written owner
approval for the exact operation.
