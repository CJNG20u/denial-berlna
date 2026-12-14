#!/usr/bin/env python3
"""Host tests for the Phase 5F diagnostic state/band encoding.

Pins the control DTB framebuffer geometry, the six-band code layout, the state
and fatal code ranges, and compiles the same pure helpers used by the
diagnostic U-Boot build on the host.
"""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / "bootloader/include/berlna_diag.h"
FB_HEADER = ROOT / "bootloader/include/berlna_fb.h"
CC = shutil.which("cc") or shutil.which("gcc")

C_TEST = r"""
#include <stdio.h>
#include "berlna_fb.h"
#include "berlna_diag.h"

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
    struct berlna_fb_range avoid[] = {
        { 0xae000000ULL, 0xc0000ULL },
        { 0xaf2a9000ULL, 0xd55f56ULL },
        { 0x26e5d84a0ULL, 0x11a27b60ULL },
    };

    CHECK(BERLNA_DIAG_BANDS == 6);
    CHECK(BERLNA_DIAG_WIDTH == 1080);
    CHECK(BERLNA_DIAG_HEIGHT == 2460);
    CHECK(BERLNA_DIAG_STRIDE == 4320);
    CHECK(BERLNA_DIAG_BAND_ROWS == 410);
    CHECK(BERLNA_DIAG_FRAME_BYTES == 0xa22880ULL);
    CHECK((unsigned long long)BERLNA_DIAG_WIDTH * 4 == BERLNA_DIAG_STRIDE);
    CHECK((unsigned long long)BERLNA_DIAG_HEIGHT * BERLNA_DIAG_STRIDE ==
          BERLNA_DIAG_FRAME_BYTES);
    CHECK(BERLNA_DIAG_BAND_ROWS * BERLNA_DIAG_BANDS ==
          BERLNA_DIAG_HEIGHT);
    CHECK(!((BERLNA_DIAG_FRAME_BYTES / 4) % BERLNA_DIAG_BANDS));

    /* The first display frame is inside the validated stock splash range. */
    CHECK(berlna_fb_intersect(0xe1000000ULL, 0x2300000ULL,
                              0xe1000000ULL, 0x2400000ULL, &b, &s));
    CHECK(b == 0xe1000000ULL && s == 0x2300000ULL);
    CHECK(BERLNA_DIAG_FRAME_BYTES <= s);
    CHECK(berlna_fb_range_ok(b, BERLNA_DIAG_FRAME_BYTES,
                             banks, 3, avoid, 3));

    /* Bit 5 is the top band; 1 is white and 0 is black. */
    CHECK(berlna_diag_band_word(1, 0) == BERLNA_DIAG_BLACK);
    CHECK(berlna_diag_band_word(1, 5) == BERLNA_DIAG_WHITE);
    CHECK(berlna_diag_band_word(32, 0) == BERLNA_DIAG_WHITE);
    CHECK(berlna_diag_band_word(32, 1) == BERLNA_DIAG_BLACK);
    /* 0x2a = 101010: white, black, white, black, white, black. */
    CHECK(berlna_diag_band_word(0x2a, 0) == BERLNA_DIAG_WHITE);
    CHECK(berlna_diag_band_word(0x2a, 1) == BERLNA_DIAG_BLACK);
    CHECK(berlna_diag_band_word(0x2a, 2) == BERLNA_DIAG_WHITE);
    CHECK(berlna_diag_band_word(0x2a, 3) == BERLNA_DIAG_BLACK);
    CHECK(berlna_diag_band_word(0x2a, 4) == BERLNA_DIAG_WHITE);
    CHECK(berlna_diag_band_word(0x2a, 5) == BERLNA_DIAG_BLACK);

    /* Codes 0 and 63 are reserved; out-of-range bands are black. */
    CHECK(!berlna_diag_code_ok(0));
    CHECK(!berlna_diag_code_ok(63));
    CHECK(!berlna_diag_code_ok(64));
    CHECK(berlna_diag_code_ok(1));
    CHECK(berlna_diag_code_ok(62));
    CHECK(berlna_diag_band_word(1, BERLNA_DIAG_BANDS) == BERLNA_DIAG_BLACK);
    CHECK(berlna_diag_band_word(0, 0) == BERLNA_DIAG_BLACK);

    /* Phase 5H Linux breadcrumbs: 33 = 100001; panic draws magenta 1 bands. */
    CHECK(berlna_diag_band_word_on(33, 0, BERLNA_DIAG_PANIC_ON) == BERLNA_DIAG_PANIC_ON);
    CHECK(berlna_diag_band_word_on(33, 1, BERLNA_DIAG_PANIC_ON) == BERLNA_DIAG_BLACK);
    CHECK(berlna_diag_band_word_on(33, 5, BERLNA_DIAG_PANIC_ON) == BERLNA_DIAG_PANIC_ON);
    CHECK(berlna_diag_band_word_on(33, 5, BERLNA_DIAG_WHITE) == BERLNA_DIAG_WHITE);
    /* Magenta is unchanged by a red/blue swap and differs from every other beacon colour. */
    CHECK(((BERLNA_DIAG_PANIC_ON >> 16) & 0xff) == (BERLNA_DIAG_PANIC_ON & 0xff));
    CHECK(BERLNA_DIAG_PANIC_ON != BERLNA_DIAG_WHITE && BERLNA_DIAG_PANIC_ON != 0xff00ff00u &&
          BERLNA_DIAG_PANIC_ON != 0xaaaaaaaau && BERLNA_DIAG_PANIC_ON != 0x55555555u);
    CHECK(BERLNA_DIAG_LINUX_SETUP_ARCH == 33 && BERLNA_DIAG_LINUX_RUN_INIT == 44);

    return fails ? 1 : 0;
}
"""


class BerlnaDiagTests(unittest.TestCase):
    def test_enums_are_unique_and_in_range(self):
        text = HEADER.read_text()
        values = {}
        for block in ("berlna_diag_state", "berlna_diag_fatal"):
            match = re.search(
                r"enum " + block + r"\s*\{(.*?)\};", text, re.S)
            self.assertIsNotNone(match, block)
            names = re.findall(
                r"\b(BERLNA_DIAG_(?:STATE|FATAL)_[A-Z0-9_]+)\s*=\s*(\d+)",
                match.group(1))
            self.assertTrue(names, block)
            for name, value in names:
                self.assertNotIn(name, values)
                values[name] = int(value)
                if block == "berlna_diag_state":
                    self.assertGreaterEqual(int(value), 1)
                    self.assertLessEqual(int(value), 47)
                else:
                    # 48 is the Phase 5G late-allocation fatal code.
                    self.assertGreaterEqual(int(value), 48)
                    self.assertLessEqual(int(value), 62)
        self.assertEqual(len(values), len(set(values.values())))
        self.assertNotIn(0, values.values())
        self.assertNotIn(63, values.values())
        for required in (
            "BERLNA_DIAG_STATE_MMU_ENTRY",
            "BERLNA_DIAG_STATE_MMU_DONE",
            "BERLNA_DIAG_STATE_DM_SCAN_DONE",
            "BERLNA_DIAG_STATE_LATE_ENTRY",
            "BERLNA_DIAG_STATE_MAIN_LOOP",
            "BERLNA_DIAG_FATAL_GUARD_OUTSIDE_BANK",
            "BERLNA_DIAG_FATAL_GUARD_OVERLAP_FDT",
            "BERLNA_DIAG_FATAL_GUARD_OVERLAP_INITRD",
            "BERLNA_DIAG_FATAL_CMD_DB_MAGIC",
            "BERLNA_DIAG_FATAL_LATE_ALLOC",
        ):
            self.assertIn(required, values)

    def test_linux_breadcrumb_codes(self):
        """Phase 5H: Linux codes are 33-44, consecutive, unique, and disjoint from U-Boot's."""
        text = HEADER.read_text()
        match = re.search(r"enum berlna_diag_linux\s*\{(.*?)\};", text, re.S)
        self.assertIsNotNone(match)
        linux = [int(v) for _, v in re.findall(
            r"\b(BERLNA_DIAG_LINUX_[A-Z0-9_]+)\s*=\s*(\d+)", match.group(1))]
        self.assertEqual(linux, list(range(33, 45)))
        uboot = set()
        for block in ("berlna_diag_state", "berlna_diag_fatal"):
            body = re.search(r"enum " + block + r"\s*\{(.*?)\};", text, re.S).group(1)
            uboot |= {int(v) for v in re.findall(r"=\s*(\d+)", body)}
        self.assertFalse(uboot & set(linux))
        self.assertTrue(all(0 < v < 63 for v in linux))

    @unittest.skipUnless(CC, "host C compiler not installed")
    def test_geometry_and_band_words(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "test.c"
            binary = Path(directory) / "test"
            source.write_text(C_TEST)
            subprocess.run(
                [CC, "-std=c99", "-Wall", "-Wextra",
                 "-I", str(FB_HEADER.parent),
                 "-o", str(binary), str(source)],
                check=True, capture_output=True, text=True)
            result = subprocess.run(
                [str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0,
                             result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
