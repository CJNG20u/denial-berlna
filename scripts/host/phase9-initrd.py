"""Preserve the pinned newc archive except for the two root-transfer files."""
import gzip
import hashlib
import sys
from pathlib import Path

source, inspector, dest = map(Path, sys.argv[1:])
raw = source.read_bytes()
if hashlib.sha256(raw).hexdigest() != "80457d389b3a41da3cd249e40db696995428bcfe4849704f8997102e911edc5f":
    sys.exit("unexpected boot 17 archive")
step = Path(__file__).resolve().parents[2] / "kernel/phase9/discovery-step"
changes = {b"usr/bin/fetch-rootfs": (b"usr/bin/inspect-ufs", inspector.read_bytes()),
           b"usr/lib/berlna/rootfs-step": (b"usr/lib/berlna/rootfs-step", step.read_bytes())}
data = gzip.decompress(raw)
pos = 0
out = bytearray()
while True:
    header = bytearray(data[pos:pos+110])
    if header[:6] != b"070701":
        sys.exit("unexpected archive format")
    namesize, length = (int(header[k:k+8], 16) for k in (94, 54))
    name = data[pos+110:pos+109+namesize]
    start = (pos+110+namesize+3) & ~3
    end = (start+length+3) & ~3
    if name in changes:
        name, body = changes.pop(name)
        header[54:62] = f"{len(body):08x}".encode()
        header[94:102] = f"{len(name)+1:08x}".encode()
        out.extend(header + name + b"\0")
        out.extend(bytes(-len(out) % 4))
        out.extend(body)
        out.extend(bytes(-len(out) % 4))
    else:
        out.extend(data[pos:end])
    pos = end
    if name == b"TRAILER!!!":
        break
if changes or any(data[pos:]):
    sys.exit("archive layout mismatch")
out.extend(bytes(-len(out) % 512))
with dest.open("xb") as f:
    f.write(gzip.compress(out, mtime=0))
