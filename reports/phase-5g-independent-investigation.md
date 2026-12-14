# Independent investigation: Phase 5F boot stop at diagnostic state 21

Reviewer: Claude Code (Claude Opus 5.5), independent of the Phase 5D–5F work, at the owner's request.

**Host-only analysis. I ran no device command (ADB, fastboot, reboot or flash), and the
investigation modified no source file or artifact.** Recovery readiness remains **NO-GO**. Nothing
here authorizes a device operation.

> **Status.** This is the investigation as written before any change. The owner then asked
> for the fix and the validation, implemented in [Phase 5G progress](phase-5g-progress.md).
> The implementation differs from section 5 in three named ways:
> - the helper is `berlna_alloc_env()` in the shared header `bootloader/include/berlna_lmb.h`
>   (so QEMU runs the same code), not a `board.c`-local `qcom_alloc_env()`;
> - the diagnostic fatal code is **48** (`110000`): fatal codes 50–62 are all in use, so the
>   host test now reserves 1–47 for states (32 is the highest state in use);
> - the optional relocation-guard extension is **not** implemented (it remains an open hardening
>   item).

Inputs examined (all host-side):

- Repository `main` at `9606c6a`: AGENTS.md, CLAUDE.md, Phase 4–5F reports, patches 0001–0005,
  diagnostic patch 0006, `bootloader/include/berlna_diag.h`, the env files, `scripts/build-bootloader.sh`
  and `scripts/firmware/memory_contract.py`.
- Pinned U-Boot `v2026.10` (`5508406582f6f7120dce0c4b3059819a41788db2`) in the private source tree,
  with the production patches applied: `lib/lmb.c`, `include/lmb.h`, `include/initcall.h`,
  `lib/hang.c`, `env/common.c` and `arch/arm/mach-snapdragon/board.c`.
- Diagnostic ELF `$OUT_DIR/uboot-berlna-diag/u-boot`. Its `u-boot.bin` is
  `9d86c932…3877`, the binary inside the third-boot image `6a176ee5…c3c1`.
- Production ELF `$OUT_DIR/uboot-berlna/u-boot`. Its `u-boot.bin` is `ee646469…7186`, the binary
  inside the first-boot image `ed6300fd…bbba`.
- The memory-contract model, run against the private live ABL FDT (output is kept outside the repo).

---

## 1. Most likely root cause

**Verified (source and binary).** Patch `0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch`
(repository commit `e5bcbd1`) reverses the success test of every load-address allocation in
`board_late_init()`.

```c
#define lmb_alloc(size, addr) lmb_alloc_mem(LMB_MEM_ALLOC_ANY, SZ_2M, addr, size, LMB_NONE)
...
if (!lmb_alloc(SZ_128M, &addr) || env_set_hex("loadaddr", addr))
        return -ENOMEM;
```

`lmb_alloc_mem()` returns **0 on success** and a negative value on failure (`include/lmb.h:127`,
`lib/lmb.c:762`). So `!lmb_alloc(...)` is **true when the allocation succeeds**, and the function
returns `-ENOMEM` straight after the first successful 128 MiB allocation.

Upstream uses the same `!lmb_alloc()` idiom inside a ternary, where it is correct:

```c
status |= !lmb_alloc(SZ_128M, &addr) ? env_set_hex("loadaddr", addr) : 1;   /* upstream v2026.10 */
```

Here `!lmb_alloc()` means "succeeded, so set the variable". Patch 0004 kept the `!` but moved it into
a `cond || ... → return error` form, which reverses its meaning. This matches the old LMB API, where
`lmb_alloc()` returned a *physical address* and 0 meant failure. The patch reads like code written
against that old convention.

`board_late_init()` runs as `INITCALL(board_late_init)` (`common/board_r.c:758`). On a nonzero return,
`INITCALL` prints to the absent console and calls `hang()` (`include/initcall.h`). `hang()` is a bare
`for (;;);` (`lib/hang.c:23`).

So every boot stops at this point, and only a forced reset recovers the phone.

### Why this matches all three physical boots

| Boot | Image (U-Boot) | Predicted by this defect | Observed |
|---|---|---|---|
| 1 (5D) | production `ed6300fd…` (`ee646469…`) | Hangs in `board_late_init()` before `bootcmd`. No beacon code is built in, so the Motorola logo stays. USB ACM never starts because it is only enabled by `berlna_fail` in `bootcmd`. | Logo stays, no USB, forced reset |
| 2 (5E) | diag `9bf87b07…` | White stage 1 is written before relocation. The same hang follows. Green (`bootcmd`) is never reached. | White, no green, no USB |
| 3 (5F) | diag `6a176ee5…` (`9d86c932…`) | Writes state 20, then 21, then the first `lmb_alloc` succeeds and the function returns `-ENOMEM`. State 22 is unreachable. | `010101` = 21 |

One deterministic defect explains all three outcomes. The first two are consistent with it without
proving it, because their observations are coarser. The third matches it exactly.

---

## 2. Binary evidence (diagnostic ELF, `board_late_init` at `0x49ec`)

```
4a24: mov  w0, #0x15                ; 21 = BERLNA_DIAG_STATE_PREVBL_RESERVED
4a28: bl   berlna_diag_state
4a2c: add  x2, sp, #0x58            ; &addr
4a30: mov  w4, #0                   ; flags = LMB_NONE
4a34: mov  x3, #0x8000000           ; size  = 128 MiB
4a38: mov  x1, #0x200000            ; align = 2 MiB
4a3c: mov  w0, #2                   ; LMB_MEM_ALLOC_ANY
4a40: bl   lmb_alloc_mem
4a44: cbnz w0, 0x4c8c               ; nonzero (FAILURE) -> go on to env_set_hex
4a48: mov  w20, #-0xc               ; zero (SUCCESS)    -> return -ENOMEM
4a4c..4a64: epilogue; ret
...
4c8c: ldr  x1, [sp,#0x58]
4c98: bl   env_set_hex("loadaddr")      ; .rodata 0x828b3 = "loadaddr"
4cac: bl   env_set_hex("kernel_addr_r") ; .rodata 0x828bc = "kernel_addr_r"
4cb4: mov  w0, #0x16                    ; 22
4cb8: bl   berlna_diag_state
```

I resolved the strings by reading `.rodata` at file offset `0x54000 + (va − 0x53000)`.

**Verified:** the production ELF has the same pattern:

```
4230: bl   lmb_alloc_mem
4234: cbnz w0, 0x4464
4238: mov  w20, #-0xc
```

The defect is not diagnostic-only, and the framebuffer code is not involved.

### Could the displayed 21 be stale?

| Alternative | Assessment |
|---|---|
| Execution went past 22, but the state-22 write failed silently | For that path, `lmb_alloc_mem` must have returned **nonzero** (a real allocation failure), both `env_set_hex` calls must have succeeded, the state-22 write must have failed validation, and every later write (23–32) must also have failed. The full-screen green stage-2 beacon must have failed too, even though it uses the same validation that already worked for white. I consider this implausible. |
| A hang or exception inside `lmb_alloc_mem()` itself | Also leaves 21 on screen, so the beacon cannot tell it apart from the defect. `_lmb_alloc_base()` terminates: its candidate base strictly decreases. The same allocator runs on every upstream Qualcomm board through the same call. And the reversed check forces a hang even when the allocator works. **The fix is needed under either explanation.** |
| Cache or visibility artifact | `berlna_diag_bands()` calls `flush_dcache_range()` after each write. State 21 itself is a post-MMU write that became visible, so later writes through the same function would also be visible. |

**Conclusion (high confidence):** state 21 is the true last state. The stop is the `return -ENOMEM`
at `0x4a48`. It is reached because the first allocation **succeeded**.

---

## 3. Answers to the investigation questions

### 3.1 `lmb_alloc()` semantics (Verified, `lib/lmb.c`)

- **Return value:** `lmb_alloc_mem()` returns 0 on success. A zero `size` returns 0 without touching
  `*addr`. A NULL `addr` returns `-EINVAL`. `_lmb_alloc_base()` returns −1 on failure.
  `_lmb_alloc_addr()` returns `-EFAULT` (outside the banks), `-EINVAL` (spans regions) or `-EEXIST`
  (from `lmb_reserve` on an overlap with a reservation that has different flags or is not
  `LMB_NONE`).
- **Allocation:** `LMB_MEM_ALLOC_ANY` sets `*addr = LMB_ALLOC_ANYWHERE`, which is **0**. It then
  searches the available banks from the highest down. The candidate is
  `ALIGN_DOWN(bank_end − size, 2 MiB)`, and it steps below each overlapping used region.
- **Flags:** `LMB_NONE` everywhere in `board_late_init()`. The allocation overlap check passes
  `alloc=true`, so any overlap with any used region is rejected.
- **Upstream quirk:** if `lmb_add_region_flags()` fails (`alist` growth failure), `_lmb_alloc_base()`
  executes `return 0` **without writing `*addr`**. The caller then sees success with `addr == 0`.
  This is unlikely with a 256 MiB heap, but the proposed helper rejects it.
- **Sizes requested (`CONFIG_FASTBOOT=n`, `CONFIG_OF_LIBFDT_OVERLAY=n`):** 128 MiB + 128 MiB + 64 MiB
  + 4 MiB + 4 MiB + 2 MiB, all 2 MiB aligned, 330 MiB in total.

### 3.2 DRAM, reservations and contiguous space

From the memory-contract model run against the private live ABL FDT (Verified as model output; the
addresses are approximate, see 3.3):

- **Banks:** three banks, `0x1f9700000` bytes in total (about 7.9 GiB). Bank 3 is
  `0x180000000 + 0x100000000`.
- **Reservations:** 26 fixed ABL reservations, the ABL initrd at `0xaf2a9000 + 0xd55f56`, and splash
  at `0xe1000000 + 0x2300000`. All of them are in the lower banks.
- **U-Boot:** relocates to the top of bank 3, roughly 282 MiB below `0x280000000`.
- **Free space:** more than 3.5 GiB contiguous below U-Boot in bank 3. The 330 MiB request cannot
  fail from fragmentation, alignment or exhaustion.

Hardware also verifies two things by execution. Reaching state 21 means both `LMB_MEM_ALLOC_ADDR`
reservations (ABL FDT and initrd) **succeeded**. So on this boot neither region overlaps:

- any control-DTB carve-out, or
- the LMB U-Boot region `[start_addr_sp − CONFIG_STACK_SIZE, initial_relocaddr)`.

`lmb_reserve()` would have returned `-EEXIST` (flags differ) and the fatal beacon 56/57 would have
been shown. That rules out the "ABL FDT/initrd LMB conflict" that Phase 5F ranked for this stage.

### 3.3 Does the host model reproduce U-Boot's LMB?

- **Placement logic:** the model's top-down, 2 MiB-aligned search matches `_lmb_alloc_base()`
  (Verified by reading both).
- **What it is:** a **placement** model. Its `lmb_alloc()` raises on failure and returns
  `(base, free)`; it never models the C return-code contract, so it **cannot detect this defect by
  design**. Its PASS was read as evidence that `board_late_init()` works. It is not.
- **U-Boot window:** the model uses a heuristic, `image_size + SYS_MALLOC_LEN + STACK_SIZE + 8 MiB`.
  The real code reserves `[gd->start_addr_sp − CONFIG_STACK_SIZE, gd->initial_relocaddr)` in
  `lmb_reserve_uboot_region()`. The heuristic is conservative, so its concrete addresses
  (`loadaddr=0x266400000`, …) are probably a few MiB lower than the real ones (**Assumption**). Treat
  them as indicative, not exact.
- **Not modeled:** the upstream `return 0` quirk.

### 3.4 Fragmentation, bad addresses, duplicates, overflow, alignment, order or flags?

None of these causes the stop. The allocation **succeeds**, and the caller treats success as failure.

- **Duplicates:** there is no duplicate reservation. The re-reservation of the initrd in `abl_fit`
  (`LMB_NONE` over `LMB_NONE`) is accepted by `lmb_overlap_checks(alloc=false)` and merged by
  `lmb_resize_regions()`, so it does not fail later (Verified).
- **Overflow:** the only overflow-sensitive range arithmetic in this path is in
  `qcom_range_in_dram()`, which already checks for overflow.

### 3.5 Can `env_set_hex("loadaddr" / "kernel_addr_r")` fail or hang?

Not on the observed path: in the binary they are **only reached when `lmb_alloc_mem` fails**.

After the fix, `env_set_hex()` is `sprintf("%lx")` + `env_set()` into the hash table. That table was
initialized by `initr_env()`, already passed at state 16. The `loadaddr` callback (`on_loadaddr`,
`boot/image-board.c:109`) only parses the value. `ENV_FLAGS_LIST_STATIC` and `ENV_CALLBACK_LIST_STATIC`
are empty. No hang path was found (Verified source).

### 3.6 Does the diagnostic framebuffer cause a side effect?

No, for three reasons:

- The production binary, which has no beacon code, contains the same reversed branch (Verified).
- The splash region is a reserved carve-out (model PASS: "splash covered by a reserved region"), so
  LMB can never hand it out.
- The beacon touches neither LMB nor the environment.

Its only cost is time: about 10 MiB written and flushed per state.

### 3.7 Upstream and other Snapdragon phones

Upstream `mach-snapdragon/board.c` and `mach-apple/board.c` (v2026.10) use
`status |= !lmb_alloc(...) ? env_set_hex(...) : 1;`. That is correct, and a failure there only
produces a warning. Every upstream Qualcomm phone (SDM845, SM8x50, QCM6490/SC7280 family, …) runs this
allocation sequence at every boot, which is evidence that the allocator works on Snapdragon. The
regression is specific to this project.

### 3.8 Binary review

See section 2. The compiled code is a direct translation of the source. No compiler or relocation
artifact is involved.

### 3.9 Other findings DeepSeek missed

1. **Relocation guard window misses the stack (secondary; safety hardening).** `board_check_relocation()`
   checks `[gd->start_addr_sp, gd->ram_top)`. After relocation, `crt0_64.S` sets `sp = gd->start_addr_sp`
   and the stack grows **down**, below that window, so the guard does not cover it. LMB covers 16 MiB
   below it (`CONFIG_STACK_SIZE=0x1000000`).
   - On this device, state 21 proves after the fact that the ABL FDT/initrd do not sit there.
     Matching the guard to LMB's range (`start_addr_sp − CONFIG_STACK_SIZE`) closes the gap without
     weakening anything.
   - Not the cause of the stop.
2. **`hang()` never resets.** The config comment says "A U-Boot panic resets the phone". That holds
   only for `panic()`. Every `INITCALL` failure ends in `hang()`, an endless loop. Every
   pre-`main_loop` failure therefore needs a forced reset, and the 300 s `bootretry` reset only
   protects failures inside `bootcmd`. This should be documented in the recovery and risk docs.
3. **QEMU never ran this code.** `scripts/build-bootloader.sh` gives the QEMU variant fixed
   `kernel_addr_r`/`fdt_addr_r`/`ramdisk_addr_r` because qemu-arm has no Snapdragon
   `board_late_init()`. The hardened code therefore had **zero execution coverage** before hardware.
4. **A regression test pinned the buggy text.** `tests/phase4-regressions.py::test_fail_closed_patch_keeps_its_guards`
   checks only that the string `"return -ENOMEM"` is present.

---

## 4. Incorrect assumptions in earlier phases

| Phase | Assumption | Reality |
|---|---|---|
| 4.5 / `e5bcbd1` | `!lmb_alloc()` means "allocation failed" | It means "allocation succeeded" under the current LMB API |
| 5C review / sign-off | Hardened `board_late_init()` reviewed as correct | Reversed control flow was not checked against the callee's return contract |
| 4.x validation | QEMU chainload PASS covers the boot path | It skips Snapdragon `board_late_init()` entirely |
| 4.5 memory contract | PASS proves `board_late_init()` places buffers correctly | It proves placement is *feasible*, not that the C code uses it; the U-Boot window is a heuristic |
| Config comment | A U-Boot failure resets the phone | `INITCALL` → `hang()` loops forever; only `panic()` resets |
| 5D | Hypotheses H1–H6 (ABL never jumped, relocation, …) | All three boots are explained by one defect; no ABL/relocation hypothesis is needed |
| 5F ranking | Rank 1 `initr_dm`/cmd-db; LMB stop would be an overlap (`-EEXIST`/`-EFAULT`) | DM, of_live, MMU and relocation all passed (states 4–19). The ABL reservations succeeded (state 21). The stop is the reversed branch. |

The Phase 5F claims about what passed are **confirmed by execution**: relocation, MMU and caches,
malloc, `of_live`, DM bind and probe (including `cmd_db_bind`), `board_init`, `initr_lmb`, env, stdio,
console, and both ABL LMB reservations. Without a serial log, the only evidence is the strictly
ordered beacons.

---

## 5. Proposed minimal code change (as proposed; see the status note for the implemented form)

Replace the reversed macro with one checked helper. This keeps every fail-closed property:

- no address is published unless LMB reserved it;
- every failure is still fatal;
- the address is checked against the ABL banks, and the upstream `return 0` quirk is caught.

```c
-#define lmb_alloc(size, addr) lmb_alloc_mem(LMB_MEM_ALLOC_ANY, SZ_2M, addr, size, LMB_NONE)
+/*
+ * Reserve @size bytes (2 MiB aligned) with LMB and publish the base in @var.
+ * lmb_alloc_mem() returns 0 on success. Upstream _lmb_alloc_base() can also
+ * return 0 without writing *addr if recording the region fails, leaving
+ * LMB_ALLOC_ANYWHERE (0), so the result is checked as well.
+ */
+static int qcom_alloc_env(const char *var, phys_size_t size, phys_addr_t *out)
+{
+	phys_addr_t addr = LMB_ALLOC_ANYWHERE;
+	int ret;
+
+	ret = lmb_alloc_mem(LMB_MEM_ALLOC_ANY, SZ_2M, &addr, size, LMB_NONE);
+	if (ret)
+		return ret;
+	if (addr == LMB_ALLOC_ANYWHERE || !IS_ALIGNED(addr, SZ_2M) ||
+	    !qcom_range_in_dram(addr, size))
+		return -EFAULT;
+	ret = env_set_hex(var, addr);
+	if (ret)
+		return ret;
+	if (out)
+		*out = addr;
+	return 0;
+}
```

`qcom_range_in_dram()` must be defined above this helper. It already is in the patched file.

```c
-	if (!lmb_alloc(SZ_128M, &addr) || env_set_hex("loadaddr", addr))
-		return -ENOMEM;
-	if (env_set_hex("kernel_addr_r", addr))
-		return -ENOMEM;
-	if (!lmb_alloc(SZ_128M, &addr) ||
-	    env_set_hex("ramdisk_addr_r", addr))
-		return -ENOMEM;
-	if (!lmb_alloc(KERNEL_COMP_SIZE, &addr) ||
-	    env_set_hex("kernel_comp_addr_r", addr))
-		return -ENOMEM;
-	if (env_set_hex("kernel_comp_size", KERNEL_COMP_SIZE))
-		return -ENOMEM;
-	if (!lmb_alloc(SZ_4M, &addr) || env_set_hex("scriptaddr", addr))
-		return -ENOMEM;
-	if (!lmb_alloc(SZ_4M, &addr) || env_set_hex("pxefile_addr_r", addr))
-		return -ENOMEM;
+	if (qcom_alloc_env("loadaddr", SZ_128M, &addr) ||
+	    env_set_hex("kernel_addr_r", addr))
+		return -ENOMEM;
+	if (qcom_alloc_env("ramdisk_addr_r", SZ_128M, NULL) ||
+	    qcom_alloc_env("kernel_comp_addr_r", KERNEL_COMP_SIZE, NULL) ||
+	    env_set_hex("kernel_comp_size", KERNEL_COMP_SIZE) ||
+	    qcom_alloc_env("scriptaddr", SZ_4M, NULL) ||
+	    qcom_alloc_env("pxefile_addr_r", SZ_4M, NULL))
+		return -ENOMEM;
 
 	if (IS_ENABLED(CONFIG_FASTBOOT)) {
-		if (!lmb_alloc(FASTBOOT_BUF_SIZE, &addr) ||
-		    env_set_hex("fastboot_addr_r", addr))
+		if (qcom_alloc_env("fastboot_addr_r", FASTBOOT_BUF_SIZE, &addr) ||
+		    env_set_hex("loadaddr", addr))
 			return -ENOMEM;
-		...
-		if (env_set_hex("loadaddr", addr))
-			return -ENOMEM;
 	}
 
-	if (!lmb_alloc(SZ_2M, &fdt_addr) ||
-	    env_set_hex("fdt_addr_r", fdt_addr))
+	if (qcom_alloc_env("fdt_addr_r", SZ_2M, &fdt_addr))
 		return -ENOMEM;
 
 	if (IS_ENABLED(CONFIG_OF_LIBFDT_OVERLAY)) {
-		if (!lmb_alloc(SZ_1M, &addr) ||
-		    env_set_hex("fdtoverlay_addr_r", addr))
+		if (qcom_alloc_env("fdtoverlay_addr_r", SZ_1M, NULL))
 			return -ENOMEM;
 	}
```

Notes:

- **Even smaller variant:** delete the `!` at the eight call sites. It fixes the hang, but it lacks the
  `addr` check and leaves the misleading macro for the next editor. I recommend the helper.
- **Diagnostic patch 0006:** its `board_late_init()` hunks must be regenerated on top. If one fatal
  code is wanted, a single `BERLNA_DIAG_FATAL_LATE_ALLOC` inside the helper's failure path is
  enough (implemented as 48, `110000`). No new state codes are needed.
- **Optional, separate commit:** extend the `board_check_relocation()` window bottom to
  `gd->start_addr_sp − CONFIG_STACK_SIZE`, matching `lmb_reserve_uboot_region()` (section 3.9 item 1).
  This only adds rejection cases. It is not needed to clear the current stop.
- **Rebuild scope:** U-Boot only, production and diagnostic. Kernel, DTB, initramfs and the FIT
  payload are unchanged; `payload.itb` must stay `6d10bfa1…f498`. The production U-Boot hash
  **will** change from `ee646469…`, which is expected.

---

## 6. Safety implications

**What does not change:**

- No guard is bypassed or weakened. The helper is stricter than before: it adds an `addr`, alignment
  and DRAM-bank check, and catches the upstream success-without-address quirk.
- Allocation still fails closed. A real failure still returns `-ENOMEM`, and the `INITCALL` still
  hangs.
- The ABL FDT/initrd reservations, relocation guards, carve-out handling and `abl_fit` are untouched.

**New exposure after the fix:** U-Boot runs past `board_late_init()` for the first time on hardware:

- `configure_env`
- `EVT_LAST_STAGE_INIT`
- `main_loop`
- `bootcmd` → `abl_fit` (`memmove` of the FIT into an LMB buffer)
- `iminfo` / `imxtract` (gunzip into `kernel_addr_r`)
- `booti`, then Linux

This code has run in QEMU but never on SM7325. All of it is RAM-only, and the config still excludes
storage, fastboot, EFI and capsule paths.

**Failure behaviour after the fix:**

- If `bootcmd` fails, `berlna_fail` starts USB ACM and `bootretry` resets after 300 s.
- An `INITCALL` failure or a hang still needs a forced reset (`hang()` never resets).

The residual risks recorded in Phase 5F (no blankflash, exact stock boot missing, HAB trust,
one-way 17-12) are unchanged. **Recovery readiness stays NO-GO.**

---

## 7. Validation strategy (host-only, before any owner decision)

1. **Source regression.** Fail `tests/phase4-regressions.py` if any added (`+`) line in the
   `bootloader/patches/` files contains `!lmb_alloc(`. Replace the `"return -ENOMEM"` text check with
   a check that `qcom_alloc_env` exists and that every `lmb_alloc_mem` result is compared non-negated.
2. **Binary regression.** In `scripts/validate-chainload.sh`, disassemble `board_late_init` in both
   ELFs with `llvm-objdump` (present on the host; `aarch64-linux-gnu-objdump` is not). After each
   `bl lmb_alloc_mem` / `bl qcom_alloc_env`, assert that the **zero** path reaches `env_set_hex`
   before any `mov w?, #-0xc` return. Also assert that `board_late_init` calls `env_set_hex` for each
   expected variable.
3. **Execution coverage (closes the QEMU blind spot).**
   - Move the helper and allocation sequence into a repo-owned header (for example
     `bootloader/include/berlna_lmb.h`, copied into the tree like `berlna_fb.h`).
   - Call it from an emulation-only `board_late_init` for `qemu_arm64`.
   - Remove the fixed `kernel_addr_r`/`fdt_addr_r`/`ramdisk_addr_r` lines from the QEMU env.
   - The existing QEMU cases (good/ablfdt/wrongdesc/badhash/truncated) then only pass if the real
     `lib/lmb.c` return values are handled correctly.
   - Add one negative case (for example an emulation-only oversized request) that must stop before
     `bootcmd`.
4. **Model correction (optional).** Make `memory_contract.py` reserve
   `[start_addr_sp − STACK_SIZE, initial_relocaddr)` as `lmb_reserve_uboot_region()` does. Label its
   addresses as approximate unless `start_addr_sp` is derived exactly. Document that it is a
   placement model, not a control-flow check.
5. **Rebuild and reproduce.**
   - Run `scripts/build-bootloader.sh all` (0 warnings) and `package-chainload.sh` twice (identical
     hashes).
   - Payload FIT and DTB hashes must be unchanged.
   - Run the full `validate-chainload.sh`, Python tests, DTB checks, privacy scan and CI.
6. **Independent review.** Codex or another reviewer checks the diff, the regenerated 0006 and the
   disassembly assertion before the owner decides anything.

**Predicted outcome of a fixed diagnostic image** (a falsifiable prediction, not a blind experiment):

| Observation | Meaning |
|---|---|
| 22 … 30, 31, 32, then solid green | Fix confirmed; `bootcmd` reached. Then light or dark gray for later FIT stages, or the USB ACM `18d1:4ee0` failure console. |
| Still 21 | `lmb_alloc_mem()` itself hangs or faults: new information that the current image cannot provide |
| 48 (`110000`) | A real allocation or validation failure |
| 23–29 stuck | A later allocation or `env_set_hex` |

---

## 8. Confidence

| Claim | Label | Confidence |
|---|---|---|
| `board_late_init()` returns `-ENOMEM` whenever the first allocation succeeds, in both production and diagnostic binaries | **Verified** (source `board.c` with patch 0004; disassembly at `0x4a40`–`0x4a48` diag and `0x4230`–`0x4238` prod) | Certain |
| That return hangs the boot with no reset | **Verified** (`include/initcall.h`, `lib/hang.c`) | Certain |
| This is why boot 3 stopped at 21 | Strongly supported (exact match). The only alternative is a hang inside `lmb_alloc_mem` itself, which the fix also exposes. | High |
| The same defect stopped boots 1 and 2 | **Assumption**, consistent with the coarser evidence | High |
| Allocations themselves succeed on this device | Assumption (more than 3.5 GiB contiguous free in model; upstream boards use the same path) | High |
| After the fix, the boot reaches Linux | Unknown: `abl_fit` → `booti` → Linux are unexercised on hardware | Not assessed |

---

## 9. Is the fix sufficient for a fourth temporary boot?

**Technically:** yes, with conditions. The fix removes the single verified blocker between state 21
and `bootcmd`, and it makes a specific, falsifiable prediction (section 7). A fourth boot would
therefore test a hypothesis rather than be another blind experiment. That holds only for a
**RAM-only `fastboot boot` of a rebuilt diagnostic image**, and only after validation steps 1–6 pass.

**Not sufficient to claim** that Linux will boot. Everything after `bootcmd` is unproven on SM7325.

**Authorization is not mine to give.** AGENTS.md requires:

- an independent review of the exact new image hash;
- fresh written owner approval for that one operation and artifact.

Recovery readiness remains **NO-GO**; that is an owner risk decision, unchanged by this report. Do
not flash anything and do not change slots. The fix must not loosen any memory guard, and it does not.
