# Phase 6E · Novatek NT36675 SPI touch candidate

**Verified on host** against the 6D base `cf8bd9178c6457bfb3242048800ec666cb791f45`.
The Perpetua NT365xx SPI driver is adapted for berlna's NT36675, not
replaced. A board DT candidate on top of the 6D display candidate enables
SPI13, GPI DMA 1 and the touch node. The patched driver links as an ARM64
module in a scratch directory against the separate 6D object tree. Its
report decoder, recovery checks, reset-state poll and firmware header
parser are compiled on the host from the patched sources and checked
against Lineage's code. Nothing was loaded, packaged or booted. No device
access, flashing, firmware loading, PMIC write, storage change or 5H
rebuild was performed.

**Recommendation** — NO-GO for Phase 6F hardware work, and not yet GO for
6F host work either (see [6F](#phase-6f-adreno-go--no-go)). The touch
candidate needs independent review. Every physical step needs the
display path first, and [recovery](../docs/recovery-readiness.md) remains
NO-GO. This report grants no approval.

Source letters: **P** Perpetua `perpetua/v7.3`
`0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`, **L** LineageOS kernel
`lineage-24.0` `78ec2cb07da62f0828ee33b28d98ed8a7d40d43c` and device tree
`88e9c7a895e47e40700008c9f9a27530516d38fe`, **M** Motorola `kernel-msm`
`78c86034c0606de627dd3592d889543749703f4d`, **S** the private effective stock DT.

## What is real and what is simulated

| Artifact | Kind | Status |
|---|---|---|
| [Driver and binding patch](../kernel/phase6e/0001-input-nt36536-add-berlna-nt36675-variant.patch) | Real kernel change to P `drivers/input/touchscreen/nt36536/` | Applies to the pinned tree in scratch. ARM64 `nt36536_ts.ko` links. Pinned tree unmodified |
| [Report decoder](../kernel/phase6e/0001-input-nt36536-add-berlna-nt36675-variant.patch) (`nt36xxx_report.h`) | Real code, shared | The same header the module compiles, run on the host |
| [Touch DT](../kernel/phase6e/berlna-touch.dtsi), [composition](../kernel/phase6e/candidate.dts) | Real DT | Compiled to a scratch DTB only. Schema clean. Not in `device/`, any Makefile, payload or FIT |
| [Config delta](../kernel/phase6e/touch.config) | Real Kconfig | Not applied to any tree. The module builds out of tree (`M=`) against `$OUT_DIR/phase6d-kbuild` |
| [Host tests](../tests/phase6e.c) | Real functions, simulated bus | Candidate and Lineage functions extracted verbatim by [`phase6e.py extract`](../scripts/host/phase6e.py). SPI reads and sleeps are test doubles |
| Frames | **Synthetic** | Built in L's berlna layout. No frame was ever captured from the controller |

## Implementation comparison

M's `nt36xxx` is an I²C driver. It shares the packed report layout and
has an NT36675 memory map. It was not compared further. L's `nova_0flash_mmi` is the berlna build (`lineage_berlna.config`:
`TOUCHSCREEN_NT36xxx_HOSTDL_SPI_MMI=m`). P's `nt36536` is a mainline-style SPI
driver with a DRM panel follower and the same host-download core.

| Topic | L (berlna build) | P (unmodified) | Candidate |
|---|---|---|---|
| Report | 65 bytes, 12-bit packed x/y, checksum at byte 65. `CONFIG_INPUT_HIGH_RESOLUTION_N` exists in no Kconfig | 300 bytes, 16-bit x/y, no checksum | `novatek,nt36675-spi`: L's layout and checksum. NT36536 unchanged |
| Pressure | low byte, high byte at 63/64 for contacts 0–1, ≤ 1000 | fixed 1 | as L |
| Identification | reads trim id at 0x1F64E (`NVT_CONFIG_CHIP_VER_1` unset), reset via DT `0x3F0FE` | writes zeros to the trim address, then reads. Tries 0x1FB104 with reset 0x1FB43E first | read only, 0x1F64E then 0x3F004, reset only at 0x3F0FE. Rejects ids that select any other memory map |
| Trim ids for NT36675 | 0D/20/0E/0C-72-66-03, 00-80-66-03, FF-75-66-03 | the same plus FF-77-66-03 | P's table, restricted to `NT36675_memory_map` |
| Memory map | `BLD_CRC_EN_ADDR` 0x3F30E | lacks it. Other NT36675 keys identical | adds 0x3F30E |
| Host download | bootloader reset, image to SRAM, CRC banks, BLD CRC enable, FW CRC, boot ready | CRC banks before the image, no BLD CRC enable | L's order when the map has `BLD_CRC_EN_ADDR` |
| Reset GPIO 105 | `NVT_TOUCH_SUPPORT_HW_RST 0`: never touched | held low at probe, released | claimed `GPIOD_ASIS`, never driven |
| IRQ | GPIO 81, rising, oneshot | same | same |
| Firmware | `load_touch.sh` selects `novatek_ts-NT36675-21061805-603a-berlna.bin` for `tianma`, forces reflash | any file passing the end-flag and version checks | as P, but only the image whose SHA-256 is pinned. Others get `-EPERM` before parsing |
| Flash and test | MP self-test code (`nt36xxx_mp_ctrlram.c`) | no flash function | none (checked: no erase/program path) |

**Verified** — the P `nvt_bin_header_parser()` reads `fwdata` at offsets
taken from the image before checking them, for ILM/DLM CRCs and overlay
headers. AddressSanitizer reproduces a heap overread with a crafted
header (`tests/phase6e.c orig-oob`). The candidate bounds-checks each
offset and assembles 32-bit words unsigned. All three private images
produce the same partition map as the unpatched parser.

**Difference kept** — P's `nvt_fw_crc_enable()` clears six event-buffer
bytes and writes 0xAE plus a zero. L clears one and writes 0xAE alone.
Both write only volatile SRAM in the event buffer. **Assumption** — the
extra zero bytes are harmless on NT36675.

## Board candidate

All values from S unless noted, enforced by
[`phase6e.py`](../scripts/host/phase6e.py) with 23 rejected mutations:

- `&qupv3_id_1` (SMMU 0x43, as S), `&gpi_dma1` (channels 0x1e, SMMU 0x56,
  as S) and `&spi13` enabled. Every other wrapper-1 engine, including the
  I²C and UART personalities of SE13, stays disabled.
- `dmas` GPI channel 5, SPI protocol, as S `<gpi 0/1 5 1 64 2>`. **Inaccessible** —
  whether the QUP firmware put SE13 in GSI or FIFO mode. The GENI driver
  handles both.
- Pins: active 52–55 `qup15`, 6 mA, no bias. Sleep 52–54 `gpio`, no bias;
  CS 55 `gpio`, pull-up (S `qupv3_se13_spi_sleep` and `_cs_sleep`). No other
  enabled node claims 52–55, 81 or 105. The stock audio states on GPIO 105
  and the touch states `ts_active`/`ts_*_suspend` are unreferenced in S;
  the candidate references none either.
- Touch: CS0, 9.6 MHz, IRQ `<&tlmm 81 GPIO_ACTIVE_HIGH>`, reset
  `<&tlmm 105 GPIO_ACTIVE_LOW>` (L releases by driving high), `panel = <&panel>`,
  fast read 0x3f310, 1080 × 2460 and 69 × 157 mm, no supply, no pen, no
  inversion or swap. S `novatek,def-max-resolution` is 1080 × 2460 and L reports
  raw coordinates, so orientation is identity.
- Clock: the pinned GCC table for wrapper-1 SE5 and GENI's matching rule
  give a 19.2 MHz SE clock and exactly 9.6 MHz SCLK for either oversampling.

## Power ownership

The touch side has no rail of its own in S. The candidate driver imports
no regulator, regmap, SPMI, backlight, DSI or pin-control symbol. It never
drives GPIO 105. It follows the 6D panel through `devm_drm_panel_add_follower`:
it waits up to 6 × 200 ms for the panel to be prepared, then defers, and
it suspends before the panel unprepares. The 6D panel keeps VDDI and the
inherited bias whenever the display was lit at boot. USB ACM, L10C and the
other 6D invariants are checked unchanged by the same script.

**Assumption** — on this TDDI, the panel's reset (TLMM 44) resets the touch
MCU too, which is why stock never drives TLMM 105. **Inaccessible** — the
level ABL leaves on TLMM 105.

## Firmware provenance

| Image (private, never in Git) | SHA-256 | End flag, version | Use |
|---|---|---|---|
| `novatek_ts-NT36675-21061805-603a-berlna.bin` | `d7ff2fcb…2239c538` | NVT, 0x05 | Selected by L for Tianma. **Pinned** |
| `mp-novatek_ts-NT36675-21061805-603a-berlna.bin` | `2823aae6…264281d11` | NVT, 0x05 | Manufacturing test. Refused |
| `novatek_ts-NT36675-21042101-603a-berlna-evt.bin` | `430cd068…a96f26` | MOD, 0x01 | Engineering build. Refused |

All three come from the private 5E `vendor` image (`/vendor/firmware`).
L's `proprietary-files.txt` lists the same three paths. They are 139,264
bytes and parse to ILM, DLM, 12 info sections and a header. **Discrepancy** —
S names the supplier `tm`, while L's `load_touch.sh` matches `tianma`
(stock reads the supplier through Motorola's touchscreen class). The
candidate does not depend on that string. **Inaccessible** — the image
the stock system actually loaded on this unit, and the trim id. A
different pinned image needs a new review, never a rename.

The download writes controller SRAM only, after each panel power-up and
after a watchdog recovery. Nothing persists in the controller.

## Tests

[`tests/check-phase6e.sh`](../tests/check-phase6e.sh), all PASS:

| Check | Result |
|---|---|
| 5H | Manifest of 32,196 files and image SHA-256, before and after |
| Leak and blob guards | No 6E reference in bootable paths. No tracked file named or hashing like a firmware image |
| Patch | Applies to pinned P. No flash path. Every reset drive guarded by `reset_asis` |
| Provenance | L's `load_touch.sh` (git object) selects the pinned name. The private image matches the pinned digest |
| DT | Scratch base equals the 5H control DTB. 6D checker passes on the display base. Touch delta exact, 23 unsafe mutations rejected. `dt-validate` clean with the processed schema and the patched binding. 8 invalid touch nodes rejected |
| Clock | 19.2 MHz SE clock, 9.6 MHz SCLK, from pinned GCC and GENI code |
| Decoder vs L | 200,000 random frames: L's checksum and 12-bit decode agree with the candidate on all 656,636 contacts |
| Replay | Enter, move, lift. Slots stay with ids while another contact lifts. Ten contacts. Pressure cap and high bytes |
| Malformed | Ids 0/11/31, states 0/3/5/7, x 1080, y 2460, x 4095, duplicated id, all-0xFF frame, all 520 single-bit errors |
| Recovery | 0x77 handshake. Watchdog pattern recovers on the 11th frame, matching L over 100,000 frames |
| Timeouts | Reset-state poll gives up after 11 reads/100 ms (INIT) and 51/500 ms (REK). A floating 0xFF bus is never ready |
| Parser | 20,000 mutated headers and truncations under ASan/UBSan without overread. The unpatched parser overreads. Three private images parse identically with both |
| ARM64 | `nt36536_ts.ko` links. Only the two W=1 warnings the unpatched driver has. Every import is exported. NT36536 and NT36675 aliases present |

Regressions are in the [progress checkpoint](phase-4-progress.md#phase-6e--novatek-touch-candidate-host-only).

## Phase 6D PHY timing, revisited

The 6D report said a restarted link would use the computed timing. That
was too broad. **Verified in P** — `dsi_7nm_phy_save_boot_timing()` stores
ABL's 14 bytes once at takeover and nothing clears them.
`dsi_7nm_phy_load_boot_timing()` reloads them on every later enable within
1/256 of that bit rate, and berlna has one bit rate. A blank/unblank after
a takeover therefore uses ABL's bytes. The computed set applies only when
no takeover happened: a cold start, a stream that failed the fit, or a
zero T_LPX in the saved registers.

Under the register units P's v4 formulas imply (one byte clock is
8.848 ns; fields the formulas reduce by one last one clock longer):

| Set | All 12 D-PHY minima | Least margin |
|---|---|---|
| S stock | met | T_CLK-TRAIL 61.9 ns vs 60 ns (+1.9 ns) |
| P computed | met | T_LPX 53.1 ns vs 50 ns (+3.1 ns). Stock gives 79.6 ns |

The other five differences lengthen HS exit, HS zero, clock trail, clock
pre and clock post, which adds margin and costs blanking time. **Assumption** —
the register units, inferred from the formulas, not a datasheet.
**Inaccessible** — ABL's programmed bytes (they may differ from S) and the
panel's real LP-receiver tolerance. The blocker narrows to the cold path:
keep the first physical test to takeover only, or give the restart path
S's table. That is unchanged in code.

## Remaining blockers before a physical touch test

1. **Independent review** of the patch, the DT delta and this report.
2. **The 6D display path** must have passed its own reviewed test first:
   the touch probe waits on a prepared panel.
3. **Report format on the real controller**: verify one live frame layout
   and checksum against the decoder. L's build flags are strong evidence,
   not a capture.
4. **Trim id** and the reset level ABL leaves on TLMM 105.
5. **First download**: whether the BLD CRC order, boot-ready and reset-state
   poll succeed with the pinned image, without disturbing the display.
   **Assumption** — an SPI-only bootloader reset of the touch MCU does not
   blank this TDDI. L does the same after the panel is on.
6. **Edge coordinates**: L accepts x = 1080 and y = 2460 (≤ its maximum).
   The candidate, like mainline, drops them, so a contact on the last
   column lifts. Check on hardware whether the firmware ever reports them.
7. **SE13 transfer mode** (GSI or FIFO) and GPI DMA channel availability
   under the stock QUP firmware.
8. A separate diagnostic build in a new output path, rerunning all 5H and
   6D gates. Recovery readiness must turn GO, then owner approval for one
   named boot of one named artifact.

## Phase 6F Adreno GO / NO-GO

**NO-GO** for any 6F hardware step: no display path has run natively, the
ZAP firmware that matches berlna is **Inaccessible** (P expects
`a660_zap.mbn`, the vendor tree holds `a615_zap.*`), and recovery is NO-GO.
**Conditional** for 6F host-only work: start it after an independent
review of 6D and 6E. Limit it to GPUCC/GMU/SMMU inventory, binding checks and a
separate-tree build, without firmware in Git.
