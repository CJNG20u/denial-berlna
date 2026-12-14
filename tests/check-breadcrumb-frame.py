#!/usr/bin/env python3
"""Static check of the Phase 5H breadcrumb/simpledrm frame in a payload DTB.

Applies the same rules as bc_check() in kernel patch 0003 to the real payload
DTB, plus the runtime placements the fourth physical boot printed (U-Boot log),
so a payload change that would make the kernel refuse, or worse accept a
wrong frame, fails on the host:

  - exactly one /chosen simple-framebuffer, 2/2 cells, a8r8g8b8/x8r8g8b8,
    stride >= 4*width, stride % 4 == 0, height >= 6, page-aligned base,
    stride*height <= reg size;
  - the frame is wholly inside one no-map /reserved-memory region;
  - the frame overlaps no ramoops region, and none of the placements given
    with --avoid (e.g. the relocated FDT and initrd seen on hardware);
  - with --expect-status, the node status (diagnostic payload: okay,
    production/control DTB: disabled).

Usage: check-breadcrumb-frame.py payload.dtb [--expect-status okay]
           [--avoid NAME:BASE+SIZE ...]
"""

from __future__ import annotations

import argparse
import importlib.util
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mc", ROOT / "scripts/firmware/memory_contract.py")
mc = importlib.util.module_from_spec(spec)
sys.modules["mc"] = mc
spec.loader.exec_module(mc)

PAGE = 4096


def u32(node, name):
    v = node.props.get(name)
    if v is None or len(v) != 4:
        raise SystemExit(f"FAIL  framebuffer {name} missing or not one cell")
    return struct.unpack(">I", v)[0]


def cells_ok(node):
    return (node.props.get("#address-cells") == struct.pack(">I", 2)
            and node.props.get("#size-cells") == struct.pack(">I", 2))


def pairs(raw):
    if not raw or len(raw) % 16:
        return []
    return [struct.unpack(">QQ", raw[i:i + 16]) for i in range(0, len(raw), 16)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dtb")
    ap.add_argument("--expect-status")
    ap.add_argument("--avoid", action="append", default=[])
    a = ap.parse_args()
    fdt = mc.Fdt(Path(a.dtb).read_bytes(), a.dtb)
    chosen = next((c for c in fdt.root.children if c.name == "chosen"), None)
    if chosen is None or not cells_ok(chosen):
        raise SystemExit("FAIL  /chosen missing or not 2/2 cells")
    fbs = [c for c in chosen.children
           if b"simple-framebuffer\0" in c.props.get("compatible", b"")]
    if len(fbs) != 1:
        raise SystemExit(f"FAIL  expected one /chosen simple-framebuffer, found {len(fbs)}")
    fb = fbs[0]
    reg = pairs(fb.props.get("reg"))
    if len(reg) != 1:
        raise SystemExit("FAIL  framebuffer reg is not one 2/2-cell pair")
    base, size = reg[0]
    width, height, stride = u32(fb, "width"), u32(fb, "height"), u32(fb, "stride")
    fmt = fb.props.get("format", b"").rstrip(b"\0").decode()
    if fmt not in ("a8r8g8b8", "x8r8g8b8"):
        raise SystemExit(f"FAIL  format {fmt!r}")
    if not width or height < 6 or stride % 4 or stride // 4 < width:
        raise SystemExit("FAIL  geometry invalid")
    frame = stride * height
    if not size or frame > size or base % PAGE:
        raise SystemExit("FAIL  reg does not cover an aligned frame")
    status = fb.props.get("status", b"okay\0").rstrip(b"\0").decode()
    if a.expect_status and status != a.expect_status:
        raise SystemExit(f"FAIL  framebuffer status {status!r} (expected {a.expect_status!r})")

    rmem = next((c for c in fdt.root.children if c.name == "reserved-memory"), None)
    if rmem is None or not cells_ok(rmem):
        raise SystemExit("FAIL  /reserved-memory missing or not 2/2 cells")
    container = None
    avoid = []
    for node in rmem.children:
        for rb, rs in pairs(node.props.get("reg")):
            if b"ramoops\0" in node.props.get("compatible", b""):
                avoid.append((node.name, rb, rs))
            elif "no-map" in node.props and rb <= base and base + frame <= rb + rs:
                container = (node.name, rb, rs)
    if container is None:
        raise SystemExit("FAIL  frame is not inside a no-map reserved-memory region")
    for item in a.avoid:
        name, _, rng = item.partition(":")
        b, _, s = rng.partition("+")
        avoid.append((name, int(b, 0), int(s, 0)))
    for name, rb, rs in avoid:
        if base < rb + rs and rb < base + frame:
            raise SystemExit(f"FAIL  frame {base:#x}+{frame:#x} overlaps {name} {rb:#x}+{rs:#x}")
    print(f"PASS  frame {base:#x}+{frame:#x} ({width}x{height} stride {stride} {fmt}, status {status}) "
          f"inside no-map {container[0]} {container[1]:#x}+{container[2]:#x}; "
          f"clear of {', '.join(n for n, _, _ in avoid)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
