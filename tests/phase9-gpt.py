"""Compile the Phase 9 inspector, then exercise its parser on sparse host files."""
import hashlib
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

repo = Path(__file__).resolve().parents[1]
source = repo / "kernel/phase9/inspect.c"
capture = Path(sys.argv[1]).read_bytes()
if hashlib.sha256(capture).hexdigest() != "aab9b2abe3e31b021bcff1fb25419f758ac7f25bb38522d04e7e753e62258469":
    sys.exit("wrong inventory")
entries = []
for line in capture.decode().splitlines():
    name, node, size = line.split()
    disk, index = re.fullmatch(r"/dev/block/sd([a-f])(\d*)", node).groups()
    assert re.fullmatch(r"[A-Za-z0-9_-]{1,36}", name)
    entries.append((disk, int(index or 0), name, int(size)))
assert len(entries) == 83 and ("e", 27, "userdata", 237371371520) in entries
assert all(0 <= i <= 128 for _, i, _, _ in entries)


def fixture(path, fault, disk="e"):
    size = next(n for d, i, _, n in entries if d == disk and i == 0)
    end = size // 4096 - 1
    count = 32 if fault in ("compact", "compact-gap") else 128
    table = bytearray(count * 128)
    first, last, primary, backup = 6, end-5, 2, end-4
    if fault == "shifted":
        first, last, primary, backup = 32, end-32, 28, end-31
    elif fault == "compact":
        primary = 5

    pos = 64
    for d, i, name, n in sorted(entries):
        if d != disk or not i:
            continue
        start = pos
        pos += n // 4096
        if i == 27:
            if fault == "label":
                name = "persist"
            if fault == "overlap":
                start -= 1
            if fault == "size":
                pos -= 1
            if fault == "bounds":
                pos = end
            if fault == "missing":
                continue
        guid = 1 if fault == "guid" else i
        struct.pack_into("<16s16sQQQ72s", table, 128*(i-1), b"type", bytes([guid]),
                         start, pos-1, 0, name.encode("utf-16-le"))
    with path.open("wb") as f:
        f.truncate(size)
        mbr = bytearray(512)
        mbr[450] = 0xee
        struct.pack_into("<II", mbr, 454, 1, end)
        mbr[510:] = b"\x55\xaa"
        f.write(mbr)
        table_crc = zlib.crc32(table)
        for at, other, start in ((1, end, primary), (end, 1, backup)):
            claimed = start
            if at == 1:
                claimed = {"primary-header": 1, "primary-data": 3,
                           "primary-wrap": 2**64-1, "primary-window": 29}.get(fault, start)
            else:
                claimed = {"backup-header": end-3, "backup-data": end-5,
                           "backup-wrap": 2**64-1, "backup-window": end-32}.get(fault, start)
            if fault == "primary-window":
                first = 33
            if fault == "backup-window":
                last = end-33
            if fault == "low":
                first = 5
            if fault == "high":
                last = end-4
            if at == end and fault == "mirror":
                table[0] ^= 1
            header = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536,
                               92, 0, 0, at, other, first, last, b"test", claimed,
                               129 if fault == "count" else count, 128, table_crc))
            struct.pack_into("<I", header, 16, zlib.crc32(header))
            if fault == "header" and at == end:
                header[0] ^= 1
            f.seek(4096 * at)
            f.write(header)
            f.seek(4096 * start)
            if fault == "crc" and at == 1:
                table[0] ^= 1
            f.write(table)


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    with (work/"inventory.h").open("w") as out:
        print("static const struct entry reference[] = {", file=out)
        for d, i, name, n in entries:
            print(f"""{{'{d}', {i}, "{name}", {n}ULL}},""", file=out)
        print("};", file=out)
    flags = ["-I", tmp, "-Wall", "-Wextra", "-Werror", "-O2", str(source)]
    subprocess.run(["cc", "-DFIXTURE", *flags, "-o", work/"inspect"], check=True)
    cases = {
        "": "", "compact": "", "compact-gap": "", "shifted": "",
        "header": "header-layout", "mirror": "table-pair",
        "label": "partition-label", "overlap": "overlap-or-guid",
        "size": "partition-size", "bounds": "entry", "missing": "partition-size",
        "guid": "overlap-or-guid", "count": "entry-format", "crc": "table-crc",
        "low": "reserved-space", "high": "reserved-space",
    }
    for side in ("primary", "backup"):
        for fault in ("header", "data", "wrap", "window"):
            cases[f"{side}-{fault}"] = f"{side}-location"
    for fault, expected in cases.items():
        fixture(work/"disk", fault)
        result = subprocess.run([work/"inspect", work/"disk"], capture_output=True, text=True)
        if result.returncode != int(bool(expected)) or result.stdout.strip() != expected:
            sys.exit(f"unexpected parser result {fault=} {result.returncode=} {result.stdout=}")
    print("PASS four GPT layouts and 20 refusals")
    if len(sys.argv) == 4 and sys.argv[3] == "--qemu-fixtures":
        target = Path(sys.argv[2])
        target.mkdir()
        for disk in "abcdef":
            fixture(target / disk, "compact-gap" if disk == "a" else "", disk)
        # Only change the transport path check in the emulated inspector.
        text = source.read_text().replace('"/1d84000.ufshc/"', '"/pci0000:00/"')
        (work/"pci.c").write_text(text)
        flags[-1] = work/"pci.c"
        subprocess.run(["aarch64-linux-gnu-gcc", "-static", "-s", *flags,
                        "-o", target/"pci-inspect"], check=True)
    elif len(sys.argv) == 3:
        subprocess.run(["aarch64-linux-gnu-gcc", "-static", "-s", *flags,
                        "-o", sys.argv[2]], check=True)
