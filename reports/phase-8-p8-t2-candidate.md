# P8-T2 candidate: NT36675 golden CRCs from the image header (host only)

**Status 2026-12-17: booted (boot #16) — touch works on hardware.**
See [progress](phase-4-progress.md).

Earlier status: **r1 reviewed GO** for host packaging and one temporary
diagnostic boot ([Codex review](phase-8-p8-t2-independent-review.md); no
blocking findings). Nonblocking notes 1, 3, 4 and 5 are applied below as
documentation only, so the reviewed Image is unchanged. Note 6 (the stale
0006 comment) is deferred. No device
authorization. P8-T2 is the P8-T1 r2 image (boot #15) plus one driver patch,
[0009](../kernel/phase8/0009-berlna-nt36675-header-golden-crc.patch). It
changes only the kernel Image. The DTB, initramfs, cmdline, U-Boot and ABL
stay G1 r2's; the rootfs stays `6cea4766`.

## 1. Boot #15 evidence (Verified, private console log)

- **SPI mode:** `BERLNA-SPI mode=fifo`.
- **Readback:** all four P8-T1 attempts (63 KiB at 9.6 MHz, 4 KiB at 9.6 MHz,
  63 KiB at 4.8 MHz, 256 B at 4.8 MHz) read every partition back with
  `bad=0` (ILM 75504 B @0x0, DLM 17792 B @0x27140, part 14 256 B @0x27040).
- **Failure:** every attempt failed at `reset-state` (`buf[1]=0x00`).
- **CRC banks**, read back after each failure:

  | Bank | Golden programmed | Controller result |
  |---|---|---|
  | ILM | `0x1A2721EB` | `0xC7D7FA8D` |
  | DLM | `0x4D877119` | `0x30F08290` |

  - The values are identical in every distinct attempt: all four of boot
    #15 (different chunk size or clock each) and boot #14's. *Corrected
    after review:* an earlier count of "27" counted repeated console
    captures of the same kernel lines.
  - The flags byte read `crc_done=1 ilm=1 dlm=1`.

## 2. Root cause (Verified offline, pinned image `d7ff2fcb…`)

1. **The image header stores the controller's results.** It holds ILM CRC
   `0xC7D7FA8D` at `0x18` and DLM CRC `0x30F08290` at `0x1C`.
2. **The golden values came from our driver's `Crc32()`.** Run over the
   same bytes (`BIN 0x100`, size `75503`; `BIN 0x18100`, size `17791`), it
   gives exactly `0x1A2721EB` and `0x4D877119`: the goldens we programmed.
3. **The NT36675 algorithm differs only in word order.** It is the same
   CRC-32 (poly `0x04C11DB7`, MSB first, init `0xFFFFFFFF`, no final xor)
   over `size + 1` bytes, but on **big-endian** words, where `Crc32()` reads
   little-endian words.
   - Searching zlib CRC-32, its inverse, and both word orders with and
     without the initial value, at five lengths, only that variant matches.
   - It matches both partitions, at `size + 1` and at `size`.
4. **So the controller received the image intact and computed the correct
   CRC.** The bootloader then compared it against wrong golden values and
   never started the firmware, which left the reset state at `0x00`.
5. **Stock reads the header.** Motorola `nova_0flash_mmi`
   (`nvt_bin_header_parser`, lineage-kernel-sm7325 `78ec2cb07`) programs
   `byte_to_word(&fwdata[0x18 + list*4])` when `hw_crc` is set. Our
   upstream-derived parser has that same line commented out and calls
   `Crc32()` instead.

This also answers the aliasing question. The readback uses the same SPI
path, so on its own it could not exclude a symmetric addressing error. But
the controller's own CRC, computed over its own SRAM, equals the header's.
That is independent evidence that SRAM holds the right bytes at the right
addresses.

## 3. Comparison with stock: everything else

**Verified equal**, in addition to P8-T1 §2 (swrst, fast read, rate, mode,
memory map, write chunking, no HW reset, no cascade):

- **CRC bank registers.** Destination `ILM 0x3F128`/`DLM 0x3F12C` (3 bytes),
  length `0x3F118`/`0x3F130` (3 bytes, value = header size), golden
  `0x3F100`/`0x3F104` (4 bytes LE). We write `hw_crc ≥ HWCRC_LEN_3Bytes` →
  4-byte transfers; stock `hw_crc = 2 > 1` → 4-byte transfers. Stock masks
  the third length byte with `0x01`, ours with `0xFF`. This is equal for
  this image (`EF 26 01`, `7F 45 00`) but would differ for a partition of
  `0x20000` bytes or more. The phone
  confirms the length and destination: its CRCs cover exactly the header
  ranges.
- **Partition parsing.** ILM/DLM entries at `0x00`/`0x0C`, info entries
  from `0x30`, end at `0x100`, no overlay (`0x28 = 0`).
- **Firmware.** The stock vendor file that Lineage's `load_touch.sh`
  selects for the Tianma panel, pinned by SHA-256 (`d7ff2fcb…`). The other
  two vendor files are the MP test and EVT images (Phase 6E).
- **Bootloader reset** `0x69` → 5 ms → fast-read off. CRC enable: read,
  set bit 7. Boot-ready `1` → 5 ms. Reset-state poll: 10 × 10 ms, same
  page.

**Assumption: not the cause, unchanged.** `nvt_fw_crc_enable` writes 7 and
3 bytes where stock writes 2 and 2. The extra bytes are zeros into the
event buffer before boot-ready. This is upstream NT36536 behaviour; 0009
leaves it alone so that only the root cause changes.

## 4. The change (0009)

- **New variant flag `hdr_crc`, set for NT36675 only.** With hardware CRC,
  the ILM/DLM golden values are the header words, as in stock. The NT36536
  path is unchanged.
- **The header bytes are fixed by the firmware pin.** The variant pins the
  image's SHA-256, so the values are fixed bytes of the reviewed stock file.
  The read lies below `0x20`; the parser refuses images under `0x40` bytes.
- **Evidence only:** once per parse and partition it logs `BERLNA-TOUCH
  golden part=N header=… computed-be=… match|differ`. On this image both
  should read `match` (`0xC7D7FA8D`, `0x30F08290`). The recomputation
  decides nothing.
- **Nothing else changes:** no register, address, length, write size,
  clock, delay or sequence. The P8-T1 diagnostics stay. If attempt 1
  succeeds, the console shows `attempt=1 result=OK verified=yes`, and
  attempts 2–4 never run.

## 5. Host tests

- **0010 (test only):** the touchdiag emulator now models the NT36675 CRC
  check (destination, length + 1, big-endian CRC-32, golden comparison,
  result registers). Every touchdiag case runs against it.
  - **New case `nvt_test_hw_crc_golden`:** boots on attempt 1; golden =
    result = header CRC = big-endian computation ≠ little-endian
    computation.
  - **Assumption:** these model boundaries are not known from hardware:
    - with BLD CRC disabled the model refuses to boot, which is stricter
      than the unknown hardware behaviour;
    - the flags it reports after a passing check;
    - its handling of lengths that are not whole words (both real
      partitions are aligned).
- **Fixture:** `nvt-kunit-big.bin` now carries its big-endian CRCs at
  `0x18`/`0x1C` (`0x6DC1A8D2`, `0x227A15C8`; pin `9463484b…`). The
  generator's CRC reproduces the stock header values on the stock image.
- **Results** (Verified):

  | Run | Result |
  |---|---|
  | `PHASE6E1_TOUCHDIAG=1 PHASE6E1_TOUCHCRC=1` (`20261217T001127Z`, uncommitted tree) | PASS: lifecycle 22/22, touchdiag 8/8, no splats; `golden … match` on both partitions |
  | Negative control: the same run without 0009 (`20261217T001446Z`, one-off harness edit, reverted) | FAIL as expected: 7/8 touchdiag cases fail, all but `alloc_sites` |
  | P8-T1 regression: `PHASE6E1_TOUCHDIAG=1` at `d3cf923` (`20261217T001751Z`) | PASS: 22/22, 7/7 on the new fixture |

  The negative control reproduces the phone's signature in emulation:
  golden = `Crc32()` value, result = header value, flags `1/1/1`, reset
  state `0x00`.
- **Kernel build:** `PHASE8_TOUCHCRC=1` (`20261217T000413Z`) PASS.
  - All five DTBs and `config-phase8` are byte-identical to P8-T1 r2.
  - `System.map` differs from P8-T1 r2 only in the touch initcall's line
    number and one A53 erratum veneer. The new helpers are static.
- **Pins** ([p8-t2.inputs](../kernel/phase8/p8-t2.inputs)):
  - The clean-tree build at `818ed8c`
    (`20261217T002111Z-818ed8c34d32-thermal-glink-touchcrc`,
    `repo_changes=0`, PASS) gives Image `7bbc5b5e…`.
  - Its masked digest `bf4f1014…` equals the earlier dirty build's, so the
    build is reproducible.
  - Derived: payload.dtb `d37fd4ec…` (unchanged), kernel.gz `0313d002…`,
    payload.itb `0ef07a60…`.
  - `validate` passes for p8-t2, p8-t1 and p8-g1.

## 6. Boot #16 plan (needs owner approval)

The same gates and steps as boot #15:

1. Cool-board gate.
2. RAM-only `fastboot boot`; slot unchanged.
3. Rootfs `6cea4766` over NCM.
4. `reboot -f` back to Android.

**Success criteria:**

- `BERLNA-TOUCH golden … match` for parts 0 and 1;
- `attempt=1 result=OK verified=yes`;
- no `bring-up failed`;
- the touch input device registered;
- the owner's touch on the Denial home screen moves or selects.

**Stop promptly and return to Android** (in addition to the standing
cool-board, thermal, recovery and time-window gates) on any of:

- unexpected heating, thermal warnings or loss of temperature readings;
- display corruption, flicker or panel instability;
- a sustained interrupt rate on the touch IRQ;
- repeated watchdog recovery or firmware re-downloads;
- continuous SPI errors;
- kernel warnings, a lockup, loss of console response or abnormal power
  behaviour;
- a CRC disagreement or failed reset state.

A registered input device alone is not success; boot #15 also registered
one.

**If it still fails:** stop, return to Android and record. The next
suspect is the 7/3-byte event-buffer writes (§3).
