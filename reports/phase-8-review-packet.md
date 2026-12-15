# Phase 8 · Independent review packet for P8-1 (native display test)

**For a reviewer who is not Claude Code.** This packet maps what P8-1 would
run on the phone, the hardware risks ranked by severity, and the findings that
are still open. The author wrote everything here: this is a self-assessment,
not a review. Line numbers refer to the pinned Perpetua tree `0c4e7e76` (P)
unless a repository path is given.

## 1. What P8-1 is

One RAM-only `fastboot boot`. Nothing is written to the phone.

| Stage | What runs | Changed since the fifth boot? |
|---|---|---|
| ABL → U-Boot | 5H diagnostic U-Boot `0f403ed2…` | **No**, byte-identical |
| U-Boot → Linux | FIT with kernel, payload DTB, initramfs | **Yes**: all three |
| Kernel | 5H config + 18 options: MSM DPU/DSI/7 nm PHY, Tianma panel, NT36675/GENI SPI (inert: SPI13 disabled in this DTB) | **Yes** |
| DTB | 5H board + `kernel/phase6d/berlna-display.dtsi` + bootargs | **Yes** |
| Initramfs | 5H cpio + `berlna-kms-test` + `fetch-rootfs` + `rootfs-step` (inert without `berlna.rootfs=1`) | **Yes**, additions only |
| Command line | 5H diagnostic line + `msm.separate_gpu_kms=1` (`kernel/phase8/p8-1.cmdline`) | **Yes**, one token |

Exact inputs: `kernel/phase8/p8-1.inputs`. The digests the packaged payload must
have come from `scripts/host/phase8-package.sh validate`
(payload DTB `1b3c4e97…ecbf3`, kernel.gz `86b2751c…68d83`, FIT `59625e61…8614a`).

## 2. Reading order

1. `kernel/phase6d/berlna-display.dtsi`: rails, splash IOMMU mapping, panel node.
2. `kernel/phase6d/panel-motorola-berlna-tianma.c` and `tianma.h`: inherited
   power state, reset handling, the single mode and the DSC parameters.
3. `kernel/phase6d/0001-drm-msm-mdss-defer-sc7280-boot-display-reset.patch`.
4. P takeover path (audit M3): `arm-smmu-qcom.c:589`, `iommu.c:671/3186`,
   `msm_iommu.c:744/774`, `arm-smmu.c:958/1199/1262`, `dpu_kms_take_over()`.
5. `kernel/phase8/display.config`, `kernel/phase8/config-delta.expected`.
6. `tools/kms-test/berlna-kms-test.c` (what the owner runs).
7. `scripts/host/phase8-initramfs.sh` and `scripts/host/phase8-package.sh`.
8. Background: [6D/6E audit](phase-6de-audit.md), [6D/6E packet](phase-6de-review-packet.md),
   [6E.1 review](phase-6e1-review.md), [Phase 8 report](phase-8-progress.md).

## 3. Hardware risks for P8-1, ranked

| # | Risk | Severity | Basis | Mitigation in P8-1 | What would show it |
|---|---|---|---|---|---|
| H1 | **Takeover of ABL's running DSC video stream (audit M3)** relies on Perpetua code never run on SC7280: the identity-domain splash mapping carried into msm's paging domain, and `dpu_kms_take_over()`'s running-state decision | High | Source reading; no SC7280 user | The USB console does not depend on the panel. A failed takeover falls back to an MDSS reset and a cold DSI start with the bias left on. An SMMU fault storm or hang is recovered by a forced restart | dmesg (`arm-smmu`, `dpu`, `msm_dsi`), KMS failure codes 2–4, dark or frozen panel |
| H2 | **Refresh rate and timing.** The panel driver offers one 144 Hz mode (`tianma.h:18`). If ABL runs another rate, msm's state and the hardware may disagree after takeover | Medium | 6C matched 48 stock packets and the PPS; the actual ABL rate on this unit is **Inaccessible** | The KMS test keeps the running mode and never modesets (re-submitting the identical mode leaves `mode_changed` false, `drm_atomic_uapi.c:76`, `drm_atomic_helper.c:669`). It measures the flip rate | `KMS-FLIP-OK measured=` far from `expected=` |
| H3 | **Cold-start fallback** reprograms the 7 nm PHY with computed timing (audit L7). Computed timing passes every D-PHY minimum, but stock T_LPX margin is larger | Medium | `phase6e.py phy`, audit L7 | Only reached if takeover fails | `msm_dsi` errors, panel stays dark after `KMS-SCANOUT` |
| H4 | **Shared rails (audit M4).** L10C feeds the USB HS PHY (the console) and the DSI PHY; L6B feeds DSI and the (disabled) UFS/PCIe/QMP PHYs | Medium | 6D DT checks: L10C pinned at 880 mV, no `allow-set-load`; refcounted | P8-1 has no display-off path: kernel `blankinterval` defaults to 0 (`vt.c:181`), the KMS test never disables the CRTC, and the fbdev client restores the same mode | USB disconnect at the moment of a display change |
| H5 | **Panel "lit" detection** uses only GPIO 44's direction and level (audit L8); **VDDI is deliberately leaked on unbind** (L6) | Low | Source | No unbind in P8-1 | A reset pulse on a lit panel (blink) in dmesg/visual |
| H6 | **Breadcrumb writes during the simpledrm→msm handoff.** `kernel/patches/0003` stops drawing once a framebuffer is registered; while none is (`num_registered_fb == 0`) it may still paint the splash region | Low | msm never frees the splash region (only `msm_mdss.c:694` reads `memory-region`), and the region stays no-map | Pixels in a reserved buffer at worst | Coloured blocks over the pattern early in boot |
| H7 | **Heat** without TSENS | Low for P8-1 | One CPU-light program for ~20 s; MDSS load equals the splash ABL already runs | Owner's hand; read-only `cat /sys/class/thermal/thermal_zone*/temp` before and after; time bound | See §5 |
| H8 | **Storage** | Very low | Storage gate passes with no exception; UFS node disabled in the payload DTB (checked by the packager); no block driver built | — | Any `/dev/sd*`, `/dev/mmcblk*`: abort |
| H9 | **New initramfs code** | Low | `rootfs-step` returns immediately without `berlna.rootfs=1` (first line); fetcher and KMS test only run when typed | Files added only; init differs by one checked line | — |

## 4. Open findings carried into P8-1

| Finding | Source | State |
|---|---|---|
| M3 takeover on SC7280 | 6D/6E audit | Open: **the** question P8-1 answers |
| M4 L6B in an integrated kernel | audit | Open for any kernel enabling UFS, PCIe or QMP PHY; not P8-1 |
| L6, L7, L8, L9 | audit | Open; low in P8-1 (no unbind; cold path only on fallback) |
| L10 GPU binding | audit | Closed for P8-1: GPU node disabled, `separate_gpu_kms=1` |
| H1, M1, M2, L1, L2, L4, L5 (touch) | audit / 6E.1 | Fixed host-side; touch is inert in P8-1 (SPI13 disabled) |
| `kill -1` before `switch_root` | Phase 8 | Code review only; not used in P8-1 |
| Scriptlet approval provenance for the RAM root | Phase 8 | Owner to confirm; not used in P8-1 |
| No independent review of 6D, 6E/6E.1 or Phase 8 | process | **Open**: this packet exists for it |

## 5. Thermal position

- **P8-1** needs no new sensor. The load is the splash scanout ABL already
  runs plus one short single-threaded test. The owner reads the PMIC
  temperature zones before and after (runbook) and aborts on noticeable heat.
- **Before P8-3** (llvmpipe on 4 threads for up to 15 minutes), real
  temperatures are required. **Option T1 (recommended, no eFuse):** the PMK8350
  ADC7 (`adc@3100`, in the 5H DT with no channels) and ADC-TM5 gen2
  (`adc-tm@3400`, disabled) with the stock thermistor channels. The private
  effective stock DT shows `pmk8350_xo_therm`, `pm7325_quiet_therm`,
  `pm7325_sdm_skin_therm` and `pm7325b_chg_skin_therm`. This needs
  `QCOM_SPMI_ADC5`, `QCOM_SPMI_ADC_TM5` built in, plus thermal zones. It reads
  board thermistors over SPMI, reads no fuse, and stays outside the eFuse
  gate. **Option A (6F F6):** TSENS with the QFPROM driver built but its node
  disabled; it crosses the eFuse gate and needs an owner decision.
  Neither is in any candidate.

## 6. What the reviewer is asked to decide

1. Is the takeover path (H1) acceptable to try, given that the console and the
   return path do not depend on the panel?
2. Are the rail findings (H4, H5) closed for a boot with no display-off path?
3. Do the inputs in `kernel/phase8/p8-1.inputs` and the command line match the
   reviewed source? Rebuild with `tests/check-phase8.sh`:
   - the DTBs must match byte for byte;
   - the Image must match by `scripts/host/image-buildid-digest.py`
     (`cc16cca2…a17f`). Only the kernel's build-ID varies between builds.
4. Record the decision with the exact digests (§1) in a review record outside
   the repository. Only then may `phase8-package.sh package` run, and only the
   owner may then approve one `fastboot boot`.
