# Phase 3 report: bootloader integration and recovery preparation

Date: 2026-12-13. Host-only. **No command was run on the phone in Phase 3** (no adb,
no fastboot, no reboot). Data about the phone comes from the Phase 1 read-only
captures, which are kept privately outside Git.

## 1. Outcome

| Deliverable | Status |
|---|---|
| RAM-only DTB delivery | **U-Boot chainload implemented.** Built, structurally validated, QEMU end-to-end emulated. **Hardware UNTESTED** |
| Stage-1 kernel/DT audit | Done (`docs/stage1-audit.md`). Framebuffer, eFuse and SDAM reboot-mode disabled; 4 driver write paths removed; carveout coverage automated |
| Initramfs | Reworked: KERNEL-OK and USB-OK/FAIL reported separately, ACM serial primary, **no telnet / no network shell**, opt-in read-only USB-net diag, read-only pstore, richer diagnostics |
| Stock firmware XT2141-2 RETUS T1RM33.1-110-17-8-2 | **BLOCKED: not obtained** (`docs/firmware-analysis.md`). No substitute used |
| Recovery checklist | Updated (`docs/recovery-plan.md` §5–7): **NOT READY** (10 of 12 items open) |
| Build/CI | `bootloader/`, 3 new scripts, 2 new tests, CI extended. Two Phase 2 CI defects fixed |

**Readiness for a device experiment: NO-GO.** It is blocked by the recovery checklist,
starting with official firmware, and by independent review.

## 2. Research: verified sources

| What | Where | Pin |
|---|---|---|
| U-Boot (Qualcomm ABL chainload, SC7280 clocks/pinctrl, SMMU, RPMh regulators, femto-v2 USB PHY, DWC3) | https://source.denx.de/u-boot/u-boot.git (now redirects to git.u-boot-project.org; content verified by SHA) | tag `v2026.10` → `5508406582f6f7120dce0c4b3059819a41788db2` |
| U-Boot phone flow | `doc/board/qualcomm/phones.rst`, `board.rst` at that pin: U-Boot is booted as the Android boot image kernel ("`fastboot boot u-boot.img`"); `mach-snapdragon/board.c` prefers an embedded DT "to leave the downstream DT in place to improve ABL compatibility" | same |
| pmaports (DTB delivery on comparable devices) | https://gitlab.com/postmarketOS/pmaports.git | `817ed870e92a64963d926354fb74c75090811fcc` |
| Finding | QCM6490 devices (Fairphone 5, SHIFTphone 8) use **header v2 with the DTB in boot.img**. No device at this pin uses header v3/v4 or a vendor_boot DTB. dubai, spacewar, lisa and taoyao aren't packaged there. So there is no precedent for berlna's v3 layout, and U-Boot is the only route that needs no partition write | — |
| Downstream DT | LineageOS `android_kernel_motorola_sm7325` | `78ec2cb07da62f0828ee33b28d98ed8a7d40d43c` |
| Firmware mirror | `mirrors.lolinet.com/firmware/lenomola/2021/README.html`: 5-year retention; berlna directory now 404 | checked 2026-12-13 |

## 3. Bootloader (`bootloader/`, see its README)

Image layout: `boot.img` (header v3, page 4096) = **U-Boot** (kernel slot) +
**FIT payload** (ramdisk slot: `Image.gz` + berlna DTB with bootargs + initramfs,
SHA-256 per image). ABL concatenates the stock vendor ramdisk and ours. U-Boot's
new `abl_fit` command finds the FIT in that range by exact description,
validates it and copies it to an LMB buffer. Then `iminfo` (hashes), `imxtract`, `booti`.

- **Patches (ours):** `0001` adds `cmd/abl_fit.c` (+Kconfig/Makefile). `0002` makes mach-snapdragon reserve ABL's ramdisk and FDT in LMB before allocating load addresses.
- **Emulation-only patch:** qemu-arm uses the x0 FDT. It is applied only to the QEMU build, after the berlna build.
- **Config:** `qcom_defconfig` plus `configs/berlna.config`:
  - No storage drivers. Env never saved.
  - No EFI, capsule, DFU, fastboot, UMS or GPT paths.
  - No memory-write, I2C, GPIO, regulator or pinmux commands.
  - No WDT, VIDEO or NET.
  - `BOOTDELAY=-2`. Panic → reset. An idle failure console resets after 300 s.
- **Memory:** U-Boot's control DT is the validated kernel DTB, byte-identical, so LMB honours the same `/reserved-memory`. All load buffers come from LMB at runtime; no fixed addresses.

## 4. Stage-1 audit (summary of `docs/stage1-audit.md`)

Verified against downstream:
- PMIC SIDs.
- The 3 regulator voltages and the USB PHY supplies.
- HS-only USB.
- The vol-up GPIO.
- All 26 fixed carveouts (new automated test, run on the kernel DTB and on U-Boot's copy).

Explained as safe by mechanism: CPU OPPs (cpufreq-hw LUT) and PSCI idle states.

**Changed:**

| Change | Why |
|---|---|
| `framebuffer@e1000000` disabled | Format was assumed, and the stock DTB isn't available |
| `qfprom` disabled, `NVMEM_QCOM_QFPROM` off | eFuse write path |
| `/reboot-mode` disabled, `NVMEM_SPMI_SDAM` and `NVMEM_REBOOT_MODE` off | Persistent PMIC SDAM shared with Motorola's restart reason |
| `RTC_SYSTOHC` off | Hardware RTC write-back |
| `DRM_MSM` off | Not needed; nodes disabled |

**Corrected:**
- The APSS watchdog is `reserved` (firmware-owned), so `QCOM_WDT` never binds and hangs need a forced reset.
- The download-mode Kconfig named in my first draft doesn't exist in this kernel. It is the `qcom_scm.download_mode` parameter, default off.

**Residual risk:** sc7280-derived drivers under Motorola TZ/hyp, and LPASS AG NoC QoS writes. Both are volatile.

## 5. Initramfs

| Marker | Meaning |
|---|---|
| `KERNEL-OK` | Kernel reached userspace (independent of USB) |
| `USB-OK` / `USB-FAIL <reason>` | Gadget bound; waits up to 10 s for the UDC |
| `USB-CONFIGURED` / `USB-WAITING` | Host enumerated, or didn't within 120 s |
| `SHELL-READY ttyGS0` | ACM serial shell, the only interactive interface |
| `DIAG-SUMMARY errors=N` | Errors listed one by one |

- Markers also go to `/dev/pmsg0` (RAM).
- **Telnet removed.** The `telnetd`, `ftpd`, `tftpd`, `inetd`, `ntpd`, `rdate` and `hwclock` applets are not built. `berlna.usbnet=1` enables NCM + DHCP + a static read-only HTTP diag report; it never provides a shell.
- pstore is mounted **read-only**.
- `diag` now covers DT node status, reserved-memory, cpufreq policies, cpuidle, clock and power-domain summaries (debugfs, read-only), regulators, thermal, UDC state, the watchdog, bound drivers and deferred probes.
- `tests/check-initramfs-safety.sh` enforces all of the above (17 checks).

## 6. Validation results

| Category | Result |
|---|---|
| **STRUCTURAL** (`scripts/validate-build.sh`) | dt-schema 0 findings; dtc W=1: 1 berlna-related warning (upstream kodiak `dsi@ae94000` `#address-cells`); DTB assertions PASS (34 checks, incl. reserved-memory coverage); initramfs safety PASS (17) |
| **STRUCTURAL** (`scripts/validate-chainload.sh`) | 32 PASS, 0 FAIL: config policy, 37-command allowlist, compiled env, arm64 header, embedded DT == kernel DT, carveouts, boot.img v3 round trip, FIT contents == validated artifacts, FIT hash nodes, payload DT == kernel DT except bootargs, 19.5 MB ≤ 96 MiB |
| **EMULATION** (QEMU virt) | Kernel + initramfs boot PASS. Chainload 16 PASS: FIT found at unaligned offset behind a 3 MB fake vendor ramdisk, 3 hashes verified, `booti`, payload kernel → `KERNEL-OK`, kernel got only the FIT initramfs. Wrong-description and corrupted-hash payloads **fail closed**, nothing executed |
| **HARDWARE** | **UNTESTED.** Nothing has run on a berlna |

- Build warnings: kernel 0, U-Boot 0.
- Reproducibility: U-Boot, the chainload boot image and the QEMU payload are bit-identical across rebuilds (checked). The initramfs was reproducible in Phase 2; the kernel uses the same mechanism (pinned `SOURCE_DATE_EPOCH`, user, host, version).

## 7. Artifacts (local only, never uploaded or committed)

> **Superseded by Phase 3.5:** the DTB, U-Boot and chainload image changed
> (`lpass_audiocc` disabled, `text_offset` 0x80000, splash report). Current
> checksums are in `reports/phase-3.5-firmware-analysis.md`. The table below
> records the Phase 3 build.

Paths: `../denial-berlna-out/artifacts/` and `../denial-berlna-out/UNSAFE-chainload/`.

| File | Bytes | SHA-256 |
|---|---|---|
| Image | 47,225,344 | `781958d0f63c724658547a9ea258865420944d530361e4172cd0524f3a6dfbee` |
| Image.gz | 17,334,730 | `3167fc8cad074d6af189d6039c2ce1d16040ab422311eb1e93731fdabbeb74d3` |
| sm7325-motorola-berlna.dtb | 129,291 | `b3ff94eada4f317606f161646e0b33b624b33ee0977201bb33c902bb99305044` |
| config-berlna-stage1 | 256,573 | `d3acfb6d9248051077e507c512d7986d3978105b55597dd67e4907b3301ef34a` |
| initramfs-berlna-stage1.cpio.gz | 1,115,244 | `c586dbf7a8c62c99932e53a1601d017c80b20b3938f98c0cf40a535fb0c14a8a` |
| u-boot-berlna.bin | 920,347 | `8933804a208fb35ea90031de6e801583f1b7388f88c1fb7440da1f86b74263b2` |
| config-u-boot-berlna | 36,709 | `fb59e4a61f2a2e26bff4b9ea746a4e6b74cf3e4be27d76350c3a3ec6aa2d8420` |
| u-boot-qemu-chainload-test.bin | 1,005,568 | `d082fbf43665d59371bc4665dc48e6665695c8164242ba2d867ba77b11b4e146` |
| payload.itb (berlna) | 18,580,752 | `5d76c2735867abbbb2a5c8e3a629d4c358080fdd79eafc3cbe12088a9b22f9df` |
| sm7325-motorola-berlna-payload.dtb | 129,400 | `169a355a80d80f9673703b320798dbd0d94a4b51b3e2f681cbe6bd4e2f98df2d` |
| **chainload-boot-UNSAFE.img** | 19,509,248 | `5367667c01dd8a6322496dd188ed2a863091a2b43c78dcf827f039a3e36112ef` |
| payload.itb (QEMU test) | — | `06cb876adca732201990a7ed19495b835e4693b22b8fbb3ef131c75cf0d4e9f4` |

Toolchains:
- U-Boot: aarch64-linux-gnu-gcc 16.2.0, `SOURCE_DATE_EPOCH=1765584000`.
- Kernel: clang/LLD 23.1.3.

## 8. CI

Fixed two Phase 2 defects that failed run 49167320329:
- The BusyBox download timed out with no retry. Now it retries with timeouts, plus a cache; integrity is still enforced by the pinned SHA-256.
- `upload-artifact` rejected `..` paths. Paths now use `runner.temp`.

New steps: build U-Boot, package the chainload (QEMU + inspection image), validate the chainload. The summary shows both validation summaries. Uploads stay logs, checksums and configs only: no binaries. The control DTB extracted for checking is written outside `logs/`.

## 9. Blockers

1. **P4: Official stock firmware not obtained.** Motorola Software Fix needs the owner's account on Windows. The lolinet copy was removed. Any copy can be verified against the phone's `ro.boot.vbmeta.digest` (`docs/firmware-analysis.md`).
2. **P6: Motorola ABL behaviour** with a U-Boot kernel is unknown: `fastboot boot` acceptance, Image header use, `/memory` sanity, initrd range and ramdisk concatenation. Only hardware can answer.
3. **P7: Hangs need a forced reset.** The watchdog is firmware-owned, and the forced-reset timing on this unit is unverified.
4. **No display output** until the splash format is verified from stock firmware.
5. **No berlna blankflash.** A hard brick is unrecoverable by the owner.

## 10. Device operation that would come next (NOT requested now)

Proposed for **after** `docs/recovery-plan.md` §7 is complete and independent review is done:

| | |
|---|---|
| Operation | `fastboot boot chainload-boot-UNSAFE.img` (SHA-256 `5367667c…12ef`), once, with the phone already in fastboot mode, entered manually by the owner |
| Purpose | Observe ABL acceptance (P6), U-Boot `abl_fit`, and stage-1 `KERNEL-OK`/`USB-OK` over USB ACM |
| Writes | None to storage. Volatile only: RAM, RPMh votes, PMIC temp-alarm thresholds, USB PHY state |
| Risks | ABL rejects it (harmless). Panic or hang (forced reset). A driver touching a firmware-protected register (secure fault → reset). Electrical risk limited to 3 pinned rails at downstream voltages. **Not risk-free** |
| Prerequisites | Checklist items 1–10 ✅, battery > 60 %, owner present |
| Recovery | `docs/recovery-plan.md` §5: wait 60 s, forced reset with long Power (+ Volume Down), stock slot boots |

Requires the owner's explicit approval of that single command. Neither Claude nor another agent may approve it.

## 11. Ready for Codex review

Review order:
1. `bootloader/patches/0001`, `0002`
2. `bootloader/configs/*`
3. `scripts/build-bootloader.sh`, `scripts/package-chainload.sh`
4. `docs/stage1-audit.md` against the downstream sources (`scripts/fetch-sources.sh --all`)
5. `initramfs/init`
6. `tests/check-reserved-memory.py` (its downstream table)
7. `docs/recovery-plan.md` §7

Reproduce: `docs/BUILDING.md`.
