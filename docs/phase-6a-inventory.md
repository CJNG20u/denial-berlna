# Phase 6A · berlna hardware dependencies

**Verified** means observed in the pinned sources, archived config, stock
DT or boot capture as indicated. These are offline findings. The only physical
baseline is [5H](../reports/phase-5h-physical-boot.md). **Assumption** marks
proposed sequencing and tests. **Inaccessible** marks unresolved hardware facts.
No driver or device-tree change is part of 6A.

## Evidence and scope

Use the [pinned URLs, branches and full commits](phase-6-plan.md#verified-source-map).
Below, **S** is the merged stock DT (both installed slots and the 17-12
package hash to the same DTB), **M** Motorola kernel-msm tag
`MMI-T1RM33.1-110-17-8-2` at `78c86034c`, **L** LineageOS lineage-24.0
kernel `78ec2cb07` and device `88e9c7a89`, **P** Linux Perpetua perpetua/v7.3
`0c4e7e76f`, **B** preserved 5H and repository `2c95bb2`.
Reproduction and tests are in the [6A report](../reports/phase-6a-progress.md).
M supplies drivers but lacks the board overlays. Resolve phandles in S,
including the selected panel, before interpreting L. No Android overlay can
be included directly in P.

**Verified platform boundary (B, P `kodiak.dtsi`).** The active diagnostic
path is U-Boot FIT → ARM64 Image → RAM init → configfs ACM on DWC3 a600000
in peripheral mode, plus simpledrm on the inherited 1080×2460 framebuffer
at 0xe1000000. Keep clocks and power domains retained, splash no-map,
ramoops, firmware-owned watchdog and all carveouts intact. Preserve TLMM
32–33, 48–51, 56–59 and the 13 GCC exclusions. USB HS PHY 88e3000 depends
on L2B 3.072 V, L1C 1.800 V and **L10C 0.880 V**. The last is shared with
DSI. No independent display consumer may drop or retune it.

| Consumer | Verified provider or dependency | 6A status |
|---|---|---|
| USB shell | Built-in QCOM DWC3, SNPS PHY, USB gadget, configfs ACM, U_SERIAL, static BusyBox | Preserve |
| Native display | RPMh regulators, SPMI, PM7325B LCDB/WLED, MDSS/DPU/DSI, apps SMMU | No native takeover |
| Touch | Stable panel, QUP SE13, TLMM, GPI DMA, Novatek volatile firmware | SPI13 off |
| Rendering | GPUCC, GMU, Adreno SMMU, OPP, interconnect, SCM and authenticated firmware | GPU off |
| Internal storage | UFS 1d84000, PHY 1d87000, SCSI UFS driver | Disabled in DT and driver absent |
| Power management | RPMh and CPU idle active, battery services and sustained thermal limits unverified | No sustained load or suspend validation |

## PM7325B bias and illumination

**Verified (S `qcom,spmi@c440000/qcom,pm7325b@3`, L
`berlna-sde-display.dtsi`, M `drivers/video/backlight/qcom-spmi-wled.c`
and `drivers/regulator/qpnp-lcdb-regulator.c`).** SID 3 supplies two
separate functions. Dubai's PM7250B on SIDs 8/9 cannot supply this map.

| Function | Effective stock data | Interpretation |
|---|---|---|
| WLED | Node name `qcom,wled@d800`, compatible `qcom,pm7325b-spmi-wled`, **reg 0xfb00 and 0xfc00** | Control and sink bases. Deriving 0xd800 from the label would address the wrong block. |
| Current and protection | String mask 7, full scale 25,000 µA, boost limit 1,050 mA, OVP 23,500 mV | L also lists 1,400 mA and 26,500 mV earlier. S resolves the duplicate assignments. M WLED5 tables encode the effective values. |
| WLED interrupts | SPMI tuples (3,0xfb,1,1), (3,0xfb,4,3), (3,0xfb,5,3) | OVP, pre-flash and flash. Keep flash/torch outside scope. M battery lookup in the flash-current path does not establish a backlight dependency. |
| Brightness | Panel levels 26–4095, default 2048, step pairs (490,5), (2047,6) | M `wled_set_brightness_step` uses intermediate levels with millisecond waits on upward crossings. S has auto-calibration, CABC selection 1 and LCD DCS/WLED HBM. No approval to exercise them. |
| LCDB | `qcom,lcdb-pm7325b` at 0xfd00, short-circuit IRQ (3,0xfd,1,1) | BST 4.7–6.4 V, LDO and NCP magnitude 4.4–6.0 V. S requests 8 ms each for power-up and power-down. |

**Verified (M lines 1025–1178, 1312–1354, 1599–1710, 2017–2025,
2443–2456, 2560–2578).** LDO and NCP operations share the same LCDB enable
and disable routines and mutex. Boost tracks the larger output magnitude
plus headroom (default floor 150 mV for this subtype), subject to limits.
The driver recognizes inherited enable state, handles soft start, checks
VREG_OK and tracks short-circuit shutdown. Delay table entries are 0/1/4/8 ms.
These constraints describe the downstream implementation. They are not
measured operating points or a safe programming recipe.

**Assumption for 6B.** Model one shared bias owner. Reject partial votes,
out-of-range inputs and unsupported delay encodings. Test inherited-on,
cold, partial failure, VREG_OK timeout, short circuit and rollback with
mocked I/O. Never disable an inherited supply or a remaining consumer's rail.
Validate WLED limits and step ordering independently. Keep brightness changes
blocked until scanout is valid. **Inaccessible** — actual inherited register
state, board current margin, ownership across firmware handoff, calibration
and safe fault recovery. P `qcom-wled.c` lacks the PM7325B match and a
matching LCDB regulator implementation was not located.

## Tianma NT36672E panel and scanout

**Verified (S primary display and panel phandles, L
`dsi-panel-mot-tiamma-nt36672e-678-1080p-video-common.dtsi`).**
The selected panel is `mipi_mot_vid_tianma_1080p_dsc_678`. S supply order
comes from `dsi_panel_pwr_supply_labibb`, not the AMOLED or generic list.

| Stock consumer | Resolved provider | Constraint |
|---|---|---|
| Panel entry 0 vddio | PM8350C L12C | 1.8 V, 62,000/80 µA enable/disable load, 20 ms post-on |
| Entry 1 lab | LCDB LDO | +5.6–6.0 V, no explicit post-on delay |
| Entry 2 ibb | LCDB NCP | Negative bias, magnitude 5.6–6.0 V, 20 ms post-on |
| DSI controller | PM7325 L6B plus refgen 88e7000 | 1.2 V, 8,350 µA controller load |
| DSI PHY | PM8350C L10C | 0.880 V, 37,550 µA, shared with USB |

- **Verified.** Reset TLMM 44, raw levels high 10 ms, low 2 ms, high 10 ms.
  Primary TE GPIO 80. DSI0 controller, PHY0, virtual channel 0, LP11 init,
  four lanes, burst video, 24 bpp input, EOT. S timing@0 contains 46 LP
  on-command records ending in sleep-out, 80 ms and display-on. LP off
  sends display-off, 16 ms, sleep-in, 70 ms. No command blobs are included.
- **Verified.** 1080×2460 at 144 Hz, H front/sync/back 32/4/16, V 60/10/10.
  Nominal raster rate is 1132 × 2540 × 144 = 414,040,320 pixels/s. Stock
  adjusts VFP for 144/120/90/60/50/48 Hz. The dummy panel's 60 Hz timing
  is unrelated. DSC uses 8 bpc, 8 compressed bpp, block prediction, two
  540×20 slices per packet and topology 1/1/1.
- **Verified (P).** MDSS ae00000 depends on DISPCC core GDSC, GCC,
  MDP0→EBI1 and APSS→display-config votes and apps SMMU stream 0x900,
  mask 0x402. DPU ae01000 → DSI ae94000 → 7 nm PHY ae94400 → panel.
  DSI uses byte/interface/pixel/escape/AHB/bus clocks, PHY PLL parents,
  CX and OPP. P `panel-novatek-nt36672e.c` only describes 1080×2408.
  Dubai supplies a 2400-line firmware framebuffer. Neither defines this panel.
- **Inaccessible.** Prove DSC encoder capacity (one hard slice encoder in
  `dpu_7_2_sc7280.h`), PPS, all-slices packet mode, actual lane rate, PHY
  tuning, link bandwidth and safe simpledrm handoff before native use.
  **Assumption** — blank before panel sleep, coordinate touch quiescence,
  then release only owned bias votes. The complete shutdown order needs review.

## Novatek SPI touch

**Verified (S `spi@a94000/novatek@0`, L `yupik-berlna-touchscreen.dtsi`,
`drivers/input/touchscreen/nova_0flash_mmi/nt36xxx.{c,h}`, P `kodiak.dtsi`
and `drivers/input/touchscreen/nt36536/`).**

- SE13 uses CS0 at up to 9.6 MHz. Both SPI drivers select mode 0. P uses
  function qup15 on TLMM 52–54 data/clock and 55 CS. L sleep states use
  GPIO function, drive 6 mA, bias off on data/clock and pull-up on CS.
  Exclude I²C/UART aliases. P needs GCC QUPV3 WRAP1 S5, GIC SPI 358,
  CX, QUP OPP, core/config interconnect votes and GPI DMA1 channel 5 TX/RX.
- Reset 105 flags 0. IRQ 81 raw flags 0x2001. L uses GPIO input,
  gpio_to_irq and rising-edge threaded IRQ with ONESHOT, as does P.
  Translate descriptor polarity explicitly. The vendor GPIO flag is not
  the mainline IRQ trigger specification. Supplier tm, 1080×2460,
  SW reset 0x3f0fe and fast-read control 0x3f310. M's nt36xxx is I²C.
- L and P share NT36675 trim patterns including 0x0d/0x20 with suffix
  72 66 03. P NT36675 uses old ISP registers and three-byte hardware CRC.
  P's SPI binding describes NT36532/536. Verify the actual trim before
  claiming a match. Dubai GT9916 at 1 MHz is unrelated.
- L device `init/load_touch.sh:39–43` selects
  `novatek_ts-NT36675-21061805-603a-berlna.bin` for Tianma. The 17-12
  vendor firmware directory contains that name, an EVT alternative and
  a manufacturing image. No firmware is approved or bundled. S requests
  reload on resume and links the touch controller to the panel.
- **Inaccessible.** No explicit dedicated touch supply in S. Shared VDDIO
  and bias lifetime are an **Assumption**. Resolve regulator ownership,
  reset ordering, installed firmware provenance, volatile load timing and
  input packet validation before accepting any controller writes.

## Adreno 642L

**Verified (S KGSL 3d00000, M `drivers/gpu/msm/adreno-gpulist.h`,
P `kodiak.dtsi` and `drivers/gpu/drm/msm/adreno/a6xx_catalog.c`).**

| Block | Dependencies |
|---|---|
| GPU 3d00000 | Stock Adreno642Lv1 ID 0x06030500 maps to P adreno-635.0. 512 KiB GMEM, GIC SPI 300, GMU phandle, Adreno SMMU streams 0/1 mask 0x400, GFX3D→EBI1 and speed-bin-dependent OPP table (315–900 MHz entries). |
| GPUCC 3d90000 | RPMh CXO, GCC GPU GPLL0 and divided source. Provides clocks, resets, CX/GX GDSCs. SC_GPUCC_7280 is modular and absent from B's initramfs. |
| GMU 3d6a000 | RSCC and PDC regions, IRQs 304/305, CX/GX, 200 MHz MIN_SVS OPP, SMMU stream 5 mask 0x400. GPUCC CX_GMU, CXO, AHB, HUB_CX_INT, HLOS1 SMMU vote plus GCC DDRSS GPU AXI and MEMNOC. |
| Adreno SMMU 3da0000 | CX, GCC GPU MEMNOC/SNOC DVM, GPUCC AHB, HLOS1 vote, CX_GMU, HUB_CX_INT and HUB_AON. Separate from apps SMMU 15000000. |
| Secure firmware | P and M agree on a660_sqe.fw and a660_gmu.bin. P expects a660_zap.mbn, SCM authentication and no-map ZAP region 0x8b71a000 + 0x2000, matching S. The 17-12 vendor directory's a615_zap files and dubai's ZAP path are unacceptable substitutes. |

**Verified.** B disables GPU and eFuse access. P references GPU speed-bin
NVMEM under the disabled provider. GPUCC, GMU and Adreno SMMU nodes have
no disabling status. The [fixture](../tests/fixtures/phase5h.json) records
an SMMU supplier wait and -110 after the init summary. **Assumption** —
absent GPUCC explains this. **Inaccessible** — safe speed-bin selection
without relaxing eFuse protection, valid OPP subset, authentication, runtime
clocks and DMA isolation. Resolve these before any render submission.
