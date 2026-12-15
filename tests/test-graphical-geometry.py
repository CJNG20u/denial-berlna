#!/usr/bin/env python3
"""Offline regression checks for the QEMU GTK client geometry gate."""
import runpy
import unittest
import tempfile
from pathlib import Path

runner = Path(__file__).resolve().parents[1] / "emulation/run-graphical-test.py"
module = runpy.run_path(str(runner))
client_fits = module["client_fits"]
entry_target = module["entry_target"]

BOUNDS = "xdg_toplevel#37.configure_bounds(262, 565)\n"
CONTENT = "xdg_surface#36.set_window_geometry(20, 20, 300, 252)\n"


class GeometryTests(unittest.TestCase):
    def test_focus_edges(self):
        with tempfile.TemporaryDirectory() as folder:
            shot = Path(folder) / "entry.ppm"
            white = bytes((250, 250, 250))
            blue = bytes((117, 163, 210))
            for margin in (0, 10):
                border = white * margin + blue * (100 - 2 * margin) + white * margin
                pixels = b"".join(border if y in (50, 60) else white * 100 for y in range(100))
                shot.write_bytes(b"P6\n100 100\n255\n" + pixels)
                self.assertEqual(entry_target(shot), (0.55, margin > 0))
            shot.write_bytes(b"P6\n100 100\n255\n" + white * 10000)
            with self.assertRaises(ValueError):
                entry_target(shot)

    def test_clipped_mobile_default(self):
        self.assertFalse(client_fits(BOUNDS + CONTENT))

    def test_shadows_excluded(self):
        self.assertTrue(client_fits(BOUNDS.replace("262", "300") + CONTENT))

    def test_height_limit(self):
        self.assertFalse(client_fits(BOUNDS.replace("262, 565", "393, 251") + CONTENT))

    def test_last_geometry(self):
        smaller = CONTENT.replace("300", "260")
        self.assertTrue(client_fits(BOUNDS + CONTENT + smaller))
        self.assertFalse(client_fits(BOUNDS + smaller + CONTENT))

    def test_missing_or_empty(self):
        for trace in ("", BOUNDS, CONTENT, BOUNDS + CONTENT.replace("300", "0")):
            self.assertFalse(client_fits(trace))


if __name__ == "__main__":
    unittest.main()
