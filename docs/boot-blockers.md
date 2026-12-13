# Boot blockers (stage-1 kernel)

Status: **the compiled artifacts are UNSAFE FOR DEVICE TESTING.** No device operation is authorized.

## P1: The DTB can't be supplied without writing `vendor_boot` (packaging blocker)

berlna uses boot header v3 (`BOARD_BOOT_HEADER_VERSION := 3`, `BOARD_INCLUDE_DTB_IN_BOOTIMG`). In this layout the DTB
lives in **`vendor_boot`**, not `boot`. `fastboot boot <boot.img>` transfers a single boot image. On Qualcomm ABL the
vendor_boot (and its DTB) is then expected to come from the **flashed partition of the active slot**. The mainline
kernel would therefore be started with Motorola's downstream DTB (`yupik-moto-base.dtb` + berlna DTBO), and it can't boot with that.

Routes, none of them authorized yet:

| Route | Writes to device | Notes |
|---|---|---|
| Flash `vendor_boot_<inactive>` + `fastboot boot` | yes (inactive slot) | Still a partition write. Booting the inactive slot also needs a slot change. Forbidden |
| Append DTB to the kernel (`Image.gz-dtb`) | no | Qualcomm ABL ignores appended DTBs for header ≥ v2 (**unverified for Motorola MBM-3.0**) |
| Chain-load U-Boot (qcom) as the boot.img kernel, U-Boot then loads Linux + our DTB | no (RAM boot) | Upstream U-Boot supports ABL chain-loading on Qualcomm SoCs; SC7280/QCM6490 support status needs checking. Most promising non-destructive route |
| Put a v2-style `--dtb` in a header-v2 boot.img for `fastboot boot` | no | ABL may reject a header version that differs from the device's (**unverified**) |

`scripts/package-boot.sh` produces header-v3 `boot` + `vendor_boot` images for **inspection only** (round-trip validated
with `unpack_bootimg`). They match the documented layout but are labelled UNSAFE and must not be used.

## P2: DTB/DTBO selection by Motorola ABL

The downstream base DTB uses `msm-id <475 0x10000>`, `board-id <0 0>`, and the berlna overlay is selected via
`dtbo_idx=5` (the EVB overlay in source shows `board-id <0x41 0x9100>`; the production overlay ID is unknown). Our DTB copies the
base's msm-id/board-id. If ABL applies the stock DTBO to a mainline DTB, the overlay will fail to apply. Its failure behaviour
is unknown. The postmarketOS dubai port would answer this, but postmarketos.org URLs now redirect to `nura.eco`, a domain we
couldn't verify as postmarketOS, so it wasn't read.

## P3: `fastboot boot` is not risk-free

A RAM-booted kernel runs with full hardware privileges, so a temporary boot is still a device experiment. Risks:
- **Wrong regulator voltages** can permanently damage parts. Mitigation in this DTS: only 3 rails, pinned to downstream boot voltages.
- **Storage writes**: a kernel with UFS enabled can corrupt partitions. Mitigation: UFS disabled in DT **and** not built.
- **Unreserved firmware memory** used by Linux can crash TZ/hypervisor or corrupt firmware state. Mitigation: reserved-memory cross-check.
- **Watchdog / SDI**: a hang may end in a watchdog reset or crash-dump mode. A forced reboot (long power press) normally returns to the stock slot.
- **Motorola ABL may not support `fastboot boot`** on this build at all (unverified).

## P4: Recovery readiness

The recovery checklist (`docs/recovery-plan.md`) is still open. Specifically:
- Exact XT2141-2 RETUS `T1RM33.1-110-17-8-2` firmware is only found on a third-party mirror (addrom.com, Google Drive). It's not obtained and not verified against an official source.
- No original `boot`/`vendor_boot`/`dtbo`/`vbmeta` copies exist yet. On-device extraction needs root, which isn't authorized.
- Anti-rollback: never flash bootloader-chain firmware older than bootloader `MBM-3.0-…-240529`. Exact fuse behaviour is unknown.
- No berlna blankflash/EDL package is confirmed, so treat a hard brick as unrecoverable.

## P5: Unverified display handoff

The splash framebuffer address comes from downstream (`0xe1000000`). Whether ABL leaves the panel on for a non-Android
kernel, and in which pixel format, is unverified. Without it there is **no visible output**: no UART pads are known, so USB
gadget enumeration and pstore are the only feedback channels.

## Next actions (host-side, no device access)

1. Evaluate U-Boot chain-loading for SM7325/SC7280 (P1). It avoids writing `vendor_boot`.
2. Read the Motorola ABL behaviour from the LinuxLoader sources if Motorola published them (P1/P2).
3. Verify the nura.eco ↔ postmarketOS relationship before reading the dubai port (P2).
4. Obtain official stock firmware and extract the stock `boot`/`vendor_boot`/`dtbo` on the host (P4).
