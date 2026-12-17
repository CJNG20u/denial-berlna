> Codex independent review of P8-T2 **r1** (`c89630d..9b851fd`), copied from the private review output. Decision: GO for host packaging and one temporary diagnostic boot (engineering disposition only; owner signature and boot approval are separate). Nonblocking notes 1, 3, 4 and 5 were applied to the packet as documentation only; note 6 (the stale 0006 comment) is deferred so the reviewed Image stays unchanged.

# P8-T2 r1 — Independent review

| Gate | Decision | Reason |
|---|---|---|
| Host packaging | **GO** | Correct variant-scoped fix, independently reproduced CRCs, passing regression evidence and verified primary input pins. |
| One temporary diagnostic boot | **GO** | Strong evidence for the failure mechanism, narrowly scoped production change and no identified new blocking hardware hazard. Retain the existing thermal, recovery and time-limit gates. |

**Verified —** Reviewed commits `d3cf923`, `818ed8c` and `9b851fd`, against baseline `c89630d`. Perpetua and Motorola source HEADs match the specified revisions. Review was host-only and read-only. No files were modified, network commands run or devices accessed.

**Scope —** This disposition applies exclusively to the pinned P8-T2 r1 candidate. It grants no hardware authorization.

## 1. Root cause

**Verified —** I independently calculated the firmware SHA-256 and both CRC variants using isolated Python, reading the firmware strictly as data.

Firmware SHA-256 matches the expected pin exactly.

```text
d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538
```

| Property | ILM | DLM |
|---|---:|---:|
| BIN offset | `0x100` | `0x18100` |
| SRAM destination | `0x0` | `0x27140` |
| Header size | 75503 | 17791 |
| Bytes processed | 75504 | 17792 |
| Header CRC | `C7D7FA8D` | `30F08290` |
| Independent big-endian CRC | `C7D7FA8D` | `30F08290` |
| Controller result | `C7D7FA8D` | `30F08290` |
| Independent little-endian CRC | `1A2721EB` | `4D877119` |
| Programmed golden | `1A2721EB` | `4D877119` |

Both computations used polynomial `0x04C11DB7`, initial value `0xFFFFFFFF`, MSB-first processing and no final XOR. The little-endian computation reproduces the original driver's `Crc32()` implementation at `nt36xxx_fw_update.c:93–110`.

**Verified —** Boot #15 provides consistent supporting evidence across all four distinct download attempts.

- FIFO SPI mode.
- Zero readback differences for all three populated partitions.
- Identical controller results and incorrect goldens.
- CRC flags `1/1/1`.
- Eleven reset-state polls ending in zero.
- Final bring-up failure with IRQ disabled.

I found no contradictory touchscreen failure in the boot #15 console evidence.

**Assumption —** A failed bootloader CRC comparison is sufficient to explain the firmware remaining in reset state `0x00`. This is a strong causal explanation supported by independently matching firmware, controller and driver values. Physical acceptance of the corrected goldens remains unverified.

**Finding —** The packet's count of 27 recorded attempts is overstated or insufficiently sourced. I found two matching ILM records in boot #14's ACM log and fifteen in boot #15's. Kernel timestamps reveal repeated console captures of the same events. Boot #15 establishes four distinct attempts. This does not undermine the CRC diagnosis.

## 2. Correctness and minimality of 0009

**Verified —** [0009](kernel/phase8/0009-berlna-nt36675-header-golden-crc.patch) is correct for the pinned candidate.

| Check | Result |
|---|---|
| Variant isolation | `hdr_crc` enabled only on the berlna NT36675 variant. |
| Header bounds | Parser rejects firmware below `0x40`. Reads occupy `0x18–0x1F`. |
| Partition selection | `ilm_dlm_num = 2` limits the new path to ILM and DLM. |
| Recalculation bounds | Existing widened range check covers all words consumed by the diagnostic helper. |
| Firmware identity | Existing SHA-256 enforcement remains active. |
| NT36536 | Existing `Crc32()` branch retained. |
| Software checksum | Existing `CheckSum()` branch retained. |
| Retry behavior | Existing four-attempt loop and success exit retained. |
| Production scope | One variant initializer, one variant field and firmware-parser changes. |

The hardware-CRC download path programs the parsed CRC values through `nvt_set_bld_hw_crc()`, then checks reset state. `nvt_check_fw_checksum()` belongs to the separate software-checksum download path. It cannot subsequently reject the corrected hardware golden values.

The new big-endian calculation supplies diagnostic evidence only. Its additional CPU work introduces a small timing difference before download, with no new SPI transactions.

**Assumption —** The additional computation is operationally insignificant for this diagnostic image.

**Disposition — GO.** No production correctness blocker identified.

## 3. Stock driver comparison

**Verified —** Compared the patched production source against Motorola `nova_0flash_mmi` at `78ec2cb07da62f0828ee33b28d98ed8a7d40d43c`.

| Operation | Stock | P8-T2 |
|---|---|---|
| Hardware CRC source | Header `0x18 + 4 × list` | Same |
| ILM destination register | `0x3F128` | Same |
| DLM destination register | `0x3F12C` | Same |
| ILM length register | `0x3F118` | Same |
| DLM length register | `0x3F130` | Same |
| Golden registers | `0x3F100`, `0x3F104` | Same |
| Destination encoding | Three bytes LE | Same |
| Length encoding | Three bytes LE | Same for this image |
| Golden encoding | Four bytes LE | Same |

There is one subtle difference omitted from the packet. Stock masks the third length byte with `0x01`. Perpetua masks it with `0xFF`.

**Verified —** Both produce identical values for the pinned firmware.

- ILM size `0x126EF` produces `EF 26 01`.
- DLM size `0x457F` produces `7F 45 00`.

The difference is nonblocking for this candidate.

### Remaining event-buffer difference

**Verified —** `nvt_fw_crc_enable()` still differs.

| Operation | Stock transfer | P8-T2 transfer |
|---|---:|---:|
| Clear reset status | 2 bytes | 7 bytes |
| Enable firmware CRC | 2 bytes | 3 bytes |

P8-T2 writes additional zero bytes into adjacent event-buffer locations.

**Assumption —** These writes could still prevent startup after the corrected CRC comparison. Boot #15 establishes that the controller calculates the expected SRAM CRC despite them. It cannot establish that subsequent firmware initialization tolerates them.

**Disposition — Nonblocking.** Retaining this difference is appropriate for an isolated root-cause experiment. If the goldens and results agree but reset remains zero, this becomes a priority investigation.

## 4. KUnit emulator and negative control

**Verified —** [0010](kernel/phase8/0010-nt36536-kunit-hw-crc-model.patch) models the observed failure appropriately for the tested image geometry.

The emulator consumes the programmed destination, length and golden registers, computes CRCs over emulated SRAM, populates result registers and conditions startup on successful comparison and CRC enablement.

The new test independently checks both partitions, header values, programmed goldens, computed results, differing endian interpretations, first-attempt success and IRQ state.

### Saved run evidence

| Run | Lifecycle | Touchdiag | Verdict |
|---|---:|---:|---|
| `20261217T001127Z` — corrected driver | 22/22 | 8/8 | PASS |
| `20261217T001446Z` — negative control | 22/22 | 1/8 | Expected FAIL |
| `20261217T001751Z` — P8-T1 regression | 22/22 | 7/7 | PASS |

**Verified —** The negative-control log contains the expected fixture mismatch.

| Bank | Old golden | Emulated result |
|---|---:|---:|
| ILM | `1A1BF8C2` | `6DC1A8D2` |
| DLM | `BDD96478` | `227A15C8` |

The new golden test fails explicitly. Only `nvt_test_alloc_sites` passes in the diagnostic suite.

**Verified —** Existing lifecycle cases remain mandatory. TOUCHCRC extends the diagnostic case list, preserves the existing mode, checks the expected golden log lines and rejects reported mismatches. The production harness applies 0009 while 0010 remains confined to KUnit.

**Assumption —** The model's refusal to boot with disabled BLD CRC and its successful-check flag behavior are hardware assumptions. The model also processes whole rounded words. Its fidelity is established for these aligned partition lengths.

**Inaccessible —** Independent execution of the negative-control experiment under the read-only restriction. The saved logs and reviewed implementation provide convincing regression evidence.

**Disposition — GO.** No existing gate weakening identified.

## 5. Build and input equivalence

**Verified —** The clean build at `818ed8c34d32` records `repo_changes=0` and `verdict=PASS`.

I independently checked the eight primary input hashes against [p8-t2.inputs](kernel/phase8/p8-t2.inputs).

| Input | Result |
|---|---|
| Kernel Image | New pin verified |
| DTB | Unchanged, verified |
| Initramfs | Unchanged, verified |
| U-Boot | Unchanged, verified |
| U-Boot configuration | Unchanged, verified |
| U-Boot control DTB | Unchanged, verified |
| ABL FDT | Unchanged, verified |
| Command line | Unchanged, verified |

All five generated DTBs and `config-phase8` compare byte-identically against the saved P8-T1 r2 build. The primary pin comparison against G1 r2 also shows only the Image changing.

| Artifact | SHA-256 | Evidence |
|---|---|---|
| Image | `7bbc5b5eae99ef83c064f56a7917c7fde72f17c7386a97593c42a3cfa9baf9ba` | Independently hashed |
| Masked Image | `bf4f101406e37f8ae28a460c9e548881fec17eef21b13a55ce8adbaa63961719` | Both saved build records agree |
| kernel.gz | `0313d002330dd20fbf538bb94c9b0852fe3c040bfc26386c09a8653a93f7bd75` | Independently reproduced through deterministic gzip |

**Verified —** The packaging script extends the existing G1/T1 selection and pin handling to T2. The changed compressed kernel and FIT pins are expected consequences of the Image change.

**Inaccessible —** Independent FIT regeneration and full packaging validation under the read-only restriction. I have not independently reproduced the derived `0ef07a60…` FIT digest.

**Disposition — GO.** The Image-only primary-input claim holds.

## 6. Physical-boot risk

**Verified —** 0009 introduces no changes to thermal configuration, regulator programming, display sequencing, DTB, SPI clock limits, download chunk sizes or interrupt configuration.

Successful firmware startup does activate paths that boot #15 never reached.

| Risk | Assessment |
|---|---|
| Thermal | Existing protections and configuration retained. Active touch introduces additional workload. |
| Display | No direct display changes. Shared panel/touch lifecycle interaction remains physically unverified. |
| Power | No new regulator or voltage programming. Active controller consumption remains unmeasured. |
| SPI | Existing download limits retained. Runtime touch-report reads become active. |
| IRQ storm | Newly reachable physical behavior. Existing IRQ controls mitigate failure without bounding every possible interrupt pattern. |
| Firmware recovery | Existing watchdog recovery can initiate additional downloads after startup. |

**Verified —** Production `nt36xxx.c` uses rising-edge triggering, threaded `IRQF_ONESHOT | IRQF_NO_AUTOEN`, and enables interrupts after successful firmware initialization and REK-state checks. Failed watchdog recovery disables interrupts. Report-checksum errors use rate-limited logging.

**Assumption —** These controls are adequate for one bounded diagnostic trial. They do not exclude persistent interrupts, repeated recovery, excessive SPI activity or a controller producing malformed reports.

### Stop criteria

Packet §6 is adequate as a functional acceptance test when combined with the existing physical-boot safety gates. Its standalone stop language should be more explicit.

Retain the existing cool-board, thermal, recovery and maximum-duration requirements. Treat any of the following as grounds to end the diagnostic trial promptly.

- Unexpected heating, thermal warnings or loss of temperature monitoring.
- Display corruption, flicker or panel instability.
- Sustained interrupt activity, repeated watchdog recovery or continuous SPI errors.
- Kernel warnings, lockups, loss of console responsiveness or abnormal power behavior.
- CRC disagreement, failed reset-state progression or unexpected touch behavior.

A registered input device alone is insufficient evidence of success. Boot #15 already demonstrated registration with failed bring-up.

**Inaccessible —** Actual runtime IRQ rate, controller power draw, physical touch reporting, current recovery readiness and successful firmware startup.

## Ranked findings

### Blocking

**None identified** for host packaging or one bounded temporary diagnostic boot of the pinned candidate.

### Nonblocking

| Rank | Finding | Recommendation |
|---|---|---|
| 1 | Runtime IRQ and watchdog behavior becomes physically reachable. | Explicitly include interrupt storms and repeated recovery in the trial's stop criteria. |
| 2 | Event-buffer writes remain 7/3 versus stock 2/2. | Preserve the isolated experiment. Investigate next if corrected CRCs still fail startup. |
| 3 | The packet's 27-attempt claim includes or may include repeated console captures. | Count distinct kernel-timestamped attempts and correct the evidence statement. |
| 4 | Stock masks the length high byte differently. | Document equivalence for the pinned image and avoid generalizing to larger partitions. |
| 5 | Emulator success flags, disabled-CRC behavior and nonaligned lengths remain assumptions. | Document these model boundaries. |
| 6 | The older 0006 source comment still attributes the observed discrepancy to allegedly wrong controller CRCs. | Update the comment in a subsequent documentation cleanup. |

## Final disposition

**Host packaging — GO**

**One temporary diagnostic boot — GO**

The independently reproduced CRCs make this a well-supported root-cause correction. Physical confirmation remains outstanding. The disposition is limited to P8-T2 r1 at `9b851fd`, using the reviewed Image and frozen input pins, subject to the existing recovery requirements and fresh written owner authorization.