# Phase 3.5 report: stock firmware analysis and boot compatibility

Date: 2026-12-13. **Host-only.** No command was run on the phone. Nothing
extracted from the firmware was executed. No firmware, extraction or device
identifier is committed. Firmware outputs live in `../denial-berlna-out/firmware/`
(mode 0700).

## 1. Summary

| | Result |
|---|---|
| Package | XT2141-2 BERLNA RETUS **`T1RMS33.1-110-17-8`** (`ad734e-da9369`), owner-supplied from a third-party mirror (addrom) |
| Installed on the phone | **`T1RM33.1-110-17-8-2`** (`bc18e6-311a5`), bootloader `…f3f80e80a08-240529` |
| Integrity | 26/26 `flashfile.xml` MD5 match; both vbmeta RSA signatures valid; boot, dtbo and vendor_boot match their salted hash descriptors |
| Identity | Model `berlna_global`, HAB product `berlna`, CID 50, security version 34: **all equal to the phone's** |
| vbmeta digest vs phone | **MISMATCH.** Size 6656 vs the phone's 6720 bytes. A different (earlier) build, as the version names said |
| Bootloader | ABL `f3f80e80a08-240418`: same source hash as the phone's, **older build** (41 days) |
| Classification | **Useful for hardware analysis. NOT verified as recovery firmware.** |
| DT vs ours | Carveouts **identical** (26/26); USB PHY rails, keys and PON match; **one discrepancy fixed** (LPASS clock controller) |
| Boot compatibility | ABL evidence collected; U-Boot header `text_offset` aligned with the stock kernel; read-only splash report added |
| Framebuffer | Address and resolution verified; format and stride not, so it **stays disabled** |
| Device experiment | **NO-GO** (recovery checklist not complete) |

## 2. Method and tools

`scripts/analyze-firmware.sh '<dir>' [<private getprop>]` reproduces every
result below. It:
- hashes the inventory;
- checks the flashfile MD5 manifest (no step executed);
- runs `scripts/firmware/avb_verify.py`, an independent implementation of AVB signature, descriptor and vbmeta-digest checks;
- unpacks the boot images with `unpack_bootimg` and splits DTBs;
- dumps DTBOs with `mkdtboimg` and builds the effective DT with `fdtoverlay`;
- compares it with our DTB (`scripts/firmware/dt_compare.py`);
- splits `bootloader.img` and decompresses ABL in Python (`scripts/firmware/moto_unpack.py`);
- greps ABL/XBL strings.

Tools used are host packages already present (android-tools: `unpack_bootimg`,
`mkdtboimg`, `avbtool`; dtc: `fdtoverlay`/`fdtget`; binutils `strings`/`readelf`)
plus Python's standard library and `cryptography`. Nothing new was installed.
`avbtool`'s results (info, `calculate_vbmeta_digest`) were reproduced
independently by `avb_verify.py`.

The phone's vbmeta digest is read from the private Phase 1 getprop capture.
It is compared but never printed or committed.

## 3. Firmware verification (task 3–4)

| Check | Result |
|---|---|
| Metadata | Fingerprint `motorola/berlna_global/berlna:13/T1RMS33.1-110-17-8/ad734e-da9369:user/release-keys`, security patch 2024-05-01, modem `M7325_HI43_45.1293.01.104R`, MBM `daf8cbfd1-240418` (XBL) |
| signing-info.txt | `HAB_PRODUCT berlna`, `HAB_SECURITY_VERSION 34`, `HAB_CID 50` (Retail), `BOOTLOADER_ANTI_ROLLBACK_VER_SUM=009`, `abl.elf=0x01` |
| vbmeta | rollback index 34 @ location 0; SHA256_RSA2048; key SHA-1 `fd29248b78aa9d6427e8f569eda90be62b9fa0ee`; chains `vbmeta_system` @ location 2 (index 34, same key) |
| Hash descriptors | boot 54,415,360 B ✓, dtbo 3,266,100 B ✓, vendor_boot 3,190,784 B ✓ (salt prepended, exact descriptor sizes; AVB footers consistent) |
| vbmeta digest | `372846ed…c9fa` over 4224 + 2432 B; equals `avbtool calculate_vbmeta_digest`; **≠ the phone's** |
| Not checked | `super` hashtrees (system, system_ext, product, vendor). Not needed for RAM boot |

## 4. Extraction and DT reconstruction (task 5–6)

- **boot.img:** header v3, uncompressed arm64 kernel (`text_offset` 0x80000, `image_size` 0x2ac8000, flags 0xa), gzip ramdisk.
- **vendor_boot.img:**
  - v3, page 4096.
  - 4 DTBs: Lahaina v2.1, Lahaina, **Yupik** (msm-id 475/515, board-id 0/0), and a Motorola data blob.
  - Cmdline includes `androidboot.hab.csv=34 …hab.cid=50`.
- **dtbo.img:** 17 entries; berlna = **entry 4**, `qcom,yupik-Berlna`, board-id `<0x41 0x9100>`, msm-id `<475 0x10000>`.
- **Effective DT:** Yupik base + entry 4 (`fdtoverlay`), decompiled to 26k lines (private).
- **bootloader.img:** `SINGLE_N_LONELY` container. ABL's LZMA firmware volume was decompressed in-process and examined as strings only.

## 5. Stock DT vs ours (task 7): `dt_compare.py`, 0 failures

| Area | Finding |
|---|---|
| Reserved memory | Stock fixed carveouts == our 26-entry table, all covered by enabled regions. (Stock node names mislabel camera/video/cvp; addresses agree) |
| PMIC / regulators | Stock SPMI SIDs 0–4. Ours 0–1, a subset. USB PHY rails L10C 0.88 V / L1C 1.8 V / L2B 3.072 V = stock init voltages, inside stock ranges |
| USB | Stock HS-only (SS/DP PHY disabled), dwc3 `high-speed`. Ours the same, peripheral-only. Stock PHY tuning `<0xe9 0x70>` not applied (signal quality only) |
| GPIO / keys | Vol-up PM7325 GPIO6 active-low, PON power/vol-down: identical |
| Display | Panel `mipi_mot_vid_tianma_1080p_dsc_678` (NT36672E) 1080×2460, video, DSC, 24 bpp. Splash 0xe1000000+0x2300000 |
| Touch | Novatek `NVT-ts-spi` on `spi@a94000`, IRQ TLMM 81, reset TLMM 105 (recorded) |
| GPU | Adreno 642L, chipid 0x06030500 (ours disabled) |
| UFS | Reset TLMM **175** active-low (now verified), VCC L7B, VCCQ L9B (ours disabled) |
| Clocks / power | Stock APPS clock controllers: gcc, dispcc, videocc, camcc, gpucc. **No APPS LPASS clock controller.** 27 downstream GDSC nodes (genpd in mainline) |
| IDs | Base msm-id 475/515, board-id 0/0; overlay board-id 0x41/0x9100. Our DTB carries none (the chainload doesn't need them) |

## 6. Bootloader static analysis (task 8)

| Topic | Evidence | Consequence |
|---|---|---|
| `fastboot boot` | "Fastboot boot command is not available in locked device" | Gated on lock state only; the phone is unlocked |
| Header v3 | `VNDRBOOT`, "UpdateBootParamsSizeAndCmdLine: Failed to find vendor_boot image", vendor ramdisk overflow checks | ABL combines flash vendor_boot with the RAM boot image: the chainload's assumption |
| Kernel placement | "Kernel Load Address", `base_memory_offset`, "Not Enough space left to load kernel image"; uefiplat.cfg `0xA0000000+0x10000000 "Kernel"` | Placement is base + offset within a 256 MiB kernel region. U-Boot (0.9 MiB, PIE) fits |
| Kernel format | "Patched kernel detected", "Decompressing kernel image" | Plain, gzip and patched Images supported. U-Boot is plain |
| `text_offset` | Stock kernel 0x80000; ABL use not visible in strings | **U-Boot header changed to 0x80000** |
| Ramdisk | "Ramdisk Load Address/Size Actual/Offset" | Placed by ABL; `abl_fit` scans whatever range `/chosen` gives |
| Splash | "Splash memory region before/after updating" (`/reserved-memory/splash_region`); uefiplat.cfg "Display Reserved" 0xE1000000+0x2400000 | ABL rewrites the node, so U-Boot now reports the live value |
| Failure | "Failed to boot Linux, falling back to fastboot" | Load-time rejection is benign |

## 7. Changes (task 9–10)

| Change | Files | Why |
|---|---|---|
| `lpass_audiocc` disabled (+ DTB assertion) | `device/berlna/sm7325-motorola-berlna.dts`, `tests/check-dtb.sh` | Stock has no APPS LPASS clock controller (ADSP-owned); consumers already disabled. Future audio follows the spacewar/taoyao/FP5 `qcm6490-lpassaudiocc` pattern |
| U-Boot Image header `text_offset` 0x80000 | `bootloader/patches/0003-…settable.patch`, `bootloader/configs/berlna.config`, `scripts/validate-chainload.sh` | Match the stock kernel header, the only one known to boot through this ABL. No change for a loader that ignores it |
| `abl_fit` prints ABL's live `splash_region` (read-only) | `bootloader/patches/0001-…patch`, `tests/qemu-chainload.sh` | ABL rewrites it at boot. Gathers the real value on the first hardware run |
| Framebuffer **kept disabled** | — | Address and resolution verified; GOP pixel format, stride and post-handover panel state unverified |
| Firmware analysis tooling | `scripts/analyze-firmware.sh`, `scripts/firmware/*.py` | Reproducible, parse-only, outputs outside Git |
| Static-binary check uses `readelf` instead of `file(1)` wording | `scripts/build-initramfs.sh`, `tests/check-initramfs-safety.sh` | Fixes CI run 49172340337 (Ubuntu `file` says "static-pie linked") |
| `.gitignore` firmware metadata | `.gitignore` | Keep package files out of Git |
| Docs | `docs/firmware-analysis.md` (rewritten), `docs/recovery-plan.md`, `docs/boot-blockers.md`, `docs/stage1-audit.md`, `device/berlna/hardware-values.md`, `bootloader/README.md`, `docs/BUILDING.md`, `README.md`, `CLAUDE.md` | Findings, corrections, checklist |

Corrections to earlier docs:
- The berlna DTBO is entry **4** in this package. *(Phase 3.6 correction: the index is build-specific. It is 5 on the installed slot A and 14 on slot B, with byte-identical content. Earlier "entry 5" notes were right for the installed build.)*
- The PMIC row now separates our DT (SID 0–1) from the hardware (SID 0–4).
- `avbtool` is the distro host tool. Earlier text called it third-party code that needs approval.

## 8. Test results (task 11)

| Category | Result |
|---|---|
| Build | kernel 0 warnings; U-Boot (berlna + QEMU) OK; initramfs reproducible (`c586dbf7…` unchanged) |
| STRUCTURAL `validate-build.sh` | dt-schema 0; dtc W=1: 1 known upstream kodiak `dsi` warning; DTB assertions 34 PASS (incl. `lpass_audiocc` off and reserved-memory coverage); initramfs safety 17 PASS |
| STRUCTURAL `validate-chainload.sh` | **51 PASS, 0 FAIL.** Includes `text_offset` == 0x80000 and `image_size` covering the file |
| EMULATION | QEMU generic kernel boot PASS. QEMU chainload: 17 checks PASS (good / wrong-description / bad-hash; new splash-report line) |
| FIRMWARE `analyze-firmware.sh` | 21 PASS, 0 FAIL; vbmeta digest/size **DIFF** vs the phone (expected; different build) |
| HARDWARE | **UNTESTED** |

## 9. Artifacts (local only, never committed or uploaded)

| File | Bytes | SHA-256 |
|---|---|---|
| Image | 47,225,344 | `781958d0f63c724658547a9ea258865420944d530361e4172cd0524f3a6dfbee` |
| Image.gz | 17,334,730 | `3167fc8cad074d6af189d6039c2ce1d16040ab422311eb1e93731fdabbeb74d3` |
| sm7325-motorola-berlna.dtb | 129,315 | `8a69701caaf788024df12efc0574e23ab25c858d4ae450daf1773d99f535c3cf` |
| config-berlna-stage1 | 256,573 | `d3acfb6d9248051077e507c512d7986d3978105b55597dd67e4907b3301ef34a` |
| initramfs-berlna-stage1.cpio.gz | 1,115,244 | `c586dbf7a8c62c99932e53a1601d017c80b20b3938f98c0cf40a535fb0c14a8a` |
| u-boot-berlna.bin | 920,371 | `450fed6961f6babcb23d040307017ac7235c970359bf617f984387b6f9ce6ff5` |
| config-u-boot-berlna | 36,717 | `194993a494c38eef9d7175190459941fb5f26056a4d8402caa5e230a17c6a72f` |
| u-boot-qemu-chainload-test.bin | 1,005,912 | `f083a35c9a7d1d42f8416f37ebcac8e23dd213df312802bb54dcb3d0731c5ddd` |
| payload.itb (berlna) | 18,580,776 | `6a3e64fbdac1ebc7969687bf772c7fad0aa2d5acd4679d46a7e400b94a495061` |
| sm7325-motorola-berlna-payload.dtb | 129,424 | `a040112b40e07377bd2d8852f39d06f12758aefcdfb4baeb067ef0e7bb06f45e` |
| **chainload-boot-UNSAFE.img** | 19,509,248 | `032d472c10dd137159960ef3981d47b70d469216a8a903a6c1bdabcba82d76e3` |
| payload.itb (QEMU test) | 18,459,384 | `06cb876adca732201990a7ed19495b835e4693b22b8fbb3ef131c75cf0d4e9f4` |

U-Boot patch-set hash: `3c81d79f…85e9`.

### Drafted plan for the first device step (NOT requested, NOT approved)

| | |
|---|---|
| Operation | `fastboot boot chainload-boot-UNSAFE.img` (SHA-256 `032d472c…76e3`), once, with the phone already put into fastboot mode by the owner |
| Purpose | Observe P6 (ABL acceptance), `abl_fit` output (initrd range, **live splash_region**), and the stage-1 `KERNEL-OK` / `USB-OK` markers on USB ACM |
| Writes | No storage writes. Volatile state only |
| Risks | Rejection (harmless; ABL falls back to fastboot). Panic (reset). Hang (forced reset). Secure fault (reset). **Not risk-free** |
| Prerequisites | `docs/recovery-plan.md` §7 items 1–10 ✅, independent review |
| Recovery | `docs/recovery-plan.md` §5 |
| Approval | Explicit approval by the owner of this single command. No agent can grant it |

## 10. Remaining blockers

1. **P4: Exact-build recovery firmware.** `T1RM33.1-110-17-8-2` with a vbmeta digest equal to the phone's is not obtained. The analysed package is older, bootloader included, so it must never be flashed as recovery.
2. **P6: ABL runtime behaviour** (does it use `text_offset`, `/memory` sanity, initrd range). Narrowed by static evidence; needs hardware.
3. **P5: Framebuffer format and stride.** Unverifiable statically; the first hardware run would report ABL's live `splash_region`.
4. **P7: Hang recovery** relies on a forced reset; timing unverified.
5. **No berlna blankflash.**
6. **Independent review** (checklist item 1) of Phases 3 and 3.5.
