#!/usr/bin/env python3
"""Offline audit of a Motorola Software Fix recovery package (host-only).

Reads a package directory as extracted by Software Fix / Rescue and checks:

  * the flashfile.xml manifest: every listed file exists and its MD5 matches;
  * the build metadata (info.txt, signing-info.txt) and the CID agreement;
  * the v3 boot and vendor_boot headers and their section sizes;
  * the AVB chain: vbmeta signatures, key continuity, hash descriptors for the
    images that are present, and the rollback indices;
  * the SINGLE_N_LONELY GPT container: partition names and sizes;
  * the SINGLE_N_LONELY bootloader container: the partition recipe and payloads;
  * the super sparse chunks and the logical partition metadata inside them;
  * optionally, the AVB hashtree root digests over the super partitions.

It never writes to the package, never touches a device and never prints device
identifiers. Proprietary images are read in place and never copied.

Usage:
    scripts/firmware/audit_recovery_package.py <package-dir> [--json]
        [--verify-super] [--device-backup <dir>]

Status: PASS is verified, UNVERIFIED needs hardware or an external trust root,
FAIL is a concrete inconsistency. Exit status is 1 on any FAIL, else 0.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SINGLE_MAGIC = b"SINGLE_N_LONELY\0"
SPARSE_MAGIC = 0xED26FF3A
BLOCK = 4096
CHUNK_RAW, CHUNK_FILL, CHUNK_DONT_CARE = 0xCAC1, 0xCAC2, 0xCAC3
GPT_SECTOR = 4096  # Qualcomm UFS logical sector size; validated against images

REQUIRED = (
    "flashfile.xml", "servicefile.xml", "boot.img", "vendor_boot.img",
    "dtbo.img", "vbmeta.img", "vbmeta_system.img", "bootloader.img", "gpt.bin",
    "radio.img", "dspso.bin", "BTFM.bin", "logo.bin",
)


def load_avb():
    spec = importlib.util.spec_from_file_location(
        "avb_verify", Path(__file__).with_name("avb_verify.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class AuditError(ValueError):
    pass


def read_head(path: Path, size: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise AuditError(f"{path.name}: not a regular file")
    with path.open("rb") as handle:
        return handle.read(size)


def md5_of(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Package metadata
# ---------------------------------------------------------------------------

def parse_flashfile(path: Path) -> dict:
    root = ET.parse(path).getroot()
    header = root.find("header")
    if header is None:
        raise AuditError("flashfile.xml: no <header>")
    cid = header.find("cid_value")
    model = header.find("phone_model")
    version = header.find("software_version")
    steps = []
    for step in root.iter("step"):
        if step.get("filename"):
            steps.append({
                "operation": step.get("operation"),
                "partition": step.get("partition"),
                "filename": step.get("filename"),
                "md5": (step.get("MD5") or "").lower(),
            })
    if not steps:
        raise AuditError("flashfile.xml: no file steps")
    return {
        "model": model.get("model") if model is not None else None,
        "version": version.get("version") if version is not None else None,
        "cid": cid.get("value") if cid is not None else None,
        "steps": steps,
    }


def parse_info(text: str) -> dict:
    fields = {}
    for key, pattern in (
        ("sw_version", r"^SW Version:\s*(.+)$"),
        ("modem", r"^Modem Version:\s*(.+)$"),
        ("fsg", r"^FSG Version:\s*(.+)$"),
        ("mbm", r"^MBM Version:\s*(.+)$"),
        ("fingerprint", r"^Build Fingerprint:\s*(.+)$"),
        ("model", r"^Model Number:\s*(.+)$"),
        ("android", r"^Android Version:\s*(.+)$"),
        ("build_id", r"^Build Id:\s*(.+)$"),
        ("build_date", r"^Build Date:\s*(.+)$"),
    ):
        match = re.search(pattern, text, re.MULTILINE)
        if match:
            fields[key] = match.group(1).strip()
    return fields


def parse_signing(text: str) -> dict:
    fields = {}
    for key in ("HAB_PRODUCT", "HAB_SECURITY_VERSION", "HAB_CID",
                "HAB_CUSTOMER_REGION", "BOOTLOADER_ANTI_ROLLBACK_VER_SUM"):
        match = re.search(rf"^{key}\s*[= ]\s*(\S+)$", text, re.MULTILINE)
        if match:
            fields[key] = match.group(1)
    return fields


# ---------------------------------------------------------------------------
# Boot images
# ---------------------------------------------------------------------------

def parse_boot_v3(path: Path) -> dict:
    head = read_head(path, 4096)
    magic, kernel, ramdisk, os_version, header_size = struct.unpack_from("<8sIIII", head, 0)
    if magic != b"ANDROID!" or header_size != 1580:
        raise AuditError(f"{path.name}: not a v3 Android boot image")
    header_version = struct.unpack_from("<I", head, 40)[0]
    if header_version != 3:
        raise AuditError(f"{path.name}: header version {header_version}, expected 3")
    needed = 4096 + kernel + (-kernel % 4096) + ramdisk
    if needed > path.stat().st_size:
        raise AuditError(f"{path.name}: sections need {needed:,} bytes, file has "
                         f"{path.stat().st_size:,}")
    return {
        "header_version": header_version,
        "page_size": 4096,
        "kernel_size": kernel,
        "ramdisk_size": ramdisk,
        "os_version": os_version,
        "file_size": path.stat().st_size,
    }


def parse_vendor_boot_v3(path: Path) -> dict:
    head = read_head(path, 4096)
    magic, version, page, _kernel_addr, _ramdisk_addr, ramdisk = struct.unpack_from("<8s5I", head, 0)
    header_size, dtb_size = struct.unpack_from("<II", head, 2096)
    if (magic, version, page, header_size) != (b"VNDRBOOT", 3, 4096, 2112):
        raise AuditError(f"{path.name}: not a v3 vendor_boot image")
    needed = 4096 + ramdisk + (-ramdisk % 4096) + dtb_size
    if needed > path.stat().st_size:
        raise AuditError(f"{path.name}: sections need {needed:,} bytes, file has "
                         f"{path.stat().st_size:,}")
    cmdline = head[2112:2112 + 1536].split(b"\0")[0].decode("utf-8", "replace")
    return {
        "page_size": page,
        "vendor_ramdisk_size": ramdisk,
        "dtb_size": dtb_size,
        "cmdline": cmdline,
        "file_size": path.stat().st_size,
    }


# ---------------------------------------------------------------------------
# SINGLE_N_LONELY containers (GPT and bootloader images)
# ---------------------------------------------------------------------------

def container_entry(data: bytes, name_pos: int) -> dict:
    """An entry stores name at +256, a u64 size at +504, payload at +512."""
    header = name_pos - 256
    if header < 0:
        raise AuditError("container entry before file start")
    size = struct.unpack_from("<Q", data, header + 504)[0]
    start = header + 512
    if size == 0 or start + size > len(data):
        raise AuditError(f"container entry at {header:#x} has an invalid size")
    name = data[name_pos:name_pos + 256].split(b"\0")[0].decode("ascii", "replace")
    return {"name": name, "size": size, "offset": start}


def find_entries(data: bytes, names: list[str]) -> dict[str, dict]:
    found = {}
    for name in names:
        needle = name.encode() + b"\0"
        pos = 0
        while True:
            pos = data.find(needle, pos)
            if pos < 0:
                break
            try:
                entry = container_entry(data, pos)
            except AuditError:
                pos += 1
                continue
            # Reject textual mentions inside XML recipes.
            if entry["name"] == name:
                found.setdefault(name, entry)
            pos += 1
    return found


def parse_bootloader(path: Path, probes: tuple[str, ...]) -> dict:
    data = path.read_bytes()
    if not data.startswith(SINGLE_MAGIC):
        raise AuditError(f"{path.name}: missing SINGLE_N_LONELY magic")
    entries = find_entries(data, list(probes))
    if "default.xml" not in entries:
        raise AuditError(f"{path.name}: no default.xml recipe")
    recipe = data[entries["default.xml"]["offset"]:
                  entries["default.xml"]["offset"] + entries["default.xml"]["size"]]
    flashes = []
    for flash in ET.fromstring(recipe).iter("flash"):
        filename = flash.get("filename")
        entry = entries.get(filename)
        flashes.append({
            "partition": flash.get("partition"),
            "filename": filename,
            "size": entry["size"] if entry else None,
        })
    return {"flashes": flashes}


def parse_gpt_container(path: Path) -> dict:
    """Parse the partition tables inside Motorola's gpt.bin.

    The container holds one GPT per UFS LUN. Entries are 128 bytes and the LBA
    unit is 4096 bytes (confirmed against the captured partition images).
    """
    data = path.read_bytes()
    if not data.startswith(SINGLE_MAGIC):
        raise AuditError(f"{path.name}: missing SINGLE_N_LONELY magic")
    partitions = {}
    headers = []
    pos = 0
    while True:
        pos = data.find(b"EFI PART", pos)
        if pos < 0:
            break
        headers.append(pos)
        pos += 8
    for header in headers:
        # The entry array follows the header; names sit at entry + 56.
        region = data[header:header + 128 * 1024]
        for name_pos in range(56, len(region) - 72, 2):
            if not (0x20 <= region[name_pos] <= 0x7e and region[name_pos + 1] == 0):
                continue
            end = name_pos
            text = []
            while end < len(region) - 1 and 0x20 <= region[end] <= 0x7e and region[end + 1] == 0:
                text.append(chr(region[end]))
                end += 2
            if len(text) < 3:
                continue
            entry = header + name_pos - 56
            ptype = data[entry:entry + 16]
            if ptype == b"\0" * 16:
                continue
            first, last = struct.unpack_from("<QQ", data, entry + 32)
            if not (1 <= first <= last <= 10 ** 8):
                continue
            size = (last - first + 1) * GPT_SECTOR
            name = "".join(text)
            if name in partitions and partitions[name] != size:
                raise AuditError(f"gpt: {name} has two sizes")
            partitions[name] = size
    if not partitions:
        raise AuditError(f"{path.name}: no GPT partitions found")
    return {"headers": len(headers), "sizes": partitions}


# ---------------------------------------------------------------------------
# Sparse super
# ---------------------------------------------------------------------------

def sparse_files(pkg: Path) -> list[Path]:
    files = sorted(pkg.glob("super.img_sparsechunk.*"),
                   key=lambda p: int(p.name.rsplit(".", 1)[1]))
    if not files:
        raise AuditError("no super.img_sparsechunk.* files")
    indices = [int(p.name.rsplit(".", 1)[1]) for p in files]
    if indices != list(range(len(files))):
        raise AuditError(f"super sparse chunks are not contiguous: {indices}")
    return files


def parse_sparse_header(path: Path) -> dict:
    head = read_head(path, 4096)
    magic, major, minor, fhsz, chsz, blksz, blocks, chunks, _ = struct.unpack_from("<I4H4I", head, 0)
    if magic != SPARSE_MAGIC or major != 1 or fhsz != 28 or chsz != 12:
        raise AuditError(f"{path.name}: bad Android sparse header")
    return {"block_size": blksz, "blocks": blocks, "chunks": chunks,
            "image_size": blocks * blksz}


def super_image_size(files: list[Path]) -> int:
    sizes = {parse_sparse_header(p)["image_size"] for p in files}
    if len(sizes) != 1:
        raise AuditError(f"super chunks disagree on the image size: {sorted(sizes)}")
    return sizes.pop()


def read_super_prefix(files: list[Path], need: int) -> bytes:
    """Reconstruct [0, need) of the super image from the sparse chunks."""
    out = bytearray(need)
    pos = 0
    for path in files:
        with path.open("rb") as handle:
            head = handle.read(28)
            _magic, _maj, _minor, fhsz, chsz, blksz, _blocks, chunks, _ = \
                struct.unpack("<I4H4I", head)
            for _ in range(chunks):
                ctype, _res, cblocks, ctotal = struct.unpack("<2H2I", handle.read(12))
                n = cblocks * blksz
                if ctype == CHUNK_RAW:
                    body = handle.read(n)
                    if pos < need:
                        take = min(n, need - pos)
                        out[pos:pos + take] = body[:take]
                elif ctype == CHUNK_FILL:
                    value = handle.read(4)
                    if pos < need:
                        take = min(n, need - pos)
                        out[pos:pos + take] = value * (take // 4)
                else:
                    handle.seek(ctotal - 12, 1)
                pos += n
                if pos >= need:
                    return bytes(out)
    return bytes(out)


def parse_super_metadata(files: list[Path]) -> dict:
    prefix = read_super_prefix(files, 0x3000 + 0x10000)
    magic, struct_size = struct.unpack_from("<II", prefix, 0x1000)
    if magic != 0x616C4467:
        raise AuditError("super: missing LP geometry")
    checksum = prefix[0x1008:0x1028]
    geometry = bytearray(prefix[0x1000:0x1000 + struct_size])
    geometry[8:40] = b"\0" * 32
    checksum_ok = hashlib.sha256(geometry).digest() == checksum
    max_size, slots, lblock = struct.unpack_from("<III", prefix, 0x1000 + 40)
    header_at = 0x3000
    header = prefix[header_at:header_at + 128]
    hmagic, major, minor, hsize = struct.unpack_from("<IHHI", header, 0)
    if hmagic != 0x414C5030:
        raise AuditError("super: missing LP metadata header")
    hchecksum = header[12:44]
    tables_size = struct.unpack_from("<I", header, 44)[0]
    tchecksum = header[48:80]
    head = bytearray(header[:hsize])
    head[12:44] = b"\0" * 32
    tables = prefix[header_at + hsize:header_at + hsize + tables_size]
    header_ok = hashlib.sha256(head).digest() == hchecksum
    tables_ok = hashlib.sha256(tables).digest() == tchecksum
    if not (header_ok and tables_ok):
        raise AuditError("super: LP metadata checksum mismatch")

    def table(offset):
        return struct.unpack_from("<III", header, offset)

    part_t, ext_t = table(80), table(92)
    base = header_at + hsize
    poff, pnum, psize = part_t
    eoff, _enum, esize = ext_t
    partitions = {}
    for i in range(pnum):
        off = base + poff + i * psize
        name = prefix[off:off + 36].split(b"\0")[0].decode("ascii", "replace")
        _attrs, first, count, _group = struct.unpack_from("<IIII", prefix, off + 36)
        size = 0
        for e in range(first, first + count):
            eo = base + eoff + e * esize
            sectors = struct.unpack_from("<Q", prefix, eo)[0]
            size += sectors * 512
        partitions[name] = size
    return {"geometry_ok": checksum_ok, "metadata_ok": True,
            "block_size": lblock, "slots": slots, "max_size": max_size,
            "partitions": partitions}


def verify_super_hashtrees(pkg: Path, avb, files: list[Path]) -> list[dict]:
    """Compute dm-verity roots for the logical partitions AVB describes."""
    meta = parse_super_metadata(files)
    extents = []
    pos_by_file = []
    for path in files:
        pos = 0
        entries = []
        with path.open("rb") as handle:
            head = handle.read(28)
            _m, _a, _b, _fh, _ch, blksz, _blocks, chunks, _ = struct.unpack("<I4H4I", head)
            for _ in range(chunks):
                ctype, _res, cblocks, ctotal = struct.unpack("<2H2I", handle.read(12))
                n = cblocks * blksz
                body = handle.tell()
                if ctype == CHUNK_RAW:
                    entries.append([pos, pos + n, "raw", path, body])
                elif ctype == CHUNK_FILL:
                    value = handle.read(4)
                    entries.append([pos, pos + n, "fill", value])
                handle.seek(body + (ctotal - 12))
                pos += n
        extents.extend(entries)
        pos_by_file.append(pos)
    extents.sort()
    for i in range(1, len(extents)):
        if extents[i][0] < extents[i - 1][1]:
            raise AuditError("super: overlapping sparse extents")

    # Logical partition linear offsets from the extent table.
    starts = {}
    prefix = read_super_prefix(files, 0x3000 + 0x10000)
    header_at = 0x3000
    hsize = struct.unpack_from("<I", prefix, header_at + 8)[0]
    base = header_at + hsize
    poff, pnum, psize = struct.unpack_from("<III", prefix, header_at + 80)[0:3]
    eoff, _en, esize = struct.unpack_from("<III", prefix, header_at + 92)[0:3]
    for i in range(pnum):
        off = base + poff + i * psize
        name = prefix[off:off + 36].split(b"\0")[0].decode()
        _attrs, first, _count, _group = struct.unpack_from("<IIII", prefix, off + 36)
        eo = base + eoff + first * esize
        _sectors, target_type, target_data, _source = struct.unpack_from("<QIQI", prefix, eo)
        if target_type != 0:
            raise AuditError(f"super: {name} uses a non-linear extent")
        starts[name] = target_data * 512

    class Reader:
        def __init__(self, start, size):
            self.pos = start
            self.end = start + size
            self.idx = 0
            self.holes = 0
            while self.idx < len(extents) and extents[self.idx][1] <= start:
                self.idx += 1

        def read(self, n):
            want = min(n, self.end - self.pos)
            out = bytearray()
            while len(out) < want:
                if self.idx >= len(extents):
                    self.holes += want - len(out)
                    out += b"\0" * (want - len(out))
                    self.pos = self.end
                    break
                begin, stop, kind, *rest = extents[self.idx]
                if stop <= self.pos:
                    self.idx += 1
                    continue
                if begin > self.pos:
                    # Don't-care chunks are not written by the flasher; treat
                    # them as zero, which is what simg2img does, and let the
                    # AVB root digest decide whether that is correct.
                    hole = min(begin, self.pos + want - len(out)) - self.pos
                    self.holes += hole
                    out += b"\0" * hole
                    self.pos += hole
                    continue
                take = min(stop, self.pos + want - len(out)) - self.pos
                if kind == "raw":
                    path, offset = rest[0], rest[1] + (self.pos - begin)
                    with open(path, "rb") as handle:
                        handle.seek(offset)
                        piece = handle.read(take)
                    out += piece
                else:
                    out += rest[0] * (take // 4)
                self.pos += take
                if self.pos >= stop:
                    self.idx += 1
            return bytes(out)

    def root_digest(salt, reader, image_size, block):
        level = []
        for _ in range((image_size + block - 1) // block):
            data = reader.read(block)
            level.append(hashlib.sha256(salt + data.ljust(block, b"\0")).digest())
        level = b"".join(level)
        while len(level) > block:
            level += b"\0" * (-len(level) % block)
            level = b"".join(hashlib.sha256(salt + level[i:i + block]).digest()
                             for i in range(0, len(level), block))
        level += b"\0" * (block - len(level))
        return hashlib.sha256(salt + level[:block]).digest()

    results = []
    for vb in ("vbmeta.img", "vbmeta_system.img"):
        blob = (pkg / vb).read_bytes()
        v = avb.parse_vbmeta(blob)
        offset = 0
        while offset < len(v["desc"]):
            tag, size = struct.unpack_from(">QQ", v["desc"], offset)
            body = v["desc"][offset + 16:offset + 16 + size]
            if tag == 1:
                image_size, _tree_off, tree_size = struct.unpack_from(">QQQ", body, 4)
                _data_bs, hash_bs = struct.unpack_from(">II", body, 28)
                plen, slen = struct.unpack_from(">II", body, 88)
                name = body[164:164 + plen].split(b"\0")[0].decode()
                salt = body[164 + plen:164 + plen + slen]
                digest = body[164 + plen + slen:164 + plen + slen + 32]
                slot = name if name in starts else f"{name}_a"
                if slot not in starts:
                    results.append({"partition": name, "status": "SKIP",
                                    "detail": "no super extent"})
                else:
                    reader = Reader(starts[slot], image_size)
                    got = root_digest(salt, reader, image_size, hash_bs)
                    results.append({
                        "partition": name,
                        "status": "PASS" if got == digest else "FAIL",
                        "image_size": image_size,
                        "tree_size": tree_size,
                        "zero_filled": reader.holes,
                        "vbmeta": vb,
                    })
            offset += 16 + size
    return results


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

class Report:
    def __init__(self):
        self.items = []

    def add(self, name, status, detail):
        self.items.append({"name": name, "status": status, "detail": detail})

    def check(self, name, action):
        try:
            detail = action()
            self.add(name, "PASS", detail or "ok")
        except AuditError as error:
            self.add(name, "FAIL", str(error))
        except (ValueError, ET.ParseError, struct.error) as error:
            self.add(name, "FAIL", f"{type(error).__name__}: {error}")

    @property
    def status(self):
        statuses = [item["status"] for item in self.items]
        for status in ("FAIL", "UNVERIFIED"):
            if status in statuses:
                return status
        return "PASS" if statuses else "UNVERIFIED"

    def print(self):
        for item in self.items:
            print(f"{item['status']:10s} {item['name']}: {item['detail']}")
        print(f"package: {self.status}")

    def as_json(self):
        return json.dumps({"status": self.status, "checks": self.items},
                          indent=2, sort_keys=True)


def audit(pkg: Path, verify_super: bool, device: Path | None) -> Report:
    avb = load_avb()
    report = Report()

    def structure():
        missing = [name for name in REQUIRED if not (pkg / name).is_file()]
        if missing:
            raise AuditError("missing: " + ", ".join(missing))
        return f"{len(REQUIRED)} required files present"

    report.check("package structure", structure)

    manifest = {}

    def parse_manifest():
        nonlocal manifest
        manifest = parse_flashfile(pkg / "flashfile.xml")
        service = parse_flashfile(pkg / "servicefile.xml")
        if service["steps"] != manifest["steps"]:
            raise AuditError("flashfile.xml and servicefile.xml disagree on files")
        return (f"{len(manifest['steps'])} flash steps, model "
                f"{manifest['model']}, cid {manifest['cid']}")

    report.check("manifest", parse_manifest)

    def metadata():
        candidates = list(pkg.glob("*.info.txt"))
        if len(candidates) != 1:
            raise AuditError("cannot find the package info.txt")
        info = parse_info(candidates[0].read_text())
        signing = parse_signing((pkg / "signing-info.txt").read_text())
        cid = manifest.get("cid")
        if signing.get("HAB_CID") and cid:
            if int(signing["HAB_CID"], 0) != int(cid, 0):
                raise AuditError("signing-info CID disagrees with flashfile CID")
        for key in ("sw_version", "model", "build_date"):
            if key not in info:
                raise AuditError(f"info.txt lacks {key}")
        return (f"{info['build_id']} ({info['build_date']}), "
                f"HAB {signing.get('HAB_PRODUCT')} cid {signing.get('HAB_CID')} "
                f"security version {signing.get('HAB_SECURITY_VERSION')}, "
                f"rollback sum {signing.get('BOOTLOADER_ANTI_ROLLBACK_VER_SUM')}")

    report.check("build metadata", metadata)

    def manifest_hashes():
        bad = []
        for step in manifest["steps"]:
            path = pkg / step["filename"]
            if not path.is_file():
                bad.append(f"{step['filename']}: missing")
                continue
            if md5_of(path) != step["md5"]:
                bad.append(f"{step['filename']}: md5 mismatch")
        if bad:
            raise AuditError("; ".join(bad))
        return f"all {len(manifest['steps'])} manifest MD5s match"

    report.check("manifest checksums", manifest_hashes)

    def boot_headers():
        boot = parse_boot_v3(pkg / "boot.img")
        vendor = parse_vendor_boot_v3(pkg / "vendor_boot.img")
        return (f"boot v{boot['header_version']} kernel {boot['kernel_size']:,} "
                f"ramdisk {boot['ramdisk_size']:,}; "
                f"vendor_boot ramdisk {vendor['vendor_ramdisk_size']:,} "
                f"dtb {vendor['dtb_size']:,}")

    report.check("boot image headers", boot_headers)

    def avb_chain():
        top = avb.parse_vbmeta((pkg / "vbmeta.img").read_bytes())
        chain = [("vbmeta", top)]
        for kind, name, _location, _none, delegated in avb.descriptors(top["desc"]):
            if kind != "chain":
                continue
            child = avb.parse_vbmeta((pkg / f"{name}.img").read_bytes())
            if child["pk"] != delegated:
                raise AuditError(f"{name}: chained key does not match the parent")
            chain.append((name, child))
        keys = set()
        rollback = {}
        for name, v in chain:
            hash_ok, sig_ok, sha1 = avb.check_signature(v)
            if not (hash_ok and sig_ok):
                raise AuditError(f"{name}: AVB signature invalid")
            keys.add(sha1)
            rollback[name] = v["rollback"]
        if len(keys) != 1:
            raise AuditError("different AVB signing keys inside one chain")
        # Hash descriptors for the images this package ships.
        for name, v in chain:
            for kind, part, size, salt, digest in avb.descriptors(v["desc"]):
                if kind != "hash":
                    continue
                image = pkg / f"{part}.img"
                if not image.is_file():
                    continue
                if avb.salted_digest(image, salt, size) != digest:
                    raise AuditError(f"{part}: hash descriptor mismatch")
        return (f"{len(chain)} vbmeta structs, rollback "
                f"{rollback}, key {sorted(keys)[0]}")

    report.check("AVB chain", avb_chain)

    def gpt():
        table = parse_gpt_container(pkg / "gpt.bin")
        sizes = table["sizes"]
        expected = {
            "super": 15_854_469_120,
            "boot_a": 100_663_296,
            "vendor_boot_a": 100_663_296,
            "dtbo_a": 25_165_824,
            "abl_a": 1_048_576,
        }
        for name, size in expected.items():
            if name in sizes and sizes[name] != size:
                raise AuditError(f"gpt: {name} is {sizes[name]:,}, expected {size:,}")
        return f"{table['headers']} LUN tables, {len(sizes)} partitions, super {sizes.get('super', 0):,}"

    report.check("partition table", gpt)

    def bootloader():
        probes = ("tz.mbn", "hyp.mbn", "devcfg.mbn", "keymaster.mbn",
                  "storsec.mbn", "uefi_sec.mbn", "prov64.mbn", "abl.elf",
                  "aop.mbn", "qupfw.elf", "cpucp.elf", "shrm.elf",
                  "xbl_config.elf", "xbl.elf", "default.xml")
        info = parse_bootloader(pkg / "bootloader.img", probes)
        missing = [f["filename"] for f in info["flashes"] if f["size"] is None]
        if missing:
            raise AuditError("bootloader payloads missing: " + ", ".join(missing))
        table = parse_gpt_container(pkg / "gpt.bin")["sizes"]
        for flash in info["flashes"]:
            partition = f"{flash['partition']}_a"
            if partition in table and flash["size"] > table[partition]:
                raise AuditError(
                    f"{flash['filename']} ({flash['size']:,}) exceeds {partition} "
                    f"({table[partition]:,})")
        return f"{len(info['flashes'])} boot-chain partitions fit their GPT slots"

    report.check("bootloader container", bootloader)

    def image_sizes():
        table = parse_gpt_container(pkg / "gpt.bin")["sizes"]
        mapping = {
            "boot.img": "boot_a", "vendor_boot.img": "vendor_boot_a",
            "dtbo.img": "dtbo_a", "vbmeta.img": "vbmeta_a",
            "vbmeta_system.img": "vbmeta_system_a", "radio.img": "modem_a",
            "dspso.bin": "dsp_a", "BTFM.bin": "bluetooth_a",
            "logo.bin": "logo_a",
        }
        for filename, partition in mapping.items():
            path = pkg / filename
            size = path.stat().st_size
            if partition not in table:
                raise AuditError(f"{partition}: not in the GPT")
            if size > table[partition]:
                raise AuditError(f"{filename} ({size:,}) exceeds {partition} "
                                 f"({table[partition]:,})")
        return f"{len(mapping)} images fit their partitions"

    report.check("image sizes", image_sizes)

    def super_chunks():
        files = sparse_files(pkg)
        size = super_image_size(files)
        table = parse_gpt_container(pkg / "gpt.bin")
        if table["sizes"].get("super") != size:
            raise AuditError(
                f"super sparse size {size:,} != GPT super {table['sizes'].get('super')}")
        meta = parse_super_metadata(files)
        names = ", ".join(sorted(meta["partitions"]))
        return (f"{len(files)} chunks, {size:,} bytes, logical partitions: {names}")

    report.check("super sparse chunks", super_chunks)

    if verify_super:
        def super_hashtree():
            files = sparse_files(pkg)
            results = verify_super_hashtrees(pkg, avb, files)
            failed = [r for r in results if r["status"] == "FAIL"]
            if failed:
                raise AuditError("; ".join(r["partition"] for r in failed))
            done = [r for r in results if r["status"] == "PASS"]
            return (f"{len(done)} logical partitions verified: "
                    + ", ".join(r["partition"] for r in done))

        report.check("super AVB hashtrees", super_hashtree)

    if device:
        def compare():
            images = device
            pairs = {
                "abl.elf": "abl_a.img", "xbl.elf": "xbl_a.img",
                "tz.mbn": "tz_a.img", "hyp.mbn": "hyp_a.img",
                "devcfg.mbn": "devcfg_a.img", "keymaster.mbn": "keymaster_a.img",
                "storsec.mbn": "storsec_a.img", "uefi_sec.mbn": "uefisecapp_a.img",
                "prov64.mbn": "prov_a.img", "aop.mbn": "aop_a.img",
                "qupfw.elf": "qupfw_a.img", "cpucp.elf": "cpucp_a.img",
                "shrm.elf": "shrm_a.img", "xbl_config.elf": "xbl_config_a.img",
                "boot.img": "boot_a.img", "vendor_boot.img": "vendor_boot_a.img",
                "dtbo.img": "dtbo_a.img",
            }
            data = (pkg / "bootloader.img").read_bytes()
            boot = find_entries(data, [n for n in pairs if n not in
                                       ("boot.img", "vendor_boot.img", "dtbo.img")])
            same, differ = [], []
            for name, backup in pairs.items():
                target = images / backup
                if not target.is_file():
                    continue
                if name in boot:
                    payload = data[boot[name]["offset"]:
                                   boot[name]["offset"] + boot[name]["size"]]
                else:
                    payload = (pkg / name).read_bytes()
                with target.open("rb") as handle:
                    head = handle.read(len(payload))
                (same if head == payload else differ).append(name)
            if not same and not differ:
                raise AuditError("no comparable images in the backup")
            return (f"identical: {', '.join(sorted(same)) or 'none'}; "
                    f"different: {len(differ)} images")

        report.check("device comparison", compare)

    report.add("HAB authentication", "UNVERIFIED",
               "Qualcomm/Motorola root CA not available offline; the boot-chain "
               "signature is self-consistent metadata only")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("package", type=Path)
    parser.add_argument("--device-backup", type=Path)
    parser.add_argument("--verify-super", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.package.is_dir():
        print(f"FAIL      package: {args.package} is not a directory", file=sys.stderr)
        return 2
    report = audit(args.package, args.verify_super, args.device_backup)
    if args.json:
        print(report.as_json())
    else:
        report.print()
    return 1 if report.status == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
