# Phase 6D and 6E technical and safety audit

**Subject.** Phase 6D (MSM DRM/KMS boot-display candidate, Tianma panel driver, MDSS late-reset patch) and
Phase 6E (Novatek NT36675 SPI touch candidate) at `f02adbd9a7337acb97d6720ca99e3d10c2795eda`.

**Pinned references.**

- Perpetua `perpetua/v7.3` @ `0c4e7e76fc3d` (P).
- LineageOS kernel `lineage-24.0` @ `78ec2cb07da6` (L), whose berlna touch driver is `nova_0flash_mmi`.
- The private effective stock DT (S), as reference data only.

Line numbers below refer to P, or to P with the 6E patch applied (shown as "candidate").

**Independence (process finding).** The same agent that wrote 6D and 6E wrote this audit. Under
AGENTS.md no AI may approve its own work. This report is therefore a structured **self-audit**: it
re-derives conclusions from source and reruns the tests, but it **does not satisfy the independent-review
condition** that earlier reports set for 6F or for any hardware step. A human or a separate reviewer must
still review 6D and 6E.

**Constraints honoured.** The audit involved no phone interaction, no firmware loading, no physical boot,
no flashing, no storage enablement and no 5H rebuild. The implementation was not modified: this report is
the only file committed.

## Method

| Area | What was done |
|---|---|
| Source | Read the 6D panel driver, MDSS patch, display DTSI and config, and the 6E patched driver, DTSI and config. Followed every path into pinned P: `msm_kms.c`, `msm_mdss.c`, `dpu_kms.c`, `dsi_host.c`, `msm_iommu.c`, `drm_panel.c`, `iommu.c`, `arm-smmu.c`, `arm-smmu-qcom.c` and `regulator/core.c`. Followed the matching paths into L. |
| Stock data | Compared touch properties (`def-max-resolution`, IRQ flags, reset GPIO), the USB HS PHY supply map in the 5H DT and the 5H boot command line. |
| Tests | Reran both phase suites on the host (results below). |
| Gap analysis | For each finding, recorded whether any existing test executes the code involved. |

### Host test results (rerun for this audit)

| Suite | Result |
|---|---|
| `tests/check-phase6e.sh` | rc 0, 23 PASS lines. 5H manifest and image hash checked before and after. Patch round-trip. Provenance. 17 + 23 DT mutations. 8 binding negatives. Decoder equal to L over 200,000 frames and 656,636 contacts. Replay. Malformed frames. 507 recoveries equal to L. Reset-state timeouts. Parser bounds (7,302 parsed, 12,698 refused, no overread). 3 private images map identically. Unpatched P parser overread reproduced. ARM64 module links with no rail, PMIC or display imports. |
| `tests/check-phase6d.sh` | rc 0, 19 PASS lines. 17 DT mutations. 8 binding negatives. PHY RESULT "6 of 14 bytes differ" (informational). Unpatched reset rejected. 9 simulated handoff groups (simulation only). DRM_MSM, panel and MDSS patch build for ARM64. 5H manifest unchanged. |

**What the tests cannot show.**

- No MSM, panel or touch code path ran as kernel code.
- 6D runtime behaviour is a userspace model (`kms-sim`).
- 6E tests execute functions extracted from the driver: the report decoder, checksum, recovery, reset-state
  polling and firmware parser.
- **Probe, remove, the panel-follower callbacks, suspend/resume, IRQ threading and devres ordering are never
  executed.** That is where the most serious defect below sits.

## Findings, severity-ranked

### High

**H1. Use-after-free of the touch driver state on every probe failure after the panel follower registers,
and on remove.** Verified by code reading. The bug is inherited from P and was left unchanged by the 6E
patch.

- **Allocation.** `ts` comes from plain `kzalloc` (candidate `nt36xxx.c:1553`).
- **Registration.** The panel follower embedded in it is registered with `devm_drm_panel_add_follower()`
  (`:1618`).
- **Failure path.** Every probe error label ends in `kfree(ts); ts = NULL` (`:1889`), and `nvt_ts_remove()`
  does the same (`:1952`).
- **The use after free.** devres runs after probe or remove returns. It then calls
  `drm_panel_remove_follower(&ts->panel_follower)` (P `drm_panel.c`). That reads `follower->panel` from
  freed memory and runs `list_del_init()` on it. If the panel is prepared, it also calls
  `panel_unpreparing()`, which writes `ts->panel_on` and flushes `ts->event_wq` through the freed
  container. On remove, that workqueue was already destroyed.
- **Expected boot path.** On berlna the panel is prepared only at MSM's first commit. If touch probes before
  then, probe waits 6 × 200 ms and returns `-EPROBE_DEFER` (`:1630`). That path frees `ts` with the follower
  still registered. Every deferred attempt therefore corrupts memory.
- **Tests.** Nothing tests this: probe and remove are compiled, never run.

Fix:

- Allocate `ts` and its buffers with `devm_kzalloc`, or remove the follower explicitly before any `kfree`.
- In remove, remove the follower before destroying `event_wq` and freeing state.
- Check the return value of `devm_drm_panel_add_follower()` (see M1).

Add a probe/remove fault-injection test: KUnit, or a userspace harness with fake devres, panel-follower and
SPI calls run under ASan.

### Medium

**M1. Touch probe depends on panel timing and can stall.** Verified by code reading; runtime unverified.

- **Ignored error.** The return value of `devm_drm_panel_add_follower()` is ignored. A panel that is not yet
  registered gives a silent no-follower state, which can only end in deferral.
- **Busy-wait in probe.** Probe sleeps up to about 1.2 s (`:1630`) waiting for `panel_on`, then defers.
  Nothing re-triggers deferred probe when the panel is later prepared. If no other driver binds afterwards,
  or the deferred-probe timeout passes, touch never binds.
- **Repeated SPI writes.** `nvt_eng_reset()` writes ENG_RST over SPI before the panel check (`:1622`), so
  every deferred attempt repeats an SPI write into the TDDI controller while ABL's stream is showing. L
  does the same write, but only once. Its effect on the display side of the TDDI is an **Assumption**
  (believed touch-MCU only).

Fix: probe registers the follower (propagating `-EPROBE_DEFER` only if the panel is not registered) and
returns. Move chip identification and firmware download into `panel_prepared`, as the i2c-hid panel
followers do.

**M2. Integration gap: the configs don't produce a bootable touch path.** Verified.

- **Modules in a module-less image.** `kernel/phase6e/touch.config` builds touch and `SPI_QCOM_GENI` as
  modules. 6D's `display.config` notes that the RAM-only diagnostic initramfs carries no modules.
- **No firmware delivery.** No mechanism delivers the pinned firmware (initramfs `/lib/firmware/novatek/…`
  or `EXTRA_FIRMWARE`). It must stay out of Git.
- **Unknown QUP SE13 state.** Whether TZ/XBL leaves QUP SE13 in GSI/SPI mode is **Inaccessible** host-side.

Fix: before any integrated diagnostic kernel:

- Build touch, SPI and GPI DMA as built-in (`=y`).
- Add a private packaging step that inserts the blob only after a SHA-256 check and fails closed.
- Keep the in-driver SHA-256 gate.

**M3. The splash IOMMU mapping and running-stream takeover rest on Perpetua-local code never exercised on
SC7280.** Verified by reading; runtime unverified.

The chain:

1. `qcom,sc7280-mdss` gets an IDENTITY default domain (`arm-smmu-qcom.c:589`).
2. The core creates direct mappings only in default domains (`iommu.c:671`, `:3186`).
3. MSM attaches its own paging domain (`msm_iommu.c:744`, `:774`). The splash survives that switch only
   because P's local `arm_smmu_map_direct_regions()` maps `IOMMU_RESV_DIRECT` regions at attach
   (`arm-smmu.c:1199`, `:1262`), with the context initialised at allocation (`:958`).
4. `msm_kms_vm_end()` caps the KMS VA space below the splash.
5. `dpu_kms_take_over()` decides "running" from CTL and INTF registers.

On the device-tree side, `iommu-addresses` reaches the MDSS only through its `memory-region`, which 6D sets.
P uses the same pattern on SM8750, Kaanapali, Eliza and SM7250 boards, but none is SC7280.

- **No reset on a successful takeover.** In the running path neither the MDSS core reset nor
  `msm_mdss_takeover()` ever runs, so all of ABL's MDSS state carries into MSM. That is intended, but
  unverified on yupik.
- **Fallback path.** A failed takeover falls back to restarting the display: removing simpledrm, resetting
  the core and doing a cold link start. That leaves the screen dark until MSM's first frame.

Recommendation: keep this as the top hardware-validation item. Any first boot must have a recovery path
that does not depend on the display.

**M4. Shared rails are safe in the current scope only.** Verified for the current DT.

- **L10C is safe.** The USB HS PHY (5H DT, `vdda-pll-supply`) and the DSI PHY both hold L10C, so
  refcounting keeps the ACM link powered when the DSI drops its reference. Without
  `regulator-allow-set-load`, `regulator_set_load()` cannot change mode.
- **Unknown RPMh state is left alone.** RPMh `is_enabled` returns `-EINVAL` until the first vote, so
  late cleanup skips untouched rails.
- **L6B is not safe in an integrated kernel.** L6B (DSI `vdda`) also feeds the UFS PHY, PCIe and the USB
  QMP PHY. Today Linux drives none of them, so a display-off cycle votes L6B off under hardware that ABL
  may have left powered. There is no data risk while storage is disabled.
- **Unknown L10C consumers.** Any L10C consumer ABL relies on that is not described in DT is **Unknown**.

Fix: any integrated kernel that enables UFS (still forbidden), PCIe or the QMP PHY must name L6B as their
supply in the same change.

### Low

**L1. Edge coordinates dropped.** Verified.

- **Stock and L.** S has `novatek,def-max-resolution = <1080 2460>`, and L accepts `x ≤ 1080`,
  `y ≤ 2460`.
- **Candidate.** It takes `touchscreen-size-x/y = 1080/2460`, so the maximum is 1079/2459, and it drops
  contacts at x = 1080 or y = 2460.
- **Tests.** The tests encode the drop as a rejection (`tests/phase6e.c` `MAX_X 1079u`, case "x 1080").
  The differential test is therefore not against stock bounds.

Fix: clamp to the maximum rather than drop. The alternative, sizing to 1081 × 2461, would misreport the
panel size.

**L2. Recovery decisions use a separate read.** Verified. They use a second 7-byte SPI read (`fw_state`),
not the checksummed frame, so a frame update between the two reads can give inconsistent decisions. L uses
the single frame. Fix: decide on `point_data[1..6]`.

**L3. Single-instance design.** Verified. The global `ts`, static `recovery_cnt` and `bTouchIsAwake` support
only one instance (from P). DT has one instance. Fix: per-device state if the driver is ever upstreamed.

**L4. Uninitialised mutex.** Verified. `pen_switch_lock` is destroyed but never initialised (from P), which
warns under `DEBUG_MUTEXES`.

**L5. Firmware refusal handling.** Verified.

- **Unloaded IC.** If the SHA-256 gate refuses the image at resume or WDT recovery, the IRQ is re-enabled
  over an unloaded controller.
- **Repeated hashing.** Every resume re-requests and re-hashes the image, about 139 KiB. That costs little,
  but it depends on the firmware cache across suspend.

Fix: keep the IRQ off after a refused download, and hash once per boot.

**L6. VDDI enable leaks on unbind.** Verified. With inherited bias, the panel driver deliberately leaks its
VDDI enable when unbound; it is documented and warns. Acceptable for a diagnostic kernel. Revisit when bias
ownership (LCDB) exists.

**L7. The PHY timing in use comes from ABL.** Verified rule; the units are an Assumption. After a takeover,
P reloads ABL's saved PHY timing on every enable within 1/256 of the boot bit rate. The 6D computed set
therefore applies only without a takeover. The thinnest stock margin is T_CLK-TRAIL at +1.9 ns, which rests
on register units inferred from the formulas.

**L8. Panel "lit" detection.** Verified logic. It rests only on GPIO 44's direction and level. A misjudgement
fails safe:

- Without bias supplies, a cold start is refused, so simpledrm keeps the screen.
- The DSI host never binds the panel.

**L9. Unconfigured and shared pins.** Verified.

- Touch IRQ GPIO 81 and reset GPIO 105 have no pinctrl and inherit ABL's settings, as on stock.
- GPIO 105 is claimed `ASIS` and never driven, matching L's `NVT_TOUCH_SUPPORT_HW_RST 0`.
- Stock also defines audio states for GPIO 105. Future audio work must not claim it.

**L10. GPU binding (affects 6F).** Verified. With the default `separate_gpu_kms=0`, enabling the Adreno and
GMU nodes makes them components of the same MSM DRM master (`msm_drv.c:1075`, `:1078`, `:1082`). A GPU or
GMU that defers or fails would block the display takeover too. It would fail safe, with simpledrm
remaining, but display bring-up would then depend on GPU firmware.

### Confirmed correct (challenged and upheld)

| Area | Claim checked | Evidence |
|---|---|---|
| MDSS late-reset patch | Limited to `sc7280-mdss` **and** `memory-region`, the same property `msm_mdss_boot_display()` keys on, so running and late reset stay consistent. | P `msm_mdss.c:405` and `:689` |
| Report checksum | Checked before gesture handling, as in L. | L `nova_0flash_mmi/nt36xxx.c`, `POINT_DATA_CHECKSUM_LEN 65` |
| Reset behaviour | ENG_RST in probe matches L. The IRQ trigger is rising edge with ONESHOT, matching S `0x2001`. | L and S |
| SRAM-only download | No erase or program path exists in the candidate. | Rechecked by the suite's grep |
| Firmware gate | SHA-256 runs before any parse. The parser bounds hold under fuzzing, and the unpatched P overread is reproduced. | Test suite |
| L10C refcounting | Two described consumers hold L10C, so ACM stays powered when the DSI drops its reference. | 5H DT |
| DSI attach | Can fail only on lane, format or DSC checks or component add. Panel probe unwinds its VDDI enable on failure. | P `dsi_host.c` |

## Recommended fix order (for a later implementation phase, not done here)

1. H1: devm or explicit follower teardown, plus a probe/remove fault-injection test under ASan.
2. M1: follower-driven initialisation, with no busy-wait and no repeated ENG_RST.
3. M2: built-in config plus private fail-closed firmware packaging.
4. L1, L2 and L5 decoder and recovery corrections, with tests rebased on stock bounds.
5. M4: document the L6B co-owners in any DT that enables their hardware.

## GO / NO-GO

| Decision | Verdict | Basis |
|---|---|---|
| Any physical boot, flash or firmware load of 6D/6E | **NO-GO** | Recovery readiness remains NO-GO. M3 is unverified on SC7280. This audit is not independent. |
| 6E touch driver in any integrated or diagnostic image | **NO-GO** | H1 (memory corruption on the expected deferral path), M1 and M2. |
| 6D display candidate as a host-only candidate | **GO (host-only)** | No defect found that blocks it as a candidate. Hardware validation is gated on M3 and recovery. |
| 6F Adreno GPU, host-only development | **Conditional GO** | Allowed only as source reading, DT drafting, config and isolated ARM64 builds in a separate tree, with no firmware loading or packaging. The GPU and GMU stay `disabled` in any display candidate DT, or the work uses `separate_gpu_kms=1` (L10). It must not modify 6D or 6E files or the 5H artifacts. Before any 6F output is considered for an image, a human or separate reviewer must review 6D and 6E. |
