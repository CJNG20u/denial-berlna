# Initial Audit Report: Phase 1 (read-only research)

- Date: 2026-12-13
- Author: Claude Code (primary research agent)
- Device operations performed: read-only ADB only (`getprop`, procfs/sysfs reads, `dumpsys`, `getevent -p`, `/proc/config.gz`).
  No reboot, flash, root, install, or settings change.

## 1. Verified hardware audit (summary). Details: `docs/hardware-audit.md`
Motorola Edge (2021) **XT2141-2**, berlna_global/retus, PVT2; SM7325 (soc_id 475, "yupik"), 4×A78@2.4 GHz +
4×A55@1.8 GHz, Adreno 642L, 8 GB/256 GB UFS; Android 13 `T1RM33.1-110-17-8-2` (patch 2024-05-01), kernel 5.4.210,
bootloader MBM-3.0 (2024-05-29), unlocked/orange. A/B + dynamic partitions, boot header v3 with `vendor_boot`,
no `init_boot`/`recovery`. Panel: Novatek NT36672E LCD 1080×2460 @144 Hz + PM7325B WLED; touch: Novatek SPI;
Wi-Fi/BT: WCN6750; audio: WCD937x + Awinic AW882xx; charging: pmic_glink (wired + wireless).

## 2. Upstream support. Details: `docs/upstream-research.md`
SM7325 is upstream (`kodiak.dtsi`/`sm7325.dtsi`). The **Motorola Edge 30 (dubai)**, an SM7325 Motorola phone, is in
mainline (`12975c0f09c5`) and Linux Perpetua (`0c4e7e76fc3d`). It's the best template. **No native Linux port for
berlna exists.**

## 3. Denial Mobile compatibility. Details: `docs/denialos-compatibility.md`
Denial Mobile = Arch Linux ARM + Denial + Droidloom on **Linux Perpetua** (mainline 7.3). It requires mainline
graphics drivers and linux-drm-syncobj. No generic rootfs is published; the image ships as `userdata.img`.
**Stock 5.4 is incompatible.** A mainline kernel is mandatory.

## 4. Hardware compatibility matrix. See `docs/hardware-compatibility.md`

## 5. Recommended kernel strategy
**Strategy A (mainline / Perpetua, new berlna DTS based on dubai), executed with Strategy C (staged bring-up,
RAM-boot only).** Strategy B (Moto 5.4) is rejected: no FHANDLE/USER_NS/DEVTMPFS/DRM_MSM, EOL, and not
upstreamable. See `docs/boot-feasibility.md`.

## 6. Recovery readiness: **NOT READY**
The stock firmware isn't secured, fastboot behaviour is unverified, no blankflash is confirmed for berlna, and
board-id/DTB selection is unresolved. Checklist in `docs/recovery-plan.md`.

## 7. Roadmap. See `docs/development-roadmap.md`

## 8. Outstanding blockers
B1 ABL DTB selection for mainline DTB · B2 `fastboot boot` + header-v3 behaviour · B3 stock firmware/backups ·
B4 host lacks `lld`/`bc` · B5 production board-id/reserved-memory. Plus: no mainline drivers for the berlna
panel mode, SPI Novatek touch, PM7325B WLED/LCDB, or the AW882xx amp.

## 9. Independent review checklist (for Codex CLI / ChatGPT / human reviewers)
- [ ] Confirm the SKU/codename distinction (berlna ≠ berlin ≠ racer ≠ dubai) in every doc.
- [ ] Re-run the read-only commands in `docs/hardware-audit.md` §8 and compare results.
- [ ] Verify each upstream SHA and file path in `docs/upstream-research.md` (`gh api` / `git ls-remote`).
- [ ] Confirm the claim that `CONFIG_FHANDLE`, `USER_NS`, `DEVTMPFS`, `DRM_MSM` are unset in the stock config.
- [ ] Challenge the dubai-as-template assumption: list every PMIC/regulator difference.
- [ ] Check mainline `panel-novatek-nt36672e.c` and `novatek-nvt-ts.c` scope claims.
- [ ] Independently research B1/B2 (ABL DTB handling, `fastboot boot` with header v3 on Moto).
- [ ] Review `docs/recovery-plan.md` never-touch list against the 83-entry by-name list.
- [ ] Scan the repo for serials, IMEI, MACs, and host-identifying paths.
- [ ] Confirm no proprietary binaries are committed.
- [ ] Record the verdict in `reports/review-<agent>-<date>.md`.

## 10. Recommendation

| Activity | Verdict |
|---|---|
| Begin **host-side** experimental kernel/DTS development (no device interaction) | **GO**, after review gate R1 and approval to install `lld`/`bc` |
| Any device-side experiment (reboot, `fastboot boot`, flash) | **NO-GO** until the recovery checklist and B1/B2 are resolved |
| Assert that Denial Mobile will run on berlna | **INSUFFICIENT EVIDENCE** |
