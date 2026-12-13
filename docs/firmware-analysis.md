# Stock firmware analysis: XT2141-2 RETUS `T1RM33.1-110-17-8-2`

## Status: BLOCKED (not obtained)

No firmware was downloaded, extracted or analysed in Phase 3. No other model,
region or build was substituted.

## Sources checked (2026-12-13)

| Source | Official? | Result |
|---|---|---|
| Motorola Software Fix (formerly Rescue and Smart Assistant, RSA) | **Yes**, Motorola's only public firmware channel | Windows desktop tool. It downloads by connected-device detection after a Motorola/Lenovo account login. Can't be automated from this host without the owner's credentials. **Owner action required** |
| `mirrors.lolinet.com/firmware/lenomola/` | No (community mirror) | Its 2021 README says firmware is kept 5 years from release, then moved to `_obsoleted_`. berlna (2021) is no longer listed: `2021/berlna/` returns 404, and `_obsoleted_/` is essentially empty (32 KiB). A `blankflash/` link for berlna still appears in an index page but the target returns 404 |
| addrom.com (Google Drive links) | No | Listed in Phase 1. Not downloaded: unofficial, no Motorola-published checksum, interactive download pages |
| Motorola GitHub (`MotorolaMobilityLLC`) | Yes, but source only | Kernel source tag `MMI-T1RM33.1-110-17-8-2` (pinned in `scripts/sources.lock`). No images |

## How to verify a copy, whatever its source

The phone records the digest of the vbmeta it actually booted. Read-only
getprop from Phase 1, kept privately outside Git:
`ro.boot.vbmeta.digest` (SHA-256), `ro.boot.vbmeta.hash_alg = sha256`,
`ro.boot.vbmeta.size = 6720`, `ro.boot.vbmeta.avb_version = 1.0`.

For a candidate package:
1. Take `vbmeta.img` and every partition it chains to (typically `vbmeta_system`).
2. Compute the AVB vbmeta digest: SHA-256 over the vbmeta structs of the top-level image followed by each chained partition's, in descriptor order. This is what `avbtool calculate_vbmeta_digest` computes.
3. Compare it with the phone's `ro.boot.vbmeta.digest`. A match proves that the package's vbmeta chain is the one installed, for this model, region and build.
4. Then check `boot.img`, `vendor_boot.img` and `dtbo.img` against the hash descriptors inside the verified vbmeta. Each image's SHA-256 must equal its descriptor digest.

This makes even a third-party copy verifiable. It does not make it
redistributable: extracted images stay outside Git (`.gitignore`, `tests/privacy-scan.sh`).
`avbtool` is third-party code, so running it needs approval. Steps 2 and 4 are
simple enough to reimplement and review in this repository when needed.

## Planned extraction (once obtained and verified; all outside Git)

| Item | Purpose |
|---|---|
| `boot.img`, `vendor_boot.img` headers | Confirm header v3, page size, kernel/ramdisk/tags offsets, `os_version`/patch level (our package mirrors 13 / 2024-05) |
| `vendor_boot` cmdline and `boot` cmdline | Compare with `docs/kernel-analysis.md` and the payload bootargs |
| Stock DTB(s) in `vendor_boot` | `qcom,msm-id`/`board-id`; `/reserved-memory` → re-run `tests/check-reserved-memory.py` against the real DTB; display splash config (`qcom,mdss_dsi_*` bpp, panel timings) to decide whether `framebuffer@e1000000` can be enabled |
| `dtbo.img` (index 5 = berlna production overlay) | Production board-id, the overlay's reserved-memory additions, and panel and USB tuning |
| `vbmeta.img` | Rollback index and vbmeta digest verification above |
| Bootloader images (`abl`, `xbl`, …) | Version check only, never flashed: anti-rollback reference |

## What can't be determined without it

- The real splash framebuffer format, so the display stays disabled.
- The production DTBO's board-id and overlay contents.
- Whether berlna's stock carveouts differ from the LineageOS source tree in any build-specific way.
- Known-good images for the recovery checklist (`docs/recovery-plan.md` §7).
