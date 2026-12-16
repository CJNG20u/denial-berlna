#!/usr/bin/env python3
"""Host test of scripts/host/adsp-firmware.py against mutated copies of the
private 17-12 ADSP image (skipped when absent). Copies live in a temporary
directory and are deleted; nothing is written to the repository."""
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts/host/adsp-firmware.py"
SRC = ROOT.parent / "denial-berlna-out/firmware-adsp/17-12"


def run(*args):
    return subprocess.run([sys.executable, "-I", "-B", str(TOOL), *map(str, args)],
                          capture_output=True, text=True)


if not (SRC / "adsp.mdt").is_file():
    print("SKIP private 17-12 ADSP image absent")
    sys.exit(0)
hs = (SRC / "adsp.b01").read_bytes()
w = struct.unpack_from("<12I", hs, 0)
table = 48 + w[10] + w[11]
sig = table + w[5]
chain = sig + w[7]


def flip(name, offset):
    def mutate(d):
        p = d / name
        b = bytearray(p.read_bytes())
        b[offset] ^= 1
        p.chmod(0o600)
        p.write_bytes(bytes(b))
        if name in ("adsp.b00", "adsp.b01"):  # keep .mdt == .b00 + .b01
            (d / "adsp.mdt").chmod(0o600)
            (d / "adsp.mdt").write_bytes((d / "adsp.b00").read_bytes() + (d / "adsp.b01").read_bytes())
    return mutate


def remove(name):
    return lambda d: (d / name).unlink()


def extra(d):
    shutil.copy(d / "adsp.b36", d / "adsp.b37")


def link(d):
    (d / "adsp.b20").unlink()
    (d / "adsp.b20").symlink_to(SRC / "adsp.b20")


cases = {
    "segment byte": (flip("adsp.b20", 100), "SHA-384 differs"),
    "hash table byte": (flip("adsp.b01", table + 48 * 5), "SHA-384 differs"),
    "signature byte": (flip("adsp.b01", sig + 17), "signature over the hash segment does not verify"),
    "attestation certificate byte": (flip("adsp.b01", chain + 300), ""),
    "root certificate byte": (flip("adsp.b01", chain + 3000), "Root CA 723"),
    "header byte (.mdt)": (flip("adsp.b00", 0x40), ""),
    "missing segment": (remove("adsp.b30"), "missing ['adsp.b30']"),
    "extra segment": (extra, "extra ['adsp.b37']"),
    "symlinked segment": (link, "not a regular file"),
    "missing .mdt": (remove("adsp.mdt"), "adsp.mdt: not a regular file"),
}
with tempfile.TemporaryDirectory() as t:
    good = run("inspect", SRC)
    assert good.returncode == 0 and "RSA-PSS SHA-256 signature verifies" in good.stdout, good.stderr
    assert run("check", "--release", "17-12", SRC).returncode == 0
    for name, (mutate, text) in cases.items():
        d = Path(t) / name.replace(" ", "-").replace("(", "").replace(")", "")
        shutil.copytree(SRC, d, symlinks=True)
        mutate(d)
        r = run("inspect", d)
        assert r.returncode and "REFUSED" in r.stderr and text in r.stderr, (name, r.stderr)
    # A valid image under the wrong release pins, and pin never overwrites.
    r = run("pin", "--release", "17-12", SRC)
    assert r.returncode and "never overwritten" in r.stderr
    r = run("check", "--release", "17-9", SRC)
    assert r.returncode and "unknown release" in r.stderr
print(f"PASS ADSP verifier: genuine 17-12 accepted; {len(cases)} mutations refused; pins never overwritten")
