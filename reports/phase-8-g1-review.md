# P8-G1 independent packaging review

independent-review: approved
reviewer: Codex
signer: owner

Verified at 73ede35 and c2702fd for run 20261216T165156Z-73ede35455a5-thermal-glink.
Host packaging only. No phone operation authorized.

Verified by the run log, dtb-glink.check, tests/check-phase8-g1.sh and
P8_VARIANT=p8-g1 scripts/host/phase8-package.sh validate for this run.
PAS auto-boot, PMIC GLINK battery cooling, peripheral ACM/NCM and the
six-zone checks are present. FIT, placement and pins passed.

Assumption for one supervised RAM trial per G1 section 5. Require stable
ACM, ADSP/GPIO2 and battery evidence and successful visible KMS before
serving the RAM root. Stop on any ADSP restart. The session guard samples
temperatures and can miss a restart between polls. Charge enforcement
and Android charger recovery after reset remain unverified on berlna.
Exact full restore remains inaccessible per docs/recovery-readiness.md.
Owner signature and separate written operation approvals required.

```
sha256 image 494407449e4bde435a22ff95e3ad1d48b6b409807165ef32af4740ffcda1602f
sha256 dtb 056ce90f10ab01e1fd63c1656d106b9eae2871d4f7606c8a7c9c0b6588a5f1b3
sha256 initrd 61689210a0eec71ca5df4c30dbf406188af2e922c90c4d20d090a2ea1a8a13af
sha256 uboot 0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620
sha256 ubootcf cd47e17189a4f63961bf268543a3090346f9a6ed5ab5b4501460f7bb467e41fc
sha256 control 7e63884287bac7f844252ec694c16ee94f22e2b4fc2160ef681ee6b30d615ac8
sha256 ablfdt e7a1b57422e68b2cea6ee42980e2f565ed7ac8e52b85d4168c44e0a912db9f18
sha256 cmdline f9d8d8dbe088a91bcdb16e5dceacfa997cb68325ca9aa667f0a6bc629fb79680
sha256 payload.dtb d37fd4ec33edd1d3774c5012f874f0267955d4bd0bf9fc582e98bb0114f81d29
sha256 kernel.gz 8bb893f45f7913fa4f0e23940a921bdc5476fd6ee26df0d282c3ba224feb82cf
sha256 payload.itb a4fe57c9ef1272f94dcdaa945c9afd8465f28782b88ba7d1feb55bb20ea057e3
```
