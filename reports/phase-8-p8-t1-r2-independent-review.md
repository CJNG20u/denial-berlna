> Codex focused re-review of P8-T1 **r2** (`818ce1f..ac444c4`), copied from the private review output. Decision: GO for host packaging and one temporary diagnostic boot (engineering disposition only; owner signature and boot approval are separate). Nonblocking N1/N2 deferred to the next revision so the reviewed Image stays unchanged.

# P8-T1 r2 independent re-review

**Verified —** Reviewed `818ce1f..ac444c4`, including `4961b73`, `c228834`, `3d52b2d` and the refreshed pins, against Perpetua `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`. I independently inspected the saved build artifacts and QEMU transcripts. No files were modified, no network commands were run, and no device was accessed.

| Gate | Decision | Reason |
|---|---|---|
| Host packaging | **GO** | The mandatory lifecycle gate passes with complete allocation-failure coverage. The diagnostic suite passes, and the frozen primary inputs match G1 r2 except for the kernel Image. |
| One temporary diagnostic boot | **GO** | The r1 blocking findings are addressed. The diagnostic operation remains bounded, and I found no new production safety blocker. This is an engineering review disposition only. Owner authorization and recovery readiness remain separate requirements. |

## Per-finding disposition

All references to `0006` and `0008` below are to the corresponding patches under `kernel/phase8/`. Packet references are to `reports/phase-8-p8-t1-candidate.md`.

| # | r1 finding | Status | Verified evidence |
|---|---|---|---|
| 1 | Attempt bounds, write destinations, IRQ handling and result logging | **PARTIALLY** | `0006:212–250,259–284` adds stage-specific failure reporting and explicit verification status. Readback cancellation still returns directly without a terminal result line. Nonblocking. |
| 2 | Readback arithmetic and buffer bounds | **RESOLVED** | `0006:81,143–169` uses 1024-byte reads, retains the compile-time buffer check and validates the widened expression before incrementing `size`. |
| 3 | Readback perturbation and interpretation | **RESOLVED** | `0006:241–250,268–271` distinguishes verification errors, mismatches and matches. Packet `117–151` acknowledges perturbation and limits causal interpretation. |
| 4 | Requested speed, fallback and shared state | **RESOLVED** | `0006:75–98,207–216` caches the requested DT rate once per download, provides a fallback and documents single-instance serialization. Packet `79–85,111–115` describes retained speed. |
| 5 | CS timing claims | **RESOLVED** | Packet `54–73` confines the conclusion to the pinned GENI implementation and client interface. |
| 6 | Variant isolation and frozen inputs | **RESOLVED** | `p8-t1.inputs:6–20` versus `p8-g1.inputs:8–22`. Independent artifact comparison below confirms the primary-input claim. |
| 7 | Mandatory lifecycle allocation-failure coverage | **RESOLVED** | `0008:136–175,325–385` preserves the complete bitmap and adds resource-specific failure and rebind checks. Both saved integrated runs pass. |
| 8 | Diagnostic KUnit coverage | **RESOLVED** | `scripts/host/phase6e1.py:43–58`, `0008:112–132,199–323,429–446` exercise large partitions, distinct attempt thresholds, verifier results, read failure, exhaustion and recovery. |
| 9 | Strict KTAP gate and integrated execution | **RESOLVED** | `scripts/host/phase6e1.py:94–98,120–124` selects the seven diagnostic cases. Saved integrated transcripts establish successful lifecycle and diagnostic execution. |

## Detailed findings

### 1. Verified — The production diagnostic record is safe in this configuration

`0006:39–49` declares the structure and an `extern` object. `0006:87` provides its definition.

This is ordinary kernel linkage. There is no `EXPORT_SYMBOL` or new userspace interface.

The pinned Perpetua `drivers/input/touchscreen/nt36536/Makefile:7–8` links the touchscreen and firmware-update objects together. The saved production build confirms:

- `config-phase8:3022` — `CONFIG_TOUCHSCREEN_NT36536_SPI=y`.
- `System.map:215030` — one BSS definition of `nvt_berlna_diag`.

The attempt arrays have four entries, and the existing bounded retry loop protects their indexing. The record is cleared before each download (`0006:210`).

The single-instance and locking protections identified in r1 remain applicable (`kernel/phase6e1/0002-*:484–510,574–576`).

**Verified qualification —** r2 does change production behavior beyond logging:

- Readback subdivision changes from 4096 to 1024 bytes, increasing page-selection and SPI transaction counts.
- DT speed selection is cached per download.
- The diagnostic record consumes static memory and is updated during execution.

The diagnostic record itself introduces no new hardware operation or decision to accept otherwise failed firmware.

**Assumption —** The additional SPI transactions remain tolerable on the physical controller. The smaller read size has stock-source precedent, but physical behavior remains unverified.

### 2. Verified — The allocation retry mechanism preserves the gate

The implemented sweep permits **three total passes**, including the initial pass (`0008:154–164`). Each later pass retries each ordinal up to three times. Further passes are conditional on incomplete resource coverage.

The important original requirements remain:

- Complete mandatory-resource failure bitmap.
- A clean terminal probe.
- Minimum injection and unbound counts.
- Unwind assertions.
- Successful final bind.

See `0008:168–175` and `kernel/phase6e1/0003-*:1097–1111`.

The additional site-targeted test independently resets the bitmap for each search and requires an actual failure of the selected resource (`0008:354–384`).

#### Unwind equivalence

| Assertion | Broad sweep | Site-targeted failure |
|---|---|---|
| Global `ts` cleared | Yes | Yes |
| SPI driver data cleared | Yes | Yes |
| Panel followers empty | Yes | Yes |
| Wakeup capability removed | Yes | Yes |
| Zero SPI transfers | Yes | Yes |
| Successful subsequent bind | Final bind | Per resource |
| All successful-bind resource pointers and wakeup state checked | Yes | No |

Evidence: `kernel/phase6e1/0003-*:1085–1111`, `0008:367–384`.

**Verified —** The five failure-unwind assertions are equivalent. The successful-rebind assertions are less extensive in the site-targeted test, which is acceptable because the original sweep retains the stronger successful-bind checks.

The new test still searches fault ordinals. It is therefore susceptible to allocator variability, despite targeting an explicitly identified resource. Failure to find that resource fails the test.

**Assessment —** The bounded retries are acceptable. They increase the opportunity to demonstrate required coverage without relaxing the acceptance criteria or discarding failed assertions.

#### Independent transcript verification

| Saved run | Lifecycle | Touchdiag | Allocation evidence |
|---|---:|---:|---|
| `204922Z-a9dd239b97da` | 22/22 | Baseline | 228 injections |
| `210853Z-3d52b2d4eade` | 22/22 | 7/7 | 228 injections |
| `234133Z-e52827ed2223-dirty` | 22/22 | 7/7 | 912 injections, retry exercised |

Relevant private transcript lines:

- Baseline `kunit-FIXED.log:2987,3303–3304`.
- Clean integrated `kunit-FIXED.log:2864,3243–3244` and `kunit-TOUCHDIAG.log:373,726–727`.
- Later integrated `kunit-FIXED.log:2863,4859,5238–5239` and `kunit-TOUCHDIAG.log:373,734–735`.

The later run explicitly records `0x1b` before pass 2. Its successful completion demonstrates that the retry mechanism recovered missing coverage. Clean probe counts varied between 227 and 229 in that run and between 228 and 231 in the clean integrated run.

The r1 lifecycle blocker is closed.

### 3. Verified — The diagnostic tests now distinguish the intended recovery paths

The new synthetic image contains a 69,632-byte ILM partition (`scripts/host/phase6e1.py:43–58`).

| Required behavior | r2 evidence |
|---|---|
| 63 KiB write and 5 KiB tail | `0008:199–217` |
| Exact clean read and write byte counts | `0008:214–216` |
| Attempt 2 succeeds specifically at 4096 bytes | `0008:220–240` |
| Two mismatches and first offset `0xfbff` | `0008:230–234` |
| Slow-clock recovery | `0008:263–277` |
| 256-byte recovery | `0008:243–260` |
| Successful boot with failed verification | `0008:280–291` |
| Exhaustion, IRQ-off state and clean re-prepare | `0008:294–323` |

The direct assertions against `nvt_berlna_diag.verify`, `first_part` and `first_off` close the most important r1 weakness. An emulator-induced boot failure alone can no longer satisfy the mismatch test.

**Qualification —** Exact aggregate byte counts do not independently prove that every address was visited exactly once. Address progression is additionally supported by source inspection and the late mismatch assertions. I consider this sufficient for the present diagnostic gate.

### 4. Verified — Only the primary kernel Image changes from G1 r2

I independently hashed the saved G1, pinned T1 r2 and rebuilt T1 artifacts.

| Artifact | SHA-256 prefix | Comparison |
|---|---|---|
| G1 r2 Image | `494407449e4bde43` | Original |
| Pinned T1 r2 Image | `c8587743672ea5eb` | Changed |
| T1 rebuild Image | `4ebbbfd1a1fc88d8` | Different raw build |
| Selected DTB | `056ce90f10ab01e1` | Identical |
| Kernel configuration | `b44495c7a10e8bca` | Identical |
| Initramfs r2 | `19827fbe2a346a9d` | Identical |
| Command line | `f9d8d8dbe088a91b` | Identical |
| U-Boot | `0f403ed2de8b83d6` | Identical |
| U-Boot configuration | `cd47e17189a4f639` | Identical |
| Control DTB | `7e63884287bac7f8` | Identical |
| ABL FDT | `e7a1b57422e68b2c` | Identical |

All five saved DTBs have matching hashes across the three builds. All three saved kernel `RESULT` files record `verdict=PASS`.

The two T1 production builds record the same masked digest:

```text
b9b800d7affba785ced14ce9e15640375acb28e9ab9a9cba856321509950e9f9
```

Their raw Images differ in 59 byte positions. The pinned candidate remains the `a9dd239` build identified by `p8-t1.inputs:3–6`.

The derived `payload.dtb` pin is unchanged. The derived `kernel.gz` and `payload.itb` pins change as expected.

**Inaccessible —** Independent regeneration of the compressed kernel, FIT and packaging validation is outside this read-only review. Packet `193–195` records successful validation. I independently verified the primary artifact hashes and committed pin comparison.

## New findings

### N1. Verified — Readback cancellation lacks a terminal attempt result

**Severity: nonblocking diagnostic completeness issue.**

`0006:241–250` records an unverified readback and returns immediately on `-ECANCELED`. That exit bypasses both terminal result messages at `0006:269–271,275–277`.

The earlier cancellation check at `0006:213–214` occurs before an attempt starts and is appropriate.

The remaining discrepancy is limited to an already-started attempt cancelled during readback. A future revision could emit an explicit cancellation result before returning, preserving the current immediate cancellation behavior.

### N2. Verified — The source comment expresses greater certainty than the experiment supports

**Severity: nonblocking documentation issue.**

`0006:60–62` states that the boot #14 image reached SRAM corrupted. The corrected packet appropriately treats readback as an experiment to distinguish possible causes.

The source comment should describe the observed hardware CRC disagreement and identify SRAM corruption as a hypothesis. This does not affect execution.

**No new blocking defect identified.**

## Disposition

**Verified —** Both r1 blocking findings are resolved. The lifecycle gate retains mandatory resource coverage, the integrated diagnostic suite passes, and the production candidate preserves G1 r2's frozen primary inputs apart from the declared Image change.

**Assumption —** Physical SRAM readback is non-destructive in the controller's bootloader state. The source precedent and host tests support conducting the experiment.

**Inaccessible —** Physical SPI rate, CS timing, actual NT36675 readback behavior, independent package regeneration and current recovery readiness.

| Final gate | Decision |
|---|---|
| Host packaging | **GO** |
| One temporary diagnostic boot | **GO** |

The boot disposition applies exclusively to the pinned P8-T1 r2 candidate. It grants no hardware authorization. The human owner retains the approval record and the separate per-operation decision.