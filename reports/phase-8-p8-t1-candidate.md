# P8-T1 · Touch firmware-download diagnostics · Independent review packet

**Status 2026-12-16: r2 reviewed GO** for host packaging and one temporary
diagnostic boot ([r2 re-review](phase-8-p8-t1-r2-independent-review.md);
r1 NO-GO: [review](phase-8-p8-t1-independent-review.md)).

- Nonblocking notes, deferred to the next revision so the reviewed Image
  stays unchanged:
  - **N1:** a readback cancelled mid-attempt returns without a result line.
  - **N2:** the 0006 comment calls SRAM corruption a fact, not the
    hypothesis it is.
- Packaging needs the owner-signed record. The boot needs the owner's
  written approval.

## 1. The question

Boot #14 (2026-12-16) showed the following (**Verified**, private ACM log):

- The NT36675 identified.
- The image's ILM/DLM CRCs equal the golden values (`0x1A2721EB` /
  `0x4D877119`). The hardware computed `0xC7D7FA8D` / `0x30F08290`, with
  `crc_done=1`.
- `nvt_check_fw_reset_state` read `0x00` through retry 11, three times.
- Bring-up ended "failed (-1), IRQ off". The input device registered but
  delivered no events.

SPI reads work (identification, the CRC registers), so the image reaches
SRAM corrupted or is never written. Which of the two, where, and does a
smaller write or a slower clock fix it?

## 2. Static comparison with stock (done, no hardware)

Against Motorola's `nova_0flash_mmi` (lineage-kernel-sm7325 `78ec2cb07`) and
the stock effective berlna DT (private dump), these are equal:

- the software-reset address `0x3F0FE`;
- the fast-read address `0x3F310` (cleared before the download);
- 9.6 MHz, SPI mode 0, 8-bit words;
- the NT36675 memory map for every download/CRC field;
- 63 KiB writes, with a page set per chunk;
- no hardware reset (`reset_asis`, stock `NVT_TOUCH_SUPPORT_HW_RST 0`);
- no cascade (image byte `0x20 = 0`);
- the bootloader-reset sequence.

The image is the stock vendor file (`139264` bytes).

Remaining differences, **Assumption: not the cause**, recorded for the
reviewer:

- `nvt_fw_crc_enable` writes 7 and 3 bytes where stock writes 2 and 2. The
  extra bytes are zeros after the same registers.
- `nvt_boot_ready` tests `hw_crc == HWCRC_NOSUPPORT` where stock tests
  `!hw_crc`. Both take the hardware-CRC branch on NT36675.
- The transport: mainline `spi-geni-qcom` (GPI DMA, SE DMA or FIFO, chosen
  by the SE firmware) against the downstream driver.

## 3. Chip-select timing

**Verified in source (narrowed after the r1 review):** this SPI client
cannot request a native CS-to-first-clock delay through the pinned GENI
driver's interfaces.

- `spi-geni-qcom` registers `prepare_message` and `transfer_one` but no
  `set_cs`. The SE asserts native CS with its transfer command, so the
  core's `cs_setup` (`spi-cs-setup-delay-ns`) only delays in software
  before the transfer. It cannot set the interval between CS and the first
  clock.
- The GPI CONFIG0 TRE has no CS-to-clock field (word 1 is zero).
- The FIFO path has `SE_SPI_PRE_POST_CMD_DLY` and a CS-clock delay mask
  defined but not programmed by the driver.
- Stock berlna sets no `qcom,cs-clk-delay`.
- **Inaccessible:** the physical CS timing and the register state the
  firmware leaves. The unused definitions do not prove the hardware delay is
  zero.

The Perpetua NT36532 comment ("misses a command whose clock starts right
after the select") concerns a MediaTek controller, which honours
`cs_setup`. P8-T1 varies chunk size and the clock limit instead. A GENI
register-level CS delay would be a separate, reviewed change.

## 4. What P8-T1 does

0006, in `nvt_download_firmware_hw_crc` and a record in `nt36xxx.h`:

1. The node's `spi-max-frequency` is read once per download, falling back to
   the current limit if it is absent. Each attempt logs `BERLNA-TOUCH
   attempt=N chunk=… speed_limit=… mode=…`.
   - The value is a **requested limit**: GENI programs the nearest
     realizable rate below it, so the clock on the wire is **Inaccessible**
     here.
2. After `nvt_write_firmware`, and before the CRC banks and boot-ready, every
   partition is read back and compared byte for byte.
   - It reads `size + 1` bytes, as written, with the writer's widened range
     check.
   - It reads in 1 KiB chunks, as in stock `NVT_DUMP_PARTITION` (disabled in
     stock builds).
   - Output per partition: `BERLNA-TOUCH verify part=… sram=… size=… bad=…
     first=…`.
   - At the first mismatch: offset, SRAM address, and 8 bytes wanted/got.
   - The total: `attempt=N readback bad=…`. A read error gives `readback
     unverified err=…` instead.
3. Four attempts replace the three identical retries:

   | # | write chunk | SPI clock limit | isolates |
   |---|---|---|---|
   | 1 | 63 KiB | DT 9.6 MHz | boot #14 path (baseline, plus readback) |
   | 2 | 4 KiB | DT 9.6 MHz | transfer length |
   | 3 | 63 KiB | 4.8 MHz | clock |
   | 4 | 256 B | 4.8 MHz | both |

   Each attempt runs the 6E.1 sequence: bootloader reset, CRC banks, CRC
   enable, boot-ready, reset-state check.
   - Every exit logs `result=OK verified=yes|mismatch|no`, or `result=FAIL
     stage=write|auto-copy|reset-state err=…`.
   - A reset-state failure also reads the hardware CRC registers back
     (read-only; 6E.1 did this only after the last retry).
   - The first OK attempt's chunk and clock limit stay in effect for the
     session (`spi->max_speed_hz`). The next download starts again from the
     node's rate.
   - If all four fail, the result is the boot #14 one: IRQ off.
   - The readback reuses the devres `fwbuf`, so there is no new allocation.
   - `nvt_berlna_diag` keeps the per-attempt numbers for the KUnit tests.
4. **The readback perturbs the experiment** (review finding 3).
   - It adds time and SPI traffic between the download and CRC validation,
     and it changes the controller's current page.
   - The CRC code sets its own pages and buffers, and no stale-buffer path
     was found.
   - **Assumption:** reading SRAM while the bootloader holds the MCU is
     non-destructive on the physical NT36675. Stock source has the
     operation but ships it disabled.

0007 logs one line per GENI SPI controller at probe:
`BERLNA-SPI mode=gpi-dma|se-dma|fifo`. It tells GPI apart from the non-GPI
path, not the mode of each later FIFO/SE-DMA transfer.

Not written by P8-T1: any register destination or SRAM range the 6E.1 path
does not already write (the extra page selects use the same `0xFF`
selector); flash (there is no flash path); the touch power rails; CS; the
DTB.

## 5. Reading the result

A matching readback shows only that SRAM and the image agree **through the
same SPI read path**. A link that corrupts reads and writes alike could
match or mismatch for either reason. The table is a guide to the next
experiment, not a diagnosis.

| Log | Suggests | Next |
|---|---|---|
| attempt 1 `bad=0`, `result=FAIL stage=reset-state` | write path agrees with the read path; boot fails after it | the sequence after the write: CRC-enable lengths, boot-ready, bank values |
| attempt 1 `bad>0`, a later attempt `bad=0` and `OK` | that attempt's parameter avoids the corruption | keep it as a candidate fix (normal review) |
| `bad>0` at the same offsets on every attempt | a deterministic cause is more likely (addressing, page or chunk arithmetic) but not established | address arithmetic per chunk; read the same range twice |
| `bad>0` at varying offsets | signal or transfer integrity is more likely | GENI mode, register-level CS delay, DMA alignment |
| readback all `0x00` or `0xFF` | writes not landing, or reads not working | `nvt_set_page`, the write opcode, the read path |
| `readback unverified` | no SRAM evidence for that attempt | read path |
| `BERLNA-SPI mode=gpi-dma` | the GPI path, as stock | — |

## 6. Host evidence (how it is produced)

- **Kernel build:** `PHASE8_THERMAL=1 PHASE8_ADC_DIAG=1 PHASE8_ADSP=1
  PHASE8_GLINK=1 PHASE8_TOUCHDIAG=1 tests/check-phase8.sh`.
  - The diagnostic strings are required in this variant and refused in
    every other.
  - DTBs, config and initramfs are not touched by the flag.
- **KUnit:** `PHASE6E1_TOUCHDIAG=1 tests/check-phase6e1.sh`. The 6E.1 FIXED
  driver carries 0006, under KASAN, lockdep and fault injection.
  - The unchanged 22-case lifecycle suite must pass.
  - The `nt36675_touchdiag` suite
    ([0008](../kernel/phase8/0008-nt36536-kunit-touchdiag-tests.patch), 7
    cases) runs in a second QEMU boot.
  - The emulator corrupts SRAM writes above a length or rate (boot-ready
    then fails, as the hardware CRC would) and can fail SRAM reads. The
    tests assert the driver's `nvt_berlna_diag` record.
- **Baseline:** `tests/check-phase6e1.sh` without the flag (6E.1 unchanged,
  including the LEGACY negative control).
- **Packaging:** `P8_VARIANT=p8-t1` names `p8-g1.cmdline` (same cmdline);
  pins in [p8-t1.inputs](../kernel/phase8/p8-t1.inputs).

## 7. Results and frozen inputs (r2)

**Kernel build (Verified):** run
`20261216T204205Z-a9dd239b97da-thermal-glink-touchdiag`, built from a clean
tree at `a9dd239` (0006 and 0007 as reviewed here), `verdict=PASS`.

- `config-phase8` is byte-identical to G1 r2's.
- All six DTBs are byte-identical to G1 r2's (combined digest `ab1a762a…`).
- `System.map` differs from G1 r2's only by:
  - `nvt_berlna_attempts`, `nvt_berlna_chunk` and `nvt_berlna_diag`;
  - the line suffix of the spi-geni initcall;
  - one dynamic-debug ID;
  - one Cortex-A53 erratum veneer.
- The Image contains the r2 strings (`result=FAIL stage=`, `BERLNA-SPI
  mode=`, readback lines).
- **Reproducibility:** a rebuild at `e52827e`
  (`20261216T233414Z-e52827ed2223-thermal-glink-touchdiag`, PASS) gives the
  same masked digest `b9b800d7…`. The raw Image differs only in the GNU
  build-ID, as for every earlier G1 rebuild.

**Packaging validate (Verified):** `P8_VARIANT=p8-t1` passes every contract
against the r2 pins. `payload.dtb` equals G1 r2's (`d37fd4ec…`).
`P8_VARIANT=p8-g1` still validates unchanged.

**KUnit (Verified, private runs under `phase6e1-runs/`):**

- **Baseline** `20261216T204922Z-a9dd239b97da`: PASS (FIXED 22/22, LEGACY as
  expected).
- **Touchdiag clean tree** `20261216T210853Z-3d52b2d4eade`: PASS. Lifecycle
  22/22, touchdiag 7/7, no kernel splats; 91 readback lines.
- **Second touchdiag run** `20261216T234133Z-e52827ed2223`: PASS (22/22,
  7/7). The repository was dirty only by this packet; no patch or test
  changed. The lifecycle sweep needed its retry pass this time: pass 1 left
  `0x1b` (RBUF missed), and the retries completed the bitmap. Clean probes
  consumed 227–229 fault-able calls.
- **Finding 7, resolved by evidence.**
  - An experiment kernel's ordinal map showed STATE/XBUF/RBUF/FWBUF failing
    at ordinals 5–8. Some ordinals are consumed by tolerated allocations,
    and eight identical clean probes consumed 226–231 fault-able calls.
  - The probe sequence therefore shifts between attempts, and a single
    attempt per ordinal can step over a site. Page priming did not help and
    was removed.
  - The sweep's later passes and the site search retry each ordinal (3× and
    4×). The complete bitmap stays required.
  - `nvt_test_alloc_sites` checks unwind and rebind per resource.
  - An earlier clean run, before the retries, missed RBUF/FWBUF in the site
    test. That is the failure the retries address.

| Input | SHA-256 |
|---|---|
| Image | `c8587743672ea5ebc1fecf3d0b31261c533cc6b4d711e83b3d2dde3744b217cd` (masked `b9b800d7…`) |
| DTB, initramfs, cmdline, U-Boot, config, control, ABL FDT | G1 r2: `056ce90f…`, `19827fbe…`, `f9d8d8db…`, `0f403ed2…`, `cd47e171…`, `7e638842…`, `e7a1b574…` |
| derived `payload.dtb` | `d37fd4ec33edd1d3774c5012f874f0267955d4bd0bf9fc582e98bb0114f81d29` (= G1 r2) |
| derived `kernel.gz` | `8c419f09a61b2ec0a6895bb8a8eb13667c1e2863ec2ec71c5d0b7febb68258ca` |
| derived `payload.itb` | `aba2930793c269346eeb0cc20e5df202fd91ff2defd59e5d57f958f058884119` |

## 8. Boot plan (needs the owner's written approval)

- The same harness and gates as boot #14:
  - the cool-board gate in Android;
  - `fastboot boot` of the RAM-only image, with no flash and no slot
    change;
  - KMS-ONCE after the admission;
  - the rootfs `6cea4766` served over NCM.
- The only new observation is the `BERLNA-TOUCH` / `BERLNA-SPI` lines on the
  ACM console, then a touch test on the home screen if an attempt succeeds.
- The test window and the thermal protections are unchanged.
