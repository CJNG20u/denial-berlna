# Boot-27 follow-up candidates

**Verified on host only.** These are plain diffs for the patched berlna
tree at `69978605247c576736d13e81a2416673aad03930` (through patch 0041).
The upstream base is [perpetua/v7.3 at 538e1ecdc](https://github.com/denialwm/linux-perpetua/tree/538e1ecdccb1afa4b509abc2713bc640c7d0242c).
They are outside the normal patch glob. Apply with `git apply` in an
isolated kernel checkout. No image or device operation is approved.

- **0042** enables the PMK8350 RTC block with the stock register pair
  and alarm interrupt. No clock-setting permission or persistent offset
  storage is specified. Disable kernel wall-clock import and export
  because the raw counter's epoch is unverified. Linux alarmtimer uses
  relative offsets from the RTC reading. Check wall time, RTC probe,
  wake IRQ, timed wake across suspend and Android HealthLoop separately.
  An RTC alone does not establish working alarms for an app.
- **0043** drains the ST NCI interrupt thread and disables its link work
  synchronously before parent suspend. Resume schedules pending work and
  balances the IRQ disable. The device stays disabled by default.
  `trial-nfc.patch` is a separate opt-in after 0043. Hardware checks must
  include idle and active traffic across sleep, controller response,
  tag discovery and the previous secure-element timeouts. NFC wake is
  outside this change.
- **trial-ultrawide** applies after 0042. The stock effective tree puts
  actuator 1 on CCI1 master 1 with LDO5 shared with the main lens. The
  stock S5K4H7 module names mot_dw9714. The patch adds a lens link and
  manages the optional I/O rail with the lens rail, including runtime PM.
  **Assumptions** are address 0x0c from the Linux binding example and
  LDO7 for the bus pull-ups. Verify both and the mechanical travel limits
  before hardware use. Lens control alone does not implement autofocus.

For a host build, set ARCH=arm64 and LLVM=1. Run `devices/config berlna OBJ`
then `make O=OBJ qcom/sm7325-motorola-berlna.dtb drivers/rtc/rtc-pm8xxx.o
drivers/rtc/class.o kernel/time/alarmtimer.o drivers/nfc/st-nci/i2c.o`.
For the lens trial also build `drivers/media/i2c/dw9714.o`. Use a fresh
output directory for each variant. Check the resulting DTB and config.
These targeted checks do not replace a full kernel build or independent
review of the exact install candidate.
