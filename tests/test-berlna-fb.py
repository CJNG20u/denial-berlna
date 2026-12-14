#!/usr/bin/env python3
"""Host regression tests for bootloader/include/berlna_fb.h.

The same pure C helpers are compiled into the diagnostic U-Boot image, so
this compiles them with the host compiler and exercises the bounds/overlap
logic directly (including the stock berlna splash and negative cases).
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "bootloader/include/berlna_fb.h"
CC = shutil.which("cc") or shutil.which("gcc")

C_TEST = r"""
#include <stdio.h>
#include "berlna_fb.h"

static int fails;
#define CHECK(x) do { \
    if (!(x)) { \
        printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
        fails++; \
    } \
} while (0)

int main(void)
{
    unsigned long long b = 0, s = 0;
    struct berlna_fb_range banks[] = {
        { 0x80000000ULL, 0x39700000ULL },
        { 0xc0000000ULL, 0xc0000000ULL },
        { 0x180000000ULL, 0x100000000ULL },
    };
    struct berlna_fb_range banks_zero[] = {
        { 0, 0 },
        { 0xc0000000ULL, 0xc0000000ULL },
    };
    struct berlna_fb_range avoid[] = {
        { 0xae000000ULL, 0xc0000ULL },     /* ramoops */
        { 0xaf2a9000ULL, 0xd55f56ULL },    /* ABL initrd */
        { 0x26e5d84a0ULL, 0x11a27b60ULL }, /* U-Boot window */
    };
    struct berlna_fb_range avoid_bad[] = {
        { ~0ULL - 0xfffULL, 0x2000ULL },
    };

    /* Intersection of the stock control DTB and live ABL splash. */
    CHECK(berlna_fb_intersect(0xe1000000ULL, 0x2400000ULL,
                              0xe1000000ULL, 0x2300000ULL, &b, &s));
    CHECK(b == 0xe1000000ULL && s == 0x2300000ULL);
    CHECK(!berlna_fb_intersect(0x1000, 0x1000, 0x2000, 0x1000, &b, &s));
    CHECK(!berlna_fb_intersect(0, 0, 0x1000, 0x1000, &b, &s));
    CHECK(!berlna_fb_intersect(~0ULL - 0xfffULL, 0x2000ULL,
                               0, 0x1000, &b, &s));

    /* Stock splash is in bank 1 and avoids all listed ranges. */
    CHECK(berlna_fb_range_ok(0xe1000000ULL, 0x2300000ULL, banks, 3, avoid, 3));
    CHECK(berlna_fb_range_ok(0xe1000000ULL, 0x2300000ULL,
                             banks_zero, 2, avoid, 3));

    /* Overlaps with ramoops, ABL initrd, U-Boot window are rejected. */
    CHECK(!berlna_fb_range_ok(0xaf2a9000ULL, 0x1000, banks, 3, avoid, 3));
    CHECK(!berlna_fb_range_ok(0xae000000ULL, 0x1000, banks, 3, avoid, 3));
    CHECK(!berlna_fb_range_ok(0x26e5d84a0ULL, 0x1000, banks, 3, avoid, 3));
    /* Adjacent to an avoid range is allowed. */
    CHECK(berlna_fb_range_ok(0xaf000000ULL, 0x2a9000ULL,
                             banks, 3, avoid, 3));

    /* Outside a bank, spanning the gap, zero and overflow are rejected. */
    CHECK(!berlna_fb_range_ok(0xb9700000ULL, 0x1000, banks, 3, avoid, 3));
    CHECK(!berlna_fb_range_ok(0xb9600000ULL, 0x1000000, banks, 3, avoid, 3));
    CHECK(!berlna_fb_range_ok(0xe1000000ULL, 0, banks, 3, avoid, 3));
    CHECK(!berlna_fb_range_ok(~0ULL - 0xfffULL, 0x2000ULL,
                              banks, 3, avoid, 3));
    CHECK(!berlna_fb_range_ok(0xe1000000ULL, 0x2300000ULL,
                              banks, 3, avoid_bad, 1));

    return fails ? 1 : 0;
}
"""


@unittest.skipUnless(CC, "host C compiler not installed")
class BerlnaFbTests(unittest.TestCase):
    def test_stock_splash_and_negative_ranges(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "test.c"
            binary = Path(directory) / "test"
            source.write_text(C_TEST)
            subprocess.run(
                [CC, "-std=c99", "-Wall", "-Wextra", "-I", str(HEADER.parent),
                 "-o", str(binary), str(source)],
                check=True, capture_output=True, text=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
