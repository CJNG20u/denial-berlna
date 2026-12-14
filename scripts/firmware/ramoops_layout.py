"""Ramoops/pstore layout helpers mirroring the pinned kernel (fs/pstore/ram.c).

Host-only, no device access. Used by scripts/firmware/dt_compare.py and the
host regression tests.

The kernel's ramoops_probe() rounds record/console/ftrace/pmsg sizes down to a
power of two when non-zero, subtracts console+ftrace+pmsg from the region to
get the dmesg dump size, and divides that dump size into equally sized dmesg
zones. ramoops_init_prz() then places console and pmsg immediately after it.
These rules explain, for example, why the stock berlna DT's record-size
0x3f800 produces two 0x20000 dmesg zones in /proc/iomem.
"""


def rounddown_pow2(value):
    """Largest power of two <= value (0 for value <= 0)."""
    if value <= 0:
        return 0
    return 1 << (value.bit_length() - 1)


def effective_size(value):
    """Kernel ramoops_parse_dt() rounding for a declared zone size."""
    if value <= 0:
        return 0
    if value & (value - 1):
        return rounddown_pow2(value)
    return value


def layout(base, size, record_size=0, console_size=0, ftrace_size=0,
           pmsg_size=0):
    """Return [(label, base, size), ...] for the ramoops zones.

    Mirrors ramoops_probe() and ramoops_init_prz*() in the pinned
    fs/pstore/ram.c. Raises ValueError when the kernel would reject the
    region, or for an ftrace zone (not needed by this project).
    """
    if base < 0 or size <= 0:
        raise ValueError("invalid ramoops region")
    if ftrace_size:
        raise ValueError("ftrace zones are not modelled")
    record = effective_size(record_size)
    console = effective_size(console_size)
    pmsg = effective_size(pmsg_size)
    if console + pmsg > size:
        raise ValueError("console/pmsg exceed ramoops region")

    dump = size - console - pmsg
    zones = []
    addr = base
    if dump and record:
        count = dump // record
        if count == 0:
            raise ValueError("no room for a dmesg record")
        zone_size = (dump // count) & ~1
        if zone_size == 0:
            raise ValueError("ramoops zone size is zero")
        if addr + zone_size * count > base + size:
            raise ValueError("dmesg zones exceed ramoops region")
        for index in range(count):
            label = "dmesg" if count == 1 else f"dmesg({index}/{count - 1})"
            zones.append((label, addr, zone_size))
            addr += zone_size
    if console:
        if addr + console > base + size:
            raise ValueError("console zone exceeds ramoops region")
        zones.append(("console", addr, console))
        addr += console
    if pmsg:
        if addr + pmsg > base + size:
            raise ValueError("pmsg zone exceeds ramoops region")
        zones.append(("pmsg", addr, pmsg))
        addr += pmsg
    return zones
