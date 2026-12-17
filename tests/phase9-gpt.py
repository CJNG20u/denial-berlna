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
assert next(n for d, i, _, n in entries if d == "a" and i == 0) == 16777216
assert not any(d == "a" and i == 3 for d, i, _, _ in entries)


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
        last_entry_lba = pos - 1
        if i == 3:
            if fault == "entry-outside":
                start = first - 1
            if fault == "entry-reversed":
                last_entry_lba = start - 1
            if fault == "entry-empty-name":
                name = ""
        guid = 1 if fault == "guid" else i
        if i == 3 and fault in ("entry-unique-guid", "entry-unique-guid-partial"):
            guid = 0
        struct.pack_into("<16s16sQQQ72s", table, 128*(i-1), b"type", bytes([guid]),
                         start, last_entry_lba, 0, name.encode("utf-16-le"))
    if fault in ("partial-unused-e3", "partial-unused-tail", "entry-unique-guid-partial"):
        unused_index = 3 if fault == "partial-unused-e3" else 128
        struct.pack_into("<16s16sQQQ72s", table, 128*(unused_index-1),
                         bytes(16), bytes([0xa5]), 2**64-1, 0, 0xdeadbeef,
                         "stale".encode("utf-16-le"))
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
    subprocess.run(["cc", "-DFIXTURE", "-DFIXTURE_DIAGNOSTICS", *flags,
                    "-o", work/"inspect"], check=True)
    subprocess.run(["cc", *flags, "-o", work/"inspect-host"], check=True)
    cases = {
        "": "", "compact": "", "compact-gap": "", "shifted": "",
        "header": "header-layout", "mirror": "table-pair",
        "label": "partition-label", "overlap": "entry-overlap",
        "size": "partition-size", "bounds": "entry-outside-usable",
        "missing": "partition-size", "guid": "entry-duplicate-guid",
        "count": "entry-format", "crc": "table-crc",
        "low": "reserved-space", "high": "reserved-space",
        "entry-unique-guid": "entry-unique-guid",
        "entry-reversed": "entry-range-order",
        "entry-outside": "entry-outside-usable",
        # Empty names are legal GPT strings; this known Motorola layout still
        # refuses one later as a reference-label mismatch.
        "entry-empty-name": "partition-label",
    }
    for side in ("primary", "backup"):
        for fault in ("header", "data", "wrap", "window"):
            cases[f"{side}-{fault}"] = f"{side}-location"
    for fault, expected in cases.items():
        fixture(work/"disk", fault)
        result = subprocess.run([work/"inspect", work/"disk"], capture_output=True, text=True)
        match = re.match(r"stage=([^ ]+)", result.stdout.strip())
        actual = match.group(1) if match else ""
        if result.returncode != int(bool(expected)) or actual != expected:
            sys.exit(f"unexpected parser result {fault=} {result.returncode=} {result.stdout=}")
    fixture(work/"disk", "partial-unused-tail")
    result = subprocess.run([work/"inspect", work/"disk"], capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"partially populated unused type-GUID entry rejected: {result.stdout=}")
    print("PASS partially populated zero-type entry is treated as unused")

    fixture(work/"disk", "partial-unused-e3", "a")
    result = subprocess.run([work/"inspect", work/"disk", "a"], capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"Motorola LUN-a unused entry 3 rejected: {result.stdout=}")
    print("PASS partial unused entry 3 on the reference 16 MiB LUN")

    fixture(work/"disk", "entry-unique-guid-partial")
    result = subprocess.run([work/"inspect", work/"disk"], capture_output=True, text=True)
    if (result.returncode != 1 or
            not re.search(r"stage=entry-unique-guid index=3 .*unused-partial=1",
                          result.stdout.strip())):
        sys.exit(f"missing bounded entry diagnostics: {result.returncode=} {result.stdout=}")
    print("PASS precise entry predicate and bounded unused-slot diagnostics")

    print(f"PASS four valid layouts and {sum(bool(v) for v in cases.values())} refusal cases")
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
