# Boot Feasibility & Strategy Comparison

## 1. Boot chain facts (see hardware-audit.md §5)

PBL → XBL → ABL (`MBM-3.0`, Motorola LinuxLoader) → Android boot image **header v3**: `boot` (kernel +
generic ramdisk) + `vendor_boot` (vendor ramdisk + **DTB**) + separate `dtbo`. Recovery-as-boot, A/B, no
`init_boot`. The bootloader is unlocked (orange state), so ABL accepts unsigned images.

## 2. Historical open questions from the pre-chainloader plan

This list predates the RAM-only U-Boot chainloader. It records the original
direct-kernel uncertainties and is not, by itself, the current go/no-go gate.
Use the later phase reports and the exact operation record for current
evidence; no later result authorizes a new device operation.

1. **DTB selection.** With header v3, ABL takes the DTB from `vendor_boot`, picks an entry by
   `qcom,msm-id`/`qcom,board-id`, then applies a `dtbo` overlay by index (`dtbo_idx=5`). The production board-id
   isn't known: the downstream source only shows the EVB value `<0x41 0x9100>`, and the live DT is unreadable without root.
   Mainline dubai DTS has **no** board-id. How the Edge 30 mainline port gets past ABL must be learned from its
   maintainer's tooling/pmaports, **before** any berlna attempt.
2. **DTBO overlay failure behaviour.** If ABL applies the Moto `dtbo` to a mainline DTB, the overlay will fail.
   Whether ABL then aborts, ignores it, or boots anyway is unknown. Typical workaround: pass an empty dtbo via
   `fastboot boot` only (never flash). Needs confirmation.
3. **`fastboot boot` support** on this ABL with a v3 image. This is **Verified for the exact wrapper family tried in
   boots #18–21**: boot #18 reported image acceptance, and #19–21 reached Linux handoff. This does not establish
   universal support for arbitrary v3 images or authorize another trial. With header v3, the ABL receives only a `boot`
   image and the flashed `vendor_boot` (stock DTB) remains in use; the reviewed wrapper uses U-Boot to pass its own
   validated Linux FIT/DTB. See [Phase 9 boot #18](../reports/phase-9-boot18.md),
   [#19](../reports/phase-9-boot19.md), [#20](../reports/phase-9-boot20.md), and
   [#21](../reports/phase-9-boot21.md).
4. **Framebuffer handoff:** whether the panel stays lit after ABL and at which reserved-memory address.
5. **Debug output:** no known UART pads. The first-boot signal will be USB gadget enumeration, pstore/ramoops
   after a warm reboot, or simple-framebuffer.

## 3. Strategy comparison

| Criterion | A: Mainline (berlna DTS on kodiak/sm7325) | B: Motorola downstream 5.4 | C: Staged bring-up (minimal initramfs first) |
|---|---|---|---|
| Technical feasibility | High for core SoC (CPU, UFS, USB, GPU, Wi-Fi, modem have same-SoC precedent). Panel/touch/audio need new work | Low for target userspace: no FHANDLE, USER_NS, DEVTMPFS, DRM_MSM. Can rebuild with options, but graphics would require proprietary KGSL + libhybris, which conflicts with Droidloom's "mainline graphics drivers" | Not standalone. It's a *method* for executing A (or B) |
| Engineering work | Medium–large: new DTS, panel driver variant, WLED/LCDB, SPI touch driver, audio topology | Large and dead-ended: patch 5.4 + vendor techpacks; never upstreamable; Linux 5.4 EOL Dec 2025 | Small first step, then incremental |
| Source availability | Mainline + dubai template (GPL/BSD DT) + exact downstream reference tag | Exact tag available | Same as A |
| Hardware support ceiling | Matches upstream SoC progress, improving over time | Full Android-equivalent hardware, but only through Android userspace blobs | — |
| Debugging | pstore, USB gadget, simple-fb. No UART known | Same, plus known-good drivers | Best: each stage isolates one subsystem |
| Recovery | RAM-booting (`fastboot boot`) writes no partition, but it is **not risk-free**: the booted kernel has full hardware access (regulators, storage, firmware memory). See `boot-blockers.md` P3 | Same | Same |
| Device safety | Main risk is a wrong regulator/reserved-memory config. Mitigated by staging and copying values from downstream | Lower electrical risk (known-good DT) | Highest. Minimal driver set first |
| Maintainability | High. Can be upstreamed to Perpetua/mainline, which is what Denial expects | Very low | — |

## 4. Recommendation

**Strategy A executed through Strategy C**: build a mainline/Perpetua kernel with a new
`sm7325-motorola-berlna.dts` derived from the Edge 30 DTS and berlna's downstream values. Bring it up in stages:

1. Stage 0 (host only): DTS + kernel builds cleanly; `dtbs_check` clean; boot image packed and reviewed.
2. Stage 1: RAM-boot only (no flashing, but still a device experiment with real hardware risk, see `boot-blockers.md` P3); initramfs with USB NCM/ACM gadget + pstore; success = USB enumeration.
3. Stage 2: UFS read-only, framebuffer, regulators, remoteprocs (ADSP for pmic_glink → USB-C/battery).
4. Stage 3: GPU (freedreno), Wi-Fi/BT, DSI panel driver, touch.
5. Stage 4: Denial userspace on external rootfs or a dedicated partition, after a full backup.

Strategy B is rejected for the Denial target. Use it only as a reference (and possibly a known-good DT/regulator source).
