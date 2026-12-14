#!/usr/bin/env python3
"""Tests for scripts/firmware/match_stock_image.py with synthetic AVB data."""

import hashlib
import importlib.util
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/firmware/match_stock_image.py"


def hash_descriptor(partition: str, size: int, salt: bytes, digest: bytes) -> bytes:
    name = partition.encode()  # hash descriptors store the name without NUL
    body = struct.pack(">Q32sLLLL", size, b"sha256".ljust(32, b"\0"),
                       len(name), len(salt), len(digest), 0)
    body = body.ljust(116, b"\0") + name + salt + digest
    body = body.ljust((len(body) + 7) // 8 * 8, b"\0")  # AVB sizes are 8-aligned
    return struct.pack(">QQ", 2, len(body)) + body


def vbmeta_with(descriptor: bytes) -> bytes:
    fmt = ">4sLLQQL" + "Q" * 10 + "QLL"
    fields = (b"AVB0", 1, 0, 0, len(descriptor), 1,
              0, 0, 0, 0, 0, 0, 0, 0, 0, len(descriptor), 0, 0, 0)
    header = struct.pack(fmt, *fields).ljust(256, b"\0")
    return header + descriptor


class MatcherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.salt = b"s" * 32
        self.payload = b"stock boot image fixture".ljust(4096, b"\0")
        self.digest = hashlib.sha256(self.salt + self.payload).digest()
        self.vbmeta = self.root / "vbmeta.img"
        self.vbmeta.write_bytes(vbmeta_with(
            hash_descriptor("boot", len(self.payload), self.salt, self.digest)))
        self.candidate = self.root / "boot.img"
        self.candidate.write_bytes(self.payload)

    def run_tool(self, *candidates, partition="boot"):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT),
             "--vbmeta", str(self.vbmeta), "--partition", partition,
             *map(str, candidates)],
            capture_output=True, text=True)

    def test_exact_image_matches(self):
        result = self.run_tool(self.candidate)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("MATCH", result.stdout)

    def test_modified_and_truncated_images_do_not_match(self):
        modified = self.root / "modified.img"
        modified.write_bytes(b"x" + self.payload[1:])
        truncated = self.root / "truncated.img"
        truncated.write_bytes(self.payload[:-1])
        result = self.run_tool(modified, truncated)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("MATCH", result.stdout)

    def test_unknown_partition_is_an_error(self):
        result = self.run_tool(self.candidate, partition="vendor_boot")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no hash descriptor", result.stderr)

    def test_padding_beyond_image_size_is_allowed(self):
        # A raw partition dump is the image plus zero padding.
        padded = self.root / "padded.img"
        padded.write_bytes(self.payload + b"\0" * 4096)
        self.assertEqual(self.run_tool(padded).returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
