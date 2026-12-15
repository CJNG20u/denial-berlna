#!/usr/bin/env python3
"""Phase 6A public host regressions. Pass the built artifacts directory."""
import gzip
import json
import os
import struct
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/host"))
import phase6a as gate

SOC = gate.SOC
TLMM = gate.TLMM


class Phase6A(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dtb = gate.read_regular_file(art / "sm7325-motorola-berlna.dtb")
        cls.config = gate.read_regular_file(art / "config-berlna-stage1").decode()
        cls.archive = gate.read_regular_file(art / "initramfs-berlna-stage1.cpio.gz")

    def setUp(self):
        self.nodes = gate.flatten(gate.Fdt(self.dtb).root)

    def test_control(self):
        gate.check_tree(self.nodes, False)
        gate.check_config(self.config)
        gate.expand_archive(self.archive)

    def reject(self, path, key, value, reason):
        old = self.nodes[path]
        self.nodes[path] = dict(old, **{key: value})
        try:
            with self.assertRaisesRegex(ValueError, reason):
                gate.check_tree(self.nodes, False)
        finally:
            self.nodes[path] = old

    def test_off_limits(self):
        for node in ("ufshc@1d84000", "phy@88e8000", "gpu@3d00000", "display-subsystem@ae00000",
                     "geniqup@ac0000/spi@a94000", "efuse@784000"):
            with self.subTest(node=node):
                self.reject(SOC + node, "status", b"okay\0", node)
        self.reject("/chosen/framebuffer@e1000000", "status", b"okay\0", "framebuffer")

    def test_extra_peripheral(self):
        for compat in (b"qcom,pm7325b-spmi-wled", b"qcom,lcdb-pm7325b", b"jedec,ufs-2.0",
                       b"novatek,NVT-ts-spi", b"qcom,sc7280-sdhci"):
            self.nodes[SOC + "extra"] = {"compatible": compat + b"\0"}
            with self.subTest(compat=compat), self.assertRaisesRegex(ValueError, "unapproved peripheral"):
                gate.check_tree(self.nodes, False)

    def test_irq(self):
        self.nodes["/chosen"]["interrupt-parent"] = self.nodes[TLMM]["phandle"]
        self.reject("/chosen", "interrupts", struct.pack(">II", 33, 1), "reserved IRQ")

    def test_protections(self):
        self.reject(SOC + "watchdog@17c10000", "status", b"okay\0", "watchdog")
        self.reject(TLMM, "gpio-reserved-ranges", struct.pack(">II", 48, 4), "TLMM")
        self.reject(SOC + "clock-controller@100000", "protected-clocks", b"", "GCC")

    def test_gpio_users(self):
        for pin in gate.RESERVED:
            with self.subTest(pin=pin):
                value = self.nodes[TLMM]["phandle"] + struct.pack(">II", pin, 0)
                self.reject("/chosen", "reset-gpios", value, "reserved GPIO")
        self.nodes[TLMM + "/hog"] = {"gpio-hog": b"", "gpios": struct.pack(">II", 32, 0)}
        with self.assertRaisesRegex(ValueError, "reserved GPIO hog"):
            gate.check_tree(self.nodes, False)

    def test_states(self):
        ref = struct.pack(">I", 99999)
        state = TLMM + "/fixture"
        self.nodes[state] = {"phandle": ref}
        self.nodes[state + "/mux"] = {"pins": b"gpio52\0gpio53\0"}
        self.nodes["/chosen"]["pinctrl-0"] = ref
        gate.check_tree(self.nodes, False)
        self.reject(state + "/mux", "pins", b"gpio52\0gpio56\0", "reserved pinctrl")

    def test_usb_and_shared_rail(self):
        self.reject(SOC + "usb@a600000", "dr_mode", b"host\0", "ACM")
        self.reject(SOC + "phy@88e3000", "vdda-pll-supply", b"", "vdda-pll")
        self.reject(SOC + "rsc@18200000/regulators-1/ldo10", "regulator-max-microvolt",
                    struct.pack(">I", 900000), "vdda-pll")

    def test_required_gpu_links(self):
        self.reject(SOC + "clock-controller@3d90000", "clocks", b"", "GPUCC parents")
        self.reject(SOC + "gpu@3d00000", "qcom,gmu", b"", "GMU")
        self.reject(SOC + "gpu@3d00000/zap-shader", "memory-region", b"", "ZAP")
        self.reject(SOC + "gmu@3d6a000", "power-domains", b"", "GPU power")
        self.reject(SOC + "gmu@3d6a000", "iommus", b"", "Adreno SMMU")
        self.reject(SOC + "iommu@3da0000", "clocks", b"", "GPUCC")

    def test_firmware(self):
        for name in ("qcom/sm7325/motorola/dubai/a660_zap.mbn", "a615_zap.mdt",
                     "mp-novatek_ts-NT36675-21061805-603a-berlna.bin", "unknown"):
            self.reject(SOC + "gpu@3d00000/zap-shader", "firmware-name",
                        name.encode() + b"\0", "unapproved firmware")
        with self.assertRaisesRegex(ValueError, "EXTRA_FIRMWARE"):
            gate.check_config(self.config.replace('CONFIG_EXTRA_FIRMWARE=""',
                                                  'CONFIG_EXTRA_FIRMWARE="a615_zap.mdt"'))

    def test_kernel(self):
        for key in gate.REQUIRED:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "missing built-in"):
                gate.check_config(self.config.replace(f"CONFIG_{key}=y", f"CONFIG_{key}=m"))
        for key in ("MMC", "SCSI_UFSHCD", "USB_CONFIGFS_MASS_STORAGE", "DRM_MSM",
                    "TOUCHSCREEN_NT36536_SPI"):
            for value in ("y", "m"):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, "forbidden"):
                    gate.check_config(self.config + f"\nCONFIG_{key}={value}\n")

    def test_unapproved_archive_entry(self):
        # Insert an inert empty regular file before the first newc record.
        # The input archive itself is never opened for writing.
        name = b"lib/firmware/unknown.bin\0"
        fields = (9999, 0o100644, 0, 0, 1, 0, 0, 0, 0, 0, 0, len(name), 0)
        record = b"070701" + b"".join(b"%08x" % i for i in fields) + name
        record += b"\0" * (-len(record) % 4)
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "fixture.gz"
            candidate.write_bytes(gzip.compress(record + gate.expand_archive(self.archive)))
            result = subprocess.run([gate.ROOT / "tests/check-initramfs-safety.sh", candidate],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unexpected or missing files", result.stdout)

    def test_limits(self):
        size = len(gate.expand_archive(self.archive))
        self.assertGreater(size, len(self.archive))
        gate.expand_archive(self.archive, size)
        with self.assertRaisesRegex(ValueError, "compressed"):
            gate.expand_archive(self.archive, len(self.archive) - 1)
        with self.assertRaisesRegex(ValueError, "expanded"):
            gate.expand_archive(self.archive, size - 1)
        for invalid in (self.archive[:-1], self.archive + gzip.compress(b"extra")):
            with self.assertRaisesRegex(ValueError, "gzip"):
                gate.expand_archive(invalid)
        with self.assertRaisesRegex(ValueError, "closure"):
            gate.check_archive(gzip.compress(b"unreviewed payload"))

    @unittest.skipUnless(os.environ.get("BERLNA_STOCK_DTB"), "private stock DT unavailable")
    def test_stock_mutations(self):
        raw = gate.read_regular_file(Path(os.environ["BERLNA_STOCK_DTB"]))
        stock = gate.flatten(gate.Fdt(raw).root)
        gate.check_stock(stock)
        for suffix, prop in (("qcom,wled@d800", "reg"), ("qcom,wled@d800", "qcom,ovp"),
                             ("qcom,lcdb@fd00", "qcom,pwrup-delay-ms"),
                             ("qcom,dsi-display-primary", "lab-supply"),
                             ("qcom,mdss_dsi_phy0@ae94900", "vdda-0p9-supply"),
                             ("spi@a94000/novatek@0", "novatek,irq-gpio"),
                             ("qcom,kgsl-3d0@3d00000", "qcom,chipid")):
            with self.subTest(prop=prop):
                path, = (k for k in stock if k.endswith("/" + suffix))
                changed = {**stock, path: {**stock[path], prop: bytes(4)}}
                with self.assertRaises(ValueError):
                    gate.check_stock(changed)

    def test_fixture(self):
        fixture = json.loads(gate.FIXTURE.read_text())
        init = (gate.ROOT / "initramfs/init").read_text()
        for name, _ in fixture["markers"]:
            self.assertIn('marker "' + name, init)
        timeline = dict(fixture["markers"])
        self.assertEqual(fixture["init_errors"], 0)
        self.assertEqual(fixture["late_smmu"]["errno"], -110)
        self.assertLess(timeline["DIAG-SUMMARY"], fixture["late_smmu"]["time_us"])
        self.assertLess(fixture["late_smmu"]["time_us"], timeline["SHELL-READY"])
        self.assertEqual(fixture["ufs"], "disabled")
        self.assertIn(SOC + "iommu@" + fixture["late_smmu"]["node"].split(".")[0], self.nodes)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: test-phase6a.py ARTIFACTS")
    art = Path(sys.argv.pop())
    unittest.main(verbosity=2)
