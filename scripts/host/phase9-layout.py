#!/usr/bin/env python3
"""Offline only. Compare normalized LUN inventories. Never emit a device path."""

import argparse
import hashlib
import re
import stat
from collections import Counter
from pathlib import Path

REFERENCE = "aab9b2abe3e31b021bcff1fb25419f758ac7f25bb38522d04e7e753e62258469"
USERDATA = 237371371520


def inventory(raw):
    """Compare complete LUNs independently of Linux enumeration order."""
    disks, entries, names = {}, {}, set()
    for line in raw.decode("ascii").splitlines():
        name, path, size = line.split()
        match = re.fullmatch(r"/dev/block/(sd[a-z])([1-9][0-9]*)?", path)
        if not match or not size.isdecimal() or not int(size) or int(size) % 4096:
            raise ValueError("invalid inventory row")
        disk, index = match.groups()
        if not index:
            if name != disk or disk in disks:
                raise ValueError("invalid whole LUN")
            disks[disk] = int(size)
            continue
        key = disk, int(index)
        if key in entries or name in names:
            raise ValueError("duplicate partition")
        names.add(name)
        entries[key] = name, int(size)
    if len(disks) != 6 or any(d not in disks for d, _ in entries):
        raise ValueError("missing or unexpected LUN")
    if len(entries) != 77 or ("userdata", USERDATA) not in entries.values():
        raise ValueError("incomplete or unexpected partition inventory")
    return Counter((size, tuple(sorted((i, name, length)
                    for (d, i), (name, length) in entries.items() if d == disk)))
                   for disk, size in disks.items())


def compare(reference, observed):
    if hashlib.sha256(reference).hexdigest() != REFERENCE:
        raise ValueError("unrecognized backup inventory")
    if inventory(reference) != inventory(observed):
        raise ValueError("partition layout differs from captured inventory")


def load(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
        raise ValueError("expected a small regular inventory file")
    return path.read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("observed", type=Path)
    args = parser.parse_args()
    try:
        compare(load(args.reference), load(args.observed))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("Inventory match only. 6 LUNs, 76 protected partitions, "
          f"userdata {USERDATA} bytes. GPT boundaries and recovery unverified.")
