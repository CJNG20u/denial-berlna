#!/usr/bin/env python3
"""Check candidate images against an AVB hash descriptor (offline, read-only).

Answers "is this file the exact partition image that this vbmeta signs?" for a
named partition, using the salted SHA-256 from the descriptor. Useful for
recovery evidence: the installed vbmeta commits to a boot image by size and
digest, and any candidate can be tested without trusting its filename.

Usage:
    match_stock_image.py --vbmeta vbmeta.img --partition boot CANDIDATE...

Exit status: 0 if at least one candidate matches, 1 if none does, 2 on error.
The digest itself is not secret and may be printed; no device identifier is
read or printed.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
from pathlib import Path


def load_avb():
    spec = importlib.util.spec_from_file_location(
        "avb_verify", Path(__file__).with_name("avb_verify.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def descriptors(avb, vbmeta: Path, partition: str):
    parsed = avb.parse_vbmeta(vbmeta.read_bytes())
    for kind, name, size, salt, digest in avb.descriptors(parsed["desc"]):
        if kind == "hash" and name == partition:
            return size, salt, digest
    raise ValueError(f"{vbmeta}: no hash descriptor for {partition!r}")


def matches(avb, image: Path, size: int, salt: bytes, digest: bytes) -> bool:
    if image.stat().st_size < size:
        return False
    return avb.salted_digest(image, salt, size) == digest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vbmeta", type=Path, required=True)
    parser.add_argument("--partition", default="boot")
    parser.add_argument("candidates", nargs="+", type=Path)
    args = parser.parse_args(argv)

    avb = load_avb()
    try:
        size, salt, digest = descriptors(avb, args.vbmeta, args.partition)
    except (ValueError, OSError) as error:
        print(f"ERROR {error}", file=sys.stderr)
        return 2

    print(f"descriptor: {args.partition} image_size={size:,} "
          f"salt={len(salt)}B digest={digest.hex()}")
    found = 0
    for candidate in args.candidates:
        try:
            ok = matches(avb, candidate, size, salt, digest)
        except OSError as error:
            print(f"ERROR {candidate}: {error}", file=sys.stderr)
            continue
        if ok:
            found += 1
        print(f"{'MATCH  ' if ok else 'NO     '} {candidate.name} "
              f"({candidate.stat().st_size:,} bytes)")
    print(f"matches: {found}/{len(args.candidates)}")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
