# Stage-1 kernel / DT audit (Phase 3)

Audited: `device/berlna/sm7325-motorola-berlna.dts`, `kernel/configs/berlna-stage1.config`,
and everything they inherit from `sm7325.dtsi` → `kodiak.dtsi`, `pm7325.dtsi` and
`pmk8350.dtsi` in Linux Perpetua `0c4e7e76fc3d`. The reference is LineageOS
`android_kernel_motorola_sm7325` @ `78ec2cb07da6` (berlna downstream DT) and the
Motorola kernel tag `MMI-T1RM33.1-110-17-8-2` @ `78c86034c060`.
The stock firmware DTB itself is **not available** (`docs/firmware-analysis.md`),
so every "verified" below means "matches the downstream source tree", not "read
from the phone's firmware".

Method: walk the *compiled* DTB for every enabled node with a `compatible`;
check whether a driver for it is built in (`=y`; `=m` is inert because the
initramfs loads no modules); compare with the upstream SM7325 phones dubai and
spacewar; trace the downstream source for board values.

## Results

| Area | Finding | Action |
|---|---|---|
| **PMIC topology** | PMK8350 on SID 0 (`pmk8350.dtsi`) and PM7325 on SID 1 (`pm7325.dtsi`), matching downstream yupik. PM8350C and PM7325B are reached only through RPMh (regulators-1 `pmic-id "c"`), never over SPMI | none |
| **Regulators** | Exactly 3 RPMh LDOs: L2B 3.072 V, L1C 1.8 V, L10C 0.88 V, each min == max == downstream `qcom,init-voltage` (`yupik-regulators.dtsi`). No `always-on`. The core applies the pinned voltage as an APPS vote; RPMh aggregates with other masters' votes, so the effective level is never below what firmware asks for | none (asserted by `tests/check-dtb.sh`) |
| **USB HS PHY supplies** | vdda-pll = L10C 0.88 V, vdda18 = L1C 1.8 V, vdda33 = L2B 3.072 V (`yupik-usb.dtsi:96-98`). The mainline femto-v2 driver only enables the supplies and sets loads; it never changes voltages. Downstream tuning `qcom,param-override-seq <0xe9 0x70>` is not applied: signal tuning only | documented |
| **USB topology** | HS-only peripheral; SS/DP QMP PHY disabled, matching downstream (`yupik-berlin-common-overlay.dtsi:30-47`) | none |
| **Reserved memory** | All 26 fixed downstream carveouts are covered by enabled regions (`tests/check-reserved-memory.py`, run on the DTB **and** on U-Boot's embedded copy). The one region we disable, mainline rmtfs@9c900000, has no downstream carveout (downstream rmtfs is dynamically allocated) | new automated test |
| **CPU OPPs** | kodiak has sc7280 OPP tables, but `qcom-cpufreq-hw` (EPSS) takes frequencies from the hardware LUT that firmware programs for this SoC, disables DT OPPs that aren't in it, and leaves voltages to EPSS hardware. The DT OPPs only carry interconnect bandwidth. No over-frequency or over-voltage path | documented |
| **CPU idle** | kodiak PSCI idle states are shared with the upstream SM7325 phones. A mismatching state parameter would be refused by PSCI firmware (state skipped), not executed | documented; moderate confidence |
| **Clocks and power domains** | GCC, dispcc, RPMh clocks and RPMhPD are built in. `clk_ignore_unused` and `pd_ignore_unused` keep anything ABL left running switched on. videocc, camcc and gpucc are `=m` (inert) | none |
| **GPIOs** | Only PM7325 GPIO6 (volume up, input, pull-up) is configured, from `yupik-moto-common-overlay-base.dtsi:29-37`. No TLMM pins are configured | none |
| **Watchdog** | kodiak marks `watchdog@17c10000` `status = "reserved"` (firmware-owned). Linux and U-Boot both leave it alone. **Correction to Phase 2:** `QCOM_WDT` does not bind, so a hang isn't caught by Linux's watchdog | docs (`boot-blockers.md` P7) |
| **Framebuffer** | Format and stride were assumed from dubai. berlna's splash config is unverifiable without the stock DTB | **disabled** (`status = "disabled"`); splash memory stays reserved |
| **QFPROM eFuses** | `efuse@784000` was enabled and `NVMEM_QCOM_QFPROM=y`. The driver has a fuse-blowing write path, and with no `vcc-supply` it gets a dummy regulator. Its only consumer is the disabled GPU | **node disabled + driver not built** |
| **PMIC SDAM / reboot-mode** | `/reboot-mode` (nvmem-reboot-mode → PMK8350 SDAM) writes a byte that survives reboot and that the bootloader reads. Motorola keeps its own restart reason in the same SDAM block (`pmk8350_sdam_2` `extra_restart_reason@a0`). `NVMEM_SPMI_SDAM=y` also exposed the 10 SDAM blocks to root writes | **node disabled; `NVMEM_SPMI_SDAM` and `NVMEM_REBOOT_MODE` not built** |
| **RTC** | The PMK8350 RTC node is disabled upstream, but `RTC_SYSTOHC=y` would write the hardware clock | **`RTC_SYSTOHC` off** |
| **pstore** | ramoops at 0xae000000 is DRAM (the downstream ramoops location), so it is volatile. `PSTORE_BLK` was already off; now asserted. The initramfs mounts pstore read-only | asserted in config and initramfs tests |
| **Crash-dump mode** | No Kconfig switch in this kernel: `qcom_scm.download_mode` defaults to 0 (off), and the payload cmdline doesn't set it, so Linux never *enables* dump mode. On clean shutdown or reboot, `qcom_scm_shutdown()` sets NODUMP (a TCSR register, volatile across power cycles) | documented |
| **Display / GPU stack** | `DRM_MSM=y` from defconfig; mdss and gpu are disabled | **`DRM_MSM` off** |
| **Coresight, DCC, QCE** | Nodes enabled upstream (also on dubai/spacewar). Coresight `=m`, DCC and QCE not built: inert. The crypto BAM is `qcom,controlled-remotely` | none |
| **LPASS** | `lpassaudiocc`, the LPI pinctrl and the LPASS AG NoC are enabled upstream. The clock and pinctrl drivers aren't built; the AG NoC is an interconnect provider (`INTERCONNECT_QCOM_SC7280=y`) | **residual risk:** possible QoS register writes while LPASS is unpowered. Same as dubai/spacewar; volatile |
| **PMIC temp-alarm** | `QCOM_SPMI_TEMP_ALARM=y` programs PM7325 over-temperature thresholds. These are volatile PMIC registers, re-programmed by the stock kernel at every boot. Upstream phones do the same | documented |
| **Storage** | UFS disabled in the DT and not built (`SCSI_UFSHCD`, `SCSI_UFS_QCOM`, `MMC` off) | unchanged |
| **Inherited enabled devices (others)** | SMMU (hypervisor-mediated), LLCC, bwmon, EPSS L3, AOSS QMP, tsens, PDC, IPCC, SMEM/SMP2P: all present in every upstream SM7325 phone. Effects are volatile | none |

## Residual risks that only hardware can settle

1. Any sc7280-derived driver touching a register that Motorola's TZ or hypervisor protects (a NoC error or secure fault would hang or reset).
2. The LPASS AG NoC QoS writes above.
3. The USB PHY with downstream tuning absent (enumeration only; signal quality unknown).
4. RPMh/AOP accepting votes from an APPS master that isn't Android (expected, as on every upstream phone).
