#!/usr/bin/env python3
"""Static unpacking helpers for Motorola firmware (host-only, parse-only).

Nothing extracted here is ever executed.

  bootloader <bootloader.img> <outdir>
      Split Motorola's "SINGLE_N_LONELY" container: 256-byte magic header,
      then entries of {char name[248]; u64le size; data; pad to 4 KiB},
      terminated by an entry named LONELY_N_SINGLE.
  abl <abl.elf> <out.bin>
      Decompress the EDK2 LZMA GUID-defined section (EE4E5898-3914-4259-
      9D6E-DC7BD79403CF) of ABL's firmware volume with Python's lzma.
  dtbs <concatenated.dtb> <outdir> <prefix>
      Split concatenated FDTs (vendor_boot dtb section).
"""
import hashlib
import lzma
import os
import struct
import sys
import uuid


def bootloader(img, out):
    d = open(img, "rb").read()
    if not d.startswith(b"SINGLE_N_LONELY"):
        sys.exit("not a SINGLE_N_LONELY container")
    os.makedirs(out, exist_ok=True)
    h = 0x100
    while h + 256 <= len(d):
        name = d[h:h + 248].split(b"\0")[0].decode()
        size, = struct.unpack("<Q", d[h + 248:h + 256])
        if name == "LONELY_N_SINGLE":
            print(f"{name:24s} (end marker)")
            break
        data = d[h + 256:h + 256 + size]
        safe = os.path.basename(name)
        if not safe or safe != name:
            sys.exit(f"refusing odd entry name {name!r}")
        open(os.path.join(out, safe), "wb").write(data)
        print(f"{name:24s} {size:10d} sha256={hashlib.sha256(data).hexdigest()}")
        h += 256 + ((size + 0xFFF) & ~0xFFF)
    if h + 256 != len(d):
        print(f"WARN container end 0x{h + 256:x} != file size 0x{len(d):x}")


def abl(elf, out):
    d = open(elf, "rb").read()
    g = uuid.UUID("ee4e5898-3914-4259-9d6e-dc7bd79403cf").bytes_le
    o = d.find(g)
    if o < 4:
        sys.exit("no LZMA GUID-defined section")
    sec = o - 4
    size = int.from_bytes(d[sec:sec + 3], "little")
    doff, = struct.unpack("<H", d[o + 16:o + 18])
    data = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(d[sec + doff:sec + size])
    open(out, "wb").write(data)
    print(f"ABL firmware volume: {len(data)} bytes, sha256={hashlib.sha256(data).hexdigest()}")


def dtbs(blob, out, prefix):
    d = open(blob, "rb").read()
    os.makedirs(out, exist_ok=True)
    o = i = 0
    while o + 8 <= len(d):
        magic, tot = struct.unpack(">LL", d[o:o + 8])
        if magic != 0xD00DFEED:
            break
        open(os.path.join(out, f"{prefix}-{i:02d}.dtb"), "wb").write(d[o:o + tot])
        o += tot
        i += 1
    print(f"{i} DTBs")


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    {"bootloader": bootloader, "abl": abl, "dtbs": dtbs}[cmd](*a)
