# P8-G1 r2 independent packaging review

independent-review: approved
reviewer: Codex
signer: owner

Verified for host packaging only, c2702fd to 2f4d35a97ba24fcd4dae99c9a16010440f295a4e,
run 20261216T165156Z-73ede35455a5-thermal-glink. No device authorization.

Verified the r1 owner signature with ssh-keygen -Y verify. The git diff and
archive MANIFEST comparison isolate the runtime change to g1-admission.
0004 reads 0x8946. Perpetua 0c4e7e76 and Lineage 78ec2cb0
drivers/pinctrl/qcom/pinctrl-spmi-gpio.c map EN_CTL bit 7 clear to
disabled (high impedance). Require type=10 subtype=11 mode=00 pull=04 enable=00.
Reject the prior prediction and enabled variants.

Verified tests/check-phase8-g1.sh with display-glink-r2 (51 cases).
Supplemental BusyBox replay covered both host-only timestamp assertions.
Owner-reported ADSP up 0.721810, change 0.958867 raw 6940, then 6938
at 0.996535 and 6914 at 1.501229 yield 3.958867. Only the two following
codes require 5511–11088. Both shells refused synthetic hot rows at 5
and 6.5 seconds and admitted with those rows at 32800. ADSP, ADC,
history, live zones, battery, KMS, guard and rootfs protections unchanged.
Verified P8_VARIANT=p8-g1 phase8-package.sh validate against inputs SHA-256
d16f0204cc05ddcfb654c3fdfb4b2c968a9865e7cd65f6118965696535512eba.

Inaccessible private boot log. Assumption that chg-skin tracks physical
temperature is plausible from peer agreement. Calibration, continued ADSP
health and charge enforcement remain unverified. Retain all r1 operational
conditions, including stopping on restart. Separate owner approvals required.

```
sha256 image 494407449e4bde435a22ff95e3ad1d48b6b409807165ef32af4740ffcda1602f
sha256 dtb 056ce90f10ab01e1fd63c1656d106b9eae2871d4f7606c8a7c9c0b6588a5f1b3
sha256 initrd 19827fbe2a346a9dd8c829b1026bfa0e4dd1b6397700a9b6aa55b8e6bb34cd02
sha256 uboot 0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620
sha256 ubootcf cd47e17189a4f63961bf268543a3090346f9a6ed5ab5b4501460f7bb467e41fc
sha256 control 7e63884287bac7f844252ec694c16ee94f22e2b4fc2160ef681ee6b30d615ac8
sha256 ablfdt e7a1b57422e68b2cea6ee42980e2f565ed7ac8e52b85d4168c44e0a912db9f18
sha256 cmdline f9d8d8dbe088a91bcdb16e5dceacfa997cb68325ca9aa667f0a6bc629fb79680
sha256 payload.dtb d37fd4ec33edd1d3774c5012f874f0267955d4bd0bf9fc582e98bb0114f81d29
sha256 kernel.gz 8bb893f45f7913fa4f0e23940a921bdc5476fd6ee26df0d282c3ba224feb82cf
sha256 payload.itb d7307d3b336f720397ae687196a1b6f21aca534247140adf40b473c7ece39e93
```
