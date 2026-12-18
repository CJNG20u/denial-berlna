#!/usr/bin/env python3
"""Host only. Replace the two console scripts in the pinned #26 ramdisk."""
import hashlib
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("OUT_DIR", ROOT.parent / "denial-berlna-out")).resolve()
BASE = OUT / "phonewave-berlna" / "UNSAFE-boot26"
IMAGE = "phonewave-berlna-boot26-UNSAFE.img"
sys.path.insert(0, str(ROOT / "scripts/firmware"))
from memory_contract import Fdt, parse_fit, verify_fit_hashes


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def once(text, before, after):
    require(text.count(before) == 1, "unexpected script layout")
    return text.replace(before, after)


def patch(name, body, probe):
    if name == b"init":
        # Keep PID 1, all mounts, gadget setup and the rescue loop. Only
        # the bridge can own ttyGS0. Signal after rescue setup completes.
        interactive = (b"\twhile :; do\n"
                       b"\t\t[ -c /dev/ttyGS0 ] && setsid sh -c 'exec sh -i </dev/ttyGS0 >/dev/ttyGS0 2>&1'")
        return once(body, interactive, b"\t: > /run/rescue-console\n\twhile :; do")
    require(name == b"usr/lib/berlna/phonewave-watch", "unexpected change")
    # Reuse #26 collection and enumeration. Route every marker through
    # the append log, with no history/live switch and no shared loop variable.
    watch = body.decode().split("# Send the marker history", 1)[0]
    watch = watch[:watch.index("# Started")] + watch[watch.index("PATH=/bin"):]
    watch = watch[:watch.index('    [ -e /run/usb-ready')] + watch[watch.index('}\n\n: > /run/markers'):]
    watch = once(watch, '    [ "$st" = configured ] && break',
                 '    [ "$st" = configured ] && [ -f /run/rescue-console ] && break')
    watch = once(watch, 'if [ "$st" != configured ]', 'if [ ! -f /run/rescue-console ] || [ "$st" != configured ]')
    console = (ROOT / "tools/phonewave/console27").read_text()
    return (watch + once(console, "@FIXED_PROBE@", shlex.quote(probe))).encode()


def repack(raw, probe):
    require(digest(raw) == "c484eef3ba480a7e0df2c97f27f3572014399a464badedaefd1704aeff1cafdf", "CPIO pin")
    changes = {b"init", b"usr/lib/berlna/phonewave-watch"}
    result = bytearray()
    pos = 0
    while True:
        header = bytearray(raw[pos:pos+110])
        require(header[:6] == b'070701', "newc magic")
        length, namesize = (int(header[i:i+8], 16) for i in (54, 94))
        name = raw[pos+110:pos+109+namesize]
        start = (pos + 110 + namesize + 3) & ~3
        end = (start + length + 3) & ~3
        if name in changes:
            changes.remove(name)
            data = patch(name, raw[start:start+length], probe)
            subprocess.run(["/bin/sh", "-n"], input=data, check=True)
            header[54:62] = f"{len(data):08x}".encode()
            result.extend(header + raw[pos+110:start] + data)
            result.extend(bytes(-len(result) % 4))
        else:
            result.extend(raw[pos:end])
        pos = end
        if name == b"TRAILER!!!":
            break
    require(not changes and not any(raw[pos:]), "archive layout")
    result.extend(bytes(-len(result) % 512))
    return result


def fit_items(blob):
    tree = Fdt(blob)
    items = parse_fit(tree)
    verify_fit_hashes(tree, items)
    return items


def build(dest):
    os.umask(0o077)
    dest = dest.resolve()
    require(not dest.is_relative_to(ROOT) and not dest.exists(), "fresh private directory required")
    require(digest((BASE/"SHA256SUMS").read_bytes()) ==
            "c7233bda8addb04863e46ff298d2195fb1b07edd40b3a02a0b5823f8bdd9bc27", "base manifest")
    for folder in (BASE, BASE/"monitor"):
        subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=folder, check=True)
    probe = runpy.run_path(str(BASE/"monitor/monitor.py"))["PROBE"]
    raw = subprocess.check_output(["zstd", "-qdc", BASE/"frame.zst"])
    archive = repack(raw, probe)
    frame = subprocess.check_output(["zstd", "-q", "-12", "-T1", "--zstd=wlog=21", "-c"], input=archive)
    require(subprocess.check_output(["zstd", "-qdc"], input=frame) == archive, "frame roundtrip")
    old = (BASE/"payload.itb").read_bytes()
    rd = fit_items(old)["ramdisk-1"].data
    require(rd == (BASE/"frame.zst").read_bytes().ljust(len(rd), b'\0'), "base frame")
    pad = len(rd) - len(frame)
    require(0 <= pad <= 65536, "frame does not fit")
    new = frame + bytes(pad)
    # Preserve every FIT byte except the fixed-size ramdisk and its hash.
    fit = once(old, rd, new)
    fit = once(fit, hashlib.sha256(rd).digest(), hashlib.sha256(new).digest())
    require(fit_items(fit)["ramdisk-1"].data == new, "ramdisk substitution")
    image = once((BASE/IMAGE).read_bytes(), old, fit)
    require(len(image) == 29609984 and len(fit) == 28683921 and image.index(fit) == 0xe2000, "geometry")
    dest.mkdir(mode=0o700)
    for path in ("kernel.gz", "payload.dtb", "cmdline", "DO-NOT-FLASH.txt"):
        shutil.copyfile(BASE/path, dest/path)
    shutil.copytree(BASE/"monitor", dest/"monitor")
    target = dest/"phonewave-berlna-boot27-UNSAFE.img"
    target.write_bytes(image)
    (dest/"payload.itb").write_bytes(fit)
    (dest/"ramdisk.cpio.zst").write_bytes(new)
    (dest/"frame.zst").write_bytes(frame)
    subprocess.run([sys.executable, "-I", "-B", ROOT/"tests/check-bootimg-v3.py", "boot", target,
                    OUT/"preserved-phase5h/artifacts/u-boot-berlna-diag.bin", dest/"payload.itb"], check=True)
    files = sorted(p for p in dest.rglob("*") if p.is_file())
    manifest = dest/"SHA256SUMS"
    manifest.write_text("".join(f"{digest(p.read_bytes())}  {p.relative_to(dest)}\n" for p in files))
    for folder in (dest, dest/"monitor"):
        subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=folder, check=True)
    print("frame", len(frame), "pad", pad, "CPIO", digest(archive))
    print("image", digest(image), "manifest", digest(manifest.read_bytes()))


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) == 2 else BASE.with_name("UNSAFE-boot27"))
