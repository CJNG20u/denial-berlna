#!/usr/bin/env python3
"""P8-1T-ADSP: verify berlna's stock ADSP split image offline. HOST ONLY, READ ONLY.

Nothing here loads, executes, re-signs, squashes or copies firmware into the
repository. It reads private copies of stock split images and checks them;
digests are pinned in tests/fixtures/adsp-RELEASE.sha256 (hashes are public
facts; the blobs are not).

  inspect DIR                 structure and signature checks, no file pins;
                              prints the version strings and sha256 lines
  check --release R DIR       inspect, then every file against adsp-R.sha256
  pin --release R DIR         inspect, then write adsp-R.sha256 (refuses to
                              overwrite an existing pin file)
  compare DIR_A DIR_B         inspect both and report what differs
  sha256 --release R          print the pinned digests

Checks of `inspect`:
  - adsp.mdt is a QDSP6 ELF32 whose program headers name every segment, and
    adsp.mdt == adsp.b00 + adsp.b01 (ELF header + hash segment);
  - every non-empty segment has its adsp.bNN file of exactly that size, and
    no other adsp.b* file exists;
  - the SHA-384 hash table in the hash segment matches every segment;
  - the RSA-PSS (SHA-256) signature over header, metadata and hash table
    verifies with the attestation certificate, which chains through the
    Motorola Attestation CA to the pinned Motorola Root CA 723 (the root
    also carried by the phone's own abl_a/abl_b, xbl, tz and hyp);
  - attestation fields: SM7325 HW_ID / OEM 0x02E8, production (DEBUG 0);
  - every loadable segment is relocatable and the span fits adsp@86700000;
  - the image carries the charger domain's VAdc and static GPIO strings.
Source chains: 17-12 is the official package (radio.img -> NON-HLOS.bin ->
image/); 17-8-2 is the phone's /vendor/firmware_mnt/image, copied read-only
by the owner (docs/phase-8-adsp-firmware.md).
"""
import hashlib
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

EM_QDSP6 = 164
# kodiak.dtsi adsp_mem, equal to the stock reserved map (adsp@86700000).
CARVEOUT = (0x86700000, 0x2800000)
OU = {"SW_ID": "0000000000000002", "HW_ID": "001920E102E80000",
      "DEBUG": "0000000000000000", "APP_ID": "0000000000000000"}
OEM_ID = b"04 02E8 OEM_ID"
# SHA-256 of the DER "Root CA 723" certificate (O=Motorola Inc, OU=Motorola PKI).
ROOT_SHA256 = "ab8c46a42f23e5c053d422507a1a58b8341720696ba448370061e77ac5caf6f9"
# Strings the owner-firmware hypothesis rests on (reports/phase-8-adsp-ownership.md).
EVIDENCE = (b"/vadc/pm8350b", b"VAdc - failed to configure static GPIO", b"chg_therm")
RELEASES = ("17-12", "17-8-2")
FIXTURES = Path(__file__).resolve().parents[2] / "tests/fixtures"


def fail(msg):
    sys.exit("adsp-firmware: REFUSED: " + msg)


def regular(d, name):
    p = Path(d) / name
    if p.is_symlink() or not p.is_file():
        fail(f"{name}: not a regular file")
    return p.read_bytes()


def phdrs(elf):
    if elf[:4] != b"\x7fELF" or elf[4] != 1 or elf[5] != 1:
        fail("not a little-endian ELF32 image")
    machine, = struct.unpack_from("<H", elf, 18)
    phoff, = struct.unpack_from("<I", elf, 28)
    phentsize, phnum = struct.unpack_from("<HH", elf, 42)
    if machine != EM_QDSP6 or phentsize != 32 or not 3 <= phnum <= 99:
        fail("unexpected ELF header")
    if phoff + 32 * phnum > len(elf):
        fail("program headers outside adsp.mdt")
    return [dict(zip(("type", "off", "va", "pa", "filesz", "memsz", "flags", "align"),
                     struct.unpack_from("<8I", elf, phoff + 32 * i))) for i in range(phnum)]


def certs(chain):
    out, pos = [], 0
    while pos < len(chain) and chain[pos] == 0x30:
        n = chain[pos + 1]
        if n & 0x80:
            k = n & 0x7F
            length, head = int.from_bytes(chain[pos + 2:pos + 2 + k], "big"), 2 + k
        else:
            length, head = n, 2
        out.append(chain[pos:pos + head + length])
        pos += head + length
    if set(chain[pos:]) - {0xFF}:
        fail("non-padding data after the certificate chain")
    return out


def openssl(*args):
    return subprocess.run(["openssl", *args], capture_output=True, text=True)


def verify_signature(hs, words):
    meta = 48 + words[10] + words[11]
    sig_off = meta + words[5]
    sig = hs[sig_off:sig_off + words[7]]
    chain = certs(hs[sig_off + words[7]:sig_off + words[7] + words[9]])
    if words[7] != 256 or len(chain) != 3:
        fail("expected an RSA-2048 signature and a three-certificate chain")
    if hashlib.sha256(chain[2]).hexdigest() != ROOT_SHA256:
        fail("the chain does not end in the pinned Motorola Root CA 723")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for i, der in enumerate(chain):
            (t / f"c{i}.der").write_bytes(der)
            if openssl("x509", "-inform", "DER", "-in", t / f"c{i}.der", "-out", t / f"c{i}.pem").returncode:
                fail(f"certificate {i} does not parse")
        r = openssl("verify", "-purpose", "any", "-CAfile", t / "c2.pem", "-untrusted", t / "c1.pem", t / "c0.pem")
        if r.returncode or not r.stdout.strip().endswith(": OK"):
            fail("certificate chain does not verify: " + (r.stdout + r.stderr).strip()[:200])
        subject = openssl("x509", "-in", t / "c0.pem", "-noout", "-subject").stdout
        if "SHA256" not in subject:
            fail("attestation certificate does not declare SHA256")
        openssl("x509", "-in", t / "c0.pem", "-pubkey", "-noout", "-out", t / "att.pub")
        (t / "digest").write_bytes(hashlib.sha256(hs[:sig_off]).digest())
        (t / "sig").write_bytes(sig)
        r = openssl("pkeyutl", "-verify", "-pubin", "-inkey", t / "att.pub", "-in", t / "digest",
                    "-sigfile", t / "sig", "-pkeyopt", "rsa_padding_mode:pss",
                    "-pkeyopt", "digest:sha256", "-pkeyopt", "rsa_pss_saltlen:auto")
        if r.returncode or "Verified Successfully" not in r.stdout:
            fail("RSA-PSS signature over the hash segment does not verify")
    return hs


def inspect(d):
    d = Path(d)
    mdt = regular(d, "adsp.mdt")
    ph = phdrs(mdt)
    names = {f"adsp.b{i:02d}" for i, p in enumerate(ph) if p["filesz"]}
    present = {p.name for p in d.glob("adsp.b*")}
    if present != names:
        fail(f"segment files differ from the program headers: missing {sorted(names - present)}, "
             f"extra {sorted(present - names)}")
    segs = [regular(d, f"adsp.b{i:02d}") if p["filesz"] else b"" for i, p in enumerate(ph)]
    if mdt != segs[0] + segs[1]:
        fail(".mdt is not .b00 + .b01")
    hashseg = [i for i, p in enumerate(ph) if (p["flags"] >> 24) & 7 == 2]
    if hashseg != [1]:
        fail("hash segment is not segment 1")
    for i, p in enumerate(ph):
        if p["filesz"] != len(segs[i]):
            fail(f"segment {i} size differs from .b{i:02d}")
    loads = [p for p in ph if p["type"] == 1 and (p["flags"] >> 24) & 7 != 2]
    if not loads or not all((p["flags"] >> 27) & 1 for p in loads):
        fail("loadable segments are not all relocatable")
    lo = min(p["pa"] for p in loads)
    span = max(p["pa"] + p["memsz"] for p in loads) - lo
    if lo != CARVEOUT[0] or span > CARVEOUT[1]:
        fail("loadable span 0x%x at 0x%x does not fit adsp@86700000" % (span, lo))
    hs = segs[1]
    words = struct.unpack_from("<12I", hs, 0)
    if words[1] != 6 or words[5] != 48 * len(ph):
        fail("hash segment header version %d, table %d bytes" % (words[1], words[5]))
    table = 48 + words[10] + words[11]
    for i, seg in enumerate(segs):
        entry = hs[table + 48 * i: table + 48 * (i + 1)]
        # The hash segment itself and zero-filled (filesz 0) segments carry zeros.
        want = bytes(48) if i == 1 or not ph[i]["filesz"] else hashlib.sha384(seg).digest()
        if entry != want:
            fail(f"segment {i}: SHA-384 differs from the signed hash table")
    fields = {k.decode(): v.decode() for v, k in re.findall(rb"\d\d ([0-9A-F]{16}) ([A-Z_]+)", hs)}
    for k, v in OU.items():
        if fields.get(k) != v:
            fail(f"certificate {k} {fields.get(k)}, expected {v}")
    if OEM_ID not in hs:
        fail("not an OEM 0x02E8 image")
    verify_signature(hs, words)
    blob = b"".join(segs)
    for s in EVIDENCE:
        if s not in blob:
            fail(f"missing charger-domain evidence string {s.decode()}")
    version = dict(re.findall(rb"(QC_IMAGE_VERSION_STRING|IMAGE_VARIANT_STRING|OEM_IMAGE_VERSION_STRING)=([\x21-\x7e]+)", blob))
    files = {"adsp.mdt": mdt, **{f"adsp.b{i:02d}": s for i, s in enumerate(segs) if ph[i]["filesz"]}}
    return {
        "ph": ph, "files": files, "span": span,
        "version": {k.decode(): v.decode() for k, v in version.items()},
        "sha256": {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())},
    }


def summary(d, r):
    print(f"PASS ADSP {d}: {len(r['files'])} split files, QDSP6 ELF32, {len(r['ph'])} segments; SHA-384 table "
          "matches every segment; RSA-PSS SHA-256 signature verifies; chain to pinned Motorola Root CA 723; "
          f"HW_ID SM7325/OEM 0x02E8, production; relocatable span 0x{r['span']:x} fits the "
          f"0x{CARVEOUT[1]:x} carve-out at 0x{CARVEOUT[0]:x}; charger VAdc/static GPIO strings present")
    for k, v in sorted(r["version"].items()):
        print(f"  {k}={v}")


def pin_file(release):
    if release not in RELEASES:
        fail(f"unknown release {release}; known {', '.join(RELEASES)}")
    return FIXTURES / f"adsp-{release}.sha256"


def load_pins(release):
    p = pin_file(release)
    if not p.is_file():
        fail(f"no pin file {p.name}: run `pin --release {release} DIR` after the owner's copy")
    pins = {}
    for line in p.read_text().splitlines():
        digest, _, name = line.partition("  ")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not re.fullmatch(r"adsp\.(mdt|b\d\d)", name) or name in pins:
            fail("malformed pin file")
        pins[name] = digest
    return pins


def main(argv):
    if argv[:1] == ["inspect"] and len(argv) == 2:
        r = inspect(argv[1])
        summary(argv[1], r)
        for n, h in r["sha256"].items():
            print(f"{h}  {n}")
    elif argv[:2] == ["check", "--release"] and len(argv) == 4:
        pins = load_pins(argv[2])
        r = inspect(argv[3])
        if r["sha256"] != pins:
            bad = sorted(n for n in set(pins) | set(r["sha256"]) if pins.get(n) != r["sha256"].get(n))
            fail(f"differs from the pinned {argv[2]} files: {', '.join(bad)}")
        summary(argv[3], r)
        print(f"PASS pins: all {len(pins)} files equal tests/fixtures/adsp-{argv[2]}.sha256")
    elif argv[:2] == ["pin", "--release"] and len(argv) == 4:
        p = pin_file(argv[2])
        if p.exists():
            fail(f"{p.name} exists; pins are never overwritten")
        r = inspect(argv[3])
        summary(argv[3], r)
        p.write_text("".join(f"{h}  {n}\n" for n, h in r["sha256"].items()))
        print(f"WROTE {p.relative_to(FIXTURES.parents[1])}: {len(r['sha256'])} digests")
    elif argv[:1] == ["compare"] and len(argv) == 3:
        a, b = inspect(argv[1]), inspect(argv[2])
        summary(argv[1], a)
        summary(argv[2], b)
        same = sorted(n for n in a["sha256"] if a["sha256"][n] == b["sha256"].get(n))
        only = sorted(set(a["sha256"]) ^ set(b["sha256"]))
        diff = sorted(n for n in set(a["sha256"]) & set(b["sha256"]) if a["sha256"][n] != b["sha256"][n])
        print(f"COMPARE identical {len(same)}, different {len(diff)}, in one only {len(only)}")
        if diff:
            print("  different: " + " ".join(diff))
        if only:
            print("  in one only: " + " ".join(only))
        layout = [i for i in range(min(len(a["ph"]), len(b["ph"])))
                  if (a["ph"][i]["pa"], a["ph"][i]["memsz"], a["ph"][i]["flags"]) !=
                  (b["ph"][i]["pa"], b["ph"][i]["memsz"], b["ph"][i]["flags"])]
        print(f"  segments {len(a['ph'])} vs {len(b['ph'])}; address/size/flag differences in "
              f"{len(layout)} segment(s){': ' + ' '.join(map(str, layout)) if layout else ''}")
        for k in sorted(set(a["version"]) | set(b["version"])):
            va, vb = a["version"].get(k), b["version"].get(k)
            print(f"  {k}: {'same ' + va if va == vb else f'{va} -> {vb}'}")
    elif argv[:2] == ["sha256", "--release"] and len(argv) == 3:
        for n, h in sorted(load_pins(argv[2]).items()):
            print(f"{h}  {n}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
