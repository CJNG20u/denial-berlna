# Stock firmware analysis (Phases 3.5 and 3.6)

> **Phase 3.6 update:** the installed firmware was extracted read-only from the
> phone over ADB root (owner-approved). See [Installed firmware](#installed-firmware-phase-36-read-only-extraction)
> below. It supersedes the package as the reference for this phone.

Phase 4.6 audited a complete official `T1RMS33.1-110-17-12` package obtained
through Motorola Software Fix. Its base device tree is byte-identical to the
installed build's; its ABL, kernel and DTBO are not. See
[the Phase 4.6 report](../reports/phase-4.6-progress.md) and
[recovery readiness](recovery-readiness.md).

Installed on the phone (Phase 1, read-only getprop): **`T1RM33.1-110-17-8-2`**
(`bc18e6-311a5`), bootloader `MBM-3.0-berlna_global-f3f80e80a08-240529`.

Analysed package: **XT2141-2 BERLNA RETUS `T1RMS33.1-110-17-8`** (`ad734e-da9369`),
supplied by the owner from a third-party mirror (addrom). It is **not**
from an official Motorola channel and **not** the installed build.

Everything below is host-only static analysis. Nothing extracted from the
firmware was executed, nothing was flashed, and no command ran on the phone.
Images and extractions stay in `../denial-berlna-out/firmware/` (mode 0700),
never in Git. Reproduce with:

```sh
scripts/analyze-firmware.sh '<firmware-dir>' [<private getprop capture>]
```

## Verdict

| Question | Answer |
|---|---|
| Right model, region, carrier ID? | **Yes.** `berlna_global` / XT2141-2 RETUS. HAB product `berlna`, CID 50 (Retail), security version 34; the phone reports `hab.product=berlna`, `hab.cid=50`, `hab.csv=34` |
| Internally consistent and correctly signed? | **Yes.** All 26 `flashfile.xml` MD5s match. Both vbmeta RSA-2048 signatures verify with the embedded key (SHA-1 `fd29248b…fa0ee`). boot, dtbo and vendor_boot hash to their salted descriptors, and their AVB footers agree |
| Same build as the phone? | **No.** vbmeta digest **differs** from the phone's `ro.boot.vbmeta.digest`. vbmeta size 6656 vs the phone's 6720. Build `T1RMS33.1-110-17-8` vs `T1RM33.1-110-17-8-2`. Bootloader 2024-04-18 vs the phone's 2024-05-29 |
| Useful for **hardware analysis**? | **Yes**, with the caveat that it is one build earlier: the DT, panel config, memory map and ABL behaviour of this board generation |
| Verified as suitable for **recovery**? | **No.** It is not the installed build, and its bootloader is **older** than the phone's (anti-rollback risk, below). Model and region matching is not enough |

## Inventory and metadata

- 33 files (7.5 GiB). SHA-256 of every file in `../denial-berlna-out/firmware/SHA256SUMS.firmware` (private).
- `*.info.txt`:
  - Fingerprint `motorola/berlna_global/berlna:13/T1RMS33.1-110-17-8/ad734e-da9369:user/release-keys`.
  - Modem `M7325_HI43_45.1293.01.104R`, FSG `FSG-7325-02.138`, MBM `MBM-3.0-berlna_global-daf8cbfd1-240418`.
  - Build date 2024-04-18.
- `signing-info.txt`:
  - `HAB_PRODUCT berlna`, `HAB_SECURITY_VERSION 34`, `HAB_CID 50`, customer region Retail.
  - `BOOTLOADER_ANTI_ROLLBACK_VER_SUM=009`, with `abl.elf=0x01` and the other components at 0x00 or 0x01.
- `flashfile.xml` / `servicefile.xml`: `berlna_global`, CID 0x0032.
  - Operations: `getvar`, `oem fb_mode_set/clear`, `flash` (partition table, bootloader, vbmeta, vbmeta_system, radio, bluetooth, dsp, logo, boot, vendor_boot, dtbo, super ×15), `erase` (carrier, ddr; flashfile also userdata and metadata).
  - **Read only; no step executed.**

## AVB

| Image | Result |
|---|---|
| vbmeta | struct 4224 B, rollback index **34** (location 0), flags 0, SHA256_RSA2048, signature OK. Chains `vbmeta_system` (location 2, same key). Hash descriptors boot, dtbo, vendor_boot. Hashtrees product, vendor. Props: boot/vendor `os_version 11`, product `13`, security patch 2024-05-01 |
| vbmeta_system | struct 2432 B, rollback index 34, signature OK. Hashtrees system, system_ext |
| boot | 54,415,360 B hashed; salted SHA-256 matches; footer vbmeta 768 B |
| dtbo | 3,266,100 B; matches; footer 640 B |
| vendor_boot | 3,190,784 B; matches; footer 640 B |
| vbmeta digest | SHA-256 over vbmeta(4224) + vbmeta_system(2432) = 6656 B. Computed independently and identical to `avbtool calculate_vbmeta_digest`. **Does not match the phone.** The 64-byte size difference means the installed vbmeta carries different descriptors (a later build), not just different hashes |

The hashtrees of `super` (system, system_ext, product, vendor) were not
checked. They are irrelevant to the RAM-boot plan and would mean unpacking
7 GiB of sparse images.

## Boot images

| | Stock (this package) | Our chainload image |
|---|---|---|
| boot.img header | v3, os 11.0.0, patch 2024-05, empty cmdline | v3, page 4096, os 13.0.0, patch 2024-05, empty cmdline |
| Kernel | uncompressed arm64 Image, 42,390,016 B. Header: `text_offset` **0x80000**, `image_size` 0x2ac8000, flags 0xa | U-Boot, 920 KB, arm64 Image header. **`text_offset` changed to 0x80000** (Phase 3.5) to match; `image_size` 0x227b60 covers the whole file; flags 0xa |
| Ramdisk | gzip cpio, 12,014,957 B | FIT payload |
| vendor_boot | v3, page 4096, vendor ramdisk 1,766,857 B. 4 concatenated DTBs (Lahaina v2.1, Lahaina, **Yupik**, a Motorola data blob). Cmdline `console=ttyMSM0,115200n8 … androidboot.hab.csv=34 androidboot.hab.product=berlna androidboot.hab.cid=50 …` | unchanged (stock) |

## Devicetree

- **Base:** vendor_boot DTB #2, "Qualcomm Technologies, Inc. Yupik", `qcom,msm-id = <475 0x10000>, <515 0x10000>`, `board-id <0 0>`.
- **berlna overlay:** `dtbo.img` entry **4** of 17 in this package (the only `qcom,yupik-Berlna`; **the index is build-specific**: 5 on the installed slot A, 14 on slot B), `qcom,board-id = <0x41 0x9100>`, `qcom,msm-id = <475 0x10000>`. The other entries cover other Motorola boards: Banks, Xpeng, Tundra, Jordan, Dubai, Berlin.
- **Effective tree:** base + overlay via `fdtoverlay` (`../denial-berlna-out/firmware/effective/`). The overlay's root properties (model, board-id) are handled by ABL, not `fdtoverlay`.

Comparison with our DTB (`scripts/firmware/dt_compare.py`):

| Area | Stock | Ours | Result |
|---|---|---|---|
| Reserved memory | 26 fixed carveouts | Table in `tests/check-reserved-memory.py` (from LineageOS source) | **Identical set**, all covered. Note: stock node names are misleading (label `pil_cvp_mem` is node `camera@86200000`, etc.); addresses rule. `pil_trustedvm_region@d0800000` has no `reg` in the effective tree |
| PMICs on SPMI | PMK8350 (SID 0), PM7325 (1), PM8350C (2), PM7325B (3), PMR735A (4) | SID 0, 1 only; PM8350C/PM7325B LDOs via RPMh | Subset; fine for stage 1 |
| USB HS PHY supplies | vdd = PM8350C L10 init 0.88 V; vdda18 = L1 init 1.8 V; vdda33 = PM7325 L2 init 3.072 V | Same rails, pinned at exactly those voltages | **Match** |
| USB | dwc3 `maximum-speed = "high-speed"`, `dr_mode = "otg"`; SS/DP PHY disabled; `param-override-seq <0xe9 0x70>` | high-speed, peripheral; SS PHY disabled; no tuning | Match (peripheral-only is intentional) |
| Keys | vol-up PM7325 GPIO 6 active-low; PON KPDPWR = KEY_POWER, RESIN = KEY_VOLUMEDOWN | Same | **Match** |
| Panel | `mipi_mot_vid_tianma_1080p_dsc_678` (NT36672E), **1080×2460**, video mode, DSC, 24 bpp | — | Recorded for the display stage |
| Splash | `splash_region` 0xe1000000 + 0x2300000; `dfps_data` 0xe3300000 + 0x100000 | simple-framebuffer 0xe1000000, 1080×2460, **disabled** | Address and resolution **verified**; format/stride **not** |
| Touchscreen | Novatek `NVT-ts-spi` on `spi@a94000`, IRQ TLMM 81, reset TLMM 105, 9.6 MHz | — | Recorded |
| GPU | Adreno 642L (`qcom,chipid 0x06030500`), speed-bin fuses | disabled | Recorded |
| UFS | reset **TLMM 175** active-low; VCC PM7325 L7 (2.4–3.544 V), VCCQ L9 (1.2–1.304 V) | disabled | Reset GPIO **now verified** (was "per dubai") |
| Clocks | APPS: yupik gcc, dispcc, videocc, camcc, gpucc, debugcc; **no LPASS clock controller** (ADSP-owned) | sc7280 gcc/dispcc/…, plus kodiak's `lpassaudiocc` enabled | **Discrepancy → `lpass_audiocc` disabled** |
| Power domains | 27 GDSC regulator nodes (downstream model) | genpd from the clock controllers + RPMhPD | Model differs by design |

## Bootloader (static analysis only)

`bootloader.img` is Motorola's `SINGLE_N_LONELY` container: XML recipes,
`abl.elf`, `xbl.elf`, `xbl_config.elf`, `qupfw.elf`, `aop.mbn`, `tz.mbn`,
`hyp.mbn`, `devcfg.mbn`, `keymaster.mbn`, `storsec.mbn`, `uefi_sec.mbn`,
`prov64.mbn`, `cpucp.elf`, `shrm.elf`.

- Versions:
  - ABL `MBM-3.0-berlna_global-f3f80e80a08-240418`, the **same source hash** as the phone's `f3f80e80a08-240529`, built 41 days earlier.
  - XBL `daf8cbfd1-240418` (`BOOT.MXF.1.0-00946.1`), TZ `TZ.XF.5.11-00632-1`, AOP `AOP.HO.3.0-00411`.
- ABL's EDK2 firmware volume was LZMA-decompressed in Python (905,416 B) and examined as strings only.

Evidence relevant to the chainload (boot-blockers P6):

| ABL string(s) | What it shows |
|---|---|
| "Fastboot boot command is not available in locked device" | `fastboot boot` is gated only on lock state; the phone is unlocked |
| `VNDRBOOT`, "UpdateBootParamsSizeAndCmdLine: Failed to find vendor_boot image", "Vendor Ramdisk Size" | Header v3: ABL reads vendor_boot from flash and combines it with the boot image, as designed |
| "Patched kernel detected", "Decompressing kernel image…", "Not Enough space left to load kernel image" | Plain Image, gzip and Qualcomm-patched kernels handled; a space check exists |
| "Kernel Load Address", "Ramdisk Load Address", "Device Tree Load Address", `base_memory_offset`, `devicetree_space_size` | Placement is computed from a base plus offsets, not from DT properties (none in the stock DTBs) |
| "Splash memory region before/after updating", `/reserved-memory/splash_region` | **ABL rewrites `splash_region` in the FDT it hands over** from its UEFI "Display Reserved" region |
| "Failed to boot Linux, falling back to fastboot" | Load errors drop back to fastboot (benign) |
| Orange-state warning text | An unlocked boot shows the warning screen first |

XBL's `uefiplat.cfg` memory map includes:
- `0xA0000000+0x10000000 "Kernel"`.
- `0xB0000000+0x10000000 "HYP RESERVED"`.
- `0xD0000000+0x10000000 "Guest VM"`.
- `0xE1000000+0x02400000 "Display Reserved"`, which equals splash plus dfps.
- `0x85800000+0x16F00000 "PIL Reserved"`.

Its panel table contains "tianma 670 dsc video Mode Panel (1080x2460 24bpp)".

Not determinable statically: whether ABL uses `text_offset`, and the GOP
pixel format and stride. Hence the header change, and the read-only splash
report in U-Boot.

## Anti-rollback and recovery suitability

- Rollback index 34 = the phone's `hab.csv` 34, so this vbmeta is not below the phone's AVB index **as far as the captured properties show**. The actual RPMB-stored indices are not readable without fastboot.
- The package's bootloader is an **older build** than the phone's. Bootloader-chain anti-rollback values on the phone are unknown, so flashing this `bootloader.img` is **not** known to be safe.
- Not the installed build, so not "known good" for this phone.

**Conclusion:** analysis firmware, not verified recovery firmware. Recovery checklist item 2 stays open.

## Installed firmware (Phase 3.6, read-only extraction)

How:
- `scripts/device-readonly-backup.sh --owner-approved-read-only` streamed 38 partitions and `/sys/firmware/fdt` with `adb exec-out su -c cat`.
- Each copy was verified against the phone's own `blockdev --getsize64` and `sha256sum`: **39/39 PASS**.
- A second, independent extraction was byte-identical.
- Nothing was written on the phone.
- `scripts/verify-device-backup.sh` repeats every check below on the host.
- Private copies live in `../denial-berlna-out/device-backup/` (mode 0700).

Partitions extracted:
- Both slots of boot, vendor_boot, dtbo, vbmeta and vbmeta_system.
- Both slots of abl, xbl, xbl_config, aop, tz, hyp, devcfg, keymaster, cpucp, qupfw, shrm, storsec, uefisecapp and prov.

Deliberately **not** read: persist, prodpersist, modemst1/2, fsg, fsc,
devinfo, frp, utags*, cid, hw, carrier, ddr, uefivarstore, rtice, connsec,
tzsc, ssd, apdp, metadata, misc and userdata (device-unique or security-sensitive).
super, modem, dsp, bluetooth and logo were out of scope.

### Slots

| | Slot A (active) | Slot B |
|---|---|---|
| Build | **T1RM33.1-110-17-8-2** (`bc18e6`), patch 2024-05-01 | T1RM33.1-110-17 (`9c458`), patch 2023-11-01 |
| AVB rollback index | 34 | 28 |
| vbmeta chain | RSA OK; size 4288 + 2432 = **6720**; **digest == phone's `ro.boot.vbmeta.digest`** | RSA OK; 6656 B; not the booted chain |
| vendor_boot, dtbo | match slot-A descriptors: **exact stock images of the installed build** | match slot-B descriptors |
| boot | **Magisk-patched** (Magisk 31.1); fails its descriptor | stock, matches slot-B descriptor |
| Bootloader chain | ABL `f3f80e80a08-240529` (== `ro.boot.bootloader`), XBL `daf8cbfd1-240529` | ABL `…-231104`, XBL `daf8cbfd-231104` (older) |

### Magisk and the original boot image

- `boot_a`'s ramdisk `.backup/.magisk` records the SHA-1 of the image Magisk patched: `df015fc3…005c`.
- That is **exactly the whole `boot_b` partition**: slot B's stock T1RM33.1-110-17 boot. Magisk's kernel is byte-identical to `boot_b`'s.
- So the phone runs slot A with a **slot-B (2023-11) kernel and ramdisk** plus Magisk, on top of slot-A (2024-05) vendor_boot, dtbo and system.
- There is no `/data/magisk_backup_*`. **The stock slot-A boot image (T1RM33.1-110-17-8-2) is not on the phone.**
- The downloaded package's boot.img does not match the slot-A descriptor either. A verified copy can only come from Motorola (Software Fix) or the matching OTA, checked against the descriptor in the extracted `vbmeta_a`.

### Installed vs package vs ours

- The installed Yupik base DTB and berlna DTBO (slot A **and** slot B) are **byte-identical** to the package's. So the effective DT is identical, and every Phase 3.5 DT conclusion holds for the installed firmware.
- `dt_compare.py` against the installed DT: **13/13 PASS**. The 26 carveouts equal our table, and rails, keys, PON, splash address and panel match.
- Installed XBL `uefiplat.cfg` memory map == package's. Installed ABL strings == package ABL apart from the build timestamp.
- No partition is byte-identical to the package, which is a third build (240418).
- The running kernel's Image header: `text_offset` **0x80000**, flags 0xa. This is the header the installed ABL boots today, and the one U-Boot now carries.

### Live ABL FDT (`/sys/firmware/fdt`): first-hand P5/P6 evidence

| | Value |
|---|---|
| `/memory` | 3 banks, 2-cell addresses, **unsorted**: 0x80000000+0x39700000, 0x180000000+0x100000000, 0xC0000000+0xC0000000 (7.90 GiB). U-Boot's snapdragon code sorts banks and allows 24 |
| `/chosen` initrd | 0xAF2A9000..0xAFFFEF56, 64-bit cells, **= vendor ramdisk (1,766,813) + boot ramdisk (12,216,761) bytes exactly**: header-v3 concatenation confirmed |
| `splash_region` after ABL's rewrite | 0xE1000000+0x2300000 (unchanged from the static value) |
| reserved-memory | same 26 fixed carveouts |
| Quirk | `/chosen/mmi,bl_sigs` has property names with `=`, `<`, `;`, `:`. `dtc` rejects the tree, libfdt doesn't. U-Boot reads ABL's FDT only via `fdt_check_header`/`fdt_path_offset`/`fdt_getprop`. A QEMU case now reproduces this quirk |
| `/chosen` also has | serial number, `mmi,*` hardware IDs, `kaslr-seed` (**private, never committed**). Root `qcom,msm-id <475 0x10000>`, `board-id <0x41 0x9100>` |

The live kernel command line has `console=null`: ABL overrides the vendor
`console=ttyMSM0`, so production builds have no UART console.

