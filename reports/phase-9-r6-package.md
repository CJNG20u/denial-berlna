# Phase 9 discovery r6 · signed host package

## Result

**Verified host-only packaging** — the owner-signed eleven-digest r6 record
passed `scripts/host/review-record.py`. The package gate passed its exact
source/report/record pins and clean tracked Git provenance. No source rebuild,
QEMU run, device access, or boot was performed.

Package directory: `OUT_DIR/UNSAFE-chainload-phase9-discovery-r6`

| Artifact | Size | SHA-256 |
|---|---:|---|
| `chainload-phase9-discovery-r6-UNSAFE.img` | 29,609,984 bytes | `e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072` |
| `payload.itb` | 28,683,921 bytes | `3825d5b1cc970fec4e710726fd21e2bab67d7809857eb3e4abae3cee701baae6` |
| `REVIEW-RECORD` | — | `ff636f17d99a6ff2d74089ed3abfec31f0ba0d2efa1d5bdd449d3f4f9e82fab7` |
| `REVIEW-RECORD.sig` | — | `625a4be9921b8874bdc27f70f699e2dce06651cdc212548c0c5e9496b3a1a0db` |
| `REVIEW-REPORT` | — | `88dee558589779f64cf2cb91c39e6d0f25a6731d648cf44452beed1f23770c41` |

The package `SHA256SUMS` and packaged `monitor/SHA256SUMS` both passed after
creation. The copied owner record and signature match the signed external
record byte-for-byte. The v3 checker, boot #17 wrapper size/header-prefix
comparison, unpacked kernel/ramdisk comparisons, monitor and classifier pins
all passed. `DO-NOT-FLASH.txt` is included and denies device authorization.

## Safety status

The package review and owner signature authorize **host packaging only**.
They do not authorize boot #23. No r6 physical operation or permanent
installation is authorized. Full recovery and permanent storage writes
remain **NO-GO**.
