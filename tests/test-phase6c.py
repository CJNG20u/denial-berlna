"""Private stock, immutable public sources and scratch paths are supplied by check-phase6c.sh."""
import copy
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/host"))
import phase6c as c

stock, lineage, perpetua, work = map(Path, sys.argv[1:5])
raw = c.gate.read_regular_file(stock)
public = c.source(lineage, c.LINEAGE, c.PUBLIC)
streams = c.stock(raw, public)
nodes = c.gate.flatten(c.gate.Fdt((work / "fixture.dtb").read_bytes()).root)


class TestPanel(unittest.TestCase):
    def test_trace(self):
        trace = subprocess.check_output([work / "trace"])
        self.assertTrue(trace == streams["on"] + streams["off"], "mock trace differs")

    def test_header_and_waits(self):
        on, off = (c.parse(streams[k], k) for k in ("on", "off"))
        self.assertEqual([x[0] for x in on], [41]*30 + [21]*11 + [57, 21, 21, 5, 5])
        self.assertEqual([x[4] for x in on], [0]*44 + [80, 0])
        self.assertEqual([(x[0], x[-1][0], x[4]) for x in on[-2:] + off],
                         [(5, 17, 80), (5, 41, 0), (5, 40, 16), (5, 16, 70)])

    def test_every_truncation_and_byte(self):
        for kind, data in streams.items():
            for i in range(len(data)):
                with self.assertRaises(ValueError):
                    c.parse(data[:i], kind)
                with self.assertRaises(ValueError):
                    c.parse(data[:i] + bytes([data[i] ^ 1]) + data[i+1:], kind)
            with self.assertRaises(ValueError):
                c.parse(data + data, kind)
        data = streams["on"]
        with self.assertRaises(ValueError):
            c.parse(data[9:18] + data[:9] + data[18:], "on")

    def test_fixture(self):
        c.fixture(nodes)
        panel = "/dsi/panel@0"
        for path, key, val in [
            (panel, "reg", 1), (panel, "status", b"okay\0"), ("/dsi", "status", b"okay\0"),
            (panel, "reset-gpios", (1, 48, 0)), (panel, "lab-supply", nodes["/negative"]["phandle"]),
            (panel, "l10c-supply", b""), ("/dsi/port/endpoint", "data-lanes", (0, 1, 2)),
            (panel + "/port/endpoint", "remote-endpoint", b""),
        ]:
            changed = copy.deepcopy(nodes)
            if isinstance(val, int):
                val = (val,)
            if isinstance(val, tuple):
                val = b"".join(i.to_bytes(4, "big") for i in val)
            changed[path][key] = val
            with self.assertRaises(ValueError):
                c.fixture(changed)

    def test_timing(self):
        vfp = 60 + 2540 * (144 - 60) // 60
        self.assertEqual(vfp, 3616)
        self.assertEqual((2460 + vfp + 20) * 60, 2540 * 144)
        self.assertEqual(1132 * 6096 * 60, 414040320)
        self.assertEqual(round(414040000 / (1132 * 6096)), 60)
        self.assertEqual(412 * 6096 * 60 // 1000, 150693)

    def test_dsc_link(self):
        self.assertEqual(divmod(1080, 540), (2, 0))
        self.assertEqual(divmod(2460, 20), (123, 0))
        chunk = (540 * 128 + 127) // 128
        self.assertEqual((chunk * 2, 2 // 2, chunk * 2 % 3), (1080, 1, 0))
        # P dsi_adjust_pclk_for_compression, unbonded RGB888 video.
        htotal = (chunk * 2 + 2) // 3 + 52
        pclk = 414040000 * htotal // 1132
        byte = pclk * 24 // (8 * 4)
        self.assertEqual((htotal, pclk, byte, byte * 8), (412, 150693003, 113019752, 904158016))
        self.assertLess(byte, 187500000)
        self.assertGreater(byte * 4, (1080 + 6) * 6096 * 60)
        self.assertGreater(414040000 * 24 // 32, 300000000)  # uncompressed control

    def test_one_mixer(self):
        # P dpu_plane, dpu_core_perf, SC7280. One unscaled XRGB8888 primary.
        pixels = 1080 * 6096 * 60
        self.assertEqual(pixels * 105 // 100, 414771840)
        self.assertLess(pixels * 105 // 100, 506666667)
        self.assertGreater(pixels * 105 // 100, 380000000)
        self.assertTrue(20 <= 24 <= 20 + 3616)  # prefill equals plane BW
        kbps = (pixels * 4 * 120 // 100 + 999) // 1000
        self.assertEqual(kbps, 1896100)
        self.assertLess(kbps, 8800000)
        self.assertEqual((84 * 3 * 2 + 512 + 47 + 539) // 540, 2)
        self.assertEqual(2400 // 2 // 2 - 1, 599)


if __name__ == "__main__":
    if sys.argv[5:] == ["generate"]:
        c.fixture(nodes)
        for name, data in (("commands.h", c.commands(streams)),
                           ("link.h", c.link_helpers(lineage, perpetua)),
                           ("helpers.h", c.helpers(lineage, perpetua))):
            with (work / name).open("x") as out:
                out.write(data)
    else:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
