# P8-1T-GPIO r1 independent review

**Host packaging GO** after owner signature and mandatory package checks.
**Physical boot NO-GO. Graphical execution NO-GO.**

Codex CLI reviewed d79cffaf0babd522f58e8b82ff5c2b97b0af480f,
kernel build source f9bda214cd7995fcfe8c534e66a4c99043913555,
run 20261216T045835Z-f9bda214cd79-thermal-gpio.
Existing ADC report and checkpoint edits were outside the frozen inputs.

## Verified host boundary

- git diff 8d48b35 d79cffa and git show on the [pinned Perpetua
  perpetua/v7.3 tree](https://github.com/denialwm/linux-perpetua/tree/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8)
  place 0002/0003 after channel parsing and IRQ setup, before IIO registration.
  The ADC header requires berlna, ADC7 0x3100, successful inherited reads
  and the actual PMK8350 SID 0 parent. The snapshot checks read success
  only. The [board mapping](phase-8-charging-path.md) identifies GPIO2
  at SID 3, 0x8800 + 0x100 on that controller. The assigned SID and
  peripheral type alone cannot uniquely identify PM7325B.
- berlna-gpio2.h requires exactly one SID 3 channel 4b and the
  [ninth-boot](phase-8-ninth-boot.md) full signature 10/11/00/04/80.
  A second 04 gates a single one-byte write per qualifying probe to
  0x8942. Mask 07 yields 05, changing only bit 0. Full 05 and unchanged
  type/subtype, mode and enable must read back before success. A failure
  suppresses verification without retry or rollback and leaves IIO
  registration able to proceed. Registration itself could still fail.
- drivers/spmi/spmi-pmic-arb.c checks write_ee on newer arbitration
  paths and locks individual transactions. No ownership override.
  A remote change between reads and the full-byte write could be lost.
- sha256sum -c passed the run manifest (cfb012c2…4c8227) and kernel
  inputs. Seven files and newline-free cmdline rehashed. The preserved
  ADC payload.dtb matches the GPIO pin. For the discarded GPIO derivations
  including kernel.gz and payload.itb I relied on the [validation
  evidence](phase-8-p8-1t-gpio-candidate.md). All 11 pins passed
  review-record.py parse. phase8-package.sh must recheck derived bytes,
  FIT, placement and signature. ssh-keygen verified the previous ADC
  record under owner. The new record is unsigned, SHA-256
  `de2b96f1acd17d863fbc91ab095f4496cfe607d9aeff3ec14f9b56f23abdf388`.
- cmp matched ninth-boot config, panel command digest and display DTB.
  Supplier log passed 14. fdtget confirmed disabled UFS, GPU, eFuse and
  SPI13. UFSHCD remains unset. No RAM root or USB network selection.
  Initramfs manifests match for init, watch, poweroff and renderer.
  ADC timeout, EOC and fault checks, 100 kΩ selector, native 45000
  passive and 60000 critical trips and 5000 ms fallback remain.
- admit-adc plus admit-gpio.patch checks ordered signatures, two 34b
  status 01 codes in 5511–11088, configuration, history, native card1
  DSI/refgen and five enabled zones around manual confirmation.
  Alarm must read 37000, boards 10240–40960 at entry. Runtime faults
  or 45000 trigger TERM and wait. Neither wait nor ACM liveness is
  guaranteed. Retain one attempt, 20 s / 300 flips, external 45 s
  cutoff, ACM and visible console checks per the candidate packet.

## Inaccessible and blocking live use

AP permission, competing writers and persistence remain unresolved.
Even a failed transaction can leave 05. No shutdown restoration exists.
Stock GPIO discovery reads inherited state and the documented stock
trees establish no explicit reset of this bias. Neither normal nor forced
return proves restoration before Android thermal use. Require ownership
and safe return evidence including interrupted boots. Do not assume 04
is Android's intended operating bias. Recovery-plan §7 and readiness
remain open for exact-build restoration, unique data, fallback and current
baseline. Require independent operation review and fresh owner approval
for the final image and PMIC change.

**Assumption** that removing the sink corrects 3349 remains untested.
Require independent thermal clearance with responsive readings against
peers, sustained configuration and separate owner authorization for KMS.
No rebuild, simulation, CI, signing, packaging or phone access.
