# Phase 5H progress: early Linux investigation, firmware-protection fix, diagnostics

**Verified subsequent result** — [fifth physical boot and private baseline](phase-5h-physical-boot.md).
The investigation and gate decisions below predate that session.

**Host-side work only. No ADB, fastboot, flashing, reboot, partition change
or slot change was performed in this phase.** The only physical result used
is the owner's fourth RAM-only boot (Phase 5G image), as reported by the owner
and recorded in the owner's private host logs. Recovery readiness remains
**NO-GO**. A fifth boot needs a final safety review and fresh written owner
approval for the exact operation and artifact.

Baseline: `94f13cf` (`main`, Phase 5G CI green).

Labels: **Verified** = source, binary, log or owner observation, cited.
**Assumption** = reasoned but not observed.

## 1. Fourth physical boot (Phase 5G diagnostic image `3ee083e3…fa49`)

Sanitized from the owner's private ACM log and host kernel log. Serial numbers
and host details are omitted.

| Observation | Value | Label |
|---|---|---|
| U-Boot beacons | green, light gray, dark gray (stages 2–4) | Verified (owner) |
| U-Boot USB ACM | `18d1:4ee0` enumerated; full `bootcmd` log received | Verified (log) |
| FIT | all three SHA-256 checks passed; kernel `Linux 7.3.7-berlna-stage1` | Verified (log) |
| ABL initrd (this image) | `0xaeca3000..0xafffe2dd`; FIT at offset `0x1af59d`, copied to `0x259200000` | Verified (log) |
| Relocated DTB | `0xb96dd000..0xb96ff9af` | Verified (log) |
| Relocated initramfs | `0x2590f0000..0x2591ffbf3` | Verified (log) |
| `Starting kernel ...` | 21:33:37.336 UTC | Verified (log) |
| U-Boot ACM disconnect | 21:34:07.764 UTC (+30.428 s) | Verified (log + host kernel) |
| Linux USB `1d6b:0104` | never enumerated | Verified (host kernel log) |
| Android `22b8:2e76` | enumerated 59 s after the disconnect | Verified (host kernel log) |
| Android after reset | `boot_completed=1`, slot `_a`, vbmeta digest unchanged | Verified (owner) |
| Reset reason | `ro.boot.bootreason=reboot`, `sys.boot.reason=bootloader` | Verified (owner) |
| pstore | empty (root, read-only) | Verified (owner) |

**New verified fact (memory model).** The memory contract predicted that the
relocated DTB handed to Linux would be at `0xb96dd000`. Boot 4 printed exactly
`0xb96dd000`.

## 2. What the 30.4 s means

### 2.1 Which mechanisms could reset the phone ~30 s after kernel entry

| Candidate | Finding | Label |
|---|---|---|
| Kernel panic timeout | `CONFIG_PANIC_TIMEOUT=30` and `panic=30` on the payload command line. `panic()` → `emergency_restart()` → PSCI `SYSTEM_RESET`. | Verified (config, cmdline) |
| Linux APSS watchdog | `watchdog@17c10000` has `status = "reserved"` in the payload DTB, so `qcom_wdt` never binds. Boots 1–3 also hung for minutes in U-Boot without any reset, so no watchdog was armed at handover. | Verified (DTB; owner) |
| Regulator late cleanup (`regulator_init_complete`, +30 s after `late_initcall_sync`) | The only three regulators described are the USB HS PHY rails. `qcom-rpmh-regulator` starts with `enabled = -EINVAL`, and `regulator_late_cleanup()` skips any regulator whose `is_enabled` is ≤ 0. Untouched rails are therefore never switched off. | Verified (source `drivers/regulator/{core,qcom-rpmh-regulator}.c`) |
| Initramfs `/init` | It never reboots (it loops forever), and its safety contract forbids reboots. | Verified (`initramfs/init`) |

**Conclusion:** a Linux panic is the only mechanism found that produces this
reset (high confidence). It is not proven: no kernel output was captured.

### 2.2 When the panic happened (inference)

- **Not before `calibrate_delay()`.** Before calibration `loops_per_jiffy` is
  4096, so the panic loop's `mdelay()` (arch-timer cycles from lpj, `HZ=1000`,
  19.2 MHz counter) runs about 4.7× fast: a 30 s timeout would reset after
  about 6.4 s.
  - This also excludes a hang before `parse_args()` with
    `CONFIG_PANIC_TIMEOUT=30` and no timer.
  - Label: Verified source reasoning; assumes the counter runs at 19.2 MHz.
- **Within about 0.43 s of kernel entry** (30.428 s − 30 s), allowing for USB
  latency.
- **Before the DWC3 controller was reinitialised.** U-Boot leaves its gadget
  connected through `booti`; the host saw it vanish only at reset.
  - Linux's `dwc3` probe would reset the controller and drop the link
    earlier.
  - So Linux never reached a working `dwc3` probe. Label: Verified (log
    timing); the mechanism is an Assumption.
- **QEMU reference:** even TCG-emulated cores reach the end of arch initcalls
  (code 41) about 0.42 s after entry. A panic in the first few initcall levels
  fits the time window. Label: Verified in QEMU only.

### 2.3 Ramoops is empty, and that does not fit cleanly

- `of_platform_default_populate_init()` (`arch_initcall_sync`) creates the
  ramoops device **first**, and `ramoops_init` registers at `postcore_initcall`.
- So ramoops records the console before TLMM or GCC probe.

An empty pstore after the reset therefore means one of these (ranked):

1. **DDR contents are not kept across this reset path.** PSCI `SYSTEM_RESET`
   without Motorola's restart-reason cookie may be a hard reset on this
   firmware. *Inaccessible offline.* A positive control (stock Android
   `reboot`, then read pstore) would settle it; that is an owner-side device
   operation and was not done.
2. The panic came **before** `arch_initcall_sync` (early initcalls, `smp_init`).
3. ramoops failed to probe on this hardware (no evidence).

## 3. Verified defect: firmware-owned TLMM pins and GCC clocks were unprotected

| Fact | Evidence | Label |
|---|---|---|
| Motorola's kernel reserves TLMM GPIOs 32, 33, 48–51, 56–59 | `drivers/pinctrl/qcom/pinctrl-yupik.c` `yupik_reserved_gpios[]`, in both moto kernel-msm `MMI-T1RM33.1-110-17-8-2` (`78c86034c`) and LineageOS `android_kernel_motorola_sm7325` (`78ec2cb07`) | Verified |
| Mainline `pinctrl-sc7280` has no reserved list; it relies on DT `gpio-reserved-ranges` | `msm_gpio_init_valid_mask()` (driver list → ACPI `gpios` → none); gpiolib applies DT ranges | Verified (pinned kernel) |
| `gpiochip` registration reads every valid line | `gpiolib.c:1330`: `gc->get_direction()` for each valid line, which reads `GPIO_CTL` | Verified |
| berlna's DTS had no `&tlmm` override at all | repo `device/berlna/sm7325-motorola-berlna.dts` at `94f13cf` | Verified |
| Every mainline SM7325/QCM6490 Android phone reserves pins | dubai, taoyao `<48 4>, <56 4>`; spacewar `<56 4>`; FP5 `<32 2>, <56 4>` | Verified |
| Motorola's GCC driver never registers 13 clocks | none of `GCC_{CFG_NOC_LPASS, MSS_*, QSPI_*, SEC_CTRL_CLK_SRC, WPSS_*}` exists in `gcc-yupik.c`; a control grep finds normal clocks (`GCC_USB30_PRIM_MASTER_CLK`, …) | Verified |
| Mainline registers them unless `protected-clocks` lists them; registration reads RCG/branch registers | `qcom_cc_drop_protected()` in `drivers/clk/qcom/common.c` | Verified |
| berlna had no `&gcc protected-clocks`; dubai, spacewar and taoyao list exactly these 13 | upstream DTS | Verified |
| Reading these registers from the HLOS aborts the CPU (XPU) and panics with `panic_on_oops=1` | mainline practice and commit history; not observed on berlna | **Assumption** |

**Probe order (Verified):**

- TLMM probes during `arch_initcall_sync` (driver at `arch_initcall`).
- GCC probes at `subsys_initcall`.
- Both run before `dwc3` and `simpledrm` (`device_initcall`), which fits §2.2.

### Ranked hypotheses for the fourth-boot stop

1. **TLMM probe reads a TrustZone-owned GPIO register.** The missing
   protection is verified; whether it is fatal is assumed. Fits timing, reset
   reason and USB. Does not fit the empty pstore unless §2.3 (1) holds.
2. **GCC probe touches a firmware-owned clock.** Same evidence level, slightly
   later.
3. **Another early SoC interaction** (`smp_init`/PSCI CPU_ON, SCM, interconnect,
   LLCC, dispcc, SMMU) or an earlier panic consistent with the empty pstore.
   No specific evidence.

**Excluded with evidence:**

- watchdog, regulator cleanup, initramfs reboot;
- the 52-bit-VA/no-LPA2 fallback: the same Image boots to `KERNEL-OK` in QEMU
  on `cortex-a76` and `cortex-a55`;
- missing `no-map` coverage: all 24 stock `no-map` carve-outs are covered by
  `no-map` regions in our payload DTB, checked against the private live ABL
  FDT.

**ARM64 handover requirements:**

| Requirement | Status |
|---|---|
| DTB | `0xb96dd000`, 8-byte aligned, < 2 MiB (Verified, log) |
| Kernel placement | 2 MiB-aligned `kernel_addr_r`, `text_offset` 0, flags bit 3, in place (Verified, source/model) |
| `x1`–`x3` | 0 (`booti`) |
| MMU, D-cache, IRQs | off/masked by U-Boot `cleanup_before_linux` (Verified, source) |
| Exception level | EL1 under the Qualcomm hypervisor, like the stock kernel (Assumption) |

## 4. Changes

### Correction (production and diagnostic)

The DTS now has:

```dts
&gcc  { protected-clocks = <13 firmware-owned clocks, as on dubai/spacewar/taoyao>; };
&tlmm { gpio-reserved-ranges = <32 2>, <48 4>, <56 4>; };
```

This only *removes* hardware accesses. The DTB is also U-Boot's control DTB.
U-Boot's code bytes are identical to boot 4; only the appended DTB changed.

### Diagnostics

- **Kernel patch `0003`** (`CONFIG_BERLNA_BREADCRUMB=y`, inert without
  `berlna.breadcrumb=1`):
  - Six-band codes 33–44 at 12 points, from `setup_arch` (after
    `arm64_memblock_init`) to the exec of `/init`.
  - A panic notifier redraws the last code with magenta bands.
  - The frame is validated as in U-Boot:
    - one `/chosen` simple-framebuffer, 2/2 cells, a8r8g8b8/x8r8g8b8;
    - sane geometry, page-aligned base;
    - inside one `no-map` `/reserved-memory` region;
    - memblock memory but not linear-mapped;
    - clear of the kernel image, FDT, initrd and ramoops.

    Any failure disables the breadcrumbs, with the reason logged.
  - Before the allocator exists it writes through chunked `early_ioremap`;
    afterwards it uses one `ioremap_wc` mapping.
  - It stops drawing once a framebuffer driver has registered.
  - The code table lives in `bootloader/include/berlna_diag.h`, shared with
    U-Boot; codes 33–44 are disjoint from U-Boot's 1–32 and 48–62.
- **Kernel config:**
  - `CONFIG_DRM_PANIC=y` with `DRM_PANIC_SCREEN="kmsg"` (`simpledrm`
    implements `get_scanout_buffer`), because fbdev's deferred-I/O worker does
    not run during a panic.
  - `CONFIG_FONT_TER16x32=y`.
- **Diagnostic payload only** (`package-chainload.sh --i-understand-this-is-unsafe-diag-5h`):
  - `/chosen/framebuffer@e1000000` set to `status = "okay"`, the same node and
    clocks as mainline dubai/spacewar;
  - `BERLNA_DIAG_CMDLINE` = production command line with `panic=45`, plus
    `console=tty0 fbcon=font:TER16x32 berlna.breadcrumb=1`.

  The production payload keeps the framebuffer disabled and `panic=30`.
- **Packaging guard:** the `-diag-5f` and `-diag-5g` paths are refused.

### Tests and validation

- `tests/qemu-breadcrumb.py` (20 checks); `tests/check-breadcrumb-frame.py`.
- New checks in `check-dtb.sh` and `check-dtb-regressions.sh`,
  `test-berlna-diag.py` (Linux codes, magenta) and `phase4-regressions.py`
  (2 tests).
- New `validate-build.sh` and `validate-chainload.sh` sections; CI updated.

## 5. Validation results (host only)

| Check | Result |
|---|---|
| Kernel build (`build-kernel.sh`, patches 0001–0003) | **0 warnings**; Image `ce2bda4b…`, DTB `7e638842…` |
| Breadcrumb call sites in `vmlinux` | 12/12 in the expected functions; `berlna_bc_setup` right after `arm64_memblock_init` |
| U-Boot (`build-bootloader.sh all`) | **0 warnings**; configs unchanged; diag/production code bytes identical to boot 4 |
| `validate-build.sh` | PASS: DTB assertions and negative regressions (incl. the 2 new mutations), initramfs safety, QEMU virt boot, **QEMU breadcrumbs 20/20**; `dtc W=1` shows only the inherited DSI warning; dt-schema runs in CI |
| QEMU breadcrumbs | sequence 33→44 exact and pixel-checked; panic → code 43 in magenta; inert without the parameter; refusals for linear-mapped, ramoops-overlapping and unaligned frames; `simpledrm` + fbcon take over and later codes are not drawn |
| QEMU on `cortex-a76`/`cortex-a55` (no LPA2) | `KERNEL-OK` (one-off check, §3) |
| `validate-chainload.sh` | **133 PASS, 0 FAIL**: preserved 5C/5E/5F/5G hashes; diag FIT kernel and initramfs identical to production; diag DTB = validated DTB except bootargs + framebuffer status; frame placement rules incl. boot-4 FDT/initrd; production keeps diagnostics off; kernel config and symbols; LMB binary checks; QEMU chainload incl. `lmbfail` |
| Memory contract (private live ABL FDT, 5H artifacts) | **GUARDED**, same placement; kernel `image_size 0x2fd0000` fits its 128 MiB buffer |
| Host tests | `phase4-regressions` 14, `test-memory-contract` 29, `test-ramoops` 7, `test-berlna-fb` 1, `test-berlna-diag` 3, `test-berlna-lmb` 2, `test-lmb-calls` 9, `test-recovery-audit` 12, `test-stock-image` 4, `test-acm-log` 5; `check-kernel-storage`, `check-initramfs-safety`: all PASS |
| Packaging | `-diag-5h` reproducible (identical hash twice); `-diag-5f`/`-diag-5g` refused |
| Privacy scan | clean |
| CI | section 8 |

## 6. Artifacts (private, outside the repository)

| Artifact | SHA-256 | Status |
|---|---|---|
| **Phase 5H diagnostic image** `$OUT_DIR/UNSAFE-chainload-diag-5h/chainload-diag-5h-UNSAFE.img` (19,468,288 bytes; corrected in the final safety review) | `f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1` | **UNREVIEWED / NOT AUTHORIZED** |
| Diagnostic payload FIT | `b3cf057e8ff35415a222b3cecb618db810e133caa198c73b622e0b1a156ae721` | — |
| Diagnostic payload DTB | `fb8f691f4631cb02c2619d7a1a03e0b606af7e3665578744b527edcbb4294944` | — |
| Diagnostic U-Boot `u-boot-berlna-diag.bin` | `0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620` | code identical to boot 4 |
| Production image `$OUT_DIR/UNSAFE-chainload/chainload-boot-UNSAFE.img` | `f6b142cd7d64cacf658c7ea1d35ec70f17ac6383f1b45b35d95f96663f58b2c6` | not proposed for boot |
| Kernel `Image` / `Image.gz` / DTB | `ce2bda4b…` / `584d96fe…` / `7e638842…` | rebuilt |
| Initramfs | `1caeab91…` | unchanged (reused) |
| Preserved boot-4 image and all 5G artifacts | `3ee083e3…fa49` in `$OUT_DIR/preserved-phase5g/` | preserved |
| Earlier boot images | `ed6300fd…`, `9bf87b07…`, `6a176ee5…` | preserved; hash-checked |

## 7. What a fifth boot would show

| Observation | Conclusion |
|---|---|
| Codes 33… then kernel text, `1d6b:0104` enumerates, shell | Linux runs; the DT fix removed the stop (consistent with H1/H2) |
| Kernel text then a panic screen | Read the panic message and backtrace: the root cause, directly |
| A code in **magenta** (33–42) | Panic before the display driver, localised to that stage (e.g. 40 = arch initcalls/TLMM, 41/42 = subsys/GCC) |
| A white code that stays, reset ~45 s | Panic in a context where the notifier did not run; stage still localised |
| A white code that stays, no reset | Hang without panic at that stage |
| Still dark gray (U-Boot stage 4), reset ~45 s | Panic before `arm64_memblock_init`, or the frame was refused (no breadcrumbs). QEMU and `check-breadcrumb-frame.py` show the frame passes the kernel rules. |
| Reset at ~30 s | Not a panic: a 30 s mechanism outside this analysis |
| After any reset | Owner may read `/sys/fs/pstore` read-only. Records present show ramoops survives; still empty supports §2.3 (1). |

## 8. Residual risks

- **New hardware interactions** (all RAM-only, no storage):
  - `simpledrm` takes references on display clocks and the MDSS power domain.
    `dispcc` already probed in boot 4's DT. It changes no rate and writes only
    the splash frame.
  - The DRM panic screen writes only that frame.
  - Breadcrumbs write only the validated frame.
  - Everything else Linux touches is as in boot 4, minus the now-protected
    pins and clocks.
- **The fix may not be the whole story.** H3 remains possible. The diagnostics
  are designed to show where the boot stops even if it is.
- **Unverified:** the panel's red/blue order (irrelevant to the codes) and
  whether the panel stays lit once Linux runs (`clk_ignore_unused`/
  `pd_ignore_unused` keep display clocks and GDSCs on; no panel regulator is
  described).
- **Pre-`bootcmd` failures still need a forced reset** (U-Boot `hang()`).
  Linux panics reset after 45 s with the diagnostic command line.
- **Recovery readiness stays NO-GO** (no blankflash; stock boot image missing).

## 9. GO / NO-GO

| Gate | Status |
|---|---|
| Host investigation, DT correction, diagnostics, validation | **GO** (CI run 49418745343 passed) |
| Fifth RAM-only boot of `f41bdd3a…7ae1` | **Not authorized.** Needs a final safety review and fresh written owner approval |
| Recovery readiness | **NO-GO** |

## 10. CI

| Commit | Scope | CI outcome |
|---|---|---|
| `a1bf023` | Phase 5H DT fix, kernel breadcrumbs, diagnostics, tests, report | **PASS**: [run 49418745343](https://github.com/CJNG20u/denial-berlna/actions/runs/49418745343) (privacy 7 s, build 32 m 38 s) |

The CI run rebuilt the kernel (patches 0001–0003), DTB, initramfs and all
U-Boot variants on the runner's toolchain. Results:

- **dt-schema:** 0 findings, including the new `protected-clocks` and
  `gpio-reserved-ranges`.
- **DTB:** assertions and mutations passed.
- **QEMU breadcrumbs:** 20/20.
- **Chainload validation:** 127 PASS, 0 FAIL. The 6 further local-only checks
  (4 preserved-image hashes, 2 binary self-tests on defective ELFs) need
  private files and passed locally (133).

CI uploads logs only, and the runner's binary hashes differ from the local
toolchain's. The artifact for review is the locally built
`f41bdd3a…7ae1`.
