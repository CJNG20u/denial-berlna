# Phase 6F · Adreno 642L host-only candidate

## Owner decision (recorded, not a review)

The human owner gave explicit written approval in the current session to start
Phase 6F **host-only** development and to **defer** the independent review of 6D
and 6E. This report records that decision. It does **not** claim that 6D, 6E 0001
or the 6E.1 maintenance changes were independently reviewed. They were not, as the
[review packet](phase-6de-review-packet.md) still states. The owner kept the
review **mandatory before any integrated hardware test**. The decision does not
change the hardware rules in AGENTS.md §1. **Recovery remains NO-GO.** No device
operation, flashing, firmware loading or storage change took place.

## Scope

This report covers the first 6F milestone in the [Phase 6 plan](../docs/phase-6-plan.md#6f--adreno-and-freedreno):
isolate GPUCC, GMU, power domains, OPP, interconnect, Adreno SMMU and the ZAP
path, before any submission. Claude Code wrote all of it, so **none of it is
independently reviewed**. The base is `d78b6a6`, with Perpetua (**P**)
`perpetua/v7.3` `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`.

| Artifact | Kind | Status |
|---|---|---|
| [GPU DT delta](../kernel/phase6f/berlna-gpu.dtsi), [composition](../kernel/phase6f/candidate.dts) | Real DT | Scratch DTB only. GPU only: MDSS, touch and storage stay disabled |
| [Config delta](../kernel/phase6f/gpu.config) | Real Kconfig | Full ARM64 `Image` in private scratch. Never packaged |
| [Command-line requirement](../kernel/phase6f/cmdline.require) | Requirement | `msm.separate_gpu_kms=1` plus 5H's clock and PD policy. Not a boot artifact |
| [Checker](../scripts/host/phase6f.py), [runner](../tests/check-phase6f.sh) | Host tests | Pinned sources, private stock DT, DT delta, mutations, schema, build |

6D and 6E files and every 5H artifact are unchanged. The runner fails if a
display or touch candidate references the GPU.

## Verified findings

**F1 (Medium) · Unknown speed-bin fuse overclocks one stock bin.** P's
`a6xx_catalog.c` maps chip `0x06030500` fuses {0, 117, 129, 172, 190}. Any other
fuse falls back to supported-hw `BIT(0)` (`a6xx_gpu.c`, `missing support for
speed-bin`), which allows up to 550 MHz. Stock berlna lists fuse `0x60` (96),
capped at **450 MHz**. P has no entry for it. Fuses `0x00` and `0x94` get lower
ceilings than stock, which is safe. Verified by `phase6f.py speedbins` against P
and against the private stock power-level bins.

**F2 (High for any GPU DT) · No speed-bin cell enables every OPP.** The berlna
board keeps QFPROM disabled, because Phase 3 found that it exposes a fuse-blowing
path. Deleting the GPU's `nvmem-cells` to work around this makes
`a6xx_read_speedbin()` return `-ENOENT`. Then no supported-hw mask is set, and all
OPPs up to **900 MHz** become usable, above the highest stock bin (812 MHz).
Keeping the cell instead would defer the GPU forever, because the provider is
disabled.

**Candidate response to F1 and F2.** Fuse access stays off. The OPP table keeps
only 315 MHz (LOW_SVS) and 450 MHz (SVS): every stock bin supports both, and they
are at the stock RPMh levels. This is deliberately conservative. Higher OPPs need
the actual fuse value, which is **Inaccessible** without relaxing the eFuse
decision, or an owner-approved read-only eFuse provider (`read-only`) reviewed
separately.

**F3 (High) · A missing or disabled zap-shader node selects an insecure path.**
`zap_shader_load_mdt()` uses `of_get_available_child_by_name(..., "zap-shader")`.
On `-ENODEV`, a6xx writes `RBBM_SECVID_TRUST_CNTL` directly. A production-fused
part is expected to refuse that write (**Assumption**: the result is an access
violation). The candidate keeps the node and its `memory-region` and names
`qcom/sm7325/motorola/berlna/a660_zap.mdt` (see F5). The tests reject each of
these mutations:
- Dubai's path, the a615 files and the legacy name lookup.
- A squashed `.mbn` name, which the stock partition does not provide.

**F4 (process) · GPU-only requires `separate_gpu_kms`.** With the default
`separate_gpu_kms=0`, `adreno_probe()` only adds a component to the MSM display
master. In a GPU-only DT the GPU would never bind. With 6D it would tie display
takeover to the GPU (audit L10). Both cases need `msm.separate_gpu_kms=1`. A
module parameter cannot be forced from DT or Kconfig, so it is recorded as a
requirement that the runner checks. Any future packaging gate must enforce it.

**Confirmed against stock (private DT, facts only).** Every fact in this table
matches P:

| Fact | Value |
|---|---|
| Chip ID | `0x06030500` |
| GPU IRQ | SPI 300 |
| GMU | Registers `0x3d6a000`+`0x34000` and PDC `0xb290000`, IRQs 304 and 305, SMMU stream 5 mask `0x400` |
| ZAP | PAS ID 13, basename `a660_zap`, `no-map` carve-out `0x8b71a000`+`0x2000` |
| Speed-bin cell | `0x1e9`, 2 bytes, bits 5..12 |
| Stock power-level bins | Six bins: 812, 812, 700, 608, 550 and 450 MHz at LOW_SVS..NOM_L1. Each frequency is at the RPMh level P uses |

**F5 · berlna's own signed GPU firmware, found offline (Verified).** The official
`T1RMS33.1-110-17-12` package was unpacked read-only by host parsers, and nothing
from it was executed. Its `radio.img`:
1. is a Motorola `SINGLE_N_LONELY` container, ending in `LONELY_N_SINGLE`;
2. holds `NON-HLOS.bin`, an Android sparse image;
3. which unsparses to the ext4 `modem` partition, read with `debugfs`;
4. whose `image/` folder holds `a660_zap.mdt` with `.b00`–`.b02`, plus
   `a660_sqe.fw` and `a660_gmu.bin`.

The vendor partition's `a615_zap`, `a619_gmu` and `a630_sqe` belong to other
GPUs. [`gpu-firmware.py`](../scripts/host/gpu-firmware.py) pins the file digests
and checks the ZAP:

| Check | Result |
|---|---|
| ELF | QDSP6 ELF32, and `.mdt` is `.b00` + `.b01` |
| Integrity | Every segment matches the SHA-384 table in the signed hash segment. A one-byte change in `.b02` is refused |
| Signer | Motorola attestation chain (Root CA 7230 → Attestation CA 723-10) |
| Device binding | `HW_ID 001920E102E80000` = SM7325, OEM `0x02E8`, `DEBUG 0` (production), `SW_ID 2` |
| Carve-out | `qcom_mdt_get_size()` span `0x7b8` fits the `0x2000` carve-out |

This is the device-signed image TrustZone authenticates (PAS 13). It is legitimate
for berlna, and it is not a substitute. Denial's own Motorola port mounts the
stock `modem` partition read-only (ext4, `noload`) and binds `image/` at
`qcom/<soc>/motorola/<codename>/` (phonewave `stock-firmware.conf`). The kernel
then loads the files in place, and the repository never carries them. The stock
SQE and GMU differ from linux-firmware 20261124. Which pair to load is a
hardware-test decision: linux-firmware's is the mainline-tested and
redistributable choice. **Not done:** no firmware was loaded or packaged, and no
blob is in Git. Copies stay private under `$OUT_DIR/phase6f-firmware/`.

**F6 (High, blocks the GPU hardware step) · No thermal protection without an
eFuse decision.** 5H's DT already has both TSENS blocks and 28 thermal zones,
and P's `gpuss0/1` zones match stock: passive at 95 °C, critical at 110 °C,
cooling the GPU through devfreq. But 5H builds no TSENS driver, so no zone
binds, and `QCOM_TSENS` `depends on NVMEM_QCOM_QFPROM`, which Phase 3 and the
storage gate keep off. The pinned sources show two ways out, and
`phase6f.py efuse` checks both:
- **Option A (thermal):** SC7280 (`qcom,tsens-v2` → `ops_generic_v2`) has no
  calibrate hook and reads no eFuse. Building the QFPROM driver while the
  `efuse@784000` node stays disabled lets TSENS bind, and the driver has no
  device to bind. The runner resolves this
  ([`proposal-efuse-readonly.config`](../kernel/phase6f/proposal-efuse-readonly.config)),
  and the storage gate flags exactly `CONFIG_NVMEM_QCOM_QFPROM=y`.
- **Option B (speed bin, later):** `qfprom_probe()` installs its write path
  only when a second register region exists. A node with only the
  corrected-values region plus `read-only`
  ([`proposal-efuse-readonly.dtsi`](../kernel/phase6f/proposal-efuse-readonly.dtsi))
  has no way to write fuses, and would let the GPU read its real speed bin.
  F1 still applies to fuse `0x60`.

**Option A is now in the 6F candidate (owner direction, 2026-12-15),
preparation only.** `gpu.config` builds QFPROM and TSENS in, and
`efuse@784000` stays disabled. The checker rejects any enabled node with a
`qfprom` compatible. The full run (Image 46 MB, `tsens_driver` and
`qfprom_driver` built in) shows a 10-option config delta, and the storage gate's
only finding is `CONFIG_NVMEM_QCOM_QFPROM=y`, whose node stays disabled. That
exception still needs independent review before any hardware use. Option B
stays a proposal and in no candidate. The candidate checks
also require both GPU zones to read an enabled TSENS block, to trip at or
below the stock 95 °C and 110 °C, and to cool the GPU. Raising the trip,
dropping the map or disabling the sensor is rejected (27 mutations).

**5H `-110` (Assumption, narrowed).** In 5H, `SC_GPUCC_7280` is a module, and
the module-less initramfs never loads it. The Adreno SMMU's GPUCC clock supplier
therefore never appears. The candidate config builds GPUCC in. Only a boot can
show whether the timeout disappears (**Inaccessible** on host).

## Verified host validation

Runner: `TMPDIR=<scratch outside repo> tests/check-phase6f.sh`. Evidence is kept
in `$OUT_DIR/phase6f-runs/<UTC>-<commit>/` (`RESULT`, `INPUTS`, configs,
schema logs, build log, Image hash, `SHA256SUMS`).

| Check | Result |
|---|---|
| 5H baseline | Manifest, all 32,196 entries and image SHA-256 `f41bdd3a…c77ae1` verified before and after |
| Scratch base DTB | Byte-identical to the 5H control DTB |
| Pinned sources | Catalog entry, PAS 13, the F1/F2/F3 code paths, kodiak carve-out and fuse cell |
| Private stock DT | Chip, IRQs, GMU, ZAP PAS and carve-out, fuse cell and all six power-level bins |
| Candidate delta | Only: GPU `okay`, speed-bin cell removed, OPPs above 450 MHz removed, masks removed from 315/450, ZAP `firmware-name` added |
| Mutations | 23 unsafe changes rejected, each for its intended reason: ZAP absent, disabled, renamed, unmapped or overlapped; fuse cell or eFuse; 550, 900 MHz or undervolt; GMU, GPUCC or SMMU off; SMMU bypass; MDSS or UFS on |
| Upstream schema | `dt-validate` adds no diagnostic over the board. Negative control: a malformed GPU node is reported. `dt-validate` exits 0 on schema errors, so the runner judges its output |
| Config | 5H config plus the fragment resolves to exactly eight changes: `DRM_MSM`, `SC_GPUCC_7280`, `QCOM_MDT_LOADER` and `QCOM_UBWC_CONFIG` to `y`, plus the DRM core `DRM_MSM` selects. KMS, eFuse, user helper, `EXTRA_FIRMWARE` and test options stay off |
| ARM64 Image | Clean pinned archive plus the 5H kernel patches, as `scripts/build-kernel.sh` applies them. Image is 46 MB, 0 warnings, 349 s. GPU, GMU, zap loader, PAS, MDT loader and GPUCC are built in, with no DPU or DSI. Image SHA-256 `adcf2edc2bf338c7…09b6c`. Not packaged |

Evidence run `20261215T144150Z`, `RESULT` PASS, `SHA256SUMS` digest prefix
`61d8b3d29d7e7835`. It ran on the uncommitted tree. The commit holds the same
inputs (see `INPUTS`).

**Corrected during development.** Two errors were caught and fixed:
- An Image built from the pristine archive silently dropped 5H's
  `BERLNA_BREADCRUMB`. The runner now applies `kernel/patches` and pins the
  whole config delta.
- The schema negative control first relied on the `dt-validate` exit status,
  which was wrong. The runner now judges its output.

## GPU diagnostics (host and emulated validation)

[`msm-gpu-diag`](../tools/gpu-diag/msm-gpu-diag.c) talks to the pinned UAPI
directly, with no Mesa or libdrm, so it can run from a RAM-only initramfs. It has
four modes:
- **`info`:** chip ID (low 32 bits, plus the speed bin that Perpetua puts in bits
  32+), GMEM, maximum frequency, rings, VA range, faults and suspends.
- **`submit`:** one `CP_MEM_WRITE`, a fence wait and a read-back, with fault and
  timestamp deltas.
- **`syncobj`:** DRM timeline syncobjs (ETIME, signal, query, wait, transfer).
- **`selftest`:** PM4 encoding.

[`gpu-bringup-report.sh`](../tools/gpu-diag/gpu-bringup-report.sh) is for a future
approved boot only. It is read-only. It collects the GPU kernel messages, firmware
digests, DRM drivers, devcoredumps, the diag results, and Mesa's renderer, flagging
any software fallback.

`tests/check-gpu-diag.sh` checks the following:

| Check | Kind | Result |
|---|---|---|
| Host and static aarch64 builds against the pinned UAPI | Host | `-Werror` clean |
| Every type-7 header (128 × 16,384) against the kernel's `PKT7()` | Host | Equal |
| aarch64 selftest | **Emulated** (QEMU user) | PASS |
| Timeline syncobjs on the build host's amdgpu | Host GPU, generic DRM path only | PASS |
| `info`/`submit` against a non-msm node | Host | Refused (SKIP) |

No Adreno has run any of it.

## Not done, and why

- **Mesa/Freedreno.** See the [6G report](phase-6g-progress.md). Denial's
  `mesa-denial` (Mesa `98a55f45`) supports the whole `0x06030500` family.
- **Firmware loading.** No firmware was loaded or packaged (see F5). Whether TZ
  accepts the ZAP on this phone is **Inaccessible** until a hardware test.
- **Runtime.** GPUCC, GDSC, RPMh, interconnect, SMMU and GMU behaviour, thermal
  limits and the `-110` hypothesis all need hardware. They wait for the
  independent review, recovery readiness and fresh owner approval.

## GO / NO-GO

| Decision | Verdict |
|---|---|
| Further 6F host-only work (Mesa pinning, OPP or fuse policy proposals) | **GO** under the owner's deferral, isolated as above |
| Any 6F output in an image, or any device step | **NO-GO**. The independent review of 6D/6E/6F is outstanding, there is no thermal protection until F6 is decided, ZAP loading needs storage or private RAM delivery, and recovery is NO-GO |
