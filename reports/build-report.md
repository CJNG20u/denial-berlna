# Build report: berlna stage-1 (host-side)

Date: 2026-12-13 · Host: x86_64 Arch-based, clang/LLVM 23.1.3, LLD 23.1.3, aarch64-linux-gnu-gcc 16.2.0
Kernel: linux-perpetua `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8` → release `7.3.7-berlna-stage1`
Config: defconfig + `mobile.config` + `qcom.config` + `kernel/configs/berlna-stage1.config` (all fragment options verified applied)
`SOURCE_DATE_EPOCH=1765584000`, `KBUILD_BUILD_VERSION=1`, user/host `denial-berlna`/`builder`.

## Artifact classification

| Artifact | Size (bytes) | SHA-256 | Compiled | Host-validated | Hardware |
|---|---|---|---|---|---|
| `Image` | 49 326 592 | `01990b2a512d5df4f4d2e17c0849be2823a7fb7e46992d05401bb7355d760519` | ✅ | ✅ QEMU virt (generic) | **untested** |
| `Image.gz` | 18 054 765 | `901c02d0b6d0d61a5511dab3d330affd495c6416555d2942fb8e364e2ba650c1` | ✅ | — | **untested** |
| `sm7325-motorola-berlna.dtb` | 129 219 | `3dc37bfc805ee11976e41f1ae446e44011050f6e8872022b22fb729ef1b2fd9f` | ✅ | ✅ dtc W=1, dt-schema, assertions | **untested** |
| `config-berlna-stage1` | 257 140 | `8d92c9fe88024c3e2e08255d7dd488ac95adb449fb775eb812ab294808943aee` | ✅ | ✅ fragment check | n/a |
| `initramfs-berlna-stage1.cpio.gz` | 1 131 348 | `027ab11f0028e7c82287a527b4b6281e152ab9e38480a6697ab7172d1c36c5ee` | ✅ | ✅ safety checks + QEMU | **untested** |
| `boot-UNSAFE.img` (header v3) | 50 466 816 | `41e1ff47eb736d5e4d378a67cab55b7e8aae229794998a75e9c0a0204afbcdc8` | ✅ | ✅ unpack round-trip | **NOT FOR USE** |
| `vendor_boot-UNSAFE.img` (header v3) | 139 264 | `698242d7e41375eb7ce61bfea0219c48a90e789e5ce56ceca3f93e0ce78f81cf` | ✅ | ✅ unpack round-trip | **NOT FOR USE** |

Binaries stay local (`../denial-berlna-out`) pending independent review. They're never committed.

**Reproducibility:** two consecutive clean-config kernel builds produced identical `Image`, `Image.gz`, DTB, and config hashes,
and two initramfs builds produced identical archives. The UNSAFE images embed the above artifacts. The vendor_boot DTB is a
packaging copy with `qcom,msm-id <475 0x10000>` and `qcom,board-id <0 0>` added via `fdtput`.

## Validation results

| Check | Result |
|---|---|
| Kernel build warnings | 0 (one `-Wdangling-else` in `drm/msm/dpu_crtc.c` appeared only in a full rebuild; upstream, not berlna-specific) |
| dtc W=1 (berlna-related) | 1: `kodiak.dtsi` `dsi@ae94000` unnecessary `#address-cells` (upstream SoC dtsi, not ours) |
| dt-schema (`CHECK_DTBS=y`, dtschema 2026.12) | **0 findings** (with `kernel/patches/0002` adding `motorola,berlna` to `qcom.yaml`) |
| DTB assertions (`tests/check-dtb.sh`) | PASS: UFS, GPU, all remoteprocs, Wi-Fi, MDSS, USB3 QMP PHY, rmtfs disabled; USB peripheral HS only; 8 berlna reserved regions present; exactly 3 regulators pinned (L2B 3.072 V, L1C 1.800 V, L10C 0.880 V), none always-on |
| initramfs safety (`tests/check-initramfs-safety.sh`) | PASS: static aarch64 BusyBox; no block-device/flash/reboot operations; only pseudo filesystems mounted; destructive applets absent |
| QEMU `virt` boot (`tests/qemu-initramfs.sh`) | PASS: all `BERLNA-DIAG` markers through `BOOT-OK` and `qemu-test-complete`; no panic |
| Privacy scan (`tests/privacy-scan.sh --staged`) | clean |

> The QEMU test uses QEMU's generic `virt` machine and its built-in DTB. It proves the kernel and initramfs userspace work on
> generic arm64. **It doesn't exercise the berlna DTB or any Qualcomm hardware.**

## Issues found and fixed during this build

- Duplicate reserved-memory at `0x8b700000`: kodiak already reserves `ipa-fw`/`zap`, so the berlna DTS now adds only `ipa-gsi@8b710000`.
- `reserved_xbl_uefi_log` widened to the downstream window `0x80880000`/`0x14000`.
- `qcom,msm-id`/`board-id` are forbidden by upstream bindings on SM7325, so they were moved from the DTS to the packaging copy.
- Config symbol fixed: `PHY_QCOM_USB_SNPS_FEMTO_V2` (not `PHY_QCOM_SNPS_FEMTO_V2`).
- BusyBox 1.37.0: SHA-NI hardware acceleration disabled (x86-only code breaks aarch64 builds).
- Reproducibility: `KBUILD_BUILD_VERSION=1`, empty `LOCALVERSION` (no `+` suffix).

## Remaining blockers

See `docs/boot-blockers.md`. In short: **P1**, a header-v3 RAM boot can't deliver our DTB without writing `vendor_boot`;
**P2**, ABL DTB/DTBO selection is unknown; **P3**, `fastboot boot` is not risk-free; **P4**, recovery readiness is incomplete;
**P5**, display handoff is unverified. Status: **unsafe for device testing; no device operation authorized.**
