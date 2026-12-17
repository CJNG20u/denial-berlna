# Phase 6 · From the firmware console to native graphics and input

**6A–6D host checks implemented.** See the [inventory](phase-6a-inventory.md) and
[results](../reports/phase-6a-progress.md). The [5H diagnostic session](../reports/phase-5h-physical-boot.md)
is the regression baseline. This is a historical Phase 6 plan; it does not
govern current Phase 9 work or authorize device access. Phase 9 RAM-only
diagnostics use [recovery-readiness §9](recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-23)
and the exact operation record. Permanent installation remains subject to
full recovery readiness, an operation-specific review, and explicit owner
approval for each write. Keep internal storage disabled in the Phase 6
milestones below.

## Verified source map

Use these revisions for file references below. Android sources supply facts
to check against the board, never a mainline binding or a drop-in DTS.

- **P** · [Linux Perpetua, perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8).
  Under `arch/arm64/boot/dts/qcom/`, `sm7325.dtsi` includes `kodiak.dtsi`.
  Compare `sm7325-motorola-dubai-common.dtsi` and the dubai DTS variants.
- **M** · [Motorola kernel-msm, tag MMI-T1RM33.1-110-17-8-2](https://github.com/MotorolaMobilityLLC/kernel-msm/tree/78c86034c0606de627dd3592d889543749703f4d).
  Verified with `git rev-parse 'MMI-T1RM33.1-110-17-8-2^{commit}'`.
  The tag object begins `42d38240`. This checkout lacks the berlna board overlays.
- **L** · [Lineage kernel, lineage-24.0](https://github.com/LineageOS/android_kernel_motorola_sm7325/tree/78ec2cb07da62f0828ee33b28d98ed8a7d40d43c/arch/arm64/boot/dts/vendor/qcom)
  and [berlna device files, lineage-24.0](https://github.com/LineageOS/android_device_motorola_berlna/blob/88e9c7a895e47e40700008c9f9a27530516d38fe/proprietary-files.txt#L374-L378).
- **S** · Private effective stock DT. `sha256sum` on both installed-slot
  reconstructions and the 17-12 package gives
  `bf1af45a4403889250d50598c88cdb7b55f2a8c0960a43f505a43ec1edb6abbd`.
  See [installed evidence](../reports/phase-3.6-installed-firmware.md) and
  [offline analysis](../reports/phase-5e-progress.md). Matching DTs do not
  establish firmware interchangeability.
- **B** · [berlna DTS at a1bf023](https://github.com/CJNG20u/denial-berlna/tree/a1bf023b83982cd665ffbd47ea98feffc34a1ac4/device/berlna),
  preserved 5H payload DTB, config and initramfs. Inspect the actual payload
  with `scripts/firmware/memory_contract.py` (Fdt, parse_fit, verify_fit_hashes).

## Verified comparison and unresolved dependencies

| Area | Edge 30 (dubai) / shared code | Edge (2021) berlna |
|---|---|---|
| Scanout | P dubai uses a 1080×2400 simple framebuffer. It supplies no working berlna panel graph. | B inherits 1080×2460, stride 4320, at 0xe1000000. S and L identify Tianma NT36672E video LCD. P `panel-novatek-nt36672e.c` has a single 1080×2408 mode. The 6C board candidate is isolated. |
| Power | P dubai uses PM7250B on SIDs 8/9. | S PM7325B SID 3, WLED node named @d800 with registers at fb00/fc00, LCDB at fd00. M `drivers/video/backlight/qcom-spmi-wled.c` has PM7325B branches and `drivers/regulator/qpnp-lcdb-regulator.c` has chip-specific settings. P `qcom-wled.c` lacks that match and no corresponding LCDB driver was found. B only pins USB rails. |
| Touch | P dubai SPI13 Goodix GT9916, 1 MHz, 1080×2400. | S and L `yupik-berlna-touchscreen.dtsi` identify Novatek, SE13 at a94000, CS0, 9.6 MHz maximum, TLMM 52–55, IRQ 81, reset 105, 1080×2460. M `drivers/input/touchscreen/nt36xxx` registers I²C. P has a separate SPI candidate. |
| GPU | P dubai enables GPU and selects its own signed `qcom/sm7325/motorola/dubai/a660_zap.mbn`. | S pairs A642L with 0x06030500. P calls it adreno-635.0 and matches that ID in `drivers/gpu/drm/msm/adreno/a6xx_catalog.c`. M `drivers/gpu/msm/adreno-gpulist.h` A642L agrees on 512 KiB GMEM, `a660_sqe.fw`, `a660_gmu.bin` and ZAP basename `a660_zap`. B disables GPU. |

**Verified configuration gap.** B has simpledrm, no DRM_MSM and no
TOUCHSCREEN_NT36536_SPI. SPI_QCOM_GENI, DRM_PANEL_NOVATEK_NT36672E,
BACKLIGHT_QCOM_WLED and SC_GPUCC_7280 are modules. The archived initramfs
tree contains no kernel modules. In the payload, GPUCC (3d90000), GMU
(3d6a000) and Adreno SMMU (3da0000) have no disabling status even though
the GPU is disabled. P connects that SMMU to GPUCC clocks. MDSS uses the
apps SMMU instead. **Assumption** — unavailable GPUCC explains the observed
timeout. A successful probe with dependencies present would test this.

## Proposed milestones and exit tests (Assumptions until demonstrated)

Use separate future output directories and explicit config/DT deltas for
each step. Never reuse a 5H output path. Require host schema, storage and
initramfs checks, memory placement, QEMU chainload and breadcrumb regressions
for each candidate. Preserve firmware-owned GPIO and clock exclusions,
reserved memory, USB rails, ACM diagnostics and existing watchdog policy.
Recheck the baseline manifest. A failed check blocks promotion. Keep the last
passing artifact separate. No automatic retry or hardware fallback.

### 6A · Host evidence and test fixtures (verified against 5H)

Build a traceable resource table from S, M and L covering supplies, consumers,
pin states, polarity, reset timing and firmware provenance. Cross-check
effective DT values over duplicate overlay assignments. Capture the expected
5H markers and late probe failures in sanitized fixtures. Check the exact
future initramfs dependency closure and RAM budget against the placement
contract. Pass when missing supplies, storage enablement, reserved GPIO use,
unknown firmware and oversized payloads fail host validation.

### 6B · LCD power and backlight

**Verified on host** — [6B results](../reports/phase-6b-progress.md).
Model checks passed. Real PMIC programming and hardware acceptance remain blocked.

After 6A, derive PM7325B SPMI children and bindings for LCDB boost, positive
and negative bias, panel I/O and WLED. Reconcile M with L
`berlna-sde-display.dtsi`, including the 8 ms bias delays, string mask,
current limits, protection thresholds and brightness curve. Audit shared
consumers and bootloader ownership before any takeover. Model prepare,
unprepare and partial failure rollback separately. Keep high brightness,
CABC and dynamic refresh out of the first scope.

Pass host tests for sequencing, bounds and fault handling without hardware.
Physical acceptance later requires stable bias and bounded, reversible
brightness changes on a valid scanout without flicker, faults or ACM loss.
If safe isolated backlight control cannot be established, defer that
physical check until 6D. Never infer electrical compatibility from a name.

### 6C · Panel and DSC feasibility

**Verified on host** — [6C report](../reports/phase-6c-progress.md).
The 46 ON and two OFF packets match S and L. The fixed 60 Hz VFP model,
128-byte PPS, packet grouping and one-engine allocation passed offline.
**Inaccessible** — cold start, sustained DSC rate and PHY margin. Keep
the [fixture](../kernel/phase6c/fixture.dts) disabled and outside B.

Use L `dsi-panel-mot-tiamma-nt36672e-678-1080p-video-common.dtsi` and S
panel `mipi_mot_vid_tianma_1080p_dsc_678`. Derive a dedicated compatible,
four-lane burst video link, reset on TLMM 44, rail delays, DCS initialization,
sleep and shutdown. S gives 144 Hz base timing, horizontal front/sync/back
32/4/16 and vertical 60/10/10. The 60 Hz option is in a variable front
porch list. Derive and validate one fixed mode before offering others.
Do not transplant the unrelated 60 Hz timing or the 2408-line driver table.

Check DSC 8 bpc, 8 compressed bpp, two 540×20 slices per packet.
P `disp/dpu1/catalog/dpu_7_2_sc7280.h` under `drivers/gpu/drm/msm`
exposes one hard slice encoder. Prove two-slice throughput and routing,
including `dsi/dsi_host.c` packet grouping via
`MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT`. Pass when PPS, packet size,
pixel and lane clocks, bandwidth vote and DPU resource allocation agree
in host tests. Block native takeover if any remain unresolved.

### 6D · Native DRM/KMS without GPU rendering

**Verified on host** — [6D report](../reports/phase-6d-progress.md). A
scratch-only board candidate, real panel driver, MDSS late-reset patch and
`DRM_MSM` build compile for ARM64. Handoff, flips and recovery passed
**in simulation only**. Computed PHY timing differs from stock in six
bytes; [6E](../reports/phase-6e-progress.md#phase-6d-phy-timing-revisited)
found that only a link never taken over uses it. B and the active console
are untouched. Physical use remains NO-GO.

Join 6B and 6C. Review DRM_MSM, KMS, MDSS, DPU, DSI and 7 nm PHY dependencies.
Wire P `mdss`, `mdss_mdp`, `mdss_dsi`, `mdss_dsi_phy` and reciprocal
panel endpoints, supplies, clocks, power domains, interconnects and apps
SMMU. Require one framebuffer owner, explicit simpledrm handoff, no early
writes after takeover and retained splash reservation. Keep ACM independent
of display success. Check routing and atomic state with GPU disabled.

Pass later with an MSM connector and expected mode, visible CPU-filled
test pattern, atomic flips, vblank progress and blank/unblank recovery.
Reject underruns, IOMMU faults, duplicate ownership or a result visible
only via simpledrm. Preserve 5H as the separate console reference.

### 6E · Novatek input

**Verified on host** — [6E report](../reports/phase-6e-progress.md). The P
SPI driver gains a `novatek,nt36675-spi` variant: L's 65-byte packed
report with checksum, read-only identification through the stock reset
register, L's CRC download order, an untouched reset line and a pinned
firmware digest. The SPI13 candidate sits on top of 6D. Host tests run
the patched decoder and parser against L's code. The ARM64 module links.
Physical use remains NO-GO.

Host work can follow 6A. Physical validation depends on stable panel power.
P `drivers/input/touchscreen/nt36536/nt36xxx_mem_map.h` includes NT36675,
but `novatek,nvt-ts-spi.yaml` describes NT36532/536. Verify trim ID, reset
and fast-read addresses (L 0x03f0fe and 0x03f310), packet format, checksums
and IRQ polarity before extending the binding or driver. Keep competing
SE13 functions disabled. Define active/sleep pinctrl, IRQ, reset, supplies,
panel link, coordinate range and firmware-name.

L and the private 17-12 vendor tree list
`vendor/firmware/novatek_ts-NT36675-21061805-603a-berlna.bin` alongside
EVT and manufacturing variants. **Inaccessible** — exact installed runtime
selection and compatibility. Require verified provenance and hash for
volatile loading after panel power-up. Reject ambiguous selection. Pass
packet replay with malformed input, then verify later multitouch tracking,
corners, orientation, release and reinitialization without stuck contacts,
IRQ storms or display resets.

### 6F · Adreno and Freedreno

Independent of touch. First isolate GPUCC, GMU, power domains, OPP and
interconnect votes and Adreno SMMU. Require the late timeout to disappear
with correct binding and translation before any submission. Audit the ZAP
carve-out and SCM authentication. P expects `a660_zap.mbn`. The inspected
17-12 vendor firmware directory contains `a615_zap.*`. **Inaccessible** —
approved matching berlna ZAP and authenticated runtime firmware set.
Do not substitute dubai files or rename an unrelated blob. Keep private
firmware off Git and out of public CI.

Then require an MSM render node, authenticated firmware, a pinned Mesa
Freedreno build recognizing 0x06030500 and a correct offscreen GLES
readback with fence completion. Confirm the renderer and GPU activity
to exclude software fallback. Reject hangs, faults or thermal anomalies.
Track Turnip/Vulkan separately from GLES.

### 6G · Mesa and Wayland

After 6D, test a minimal RAM-only ARM64 environment with libdrm, seat
management, libinput and a software Wayland compositor first. After 6E/F,
compare with GBM/EGL Freedreno, DMA-BUF format/modifier negotiation,
atomic presentation and touch rotation. Require correct client rendering,
buffer reuse and frame completion. Test DRM timeline syncobjs and Wayland
`linux-drm-syncobj-v1` acquire/release under load, including client exit.
Protocol advertisement alone cannot demonstrate synchronization.

### 6H · Denial Mobile, then Droidloom

Use the [compatibility audit](denialos-compatibility.md) as the starting
requirements list. Pin and audit the actual Arch Linux ARM packages and
Smithay shell, remove installer and persistent mount assumptions and
prove a bounded RAM-only session fits. Require shell launch, touch navigation
and application lifecycle with ACM retained. If the footprint exceeds the
reviewed budget, stop here with host-only userspace tests.

Gate Droidloom separately on 6G explicit sync, isolated namespaces, cgroups,
private binderfs, Android runtime dependencies and permissions. B enables
USER_NS, CGROUPS, ANDROID_BINDER_IPC and ANDROID_BINDERFS. Verify isolation
and cleanup, then one test app's input, presentation and exit. **Inaccessible**
until tested — Denial and Droidloom compatibility, battery management and
sustained thermal safety. Defer long sessions until power monitoring is
validated. Installation, storage, radios and general suspend remain outside scope.
