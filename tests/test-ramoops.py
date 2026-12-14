#!/usr/bin/env python3
"""Host-only regression tests for scripts/firmware/ramoops_layout.py."""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "ramoops_layout", ROOT / "scripts/firmware/ramoops_layout.py")
rl = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = rl
SPEC.loader.exec_module(rl)


class RamoopsLayoutTests(unittest.TestCase):
    def test_stock_berlna_layout_matches_proc_iomem(self):
        zones = rl.layout(0xAE000000, 0xC0000, record_size=0x3F800,
                          console_size=0x40000, pmsg_size=0x40000)
        self.assertEqual(zones, [
            ("dmesg(0/1)", 0xAE000000, 0x20000),
            ("dmesg(1/1)", 0xAE020000, 0x20000),
            ("console", 0xAE040000, 0x40000),
            ("pmsg", 0xAE080000, 0x40000),
        ])

    def test_non_power_of_two_sizes_round_down(self):
        self.assertEqual(rl.effective_size(0x3F800), 0x20000)
        self.assertEqual(rl.effective_size(0x40000), 0x40000)
        self.assertEqual(rl.effective_size(0), 0)
        self.assertEqual(rl.effective_size(1), 1)
        self.assertEqual(rl.rounddown_pow2(0x3F800), 0x20000)

    def test_single_dmesg_zone_has_no_index(self):
        zones = rl.layout(0, 0x80000, record_size=0x40000,
                          console_size=0x40000)
        self.assertEqual(zones[0], ("dmesg", 0, 0x40000))
        self.assertEqual(zones[1], ("console", 0x40000, 0x40000))

    def test_explicit_0x20000_record_is_equivalent(self):
        a = rl.layout(0xAE000000, 0xC0000, record_size=0x3F800,
                      console_size=0x40000, pmsg_size=0x40000)
        b = rl.layout(0xAE000000, 0xC0000, record_size=0x20000,
                      console_size=0x40000, pmsg_size=0x40000)
        self.assertEqual(a, b)

    def test_rejects_console_pmsg_overflow(self):
        with self.assertRaises(ValueError):
            rl.layout(0, 0x70000, record_size=0x20000,
                      console_size=0x40000, pmsg_size=0x40000)

    def test_rejects_region_without_room_for_record(self):
        with self.assertRaises(ValueError):
            rl.layout(0, 0x50000, record_size=0x20000,
                      console_size=0x40000, pmsg_size=0x8000)

    def test_rejects_zero_size_and_ftrace(self):
        with self.assertRaises(ValueError):
            rl.layout(0, 0, record_size=0x20000)
        with self.assertRaises(ValueError):
            rl.layout(0, 0x100000, record_size=0x20000,
                      ftrace_size=0x20000)


if __name__ == "__main__":
    unittest.main()
