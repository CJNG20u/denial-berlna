#!/usr/bin/env python3
"""Host-only ABL memory placement contract for the berlna chainload.

This module reads *offline* copies of the previous-bootloader (Qualcomm ABL)
devicetree and of our own build artifacts, then answers one question:

    Does every memory range this boot path will touch lie inside an
    ABL-reported DRAM bank, avoid every firmware reservation, avoid every
    other stage's buffer, and stay within its own buffer?

It never opens a block device, never follows a symlink and never talks to a
phone. It is deliberately fail-closed: a missing input, an unknown placement
that no runtime guard covers, an overlap, an overflow or an unaligned range is
rejected instead of being ignored.

Evidence model
--------------
* ABL /memory banks, the /chosen initrd range and /reserved-memory come from
  the live FDT captured in Phase 3.6 (private; never committed).
* U-Boot's allocator behaviour is taken from the pinned U-Boot v2026.10 tree
  (`arch/arm/mach-snapdragon/board.c`, `lib/lmb.c`, `common/board_f.c`,
  `arch/arm/lib/image.c`).
* The kernel/initramfs/DTB/FIT sizes come from our own build artifacts.

What the model is (Phase 5G)
----------------------------
A *placement* model: it proves that the boot-path buffers can be placed
without overlap for the supplied inputs. It reproduces lib/lmb.c's top-down,
2 MiB-aligned search and the C return contract (lmb_alloc_mem() == 0 means
success; berlna_alloc_env() also rejects an address of 0, a misaligned address
and an address outside the banks). It cannot prove that compiled C code tests
that result correctly. tests/check-lmb-calls.py checks the compiled branches,
and tests/qemu-chainload.sh runs the same sequence against the real lib/lmb.c.

The U-Boot footprint is estimated from the image size, CONFIG_SYS_MALLOC_LEN,
CONFIG_STACK_SIZE and an 8 MiB margin, so concrete addresses are approximate
(probably a few MiB lower than on hardware). The estimate is split as
lib/lmb.c's lmb_reserve_uboot_region() does: the relocation window
[start_addr_sp, ram_top), which board_check_relocation() guards at runtime,
and the CONFIG_STACK_SIZE stack reservation below start_addr_sp. That second
part is covered at runtime only by LMB: an overlapping ABL FDT/initrd
reservation fails with -EEXIST (fatal beacon 56/57).

The tool distinguishes:

  PASS        statically proven for the supplied inputs
  GUARDED     cannot be proven offline, but a reviewed fail-closed runtime
              check covers it (currently only the ABL-FDT relocation overlap)
  UNVERIFIED  cannot be proven and no guard is present -> exit status 2
  FAIL        a concrete contract violation             -> exit status 1

Usage
-----
    scripts/firmware/memory_contract.py \
        --abl-fdt live-abl-fdt.dtb \
        --control-dtb u-boot-berlna-control.dtb \
        --payload-dtb sm7325-motorola-berlna-payload.dtb \
        --uboot u-boot-berlna.bin --kernel Image \
        --fit payload.itb --initramfs initramfs.cpio.gz \
        --uboot-config config-u-boot-berlna \
        --runtime-reloc-guard

See docs/abl-memory-contract.md for the reasoning and open items.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

PAGE_SIZE = 0x1000
ARM64_IMAGE_MAGIC = 0x644D5241
FDT_MAGIC = 0xD00DFEED
MAX_INPUT = 256 * 1024 * 1024
MAX_BANKS = 24  # CONFIG_NR_DRAM_BANKS in the chainload build
LMB_ALIGN = 2 * 1024 * 1024
U64_LIMIT = 1 << 64


class ContractError(ValueError):
    """A concrete contract violation (unsafe layout)."""


class InputError(ValueError):
    """A missing, malformed or unsupported input (cannot decide)."""


# ---------------------------------------------------------------------------
# Input safety: no symlinks, no devices, no arbitrary huge files.
# ---------------------------------------------------------------------------

def read_regular_file(path: Path) -> bytes:
    """Read a regular file without following a symlink or opening a device.

    Refusing FIFOs, directories, character/block devices and symlinks is what
    keeps this host-side verifier from accidentally touching persistent
    storage or a live device node.
    """
    try:
        info = path.lstat()
    except OSError as error:
        raise InputError(f"{path}: cannot stat: {error}") from error
    if stat.S_ISLNK(info.st_mode):
        raise InputError(f"{path}: refusing to follow a symlink")
    if not stat.S_ISREG(info.st_mode):
        raise InputError(f"{path}: refusing a non-regular file")
    if info.st_size <= 0:
        raise InputError(f"{path}: empty file")
    if info.st_size > MAX_INPUT:
        raise InputError(f"{path}: larger than {MAX_INPUT} bytes")
    with path.open("rb") as handle:
        return handle.read()


# ---------------------------------------------------------------------------
# Minimal defensive FDT parser (enough for /memory, /chosen, reserved-memory)
# ---------------------------------------------------------------------------

FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9

FDT_HEADER = struct.Struct(">10I")


@dataclass
class FdtNode:
    name: str
    props: dict[str, bytes] = field(default_factory=dict)
    children: list["FdtNode"] = field(default_factory=list)


class Fdt:
    def __init__(self, data: bytes, label: str = "fdt"):
        self.data = data
        self.label = label
        self.root: FdtNode | None = None
        self.mem_rsv: list[tuple[int, int]] = []
        self._parse()

    def _fail(self, message: str) -> None:
        raise InputError(f"{self.label}: {message}")

    def _parse(self) -> None:
        data = self.data
        if len(data) < FDT_HEADER.size:
            self._fail("shorter than an FDT header")
        magic, totalsize, off_struct, off_strings, off_rsv, version, \
            last_comp, _cpu, size_strings, size_struct = FDT_HEADER.unpack_from(data)
        if magic != FDT_MAGIC:
            self._fail("bad FDT magic")
        if version < 16 or last_comp > 17:
            self._fail(f"unsupported FDT version {version}/{last_comp}")
        if totalsize != len(data):
            self._fail(f"totalsize {totalsize} != {len(data)} bytes (truncated or padded)")
        for name, start, size in (("struct", off_struct, size_struct),
                                  ("strings", off_strings, size_strings),
                                  ("mem_rsvmap", off_rsv, 0)):
            if start < FDT_HEADER.size or start > totalsize:
                self._fail(f"{name} offset outside the blob")
            if start + size > totalsize:
                self._fail(f"{name} block outside the blob")
        if off_rsv + 16 > totalsize:
            self._fail("memory reservation map outside the blob")
        if size_struct % 4 or size_strings == 0:
            self._fail("misaligned struct block or empty strings block")

        # Memory reservation map: (address, size) pairs terminated by 0,0.
        cursor = off_rsv
        while True:
            if cursor + 16 > totalsize:
                self._fail("unterminated memory reservation map")
            address, size = struct.unpack_from(">QQ", data, cursor)
            cursor += 16
            if address == 0 and size == 0:
                break
            if address + size > U64_LIMIT:
                self._fail("overflowing memory reservation")
            self.mem_rsv.append((address, size))

        strings = data[off_strings:off_strings + size_strings]

        def string_at(offset: int) -> str:
            if offset >= len(strings):
                self._fail("property name offset outside strings block")
            end = strings.find(b"\0", offset)
            if end < 0:
                self._fail("unterminated property name")
            try:
                return strings[offset:end].decode("utf-8")
            except UnicodeDecodeError as error:
                self._fail(f"non-UTF-8 property name: {error}")

        stack: list[FdtNode] = []
        cursor = off_struct
        end_struct = off_struct + size_struct
        ended = False
        while cursor + 4 <= end_struct:
            (token,) = struct.unpack_from(">I", data, cursor)
            cursor += 4
            if token == FDT_NOP:
                continue
            if token == FDT_BEGIN_NODE:
                end = data.find(b"\0", cursor, end_struct)
                if end < 0:
                    self._fail("unterminated node name")
                try:
                    name = data[cursor:end].decode("utf-8")
                except UnicodeDecodeError as error:
                    self._fail(f"non-UTF-8 node name: {error}")
                cursor = (end + 1 + 3) & ~3
                if cursor > end_struct:
                    self._fail("node name overruns the struct block")
                node = FdtNode(name)
                if stack:
                    stack[-1].children.append(node)
                elif self.root is None:
                    self.root = node
                else:
                    self._fail("multiple root nodes")
                stack.append(node)
                continue
            if token == FDT_END_NODE:
                if not stack:
                    self._fail("unbalanced end-node token")
                stack.pop()
                continue
            if token == FDT_PROP:
                if not stack:
                    self._fail("property outside a node")
                if cursor + 8 > end_struct:
                    self._fail("truncated property header")
                length, nameoff = struct.unpack_from(">II", data, cursor)
                cursor += 8
                if cursor + length > end_struct:
                    self._fail("property data overruns the struct block")
                name = string_at(nameoff)
                if name in stack[-1].props:
                    self._fail(f"duplicate property {name!r}")
                stack[-1].props[name] = data[cursor:cursor + length]
                cursor = (cursor + length + 3) & ~3
                continue
            if token == FDT_END:
                ended = True
                break
            self._fail(f"unknown FDT token {token}")
        if not ended:
            self._fail("missing FDT_END token")
        if stack:
            self._fail("unclosed node(s) at FDT_END")
        if self.root is None:
            self._fail("no root node")

    # -- accessors ---------------------------------------------------------
    @staticmethod
    def _norm(path: str) -> str:
        return "/" if path in ("", "/") else path.rstrip("/")

    def node(self, path: str) -> FdtNode | None:
        path = self._norm(path)
        if path == "/":
            return self.root
        node = self.root
        for part in path.lstrip("/").split("/"):
            # libfdt matches "memory" to "memory@80000000"; mirror only this
            # unit-address tolerance, which U-Boot's fdt_path_offset relies on.
            exact = next((c for c in node.children if c.name == part), None)
            if exact is None:
                exact = next((c for c in node.children
                              if c.name.split("@", 1)[0] == part), None)
            if exact is None:
                return None
            node = exact
        return node

    def get(self, path: str, prop: str) -> bytes | None:
        node = self.node(path)
        return None if node is None else node.props.get(prop)

    def string(self, path: str, prop: str, default: str | None = None) -> str | None:
        raw = self.get(path, prop)
        if raw is None:
            return default
        return raw.rstrip(b"\0").decode("utf-8", "replace")

    def children(self, path: str) -> list[FdtNode]:
        node = self.node(path)
        return [] if node is None else list(node.children)

    def cells(self, path: str) -> int:
        raw = self.get(path, "#address-cells")
        return 2 if raw is None else self._one_cell(raw)

    def size_cells(self, path: str) -> int:
        raw = self.get(path, "#size-cells")
        return 2 if raw is None else self._one_cell(raw)

    def _one_cell(self, raw: bytes) -> int:
        if len(raw) != 4:
            raise InputError(f"{self.label}: malformed cell-count property")
        return struct.unpack(">I", raw)[0]

    def pairs(self, path: str, prop: str = "reg",
              address_cells: int | None = None,
              size_cells: int | None = None) -> list[tuple[int, int]]:
        node = self.node(path)
        if node is None:
            return []
        raw = node.props.get(prop)
        if raw is None:
            return []
        ac = self.cells(path) if address_cells is None else address_cells
        sc = self.size_cells(path) if size_cells is None else size_cells
        width = 4 * (ac + sc)
        if ac < 1 or sc < 1 or width > 16 or len(raw) % width:
            raise InputError(f"{self.label}: {path}/{prop}: unsupported cell layout")
        result = []
        for offset in range(0, len(raw), width):
            address = self._cells_value(raw[offset:offset + 4 * ac])
            size = self._cells_value(raw[offset + 4 * ac:offset + width])
            result.append((address, size))
        return result

    @staticmethod
    def _cells_value(raw: bytes) -> int:
        value = 0
        for (cell,) in struct.iter_unpack(">I", raw):
            value = (value << 32) | cell
        return value


# ---------------------------------------------------------------------------
# Region model
# ---------------------------------------------------------------------------

@dataclass(frozen=True, order=True)
class Region:
    name: str
    base: int
    size: int
    enabled: bool = True
    no_map: bool = False
    source: str = ""

    @property
    def end(self) -> int:
        return self.base + self.size

    def overlaps(self, other: "Region") -> bool:
        return self.base < other.end and other.base < self.end

    def contained_in(self, bank: "Region") -> bool:
        return bank.base <= self.base and self.end <= bank.end

    def __str__(self) -> str:
        return f"{self.name} {self.base:#x}+{self.size:#x}"


def require_range(name: str, base: int, size: int, page: bool = True) -> None:
    if base < 0 or size <= 0:
        raise ContractError(f"{name}: empty or negative range")
    if base + size > U64_LIMIT:
        raise ContractError(f"{name}: {base:#x}+{size:#x} overflows 64 bits")
    if page and (base % PAGE_SIZE or size % PAGE_SIZE):
        raise ContractError(f"{name}: not 4 KiB aligned ({base:#x}+{size:#x})")


def banks_from_fdt(fdt: Fdt) -> list[Region]:
    node = fdt.node("/memory")
    if node is None:
        raise InputError(f"{fdt.label}: no /memory node")
    pairs = fdt.pairs("/memory")
    if not pairs:
        raise InputError(f"{fdt.label}: /memory has no usable reg pairs")
    return [Region(f"bank{i}", base, size, source=fdt.label)
            for i, (base, size) in enumerate(pairs)]


def reserved_from_fdt(fdt: Fdt) -> list[Region]:
    regions: list[Region] = []
    for node in fdt.children("/reserved-memory"):
        path = f"/reserved-memory/{node.name}"
        if "reg" not in node.props:
            continue  # dynamic size-only reservations prove nothing static
        status = node.props.get("status", b"okay\0").rstrip(b"\0").decode()
        enabled = status in ("okay", "ok")
        parent_ac = fdt.cells("/reserved-memory")
        parent_sc = fdt.size_cells("/reserved-memory")
        pairs = fdt.pairs(path, address_cells=parent_ac, size_cells=parent_sc)
        for index, (base, size) in enumerate(pairs):
            label = node.name if len(pairs) == 1 else f"{node.name}[{index}]"
            regions.append(Region(
                label, base, size, enabled=enabled,
                no_map="no-map" in node.props, source=fdt.label,
                # keep the raw path available in the name for diagnostics
            ))
        if not pairs:
            raise InputError(f"{fdt.label}: {path}: reg without a complete pair")
    return regions


def initrd_from_fdt(fdt: Fdt) -> Region | None:
    chosen = fdt.node("/chosen")
    if chosen is None:
        return None
    start = chosen.props.get("linux,initrd-start")
    end = chosen.props.get("linux,initrd-end")
    if start is None and end is None:
        return None
    if start is None or end is None:
        raise InputError(f"{fdt.label}: only one of initrd-start/end is present")
    if len(start) not in (4, 8) or len(end) not in (4, 8):
        raise InputError(f"{fdt.label}: initrd cells are not 4 or 8 bytes")
    begin = int.from_bytes(start, "big")
    finish = int.from_bytes(end, "big")
    return Region("abl-initrd", begin, finish - begin, source=fdt.label)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def validate_banks(banks: list[Region]) -> list[Region]:
    if not banks:
        raise ContractError("no DRAM banks")
    if len(banks) > MAX_BANKS:
        raise ContractError(f"{len(banks)} DRAM banks exceed CONFIG_NR_DRAM_BANKS={MAX_BANKS}")
    for bank in banks:
        require_range(f"DRAM {bank.name}", bank.base, bank.size)
    ordered = sorted(banks)
    for previous, current in zip(ordered, ordered[1:]):
        if previous.overlaps(current):
            raise ContractError(
                f"DRAM banks overlap: {previous} and {current}")
    return ordered


def check_contained(region: Region, banks: list[Region], what: str) -> Region:
    holders = [bank for bank in banks if region.contained_in(bank)]
    if not holders:
        raise ContractError(f"{what} {region} is not wholly inside one DRAM bank")
    return holders[0]


def check_no_overlap(region: Region, others: list[Region], what: str) -> None:
    for other in others:
        if region.overlaps(other):
            raise ContractError(f"{what} {region} overlaps {other}")


def coverage(regions: list[Region], start: int, size: int) -> int:
    """Return the first address in [start, start+size) not covered."""
    position = start
    end = start + size
    for region in sorted((r for r in regions if r.enabled), key=lambda r: r.base):
        if region.base <= position < region.end:
            position = max(position, region.end)
        if position >= end:
            break
    return position


def validate_reservations(banks: list[Region], reservations: list[Region],
                          what: str) -> list[Region]:
    enabled = []
    for region in reservations:
        # Firmware carveouts are not all page aligned (for example the Moto
        # annotate region is 2 KiB), so only require a non-empty in-bank range.
        require_range(f"{what} {region.name}", region.base, region.size,
                      page=False)
        check_contained(region, banks, what)
        if region.enabled:
            enabled.append(region)
    ordered = sorted(enabled, key=lambda r: r.base)
    for previous, current in zip(ordered, ordered[1:]):
        if previous.overlaps(current):
            raise ContractError(
                f"{what} enabled regions overlap: {previous} and {current}")
    return enabled


# ---------------------------------------------------------------------------
# arm64 Image / FIT parsing
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Arm64Image:
    label: str
    file_size: int
    text_offset: int
    image_size: int
    flags: int

    @property
    def place_anywhere(self) -> bool:
        # U-Boot booti_setup(): bit 3 means the image may live anywhere.
        return bool(self.flags & (1 << 3))


def parse_arm64_image(data: bytes, label: str, file_size: int) -> Arm64Image:
    if len(data) < 64:
        raise InputError(f"{label}: shorter than an arm64 Image header")
    magic = struct.unpack_from("<I", data, 56)[0]
    if magic != ARM64_IMAGE_MAGIC:
        raise InputError(f"{label}: bad arm64 Image magic {magic:#x}")
    text_offset, image_size, flags = struct.unpack_from("<QQQ", data, 8)
    if not image_size:
        raise InputError(f"{label}: image_size is zero")
    if image_size < file_size:
        raise ContractError(f"{label}: image_size {image_size:#x} smaller than the file {file_size:#x}")
    return Arm64Image(label, file_size, text_offset, image_size, flags)


@dataclass(frozen=True)
class FitImage:
    name: str
    type: str
    data: bytes
    hash_algo: str
    hash_value: bytes


def parse_fit(fdt: Fdt) -> dict[str, FitImage]:
    if fdt.string("/", "description") in (None, ""):
        raise InputError(f"{fdt.label}: missing root description")
    default = fdt.string("/configurations", "default")
    if not default:
        raise InputError(f"{fdt.label}: missing default configuration")
    configuration = f"/configurations/{default}"
    if fdt.node(configuration) is None:
        raise InputError(f"{fdt.label}: default configuration {default!r} does not exist")
    images: dict[str, FitImage] = {}
    for node in fdt.children("/images"):
        path = f"/images/{node.name}"
        raw = node.props.get("data")
        offset = node.props.get("data-offset")
        size_prop = node.props.get("data-size")
        if raw is not None:
            if offset is not None or size_prop is not None:
                raise InputError(f"{fdt.label}: {path}: inline data and data-offset are mutually exclusive")
            data = raw
        elif offset is not None and size_prop is not None:
            if len(offset) != 4 or len(size_prop) != 4:
                raise InputError(f"{fdt.label}: {path}: malformed external data extent")
            begin = struct.unpack(">I", offset)[0]
            length = struct.unpack(">I", size_prop)[0]
            if begin + length > len(fdt.data):
                raise ContractError(f"{fdt.label}: {path}: data extent outside the FIT")
            data = fdt.data[begin:begin + length]
        else:
            raise InputError(f"{fdt.label}: {path}: no data")
        algo = fdt.string(f"{path}/hash-1", "algo")
        value = fdt.get(f"{path}/hash-1", "value")
        if algo != "sha256" or not value or len(value) != 32:
            raise InputError(f"{fdt.label}: {path}: expected a sha256 hash-1")
        images[node.name] = FitImage(node.name, fdt.string(path, "type", "") or "",
                                     data, algo, value)
    for required in ("kernel", "fdt", "ramdisk"):
        reference = fdt.string(configuration, required)
        if not reference:
            raise ContractError(f"{fdt.label}: default configuration lacks a {required} image")
        if reference not in images:
            raise ContractError(f"{fdt.label}: configuration references missing image {reference!r}")
    return images


def verify_fit_hashes(fdt: Fdt, images: dict[str, FitImage]) -> None:
    for name, image in images.items():
        digest = hashlib.sha256(image.data).digest()
        if digest != image.hash_value:
            raise ContractError(f"{fdt.label}: {name}: sha256 does not match hash-1")


# ---------------------------------------------------------------------------
# LMB-style allocation model
# ---------------------------------------------------------------------------

def subtract(free: list[tuple[int, int]], start: int, size: int) -> list[tuple[int, int]]:
    end = start + size
    result = []
    for begin, length in free:
        stop = begin + length
        if stop <= start or begin >= end:
            result.append((begin, length))
            continue
        if begin < start:
            result.append((begin, start - begin))
        if stop > end:
            result.append((end, stop - end))
    return [(b, s) for b, s in result if s > 0]


def align_down(value: int, alignment: int) -> int:
    return value & ~(alignment - 1)


def align_up(value: int, alignment: int) -> int:
    return align_down(value + alignment - 1, alignment)


def lmb_alloc(free: list[tuple[int, int]], size: int,
              align: int) -> tuple[int, list[tuple[int, int]]]:
    """Model U-Boot's LMB top-down LMB_MEM_ALLOC_ANY search."""
    if size <= 0:
        raise ContractError("zero-size allocation")
    for begin, length in sorted(free, reverse=True):
        if length < size:
            continue
        base = align_down(begin + length - size, align)
        if base < begin:
            continue
        return base, subtract(free, base, size)
    raise ContractError(f"insufficient contiguous memory for {size:#x} bytes")


def lmb_alloc_mem_any(free: list[tuple[int, int]], size: int,
                     align: int) -> tuple[int, int, list[tuple[int, int]]]:
    """lmb_alloc_mem(LMB_MEM_ALLOC_ANY, ...) with U-Boot's return contract.

    Returns (ret, addr, free): ret is 0 on success and -1 on failure; addr
    stays LMB_ALLOC_ANYWHERE (0) on failure, as in lib/lmb.c.
    """
    try:
        base, rest = lmb_alloc(free, size, align)
    except ContractError:
        return -1, 0, free
    return 0, base, rest


def berlna_alloc_env(free: list[tuple[int, int]], banks: list[Region],
                     name: str, size: int) -> tuple[int, list[tuple[int, int]]]:
    """Model of berlna_alloc_env() in bootloader/include/berlna_lmb.h."""
    if size <= 0:
        raise ContractError(f"{name}: zero-size allocation")
    ret, addr, free = lmb_alloc_mem_any(free, size, LMB_ALIGN)
    if ret != 0:  # nonzero is failure; 0 is success
        raise ContractError(f"{name}: lmb_alloc_mem() failed for {size:#x} bytes")
    region = Region(name, addr, size)
    if addr == 0 or addr % LMB_ALIGN or not any(region.contained_in(b) for b in banks):
        raise ContractError(f"{name}: berlna_alloc_env() rejects {region}")
    return addr, free


def lmb_alloc_max(free: list[tuple[int, int]], addr: int,
                  size: int) -> int | None:
    """Model lmb_alloc_mem(LMB_MEM_ALLOC_MAX, PAGE, &addr, size).

    U-Boot clamps the search to @addr and returns the highest address below
    it, or fails. This is what boot_relocate_fdt() uses.
    """
    if size <= 0:
        raise ContractError("zero-size allocation")
    candidates = []
    for begin, length in free:
        stop = min(begin + length, addr)
        if stop > begin:
            candidates.append((begin, stop - begin))
    for begin, length in sorted(candidates, reverse=True):
        if length < size:
            continue
        base = align_down(begin + length - size, PAGE_SIZE)
        if base < begin:
            continue
        return base
    return None


@dataclass
class Allocation:
    name: str
    base: int
    size: int
    align: int
    allocate: bool = True
    final_base: int | None = None
    final_size: int | None = None

    @property
    def region(self) -> Region:
        if self.final_base is not None:
            return Region(self.name, self.final_base, self.final_size or 0)
        return Region(self.name, self.base, self.size)


@dataclass
class Plan:
    banks: list[Region]
    reservations: list[Region]
    reloc: Region
    allocations: list[Allocation]
    free: list[tuple[int, int]]
    fdt_final: Region | None = None
    window: Region | None = None
    stack: Region | None = None


def plan_placement(banks: list[Region], reservations: list[Region],
                   initrd: Region | None, splash: Region | None,
                   uboot_reserve: int, fit_size: int,
                   kernel: Arm64Image, fdt_size: int,
                   ramdisk_size: int,
                   abl_fdt: Region | None = None,
                   ximg_limit: int | None = None,
                   fdt_pad: int = 0x3000,
                   stack_size: int = 0) -> Plan:
    """Reproduce the chainload's allocator sequence and check every range."""
    ordered = validate_banks(banks)
    enabled = validate_reservations(ordered, reservations, "reserved-memory")

    if ximg_limit is not None and kernel.image_size > ximg_limit:
        raise ContractError(
            f"kernel image_size {kernel.image_size:#x} exceeds "
            f"CONFIG_SYS_XIMG_LEN {ximg_limit:#x}; imxtract would refuse it")

    if initrd is not None:
        if initrd.size < 40:
            raise ContractError(f"ABL initrd range is too short: {initrd}")
        check_contained(initrd, ordered, "ABL initrd")
        check_no_overlap(initrd, enabled, "ABL initrd")
        if abl_fdt is not None and initrd.overlaps(abl_fdt):
            raise ContractError(f"ABL initrd {initrd} overlaps ABL FDT {abl_fdt}")

    if splash is not None:
        check_contained(splash, ordered, "splash")
        if not any(splash.contained_in(r) for r in enabled):
            raise ContractError(f"splash {splash} is not covered by a reserved region")
        if initrd is not None and splash.overlaps(initrd):
            raise ContractError(f"splash {splash} overlaps ABL initrd {initrd}")

    ram_top = max(bank.end for bank in ordered)
    if uboot_reserve <= 0 or uboot_reserve >= ram_top:
        raise ContractError(f"invalid U-Boot relocation reserve {uboot_reserve:#x}")
    reloc = Region("u-boot-relocation", ram_top - uboot_reserve, uboot_reserve)
    if stack_size < 0 or stack_size >= uboot_reserve:
        raise ContractError(f"invalid U-Boot stack reservation {stack_size:#x}")
    # lmb_reserve_uboot_region(): [start_addr_sp - CONFIG_STACK_SIZE, ram_top).
    # The lowest stack_size bytes are the stack below start_addr_sp, which
    # board_check_relocation() does not cover; LMB does.
    stack = Region("u-boot-stack", reloc.base, stack_size) if stack_size else None
    window = Region("u-boot-window", reloc.base + stack_size, uboot_reserve - stack_size)
    check_contained(reloc, ordered, "U-Boot relocation window")
    check_no_overlap(reloc, enabled, "U-Boot relocation window")
    if initrd is not None and reloc.overlaps(initrd):
        raise ContractError(f"U-Boot relocation window {reloc} overlaps ABL initrd {initrd}")
    if abl_fdt is not None and reloc.overlaps(abl_fdt):
        raise ContractError(f"U-Boot relocation window {reloc} overlaps ABL FDT {abl_fdt}")

    free: list[tuple[int, int]] = []
    for bank in ordered:
        free.append((bank.base, bank.size))
    for region in enabled + ([initrd] if initrd else []) + ([abl_fdt] if abl_fdt else []):
        free = subtract(free, region.base, region.size)
    free = subtract(free, reloc.base, reloc.size)
    if not free:
        raise ContractError("no free DRAM after firmware reservations")

    # board_late_init() with CONFIG_FASTBOOT=n:
    #   loadaddr = kernel_addr_r (one allocation), then ramdisk,
    #   kernel_comp (KERNEL_COMP_SIZE = 64M), script, pxefile, fdt_addr_r.
    # abl_fit then reserves the ABL initrd and allocates the FIT copy.
    sequence = [
        Allocation("loadaddr", 0, 128 << 20, LMB_ALIGN),
        Allocation("kernel_addr_r", 0, 128 << 20, LMB_ALIGN, allocate=False),
        Allocation("ramdisk_addr_r", 0, 128 << 20, LMB_ALIGN),
        Allocation("kernel_comp_addr_r", 0, 64 << 20, LMB_ALIGN),
        Allocation("scriptaddr", 0, 4 << 20, LMB_ALIGN),
        Allocation("pxefile_addr_r", 0, 4 << 20, LMB_ALIGN),
        Allocation("fdt_addr_r", 0, 2 << 20, LMB_ALIGN),
        Allocation("fit-copy", 0, fit_size, LMB_ALIGN),
    ]
    for allocation in sequence:
        if not allocation.allocate:
            continue
        if allocation.name == "fit-copy":
            # abl_fit: lmb_alloc_mem(LMB_MEM_ALLOC_ANY, SZ_2M, ...), ret != 0 fails.
            ret, allocation.base, free = lmb_alloc_mem_any(free, allocation.size, allocation.align)
            if ret != 0:
                raise ContractError(f"abl_fit cannot allocate {allocation.size:#x} bytes")
        else:
            allocation.base, free = berlna_alloc_env(free, ordered, allocation.name,
                                                     allocation.size)
        allocation.final_base = allocation.base
        allocation.final_size = allocation.size

    # board_late_init() publishes ${loadaddr} and ${kernel_addr_r} as the same
    # address. Treating it as a second allocation overstates free memory.
    sequence[1].base = sequence[0].base
    sequence[1].final_base = sequence[0].base
    sequence[1].final_size = sequence[0].size

    kernel_buf = sequence[1]
    fdt_buf = sequence[6]
    ramdisk_buf = sequence[2]
    if kernel.file_size > kernel_buf.size:
        raise ContractError(f"kernel {kernel.file_size:#x} exceeds its {kernel_buf.size:#x} buffer")
    if fdt_size > fdt_buf.size:
        raise ContractError(f"DTB {fdt_size:#x} exceeds its {fdt_buf.size:#x} buffer")
    if ramdisk_size > ramdisk_buf.size:
        raise ContractError(f"initramfs {ramdisk_size:#x} exceeds its {ramdisk_buf.size:#x} buffer")

    # booti_setup(): flags bit 3 keeps the kernel near its load address,
    # otherwise it is moved to the base of the first DRAM bank.
    if kernel.place_anywhere:
        destination = align_down(kernel_buf.base - kernel.text_offset, LMB_ALIGN) + kernel.text_offset
    else:
        destination = align_down(ordered[0].base, LMB_ALIGN) + kernel.text_offset
    final = Region("linux-kernel", destination, kernel.image_size)
    if not (kernel_buf.base <= final.base
            and final.end <= kernel_buf.base + kernel_buf.size):
        raise ContractError(
            f"booti would move the kernel outside kernel_addr_r: {final} vs {kernel_buf.region}")
    check_contained(final, ordered, "linux kernel")
    check_no_overlap(final, enabled, "linux kernel")
    if initrd is not None and final.overlaps(initrd):
        raise ContractError(f"linux kernel {final} overlaps ABL initrd {initrd}")
    if abl_fdt is not None and final.overlaps(abl_fdt):
        raise ContractError(f"linux kernel {final} overlaps ABL FDT {abl_fdt}")
    other_allocations = [a.region for a in sequence[1:] if a is not kernel_buf
                         and a is not fdt_buf and a is not ramdisk_buf]
    # The kernel must not be memmoved over any buffer that is still in use.
    for other in other_allocations:
        if final.overlaps(other):
            raise ContractError(f"linux kernel {final} would overwrite {other}")
    sequence[1].final_base = final.base
    sequence[1].final_size = final.size

    # Every allocation must be inside a bank and outside reservations. LMB
    # already guarantees this when the model is fed the same reservations,
    # but assert it so a future model change cannot hide a regression.
    for allocation in sequence:
        region = allocation.region
        check_contained(region, ordered, allocation.name)
        check_no_overlap(region, enabled, allocation.name)
        if (initrd is not None and allocation is not kernel_buf
                and region.overlaps(initrd)):
            raise ContractError(f"{allocation.name} {region} overlaps ABL initrd {initrd}")

    # boot_prep_linux() -> boot_relocate_fdt() moves the DTB out of fdt_addr_r
    # into the highest free block below bootm_low + bootm_mapsize, padded by
    # CONFIG_SYS_FDT_PAD. The address handed to Linux is that copy, so it is
    # the placement that actually matters.
    bootm_low = ordered[0].base
    mapsize = ram_top - bootm_low
    of_len = align_up(fdt_size + fdt_pad, PAGE_SIZE)
    fdt_final: Region | None = None
    for bank in ordered:
        usable = min(bank.end, bootm_low + mapsize)
        base = lmb_alloc_max(free, usable, of_len)
        if base is not None:
            fdt_final = Region("linux-dtb", base, of_len)
            break
        # U-Boot reduces the remaining map size after a failed bank.
        mapsize -= usable - max(bank.base, bootm_low)
        if mapsize <= 0:
            break
    if fdt_final is None:
        raise ContractError(
            f"boot_relocate_fdt cannot place {of_len:#x} bytes for the DTB")
    check_contained(fdt_final, ordered, "relocated DTB")
    check_no_overlap(fdt_final, enabled, "relocated DTB")
    if initrd is not None and fdt_final.overlaps(initrd):
        raise ContractError(f"relocated DTB {fdt_final} overlaps ABL initrd {initrd}")
    if abl_fdt is not None and fdt_final.overlaps(abl_fdt):
        raise ContractError(f"relocated DTB {fdt_final} overlaps ABL FDT {abl_fdt}")
    if fdt_final.overlaps(reloc):
        raise ContractError(f"relocated DTB {fdt_final} overlaps U-Boot relocation")

    return Plan(ordered, enabled, reloc, sequence, free, fdt_final,
                window=window, stack=stack)


# ---------------------------------------------------------------------------
# U-Boot config-derived relocation reserve
# ---------------------------------------------------------------------------

def parse_uboot_config(path: Path) -> dict[str, int]:
    desired = ("CONFIG_SYS_MALLOC_LEN", "CONFIG_STACK_SIZE")
    optional = ("CONFIG_SYS_XIMG_LEN", "CONFIG_SYS_FDT_PAD")
    values: dict[str, int] = {}
    for line in read_regular_file(path).decode("utf-8", "replace").splitlines():
        for key in desired + optional:
            if line.startswith(key + "="):
                try:
                    values[key] = int(line.split("=", 1)[1], 0)
                except ValueError as error:
                    raise InputError(f"{path}: bad {key}: {error}") from error
    missing = [key for key in desired if key not in values]
    if missing:
        raise InputError(f"{path}: missing {', '.join(missing)}")
    return values


# ---------------------------------------------------------------------------
# Report machinery
# ---------------------------------------------------------------------------

@dataclass
class Result:
    status: str  # PASS, GUARDED, UNVERIFIED, FAIL
    message: str


class Report:
    def __init__(self) -> None:
        self.items: list[tuple[str, Result]] = []

    def add(self, name: str, status: str, message: str) -> None:
        self.items.append((name, Result(status, message)))

    def check(self, name: str, action) -> None:
        try:
            detail = action()
        except ContractError as error:
            self.add(name, "FAIL", str(error))
        except InputError as error:
            self.add(name, "UNVERIFIED", str(error))
        else:
            self.add(name, "PASS", detail or "ok")

    @property
    def status(self) -> str:
        statuses = [result.status for _, result in self.items]
        for status in ("FAIL", "UNVERIFIED", "GUARDED"):
            if status in statuses:
                return status
        return "PASS" if statuses else "UNVERIFIED"

    def print(self) -> None:
        for name, result in self.items:
            print(f"{result.status:10s} {name}: {result.message}")
        print(f"contract: {self.status}")

    def as_json(self) -> str:
        return json.dumps(
            {"status": self.status,
             "checks": [{"name": name, "status": r.status, "message": r.message}
                        for name, r in self.items]},
            indent=2, sort_keys=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify the berlna chainload memory placement contract offline.",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--abl-fdt", type=Path, required=True,
                        help="live ABL devicetree captured from /sys/firmware/fdt")
    parser.add_argument("--control-dtb", type=Path, required=True,
                        help="U-Boot control DTB embedded in u-boot-berlna.bin")
    parser.add_argument("--payload-dtb", type=Path, required=True,
                        help="DTB carried in the FIT for Linux")
    parser.add_argument("--uboot", type=Path, required=True)
    parser.add_argument("--kernel", type=Path, required=True)
    parser.add_argument("--fit", type=Path, required=True)
    parser.add_argument("--initramfs", type=Path, required=True)
    parser.add_argument("--uboot-config", type=Path,
                        help="built .config, for CONFIG_SYS_MALLOC_LEN/STACK_SIZE")
    parser.add_argument("--uboot-reserve", type=lambda x: int(x, 0),
                        help="explicit relocation reserve in bytes (overrides config)")
    parser.add_argument("--abl-fdt-address", type=lambda x: int(x, 0),
                        help="offline record of the ABL FDT load address, if known")
    parser.add_argument("--runtime-reloc-guard", action="store_true",
                        help="the built U-Boot rejects a relocation window that "
                             "overlaps the ABL FDT (patch 0004)")
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = Report()

    inputs: dict[str, bytes] = {}
    for name in ("abl_fdt", "control_dtb", "payload_dtb", "uboot", "kernel", "fit", "initramfs"):
        path = getattr(args, name)
        try:
            inputs[name] = read_regular_file(path)
        except InputError as error:
            print(f"FAIL       input {name}: {error}", file=sys.stderr)
            return 2

    try:
        abl = Fdt(inputs["abl_fdt"], args.abl_fdt.name)
        control = Fdt(inputs["control_dtb"], args.control_dtb.name)
        payload = Fdt(inputs["payload_dtb"], args.payload_dtb.name)
    except InputError as error:
        print(f"FAIL       malformed devicetree: {error}", file=sys.stderr)
        return 2

    banks: list[Region] = []
    reservations: list[Region] = []
    initrd: Region | None = None
    splash: Region | None = None
    ordered: list[Region] = []

    def load_banks() -> str:
        nonlocal banks, ordered
        banks = banks_from_fdt(abl)
        ordered = validate_banks(banks)
        return f"{len(ordered)} banks, {sum(b.size for b in ordered):#x} bytes" + \
               ("" if [b.name for b in banks] == [b.name for b in ordered]
                else " (ABL banks were unsorted; U-Boot sorts them)")

    report.check("ABL DRAM banks", load_banks)

    def load_reservations() -> str:
        nonlocal reservations
        reservations = reserved_from_fdt(abl)
        if not reservations:
            raise InputError("ABL FDT carries no fixed /reserved-memory regions")
        return f"{len(reservations)} fixed reservations"

    report.check("ABL firmware reservations", load_reservations)

    def load_initrd() -> str:
        nonlocal initrd
        initrd = initrd_from_fdt(abl)
        if initrd is None:
            raise InputError("ABL /chosen has no linux,initrd-start/end")
        if initrd.size <= 0:
            raise ContractError(f"ABL initrd range is inverted: {initrd}")
        return str(initrd)

    report.check("ABL initrd range", load_initrd)

    def load_splash() -> str:
        nonlocal splash
        node = None
        for candidate in abl.children("/reserved-memory"):
            if "splash" in candidate.name:
                node = candidate
                break
        if node is None or "reg" not in node.props:
            raise InputError("ABL FDT has no splash region with reg")
        pairs = abl.pairs(f"/reserved-memory/{node.name}")
        if len(pairs) != 1:
            raise ContractError("splash region must describe exactly one range")
        base, size = pairs[0]
        splash = Region(node.name, base, size, source=abl.label)
        return str(splash)

    report.check("ABL splash region", load_splash)

    def control_contract() -> str:
        # The control and payload DTBs are our own artifacts: a malformed one
        # is a build defect, not a reason to defer the decision.
        try:
            control_regions = [r for r in reserved_from_fdt(control) if r.enabled]
        except InputError as error:
            raise ContractError(f"malformed control DTB: {error}") from error
        # U-Boot prefers its internal DTB's /memory. It must be empty so the
        # ABL map is used; a bogus internal map would silently win.
        node = control.node("/memory")
        if node is not None:
            for base, size in control.pairs("/memory"):
                if size:
                    raise ContractError(
                        f"control DTB /memory has {base:#x}+{size:#x}; U-Boot would "
                        "ignore the ABL memory map")
        if not ordered:
            raise InputError("cannot check coverage without ABL banks")
        missing = []
        for region in reservations:
            if not region.enabled:
                continue
            if coverage(control_regions, region.base, region.size) < region.end:
                missing.append(str(region))
        if missing:
            raise ContractError("control DTB /reserved-memory misses: " + "; ".join(missing))
        return "empty /memory (ABL fallback) and every ABL carveout is reserved"

    report.check("U-Boot control DTB contract", control_contract)

    def payload_contract() -> str:
        if not ordered:
            raise InputError("cannot check coverage without ABL banks")
        try:
            regions = [r for r in reserved_from_fdt(payload) if r.enabled]
        except InputError as error:
            raise ContractError(f"malformed payload DTB: {error}") from error
        missing = []
        for region in reservations:
            if region.enabled and coverage(regions, region.base, region.size) < region.end:
                missing.append(str(region))
        if missing:
            raise ContractError("payload DTB /reserved-memory misses: " + "; ".join(missing))
        node = payload.node("/memory")
        if node is not None:
            pairs = payload.pairs("/memory")
            if any(size for _, size in pairs):
                # A non-empty map is only acceptable if it equals the ABL map.
                got = sorted((b, s) for b, s in pairs)
                want = sorted((b.base, b.size) for b in ordered)
                if got != want:
                    raise ContractError(
                        "payload DTB /memory differs from the ABL banks; the "
                        "runtime fixup cannot be verified")
        return "carveouts reserved; /memory is empty or matches ABL"

    report.check("payload DTB contract", payload_contract)

    def fit_contract() -> str:
        try:
            fit_fdt = Fdt(inputs["fit"], args.fit.name)
            images = parse_fit(fit_fdt)
        except InputError as error:
            raise ContractError(f"malformed FIT: {error}") from error
        verify_fit_hashes(fit_fdt, images)
        if fit_fdt.mem_rsv:
            raise ContractError("FIT carries memory reservations; not expected")
        return f"{len(images)} images, sha256 verified, {len(inputs['fit']):#x} bytes"

    report.check("FIT structure and hashes", fit_contract)

    uboot_image: Arm64Image | None = None
    kernel_image: Arm64Image | None = None

    def headers() -> str:
        nonlocal uboot_image, kernel_image
        try:
            uboot_image = parse_arm64_image(inputs["uboot"], args.uboot.name,
                                            len(inputs["uboot"]))
            kernel_image = parse_arm64_image(inputs["kernel"], args.kernel.name,
                                             len(inputs["kernel"]))
        except InputError as error:
            raise ContractError(f"malformed image header: {error}") from error
        return (f"u-boot text_offset={uboot_image.text_offset:#x} "
                f"image_size={uboot_image.image_size:#x}; "
                f"kernel text_offset={kernel_image.text_offset:#x} "
                f"image_size={kernel_image.image_size:#x}")

    report.check("arm64 Image headers", headers)

    def placement() -> str:
        if not ordered:
            raise InputError("cannot plan without ABL banks")
        if not reservations:
            raise InputError("cannot plan without ABL reservations")
        if uboot_image is None or kernel_image is None:
            raise InputError("cannot plan without Image headers")
        ximg_limit = None
        fdt_pad = 0x3000
        stack_size = 0
        if args.uboot_reserve is not None:
            reserve = args.uboot_reserve
        elif args.uboot_config is not None:
            config = parse_uboot_config(args.uboot_config)
            reserve = (uboot_image.image_size + config["CONFIG_SYS_MALLOC_LEN"]
                       + config["CONFIG_STACK_SIZE"] + (8 << 20))
            stack_size = config["CONFIG_STACK_SIZE"]
            ximg_limit = config.get("CONFIG_SYS_XIMG_LEN")
            fdt_pad = config.get("CONFIG_SYS_FDT_PAD", fdt_pad)
        else:
            raise InputError("pass --uboot-config or --uboot-reserve")
        abl_fdt_region = None
        if args.abl_fdt_address is not None:
            abl_fdt_region = Region("abl-fdt", args.abl_fdt_address,
                                    len(inputs["abl_fdt"]))
            check_contained(abl_fdt_region, ordered, "ABL FDT")
            check_no_overlap(abl_fdt_region, reservations, "ABL FDT")
        plan = plan_placement(
            ordered, reservations, initrd, splash, reserve,
            len(inputs["fit"]), kernel_image,
            len(inputs["payload_dtb"]), len(inputs["initramfs"]),
            abl_fdt=abl_fdt_region, ximg_limit=ximg_limit, fdt_pad=fdt_pad,
            stack_size=stack_size)
        detail = f"reloc {plan.reloc}"
        if plan.stack is not None:
            detail += f" (= stack {plan.stack} + window {plan.window}; approximate)"
        detail += ("; " +
                  ", ".join(f"{a.name}={a.region.base:#x}" for a in plan.allocations))
        if plan.fdt_final is not None:
            detail += f"; DTB handed to Linux at {plan.fdt_final.base:#x}"
        if abl_fdt_region is None:
            if not args.runtime_reloc_guard:
                raise InputError(
                    "ABL FDT load address is unknown and no runtime relocation "
                    "guard is declared; refusing to accept the layout")
        return detail

    report.check("placement plan", placement)

    if args.runtime_reloc_guard:
        report.add("runtime relocation guard", "GUARDED",
                   "ABL FDT address is not statically known; the built U-Boot "
                   "must reject a relocation window overlapping it "
                   "(board_check_relocation), and an ABL FDT/initrd in the "
                   "stack reservation below the window fails its LMB "
                   "reservation (-EEXIST, fatal 56/57)")
    if args.abl_fdt_address is None:
        # Keep the limitation visible even when the guard allows the plan.
        if not args.runtime_reloc_guard:
            report.add("ABL FDT placement", "UNVERIFIED",
                       "load address not recorded")
    report.add("U-Boot initial load address", "EXTERNAL",
               "chosen by ABL's boot-image loader, as for the stock kernel; "
               "not part of this placement contract")

    if args.json:
        print(report.as_json())
    else:
        report.print()

    if report.status == "FAIL":
        return 1
    if report.status in ("UNVERIFIED", "GUARDED"):
        # GUARDED means the offline plan is complete and a reviewed runtime
        # check covers the one unknown, so it is accepted with a label.
        return 0 if report.status == "GUARDED" else 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
