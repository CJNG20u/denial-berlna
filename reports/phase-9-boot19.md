# Boot #19 · Linux reached, UFS probe interrupted

**Verified** on 2026-12-17 UTC at `6ed2149` with [signed r3](phase-9-boot18.md#boot-19-preparation--r3)
from `cb5122d`. The owner authorized one temporary trial and return.
The package SHA-256 was
`ef1ef2192e177a7f4f5d11d06e14019616ee53368dc19f1a7e12c1d3200a73fe`.
Package checksums passed before and after. Private boot19-p9-r3 capture,
monitor and logs are checksummed outside Git.

- **Verified** by matched ADB, fastboot and host gate. Android started on
  slot A with matching vbmeta, 100% battery at 25 °C, charger 29.213 °C
  and XO 28.770 °C. Capture armed before bootloader entry.
- **Verified** by ACM. Kernel handoff at 02:56:14.315 UTC, shell and two
  complete eight-zone samples. GPU peak 32.5 °C, battery 25 °C and
  charging. The monitor requested return at 02:56:18.031 on an
  unrecognized storage event. Android completed boot on the same device
  with slot A and matching vbmeta, healthy battery at 100% and 26 °C.
  No retry, flashing or partition modification commands.
- **Inaccessible** from this brief run were sustained temperatures, LUN
  enumeration, GPT identities, writable rescue and standalone boot.
  Neither inventory nor refusal marker arrived. Linux handoff succeeded
  with restored wrapper geometry. The cause of boot #18 remains unknown.

## Why the monitor stopped

**Verified** from the private capture and the [pinned kernel](https://github.com/denialwm/linux-perpetua/blob/0c4e7e76fc3d54fdea38b6994f89443a24aa73b8/include/ufs/ufs.h#L149-L151)
on perpetua/v7.3. The monitor missed the comma after the decimal ID in
the retry summary. The same batch also contained SET_FLAG denials
outside the reviewed WRITE_ATTR exceptions. The stop was warranted.
The driver assumed vdd-hba and vccq2 supplies enabled. This needs
consideration for independent cold boot.

| Query | IDs in order | Meaning |
|---|---|---|
| WRITE_ATTR | 13, 13, 3 | Exception events and active ICC |
| SET_FLAG | 14, 16, 15, 14 | WriteBooster, Hibern8 flush, buffer flush, WriteBooster |

Each group contained three failed attempts, one retry summary and its
caller failure. The [kernel filter](../kernel/phase9/discovery.patch)
returns EPERM before submitting these requests. No evidence that these
flags were enabled by Linux. Controller-internal state is unverified.

## Proposed next trial

**Verified offline** with `python3 -I -B tests/test-phase9-events.py` and
the private ACM file as optional argument. The [host classifier](../scripts/host/phase9_events.py)
recognized all 35 messages and rejected truncated, duplicated, altered
by insertion or deletion, wrong-opcode and wrong-errno cases. The C
predicate test compiled with -Wall -Wextra -Werror and rejected all
three WriteBooster requests. No changes to the signed image.

**Proposal** for independent review only. Replace the old storage regex
with the bounded classifier on complete lines and require finish before
accepting inventory. Stop on any additional error or incomplete group.
Retain every other r3 abort limit and require fresh owner authorization.
No boot #20 or persistent writes authorized.

## Independent disposition for boot #20

**Verified** — one independent read-only review of
`fe01f840476aadcd0f84b934ac570489f47a4800` gave GO for one temporary
diagnostic on the identical r3 image subject to fresh owner approval.
The reviewer traced the denials to the pre-submission filter and
confirmed that the WriteBooster caller only updates enabled state on
success. The private monitor feeds complete lines, requires all 35
denials before the full inventory marker and stops on differences.
Offline integration replay with transmission disabled passed synthetic
inventory, altered opcode, absent records, refusal, additional error,
collector gap and high temperature cases.

**Verified** — the existing owner signature, eleven pins, package
manifest, v3 image bytes and boot #17 header and U-Boot comparison
passed again. No rebuild or repack. Private host files in p9-monitor-20
must match these SHA-256 values before use from the repository root
with Python assertions enabled.

| Input | SHA-256 |
|---|---|
| Monitor | `e1a514721e57f7f7bf883b5252efb9d55def0b1857f718242a1725afd21af871` |
| Repository classifier | `e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708` |
| RAM image | `ef1ef2192e177a7f4f5d11d06e14019616ee53368dc19f1a7e12c1d3200a73fe` |

**Limits** — retain [r3 trial limits](phase-9-boot18.md) and exclusive
host control. Return immediately on result, refusal or abort. Check the
retained capture for late errors before accepting inventory. Filtering
and asynchronous delivery leave kernel event coverage incomplete.
Physical UFS validation and independent boot remain pending.
