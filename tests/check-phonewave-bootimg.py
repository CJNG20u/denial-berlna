#!/usr/bin/env python3
"""Independently check an Android boot v3 image followed by an erofs tail."""

import argparse
import struct
from pathlib import Path

PAGE = 4096
PARTITION_LIMIT = 96 * 1024 * 1024
EROFS_MAGIC = b"\xe2\xe1\xf5\xe0"  # 0xe0f5e1e2 little-endian at 1024 bytes


def check_image(image_path, kernel_path, ramdisk_path, tail_path):
    kernel = kernel_path.read_bytes()
    ramdisk = ramdisk_path.read_bytes()
    tail = tail_path.read_bytes()
    total = image_path.stat().st_size
    if not PAGE <= total <= PARTITION_LIMIT or total % PAGE:
        raise ValueError("file size violates page alignment or the 96 MiB boot limit")
    if not kernel or not ramdisk or not tail:
        raise ValueError("empty kernel, ramdisk or tail")
    if len(tail) % PAGE:
        raise ValueError("erofs tail is not a whole number of pages")

    with image_path.open("rb") as image:
        header = image.read(PAGE)
        magic, kernel_size, ramdisk_size, _, header_size, *rest = struct.unpack_from(
            "<8s9I", header
        )
        if magic != b"ANDROID!" or header_size != 1580 or rest != [0, 0, 0, 0, 3]:
            raise ValueError("invalid Android boot v3 header")
        if any(header[header_size:]):
            raise ValueError("nonzero header padding")
        if kernel_size != len(kernel) or ramdisk_size != len(ramdisk):
            raise ValueError("header sizes do not match kernel and ramdisk")

        def expect(source, name):
            if image.read(len(source)) != source:
                raise ValueError(f"{name} content mismatch")
            padding = -len(source) % PAGE
            if any(image.read(padding)):
                raise ValueError(f"{name} padding is nonzero")

        expect(kernel, "kernel (U-Boot)")
        expect(ramdisk, "ramdisk (FIT payload)")
        tail_offset = PAGE + (-(-len(kernel) // PAGE) * PAGE) + (-(-len(ramdisk) // PAGE) * PAGE)
        if image.tell() != tail_offset:
            raise ValueError("tail does not start at the page after the ramdisk")
        if image.read() != tail:
            raise ValueError("tail content mismatch")
    if tail[1024:1028] != EROFS_MAGIC:
        raise ValueError("tail does not carry the erofs superblock magic")
    print(
        f"PASS  {image_path.name}: v3 wrapper, page alignment, erofs tail at "
        f"0x{tail_offset:x}, {total} bytes <= 96 MiB"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("kernel", type=Path, help="U-Boot kernel slot")
    parser.add_argument("ramdisk", type=Path, help="FIT payload ramdisk slot")
    parser.add_argument("tail", type=Path, help="erofs tail after the ramdisk")
    args = parser.parse_args()
    try:
        check_image(args.image, args.kernel, args.ramdisk, args.tail)
    except (OSError, ValueError, struct.error) as error:
        parser.exit(1, f"{args.image.name}: {error}\n")


if __name__ == "__main__":
    main()
