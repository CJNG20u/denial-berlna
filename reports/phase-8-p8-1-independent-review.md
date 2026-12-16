# P8-1 independent review · berlna XT2141-2

**NO-GO for packaging and trial.** Codex reviewed `6f47719fc93aab237c29d1495f3171fd03cf8bbd`
against [Perpetua, perpetua/v7.3](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
(P). H1 prevents the test from reaching scanout. H2 violates the inherited
power policy even before the shell starts. No approval record issued.
Host only, no boot image or device operation.

## Findings · Verified by source at the revisions above

**Critical** — None identified.

**High · H1 · Wrong DRM driver name.** `kernel/phase8/p8-1.cmdline:1`
selects separate KMS. P `drivers/gpu/drm/msm/msm_drv.c:69–72,914–927,1087–1099`
selects `msm_kms_driver`, named `msm-kms`. P `drm_ioctl.c:549–550` returns
that name. `tools/kms-test/berlna-kms-test.c:282–286,371–378` rejects it
and exits 2. A host ioctl stub reporting one CRTC reproduced rejection of
`msm-kms` and acceptance of `msm`. The bochs success case uses `--any`.
Require the selected KMS name in strict mode, retain DSI and geometry checks,
add a positive strict regression in `tests/check-kms-test.sh:60–64` and
correct `docs/phase-8-first-graphical-boot.md:57,65`. Keep the GPU isolated.

**High · H2 · Probe error can drop panel I/O power under live bias.**
`kernel/phase6d/panel-motorola-berlna-tianma.c:254–268,291–305` takes
VDDI for a lit panel, then disables it on GPIO direction or DSI attach
failure. Unlike remove, this can release the sole L12C vote while inherited
bias stays on (`berlna-display.dtsi`, ldo12 and panel node, P
`drivers/regulator/core.c:3270–3282`, `qcom-rpmh-regulator.c:329–332`).
Preserve VDDI on both failures and verify fault and reprobe paths without
accumulating votes. **Inaccessible** — actual rail response and panel impact.

**Medium · M1 · Watchdog and success criteria.** In the KMS source,
lines 84–90 write to potentially blocked ACM stdout before exiting. With
stdout connected to a full pipe, SIGALRM left the host binary blocked until
the reader drained it, then it exited 9. Make timeout exit independent of
logging. Lines 453–458,495–508 report success even on an incomplete run.
Require 300 completed flips for P8-1. At 144 flips/s the pattern lasts about
2.1 seconds. Twenty seconds is a ceiling. Update runbook lines 54–68,95–101
with an independent elapsed-time abort for lost ACM or a stalled test.
A signal cannot bound an uninterruptible ioctl or kernel cleanup.

**Medium · M2 · Display shutdown is reachable.** Correct
`reports/phase-8-review-packet.md` §3 H2/H4. The test submits SETCRTC
with the current mode (lines 437–441). Exit releases the active FB before
last-close restoration (P `drm_file.c:253,438–441`, `drm_framebuffer.c:790–823,1043–1098`).
Removal can retry with CRTC disable on EINVAL. Normal kernel restart also
reaches DPU shutdown (P `disp/dpu1/dpu_kms.c:1604`, `msm_kms.c:420–433`).
Account for unprepare and link power-down. Confirm restoration separately
from KMS-DONE, which precedes close. A running CRTC alone cannot distinguish
retained ABL state from a successful restart.

**Low · L1 · Clean checkout cannot run the required rebuild.**
`tests/check-phase8.sh:31–34` exits 1 under `scripts/lib.sh:4` when the
suffix substitution returns false. Make the empty suffix successful and
test on a clean checkout. **L2** — Packet §1 omits the added
`/dev/console` character node (5,1) from `tools/rootfs-transfer/mkcpio.py:35`.
Include it in the archive inventory.

## Hardware and recovery boundary

- **Verified** — The 6D patch defers reset for SC7280 with a memory region.
  The 36 MiB no-map reservation at `0xe1000000` covers the 35 MiB splash
  plus DFPS. MDSS has the matching identity range. P `arm-smmu-qcom.c:50,589`
  selects identity. The direct region is mapped before the unmanaged domain
  switches streams (`msm_iommu.c:744–774`, `arm-smmu.c:1199–1218,1261–1269`).
  DPU checks CTL and DSI activity, then DSI checks video, VTOTAL and both
  clocks (`dpu_kms.c:1078`, `dsi_host.c:2309`, `dsi_manager.c:141`).
  **Inaccessible** — uninterrupted fetch, actual ABL DSC state and refresh.
  These are appropriate trial questions once blockers and owner gates close.
- **Verified** — GPIO44 is a proxy for a lit panel. Retained stream skips
  initialization. Restart uses high/low/high, 46 ON packets and PPS with
  inherited bias. One 1080×2460 mode, 144 Hz, four lanes, DSC 1.1 at 8 bpp,
  two 540×20 slices. `tests/check-phase6c.sh` passed seven tests and the
  128-byte reference PPS. The 6D PHY harness found six of 14 timing bytes
  differ. `phase6e.py phy` passed 12 modeled minima for both sets, computed
  T_LPX margin 3.1 ns versus stock 29.6 ns. **Assumption** — electrical margin.
- **Verified** — L10C is fixed at 880 mV and shared with USB HS by
  reference. L6B's other listed Linux consumers are disabled. Storage
  gate passed without exceptions. **Inaccessible** — firmware votes, ACM
  continuity during faults and fbdev restoration. No general rail clearance.
- **Verified** — No TSENS or built-in ADC5. PM7325 alarm readings can stay
  at the default 37000 m°C below a stage transition (P
  `drivers/thermal/qcom/qcom-spmi-temp-alarm.c:121,251–299,746`).
  Clarify runbook lines 21–26,54–55. The test alarm does not limit total
  display-on time. **Assumption** — firmware protection. Thermal acceptance,
  independent timing and immediate heat abort remain necessary.
- **Verified** — [Recovery readiness](../docs/recovery-readiness.md) remains
  NO-GO. The documented ACM restart and independent Power fallback do not
  require panel output. Panic delay cannot resolve every hang. The fifth
  normal Android return is owner-reported, without slot or vbmeta evidence.
  **Inaccessible** — exact stock 17-8-2 boot and super, omitted unique data
  and trusted recovery after transport loss. Official 17-12 raises rollback
  34 to 37. Keep recovery readiness, owner decisions, fresh baseline,
  exact-operation approval and post-return checks open.

## Validation · Verified

`scripts/host/phase8-package.sh validate 20261215T192242Z-942a2c651716-dirty`
passed all seven [pinned input hashes](../kernel/phase8/p8-1.inputs),
extraction, FIT contents, bootargs-only DT delta and carveouts. ABL placement
remains runtime **GUARDED**. GPU, UFS, eFuse and SPI13 disabled. The package
branch checks an external text attestation and input hashes. It does not
authenticate the signer or enforce derived digest equality. Recompare those
outputs independently. The no-firmware initramfs rebuild matched. Archive
comparison found one init hook at line 194. `rootfs-step:20` returns with
the pinned arguments. Neither root transfer nor USB networking is requested.

`tests/check-phase8.sh` first stopped at L1. For the full run a process-local
Git wrapper added one status line only to mark the evidence dirty.
Real scoped status was empty. Build sources and tests were unchanged.
Private run `20261216T001127Z-6f47719fc93a-dirty` used Clang/LLD 23.1.3.
Both DTBs, generated command hash and resolved config matched the pinned
run. The 18-option delta, schema checks and mutation checks passed.

The ARM64 build passed with the known dpu_crtc.c:768 warning. Both 5H
manifest and image checks passed before and after. `cmp -l` found 60 changed
bytes in three runs. `scripts/host/image-buildid-digest.py` confirmed only
the three GNU build-ID descriptors differed.

SHA-256 values for this review only. Corrections require new pins,
validation and independent review.

```text
Image pinned   07dc3d20ca5f272af91838764f3f89e7b728b0a787955113f3ffb9489951433a
Image rebuilt  49ee690cac07389b119f53bb4909023688b5ea528cc018a4b854cd2be01e35f6
Image masked   cc16cca22800e39b502f8c44afb4e4b49ee5ae8246e53b1665d6f92d624aa17f
display DTB    7be63204584285b4cf2c8b610d964ca1b9b5439a49b7fa4240d3ad1c3d7c0a42
second DTB     7afb680be33531f7073ac45005214453cdf1b67f9d061736f8ae0e285a92f938
initramfs      2480f7b7f7526a9cb4bfc2c450937c215ee9698681c571738ba3104e86cb9d66
cmdline        2e578f2cbb356eb859e967da96137636408d7bcbfd5276bd8606ab53af217f10
payload DTB    1b3c4e97b133c0e720e08a04f56dc87504978823c90876f8ee31791a625ecbf3
kernel.gz      86b2751ccdf081aa36e86d055e7fb284ed2ddbd55191f0342f0956aed4c68d83
payload FIT    59625e610257c08d5e45b7536e3ef8d82eb1bf55e94bf001f266f4cb68a8614a
```
