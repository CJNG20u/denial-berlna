# Phase 6C · Tianma NT36672E panel and DSC feasibility

**Verified on host** against 6B base `63d6724c6a93637973658e6371d70eb4b02fe2e5`.
One 1080×2460 mode fits the software constraints tested here. The pinned
drivers agree on the compressed picture parameters and packet size. The
single DSC engine can be allocated for this topology in the host model.

**Recommendation** — GO for isolated 6D host implementation and negative
tests. NO-GO for native takeover, physical use or [recovery](../docs/recovery-readiness.md).
Sustained single-encoder throughput, real clocks and safe ownership transfer
remain open. This report grants no device approval.

## Verified sources and command identity

Use the [pinned source map](../docs/phase-6-plan.md#verified-source-map)
for S (effective stock), M (Motorola), L (LineageOS) and P (Perpetua).
File references below are relative to those revisions.

| Evidence | Finding |
|---|---|
| S | The primary display phandle selects `mipi_mot_vid_tianma_1080p_dsc_678` on DSI0/PHY0. The verified timing is `qcom,mdss-dsi-display-timings/timing@0`. Physical size is 69 × 157 mm. |
| M | `git ls-tree -r --name-only 78c86034c0606de627dd3592d889543749703f4d` contains neither the NT36672E board table nor the downstream display techpack. **Inaccessible** — independent comparison to Motorola's shipping driver. |
| L | The vendor QCOM DTSI `dsi-panel-mot-tiamma-nt36672e-678-1080p-video-common.dtsi` matches both S streams byte for byte. Under `techpack/display/msm`, `dsi/dsi_panel.c` parses the records and handles reset, LP11 and touch power policy. `dsi/dsi_display.c` derives VFP and schedules PPS after panel enable and before video on the normal cold path. |
| P | `drivers/gpu/drm/panel/panel-novatek-nt36672e.c` uses four lanes and RGB888, a 1080×2408 mode at 181690 kHz, a different reset pulse and command table, and no berlna DSC setup. Keep that compatible unchanged. |

The [offline extractor](../scripts/host/phase6c.py) requires the pinned stock
DT digest, 6A phandle and electrical checks, LP states, public source equality
and the command digests below. It reads local Git blobs at the pinned commits.
Only the public table is converted to C in temporary storage. The host test
reconstructs each header and payload from the actual replay and compares the
entire 434 bytes to the verified streams.

| S property | Records | Bytes including headers | SHA-256 |
|---|---:|---:|---|
| `qcom,mdss-dsi-on-command` | 46 | 418 | `5e3cb53e620870310e1b8f0ec5230a531a75d853c7f558b530b7221f6dec0b32` |
| `qcom,mdss-dsi-off-command` | 2 | 16 | `13a7314a83fa91a92f1f4b39bea174b3bf3b69d8cb3ebac9583353ac7deb3bc5` |

Each header holds type, last, VC, ACK, post-wait in ms and big-endian
16-bit length. All are last=1, VC=0, ACK=0. Records 1–30 are generic long
writes (type 0x29, including short payloads), 31–41 DCS 0x15, 42 DCS
0x39, 43–44 DCS 0x15. Preserve the brightness and CABC data as inert trace
entries. The first 44 have zero waits. Records 45–46 use DCS type 0x05
for sleep-out (0x11, 80 ms) then display-on (0x29, 0 ms). Shutdown uses
0x05 for display-off (0x28, 16 ms) then sleep-in (0x10, 70 ms). PPS is a
separate event. No extra DCS commands were inferred.

## Verified mock sequencing and isolation

The [DRM candidate](../kernel/phase6c/linux-panel.c) describes a four-lane
RGB888 burst video link, LP commands, EOT enabled by default, one preferred
mode and all slices in one packet. The proposed compatible
`motorola,berlna-tianma-nt36672e` appears in a [disabled standalone graph](../kernel/phase6c/fixture.dts).
The object has no probe, registration, DSI attach, hardware transport or
in-tree selection. Its PPS event models ordering only. The host harness
checks the actual parameter bytes separately.

[Panel state](../kernel/phase6c/panel.c) uses [6B RAM operations](../kernel/phase6b/pm7325b.c).
The trace supplies the packet delays once. Standalone 6B retains its own
waits. The [electrical inventory](../docs/phase-6a-inventory.md) applies.

1. Require explicit simulated LP11 readiness and touch release, no pre-held
   bias, no inherited state or light, and healthy rails. The mock leaves
   PM8350C L10C at the observed 880 mV with no display vote.
2. L12C VDDIO 1.8 V and 20 ms, shared LCDB LAB then IBB within the stock
   5.6–6.0 V magnitude bounds and 20 ms after IBB. No new setpoint.
   TLMM 44 raw high 10 ms, low 2 ms, high 10 ms. Replay ON and mark PPS
   staged after 142 ms cumulative modeled waits. No scanout or WLED.
3. S enables `qcom,tp_state_check_enable`. L `panel_power_is_alway_on`
   depends on panel notifications. Veto shutdown if touch release or link
   readiness is unknown. For full shutdown replay OFF, then model the
   separate 5 ms in L `dsi_panel_power_off` before reset low, drop IBB and
   LAB votes and release owned I/O only when unused. Total 233 ms of waits.
4. **Assumption** — fail closed on ambiguous transfers. Before commands,
   use 6B rollback. A packet or PPS failure latches a fault, retains the
   votes and blocks retries. A failed final bias disable keeps paired
   ownership. No physical recovery sequence is inferred.

## Verified mode and DSC calculations

**Assumption** — choose one fixed 60 Hz candidate from S's immediate VFP
list. Only 144 Hz has a full base tuple. L
`dsi_display_dfps_calc_front_porch` computes 60 + 2540 × (144 − 60) / 60
= 3616 lines. Lower refresh reduces frames per second while preserving
line rate. Cold start at that VFP remains unverified.

| Quantity | Stock base | Fixed candidate |
|---|---:|---:|
| Horizontal active / front / sync / back | 1080 / 32 / 4 / 16 | same |
| Vertical active / front / sync / back | 2460 / 60 / 10 / 10 | 2460 / 3616 / 10 / 10 |
| Totals and refresh | 1132 × 2540 × 144 | 1132 × 6096 × 60 |
| Logical pixels/s | 414,040,320 | 414,040,320 |
| Compressed timing cycles/s | 150,693,120 | 150,693,120 |

P paths below are under `drivers/gpu/drm/msm` except where indicated.
The [helper tests](../tests/phase6c-pps.c) compile the pinned calculations
with host types and mock register access. The [link tests](../tests/phase6c-link.h)
exercise one unbonded D-PHY and one unscaled XRGB8888 primary.

- **PPS** — S omits version and SCR overrides. L defaults to DSC 1.1,
  SCR 0. P `dsi_populate_dsc_params` selects 1.1 pre-SCR. Use 8 bpc,
  8 compressed bpp (128 in sixteenths), RGB conversion, block prediction,
  9-bit line buffer depth, two 540×20 slices across and 123 rows.
  L `sde_dsc_helper.c` and P `drivers/gpu/drm/display/drm_dsc_helper.c`
  produced identical 128-byte PPS for ID 0. This comparison uses the same
  normalized inputs and P struct layout. No captured panel PPS is available.
- **Transport** — L computes a 540-byte chunk per slice line.
  P `dsi/dsi_host.c` checks divisibility and uses
  `MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT` at attach. One video packet per
  active line, WC 1080, EOL remainder 0, type 0x0b, packet-count encoding
  0. The mock video control word is `0x04380b01`. Omitting grouping gives
  two 540-byte packets and `0x021c0b41`, violating S. No command-mode +1.
- **Clocks** — P uses logical DRM clock 414040 kHz (59.999954 Hz).
  Compression replaces only the active width with 360 cycles, keeping 52
  blanking cycles. L `dsi_h_total_dce` and `dsi_panel.c` yield 150693 kHz.
  P computes floor(414040000 × 412 / 1132) = 150,693,003 Hz and
  floor(pclk × 24 / 32) = 113,019,752 byte/s per lane, or 904,158,016
  bit/s before PLL rounding. The active-line payload plus six bytes of
  long-packet overhead needs 794,430,720 bit/s per lane at nominal line
  rate. Remaining time also carries sync, blanking, EOT and transitions.
  `dsi/dsi_manager.c` checks the byte rate against OPP ceilings. The first
  `kodiak.dtsi` DSI OPP is 187.5 MHz. OPP coverage alone cannot prove lock.
- **Routing** — `kodiak.dtsi` and `disp/dpu1/dpu_kms.c` select SC7280
  DPU 7.2. `catalog/dpu_7_2_sc7280.h` exposes one DSC_0 and INTF_1 for
  DSI0. `dpu_crtc_get_topology` selects 1 mixer / 1 DSC / 1 interface,
  agreeing with S. The pinned `_dpu_rm_dsc_alloc` accepts PP0 or PP2 for
  DSC_0 in a synthetic resource map. PP3, occupied DSC and a second encoder
  request fail. LM0 → PP0 → DSC0 → INTF1 is the proposed route.
- **Encoder** — DPU major 7 selects `dpu_hw_dsc_1_2.c`. Without merge,
  two soft slices fit its active-slice field. The catalog feature
  `DPU_DSC_NATIVE_42x_EN` gives output buffer max address 2400 / 2 / 2 − 1
  = 599. `dpu_encoder_dsc_initial_line_calc` gives ceil((2 × 84 × 3 + 512
  + 47) / 540) = 2 initial lines. These checks establish representability.
  No measured or guaranteed per-encoder sustained rate was found.
- **Fetch and vote** — P `dpu_plane.c` uses 1080 × 6096 × 60 = 395,020,800
  pixels/s. The 24-line prefill requirement falls within vertical blanking.
  Four bytes per pixel give 1,580,083,200 B/s. `dpu_core_perf.c` applies
  the catalog's 120% factor for 1,896,099,840 B/s. With one mdp0-mem path
  the modeled average is 1,896,099 kB/s and peak 1,896,100 kB/s, above the
  1,600,000 floor and below the 8,800,000 check. At 105% the mixer needs
  414,771,840 Hz, between 380 MHz and 506,666,667 Hz MDP OPPs.

## Verified host tests and failures

Run `tests/check-phase6c.sh` with the private effective DT, local L and P
Git objects, prepared 5H Kbuild tree, preserved config, host C compiler,
dtc and LLVM tools. Generated tables, helper code, DTB and object stay in
scratch. Use `tests/check-phase6b.sh` and the
[6A reproduction suite](phase-6a-progress.md#reproduce-without-rebuilding)
for the independent baseline checks.

| Test | Result |
|---|---|
| 6C Python | 7/7 passed, including all 434 prefix truncations and 434 single-byte mutations, duplicates, reordering, 8 rejected fixture changes, trace and arithmetic |
| ASan + UBSan | 4 panel groups passed including 48 packet failure positions, PPS failure, short, timeout, ownership and L10C drift. P and L PPS, timing, route and vote inputs passed |
| Standalone Kbuild and dtc | AArch64 relocatable object passed W=1 and warnings as errors. DRM API references present, registration and transport checks clean. Fixture compiled and graph checked |
| 6B | 8 RAM groups, ARM64 adapter, 22 binding mutations, both archived DTs and USB-only L10C passed |
| 6A and earlier | 101 Python tests, storage, initramfs and 8 DT mutation checks passed. Placement remains GUARDED |
| Generic QEMU with preserved inputs | 8 initramfs markers, chainload including negative cases, 20/20 framebuffer checks passed |
| [5H baseline](phase-5h-physical-boot.md) | Pinned manifest and all 32,196 files reverified. Image SHA-256 `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` |

Initial host compilation needed the tests include directory and removal of
a duplicate DSC macro. The DPU shim needed the upstream rectangle member
names. Initial ARM64 compilation lacked the DRM modes header. Corrected
all three issues and reran. CI skip requested to keep automatic packaging
idle. No diagnostic rebuild, device access, storage change or bootable DT edit.

## Inaccessible and remaining 6D gates

Start with a disabled graph and mocked atomic resource reservation. Check
actual CCF rounding, PLL divisors, PHY tuning and LP11 ordering, DPU
throughput, interconnect votes and underrun margins. Audit PPS transport,
panel cold-start acceptance, touch hold and reset policy, inherited rails,
brightness/CABC and fault containment. Require a single framebuffer owner,
retained splash reservation, apps SMMU mapping and independent ACM before
any handoff review. Keep GPU, internal storage and physical experiments off.
