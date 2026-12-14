#!/usr/bin/env python3
"""Independently check generated Android boot/vendor_boot v3 file layout."""

import argparse
import struct
from pathlib import Path

PAGE = 4096
PARTITION_LIMIT = 96 * 1024 * 1024


def checked_layout(path, kind, inputs):
    total = path.stat().st_size
    if not PAGE <= total <= PARTITION_LIMIT or total % PAGE:
        raise ValueError("file size violates page alignment or the 96 MiB partition limit")
    with path.open("rb") as image:
        header = image.read(PAGE)
        if kind == "boot":
            magic, kernel_size, ramdisk_size, _, header_size, *rest = struct.unpack_from(
                "<8s9I", header
            )
            if magic != b"ANDROID!" or header_size != 1580 or rest != [0, 0, 0, 0, 3]:
                raise ValueError("invalid Android boot v3 header")
            sizes = (kernel_size, ramdisk_size)
        else:
            magic, version, page, _, _, vendor_ramdisk_size = struct.unpack_from(
                "<8s5I", header
            )
            header_size, dtb_size = struct.unpack_from("<II", header, 2096)
            if (magic, version, page, header_size) != (b"VNDRBOOT", 3, PAGE, 2112):
                raise ValueError("invalid Android vendor_boot v3 header")
            sizes = (vendor_ramdisk_size, dtb_size)
        if any(header[header_size:]):
            raise ValueError("nonzero header padding")

        for source, size in zip(inputs, sizes):
            padding = -size % PAGE
            if not size or source.stat().st_size != size or image.tell() + size + padding > total:
                raise ValueError(f"{source.name}: invalid section size or extent")
            with source.open("rb") as expected:
                remaining = size
                while remaining:
                    block = expected.read(min(remaining, 1024 * 1024))
                    if not block or image.read(len(block)) != block:
                        raise ValueError(f"{source.name}: section content mismatch")
                    remaining -= len(block)
            if any(image.read(padding)):
                raise ValueError(f"{source.name}: nonzero section padding")
        if image.tell() != total:
            raise ValueError("unexpected data after the last v3 section")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("boot", "vendor_boot"))
    parser.add_argument("image", type=Path)
    parser.add_argument("first", type=Path, help="kernel or vendor ramdisk")
    parser.add_argument("second", type=Path, help="boot ramdisk or vendor DTB")
    args = parser.parse_args()
    try:
        checked_layout(args.image, args.kind, (args.first, args.second))
    except (OSError, ValueError, struct.error) as error:
        parser.exit(1, f"{args.image.name}: {error}\n")
    print(f"PASS  {args.image.name}: v3 section bytes, page alignment, padding and partition size")


if __name__ == "__main__":
    main()
