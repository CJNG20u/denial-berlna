#!/usr/bin/env python3
"""Verify the complete Phase 3.6 inventory against both recorded manifests."""

import argparse
import hashlib
import re
from pathlib import Path

PARTITIONS = (
    "boot vendor_boot dtbo vbmeta vbmeta_system abl xbl xbl_config aop tz hyp "
    "devcfg keymaster cpucp qupfw shrm storsec uefisecapp prov"
).split()
EXPECTED = {
    f"{part}_{slot}": f"{part}_{slot}.img"
    for part in PARTITIONS for slot in ("a", "b")
}
EXPECTED["live-abl-fdt"] = "live-abl-fdt.dtb"
CAPTURE_LINE = re.compile(
    r"PASS ([a-z0-9_-]+) size=(\d+)(?:/(\d+))? sha256=([0-9a-f]{64})"
)
MANIFEST_LINE = re.compile(r"([0-9a-f]{64}) [ *]([a-z0-9_.-]+)")


def check_backup(directory):
    capture = {}
    for line in (directory / "verification.txt").read_text().splitlines():
        match = CAPTURE_LINE.fullmatch(line)
        if not match:
            raise ValueError("invalid capture record or extraction failure")
        name, size, original, digest = match.groups()
        if name not in EXPECTED or name in capture:
            raise ValueError("unknown or duplicate capture entry")
        if int(size) <= 0 or (name != "live-abl-fdt" and original != size):
            raise ValueError(f"capture size mismatch for {name}")
        capture[name] = (int(size), digest)
    if capture.keys() != EXPECTED.keys():
        raise ValueError("capture report lacks the complete expected inventory")

    manifest = {}
    for line in (directory / "SHA256SUMS.images").read_text().splitlines():
        match = MANIFEST_LINE.fullmatch(line)
        if not match:
            raise ValueError("invalid checksum manifest entry")
        digest, name = match.groups()
        if name in manifest:
            raise ValueError("duplicate checksum manifest path")
        manifest[name] = digest
    if manifest.keys() != set(EXPECTED.values()):
        raise ValueError("checksum manifest does not match the expected inventory")

    for name, filename in EXPECTED.items():
        path = directory / "images" / filename
        size, digest = capture[name]
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"missing, nonregular or wrong-size backup file: {filename}")
        if manifest[filename] != digest:
            raise ValueError(f"recorded hashes disagree for {filename}")
        with path.open("rb") as image:
            actual = hashlib.file_digest(image, "sha256").hexdigest()
        if actual != digest:
            raise ValueError(f"file hash mismatch for {filename}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    try:
        check_backup(args.backup)
    except (OSError, ValueError) as error:
        parser.exit(1, f"FAIL backup inventory: {error}\n")
    print(f"PASS {len(EXPECTED)} backup files match capture sizes and both SHA-256 records")


if __name__ == "__main__":
    main()
