#!/usr/bin/env python3
"""SHA-256 of an arm64 kernel Image with its GNU build-ID descriptors zeroed.

Host only. The Phase 8 Image is reproducible except for the kernel's own
NT_GNU_BUILD_ID (20 bytes in .notes). It is a SHA-1 over the whole vmlinux
ELF, including sections that never reach the Image (debug info, symbol
tables), and those vary between builds. Every loaded byte, .BTF included,
is identical between two builds of the same commit (Phase 8 P8-1 readiness).

This tool finds each GNU build-ID note (namesz 4, descsz 20, type 3, "GNU\\0")
and zeroes only its 20-byte descriptor. It then prints that digest and the
number of notes masked. Two Images with the same digest differ at most in
build-IDs, which the boot never executes.

    image-buildid-digest.py Image [Image2]   # with two: also says if they match
"""
import hashlib
import struct
import sys

HEADER = struct.pack("<III", 4, 20, 3) + b"GNU\0"


def masked(path):
    data = bytearray(open(path, "rb").read())
    count, pos = 0, data.find(HEADER)
    while pos >= 0:
        if pos % 4 == 0:  # ELF notes are 4-byte aligned
            start = pos + len(HEADER)
            data[start:start + 20] = bytes(20)
            count += 1
        pos = data.find(HEADER, pos + 1)
    if count == 0:
        sys.exit(f"{path}: no GNU build-ID note found")
    return hashlib.sha256(data).hexdigest(), count


def main(argv):
    if len(argv) not in (2, 3):
        sys.exit(__doc__)
    digests = []
    for path in argv[1:]:
        digest, count = masked(path)
        digests.append(digest)
        print(f"{digest}  {path} (build-IDs masked: {count})")
    if len(digests) == 2:
        same = digests[0] == digests[1]
        print("MATCH: identical except build-IDs" if same else "DIFFER: loaded bytes differ")
        return 0 if same else 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
