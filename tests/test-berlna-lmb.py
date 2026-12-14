#!/usr/bin/env python3
"""Host tests for bootloader/include/berlna_lmb.h (Phase 5G).

The header is the one implementation of the board_late_init() load-address
allocation used by the Snapdragon board and the QEMU harness. This compiles it
with the host compiler against mocked lmb_alloc_mem()/env_set_hex()
primitives. The mocks follow U-Boot's contract: 0 on success, negative errno
on failure.
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ROOT / "bootloader/include"
CC = shutil.which("cc") or shutil.which("gcc")

C_TEST = r"""
#include <stdio.h>
#include <string.h>

static int fails;
#define CHECK(x) do { \
    if (!(x)) { \
        printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
        fails++; \
    } \
} while (0)

/* --- mocks with the U-Boot contract: 0 = success ------------------------- */
enum mode { OK, FAIL_RET, POS_RET, ZERO_ADDR, MISALIGNED, OUT_OF_BANK, OVERFLOW };
static enum mode mode;
static int fail_at;          /* 1-based allocation index that misbehaves */
static int env_fail_at;      /* 1-based env_set_hex index that fails */
static int allocs, envs, progress_n;
static unsigned long long top;
static unsigned long long sizes[16];
static char env_names[32][32];
static unsigned long long env_vals[32];
static unsigned int progress[32];

static int berlna_lmb_alloc_any(unsigned long long size,
                                unsigned long long align,
                                unsigned long long *addr)
{
    allocs++;
    sizes[allocs - 1] = size;
    if (align != 0x200000ULL)
        return -22;
    if (allocs == fail_at) {
        switch (mode) {
        case FAIL_RET: return -1;          /* _lmb_alloc_base() failure */
        case POS_RET: return 1;
        case ZERO_ADDR: return 0;          /* upstream quirk: *addr untouched */
        case MISALIGNED: *addr = 0x200001000ULL; return 0;
        case OUT_OF_BANK: *addr = 0x300000000ULL; return 0;
        case OVERFLOW: *addr = ~0ULL & ~0x1fffffULL; return 0;
        default: break;
        }
    }
    top = (top - size) & ~(align - 1);
    *addr = top;
    return 0;
}

static int berlna_lmb_set_hex(const char *var, unsigned long long value)
{
    envs++;
    if (envs == env_fail_at)
        return -12;
    snprintf(env_names[envs - 1], sizeof(env_names[0]), "%s", var);
    env_vals[envs - 1] = value;
    return 0;
}

static int berlna_lmb_range_ok(unsigned long long base, unsigned long long size)
{
    /* berlna bank 3 */
    return base >= 0x180000000ULL && base < 0x280000000ULL &&
           size <= 0x280000000ULL - base;
}

static void berlna_lmb_progress(unsigned int state)
{
    progress[progress_n++] = state;
}

#include "berlna_lmb.h"
#include "berlna_diag.h"

_Static_assert(BERLNA_LMB_STATE_LOADADDR == BERLNA_DIAG_STATE_LOADADDR_DONE, "22");
_Static_assert(BERLNA_LMB_STATE_RAMDISK == BERLNA_DIAG_STATE_RAMDISK_DONE, "23");
_Static_assert(BERLNA_LMB_STATE_KERNEL_COMP == BERLNA_DIAG_STATE_KERNEL_COMP_DONE, "24");
_Static_assert(BERLNA_LMB_STATE_SCRIPTADDR == BERLNA_DIAG_STATE_SCRIPTADDR_DONE, "25");
_Static_assert(BERLNA_LMB_STATE_PXEFILE == BERLNA_DIAG_STATE_PXEFILE_DONE, "26");
_Static_assert(BERLNA_LMB_STATE_FASTBOOT == BERLNA_DIAG_STATE_FASTBOOT_DONE, "27");
_Static_assert(BERLNA_LMB_STATE_FDT_ADDR == BERLNA_DIAG_STATE_FDT_ADDR_DONE, "28");
_Static_assert(BERLNA_LMB_STATE_OVERLAY == BERLNA_DIAG_STATE_OVERLAY_DONE, "29");

static void reset(enum mode m, int at, int env_at)
{
    mode = m; fail_at = at; env_fail_at = env_at;
    allocs = envs = progress_n = 0;
    top = 0x26e000000ULL;   /* below a modelled U-Boot window in bank 3 */
    memset(env_names, 0, sizeof(env_names));
    memset(sizes, 0, sizeof(sizes));
}

static int env_index(const char *name)
{
    for (int i = 0; i < envs; i++)
        if (!strcmp(env_names[i], name))
            return i;
    return -1;
}

int main(void)
{
    unsigned long long fdt = 0;
    int ret;

    /* 1. Every allocation succeeds (lmb_alloc_mem() == 0): all published. */
    reset(OK, 0, 0);
    ret = berlna_alloc_load_addrs(0, 0, 0, &fdt);
    CHECK(ret == 0);
    CHECK(allocs == 6);
    CHECK(sizes[0] == 0x8000000ULL && sizes[1] == 0x8000000ULL &&
          sizes[2] == 0x4000000ULL && sizes[3] == 0x400000ULL &&
          sizes[4] == 0x400000ULL && sizes[5] == 0x200000ULL);
    CHECK(envs == 8);
    {
        static const char *order[] = { "loadaddr", "kernel_addr_r",
            "ramdisk_addr_r", "kernel_comp_addr_r", "kernel_comp_size",
            "scriptaddr", "pxefile_addr_r", "fdt_addr_r" };
        for (int i = 0; i < 8; i++)
            CHECK(!strcmp(env_names[i], order[i]));
    }
    CHECK(env_vals[0] == env_vals[1]);                 /* loadaddr == kernel_addr_r */
    CHECK(env_vals[4] == 0x4000000ULL);                /* kernel_comp_size */
    CHECK(fdt == env_vals[7] && fdt && !(fdt & 0x1fffff));
    for (int i = 0; i < envs; i++)
        if (i != 4)
            CHECK(env_vals[i] && !(env_vals[i] & 0x1fffffULL));
    CHECK(progress_n == 7);
    {
        static const unsigned int want[] = { 22, 23, 24, 25, 26, 28, 29 };
        for (int i = 0; i < 7; i++)
            CHECK(progress[i] == want[i]);
    }

    /* 2. A real failure (-1) at each step stops at once, publishing nothing for it. */
    static const char *vars[] = { "loadaddr", "ramdisk_addr_r", "kernel_comp_addr_r",
                                  "scriptaddr", "pxefile_addr_r", "fdt_addr_r" };
    for (int at = 1; at <= 6; at++) {
        reset(FAIL_RET, at, 0);
        fdt = 0;
        ret = berlna_alloc_load_addrs(0, 0, 0, &fdt);
        CHECK(ret < 0);
        CHECK(allocs == at);                            /* nothing after the failure */
        CHECK(env_index(vars[at - 1]) < 0);
        CHECK(fdt == 0);
    }

    /* 3. Positive return, the 0-without-address quirk, misaligned, out of bank
     *    and overflowing addresses are rejected before publishing. */
    {
        static const enum mode bad[] = { POS_RET, ZERO_ADDR, MISALIGNED,
                                         OUT_OF_BANK, OVERFLOW };
        for (unsigned int i = 0; i < sizeof(bad) / sizeof(bad[0]); i++) {
            reset(bad[i], 1, 0);
            ret = berlna_alloc_load_addrs(0, 0, 0, &fdt);
            CHECK(ret < 0);
            CHECK(envs == 0);
            CHECK(allocs == 1);
            CHECK(progress_n == 0);
        }
        reset(ZERO_ADDR, 1, 0);
        CHECK(berlna_alloc_load_addrs(0, 0, 0, &fdt) == -BERLNA_LMB_EFAULT);
        reset(POS_RET, 1, 0);
        CHECK(berlna_alloc_load_addrs(0, 0, 0, &fdt) == -BERLNA_LMB_ENOMEM);
    }

    /* 4. env_set_hex() failure stops the sequence. */
    for (int at = 1; at <= 8; at++) {
        reset(OK, 0, at);
        ret = berlna_alloc_load_addrs(0, 0, 0, &fdt);
        CHECK(ret < 0);
        CHECK(envs == at);
    }

    /* 5. Zero size is rejected without touching LMB (lmb_alloc_mem() would
     *    return 0 without allocating). */
    reset(OK, 0, 0);
    CHECK(berlna_alloc_env("x", 0, &fdt) == -BERLNA_LMB_EINVAL);
    CHECK(allocs == 0);
    reset(OK, 0, 0);
    CHECK(berlna_alloc_load_addrs(1, 0, 0, &fdt) == -BERLNA_LMB_EINVAL);

    /* 6. Fastboot and overlay variants keep the upstream layout. */
    reset(OK, 0, 0);
    ret = berlna_alloc_load_addrs(1, 0x1000000ULL, 1, &fdt);
    CHECK(ret == 0);
    CHECK(allocs == 8);
    CHECK(env_index("fastboot_addr_r") >= 0 && env_index("fdtoverlay_addr_r") >= 0);
    CHECK(env_index("fastboot_addr_r") == 7);
    CHECK(!strcmp(env_names[8], "loadaddr"));                      /* loadaddr override */
    CHECK(env_vals[8] == env_vals[7]);
    CHECK(progress_n == 8 && progress[5] == 27);

    printf("%s\n", fails ? "FAILED" : "OK");
    return fails ? 1 : 0;
}
"""


@unittest.skipUnless(CC, "host C compiler not installed")
class BerlnaLmbTests(unittest.TestCase):
    def test_allocation_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "test.c"
            binary = Path(directory) / "test"
            source.write_text(C_TEST)
            subprocess.run(
                [CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                 "-Wno-unused-parameter",  # berlna_diag.h no-op stubs
                 "-I", str(INCLUDE), "-o", str(binary), str(source)],
                check=True, capture_output=True, text=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_no_inverted_check_in_header(self):
        text = (INCLUDE / "berlna_lmb.h").read_text()
        self.assertNotIn("!berlna_lmb_alloc_any", text)
        self.assertIn("ret = berlna_lmb_alloc_any(size, BERLNA_LMB_ALIGN, &addr);\n\tif (ret)\n", text)


if __name__ == "__main__":
    unittest.main()
