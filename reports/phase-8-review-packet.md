# Phase 8 · Independent review packet for P8-1 (native display test)

**For a reviewer who is not Claude Code.** This packet maps what P8-1 would
run on the phone, the hardware risks ranked by severity, and the findings that
are still open. The author wrote everything here: this is a self-assessment,
not a review. Line numbers refer to the pinned Perpetua tree `0c4e7e76` (P)
unless a repository path is given.

## 1. What P8-1 is

One RAM-only `fastboot boot`. Nothing is written to the phone.

| Stage | What runs | Changed since the fifth boot? |
|---|---|---|
| ABL → U-Boot | 5H diagnostic U-Boot `0f403ed2…` | **No**, byte-identical |
| U-Boot → Linux | FIT with kernel, payload DTB, initramfs | **Yes**: all three |
| Kernel | 5H config + 18 options: MSM DPU/DSI/7 nm PHY, Tianma panel, NT36675/GENI SPI (inert: SPI13 disabled in this DTB) | **Yes** |
| DTB | 5H board + `kernel/phase6d/berlna-display.dtsi` + bootargs | **Yes** |
| Initramfs | 5H cpio + `berlna-kms-test` + `fetch-rootfs` + `rootfs-step` (inert without `berlna.rootfs=1`) + the `/dev/console` character node (c 5 1, mode 0600) that `tools/rootfs-transfer/mkcpio.py:35` writes into every archive it builds | **Yes**, additions only (three files, one device node, one `/init` hook line) |
| Command line | 5H diagnostic line + `msm.separate_gpu_kms=1` (`kernel/phase8/p8-1.cmdline`) | **Yes**, one token |

Exact inputs: `kernel/phase8/p8-1.inputs`. The digests the packaged payload must
have are pinned there as `derived` lines and enforced by
`scripts/host/phase8-package.sh validate` (payload DTB `1b3c4e97…ecbf3`,
kernel.gz `10a671c7…c47f4a`, FIT `6ce6ee8e…4fe3c60d`). Superseded: after the
NO-GO review, kernel.gz `86b2751c…68d83` and FIT `59625e61…8614a`; after the
targeted re-review, FIT `aa6fd12e…7ac81d0` (initramfs `e11d6972…`), see §8.

## 2. Reading order

1. `kernel/phase6d/berlna-display.dtsi`: rails, splash IOMMU mapping, panel node.
2. `kernel/phase6d/panel-motorola-berlna-tianma.c` and `tianma.h`: inherited
   power state, reset handling, the single mode and the DSC parameters.
3. `kernel/phase6d/0001-drm-msm-mdss-defer-sc7280-boot-display-reset.patch`.
4. P takeover path (audit M3): `arm-smmu-qcom.c:589`, `iommu.c:671/3186`,
   `msm_iommu.c:744/774`, `arm-smmu.c:958/1199/1262`, `dpu_kms_take_over()`.
5. `kernel/phase8/display.config`, `kernel/phase8/config-delta.expected`.
6. `tools/kms-test/berlna-kms-test.c` (what the owner runs).
7. `scripts/host/phase8-initramfs.sh` and `scripts/host/phase8-package.sh`.
8. Background: [6D/6E audit](phase-6de-audit.md), [6D/6E packet](phase-6de-review-packet.md),
   [6E.1 review](phase-6e1-review.md), [Phase 8 report](phase-8-progress.md).

## 3. Hardware risks for P8-1, ranked

| # | Risk | Severity | Basis | Mitigation in P8-1 | What would show it |
|---|---|---|---|---|---|
| H1 | **Takeover of ABL's running DSC video stream (audit M3)** relies on Perpetua code never run on SC7280: the identity-domain splash mapping carried into msm's paging domain, and `dpu_kms_take_over()`'s running-state decision | High | Source reading; no SC7280 user | The USB console does not depend on the panel. A failed takeover falls back to an MDSS reset and a cold DSI start with the bias left on. An SMMU fault storm or hang is recovered by a forced restart | dmesg (`arm-smmu`, `dpu`, `msm_dsi`), KMS failure codes 2–4, dark or frozen panel |
| H2 | **Refresh rate and timing.** The panel driver offers one 144 Hz mode (`tianma.h:18`). If ABL runs another rate, msm's state and the hardware may disagree after takeover | Medium | 6C matched 48 stock packets and the PPS; the actual ABL rate on this unit is **Inaccessible** | The KMS test chooses no timing: it submits SETCRTC with the CRTC's current mode (`berlna-kms-test.c`, scanout step) and measures the flip rate. **Corrected (review M2):** this does not make P8-1 free of display changes. Exit releases the active framebuffer before the last-close fbdev restore, and removal may retry with the CRTC disabled; restart reaches DPU shutdown (see H4) | `KMS-FLIP-OK measured=` far from `expected=` |
| H3 | **Cold-start fallback** reprograms the 7 nm PHY with computed timing (audit L7). Computed timing passes every D-PHY minimum, but stock T_LPX margin is larger | Medium | `phase6e.py phy`, audit L7 | Only reached if takeover fails | `msm_dsi` errors, panel stays dark after `KMS-SCANOUT` |
| H4 | **Shared rails (audit M4).** L10C feeds the USB HS PHY (the console) and the DSI PHY; L6B feeds DSI and the (disabled) UFS/PCIe/QMP PHYs | Medium | 6D DT checks: L10C pinned at 880 mV, no `allow-set-load`; refcounted | **Corrected (review M2): P8-1 has display-off paths.** (a) KMS-test exit: `drm_fb_release` runs before `drm_lastclose` (P `drm_file.c:253,438–441`); removing the in-use FB may disable the CRTC (`drm_framebuffer.c:790–823,1043–1098`), so panel unprepare (off table; VDDI and bias kept) and DSI link/PHY power-down can happen, then the fbdev restore re-enables through the panel restart path. (b) `reboot -f`: `msm_kms_shutdown()` → `drm_atomic_helper_shutdown()` (`msm_kms.c:420–433`, `dpu_kms.c:1604`). The DSI PHY drops only its own L10C reference; USB keeps its own (6D sim). Console blanking stays off (`vt.c:181`). Runbook §3 step 6 confirms restoration separately from `KMS-DONE` | USB disconnect at the KMS-test exit or display restore; console not restored on the panel |
| H5 | **Panel "lit" detection** uses only GPIO 44's direction and level (audit L8). **Corrected (review H2):** a lit panel's enabled rails are now parked, never dropped, on any probe failure (GPIO direction, DSI attach, `-EPROBE_DEFER`) and on remove; the next probe adopts them, so one VDDI enable is held across reprobes | Low | Source; `tests/phase6d-panel.c` (real driver against an API shim) | No unbind in P8-1; failure paths keep VDDI under inherited bias. **Inaccessible:** actual rail response | A reset pulse on a lit panel (blink) in dmesg/visual |
| H6 | **Breadcrumb writes during the simpledrm→msm handoff.** `kernel/patches/0003` stops drawing once a framebuffer is registered; while none is (`num_registered_fb == 0`) it may still paint the splash region | Low | msm never frees the splash region (only `msm_mdss.c:694` reads `memory-region`), and the region stays no-map | Pixels in a reserved buffer at worst | Coloured blocks over the pattern early in boot |
| H7 | **Heat** without TSENS or ADC5 | Low for P8-1 | One CPU-light program: 300 flips take ~2.1 s, 20 s is the ceiling; MDSS load equals the splash ABL already runs | Owner's hand and the owner's elapsed-time abort (runbook §3 step 4, §4). The PM7325 alarm zones are stage indicators, not readings (§5) | See §5 |
| H8 | **Storage** | Very low | Storage gate passes with no exception; UFS node disabled in the payload DTB (checked by the packager); no block driver built | — | Any `/dev/sd*`, `/dev/mmcblk*`: abort |
| H9 | **New initramfs code** | Low | `rootfs-step` returns immediately without `berlna.rootfs=1` (first line); fetcher and KMS test only run when typed | Files added only; init differs by one checked line | — |

## 4. Open findings carried into P8-1

| Finding | Source | State |
|---|---|---|
| M3 takeover on SC7280 | 6D/6E audit | Open: **the** question P8-1 answers |
| M4 L6B in an integrated kernel | audit | Open for any kernel enabling UFS, PCIe or QMP PHY; not P8-1 |
| L6, L7, L8, L9 | audit | Open; low in P8-1 (no unbind; cold path only on fallback) |
| L10 GPU binding | audit | Closed for P8-1: GPU node disabled, `separate_gpu_kms=1` |
| H1, M1, M2, L1, L2, L4, L5 (touch) | audit / 6E.1 | Fixed host-side; touch is inert in P8-1 (SPI13 disabled) |
| `kill -1` before `switch_root` | Phase 8 | Code review only; not used in P8-1 |
| Scriptlet approval provenance for the RAM root | Phase 8 | Owner to confirm; not used in P8-1 |
| No independent review of 6D, 6E/6E.1 or Phase 8 | process | **Open**: this packet exists for it |

## 5. Thermal position

- **What Linux can see.** No TSENS and no ADC5. The PM7325 temperature
  alarm without an ADC reports the default 37000 m°C below the first
  over-temperature stage and a stage-derived value above it (P
  `qcom-spmi-temp-alarm.c:121,251–299,746`). **Verified** by source. Its
  zones therefore cannot show warming below a stage, and the alarm does not
  limit display-on time. Any value other than 37000 is an abort, not a margin.
- **P8-1** adds no sensor. The load is the splash scanout ABL already runs
  plus one short single-threaded test. Limits come from the operator: an
  independent elapsed-time bound (45 s from `KMS-START`) and an immediate
  abort on heat felt at the back of the phone. Firmware LMh/TSENS
  protection stays an **Assumption**. Thermal acceptance for P8-1 is an owner
  decision, not something this packet can close.
- **Before P8-3** (llvmpipe on 4 threads for up to 15 minutes), real
  temperatures are required. **Option T1 (recommended, no eFuse):** the PMK8350
  ADC7 (`adc@3100`, in the 5H DT with no channels) and ADC-TM5 gen2
  (`adc-tm@3400`, disabled) with the stock thermistor channels. The private
  effective stock DT shows `pmk8350_xo_therm`, `pm7325_quiet_therm`,
  `pm7325_sdm_skin_therm` and `pm7325b_chg_skin_therm`. This needs
  `QCOM_SPMI_ADC5`, `QCOM_SPMI_ADC_TM5` built in, plus thermal zones. It reads
  board thermistors over SPMI, reads no fuse, and stays outside the eFuse
  gate. **Option A (6F F6):** TSENS with the QFPROM driver built but its node
  disabled; it crosses the eFuse gate and needs an owner decision.
  Neither was in a candidate when this section was written. T1 is now
  variant P8-1T (§9). P8-1 itself is unchanged.

## 6. What the reviewer is asked to decide

1. Is the takeover path (H1) acceptable to try, given that the console and the
   return path do not depend on the panel?
2. Are the rail findings (H4, H5) acceptable given the display-off paths now
   documented in H4 (KMS-test exit, restart) and the parked-rail fix in H5?
3. Do the inputs in `kernel/phase8/p8-1.inputs` and the command line match the
   reviewed source? Rebuild with `tests/check-phase8.sh`:
   - the DTBs must match byte for byte;
   - the Image must match by `scripts/host/image-buildid-digest.py`
     (`56f712ec…d9d50b`). Only the kernel's build-ID varies between builds.
4. Record the decision with the exact digests (§1) in a signed review record
   outside the repository (runbook §6). Only then may `phase8-package.sh
   package` run, and only the owner may then approve one `fastboot boot`.

## 7. Targeted re-review after the NO-GO (corrections at `434ceb1`)

The [independent review](phase-8-p8-1-independent-review.md) of `6f47719`
returned NO-GO with six findings. Each correction has a regression test that
fails on the reviewed code and passes now. **Verified locally**, host only.

| Finding | Correction | Regression test (fails on `6f47719`, passes on `434ceb1`) |
|---|---|---|
| H1 strict KMS rejected `msm-kms` | `tools/kms-test/berlna-kms-test.c`: strict mode requires exactly `msm-kms` (`STRICT_DRIVER`), logs `KMS-SKIP` per refused card; DSI and 1080×2460 checks kept; GPU stays isolated (node disabled, separate driver) | `tests/kms-stub.c` (LD_PRELOAD KMS-ioctl model) + `tests/test-kms-strict.py` in `tests/check-kms-test.sh`: strict `msm-kms` passes 300 flips with SETCRTC on the unchanged mode; `msm`, `bochs-drm`, near-miss names, a non-DSI connector and a 2400-line mode are refused. Old binary: `KMS-FAIL 2 no msm KMS card` |
| H2 probe failure dropped VDDI | `kernel/phase6d/panel-motorola-berlna-tianma.c`: enabled rails are parked, never disabled, on probe failure and remove; the next probe of the same device adopts them | `tests/phase6d-panel.c` (the real driver source against a regulator/GPIO/DSI shim that counts like P `core.c`) in `tests/check-phase6d.sh`: GPIO direction failure, 5× `-EPROBE_DEFER`, `-EINVAL` attach, unbind/rebind, cold refusal, owned bias. Old driver: `l12c on=0 use=0 off=1` after the GPIO failure |
| M1 watchdog and success | Watchdog handler writes only `/dev/kmsg`, then `_exit(9)`; markers reach kmsg before stdout; fewer than `--frames` flips is failure 7. Runbook §3 step 4: `--frames 300`, ~2.1 s at 144 Hz, 20 s ceiling, independent 45 s operator abort | `test-kms-strict.py`: 20 Hz flips → code 7 with no `KMS-FLIP-OK`; stalled flips → code 7; stdout on a full, undrained pipe → exit 9 at ~16 s. Old binary: rc 0 after 40 of 300 flips; still blocked at 25 s |
| M2 display shutdown reachable | Packet §3 H2/H4 corrected (exit FB release before lastclose, possible CRTC disable, unprepare, DSI link/PHY power-down, restart via `msm_kms_shutdown`). Runbook §3 step 6 confirms restoration separately from `KMS-DONE` | Documentation; source lines re-read at P |
| L1 clean-checkout runner | `dirty_suffix()` in `scripts/lib.sh`, used by `check-phase8.sh`, `check-phase6e1.sh`, `check-phase6f.sh` | `tests/check-runner-suffix.sh` (also proves the old form fails under `set -e` and lints for it). The full rebuild below ran from a clean tree: run name has no `-dirty` |
| L2 `/dev/console` | Packet §1 initramfs row lists the c 5 1 node | Documentation |
| Packaging digest gate | `validate` enforces `derived` pins; `package` needs `scripts/host/review-record.py`: one exact `sha256 KEY HEX` line per input, cmdline and derived output, plus an OpenSSH signature (`-n denial-berlna-p8-1-review`) by a signer in an owner-held allowed-signers file outside the repository | `tests/test-review-record.py`: 13 refusals (tamper, unsigned, wrong key or identity, missing or changed derived digest, digest only in free text, unexpected or repeated key, not approved, two reviewers, writable or in-repo signers file). `validate` refused a wrong derived pin; `package` refused an unsigned record and wrote nothing |
| Thermal | Runbook §1/§3/§4 and §5 here: the PM7325 alarm reads 37000 m°C below a stage; it limits nothing; any other value is an abort | Documentation; source re-read at P |

**Rebuild** (private run `20261216T003124Z-434ceb1962b2`, clean tree, rc 0):
config delta still the recorded 18 options, storage gate, schema and mutation
checks passed; 5H manifest and image checks passed before and after.

```text
Image          ec3baca0034a32b6a00b11a79b021ace0b6399c74ac95bbe78088fdc848d78fa
Image masked   56f712ec4fede932118653d53e52b44fcd64a0bb579a4589f4c2357dc1b9d50b
display DTB    7be63204584285b4cf2c8b610d964ca1b9b5439a49b7fa4240d3ad1c3d7c0a42  (unchanged)
second DTB     7afb680be33531f7073ac45005214453cdf1b67f9d061736f8ae0e285a92f938  (unchanged)
initramfs      e11d6972173ae4f8ed128f22c0ee0c64d3bc18ad42f2fd13f77642ea8ae82daf  (built twice, identical)
cmdline        2e578f2cbb356eb859e967da96137636408d7bcbfd5276bd8606ab53af217f10  (unchanged)
payload DTB    1b3c4e97b133c0e720e08a04f56dc87504978823c90876f8ee31791a625ecbf3  (unchanged)
kernel.gz      10a671c7acc200e547a7effbf1a6187a8020c74855fbb8003773787004c47f4a
payload FIT    aa6fd12e2186337a9a2edccc913f076ad104ac137bfdef4ec4bb45cfd7ac81d0
```

Only one rebuild was run here. The independent rebuild comparison by masked
digest is left to the reviewer. The initramfs differs from the reviewed one
only in `/usr/bin/berlna-kms-test`: its static checks passed. The emulated
RAM-root runs were not repeated because `rootfs-step`, `fetch-rootfs` and
`/init` are unchanged.

**Asked of the re-reviewer:** the six corrections and the gate above; that
the panel-driver parking cannot strand an owned-bias panel (berlna's DT has
no avdd/avee, so P8-1 never takes that path; a failed partial owned-bias
enable in `tianma_power_on(cold=false)` still rolls back its own VDDI enable,
an **Open** edge outside P8-1); and the rebuild by masked digest.
Unchanged and still open: recovery readiness NO-GO, owner recovery and thermal
decisions, fresh Android baseline, exact-operation approval. No review record,
no package, no device operation.

## 8. Second targeted re-review (corrections at `f9d3021`)

The [targeted re-review](phase-8-p8-1-independent-rereview.md) of `834f9a2`
closed H1, H2 (for P8-1), M2, L1 and L2, and returned NO-GO on three software
issues. Each correction has a regression test that fails on `196e1b8` and
passes on `f9d3021`. **Verified locally**, host only.

| Finding | Correction | Regression test |
|---|---|---|
| High: signature and parsed contents could be different bytes; conflicting decisions passed | `scripts/host/review-record.py`: the record is read once into one byte string. That buffer is parsed and the same bytes go to `ssh-keygen -Y verify` on stdin; the file is never reopened. Any line starting `independent-review` (case and spacing ignored) is a decision line. Exactly one is allowed, and it must be exactly `independent-review: approved` | `tests/test-review-record.py`, 5 new refusals (18 total): one signed record that approves and rejects; the same with altered spacing and case; a single non-approval decision; Codex's `Path.read_text` mock (approved text, signed rejection on disk); the file replaced by a signed rejection between parse and verify, with the gate loaded in-process. The old gate returned PASS on the conflict, the mock and the swap cases |
| Medium: M1 accepted a late final flip | `tools/kms-test/berlna-kms-test.c`: the completion time of each flip is checked against the deadline before it is counted. A required flip that completes late, the last one included, is `KMS-FAIL 7 incomplete: N of M flips within S s; flip N+1 completed … late`. No `KMS-FLIP-OK` or `KMS-DONE` is printed. Extra touch-session flips past `--frames` are dropped. The 1 s flip timeout, the watchdog (`--seconds` + 15 s, exit 9) and the runbook's independent 45 s operator abort are unchanged | `tests/test-kms-strict.py` with `KSTUB_FLIP_US_AT` added to `tests/kms-stub.c`: Codex's profile at the real 20 s / 300 settings (298 × 63.5 ms, then 0.6 s and 0.9 s): code 7 after 20.5 s with no success marker. 2 × 650 ms in 1 s: code 7. On-time control (final flip 0.7 s, inside 2 s): rc 0. The old binary printed `KMS-FLIP-OK frames=300` and `KMS-DONE` with rc 0 on Codex's profile |
| Runner: EXIT trap `kill ""` returned 1 | `stop_pid` in `scripts/lib.sh` does nothing for an empty, unset or non-numeric PID and ignores a process that has already exited. It is used by `tests/check-kms-test.sh` and also by `tests/check-phase8-initramfs.sh`, which had the same defect unquoted (rc 2, cleanup skipped) | `tests/check-runner-trap.sh`: empty, unset, exited, exited-then-cleared, live and nonexistent PIDs each give rc 0 and remove the work directory. It also shows that the old form still fails under `set -euo pipefail`, and lints for `trap '…kill …'`. `check-kms-test.sh` now returns 0 end to end |

**Kernel reused, not rebuilt.** `git diff 434ceb1 f9d3021 -- kernel device
initramfs` touches only `kernel/phase8/p8-1.inputs`, which is not a build
input. The Image, both DTBs and the resolved config come from private run
`20261216T003124Z-434ceb1962b2`. Its `SHA256SUMS` re-verified, and the
re-review's independent rebuild matched it by masked digest.
`PHASE8_SKIP_BUILD=1 tests/check-phase8.sh` at `f9d3021`
(run `20261216T005533Z-f9d30219bf38`, clean, rc 0) passed. It covered schema,
mutation, config-delta and storage checks, and the 5H baseline before and
after. Both DTBs are byte-identical to the pins.

**Initramfs** `display-r3`, built at clean `f9d3021`, twice, identical. Its
newc headers and contents match `display-r2` in all 397 entries except
`usr/bin/berlna-kms-test` (mode, owner, mtime and size equal; contents
`c44126be…` → `9f6516fa…`). `dev/console` is still c 5 1, mode 0600.
`check-phase8-initramfs.sh` passed with static file-set checks and
timeout/corrupt/switch emulation, rc 0.

```text
Image          ec3baca0034a32b6a00b11a79b021ace0b6399c74ac95bbe78088fdc848d78fa  (unchanged, reused)
Image masked   56f712ec4fede932118653d53e52b44fcd64a0bb579a4589f4c2357dc1b9d50b  (unchanged)
display DTB    7be63204584285b4cf2c8b610d964ca1b9b5439a49b7fa4240d3ad1c3d7c0a42  (unchanged)
second DTB     7afb680be33531f7073ac45005214453cdf1b67f9d061736f8ae0e285a92f938  (unchanged)
initramfs      490e072cda3184b7f05eb4a5b55d822be09e3269a2379bcdb749b41a7b081546  (new: KMS test only)
cmdline        2e578f2cbb356eb859e967da96137636408d7bcbfd5276bd8606ab53af217f10  (unchanged)
payload DTB    1b3c4e97b133c0e720e08a04f56dc87504978823c90876f8ee31791a625ecbf3  (unchanged)
kernel.gz      10a671c7acc200e547a7effbf1a6187a8020c74855fbb8003773787004c47f4a  (unchanged)
payload FIT    6ce6ee8e26ed4380b0ca9bfdd0722c0d2283cd1f540812cfc7ac152c4fe3c60d  (new: ramdisk)
```

`scripts/host/phase8-package.sh validate 20261216T003124Z-434ceb1962b2`
passed the seven input pins, cmdline, payload DTB, FIT hashes, placement
contract (ABL load address GUARDED at runtime, as before) and all three
derived pins. Before `payload.itb` was repinned, it refused the old FIT pin.
It wrote nothing. `package` was not run.

**Minimal re-review asked:**

1. Read `git diff 196e1b8 f9d3021`: the three fixes and their tests.
2. Run `python3 -IB tests/test-review-record.py "$PWD"`,
   `tests/check-runner-trap.sh` and `tests/check-kms-test.sh` (outside a
   LeakSanitizer-restricted sandbox).
3. Rebuild the initramfs with `scripts/host/phase8-initramfs.sh DIR`. Compare
   it with `490e072c…`, and with `display-r2` by newc entry.
4. Run `phase8-package.sh validate 20261216T003124Z-434ceb1962b2` against
   the pins in this commit.

No kernel rebuild is needed unless the reviewer doubts the input diff above.
Unchanged and still open: recovery readiness NO-GO, owner recovery and thermal
decisions, fresh Android baseline, owned-bias parking outside clearance
(**Assumption**: one persistent panel device), exact-operation approval. No
review record, no package, no device operation.

## 9. Thermal layer, option T1 (`cebdcaf`), as variant P8-1T

Implements §5 option T1 additively. The display-only P8-1 is unchanged:
its DTB, config delta and `p8-1.inputs` are byte-identical, so §8 can be
reviewed independently of this section. **Verified locally**, host only.
Not independently reviewed.

**What it adds**
- `kernel/phase8/berlna-thermal.dtsi`: four PMK8350 ADC7 channels with the
  stock berlna channel numbers, 100 kΩ pull-up, ratiometric calibration,
  200 µs settle and 1/1 pre-scaling: `xo` 0x044, `quiet` 0x144,
  `sdm-skin` 0x146 and `chg-skin` 0x34b. Each is cross-checked against the
  private effective stock DT by label. The ADC-TM5 gen2 (`adc-tm@3400`,
  disabled upstream) monitors the four channels. There are four thermal
  zones, polled every 1 s in addition to the ADC-TM threshold IRQ:
  - passive 45000: step_wise lowers the limit of cooling devices `cpu0`,
    `cpu4` and `cpu7`, the policy CPUs of the three cpufreq domains that 5H
    showed on the phone (5H report, `qcom-cpufreq-hw` policies 0–3, 4–6
    and 7);
  - critical 60000: hardware protection power-off.
- `kernel/phase8/thermal.config`: `QCOM_VADC_COMMON`, `QCOM_SPMI_ADC5` and
  `QCOM_SPMI_ADC_TM5` change from m to y. `THERMAL_EMERGENCY_POWEROFF_DELAY_MS`
  goes from 0 to 5000. **Why the delay:** a critical trip runs
  `orderly_poweroff()`, which runs `/sbin/poweroff`. In the stage-1
  initramfs that is BusyBox, which only sends SIGUSR2 to PID 1. The init
  script has no trap, so PID 1 ignores the signal and BusyBox exits 0. With
  0 ms, nothing would power off. With 5000 ms, `kernel_power_off()` runs
  5 s later, and `emergency_restart()` runs if that fails. P
  `thermal_core.c:314–331`, `reboot.c:972–1062`. **Verified** by source.
- No TSENS, QFPROM, GPU, UFS, USB, storage, regulator or cpufreq option
  changes. The eFuse gate is not crossed.

**Unit (Verified, source).** For these channels the ADC7 reports the
`adcmap7_100k` value. That table steps 1024 per °C (100 kΩ maps to 25600),
and it is identical in the stock Lineage kernel. Linux values are therefore
°C × 1024, the same as Android's. The trips fire at 43.9 °C and 58.6 °C,
slightly early. A shorted thermistor reads 130048, which trips critical and
powers off: a safe failure. An open thermistor reads −40960 and would hide
heat. The runbook's pre-start gate (all four zones between 10240 and
40960) catches that before the test.

**Tests**
- `tests/check-phase8-thermal.sh` (rc 0, no build):
  - the display DTB still equals the P8-1 pin;
  - `scripts/host/phase8-thermal.py` on both pairs (display, display-touch):
    exact node and property delta, stock cross-check, trip limits, cooling
    maps, TSENS, eFuse, GPU and UFS untouched. 22 unsafe mutations are
    rejected, each for its intended reason;
  - schema adds no diagnostic;
  - `tests/phase8-thermal-scale.c` runs the pinned `qcom-vadc-common.c` on
    the host under ASan/UBSan: monotonic over every code, 25600 at half
    scale, and ADC-TM5 gen2 threshold codes for 25000, 45000 and 60000
    that read back within 7 units;
  - source assertions for the critical path, the init's missing trap, the
    cpufreq cooling node and both compatibles.
- `PHASE8_THERMAL=1 tests/check-phase8.sh` at clean `cebdcaf`, run
  `20261216T012049Z-cebdcaff34a3-thermal`, rc 0. All 5H/6D/6E checks pass,
  plus the thermal DT checks. The config delta is 22 lines, equal to
  `config-delta-thermal.expected` (the 18 P8-1 lines plus 4). The storage
  gate passes. `adc5_driver` and `adc_tm5_driver` are built in. There is no
  QFPROM, TSENS, UFS or KUnit. The 5H baseline is unchanged before and after.
- `P8_INPUTS=kernel/phase8/p8-1t.inputs phase8-package.sh validate RUN`:
  rc 0 twice, with identical derived digests. Nothing was written. P8-1's
  own `validate` also still passes.

```text
Image          9171a9396882a0572b66c0f2a55399e9ea46749468a84e471d24222adfbdea16
Image masked   560e2e2fbc686e2dbec92264ad466fa73681fc3f580ca734f2f274fac459b3e1
thermal DTB    55791c77ef4c3d3113ae241d059e5247c3583047eb35bc7aaa9074269c2677e9  (display + thermal)
touch+thermal  33df5bd59090e3e94fa04bc0e78a4fd84c70fce38f3cce520ed98b4e12eb0929  (P8-2/P8-3; not pinned)
initramfs      490e072cda3184b7f05eb4a5b55d822be09e3269a2379bcdb749b41a7b081546  (= P8-1)
cmdline        2e578f2cbb356eb859e967da96137636408d7bcbfd5276bd8606ab53af217f10  (= P8-1)
payload DTB    8a69393a139121a552d99504ff6beaf5ca0522679a5861acbb75d21662ae6a78
kernel.gz      ea12179117ab81507c068ec88188eea0a360cd4af57ac86a36ecc07293161120
payload FIT    99532af2e461386022af97a2cf9378b7c2a029b1697c56c43f285c5f8445572b
```

**Hardware effects a reviewer should weigh**
- The ADC-TM5 gen2 probe programs the PMK8350 ADC-TM channel, threshold and
  enable registers over SPMI. This is the same peripheral that Android's
  driver programs. **Assumption:** Android reprograms it after the return,
  as it does after any boot.
- With a wrong channel the critical trip could fire early. The result is a
  power-off, which is on the safe side. The channel numbers match stock.
- The session guard in the RAM root (P8-3) still stops at 70000 on any zone.
  The kernel acts first at 45000 and 60000. Lowering the guard means a
  rebuilt root, which belongs to P8-3.
- **Inaccessible** until a trial: the ADC probe on this unit, real
  readings, ADC-TM interrupts, and PSCI power-off from Linux.

**Packaging.** Superseded by §11: `P8_VARIANT=p8-1t` selects
`p8-1t.inputs` in `package` (under review).
The current review record must use the revised §10 pins. No record, package
or device operation exists.

**Review asked (if P8-1T is chosen):** read `git diff c039542 cebdcaf`.
Run `tests/check-phase8-thermal.sh`. Rebuild with `PHASE8_THERMAL=1
tests/check-phase8.sh` and compare the masked Image digest and both thermal
DTBs. Run `validate` with `P8_INPUTS=kernel/phase8/p8-1t.inputs`.

## 10. Sixth-boot finding: DSI refgen built in (`60a2584`), P8-1T only

The sixth physical boot ran the exact P8-1 image to `SHELL-READY` with no
KMS takeover. On the host: the SC7280 DSI controller requires `refgen`
(`dsi_cfg.c:219–226`, `dsi_host.c:2166`). The DT supplies it from
`regulator@88e7000`. Its driver was `=m`, and the RAM-only initramfs loads no
modules, so `msm_dsi` could never probe and MSM never bound. Full evidence:
[sixth-boot report](phase-8-sixth-boot.md). **Not independently reviewed.**

**Change (`git diff a6710d8 60a2584`, code only)**
- `kernel/phase8/refgen.config`: `CONFIG_REGULATOR_QCOM_REFGEN=y`, applied only
  with `PHASE8_THERMAL=1`.
- `tests/check-phase8.sh`: the delta gate's regulator ban exempts exactly
  `CONFIG_REGULATOR_QCOM_REFGEN m -> y`, in the thermal variant only. This
  corrects §9's "no regulator option" for P8-1T. `qcom_refgen_driver` is
  required in P8-1T and forbidden in P8-1. The supplier gate runs on every
  DTB.
- `scripts/host/phase8-supplier-gate.py`: every provider of an enabled display
  node must have a `=y` driver. P8-1 must reproduce exactly the refgen
  defect.
- `config-delta-thermal.expected` adds that one line. P8-1T pins are repinned
  (Image and derived digests only; report §5).

### 10. Refgen lifecycle correction

**Re-reviewed: [PASS](phase-8-p8-1t-refgen-rereview.md) at cbdc312 (host only).** The [NO-GO](phase-8-p8-1t-independent-review.md)
applies to the unconstrained DTB. Earlier hashes in §9 and the sixth-boot
report are historical. Use `kernel/phase8/p8-1t.inputs` for this revision.

**Verified reference behavior.** Decompiling the private effective berlna
DTB shows the DSI controller at 0xae94000 uses the same refgen phandle as
the enabled proxy consumer at 0x88e7000. In [Lineage lineage-24.0](https://github.com/LineageOS/android_kernel_motorola_sm7325/tree/78ec2cb07da62f0828ee33b28d98ed8a7d40d43c/drivers/regulator),
`refgen.c:93–123,208–220` and `proxy-consumer.c:133,191,359–394` show a
temporary enable vote released at sync_state or legacy late init. This
is downstream reference evidence. The stock runtime release time is unknown.

**Verified pinned implementation.** [Perpetua perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/drivers)
uses the same enable bit (offset 0x80, bit 0). DSI obtains refgen with
vdda, enables both and releases them on error or power-off
(`gpu/drm/msm/dsi/dsi_cfg.c:219–226`, `dsi_host.c:2166,2795,2845,2870`).
An absent always-on flag grants status changes (`regulator/of_regulator.c:131–134`).
Boot-on alone allows later disable. For this RAM diagnostic, keep one
reference for the entire boot, including any interval without a DSI vote.

- The only compiled DT change is `regulator-always-on` on refgen in both
  thermal compositions. Registration requests enable and increments use_count
  (`regulator/core.c:1665–1697`). DSI release leaves that reference intact,
  and delayed cleanup skips always-on regulators (3271–3275,6816–6819).
- The SM8250 fallback uses `regulator_enable_regmap` and masked update
  (`regulator/qcom-refgen-regulator.c:148–161`, `regulator/helpers.c`,
  `base/regmap/regmap.c:3278`). An already enabled rail stays on without
  a toggle. An off rail is explicitly enabled. No global cleanup override.
- **Assumption** is that the inherited display needs continuous refgen.
  The hold can cost power after DSI stops. **Inaccessible** on host are
  actual rail state, MSM binding, panel continuity and power cost. The
  takeover risks in §3 remain.

**Re-review requested.** Compare both rebuilt DTBs with the 60a2584 run,
check the regulator paths above and run the targeted thermal and variant
tests. The kernel Image and config are reused byte-for-byte.

## 11. Packaging P8-1T (`P8_VARIANT`), the last host prerequisite

**Not independently reviewed.** This is the "reviewed change that points
`package` at `p8-1t.inputs`" that §9 asks for.

**Change (`scripts/host/phase8-package.sh`)**
- `P8_VARIANT` accepts only `p8-1` (the default, unchanged behaviour) or
  `p8-1t`, and selects `kernel/phase8/$P8_VARIANT.inputs` for both modes.
  Any other value is refused.
- `P8_INPUTS` stays validate-only and cannot be combined with `P8_VARIANT`.
- Package directory and image:
  `$OUT_DIR/UNSAFE-chainload-phase8-$P8_VARIANT/chainload-phase8-$P8_VARIANT-UNSAFE.img`.
  P8-1T never overwrites the sixth-boot P8-1 package. An existing
  directory or `.partial` is refused.
- The review record is verified exactly as before. It must name every
  P8-1T digest, so a P8-1 record cannot authorize P8-1T.

**Test:** `tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2
20261216T023300Z-60a2584eac9d-refgen`, rc 0.
- The default and `p8-1` validate against `p8-1.inputs`, and `p8-1t` against
  `p8-1t.inputs`.
- Refused: an unknown variant, `P8_INPUTS` in package mode, `P8_INPUTS`
  combined with `P8_VARIANT`, P8-1T pins on the P8-1 run, and a validly
  signed P8-1 record (throwaway key) offered for P8-1T.
- Nothing is written, and the P8-1 package's files are byte-identical before
  and after.
- No image was produced and no owner key was used.

**Draft record** (outside the repository, unsigned, decision `pending`):
`$OUT_DIR/p8-1t-refgen-review-DRAFT` carries the eleven P8-1T digests: the inputs as in
`p8-1t.inputs`, cmdline `2e578f2c…` and the derived digests in the same pin file.

**Review asked:**
- Read `git diff bf3d85b HEAD -- scripts/host/phase8-package.sh tests/check-phase8-package-variant.sh`.
- Run the test above.
- Check the draft's digests against the revised run and validation output (§10).

Then follow [the seventh-boot procedure](../docs/phase-8-p8-1t-seventh-boot.md).

## 12. P8-1T revision 2 (after the seventh boot)

[Candidate report](phase-8-p8-1t-r2-candidate.md). The kernel has the ADC7
conversion-timeout fix (patched equals stock Lineage in six host cases).
Initramfs r4 adds the boot watch and the `/sbin/poweroff` recorder. DTB,
cmdline, U-Boot and every trip limit are unchanged. `kernel/phase8/p8-1t.inputs`
is repinned. Independent review is open; the author is Claude Code.
