# Boot #18 · U-Boot fatal 56, Android recovered

**Verified** on 2026-12-17 UTC. No UFS validation result. Do not retry
the r2 package. The owner approved one operation sequence on berlna
including six-LUN read-only GPT inspection and immediate return. The
signed review alone granted no device access.

## Independent read-only disposition

**Verified** — independent Codex reviewer of
158b6c3489c28a06d72e89d0cdb8ec3d936e32dc gave GO for host packaging
and one temporary RAM diagnostic within [the packet](phase-9-discovery.md).
The reviewer checked all seven digests, three FIT components, the retained
Image and config and the two substitutions in the 456-entry newc archive.
Source inspection covered the normal and reserved queues, power-down
exception, disabled raw callers and removal of Qualcomm autosuspend.
The reviewer checked the existing virtual UFS capture without repeating
the build or QEMU. No blocking findings for that scope.

Only bounded WRITE_ATTR EPERM groups for IDs 3, 13 and 48 and immediate
derivative messages were expected. Stop for other failures, repeated
errors, collector gaps, missing temperatures or console loss. Exclusive
host control required given the privileged shell and unsigned module
support. Operator deadline 60 s from handoff, all eight zones required.
No permanent architecture, new candidate or writable rescue approved.

## Trial and abort

**Verified** — [packaging](../scripts/host/phase9-package.sh) checked
the owner signature and eleven pins. The Android v3 wrapper passed
section checks, alignment, unpack comparison and checksum verification.
All 39 backup files verified. Image length 29990912 bytes, SHA-256
`3201c40acd8f71a708f98e9b881e2e20457d1b8e7a9453b91af2aac4188e2867`.
The r2 signature is spent for trial purposes.

ADB matched the private identity and vbmeta record, Android complete on
slot A, battery 100% at 25 °C, charger 28585 and XO 28147 m°C. One
bootloader reboot. Fastboot confirmed slot A, accepted the image and
reported success. The host saw fastboot disconnect at 02:42:17 UTC.
The armed ACM log contained only its startup header. No U-Boot USB console,
Linux console, thermal rows, GPT result or shell was observed. The monitor
timed out and sent no Linux reboot. The owner was asked to reset via
Power. ADB subsequently confirmed the same identity, Android complete,
slot A, unchanged vbmeta, battery 100% at 27 °C. No flash, slot change or
partition operation was issued.

**Verified from owner observation and code** — top white, bottom black
encodes 111000, decimal 56, per [the six-band definitions](../bootloader/include/berlna_diag.h).
[The diagnostic patch](../bootloader/patches/diag/0006-berlna-diag-granular-state-beacons.patch)
emits that code on failure to reserve the previous bootloader FDT
in qcom_reserve_prevbl_regions(). This precedes bootcmd, USB console
and Linux. It does not implicate UFS or the Linux kernel. **Inaccessible**
— runtime address, exact LMB error and failing reservation overlap.

## Host-only r3 change

**Verified** — [repack](../scripts/host/phase9-repack.sh) uses r2
p9-fit.IoxmbIQg and produces a separate private p9-fit-r3.Bo43JVxa.
[Seven pins](../kernel/phase9/discovery-r3.sha256). Only the ramdisk
encoding and resulting FIT hash change. gzip decompresses to the same
newc bytes as the new Zstandard frame (level 5, 2 MiB window, 10392320
bytes). Append 33280 zero bytes as permitted by pinned Perpetua
init/initramfs.c:541–556. The kernel, compressed kernel, boot arguments,
DTB and U-Boot inputs are unchanged. The first verifier invocation missed
the FDT argument to verify_fit_hashes and failed. Corrected and reran.
FIT checks passed and the memory contract remains GUARDED. No weakening
of reservation, relocation, ramoops or thermal protections.

**Assumption** — the aligned upper bound of the combined ABL initrd is
0xaffff000, consistent with retained physical logs. Boot #17 observed a
0x1af59d-byte prefix. [Placement test](../tests/check-phase9-placement.py)
models an FDT **if** it lies 2 MiB below the initrd. That offset is a
hypothesis chosen to test sensitivity and is not an observed address.

| Trial | FIT bytes | Modeled initrd start | Hypothetical FDT start |
|---|---:|---|---|
| 17 | 28683921 | 0xae2f4000 (observed) | 0xae0f4000 |
| 18 | 29063597 | 0xae298000 | 0xae098000 |
| r3 | 28683921 | 0xae2f4000 | 0xae0f4000 |

Under that assumption r2 starts inside ramoops [0xae000000,0xae0c0000).
Restoring a previously successful FIT length removes a variable. It
does not prove the address or fix. The discovery r3 Image and padded
ramdisk passed the no-storage QEMU refusal at 36.47 s. No r3 hardware
authorization. A new independent disposition, signature, verified wrapper
and explicit operation-specific owner approval are required.

## Boot #19 preparation · r3

**Verified** — independent read-only Codex review of
`cb5122d8512ccef45ba9190c2cceeb40ff87f5cf` gave conditional GO for
packaging and one temporary RAM discovery trial. The reviewer verified
all eleven pins, FIT components, U-Boot handoff and kernel Zstd support.
The 10,392,320-byte frame with a 2 MiB window and 33,280 trailing
zeroes decodes to the same 22,623,232-byte newc archive as r2
(`0eaf06a11f2ea1d48eeaf9e6fac9530a629ed64110c35d0bdb18216c09787d7f`).
The placement hypothesis remains unconfirmed.

**Verified** — `python3 -I -B tests/test-review-record.py .` passed.
The [r3 packager](../scripts/host/phase9-package.sh) verified the fresh
owner signature, [seven r3 pins](../kernel/phase9/discovery-r3.sha256)
and four retained inputs. The v3 checker and unpack comparisons passed.
The first 925,696 bytes match the pinned boot #17 header and padded
U-Boot. The private package passed a second `sha256sum -c SHA256SUMS`.

| Artifact | SHA-256 |
|---|---|
| Review record | `94943b15a22f32cc3cdb8815c6d7bc2137487c5ac0ad8618620aeee5796bb5a6` |
| FIT (28,683,921 bytes) | `8dc2e25c334e1edd32826f9f47001624bf08099a8804b2b5b6184187b257f752` |
| RAM diagnostic (29,609,984 bytes) | `ef1ef2192e177a7f4f5d11d06e14019616ee53368dc19f1a7e12c1d3200a73fe` |

**Trial limits** — retain the [discovery abort criteria](phase-9-discovery.md)
and r2 EPERM limits. Arm private capture before reboot under exclusive
host control. Stop on a persistent fatal beacon or absent kernel handoff
within 20 seconds of fastboot disconnect. Use owner power-key recovery
if needed. The Linux monitor targets return by 55 seconds after handoff
within the 60-second operator limit. Require all eight thermal zones,
battery status and prompt return on result or abort. Confirm Android,
slot A, vbmeta and battery afterward. No retry. Offline monitor checks
passed for missing handoff, synthetic inventory, refusal and warning
with command transmission disabled. Physical UFS remains unverified.
The signature covers packaging only. Fresh device approval required.
