# Phase 8 · Sixth physical boot (P8-1) and the refgen finding

**Owner-reported and log-verified: P8-1 booted to an interactive USB ACM
shell.** The owner ran the sixth RAM-only trial on 2026-12-16 (UTC) with the
packaged P8-1 image. The phone reached `KERNEL-OK`, `USB-CONFIGURED` and
`SHELL-READY`. The owner returned it to Android by hand after about 4 min 28 s.
**Native DRM/KMS takeover was not demonstrated.** The host evidence below
shows that MSM could not bind in this build. The cause is fixed in the P8-1T
candidate, which is **not reviewed, not packaged and not authorized**. This
work is host only, with no device operation.

## 1. What the log shows

Private transcript `sixthboot.log` (141 lines, UTC; kept outside the
repository). Logger lines are `# …`, and typed input would appear as `>>>` lines.

| Evidence | Verified meaning |
|---|---|
| `abl_fit: found "denial-berlna chainload payload v1" … 19522689 bytes` | The payload size equals `payload.itb` in `$OUT_DIR/UNSAFE-chainload-phase8-p8-1/` (SHA256SUMS `OK` for the image, ITB and DTB) |
| FIT hashes `10a671c7…` (kernel), `1b3c4e97…` (fdt), `490e072c…` (ramdisk); config `berlna phase 8 P8-1` | Equal to the `derived kernel.gz`, `derived payload.dtb` and `initrd` pins in `kernel/phase8/p8-1.inputs`. This is the exact P8-1 build, **not** P8-1T |
| `sha256+` for all three images, `Starting kernel ...` at 01:43:35.673 | U-Boot verified and booted the payload |
| Gadget `1d6b:0104` at 01:43:37.546, markers `KERNEL-OK 7.3.7-berlna-stage1 on 'Motorola Edge (2021)'`, `soc_id 475 machine SM7325`, `cpus 8 memtotal 7457116kB`, `USB-OK acm`, `DIAG-SUMMARY errors=0`, `USB-CONFIGURED`, `SHELL-READY ttyGS0` | Linux and the stage-1 init ran, and the ACM console worked |
| No line after `SHELL-READY`, then `device disappeared 01:48:06.281` | No command output and no `>>>` input reached the logger. The `dmesg` read (runbook step 3) and `berlna-kms-test` (step 4) are **not recorded**. There is no `KMS-*` marker |
| `no ttyACM within 900s` | Logger trailer after the return to Android |

From the Linux ACM gadget's appearance (01:43:37.546) to its disconnect
(01:48:06.281) is 4 min 28.7 s, which agrees with the owner's ~4 min 28 s.
From `Starting kernel` to the disconnect is 4 min 30.6 s.

**`errors=0` does not cover display drivers.** `initramfs/init` counts only
its own failed steps, which call `fail()` (mounts, the gadget). Kernel driver
probe failures are not counted (`initramfs/init:45–48,191–192`). **Verified**
by source reading.

### Owner's panel observation

The owner saw a light pink or white screen, then Linux boot messages, and no
test pattern. This is **consistent with**, though not proof of, the U-Boot
stage beacons (stage 1 is solid white, stages 3 and 4 are light and dark
gray; [runbook](../docs/first-boot-runbook.md) §4) followed by the simpledrm
text console on ABL's framebuffer, as in boot 5
([5H report](phase-5h-physical-boot.md), simpledrm `fb0`). No test pattern is
expected: the KMS test is the only thing that draws one, and it was not
recorded running. (**Assumption** for the colour tint; no photo was taken.)

## 2. The refgen supply: still applicable to P8-1, root cause found

**Verified on the host, from the exact P8-1 bytes and their build record**
(`$OUT_DIR/phase8-runs/20261216T003124Z-434ceb1962b2`, Image `ec3baca0…`, DTB `7be63204…`):

1. **DT.** The P8-1 DSI controller `dsi@ae94000` has
   `refgen-supply = <&regulator@88e7000>`. That node has the compatibles
   `qcom,sc7280-refgen-regulator` and `qcom,sm8250-refgen-regulator` and no
   `status`, so it is enabled. It comes from the upstream `kodiak.dtsi`.
2. **Driver demand.** Pinned Perpetua `0c4e7e76`
   `drivers/gpu/drm/msm/dsi/dsi_cfg.c:219–226` lists `vdda` **and `refgen`**
   for SC7280. `dsi_host.c:2166` gets both with
   `devm_regulator_bulk_get_const()` and returns its error, so the error is
   not optional.
3. **Build.** `config-phase8` has `CONFIG_REGULATOR_QCOM_REFGEN=m`. No
   `qcom_refgen_driver` is in `System.map`. The RAM-only P8-1 initramfs
   contains no `.ko` file (`zcat … | cpio -t`). The driver therefore never
   loads.
4. **Consequence.** The supplier node exists but no regulator is ever
   registered, so the regulator lookup can only return `-EPROBE_DEFER`, which
   includes the time after `deferred_probe_timeout` (`=10`) relaxes the device
   links. `msm_dsi` never probes. The MDSS component aggregate (DPU + DSI) never
   completes, so no `msm-kms` DRM device and no msm fbdev exist. simpledrm
   keeps the console, which matches the observed boot text. Had
   `berlna-kms-test` run, it would have printed `KMS-SKIP … driver=simpledrm`
   and exited with **failure 2** (no `msm-kms` card;
   `tools/kms-test/berlna-kms-test.c:65,300`).

So the `msm_dsi` missing-refgen condition **applies to P8-1 unchanged** and
fully explains why takeover was not seen. The exact kernel message was
not captured on this boot. The `devices_deferred` text is **Inaccessible**
until a trial reads it.

### Comparison with the stock berlna DT

Source: the effective stock DTB (`firmware/effective/berlna-effective.dtb`, private).

| Item | Stock (downstream SDE) | P8-1 (mainline MSM) |
|---|---|---|
| Refgen block | `refgen-regulator@88e7000`, `qcom,refgen-kona-regulator`, proxy-consumer enabled | `regulator@88e7000`, sc7280/sm8250 refgen, same `reg` |
| DSI core supplies | `vdda-1p2-supply` and `refgen-supply` (core supply entry `refgen`) | `vdda-supply` (PM7325 L6B) and `refgen-supply` |
| DSI PHY | PM8350C L10C | `vdds-supply` PM8350C L10C |
| Panel | VDDI L12C plus LCDB lab/ibb | `vddi-supply` L12C; bias inherited from ABL (6D design) |

The topology agrees: on stock the same refgen feeds the DSI controller. The
gap is only the driver being a module.

### Every other display supplier is built in

`scripts/host/phase8-supplier-gate.py` (new) walks every enabled node under
`display-subsystem@ae00000` and resolves each `*-supply`, `clocks`,
`power-domains`, `interconnects`, `phys`, `iommus`, `resets`, `*-gpios` and
`pinctrl-N` provider through its `#*-cells`. It maps each provider's
compatibles to their Kconfig symbols through the Makefiles, and requires a
`=y` driver. On the exact P8-1 DTB and config, 13 providers pass: GCC,
DISPCC, the DSI PHY, four interconnects, SMMU, TLMM, RPMh clocks, RPMh power
domains, and the PM7325 and PM8350C RPMh regulators. **Exactly one fails:**
refgen (`=m`, used by `dsi@ae94000:refgen-supply`). With only that symbol
changed to `y`, all 14 pass.

## 3. Fix: P8-1T now builds refgen in (host only)

- `kernel/phase8/refgen.config`: `CONFIG_REGULATOR_QCOM_REFGEN=y`. It is applied
  with the thermal layer only, so **P8-1T is the candidate** and P8-1 stays
  the byte-reproducible sixth-boot build.
- **Gate kept, one exact-line exemption.** The `check-phase8.sh` rule that
  rejects any `REGULATOR_` change in the delta now exempts only the line
  `CONFIG_REGULATOR_QCOM_REFGEN m -> y`, and only in the thermal variant, as
  was already done for the thermal power-off delay. Any other regulator
  change still fails.
  `config-delta-thermal.expected` gains that one line (23 lines).
- **Why this is safe to build in. Verified by source reading of the pinned
  tree:** the refgen node has no `regulator-*` constraints, so the core grants
  no `REGULATOR_CHANGE_STATUS`. Then:
  - Probe only registers the regulator.
  - A consumer enable on a refgen that ABL left on is a no-op that marks it
    always-on (`core.c:2058–2060,3164–3172`). If it is off, the enable fails
    with `-EPERM` and no register is written.
  - A disable never powers it off (`core.c:3274`).
  - Late cleanup skips it (`core.c:6819`).

  Linux never writes the refgen enable register.
- **Supplier gate in `check-phase8.sh`.** It runs for every DTB of a run. P8-1
  must reproduce exactly the refgen defect (`--expect-missing`). P8-1T must
  have none. `qcom_refgen_driver` must be in P8-1T's `System.map` and absent
  from P8-1's.
- **What the fix newly exercises.** In P8-1 the MSM takeover path never ran,
  so the sixth boot gives **no evidence** for review risks H1–H6: the splash
  SMMU handover, `dpu_kms` takeover, the panel restart, and the shared L10C/L6B
  rails. With refgen fixed, MSM is expected to bind **during boot** and take
  over the panel from simpledrm before any command is typed. That was always
  the reviewed design, but it is the first time it will happen on hardware.

Build results are in §5.

## 4. Changes to the trial plan for P8-1T (docs only)

[docs/phase-8-first-graphical-boot.md](../docs/phase-8-first-graphical-boot.md) §3:

- Run the logger with `--forward-stdin` and type every command in it, so that
  inputs and outputs are in the transcript. The sixth boot recorded neither.
- Step 3 adds two read-only checks:
  - `cat /sys/kernel/debug/devices_deferred` must not list `ae94000.dsi`;
  - `ls /sys/bus/platform/drivers/qcom-refgen-regulator/` must show `88e7000.regulator`.
- If `ae94000.dsi` is still deferred, that is failure 2 before the KMS test:
  read `dmesg`, save it and return.

## 5. Host builds and pins

All runs are at clean `60a2584` (the fix commit). Host only, nothing packaged.

| Run | Result |
|---|---|
| `PHASE8_THERMAL=1 tests/check-phase8.sh` → `20261216T020458Z-60a2584eac9d-thermal` | rc 0. Config: 23 changes, equal to the recorded delta. Supplier gate: 14/14 built in for all four DTBs. `qcom_refgen_driver` built in. All 5H/6D/6E/thermal checks pass, and the 5H baseline is unchanged |
| `tests/check-phase8.sh` → `20261216T021206Z-60a2584eac9d` (P8-1 regression) | rc 0. 18 changes, as before. The gate reproduces exactly the known refgen defect. **The masked Image digest `56f712ec…` equals the P8-1 pin**, and the DTBs are unchanged: the booted build still reproduces |
| `P8_INPUTS=kernel/phase8/p8-1t.inputs phase8-package.sh validate RUN` | rc 0 twice, with identical derived digests. Nothing written |
| `phase8-package.sh validate 20261216T003124Z-434ceb1962b2` (P8-1) | rc 0, all pins unchanged |
| `tests/check-phase8-thermal.sh` | rc 0 |

New P8-1T pins (`kernel/phase8/p8-1t.inputs`). Only the Image and its derived
digests changed. The DTB, initramfs, U-Boot, control DTB, ABL FDT, command
line and payload DTB are unchanged.

```text
Image          353ed2148a22c1beb1d41fd03d6a6903b223da619d61dab38c0ee24182ec35b8
Image masked   922fb67fdb19f47079994387a4d745310966f40eadb9387a821e5d22a9f50164
thermal DTB    55791c77ef4c3d3113ae241d059e5247c3583047eb35bc7aaa9074269c2677e9  (unchanged)
payload DTB    8a69393a139121a552d99504ff6beaf5ca0522679a5861acbb75d21662ae6a78  (unchanged)
kernel.gz      1d1b9f45a042e835ede203215ad5b6c62e4c69030c4ffc617276bd2f57bca6f9
payload FIT    034849b3db2ebf35e7218015ede35626137d5b06c23ca158edd22400338c7bd2
```

Not repeated, because their inputs are unchanged: the Phase 7 emulator
suites, the KMS-test, initramfs and review-record suites, and the RAM root.
No emulator can exercise MSM/DSI binding on SC7280, so the gate is the
host-side check for this class of defect.

## 6. Gates (unchanged)

- The sixth boot's artifacts are untouched: `$OUT_DIR/UNSAFE-chainload-phase8-p8-1/`
  (image `9a20c237…`), run `20261216T003124Z-434ceb1962b2` and
  `kernel/phase8/p8-1.inputs`.
- `package` still reads only `p8-1.inputs`. Packaging P8-1T requires an
  independent review of the §3 change and the new pins, a signed record for
  P8-1T's digests, and a reviewed change that points `package` at
  `p8-1t.inputs`. Claude Code cannot approve its own fix (AGENTS.md §1).
- Full-restore recovery stays **NO-GO**. The RAM-only return path now has a
  sixth owner-reported return, without a slot or vbmeta record.
- No device operation, packaging or approval record was made in this step.
