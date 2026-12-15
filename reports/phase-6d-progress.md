# Phase 6D · Native MSM DRM/KMS candidate and simulated handoff

**Verified on host** against the 6C base `37d330f923aaf921ad496f22ace594f573ed593e`.
A board display candidate, a real panel driver, a one-line MDSS patch and
an upstream `DRM_MSM` build exist. All of them compile for ARM64 in scratch
or in a separate object tree. None of them is linked, packaged or booted.
The handoff, flips, vblank and recovery were exercised **only in a RAM
simulation**. No device access, flashing, reboot, PMIC write, storage
enablement or 5H rebuild was performed.

**Recommendation** — GO for 6E host-only Novatek work and for an
independent review of this candidate. NO-GO for any physical display
test until the blockers below are closed and the owner approves an exact
artifact. [Recovery](../docs/recovery-readiness.md) remains NO-GO. This
report grants no approval.

## What is real and what is simulated

| Artifact | Kind | Status |
|---|---|---|
| [Board candidate](../kernel/phase6d/berlna-display.dtsi), [composition](../kernel/phase6d/candidate.dts) | Real DT | Compiled to a scratch DTB only. Schema clean. Not in `device/`, any Makefile, payload or FIT |
| [Panel binding](../kernel/phase6d/bindings/display/panel/motorola,berlna-tianma-nt36672e.yaml) | Local review profile | `dt-doc-validate` clean. Maintainer is a placeholder |
| [Panel driver](../kernel/phase6d/panel-motorola-berlna-tianma.c) | Real DRM panel and MIPI DSI driver | ARM64 object, `W=1 -Werror`. Never loaded. Command bytes generated into scratch from the verified 6C streams |
| [MDSS patch](../kernel/phase6d/0001-drm-msm-mdss-defer-sc7280-boot-display-reset.patch) | Real kernel change | Applies to the pinned file and compiles with the tree's own flags. Pinned tree unmodified |
| [Config delta](../kernel/phase6d/display.config) | Real Kconfig | `DRM_MSM` DPU, DSI and 7 nm PHY built for ARM64 in `$OUT_DIR/phase6d-kbuild` only |
| [PHY/PLL test](../tests/phase6d-phy.c) | Pinned upstream functions | Perpetua `msm_dsi_dphy_timing_calc_v4` and `dsi_pll_calc_dec_frac`, compiled unmodified on the host |
| [Handoff model](../kernel/phase6d/kms-sim.c), [tests](../tests/phase6d.c) | **Simulation** | Variables stand for rails, resets and scanout. Mirrors named Perpetua paths. Proves ordering in the model only |

## Verified findings

Source letters follow the [plan's source map](../docs/phase-6-plan.md#verified-source-map).
P is Perpetua `0c4e7e76`, S the private effective stock DT.

**1. Upstream already has a boot-display takeover, but SC7280 defeats it.**
P `msm_kms.c` keeps the boot framebuffer while `msm_mdss_boot_display()`
(MDSS `memory-region` present) and `dpu_kms_take_over()` find an active
CTL and INTF. `dsi/dsi.c` holds a running video stream at bind and
`dsi/dsi_manager.c` keeps it only if `dsi_boot_stream_fits()` agrees:
same VTOTAL and link clocks within 1/8192. `phy/dsi_phy_7nm.c` then adopts
the running PLL. But `msm_mdss_init()` resets the MDSS core at probe unless
the SoC is Kaanapali or SM8750. On berlna that reset would stop ABL's
scanout while simpledrm still owns it, and if the panel or DSI never binds
the console would stay dark. The [patch](../kernel/phase6d/0001-drm-msm-mdss-defer-sc7280-boot-display-reset.patch)
defers the reset for `qcom,sc7280-mdss` with `memory-region`. No other
SC7280 board in P sets that property, so only berlna changes.

**2. Stock maps the splash through the apps SMMU.** S
`qcom,smmu_sde_unsec_cb` has `iommus = <… 0x900 0x402>` and
`qcom,iommu-earlymap`, the same stream as P `kodiak.dtsi` MDSS. The
candidate adds `iommu-addresses` for an identity map of the 0xe1000000
splash, as P does for its Motorola Eliza board. The boot framebuffer also
holds the `mdp0-mem` interconnect path so `sync_state` cannot starve it.

**3. Rails and the shared L10C.** The DSI PHY must hold its own L10C
reference: P `phy-qcom-snps-femto-v2.c` disables its supplies on PHY exit,
so riding on USB's vote would let a cable event kill the link. 5H already
pins L10C to exactly 880 mV and omits `regulator-allow-set-load`, so the
PHY's 37,550 µA `init_load_uA` (P `dsi_phy_7nm.c`, equal to the stock
load) changes nothing and voltage cannot move. The core counts references,
so the display can never drop USB's. L6B (1.2 V DSI controller) also feeds
the UFS PHY, PCIe, DP and USB QMP PHY in S, all disabled here. L12C (VDDI
1.8 V) has the primary display as its only S consumer. Neither gets
`boot-on` or `always-on`. P `qcom-rpmh-regulator.c` reports `-EINVAL`
for a rail never voted, and `regulator_late_cleanup` skips such rails.

**4. No LCDB or WLED handle at all.** P has no driver for either block.
The candidate panel node omits `avdd`/`avee` and any `backlight`. The
driver then treats bias as inherited: it counts VDDI as on at probe and
never drops it, puts the panel to sleep on blank without touching bias,
and refuses to start a panel that ABL left dark. Brightness stays as ABL
set it. 6B's PM7325B model remains host-only.

**5. One fixed mode, chosen for takeover.** The driver offers the stock
timing@0 tuple, 1080×2460, 1132×2540 at 144 Hz, 414,040 kHz. It is the
only complete tuple in S. The 6C 60 Hz candidate has identical pixel,
byte, PLL and fetch rates (1132×6096×60 equals 1132×2540×144) but a
different VTOTAL, so it could never match ABL's stream and would always
force a link and panel restart. **Assumption** — ABL drives timing@0.
Its actual VTOTAL and PLL are **Inaccessible** without a register read.

**6. PLL and rate rounding.** For 904,158,016 bit/s per lane (6C byte
clock × 8) the pinned code gives decimal 23, fraction 143,073 and a VCO of
904,157,958 Hz, 58 Hz low. Byte and pixel clocks are VCO/8 and VCO/6,
within the 1/8192 takeover tolerance. The byte clock is below the lowest
187.5 MHz DSI OPP. MDP clock and bandwidth votes are unchanged from 6C.

**7. PHY timing is a real limitation of the restart path.**

| Byte | clk_zero | clk_prep | clk_trail | hs_exit | hs_zero | hs_prep | hs_trail | hs_rqst | clk_pre | clk_post |
|---|---|---|---|---|---|---|---|---|---|---|
| S stock | 0x1e | 0x08 | 0x07 | 0x18 | 0x16 | 0x08 | 0x08 | 0x08 | 0x1a | 0x0c |
| P computed | 0x1e | 0x08 | **0x09** | **0x24** | **0x22** | 0x08 | 0x08 | **0x05** | **0x1c** | **0x18** |

Six of fourteen bytes differ. Most computed values are longer, which
usually adds margin. `hs_rqst` (T_LPX) is three 8-UI units (about 26.5 ns)
shorter than stock, the same pattern P documents for another phone. P
reuses ABL's timings only on the takeover path
(`dsi_7nm_phy_load_boot_timing`, within 1/256 of the bit rate). A
restarted link after blank, a failed fit or a reset would use the
computed set. **Corrected in [6E](phase-6e-progress.md#phase-6d-phy-timing-revisited)**:
after a takeover, P reloads ABL's bytes for every enable at the same bit
rate, so only a link never taken over uses the computed set.
**Blocker** — provide the stock table to the restart path,
or prove panel acceptance, before any blank/unblank test on hardware.

**8. DSC throughput.** S configures this exact line rate on the single
DSC engine (topology 1/1/1) as its default mode. That is stock
configuration, not a measurement. 6C's single-encoder routing and
representability results still apply. **Inaccessible** — sustained
encoder rate, underrun margin and actual MDP clock selection.

**9. Panel driver behaviour.** Commands keep the stock packet types. The
generic writes are long 0x29 even with two-byte payloads, which
`mipi_dsi_generic_write()` would send as short 0x23. A local transfer
therefore mirrors `mipi_dsi_device_transfer()`, adding LPM. PPS follows
the ON table. No compression-mode 0x07 command is sent, since stock sends
none. `prepare_prev_first` keeps the host in LP-11 first. The reset line
is taken `GPIOD_ASIS`, as P's NT36536 driver does, so probe does not
disturb a lit panel. Failures latch, with no retry and no inferred recovery.

**10. Build.** The delta makes `DRM_MSM` built-in, since the initramfs
carries no modules, and turns MDP4/5, DP, HDMI and legacy PHYs off.
`DRM_MSM_GPU_STATE` has no prompt and stays on. `QCOM_MDT_LOADER`,
`QCOM_UBWC_CONFIG`, `DRM_DISPLAY_HELPER` and `CEC_CORE` become built-in.
The GPU stays disabled in DT. One upstream W=1 warning remains, in P
`disp/dpu1/dpu_crtc.c:768` (dangling else).

## Simulated handoff (model only)

[`kms-sim.c`](../kernel/phase6d/kms-sim.c) mirrors these P paths:
`msm_mdss_init`/`msm_mdss_takeover`, `msm_drm_kms_init`,
`dpu_kms_take_over`/`end_boot_stream`, `msm_dsi_host_hold_boot_stream`,
`dsi_mgr_settle_boot_stream`, PHY vdds references, and this panel
driver. After every step it checks one framebuffer owner, no dark
scanout under simpledrm, no MDSS write before ownership, L10C at 880 mV
and on under any holder, ACM tied to its PHY, and no bias without VDDI.

| Group | Model result |
|---|---|
| Takeover | One owner throughout, no panel reset, L10C two references |
| VTOTAL mismatch | Restart path: reset, ON and PPS on inherited bias, balanced rails |
| Unpatched SC7280 reset | Rejected: dark under simpledrm, permanently if the panel defers |
| Patched, panel defers | 5H console and ACM unchanged |
| Missing identity map | Rejected as an IOMMU fault on the splash |
| Page flips | 120 CPU-drawn XRGB8888 flips latched only at vblank, one event each, `EBUSY` on double flip. Wrong size, VTOTAL, format or a second DSC engine rejected |
| Recovery | Underrun reported, then blank/unblank. No vblank while off. A PPS failure leaves the CRTC off with no retry, ACM and L10C held |
| Owned bias | Three cold cycles with a balanced VDDI count. This needs an LCDB driver that does not exist |
| USB unbind | The display's own L10C reference keeps the rail; its last release drops it |

Writing the model exposed one real driver defect, since fixed: with bias
supplies and a lit panel, `unprepare` would have disabled regulators the
driver never enabled. A lit panel's rails are now counted at probe.

## Host tests

Run `tests/check-phase6d.sh` with the private effective DT, Lineage and
pinned Perpetua Git objects, dt-schema environment and LLVM tools. It
verifies the 5H manifest and image hash before and after, and refuses the
5H object tree.

| Test | Result |
|---|---|
| Scratch base DTB | Byte-identical to the preserved 5H control DTB |
| Candidate delta | Exactly 5 new nodes, 4 status changes and 8 added properties. Phandle renumbering ignored, any other change fails |
| Ownership invariants | PASS, 17 unsafe mutations rejected (L10C retune, load control, always-on, a third L10C consumer, no handover or identity map, shifted map, UFS/GPU/SPI13/eDP on, reserved or inverted reset, bias handle, two lanes, framebuffer off, firmware) |
| dt-schema 2026.12 | Candidate clean against P's processed schema and the local binding. Binding clean, 8 invalid panel nodes rejected |
| PHY/PLL (ASan, UBSan) | PASS. 6 of 14 timing bytes differ, recorded above |
| Handoff model (ASan, UBSan) | 9 groups PASS, simulation only |
| `DRM_MSM` ARM64 | DPU, DSI and 7 nm PHY built in the separate tree. Only the known upstream warning |
| Panel object | AArch64, `W=1 -Werror`. Every import exported by P. No voltage, load, PMIC, backlight or compression-mode symbol |
| MDSS patch | Applies, compiles with the recorded flags, same imports |
| 6B, 6C, 6A, QEMU | See [regressions](#regressions) |

Failures fixed along the way: `mdss_mdp` has no status in kodiak, so the
override was dropped; GPUCC is enabled in 5H too, so it is checked as
unchanged rather than disabled; consumer lists needed sorting; deleted
properties raised `KeyError` in mutations; `panel-common.yaml` needed
`panel-timing.yaml` and `display-timings.yaml`; the direct schema call
needed the 6B API; modpost needs a full vmlinux, so only the object is
built; `_dev_err`/`_dev_warn` are exported by a macro in P
`drivers/base/core.c`; a copied read-only `.config` needed write permission.

### Regressions

See the regression table in the 6D section of the
[progress checkpoint](phase-4-progress.md#phase-6d--native-msm-candidate-host-only).

## From simulation to a hardware diagnostic image

Everything below is required before the owner is asked to approve a
physical display test. Items marked owner need the human owner.

1. **Independent review** of the patch, the panel driver, the DT delta and
   this report (Codex or another reviewer), per the review gate.
2. **PHY timing** for the restart path: carry the stock table, or keep
   the first test strictly to takeover with blanking disabled.
3. **Read-only register evidence** of ABL's state (INTF timing engine,
   VTOTAL, DSC enable, PLL dividers, PHY timing, SMMU SMRs for 0x900).
   Without it the takeover fit is an assumption. Any capture path needs
   owner approval and review, like any device access.
4. **Splash mapping**: confirm `iommu-addresses` creates the identity
   mapping for stream 0x900 under `ARM_SMMU_DISABLE_BYPASS_BY_DEFAULT`
   on this SoC. Eliza differs in SMMU generation.
5. **A separate diagnostic build** in a new output path: config delta,
   MDSS patch, panel driver in-tree, candidate DT. Rerun the 5H QEMU,
   storage, initramfs and placement gates. Never reuse a 5H path.
6. **Fallback analysis**: if MSM fails after taking ownership, the console
   is gone while ACM stays. Decide before testing whether a failed
   takeover should panic (`panic=45` reboots to stock) or stay up for ACM.
7. **Brightness and bias** stay ABL's. Any LCDB/WLED control needs a real
   PM7325B driver and the 6B review, which this phase does not provide.
8. **Recovery readiness** must turn GO, then the owner approves one
   named boot of one named artifact. Recovery remains NO-GO.

**Inaccessible** until a reviewed physical test — ABL's actual stream
parameters, takeover success, DSC sustained rate, underrun margin, SMMU
behaviour at attach, panel acceptance of a restart, and thermal behaviour.
