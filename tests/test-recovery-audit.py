#!/usr/bin/env python3
"""Host-only tests for scripts/firmware/audit_recovery_package.py.

The fixture package is synthetic: no Motorola image is needed or shipped. The
real package audit is recorded in reports/phase-4.6-progress.md.
"""

import hashlib
import importlib.util
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "audit", ROOT / "scripts/firmware/audit_recovery_package.py")
audit = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = audit
SPEC.loader.exec_module(audit)

MAGIC = b"SINGLE_N_LONELY\0"


def entry(name: str, payload: bytes) -> bytes:
    """One SINGLE_N_LONELY entry: 256 pad, name, pad, u64 size, payload."""
    header = bytearray(512)
    header[256:256 + len(name) + 1] = name.encode() + b"\0"
    struct.pack_into("<Q", header, 504, len(payload))
    return bytes(header) + payload


class MetadataTests(unittest.TestCase):
    def test_flashfile_and_signing_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "flashfile.xml").write_text("""<?xml version="1.0" ?>
<flashing><header>
  <phone_model model="berlna_global"/>
  <software_version version="berlna_global-user 13 TEST 1 release-keysX"/>
  <cid_value value="0x0032"/>
</header><steps interface="AP">
  <step MD5="d41d8cd98f00b204e9800998ecf8427e" filename="boot.img"
        operation="flash" partition="boot"/>
  <step operation="erase" partition="userdata"/>
</steps></flashing>""")
            manifest = audit.parse_flashfile(root / "flashfile.xml")
            self.assertEqual(manifest["model"], "berlna_global")
            self.assertEqual(manifest["cid"], "0x0032")
            self.assertEqual(len(manifest["steps"]), 1)
            self.assertEqual(manifest["steps"][0]["filename"], "boot.img")

            info = audit.parse_info(
                "SW Version: a\nModem Version: b\nMBM Version: c\n"
                "Build Fingerprint: d\nModel Number: motorola edge (2021)\n"
                "Android Version: 13\nBuild Id: E\nBuild Date: F\n")
            self.assertEqual(info["model"], "motorola edge (2021)")
            self.assertEqual(info["build_id"], "E")

            signing = audit.parse_signing(
                "HAB_PRODUCT berlna\nHAB_SECURITY_VERSION 37\nHAB_CID 50\n"
                "BOOTLOADER_ANTI_ROLLBACK_VER_SUM=009\n")
            self.assertEqual(signing["HAB_SECURITY_VERSION"], "37")
            self.assertEqual(signing["BOOTLOADER_ANTI_ROLLBACK_VER_SUM"], "009")


class BootHeaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_boot_v3_accepts_valid_and_rejects_bad(self):
        head = bytearray(4096)
        struct.pack_into("<8sIIII", head, 0, b"ANDROID!", 0x1000, 0x2000, 0, 1580)
        struct.pack_into("<I", head, 40, 3)
        image = self.root / "boot.img"
        image.write_bytes(head.ljust(0x4000, b"\0"))
        parsed = audit.parse_boot_v3(image)
        self.assertEqual((parsed["kernel_size"], parsed["ramdisk_size"]), (0x1000, 0x2000))
        for offset, value in ((40, 4), (20, 1581)):
            broken = bytearray(head)
            struct.pack_into("<I", broken, offset, value)
            image.write_bytes(broken.ljust(0x4000, b"\0"))
            with self.assertRaisesRegex(audit.AuditError, "v3|version"):
                audit.parse_boot_v3(image)
        image.write_bytes(head[:2048])
        with self.assertRaises(audit.AuditError):
            audit.parse_boot_v3(image)
        # Declared sections must fit the file.
        image.write_bytes(bytes(head))
        with self.assertRaisesRegex(audit.AuditError, "need"):
            audit.parse_boot_v3(image)

    def test_vendor_boot_v3_header(self):
        head = bytearray(4096)
        struct.pack_into("<8s5I", head, 0, b"VNDRBOOT", 3, 4096, 0x8000, 0x1000000, 0x1234)
        struct.pack_into("<II", head, 2096, 2112, 0x400)
        head[2112:2112 + 9] = b"console=x"
        image = self.root / "vendor_boot.img"
        image.write_bytes(head.ljust(0x4000, b"\0"))
        parsed = audit.parse_vendor_boot_v3(image)
        self.assertEqual(parsed["vendor_ramdisk_size"], 0x1234)
        self.assertEqual(parsed["dtb_size"], 0x400)
        self.assertEqual(parsed["cmdline"], "console=x")
        struct.pack_into("<I", head, 8, 4096)
        image.write_bytes(head.ljust(0x4000, b"\0"))
        with self.assertRaises(audit.AuditError):
            audit.parse_vendor_boot_v3(image)


class ContainerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_bootloader_recipe_and_payloads(self):
        recipe = (b'<?xml version="1.0" ?><recipe>'
                  b'<flash partition="abl" filename="abl.elf"/>'
                  b'<flash partition="tz" filename="tz.mbn"/></recipe>')
        data = (MAGIC + b"\0" * 240 + entry("default.xml", recipe)
                + entry("abl.elf", b"\x7fELF" + b"A" * 60)
                + entry("tz.mbn", b"\x7fELF" + b"T" * 60))
        (self.root / "bootloader.img").write_bytes(data)
        parsed = audit.parse_bootloader(
            self.root / "bootloader.img", ("default.xml", "abl.elf", "tz.mbn"))
        self.assertEqual([f["partition"] for f in parsed["flashes"]], ["abl", "tz"])
        self.assertEqual(parsed["flashes"][0]["size"], 64)

    def test_bootloader_missing_payload_is_reported(self):
        recipe = b'<recipe><flash partition="abl" filename="abl.elf"/></recipe>'
        data = MAGIC + b"\0" * 240 + entry("default.xml", recipe)
        (self.root / "bootloader.img").write_bytes(data)
        parsed = audit.parse_bootloader(
            self.root / "bootloader.img", ("default.xml", "abl.elf"))
        self.assertIsNone(parsed["flashes"][0]["size"])

    def test_gpt_container_parses_names_and_sizes(self):
        block = bytearray(0x8000)
        header = 0x1000
        block[header:header + 8] = b"EFI PART"
        entry_at = 0x2000
        block[entry_at:entry_at + 16] = bytes(range(16))
        struct.pack_into("<QQQ", block, entry_at + 32, 100, 299, 0)
        name = "super"
        encoded = name.encode("utf-16-le")
        block[entry_at + 56:entry_at + 56 + len(encoded)] = encoded
        (self.root / "gpt.bin").write_bytes(MAGIC + b"\0" * 240 + bytes(block))
        parsed = audit.parse_gpt_container(self.root / "gpt.bin")
        self.assertEqual(parsed["sizes"]["super"], 200 * audit.GPT_SECTOR)

    def test_gpt_rejects_missing_magic(self):
        (self.root / "gpt.bin").write_bytes(b"not a container")
        with self.assertRaises(audit.AuditError):
            audit.parse_gpt_container(self.root / "gpt.bin")


class SparseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def sparse(self, blocks, chunks, payload=b""):
        head = struct.pack("<I4H4I", 0xED26FF3A, 1, 0, 28, 12, 4096, blocks, len(chunks), 0)
        body = bytearray(head)
        for kind, count in chunks:
            body += struct.pack("<2H2I", kind, 0, count, 12 + (count * 4096 if kind == 0xCAC1 else 4 if kind == 0xCAC2 else 0))
            if kind == 0xCAC1:
                body += payload[:count * 4096].ljust(count * 4096, b"\0")
            elif kind == 0xCAC2:
                body += b"\0" * 4
        return bytes(body)

    def test_sparse_header_and_agreement(self):
        first = self.root / "super.img_sparsechunk.0"
        second = self.root / "super.img_sparsechunk.1"
        first.write_bytes(self.sparse(4, [(0xCAC1, 1), (0xCAC3, 3)], b"\x01" * 4096))
        second.write_bytes(self.sparse(4, [(0xCAC2, 4)]))
        parsed = audit.parse_sparse_header(first)
        self.assertEqual(parsed["image_size"], 4 * 4096)
        self.assertEqual(audit.super_image_size([first, second]), 4 * 4096)

    def test_sparse_rejects_gaps_and_bad_magic(self):
        good = self.root / "super.img_sparsechunk.0"
        other = self.root / "super.img_sparsechunk.2"
        good.write_bytes(self.sparse(4, [(0xCAC1, 4)], b"\x02" * 4096))
        other.write_bytes(self.sparse(4, [(0xCAC1, 4)]))
        with self.assertRaisesRegex(audit.AuditError, "contiguous"):
            audit.sparse_files(self.root)
        broken = self.root / "super.img_sparsechunk.1"
        broken.write_bytes(b"\0" * 64)
        with self.assertRaises(audit.AuditError):
            audit.parse_sparse_header(broken)

    def test_super_chunks_must_agree(self):
        one = self.root / "super.img_sparsechunk.0"
        two = self.root / "super.img_sparsechunk.1"
        one.write_bytes(self.sparse(2, [(0xCAC1, 2)]))
        two.write_bytes(self.sparse(3, [(0xCAC1, 3)]))
        with self.assertRaisesRegex(audit.AuditError, "disagree"):
            audit.super_image_size([one, two])


class ManifestTests(unittest.TestCase):
    def test_md5_matches_and_detects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = b"firmware fixture"
            (root / "boot.img").write_bytes(payload)
            self.assertEqual(audit.md5_of(root / "boot.img"),
                             hashlib.md5(payload).hexdigest())
            (root / "boot.img").write_bytes(payload + b"x")
            self.assertNotEqual(audit.md5_of(root / "boot.img"),
                                hashlib.md5(payload).hexdigest())

    def test_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target"
            target.write_bytes(b"data")
            link = root / "link"
            link.symlink_to(target)
            with self.assertRaisesRegex(audit.AuditError, "regular"):
                audit.read_head(link, 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
