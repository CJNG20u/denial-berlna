#!/usr/bin/env python3
"""Phase 6F: verify berlna's GPU firmware offline. HOST ONLY, READ ONLY.

Nothing here loads, executes, re-signs, squashes or copies firmware into the
repository. It reads private copies of the stock files and checks them
against digests pinned here (hashes are public facts; the blobs are not).

  zap DIR       the stock split ZAP (a660_zap.mdt, .b00-.b02) in DIR:
                pinned file digests, ELF layout, every segment against the
                SHA-384 table in the signed hash segment, and the Motorola
                certificate fields that bind it to SM7325 production parts
  microcode DIR stock a660_sqe.fw and a660_gmu.bin, against the stock and the
                linux-firmware digests pinned below
  sha256        print the stock-firmware.sha256 lines for the device tail

Source: official T1RMS33.1-110-17-12 package, radio.img (Motorola
SINGLE_N_LONELY container) -> NON-HLOS.bin (Android sparse) -> ext4 -> image/.
The same files are what berlna's own modem partition holds for that release.
"""
import hashlib
import re
import struct
import sys
from pathlib import Path

RELEASE = "T1RMS33.1-110-17-12"
ZAP = {
    "a660_zap.mdt": "48542b4a6ed00ff58dd632e6554abbac10eeee3a07c6677929d39a8c92538fa2",
    "a660_zap.b00": "ce73476cb8cf86abc79885ddc4e178dfa7884fc8f5ed7254b6d756a4244a23bf",
    "a660_zap.b01": "9c5afc4dac9472ef579c8c8fc9dc44eec5f97b49a8a29666806153664ace7e3e",
    "a660_zap.b02": "1a5fdbf458ea547c5459b301ab577a83461797b77bde9501fb48fc62d2d5f185",
}
STOCK_MICROCODE = {
    "a660_sqe.fw": "f911a4badf7b56719cb130492bc39f9edb85335f54e8b4983b5c67eb9e6204bb",
    "a660_gmu.bin": "6bb9360a1601253a86ee3ae1b9b916f5f1832a72d55e9b8573567f1740c94e2b",
}
# linux-firmware tag 20261124 (c46910a4cbd8332ac45205424c5383dfbcb99ac5), qcom/.
LINUX_FIRMWARE = {
    "a660_sqe.fw": "d222f3fe290ef0516ee0ec43082596bad2df0fcbc2e0bbb26987623cef90cf76",
    "a660_gmu.bin": "8acab7b417d9ebde89a1de9ae1e2c261d352fcab122e31ecd580cec9fe2ae5e7",
}
EM_QDSP6 = 164
# Certificate OU fields of the attestation certificate: SM7325 (MSM ID
# 0x1920E1), Motorola (OEM 0x02E8), any model, production (DEBUG 0).
OU = {"SW_ID": "0000000000000002", "HW_ID": "001920E102E80000", "DEBUG": "0000000000000000"}
OEM_ID = b"04 02E8 OEM_ID"
SIGNER = (b"Motorola Attestation CA", b"Motorola PKI")


def fail(msg):
    sys.exit("gpu-firmware: REFUSED: " + msg)


def read_pinned(d, name, digest):
    p = Path(d) / name
    if p.is_symlink() or not p.is_file():
        fail(f"{name}: not a regular file")
    data = p.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        fail(f"{name}: SHA-256 differs from the pinned {RELEASE} file")
    return data


def phdrs(elf):
    if elf[:4] != b"\x7fELF" or elf[4] != 1 or elf[5] != 1:
        fail("not a little-endian ELF32 image")
    machine, = struct.unpack_from("<H", elf, 18)
    phoff, = struct.unpack_from("<I", elf, 28)
    phentsize, phnum = struct.unpack_from("<HH", elf, 42)
    if machine != EM_QDSP6 or phentsize != 32 or not 0 < phnum <= 16:
        fail("unexpected ELF header")
    out = []
    for i in range(phnum):
        p_type, off, va, pa, filesz, memsz, flags, align = struct.unpack_from(
            "<8I", elf, phoff + 32 * i)
        out.append({"type": p_type, "off": off, "pa": pa, "filesz": filesz,
                    "memsz": memsz, "flags": flags})
    return out


def check_zap(d):
    files = {n: read_pinned(d, n, h) for n, h in ZAP.items()}
    mdt = files["a660_zap.mdt"]
    segs = [files[f"a660_zap.b{i:02d}"] for i in range(3)]
    if mdt != segs[0] + segs[1]:
        fail(".mdt is not .b00 + .b01")
    ph = phdrs(mdt)
    if len(ph) != 3:
        fail("expected three segments")
    hashseg = [i for i, p in enumerate(ph) if (p["flags"] >> 24) & 7 == 2]
    if hashseg != [1]:
        fail("hash segment is not segment 1")
    for i, p in enumerate(ph):
        if p["filesz"] != len(segs[i]):
            fail(f"segment {i} size differs from .b{i:02d}")
    # qcom_mdt_get_size(): the span of the loadable (PT_LOAD, non-hash)
    # segments must fit the 0x2000-byte no-map carve-out at 0x8b71a000.
    loads = [p for p in ph if p["type"] == 1 and (p["flags"] >> 24) & 7 != 2]
    span = max(p["pa"] + p["memsz"] for p in loads) - min(p["pa"] for p in loads)
    if not loads or span > 0x2000:
        fail("loadable span 0x%x exceeds the 0x2000-byte carve-out" % span)
    # Signed hash segment: 12-word header (version 6), then the QTI and OEM
    # metadata, then one SHA-384 per program header (zeros for itself).
    hs = segs[1]
    words = struct.unpack_from("<12I", hs, 0)
    if words[1] != 6:
        fail("hash segment header version %d" % words[1])
    table = 48 + words[10] + words[11]
    for i, seg in enumerate(segs):
        entry = hs[table + 48 * i: table + 48 * (i + 1)]
        want = bytes(48) if i == 1 else hashlib.sha384(seg).digest()
        if entry != want:
            fail(f"segment {i}: SHA-384 differs from the signed hash table")
    fields = {k.decode(): v.decode() for v, k in re.findall(rb"\d\d ([0-9A-F]{16}) ([A-Z_]+)", hs)}
    for k, v in OU.items():
        if fields.get(k) != v:
            fail(f"certificate {k} {fields.get(k)}, expected {v}")
    if OEM_ID not in hs or not all(s in hs for s in SIGNER):
        fail("not a Motorola-signed SM7325 image")
    print(f"PASS ZAP {RELEASE}: pinned split files, QDSP6 ELF32, {len(ph)} segments, "
          "SHA-384 table matches every segment, Motorola attestation chain, "
          "HW_ID SM7325/OEM 0x02E8, production (DEBUG 0); loadable span 0x%x fits the 0x2000 carve-out" % span)


def check_microcode(d):
    for name, digest in STOCK_MICROCODE.items():
        data = read_pinned(d, name, digest)
        lf = LINUX_FIRMWARE[name]
        rel = "identical to" if hashlib.sha256(data).hexdigest() == lf else "differs from"
        print(f"PASS {name}: stock {RELEASE} ({len(data)} bytes), {rel} linux-firmware 20261124")


def main(argv):
    if argv[:1] == ["zap"] and len(argv) == 2:
        check_zap(argv[1])
    elif argv[:1] == ["microcode"] and len(argv) == 2:
        check_microcode(argv[1])
    elif argv == ["sha256"]:
        for n in sorted(ZAP):
            print(f"{ZAP[n]}  {n}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
