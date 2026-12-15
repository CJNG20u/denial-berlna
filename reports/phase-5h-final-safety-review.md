# Phase 5H final safety review: diagnostic image `f41bdd3a…7ae1`

Reviewer: Claude Code (Claude Opus 5.5). **I authored the Phase 5H changes, so
this is an author review, not the independent review AGENTS.md requires.**
Treat its verdict as technical input to the owner's decision.

**Host-only. No device command was run. No artifact was rebuilt, modified or
deleted.** Recovery readiness remains **NO-GO**.

Subject: `$OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img`,
**19,468,288 bytes**, SHA-256
`f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1`.
Built from `a1bf023`.

## 1. CI

| Commit | Run | Result |
|---|---|---|
| `a1bf023` (all code, tests, payload changes) | [49418745343](https://github.com/CJNG20u/denial-berlna/actions/runs/49418745343) | **PASS**: dt-schema 0 findings, QEMU breadcrumbs 20/20, chainload validation 127 PASS / 0 FAIL |
| `fed1fc3` (report only) | [49424385294](https://github.com/CJNG20u/denial-berlna/actions/runs/49424385294) | **PASS** |

## 2. Artifact identity (Verified)

| Check | Result |
|---|---|
| SHA-256 and size | `f41bdd3a…7ae1`, 19,468,288 bytes |
| Boot header | v3, empty command line, OS 13.0.0 / 2024-05, same fields as boots 1–4 |
| Kernel slot | == `u-boot-berlna-diag.bin` `0f403ed2…`. U-Boot code bytes are identical to boot 4; only the appended control DTB changed (the new kernel DTB). Image header `image_size 0x227b68` still covers the file. |
| Ramdisk slot | == `payload.itb` `b3cf057e…`; FIT description `denial-berlna chainload payload v1`; SHA-256 hash nodes on all three images |
| FIT kernel | == `Image.gz` `584d96fe…`; decompresses to `Image` `ce2bda4b…` |
| `Image` ↔ `vmlinux` | `llvm-objcopy -O binary -R .note -R .note.gnu.build-id -R .comment -S vmlinux` reproduces `Image` byte for byte, so the disassembly below is of the shipped code |
| FIT initramfs | == `initramfs-berlna-stage1.cpio.gz` `1caeab91…`, unchanged since boot 4 |
| FIT DTB | == diagnostic payload DTB `fb8f691f…` |

**Correction found by this review:** the Phase 5H report and runbook gave
the image size as 19,456,000 bytes (the size of the earlier images). The
real size is 19,468,288 bytes, because the payload FIT is three pages larger.
Both documents are corrected; the artifact is unaffected.

## 3. Payload DTB as Linux will receive it (Verified)

- **Bootargs:**
  `rdinit=/init loglevel=8 printk.devkmsg=on clk_ignore_unused pd_ignore_unused panic=45 panic_on_oops=1 initcall_debug console=tty0 fbcon=font:TER16x32 berlna.breadcrumb=1`
- **Production DTB assertions** (`tests/check-dtb.sh`) on this payload DTB:
  exactly **one** failure, the intended `framebuffer@e1000000 status=okay`.
  Everything else passes: storage, GPU, remoteprocs, Wi-Fi, display
  subsystem, eFuse, `reboot-mode` and the LPASS clock controller disabled;
  watchdog `reserved`; the three regulators pinned; ramoops layout; full
  carve-out coverage; both firmware protections.
- **Framebuffer node:**
  - `simple-framebuffer`, a8r8g8b8, `reg 0xe1000000+0xa22880`, 1080×2460,
    stride 4320;
  - clocks resolve to `GCC_DISP_HF_AXI_CLK` and `DISP_CC_MDSS_{MDP, BYTE0,
    BYTE0_INTF, PCLK0, VSYNC}_CLK`;
  - power domain is `DISP_CC_MDSS_CORE_GDSC`;
  - no `*-supply` and no `interconnects`;
  - identical to mainline `sm7325-motorola-dubai-common.dtsi` and
    `sm7325-nothing-spacewar.dts` except size and resolution.
- **Splash reservation:** `/reserved-memory/splash@e1000000`
  `0xe1000000+0x2400000`, `no-map`.

## 4. Framebuffer memory safety (Verified)

- **Validation before any write** (source, patch 0003; exercised in QEMU):
  - one `/chosen` simple-framebuffer, 2/2 cells, a8r8g8b8/x8r8g8b8;
  - `stride ≥ 4·width`, `height ≥ 6`, page-aligned base,
    `stride·height ≤ reg size`, no overflow;
  - inside one `no-map` `/reserved-memory` region;
  - `memblock` memory but not linear-mapped;
  - clear of the kernel image, FDT, initrd and every ramoops region.

  Any failure disables the breadcrumbs (logged). QEMU confirms each refusal
  path.
- **Static application to this payload** (`tests/check-breadcrumb-frame.py`):
  - the frame `0xe1000000+0xa22880` is inside `splash@e1000000`;
  - it is clear of ramoops `0xae000000+0xc0000`, and of the relocated FDT
    `0xb96dd000` and initrd `0x2590f0000` printed on boot 4;
  - the kernel `kernel_addr_r` (memory model `0x266400000`) is far away.
- **Compiled code (`vmlinux`):**
  - `bc_paint` computes `rows = height / 6` (multiply by `0xaaaaaaab`, shift
    34) and writes six bands at offsets `k·rows·stride`; the last band takes
    the remainder; total extent `height·stride`. It ends with `dsb st`.
  - `bc_fill` writes with 8-byte stores only when the pointer and length are
    8-aligned (`i < len`), otherwise 4-byte stores whose last write is at
    `len − 4`.
  - The early path maps at most 128 KiB per `early_ioremap(bc_base + off, n)`,
    stops if the map fails, and unmaps each chunk.
  - After the allocator exists, one `ioremap_wc(bc_base, bc_frame)`
    (`__ioremap_prot` with WC attributes) is used. arm64 `ioremap` refuses
    linear-mapped RAM; the frame is `no-map`.
  - No write is computed from anything but `bc_base`, `bc_stride` and
    `bc_height`, all set only on successful validation.
- **Call sites:** 12, in `setup_arch` (2), `start_kernel` (3),
  `kernel_init_freeable` (2), `do_initcalls` (4) and `kernel_init` (1).
  `berlna_bc_setup` runs right after `arm64_memblock_init`. The feature is off
  unless `berlna.breadcrumb=1`; QEMU confirms it is inert without it.
- **`simpledrm`:**
  - maps only its `reg` range (`devm_ioremap_wc`/`memremap WC`) after
    `devm_aperture_acquire_for_platform_device`;
  - the fbdev console and the DRM panic screen draw into that mapping only.
- **Ownership:** breadcrumbs stop once a framebuffer driver registers
  (`num_registered_fb > 0`), so the console is not overwritten. QEMU confirms
  codes 43/44 are logged but not drawn after the takeover.

## 5. `simpledrm` clock and power-domain interactions

| Step | What happens | Label |
|---|---|---|
| `dispcc` probe | Runs whether or not `simpledrm` is enabled (`clock-controller@af00000` is enabled in the base DT and production too). It calls `clk_lucid_pll_configure()` on PLL0, which **returns without writing if the PLL is already enabled** (`trion_pll_is_enabled`). It sets the `DISP_CC_XO_CLK` branch on and registers clocks. | Verified (source) |
| `MDSS_CORE_GDSC` init | `gdsc_init` reads the state. If ON, it keeps it on, sets RETAIN_FF and switches to HW_CTRL (flags `HW_CTRL \| RETAIN_FF_ENABLE`), and registers the genpd as ON. Standard on every mainline SC7280/SM7325 board, including dubai and spacewar with this framebuffer node. | Verified (source); that it keeps the splash lit is an Assumption |
| `simpledrm` clocks | `of_clk_get` then `clk_prepare_enable` for each of the 6 clocks, **no `clk_set_rate`**. A missing or failing clock is logged and skipped; only `-EPROBE_DEFER` aborts the probe. | Verified (source) |
| Clock enable on running hardware | Branch enables set bits already set. The Lucid PLL `enable` on a running PLL rewrites RUN mode, waits for the lock it already has, and re-sets output bits. PCLK0/BYTE0 parents are DSI-PHY clocks with no driver (orphans), so only the branch bit is touched. | Verified (source) |
| PLL `prepare` | `__alpha_pll_trion_prepare` returns at once if `PLL_STATUS.PCAL_DONE` is set. **If a running PLL did not report it, prepare does a calibration on/off cycle that could stop the splash clock.** | Verified (source); PCAL_DONE on ABL's PLL is an Assumption |
| Power domain | A single domain is attached by the driver core; the GDSC is already ON in genpd's view, so there is no hardware write. `pd_ignore_unused` and `clk_ignore_unused` prevent late power-off of unused domains and clocks. | Verified (source, cmdline) |
| Regulators / interconnect | None described on the node, so none touched | Verified |

**Worst case: the panel blanks.** That loses the on-screen diagnostics; it
does not harm the device. All of this is RAM-only. The `panic=45` timing,
USB and pstore remain as fallback evidence.

## 6. Firmware-owned GPIO and clock protections (Verified)

- **TLMM:** `gpio-reserved-ranges = <32 2>, <48 4>, <56 4>` is in the payload
  and control DTBs (the same as Motorola's `yupik_reserved_gpios`).
  - `gpiochip_init_valid_mask()` applies the ranges before registration, so
    `get_direction()` skips those lines.
  - `msm_pinmux_request()` refuses invalid lines.
  - The debugfs dump runs only on a debugfs read, which init never does.
- **GCC:** `protected-clocks` lists the 13 IDs (166–169, 171–175, 180–182,
  184). `qcom_cc_drop_protected()` removes them before registration.
  - The only DT consumers of those clocks are `efuse@784000` (disabled),
    `spi@88dc000` (QSPI, disabled) and `lpasscc@3000000` (reserved), so
    nothing enabled loses a clock.
- **U-Boot:** the control DTB carries both properties. Its code is unchanged
  and boot 4 proved it works.

## 7. Linux panic diagnostics (Verified unless noted)

- `panic=45` is a core parameter applied by `parse_args()`. Before that,
  `CONFIG_PANIC_TIMEOUT=30` applies (pre-calibration delays run ~4.7× fast).
  `panic_on_oops=1`.
- **Breadcrumb panic notifier:** redraws the last code in magenta
  (`0xffff00ff`, unchanged by a red/blue swap) only while no framebuffer driver
  owns the panel. QEMU confirms code 43 in magenta after a forced panic.
- **After `simpledrm` binds:** `CONFIG_DRM_PANIC=y`,
  `DRM_PANIC_SCREEN="kmsg"`; `simpledrm` implements `get_scanout_buffer`. The
  DRM panic screen is not exercised in QEMU (Assumption that it renders on the
  phone).
- **No new persistent state:** pstore/ramoops is unchanged (region and layout
  as stock).
- **Storage gates unchanged:** `check-kernel-storage` and
  `check-initramfs-safety` pass.

## 8. Placement and preservation (Verified)

- **Memory contract** with the private live ABL FDT and these exact artifacts:
  **GUARDED**, same placement as boot 4. Kernel `image_size 0x2fd0000` fits
  its 128 MiB buffer. The predicted relocated DTB address `0xb96dd000` equals
  boot 4's.
- **Preserved images, byte-identical:**
  - `ed6300fd…` (boot 1)
  - `9bf87b07…` (boot 2)
  - `6a176ee5…` (boot 3; both locations)
  - `3ee083e3…` (boot 4; both locations)
- **Packaging** refuses the 5E/5F/5G paths.

## 9. Residual risks

1. **First hardware execution beyond boot 4's stop.** If the DT fix works,
   Linux will probe far more than before:
   - GCC, interconnect, RPMh and the three pinned USB PHY rails;
   - SMMU, `dispcc`, `simpledrm`, DWC3 and the USB PHY.

   All of these were in the Phase 5C-reviewed design; none has run on this
   phone.
2. **Display-only risks** from §5 (PLL calibration cycle, GDSC HW_CTRL
   switch).
3. **The DT fix may not be the whole cause.** Another firmware-owned resource
   could still be touched. Expected result: a localized magenta code or a
   panic screen, then a reset ~45 s later.
4. **A hang without a panic** still needs a forced reset, which worked on
   boots 1–3.
5. **DDR retention across a PSCI reset is unknown**, so pstore may stay empty
   (Inaccessible offline).
6. **This is an author review**, not independent.
7. **Recovery readiness is NO-GO** (no blankflash; stock boot image missing).
   The image writes no storage.

## 10. Recommendation

**Technical GO** for exactly **one** temporary RAM-only `fastboot boot` of
`f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1`, on these
conditions:

- the SHA-256 is checked on the host immediately before booting;
- one attempt only: no retry, no flashing, no slot change, and none of the
  earlier images;
- the runbook is followed: logger running; a **video of the screen** from
  `Starting kernel`; the reset time noted; read-only pstore check afterwards;
- an independent reviewer confirms this diff and hash, or the owner explicitly
  accepts this author review in its place;
- the owner gives fresh written approval for that single operation.

**Recovery readiness remains NO-GO.** No device operation is authorized by
this review.
