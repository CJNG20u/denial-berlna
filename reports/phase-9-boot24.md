# Boot #24 · accepted physical inventory

**Verified at `e4a490cf04a20aa80e2d3dd56f3e18af3fe8c1b8` on 2026-12-17.**
The owner approved one [r6 operation](phase-9-boot24-operation.md) after
[independent review](phase-9-boot24-review.md), then confirmed manual
fastboot entry and directed proceeding. The attempt was executed once and
the approval is spent. No retry, persistent operation or additional phone
access is authorized.

## Execution and return

The Android preflight at 16:00 UTC matched the private target, XT2141-2
RETUS berlna, completed build T1RM33.1-110-17-8-2, unlocked/orange state,
HAB, slot A and vbmeta. Battery healthy and full at 26 °C, charger
30.075 °C and XO 29.489 °C. The first host listeners were stopped while
waiting for manual entry. After the owner's go-ahead in fastboot, fresh
private capture was armed before transfer. The host kernel journal
covered the intervening USB transition on the same port. The preflight
was from this same Android session, roughly seven minutes before handoff.
The cable was inferred good from working ADB, USB continuity and the
owner's go-ahead. No separate cable attestation was recorded.

The single matching fastboot device reported product berlna. The original
29,609,984-byte wrapper matched SHA-256
`e828341a4b6c06914df9061ecff25a7556cb43837c99da1ecfafaca42bf73072`.
The reviewed bundle manifest matched
`c26c627effcfb76eba7283404f2fd891e14f1cc4ce11a95bfcb3527699660eb8`.
Package, FIT, monitor files, host exclusion and staged PTY rehearsal
passed. Both transfer and boot returned OKAY. No rebuild.

| UTC | Observed event |
|---|---|
| 16:07:31.759 | Kernel handoff |
| 16:07:34.782 | Linux ACM shell ready |
| 16:07:35.110 | Battery charging |
| 16:07:36.898 | One inventory marker, six LUNs, 77 partitions, read-only and mirrored GPT checks passed |
| 16:07:36.938 | Logger sent the monitored return request |
| 16:07:37.181 | Linux ACM disappeared following command echo |

The live monitor and complete isolated replay passed. Two supply notices
and exactly 35 ordered denials were captured. No additional observed
storage errors, RTC errors, warning or collector gap. Four valid eight-zone
samples, maximum device uptime interval 1.16 s, maximum GPU 33.3 °C,
battery 26 °C. Android completed on the same device, build, slot A and
matching vbmeta digest and size. Battery healthy at 100%, 27 °C, charging.
No operator-directed partition write, mount, slot change or ADB reboot.
Internal controller effects and unforwarded messages remain **Inaccessible**.

The owner-only milestone-boot24 archive outside Git holds the monitor,
capture and checksums. The 63,136-byte ACM log SHA-256 is
`8334c2efbe609dad01d3353afec6427cefb47d12ba35bdd142ee385f88dd1b15`.
Raw paths, identifiers and PARTUUID stay private.

## Physical placement and independent comparison

**Verified** — the resolved UFS path identifies LUN 4, entry 27.
The partition name, nonzero UUID, major/minor correspondence, parent and
partition RO state and geometry passed. At 4096 bytes per LBA, userdata
spans 3,903,744 through 61,855,738 inclusive. Byte offset 15,989,735,424,
length 237,371,371,520. The parent is 253,361,127,424 bytes. The last
20,480 bytes are outside userdata. Never extend the filesystem to disk end.

The [offline comparator](../scripts/host/phase9_target.py) checks the
pinned capture, the owner-supplied [Software Fix 17-12](phase-4.6-progress.md)
gpt.bin and the private partitions.txt, in that argument order. Six template
headers and entry-array CRCs passed. Reading declared 128-byte entries by
index identifies 77 used entries, including the two omissions in the older
heuristic count of 75 (short label hw and open-ended userdata). All labels, indices and 76 fixed sizes match.
The LUN 4 recipe puts super immediately before userdata. Its userdata
start is 3,903,744 and its end field is 3,903,743. This template does
not encode the installed length or the installed unique GUID. Those
come from the accepted live evidence. The newer package is not an exact
installed-build recovery set.

**Verified host tests** — tests/test-phase9-target.py with the same three
inputs accepted a changed Linux letter and rejected a different valid
UUID at identical geometry, wrong LUN, writable parent, duplicate mapping,
size and offset changes, recipe and CRC faults. tests/test-phase9-layout.py
and tests/check-phase9-rescue.sh passed. The escape image has UFS disabled.

**Inaccessible** — independent live GUID corroboration, physical writable
recovery, verified device-unique backups and a laptop-free cold boot.
Future target checks must revalidate current media and both GPT copies.
The filesystem installer must preserve the other 76 partitions. A durable
boot_a bootstrap is a separate target and operation. The [full recovery
gate](../docs/recovery-plan.md#7-recovery-readiness-checklist-for-full-recovery-and-modifying-operations)
remains closed.
