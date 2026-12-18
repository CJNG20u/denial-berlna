# Boot #26 · Phonewave RAM rescue

**Historical.** Boot #26 was executed once at `170d04d`. Rescue started,
but qualification failed. Android returned. Approval is spent. See the
[progress checkpoint](phase-4-progress.md) for the outcome.

## Why restore the smaller FIT?

**Verified** from the private `milestone-boot25` checksums, fastboot output,
ACM and monitor logs at `35ded9a`. Both transfer stages reported OKAY.
The logger recorded only its two startup lines. The monitor armed and
timed out at handoff. The owner reported a black screen with a stripe at
the bottom. Android subsequently passed identity, slot A and vbmeta checks.
This establishes neither a Linux failure nor a decoded U-Boot fatal code.

**Verified** from [#18](phase-9-boot18.md), [#19](phase-9-boot19.md),
[#24](phase-9-boot24.md) and the retained #19 and #24 ACM logs. Both
successful handoffs located the FIT at combined initrd offset `0x1af59d`,
copied it to `0x258800000` and reported the same initrd extent.
[U-Boot](../bootloader/include/berlna_diag.h) distinguishes previous
FDT reservation failure (56) from initrd reservation failure (57).

| Boot | FIT bytes | Combined initrd start | Evidence |
|---|---:|---|---|
| 18 | 29,063,597 | 0xae298000 | Modeled. Fatal 56 observed |
| 19, 24 | 28,683,921 | 0xae2f4000 | Observed, end exclusive 0xafffe42e |
| 25 | 31,136,621 | 0xae09d000 | Modeled. No ACM console |
| 26 | 28,683,921 | 0xae2f4000 | Modeled. Same geometry as #24 |

**Assumption** following `tests/check-phase9-placement.py` at `35ded9a`.
Subtract the observed prefix and FIT length from `0xaffff000` and round
down to a 4 KiB boundary. The #25 initrd itself would overlap ramoops
`[0xae000000,0xae0c0000)` by 143,360 bytes. This is distinct from #18's
hypothetical FDT overlap 2 MiB below its initrd. Removing only the
14,249,984-byte EROFS suffix would leave #25's declared FIT size intact.
The earlier GUARDED contract used a saved ABL initrd at `0xaf2a9000`,
not a measurement of #25. Its static copy estimate also differs from the
physical logs. **Inaccessible** actual #25 addresses, tail handling by
ABL, execution stage and cause. Rescue precedes the installed-system
module mount in the pinned Phonewave init. The tail is unnecessary here.

## Exact candidate and checks

**Verified** with [the host repack](../scripts/host/phonewave-boot26.sh).
Private directory `../denial-berlna-out/phonewave-berlna/UNSAFE-boot26/`.

| File | SHA-256 |
|---|---|
| `phonewave-berlna-boot26-UNSAFE.img` | `f28741ac05b065b8bc61491e526af76b32a676566977a40d5fa25a3f7d41a8db` |
| `SHA256SUMS` | `c7233bda8addb04863e46ff298d2195fb1b07edd40b3a02a0b5823f8bdd9bc27` |
| `monitor/SHA256SUMS` | `623659ef2a395f28ce5671dd8aec6fd0d14783f4de58b7ecc0b5bde9f6a9dfe0` |
| `payload.itb` | `4c1564f48e7f65cb3c137e4532fa87f3d44555ac457ade43164e7e392ae128d8` |

The 29,609,984-byte v3 image replaces only #24's FIT at file offset
`0xe2000`. No bytes follow the aligned ramdisk. Kernel and U-Boot match
#24. DTB including bootargs, firmware, unpacked CPIO and monitor match
#25. Zstd level 12 with a 2 MiB window yields 10,392,163 bytes plus
33,515 NULs. The decompressed frame matched all 23,268,864 CPIO bytes.
The v3 checker, FIT hashes, modeled reservation checks and both manifests
passed. The memory contract remains GUARDED. Two builds matched byte for
byte. Diskless QEMU virt with r6 Image, padded ramdisk and ttyAMA0 reached
WATCH-START, rescue and FunctionFS descriptor reads (`boot26-qemu.log`).
No ABL, physical display, real thermal zones or cable were tested there.

## One proposed operation

Incorporate [#25 §5](phonewave-berlna-readiness-review.md#5-exact-proposed-ram-only-operation-for-owner-approval)
including its automatic behavior, prohibitions, confirmation, deadlines,
abort, replay and postchecks. Substitute only the #26 package, image and
pins above. Require [Phase 9 readiness](../docs/recovery-readiness.md#9-phase-9-ram-only-discovery-gate-boot-23),
one fresh written owner approval, exclusive host, fresh private capture,
fresh approved read-only Android checks and manual bootloader entry.
Confirm one matching fastboot identity and product berlna. The sole
proposed transfer from the repository root is
`fastboot boot ../denial-berlna-out/phonewave-berlna/UNSAFE-boot26/phonewave-berlna-boot26-UNSAFE.img`.

One attempt on XT2141-2 RETUS berlna, build T1RM33.1-110-17-8-2, slot A.
Require healthy battery above 60% below 40 °C, charger ≤30.5 °C and XO
≤30.0 °C. Pre-arm logger and owner terminal. Start the verified monitor
at bootloader disconnect. No handoff within 20 s or unverified shell on
abort requires immediate owner Power recovery. If possible, note all six
bands top to bottom without delaying recovery. Preserve the three-second
observation, thermal and battery aborts, verified-shell return, 55 s
target and 60 s hard cutoff. No retry or persistent writes. Verify
Android identity, boot completion, build, slot, vbmeta and battery after
return even if qualification fails.
