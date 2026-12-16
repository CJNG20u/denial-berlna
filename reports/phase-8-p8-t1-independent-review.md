> Codex review of P8-T1 **r1** (commits `2bf0b51`..`818ce1f`), copied from the private review output. r2 (`4961b73`) answers it and has not been re-reviewed (Codex usage limit, 2026-12-16).

# P8-T1 independent review · 2026-12-16

Codex reviewed `2bf0b51` through `818ce1f` on `touch-spi-diag`, against milestone `8bc7cf8` and Perpetua `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`. Host-only, read-only review. I inspected the saved build artifacts and QEMU transcripts independently. No files were modified, no network commands were run, and no device was accessed.

| Gate | Decision | Reason |
|---|---|---|
| Host packaging | **NO-GO** | The candidate's mandatory lifecycle gate fails. The failure likely reflects fault-injection instability, but the required allocation coverage remains unverified. |
| One temporary diagnostic boot | **NO-GO** | The host gate remains open. Readback is a useful experiment, but its interpretation and automated coverage need correction. No hardware authorization is granted. |

## Findings for Claude

### 1. Verified — Bounded download attempts, unchanged write destinations and IRQ failure handling

I found **no new touchscreen register destination, SRAM destination range, flash operation or erase operation** introduced by 0006.

- `kernel/phase8/0006-berlna-nt36675-touch-diag.patch:52–60,85–100` defines four attempts and changes the write subdivision.
- `kernel/phase6e1/0002-*:1579–1598` already advances `SRAM_addr`, `BIN_addr` and remaining size by the actual `len`. This is important. The original Perpetua implementation advances by `NVT_TRANSFER_LEN` at `nt36xxx_fw_update.c:446–448`, but 6E.1 has already corrected that.
- `0006:120–166` introduces bounded partition, offset and byte loops. Every nonempty transfer advances by a positive length of at most 4096 bytes.
- `0006:175–212` indexes the attempt table before reset and terminates after four failed attempts. Cancellation remains checked.
- `0002:484–510` disables the IRQ before download and returns on failure before enabling it.

The extra page-selection commands use the existing `0xFF` page selector. They increase the number of writes to that interface without introducing a new register destination.

**Qualification:** The final IRQ behavior is preserved, but failure handling is not literally identical. Hardware CRC registers are now read after each reset-state failure instead of only after exhaustion. A write failure that jumps directly to `fail` also bypasses the new `result=FAIL` message (`0006:193–211`).

**Recommendation:** Emit an attempt result with the failed stage on every exit path. This is diagnostic completeness, not a newly identified hardware-write hazard.

### 2. Verified — Readback arithmetic and buffer bounds are sound for the pinned image

The readback follows the effective 6E.1 write layout.

| Property | Evidence | Assessment |
|---|---|---|
| Partition selection | `0002:1610–1643`, `0006:120–133` | Both skip zero-sized reserved partitions and use `size + 1`. |
| Binary bounds | `0002:1631–1635`, `0006:129–133` | The writer validates the complete range before verification. |
| Page and offset | `0006:134–146`, Perpetua `nt36xxx.c:206–215` | Page receives address bits 22–7, and the command receives bits 6–0. |
| Read payload | `0006:137–146` | At most 4096 bytes, plus one command byte. |
| Dummy and receive buffers | Perpetua `nt36xxx.h:215–218`, `0002:116–129` | A maximum 4098-byte wire transfer fits the 8192-byte receive buffer. |
| Download buffer | `0002:562–570`, `0006:116–118` | The 64,514-byte `NVT_XBUF_LEN` allocation comfortably accommodates the readback. |
| Mismatch logging | `0006:148–153` | Both samples are restricted to the remaining portion of the current chunk. |

`BUILD_BUG_ON` correctly covers the command byte and dummy byte against `NVT_READ_LEN`. The existing `CTP_SPI_READ` copy from `rbuf + 2` to `buf + 1` agrees with the verifier's comparison.

**Verified qualification:** `0006:129` increments a `uint32_t` before its local range check. The preceding writer's widened range check excludes the overflow case for this firmware. For independent robustness, use the same widened expression in both functions before incrementing.

**Assumption:** The controller supports continuous 4096-byte SRAM reads across its 128-byte page boundaries. The address arithmetic is correct, but the host emulator cannot establish the physical controller's behavior.

### 3. Verified — Readback can perturb the experiment

The packet overstates the equivalence between attempt 1 and boot #14.

`0006:184–191` inserts full-image readback between the completed download and the NT36675 CRC-bank programming. `kernel/phase6e/0001-*:587–599,640` establishes the relevant bootloader-CRC branch for this controller.

Motorola's `nova_0flash_mmi/nt36xxx_fw_update.c` at `78ec2cb07:36–37,504–559,878–901` provides useful precedent for reading partitions before boot-ready. However, that implementation has `NVT_DUMP_PARTITION` disabled and uses 1024-byte chunks.

The new operation changes:

- Elapsed time between reset, download and CRC validation.
- SPI traffic and the controller's current page.
- The data remaining in the shared transfer buffer.
- The opportunity for a bus or controller error before boot-ready.

The subsequent CRC code initializes its outgoing fields and selects its register pages (`0002:1678–1720`). I found no direct stale-buffer overwrite of the CRC parameters.

**Assumption:** Reading SRAM while the bootloader holds the MCU is non-destructive on the physical NT36675. Stock source supports the experiment but does not prove this assumption.

**Verified diagnostic weakness:** `0006:184–187` continues after readback errors other than `-ECANCELED`. Consequently, negative `bad` values mean verification failed, and an eventual `result=OK` does not establish that SRAM was verified.

Revise packet §5 (`reports/phase-8-p8-t1-candidate.md:115–122`). A matching readback establishes agreement through the same SPI read path. Repeated mismatches do not uniquely establish an addressing defect, and scattered mismatches do not uniquely establish signal corruption.

### 4. Verified — Both GENI transfer paths consume the requested speed

The proposed speed variation reaches the controller through the pinned SPI stack.

| Layer | Evidence in pinned Perpetua | Result |
|---|---|---|
| Novatek client | `drivers/input/touchscreen/nt36536/nt36xxx.c:106–130` | Creates a fresh transfer without an explicit speed and submits it synchronously. |
| SPI core | `drivers/spi/spi.c:4545` | Supplies `spi->max_speed_hz` when the transfer speed is unspecified. |
| GENI GPI DMA | `drivers/spi/spi-geni-qcom.c:433–439,464–468` | Recalculates clock configuration from the transfer rate. |
| GPI descriptor | `drivers/dma/qcom/gpi.c:1739–1757` | Encodes the clock divisor and source in CONFIG0. |
| GENI FIFO/SE DMA | `drivers/spi/spi-geni-qcom.c:328–352,849–850` | Calls the rate setter with `xfer->speed_hz` and programs the clock registers. |

`kernel/phase6e/berlna-touch.dtsi:62` supplies 9,600,000 Hz. `0006:62–75` selects that rate for attempts 1 and 2 and 4,800,000 Hz for attempts 3 and 4.

**Verified qualification:** `spi-geni-qcom.c:130–152` calculates a realizable clock using a divisor. Logged `max_speed_hz` is a requested limit. The actual clock on the wire is **Inaccessible** in this review.

**Race assessment:** The 6E.1 driver claims a single instance using `cmpxchg` (`0002:574–576`), serializes bring-up under `data->lock` (`0002:484–496`), and disables the IRQ before downloading. I found no concurrent normal touchscreen consumer racing this change in the reviewed lifecycle.

There are two implementation weaknesses worth correcting:

- `nvt_berlna_chunk` is global (`0006:60`). The existing single-instance restriction protects the current use, but an argument or per-device field would express the constraint more clearly.
- The DT property is read only for the zero-speed table entries. If that read fails, the previous speed remains in effect (`0006:69–73`). The packet's claim that the DT is reread on every attempt is inaccurate.

The lower rate also remains in `spi->max_speed_hz` after the successful slow attempt or final failure. That is consistent with retaining a successful setting, but it should be documented explicitly. A later prepare restores the requested DT rate after identification, subject to a successful property read.

### 5. Verified — The practical CS-timing conclusion is correct, with narrower wording

Packet §3 is substantially correct for the pinned driver and ordinary native-CS, single-transfer Novatek operation.

- `drivers/spi/spi-geni-qcom.c:1113–1125` registers `prepare_message` and `transfer_one`, with no `set_cs` callback.
- `drivers/spi/spi.c:1262–1314,1813` implements core chip-select sequencing and setup delay. With this controller's native CS asserted by its transfer command, that software delay cannot establish a controlled interval between physical CS assertion and the first clock.
- `drivers/dma/qcom/gpi.c:35–51,1739–1757` exposes no programmed CS-to-clock delay in the SPI CONFIG0 descriptor. Word 1 is zero.
- `drivers/spi/spi-geni-qcom.c:54–59` defines the pre/post-command delay register and CS-clock delay mask. The reviewed driver does not program them.

**Qualification:** “CS timing is not testable from Linux” (`candidate.md:59–60`) is too broad. The verified conclusion is that this SPI client cannot request a native CS-to-first-clock delay through the current GENI implementation's ordinary setup-delay interface.

The existence of unused register definitions does not prove that the hardware delay is zero, that firmware left it zero, or that GPI hardware lacks an undocumented facility.

**Inaccessible:** Physical CS timing and the actual controller register state.

`0007:11–20` adds only a probe-time informational message. It distinguishes GPI from the non-GPI implementation. It does not establish the transfer mode of each subsequent FIFO/SE-DMA transaction.

### 6. Verified — Variant isolation and frozen primary inputs are correct

I compared the complete script changes against `8bc7cf8` and independently hashed the saved artifacts.

`tests/check-phase8.sh:61–65,87–90,302–306,482–488`:

- Defaults diagnostics off.
- Requires the GLINK build for the diagnostic flag.
- Applies 0006 and 0007 only when enabled.
- Requires both diagnostic strings when enabled and rejects either string otherwise.

`tests/check-phase6e1.sh:132–155` places 0008 in the tested source tree only. It does not enter the production kernel build.

`phase8-package.sh:58–64,84–95` adds `p8-t1` to the variant allowlist and permits its use of `p8-g1.cmdline`. The existing validate-only override restriction remains. I found no relaxation of the other variants' packaging conditions.

#### Independent artifact comparison

Saved runs:

- G1 r2 kernel — `20261216T165156Z-73ede35455a5-thermal-glink`
- T1 kernel — `20261216T200216Z-aed6aa403894-thermal-glink-touchdiag`

| Input | Independently verified SHA-256 prefix | Comparison |
|---|---|---|
| G1 Image | `494407449e4bde43` | Original |
| T1 Image | `360ce631f6c47de6` | Changed as declared |
| Selected DTB | `056ce90f10ab01e1` | Identical |
| Kernel configuration | `b44495c7a10e8bca` | Identical |
| Initramfs r2 | `19827fbe2a346a9d` | Identical |
| Command line | `f9d8d8dbe088a91b` | Identical |
| U-Boot | `0f403ed2de8b83d6` | Identical |
| U-Boot configuration | `cd47e17189a4f639` | Identical |
| Control DTB | `7e63884287bac7f8` | Identical |
| ABL FDT | `e7a1b57422e68b2c` | Identical |

All five saved `UNREVIEWED-*.dtb` files compared byte-for-byte equal between these runs. The T1 saved `RESULT:2` records `verdict=PASS`.

`kernel/phase8/p8-t1.inputs:6–20` and `p8-g1.inputs:8–22` differ in primary input pins only at the Image. The derived payload DTB pin remains identical. The compressed kernel and FIT pins change as expected.

**Inaccessible:** Independent reproduction of the derived FIT and compressed kernel, because the requested read-only review excludes running the packaging workflow that creates temporary files. I verified the committed pins and existing primary artifacts, not a new package.

### 7. Verified blocker — The lifecycle gate is red, with strong evidence of fault-sweep instability

I independently checked the saved private transcripts. The clean `7ccf228` results provide a particularly useful comparison.

| Saved run | Diagnostic flag | Faults injected | Result |
|---|---:|---:|---|
| `20261216T201325Z-7ccf228a5d65` | 0 | 230 | 22/22 |
| `20261216T201812Z-7ccf228a5d65` | 1 | 228 | 21/22, `0x17` |
| `20261216T202131Z-7ccf228a5d65-dirty` | 1 | 228 | 21/22, `0x17` |
| Isolated allocation experiment in the last run | 1 | 228 | `0x1b` |

Evidence:

- Baseline `kunit-FIXED.log:2993,3309`.
- Clean diagnostic `kunit-FIXED.log:2544–2553,2927`.
- Dirty diagnostic `kunit-FIXED.log:2541–2550,2924`.
- `EXPERIMENT-nt36675_lifecycle-nvt_test_alloc_faults.log:814–817`.
- The earlier `20261216T201025Z` transcript also records 230 injections and `0x17` at lines 2552–2555.

The resource enum in `kernel/phase6e1/0002-*:1435` confirms that `0x17` misses FWBUF and `0x1b` misses RBUF. Both are explicitly instrumented at `0002:565–570`.

`kernel/phase6e1/0003-*:1060–1111` increments `current->fail_nth` across repeated `device_attach` calls, requiring a complete allocation-failure bitmap. It also asserts zero SPI transfers at line 1101.

The isolated experiment contains zero `BERLNA-TOUCH` lines.

**Verified:** The allocation test does not intentionally enter the modified download path. 0006 changes no probe allocation site. 0008 adds emulator fields and SPI transaction accounting, but the isolated test requires zero transactions.

**Assumption, strongly supported:** The ordinal sweep misses a resource because successive probe attempts do not have a stable allocation sequence. The changing missed resource, differing injection totals and reported pre-download GPIO allocation counts are consistent with this explanation.

**Important distinction:** 0008 changes fixture structure size and the compiled test image. Both patches can plausibly influence allocator state or execution layout indirectly. The evidence does not isolate which change exposes the instability, or prove that layout alone causes it.

I find no evidence of a direct 0006 firmware-download regression causing FWBUF allocation failure. I also cannot certify complete probe unwind coverage from a failed bitmap.

**Required correction:** Preserve the broad fault sweep and add deterministic, site-specific failure injection for every mandatory resource. Verify each failure's unwind state and a subsequent successful bind. Retain the complete bitmap requirement.

A useful additional control is a build matrix separating 0006 from 0008's instrumentation changes.

### 8. Verified — The new KUnit cases are meaningful but incomplete

The saved `EXPERIMENT-nt36675_touchdiag.log:149,162,175,313` confirms the expected emulated corruption and a 4/4 result. The observed `0x54 ^ 0x5a = 0x0e` at offset `0xeff` is consistent with the emulator.

The tests exercise real parts of the proposed behavior:

- `0008:92–103` checks clean startup, aggregate SRAM reads and DT rate.
- `0008:106–118` checks eventual 256-byte recovery.
- `0008:121–132` checks recovery on the third attempt at the lower rate.
- `0008:138–157` checks exhaustion, IRQ-off state and clean re-prepare.

However, several defects could survive this suite.

**A. The 4 KiB attempt is not distinguished.**  
`0008:82–89` states that the largest synthetic partition is `0xF00`, or 3840 bytes. Attempts 1 and 2 therefore produce identical maximum payload lengths. Replacing the second attempt's 4096-byte limit with 63 KiB would still satisfy these tests.

**B. The comparison itself is not asserted.**  
`0008:35–46,53–63` causes boot failure from `e->dirty`, independently of the verifier's mismatch result. A verifier that performs the reads but always reports zero differences could pass.

**C. Multiple read chunks are not exercised.**  
No synthetic partition exceeds the 4096-byte readback limit. Incorrect progression to the second read chunk would escape detection.

**D. The clean test checks aggregate traffic.**  
`0008:101` uses `KUNIT_EXPECT_GE` on total read bytes. Duplicate reads could conceal a missed region.

**Required improvements:**

1. Use a synthetic partition larger than 4096 bytes and preferably larger than 63 KiB.
2. Record the ordered per-attempt rates and actual write lengths.
3. Add a corruption threshold at which attempt 2 succeeds.
4. Assert the verifier's mismatch count, first offset and clean result directly.
5. Add a mismatch beyond the first 4096-byte boundary and a short final chunk.
6. Exercise readback I/O failure separately from data corruption.

### 9. Verified — The KTAP gate remains strict, but the reported diagnostic pass is a separate experiment

`scripts/host/phase6e1.py:74–78,92–115` selects the expected suite name and exact ordered case list. `tests/test-phase6e1.py:13–42` adapts the negative transcript mutations to the diagnostic suite.

I found no change that turns the lifecycle failure into a passing result.

`tests/check-phase6e1.sh:416–430` validates lifecycle KTAP before starting the second QEMU boot. A lifecycle failure therefore prevents the integrated diagnostic suite from running.

The existing 4/4 experiment is valid additional evidence. It does not establish successful completion of `PHASE6E1_TOUCHDIAG=1 tests/check-phase6e1.sh`.

## Disposition

**Verified:** The diagnostic changes are bounded, preserve the reviewed SRAM write ranges and IRQ-off failure behavior, and reach both GENI speed-control implementations. The primary frozen packaging inputs match the declared G1 r2 configuration except for the kernel Image.

**Assumption:** The allocation-test failure is a latent fault-injection harness weakness. The evidence favors that explanation, but the missing coverage remains real.

**Inaccessible:** Physical SRAM readback behavior, actual SPI clock and CS timing, independent regeneration of the derived package, and current hardware recovery readiness.

I recommend resolving findings **7 and 8** before resubmission, correcting the packet's diagnostic claims, and presenting a clean integrated lifecycle and touchdiag pass. The production diagnostic algorithm does not currently show a source-level reason to expand its hardware write permissions.

**Final gate: NO-GO for packaging and NO-GO for the temporary diagnostic boot.**