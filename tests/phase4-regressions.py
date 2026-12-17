#!/usr/bin/env python3
"""Small host-only negative tests for release gates and evidence verification."""

import hashlib
import re
import importlib.util
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


memory = load(ROOT / "tests/check-reserved-memory.py")
backup = load(ROOT / "scripts/firmware/check_backup.py")
boot = load(ROOT / "tests/check-bootimg-v3.py")
avb = load(ROOT / "scripts/firmware/avb_verify.py")


class RegressionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def command(self, *args):
        return subprocess.run(args, capture_output=True, text=True)

    def test_reserved_intervals(self):
        nodes = []
        for name, base, size, _ in memory.DOWNSTREAM:
            nodes.append(f"{name}@{base:x} {{ reg = <0 {base:#x} 0 {size:#x}>; }};")
        prefix = "/dts-v1/; / { #address-cells = <2>; #size-cells = <2>; reserved-memory {"
        properties = "#address-cells = <2>; #size-cells = <2>; ranges;"
        cases = {
            "valid": ("", 0),
            "overlap": ("duplicate@80001000 { reg = <0 0x80001000 0 0x1000>; };", 1),
            "overflow": ("overflow@fffffffffffff000 { reg = <0xffffffff 0xfffff000 0 0x2000>; };", 1),
            "empty": ("empty@50000000 { reg = <0 0x50000000 0 0>; };", 1),
        }
        for name, (extra, expected) in cases.items():
            with self.subTest(name=name):
                dts = self.root / f"{name}.dts"
                dtb = dts.with_suffix(".dtb")
                dts.write_text(f"{prefix}{properties}{' '.join(nodes)}{extra}}};}};")
                subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", dtb, dts], check=True)
                result = self.command(sys.executable, ROOT / "tests/check-reserved-memory.py", dtb)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_boot_image_header_and_ramdisk(self):
        kernel, ramdisk, image = (self.root / name for name in ("kernel", "ramdisk", "boot"))
        kernel.write_bytes(b"kernel fixture")
        ramdisk.write_bytes(b"ramdisk fixture")
        header = struct.pack("<8s9I", b"ANDROID!", 14, 15, 0, 1580, 0, 0, 0, 0, 3)
        original = (header.ljust(4096, b"\0") + kernel.read_bytes().ljust(4096, b"\0")
                    + ramdisk.read_bytes().ljust(4096, b"\0"))
        image.write_bytes(original)
        boot.checked_layout(image, "boot", (kernel, ramdisk))
        altered = bytearray(original)
        struct.pack_into("<I", altered, 40, 4)
        for content in (altered, original[:8192], original[:-1], b""):
            image.write_bytes(content)
            with self.assertRaises(ValueError):
                boot.checked_layout(image, "boot", (kernel, ramdisk))

    def test_backup_inventory_and_hashes(self):
        images = self.root / "images"
        images.mkdir()
        manifest = []
        capture = []
        for key, filename in backup.EXPECTED.items():
            data = filename.encode()
            (images / filename).write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            manifest.append(f"{digest}  {filename}\n")
            capture.append(f"PASS {key} size={len(data)}/{len(data)} sha256={digest}\n")
        (self.root / "verification.txt").write_text("".join(capture))
        checksums = self.root / "SHA256SUMS.images"
        checksums.write_text("".join(manifest))
        backup.check_backup(self.root)
        checksums.write_text("".join(manifest[:-1]))
        with self.assertRaisesRegex(ValueError, "expected inventory"):
            backup.check_backup(self.root)
        checksums.write_text("".join(manifest))
        disk = images / "boot_a.img"
        disk.write_bytes(b"x" * disk.stat().st_size)
        with self.assertRaisesRegex(ValueError, "file hash mismatch"):
            backup.check_backup(self.root)

    def test_avb_extents_and_delegation(self):
        def vbmeta(key, descriptors):
            fields = (0, len(key + descriptors), 0, 0, 0, 0, 0, 0, len(key),
                      0, 0, len(key), len(descriptors), 0, 0, 0)
            header = struct.pack(avb.HDR_FMT, b"AVB0", 1, 0, *fields)
            return header.ljust(256, b"\0") + key + descriptors

        name, key = b"vbmeta_system", b"synthetic delegate"
        body = struct.pack(">4I", 1, len(name), len(key), 0) + bytes(60) + name + key
        body += bytes(-len(body) % 8)
        chain = struct.pack(">QQ", 4, len(body)) + body
        root = vbmeta(b"synthetic root", chain)
        self.assertEqual(list(avb.descriptors(avb.parse_vbmeta(root)["desc"]))[0][-1], key)
        with self.assertRaisesRegex(ValueError, "truncated vbmeta"):
            avb.parse_vbmeta(root[:-1])
        with self.assertRaisesRegex(ValueError, "descriptor extent"):
            list(avb.descriptors(chain[:-1]))
        (self.root / "vbmeta.img").write_bytes(root)
        (self.root / "vbmeta_system.img").write_bytes(vbmeta(b"different key", b""))
        result = self.command(sys.executable, ROOT / "scripts/firmware/avb_verify.py", self.root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("child vbmeta key does not match", result.stderr)

    def test_built_in_and_module_storage_rejected(self):
        config = self.root / "config"
        checker = ROOT / "tests/check-kernel-storage.sh"
        cases = (
            ("CONFIG_ARM64=y\n# CONFIG_USB_STORAGE is not set\n", 0),
            ("CONFIG_ARM64=y\nCONFIG_USB_STORAGE=y\n", 1),
            ("CONFIG_ARM64=y\nCONFIG_USB_UAS=m\n", 1),
            ("CONFIG_ARM64=y\nCONFIG_SCSI_UFSHCD=m\n", 1),
            ("", 1),
        )
        for content, expected in cases:
            with self.subTest(content=content):
                config.write_text(content)
                self.assertEqual(self.command(checker, config).returncode, expected)

    def test_bootloader_patches_have_portable_headers(self):
        """git apply rejects the i/ w/ prefixes some diff tools emit."""
        patches = sorted((ROOT / "bootloader/patches").glob("[0-9]*.patch"))
        patches += sorted((ROOT / "bootloader/patches/diag").glob("[0-9]*.patch"))
        self.assertGreaterEqual(len(patches), 5, "expected patch series 0001-0005 plus diag patch 0006")
        for patch in patches:
            text = patch.read_text()
            for number, line in enumerate(text.splitlines(), 1):
                if line.startswith("diff --git"):
                    self.assertRegex(
                        line, r"^diff --git a/\S+ b/\S+$",
                        f"{patch.name}:{number}: {line}")
                elif line.startswith("--- "):
                    self.assertRegex(
                        line, r"^--- (?:a/\S+|/dev/null)$",
                        f"{patch.name}:{number}: {line}")
                elif line.startswith("+++ "):
                    self.assertRegex(
                        line, r"^\+\+\+ (?:b/\S+|/dev/null)$",
                        f"{patch.name}:{number}: {line}")

    def test_fail_closed_patch_keeps_its_guards(self):
        patch = (ROOT / "bootloader/patches/"
                 "0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch")
        text = patch.read_text()
        for fragment in ("board_check_relocation", "qcom_reserve_prevbl_regions",
                         "qcom_range_in_dram", "return -ENOMEM",
                         "common/board_f.c", "include/init.h"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_lmb_return_values_are_not_inverted(self):
        """Phase 5G: lmb_alloc_mem() returns 0 on success.

        Patch 0004 once wrote "if (!lmb_alloc(...) || ...) return -ENOMEM;",
        which fails on every successful allocation and hung all three physical
        boots. No added line of any patch may negate an LMB allocation result,
        and board_late_init() must allocate only through berlna_lmb.h.
        """
        negated = re.compile(r"!\s*\(?\s*(?:lmb_alloc\w*|berlna_alloc_\w+|"
                             r"berlna_lmb_alloc_any)\s*\(")
        patches = sorted((ROOT / "bootloader/patches").rglob("*.patch"))
        self.assertTrue(patches)
        for patch in patches:
            for number, line in enumerate(patch.read_text().splitlines(), 1):
                if line.startswith("+") and not line.startswith("+++"):
                    with self.subTest(patch=patch.name, line=number):
                        self.assertIsNone(negated.search(line), line)
                        self.assertNotIn("#define lmb_alloc(", line)
        header = (ROOT / "bootloader/include/berlna_lmb.h").read_text()
        self.assertIsNone(negated.search(header))
        text = (ROOT / "bootloader/patches/"
                "0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch").read_text()
        self.assertIn("-#define lmb_alloc(size, addr)", text)
        self.assertIn("+#include <berlna_lmb.h>", text)
        self.assertIn("+\tif (berlna_alloc_load_addrs(", text)
        # Every lmb_alloc_mem() result added by 0004 is tested as nonzero = failure.
        added = "\n".join(l[1:] for l in text.splitlines()
                          if l.startswith("+") and not l.startswith("+++"))
        for m in re.finditer(r"(\w+\s*=\s*)?lmb_alloc_mem\(LMB_", added):
            before = added[max(0, m.start() - 8):m.start()]
            self.assertTrue(m.group(1) or before.rstrip().endswith("if ("),
                            added[m.start() - 40:m.end() + 40])
        build = (ROOT / "scripts/build-bootloader.sh").read_text()
        self.assertIn('bootloader/include/berlna_lmb.h', build)

    def test_qemu_runs_the_real_allocation_sequence(self):
        """Phase 5G: the QEMU env must not hide board_late_init() behind fixed addresses."""
        build = (ROOT / "scripts/build-bootloader.sh").read_text()
        self.assertNotRegex(build, r"(?m)^\s*(kernel_addr_r|fdt_addr_r|ramdisk_addr_r)=0x")
        emu = "\n".join(p.read_text() for p in
                        sorted((ROOT / "bootloader/patches/emulation").glob("*.patch")))
        self.assertIn("+#include <berlna_lmb.h>", emu)
        self.assertIn("berlna_alloc_load_addrs(", emu)

    def test_firmware_owned_pins_and_clocks_are_protected(self):
        """Phase 5H: never touch TrustZone-owned TLMM pins or GCC clocks.

        Motorola's pinctrl-yupik.c reserves GPIOs 32, 33, 48-51 and 56-59, and
        its gcc-yupik.c never registers the 13 clocks every mainline SM7325
        Android phone lists as protected.
        """
        dts = (ROOT / "device/berlna/sm7325-motorola-berlna.dts").read_text()
        self.assertRegex(dts, r"&tlmm \{\s*gpio-reserved-ranges = <32 2>, <48 4>, <56 4>;")
        block = re.search(r"&gcc \{\s*protected-clocks = (.*?);", dts, re.S)
        self.assertIsNotNone(block)
        clocks = set(re.findall(r"<(GCC_[A-Z0-9_]+)>", block.group(1)))
        self.assertEqual(clocks, {
            "GCC_CFG_NOC_LPASS_CLK", "GCC_MSS_CFG_AHB_CLK", "GCC_MSS_OFFLINE_AXI_CLK",
            "GCC_MSS_Q6SS_BOOT_CLK_SRC", "GCC_MSS_Q6_MEMNOC_AXI_CLK", "GCC_MSS_SNOC_AXI_CLK",
            "GCC_QSPI_CNOC_PERIPH_AHB_CLK", "GCC_QSPI_CORE_CLK", "GCC_QSPI_CORE_CLK_SRC",
            "GCC_SEC_CTRL_CLK_SRC", "GCC_WPSS_AHB_BDG_MST_CLK", "GCC_WPSS_AHB_CLK",
            "GCC_WPSS_RSCP_CLK"})

    def test_linux_diagnostics_are_opt_in(self):
        """Phase 5H: breadcrumbs and the on-screen console are diagnostic-only."""
        lib = (ROOT / "scripts/lib.sh").read_text()
        prod = re.search(r'^BERLNA_CMDLINE="([^"]*)"', lib, re.M).group(1)
        self.assertIn("panic=30", prod)
        for diag_only in ("berlna.breadcrumb", "console=tty0", "fbcon="):
            self.assertNotIn(diag_only, prod)
        self.assertIn('BERLNA_DIAG_CMDLINE="${BERLNA_CMDLINE/panic=30/panic=45} '
                      'console=tty0 fbcon=font:TER16x32 berlna.breadcrumb=1"', lib)
        dts = (ROOT / "device/berlna/sm7325-motorola-berlna.dts").read_text()
        fb = re.search(r"framebuffer0: framebuffer@e1000000 \{(.*?)\};", dts, re.S).group(1)
        self.assertIn('status = "disabled";', fb)
        pkg = (ROOT / "scripts/package-chainload.sh").read_text()
        self.assertIn('fdtput -t s "$PKG/$DTB_NAME-payload.dtb" /chosen/framebuffer@e1000000 status okay', pkg)
        patch = (ROOT / "kernel/patches/"
                 "0003-arm64-add-denial-berlna-early-boot-framebuffer-breadcrumbs.patch").read_text()
        for fragment in ('early_param("berlna.breadcrumb", bc_param);',
                         "frame is not inside a no-map reserved-memory region",
                         "frame overlaps the kernel, FDT, initrd or ramoops",
                         "atomic_notifier_chain_register(&panic_notifier_list, &bc_panic_nb);",
                         "if (bc_fb_owned())"):
            self.assertIn(fragment, patch)
        build = (ROOT / "scripts/build-kernel.sh").read_text()
        self.assertIn('bootloader/include/berlna_diag.h', build)
        self.assertIn('arch/arm64/kernel/berlna_breadcrumb.c', build)

    def test_fail_closed_patch_does_not_rereserve_carveouts(self):
        """Re-reserving a NOOVERWRITE region returns -EEXIST and would hang.

        initr_lmb() already reserves the working FDT's carveouts, so a second
        reservation of the same range must never be added back.
        """
        patch = (ROOT / "bootloader/patches/"
                 "0004-mach-snapdragon-fail-closed-memory-map-and-relocation.patch")
        self.assertNotIn("qcom_reserve_abl_carveouts", patch.read_text())

    def test_phase5f_diag_patch_is_separate_from_production(self):
        """Phase 5F beacons stay in a diag-only patch and keep state codes valid."""
        diag = sorted((ROOT / "bootloader/patches/diag").glob("[0-9]*.patch"))
        self.assertTrue(diag, "missing diag-only patch series")
        text = "\n".join(p.read_text() for p in diag)
        for fragment in ("berlna_diag_state", "berlna_diag_fatal",
                         "BERLNA_DIAG_FATAL_GUARD_OVERLAP_INITRD",
                         "BERLNA_DIAG_STATE_MAIN_LOOP",
                         'static unsigned int berlna_diag_fatal_code __section(".data") = 0;',
                         "lists_bind_fdt", "cmd_db_bind"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        build = (ROOT / "scripts/build-bootloader.sh").read_text()
        self.assertIn('apply_diag_patches', build)
        self.assertIn('revert_diag_patches', build)
        self.assertNotIn('bootloader/patches/diag', "\n".join(
            p.read_text() for p in (ROOT / "bootloader/patches").glob("[0-9]*.patch")))

    def test_chainload_config_never_enables_storage(self):
        """The repo-owned fragment must not add storage or an env store.

        scripts/validate-chainload.sh re-checks the effective config after the
        build; this catches a regression at the source, before anything is
        compiled.
        """
        fragment = (ROOT / "bootloader/configs/berlna.config").read_text()
        forbidden = re.compile(
            r"^(?:CONFIG_(?:MMC|SCSI|UFS|UFS_QCOM|NVME|AHCI|USB_STORAGE|USB_UAS|"
            r"USB_MASS_STORAGE|FASTBOOT|USB_FUNCTION_FASTBOOT|"
            r"USB_FUNCTION_MASS_STORAGE|CMD_MMC|CMD_SCSI|CMD_NVME|"
            r"ENV_IS_IN_[A-Z0-9_]+)|CONFIG_CMD_UFS)=[ym]$", re.M)
        self.assertEqual(forbidden.findall(fragment), [])

    def test_phase9_review_pins_fail_closed(self):
        result = self.command(sys.executable, "-I",
                              ROOT / "tests/test-phase9-review-pins.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS pending pins refuse packaging", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
