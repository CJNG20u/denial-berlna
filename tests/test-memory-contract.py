#!/usr/bin/env python3
"""Host-only regression tests for scripts/firmware/memory_contract.py.

The pure tests build tiny devicetrees with dtc and exercise the parser and the
placement model. The integration class runs the CLI against real build
artifacts when OUT_DIR is set (scripts/validate-chainload.sh does that); it
synthesizes an ABL FDT from our validated control DTB, so no private device
data is needed or committed.

Usage:
    python3 -I -B tests/test-memory-contract.py
    OUT_DIR=/path/to/out python3 -I -B tests/test-memory-contract.py
"""

import hashlib
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "memory_contract", ROOT / "scripts/firmware/memory_contract.py")
mc = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = mc
SPEC.loader.exec_module(mc)

RM_SPEC = importlib.util.spec_from_file_location(
    "check_reserved_memory", ROOT / "tests/check-reserved-memory.py")
rm = importlib.util.module_from_spec(RM_SPEC)
sys.modules[RM_SPEC.name] = rm
RM_SPEC.loader.exec_module(rm)


def have(tool):
    return shutil.which(tool)


@unittest.skipUnless(have("dtc") and have("fdtput"), "dtc/fdtput not installed")
class Base(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def dtb(self, body, name="fixture.dtb", root_props=""):
        dts = self.root / (name + ".dts")
        dts.write_text(
            "/dts-v1/;\n/ {\n"
            "  #address-cells = <2>; #size-cells = <2>;\n"
            f"  {root_props}\n  {body}\n}};\n")
        image = self.root / name
        subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb",
                        "-o", str(image), str(dts)], check=True)
        return image

    def fdt(self, body, **kwargs):
        return mc.Fdt(self.dtb(body, **kwargs).read_bytes(), "fixture")

    def fit(self, name="payload.itb", corrupt_hash=False):
        payloads = {
            "kernel-1": (b"kernel payload", "kernel", "linux"),
            "fdt-1": (b"devicetree payload", "flat_dt", "none"),
            "ramdisk-1": (b"ramdisk payload", "ramdisk", "none"),
        }
        images = []
        for image, (blob, kind, os_name) in payloads.items():
            (self.root / image).write_bytes(blob)
            digest = hashlib.sha256(blob).digest()
            if corrupt_hash and image == "kernel-1":
                digest = bytes([digest[0] ^ 0xFF]) + digest[1:]
            value = " ".join(f"{byte:02x}" for byte in digest)
            images.append(
                f'{image} {{ data = /incbin/("{image}"); '
                f'type = "{kind}"; arch = "arm64"; os = "{os_name}"; '
                f'compression = "none"; '
                f"hash-1 {{ algo = \"sha256\"; value = [{value}]; }}; }};")
        body = ('/dts-v1/;\n/ {\n  description = "test payload";\n'
                "  #address-cells = <1>; #size-cells = <0>;\n"
                f"  images {{ {' '.join(images)} }};\n"
                '  configurations { default = "conf-1";\n'
                '    conf-1 { kernel = "kernel-1"; fdt = "fdt-1"; '
                'ramdisk = "ramdisk-1"; }; };\n};\n')
        dts = self.root / (name + ".dts")
        dts.write_text(body)
        out = self.root / name
        subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb",
                        "-o", str(out), str(dts)], check=True)
        return mc.Fdt(out.read_bytes(), name)


class ParserTests(Base):
    def test_rejects_truncated_and_bad_magic(self):
        data = self.dtb("").read_bytes()
        for label, blob in (("truncated", data[:-1]),
                            ("bad-magic", b"\x00" * len(data)),
                            ("header-only", data[:8])):
            with self.subTest(label=label):
                with self.assertRaises(mc.InputError):
                    mc.Fdt(blob, label)

    def test_sorts_unsorted_banks(self):
        fdt = self.fdt(
            "memory { device_type = \"memory\"; "
            "reg = <0x0 0x80000000 0x0 0x40000000 "
            "       0x0 0xC0000000 0x0 0xC0000000 "
            "       0x1 0x80000000 0x1 0x0>; };")
        ordered = mc.validate_banks(mc.banks_from_fdt(fdt))
        self.assertEqual([bank.base for bank in ordered],
                         [0x80000000, 0xC0000000, 0x180000000])

    def test_reserved_regions_allow_subpage_carveouts(self):
        fdt = self.fdt(
            "memory { device_type = \"memory\"; "
            "reg = <0x0 0x80000000 0x0 0x80000000>; }; "
            "reserved-memory { #address-cells = <2>; #size-cells = <2>; "
            "ranges; "
            "mmi_annotate { reg = <0x0 0xADFCF800 0x0 0x800>; }; "
            "ramoops { reg = <0x0 0xAE000000 0x0 0xC0000>; }; "
            "dynamic { size = <0x1000>; }; };")
        banks = mc.validate_banks(mc.banks_from_fdt(fdt))
        regions = mc.reserved_from_fdt(fdt)
        self.assertEqual(len(regions), 2, "size-only node must be skipped")
        enabled = mc.validate_reservations(banks, regions, "reserved-memory")
        self.assertEqual([r.base for r in enabled], [0xADFCF800, 0xAE000000])

    def test_initrd_requires_both_endpoints(self):
        partial = self.fdt(
            "chosen { linux,initrd-start = <0x0 0x90000000>; };")
        with self.assertRaises(mc.InputError):
            mc.initrd_from_fdt(partial)
        inverted = self.fdt(
            "chosen { linux,initrd-start = <0x0 0x90100000>; "
            "linux,initrd-end = <0x0 0x90000000>; };")
        self.assertLess(mc.initrd_from_fdt(inverted).size, 0)

    def test_coverage_stops_at_gaps(self):
        regions = [mc.Region("a", 0x1000, 0x1000),
                   mc.Region("b", 0x3000, 0x1000)]
        self.assertEqual(mc.coverage(regions, 0x1000, 0x1000), 0x2000)
        self.assertEqual(mc.coverage(regions, 0x1000, 0x3000), 0x2000)


class BankTests(unittest.TestCase):
    def test_rejects_overlaps(self):
        banks = [mc.Region("a", 0x100000, 0x200000),
                 mc.Region("b", 0x200000, 0x100000)]
        with self.assertRaisesRegex(mc.ContractError, "overlap"):
            mc.validate_banks(banks)

    def test_rejects_too_many_banks(self):
        banks = [mc.Region(f"b{i}", 0x100000 + i * 0x100000, 0x100000)
                 for i in range(mc.MAX_BANKS + 1)]
        with self.assertRaisesRegex(mc.ContractError, "exceed"):
            mc.validate_banks(banks)

    def test_rejects_zero_size_overflow_and_misalignment(self):
        for bank, message in (
            (mc.Region("zero", 0x100000, 0), "empty"),
            (mc.Region("overflow", (1 << 64) - 0x2000, 0x4000), "overflow"),
            (mc.Region("misaligned", 0x100001, 0x1000), "aligned"),
        ):
            with self.subTest(name=bank.name):
                with self.assertRaisesRegex(mc.ContractError, message):
                    mc.validate_banks([bank])


class AllocationTests(unittest.TestCase):
    def test_top_down_alignment(self):
        free = [(0, 0x1000000), (0x1000000, 0x1000000)]
        base, remaining = mc.lmb_alloc(free, 0x1000, 0x1000)
        self.assertEqual(base, 0x1FFF000)
        self.assertEqual(mc.coverage(
            [mc.Region("free", start, size) for start, size in remaining],
            0x1FFF000, 0x1000), 0x1FFF000)

    def test_insufficient_contiguous_memory(self):
        with self.assertRaisesRegex(mc.ContractError, "insufficient"):
            mc.lmb_alloc([(0, 0x1000), (0x2000, 0x1000)], 0x1800, 0x1000)

    def test_kernel_cannot_escape_its_buffer(self):
        banks = [mc.Region("bank", 0x80000000, 0x80000000)]
        kernel = mc.Arm64Image("kernel", 0x1000, 0x1234, 0x1000, 0x8)
        with self.assertRaises(mc.ContractError):
            mc.plan_placement(banks, [], None, None, 0x4000000, 0x1000,
                              kernel, 0x1000, 0x1000)

    def test_relocation_overlap_is_fatal(self):
        banks = [mc.Region("bank", 0x80000000, 0x80000000)]
        initrd = mc.Region("abl-initrd", 0xAF2A9000, 0x1000)
        reserve = 0x100000000 - 0xAF2A9100
        kernel = mc.Arm64Image("kernel", 0x1000, 0, 0x1000, 0)
        with self.assertRaisesRegex(mc.ContractError, "relocation window"):
            mc.plan_placement(banks, [], initrd, None, reserve, 0x1000,
                              kernel, 0x1000, 0x1000)

    def test_reservation_overlap_with_initrd_is_fatal(self):
        banks = [mc.Region("bank", 0x80000000, 0x80000000)]
        initrd = mc.Region("abl-initrd", 0xAF2A9000, 0x1000)
        clobber = mc.Region("carveout", 0xAF2A0000, 0x2000)
        kernel = mc.Arm64Image("kernel", 0x1000, 0, 0x1000, 0)
        with self.assertRaises(mc.ContractError):
            mc.plan_placement(banks, [clobber], initrd, None, 0x4000000,
                              0x1000, kernel, 0x1000, 0x1000)

    def plan(self, **kwargs):
        banks = [mc.Region("bank", 0x80000000, 0x80000000)]
        kernel = mc.Arm64Image("kernel", 0x1000, 0, 0x1000, 0x8)
        return mc.plan_placement(banks, [], None, None, 0x2000000, 0x100000,
                                 kernel, 0x1000, 0x1000, **kwargs)

    def test_kernel_addr_r_aliases_loadaddr(self):
        plan = self.plan()
        names = [allocation.name for allocation in plan.allocations]
        self.assertEqual(names[:3], ["loadaddr", "kernel_addr_r",
                                     "ramdisk_addr_r"])
        # board_late_init publishes one address for both; the model must not
        # pretend a second 128 MiB block was allocated.
        self.assertEqual(plan.allocations[0].base, plan.allocations[1].base)
        kernel_buffer = mc.Region("kernel_addr_r",
                                  plan.allocations[1].base, 128 << 20)
        self.assertFalse(plan.allocations[2].region.overlaps(kernel_buffer))

    def test_kernel_must_fit_the_decompression_limit(self):
        with self.assertRaisesRegex(mc.ContractError, "SYS_XIMG_LEN"):
            self.plan(ximg_limit=0x800)

    def test_dtb_is_relocated_to_the_top_of_the_bootm_map(self):
        plan = self.plan()
        # The extracted payload DTB is only the source; boot_relocate_fdt()
        # hands Linux a padded, 4K-aligned copy from the highest free block.
        self.assertNotEqual(plan.fdt_final.base, plan.allocations[6].base,
                            "the extracted DTB is only the relocation source")
        self.assertEqual(plan.fdt_final.size, 0x4000,
                         "fdt_size + CONFIG_SYS_FDT_PAD, 4K aligned")
        self.assertLess(plan.fdt_final.base, plan.reloc.base)
        for allocation in plan.allocations:
            self.assertFalse(plan.fdt_final.overlaps(allocation.region))

    def test_lmb_alloc_mem_returns_zero_on_success(self):
        """Phase 5G: the C contract. 0 is success, nonzero is failure."""
        ret, addr, rest = mc.lmb_alloc_mem_any([(0x80000000, 0x10000000)],
                                               0x200000, mc.LMB_ALIGN)
        self.assertEqual(ret, 0)
        self.assertEqual(addr, 0x8FE00000)
        ret, addr, rest2 = mc.lmb_alloc_mem_any([(0x80000000, 0x100000)],
                                                0x200000, mc.LMB_ALIGN)
        self.assertEqual((ret, addr), (-1, 0))   # LMB_ALLOC_ANYWHERE stays 0
        self.assertEqual(rest2, [(0x80000000, 0x100000)])

    def test_berlna_alloc_env_rejects_unsafe_results(self):
        banks = [mc.Region("bank", 0x80000000, 0x10000000)]
        addr, _ = mc.berlna_alloc_env([(0x80000000, 0x10000000)], banks,
                                      "loadaddr", 0x200000)
        self.assertEqual(addr, 0x8FE00000)
        with self.assertRaisesRegex(mc.ContractError, "lmb_alloc_mem\\(\\) failed"):
            mc.berlna_alloc_env([(0x80000000, 0x100000)], banks, "x", 0x200000)
        with self.assertRaisesRegex(mc.ContractError, "zero-size"):
            mc.berlna_alloc_env([(0x80000000, 0x100000)], banks, "x", 0)
        # Free space outside every ABL bank is never published.
        with self.assertRaisesRegex(mc.ContractError, "rejects"):
            mc.berlna_alloc_env([(0x90000000, 0x400000)], banks, "x", 0x200000)

    def test_uboot_estimate_splits_window_and_stack(self):
        plan = self.plan(stack_size=0x1000000)
        self.assertEqual(plan.stack.base, plan.reloc.base)
        self.assertEqual(plan.stack.size, 0x1000000)
        self.assertEqual(plan.window.base, plan.reloc.base + 0x1000000)
        self.assertEqual(plan.window.end, plan.reloc.end)
        for allocation in plan.allocations:
            self.assertFalse(allocation.region.overlaps(plan.stack))
        with self.assertRaisesRegex(mc.ContractError, "stack"):
            self.plan(stack_size=0x2000000)

    def test_dtb_relocation_searches_below_carveouts(self):
        # A 1 MiB free gap at the top of the bank, with a carveout above it.
        free = [(0x0, 0xF0000)]
        self.assertEqual(mc.lmb_alloc_max(free, 0x100000, 0x1000), 0xEF000)
        self.assertEqual(mc.lmb_alloc_max([(0x0, 0x100000)], 0x100000,
                                          0x1000), 0xFF000)
        self.assertIsNone(mc.lmb_alloc_max([(0x0, 0x1000)], 0x100000, 0x2000))


class ImageTests(Base):
    @staticmethod
    def header(magic=mc.ARM64_IMAGE_MAGIC, text_offset=0x80000,
               image_size=0x1000, flags=0xA):
        data = bytearray(64)
        struct.pack_into("<I", data, 56, magic)
        struct.pack_into("<QQQ", data, 8, text_offset, image_size, flags)
        return bytes(data)

    def test_arm64_header_roundtrip_and_rejections(self):
        image = mc.parse_arm64_image(self.header(), "kernel", 0x400)
        self.assertEqual(image.image_size, 0x1000)
        self.assertTrue(image.place_anywhere)
        for label, blob, expected in (
            ("bad-magic", self.header(magic=0), mc.InputError),
            ("zero-size", self.header(image_size=0), mc.InputError),
            ("too-small", self.header(image_size=0x100), mc.ContractError),
        ):
            with self.subTest(label=label):
                with self.assertRaises(expected):
                    mc.parse_arm64_image(blob, label, 0x400)

    def test_fit_hashes_and_truncation(self):
        fit = self.fit()
        images = mc.parse_fit(fit)
        mc.verify_fit_hashes(fit, images)
        with self.assertRaisesRegex(mc.ContractError, "sha256"):
            bad = self.fit(name="bad.itb", corrupt_hash=True)
            mc.verify_fit_hashes(bad, mc.parse_fit(bad))

    def test_fit_data_extent_outside_blob(self):
        body = ('/dts-v1/;\n/ {\n  description = "external";\n'
                "  #address-cells = <1>; #size-cells = <0>;\n"
                "  images { kernel-1 { data-offset = <0x10000>; "
                "data-size = <0x100>; type = \"kernel\"; arch = \"arm64\";\n"
                "    hash-1 { algo = \"sha256\"; "
                "value = [0000000000000000000000000000000000000000000000000000000000000000]; }; }; };\n"
                '  configurations { default = "conf-1"; '
                'conf-1 { kernel = "kernel-1"; }; };\n};\n')
        dts = self.root / "external.dts"
        dts.write_text(body)
        out = self.root / "external.itb"
        subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb",
                        "-o", str(out), str(dts)], check=True)
        with self.assertRaisesRegex(mc.ContractError, "outside the FIT"):
            mc.parse_fit(mc.Fdt(out.read_bytes(), "external.itb"))


class InputSafetyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_refuses_empty_fifo_and_symlink(self):
        empty = self.root / "empty"
        empty.write_bytes(b"")
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        target = self.root / "target"
        target.write_bytes(b"data")
        link = self.root / "link"
        link.symlink_to(target)
        for path, message in ((empty, "empty"), (fifo, "non-regular"),
                              (link, "symlink")):
            with self.subTest(path=path.name):
                with self.assertRaisesRegex(mc.InputError, message):
                    mc.read_regular_file(path)

    def test_refuses_device_nodes(self):
        with self.assertRaisesRegex(mc.InputError, "non-regular"):
            mc.read_regular_file(Path("/dev/null"))


@unittest.skipUnless(os.environ.get("OUT_DIR"), "OUT_DIR not set")
class IntegrationTests(Base):
    def artifacts(self):
        out = Path(os.environ["OUT_DIR"])
        art = out / "artifacts"
        package = out / "UNSAFE-chainload"
        control = out / "chainload-validate" / "u-boot-berlna-control.dtb"
        payloads = sorted(package.glob("*-payload.dtb"))
        required = [art / "u-boot-berlna.bin", art / "Image",
                    art / "initramfs-berlna-stage1.cpio.gz",
                    art / "config-u-boot-berlna", control,
                    package / "payload.itb"]
        if not payloads or not all(path.is_file() for path in required):
            self.skipTest("build artifacts missing")
        return required, payloads[0]

    def synthetic_abl(self):
        """Build a plausible ABL FDT from the reviewed downstream carveouts.

        The live ABL FDT is private and is never shipped, so the integration
        test reconstructs the same fixed regions from the reviewed table that
        tests/check-reserved-memory.py already validates against our DTB.
        """
        nodes = " ".join(
            f'{name}_{index} {{ reg = <0x0 {base:#x} 0x0 {size:#x}>; }};'
            for index, (name, base, size, _) in enumerate(rm.DOWNSTREAM))
        body = (
            'memory { device_type = "memory"; '
            "reg = <0x0 0x80000000 0x0 0x39700000 "
            "       0x0 0xC0000000 0x0 0xC0000000 "
            "       0x1 0x80000000 0x1 0x0>; }; "
            "chosen { linux,initrd-start = <0x0 0xaf2a9000>; "
            "linux,initrd-end = <0x0 0xafffef56>; }; "
            "reserved-memory { #address-cells = <2>; #size-cells = <2>; "
            f"ranges; {nodes} }};")
        return self.dtb(body, name="abl.dtb")

    def run_cli(self, abl, *extra):
        required, payload = self.artifacts()
        uboot, kernel, initramfs, config, control = required[:5]
        fit = required[5]
        return subprocess.run(
            [sys.executable, "-I", "-B",
             str(ROOT / "scripts/firmware/memory_contract.py"),
             "--abl-fdt", str(abl),
             "--control-dtb", str(control),
             "--payload-dtb", str(payload),
             "--uboot", str(uboot),
             "--kernel", str(kernel),
             "--fit", str(fit),
             "--initramfs", str(initramfs),
             "--uboot-config", str(config),
             *extra],
            capture_output=True, text=True)

    def test_built_artifacts_guarded_pass(self):
        required, _ = self.artifacts()
        abl = self.synthetic_abl()
        result = self.run_cli(abl, "--runtime-reloc-guard")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("contract: GUARDED", result.stdout)

    def test_unknown_fdt_address_without_guard_is_unverified(self):
        required, _ = self.artifacts()
        abl = self.synthetic_abl()
        result = self.run_cli(abl)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("UNVERIFIED", result.stdout)

    def test_fdt_in_relocation_window_is_rejected(self):
        required, _ = self.artifacts()
        abl = self.synthetic_abl()
        result = self.run_cli(abl, "--abl-fdt-address", "0x26f000000")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL", result.stdout)

    def test_overlapping_banks_are_rejected(self):
        required, _ = self.artifacts()
        abl = self.synthetic_abl()
        fdt = mc.Fdt(abl.read_bytes(), "synthetic")
        memory_path = "/" + fdt.node("/memory").name
        subprocess.run(
            ["fdtput", "-t", "x", str(abl), memory_path, "reg",
             "0", "0x80000000", "0", "0x39700000",
             "0", "0x90000000", "0", "0x10000000",
             "0", "0xC0000000", "0", "0xC0000000"], check=True)
        result = self.run_cli(abl, "--runtime-reloc-guard")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
