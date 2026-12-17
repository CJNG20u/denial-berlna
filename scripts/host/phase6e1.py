#!/usr/bin/env python3
"""Phase 6E.1 host helpers. HOST ONLY: never touches a device.

  fixtures OUTDIR      write the two SYNTHETIC NT36675 images the KUnit test
                       kernel builds in (OUTDIR/novatek/nvt-kunit-*.bin)
  ktap LOG LEGACY|FIXED
                       judge a QEMU KUnit console log of the lifecycle suite
  rails DTB            the shared-rail rules of reports/phase-6e1 (L10C, L6B)
  production-config CONFIG
                       refuse a resolved .config that carries test hooks into a
                       kernel meant for an image (review R3)

The images only have the layout the driver's parser and download expect
(ILM, DLM, Info-0, Header; the NVT end flag; the version byte and its
complement). Their contents are a counting pattern: no Novatek code or data.
"""
import hashlib
import os
import re
import struct
import sys

SIZE = 8192
PINNED = "d7ff2fcb35eda51ea82f1757046593455bc38fd733a33acc6a2f98752239c538"


def image(edge):
    b = bytearray((i * 7 + 3) & 0xFF for i in range(SIZE))
    b[0:0x50] = bytes(0x50)
    # ILM and DLM: BIN, SRAM, size (the controller takes size + 1 bytes).
    struct.pack_into("<III", b, 0x00, 0x100, 0x00000, 0xFF)
    struct.pack_into("<III", b, 0x0C, 0x200, 0x10000, 0xFF)
    # Info-0, then the Header entry (size != 0, BIN 0) that ends the table.
    info_size = 0xF00 if edge else 0xEFF        # edge: ends at the image end
    struct.pack_into("<IIII", b, 0x30, 0x18000, info_size, SIZE - 0xF00, 0)
    struct.pack_into("<IIII", b, 0x40, 0x1A000, 0x4F, 0, 0)
    b[4096] = 0x05                               # firmware version
    b[4097] = 0xFA                               # and its complement
    b[SIZE - 3:SIZE] = b"NVT"
    return bytes(b)


def big_image():
    """P8-T1 (kernel/phase8/0008): an ILM larger than one 63 KiB write.

    ILM 0x11000 bytes (one 64512-byte write and a 5120-byte tail), DLM 0x100,
    Info-0 0xF00, header 0x50; every SRAM range below the emulator's 0x20000.
    """
    size = 0x13000
    b = bytearray((i * 7 + 3) & 0xFF for i in range(size))
    b[0:0x50] = bytes(0x50)
    struct.pack_into("<III", b, 0x00, 0x100, 0x00000, 0x10FFF)
    struct.pack_into("<III", b, 0x0C, 0x11100, 0x12000, 0xFF)
    struct.pack_into("<IIII", b, 0x30, 0x18000, 0xEFF, size - 0xF00, 0)
    struct.pack_into("<IIII", b, 0x40, 0x1A000, 0x4F, 0, 0)
    b[size - 0x1000] = 0x05                      # firmware version at end - 4 KiB
    b[size - 0x1000 + 1] = 0xFA                  # and its complement
    b[size - 3:size] = b"NVT"
    # P8-T2 (0009/0010): the golden ILM/DLM CRCs at 0x18/0x1C, as NT36675
    # computes them (big-endian words over size + 1 bytes).
    for i, (bin_addr, n) in enumerate(((0x100, 0x10FFF), (0x11100, 0xFF))):
        struct.pack_into("<I", b, 0x18 + 4 * i, nt36675_crc(b[bin_addr:bin_addr + n + 1]))
    return bytes(b)


def nt36675_crc(data):
    """CRC-32, poly 0x04C11DB7, MSB first, init ~0, no final xor, BE words."""
    crc = 0xFFFFFFFF
    for i in range(0, len(data), 4):
        crc ^= int.from_bytes(data[i:i + 4], "big")
        for _ in range(32):
            crc = ((crc << 1) ^ 0x04C11DB7 if crc & 0x80000000 else crc << 1) & 0xFFFFFFFF
    return crc


def fixtures(out):
    d = os.path.join(out, "novatek")
    os.makedirs(d, exist_ok=True)
    for name, data in (("nvt-kunit-a.bin", image(False)), ("nvt-kunit-edge.bin", image(True)),
                       ("nvt-kunit-big.bin", big_image())):
        digest = hashlib.sha256(data).hexdigest()
        if digest == PINNED:
            sys.exit("synthetic image equals the pinned production image")
        if digest != FIXTURE_SHA256[name]:
            sys.exit(f"{name}: generator drift, SHA-256 {digest}")
        with open(os.path.join(d, name), "wb") as f:
            f.write(data)
        print(f"{name} {len(data)} {digest}")


# These are the only failures permitted on the unmodified Phase 6E driver.
LEGACY_FAILURES = (
    "nvt_test_defer_without_panel", "nvt_test_probe_unprepared_panel",
    "nvt_test_deferred_retries_no_reset", "nvt_test_remove_while_prepared",
)
CASES = LEGACY_FAILURES + (
    "nvt_test_bringup_follows_panel", "nvt_test_reports",
    "nvt_test_panel_cycles", "nvt_test_refused_firmware",
    "nvt_test_wdt_recovery_refused", "nvt_test_system_pm",
    "nvt_test_remove_during_bringup", "nvt_test_concurrent_irqs",
    "nvt_test_spi_faults", "nvt_test_alloc_faults",
    "nvt_test_single_instance", "nvt_test_partition_bound",
    "nvt_test_wrong_chip", "nvt_test_ready_timeout",
    "nvt_test_cancel_identification", "nvt_test_panel_callbacks", "nvt_test_shutdown",
    "nvt_test_identify_retry",
)
# P8-T1 (kernel/phase8/0008): the download-diagnostics suite, FIXED tree only.
DIAG_CASES = (
    "nvt_test_diag_clean", "nvt_test_diag_4k", "nvt_test_diag_long_writes",
    "nvt_test_diag_slow_clock", "nvt_test_diag_readback_io",
    "nvt_test_diag_never_clean", "nvt_test_alloc_sites",
)
# P8-T2 (kernel/phase8/0010): the same suite with the hardware CRC case.
CRC_CASES = DIAG_CASES[:6] + ("nvt_test_hw_crc_golden",) + DIAG_CASES[6:]
# Deterministic synthetic images: a generator change must be deliberate.
FIXTURE_SHA256 = {
    "nvt-kunit-a.bin": "5bf636a7a615ac08a0bda6b3eb1859fd765767d8f81efee768924232d0235b35",
    "nvt-kunit-edge.bin": "39c7f897e9ff14c98039263cd0bd5cfcfa6eda5889d85947063685d46ca8b995",
    "nvt-kunit-big.bin": "9463484b10bb1737809ebecf26a968d09c0f898aeff98c1e46eff6f01639f9d9",
}
SPLAT = re.compile(
    r"BUG:|WARNING:|possible (circular|recursive) locking|inconsistent lock state|"
    r"ODEBUG:|Unable to handle kernel|Kernel panic|INFO: task .* blocked|"
    r"unreferenced object|Oops|OF: ERROR|refcount_t:|UBSAN:|KCSAN:|"
    r"lockdep is turned off|Bail out!|Kernel BUG|general protection fault"
)
# Compare the complete protocol, including points outside the expected suite.
# Never collapse duplicate results into a name-keyed dictionary.
RECORD = re.compile(r"(?:KTAP version|\d+\.\.|# (?:Subtest:|nt36675_lifecycle:|nt36675_touchdiag:|Totals:)|"
                    r"(?:not )?ok\b|reboot: Power down)")
UAF = re.compile(r"BUG: KASAN: (?:slab-)?use-after-free in "
                 r"(drm_panel_remove_follower|panel_unpreparing)\+0x[\da-f]+/0x[\da-f]+")


def ktap(log, mode):
    if mode not in ("FIXED", "LEGACY", "TOUCHDIAG", "TOUCHCRC"):
        sys.exit("unknown KTAP mode")
    legacy = mode == "LEGACY"
    suite = "nt36675_touchdiag" if mode in ("TOUCHDIAG", "TOUCHCRC") else "nt36675_lifecycle"
    cases = {"TOUCHDIAG": DIAG_CASES, "TOUCHCRC": CRC_CASES}.get(mode, CASES)
    count = len(cases)
    failures = len(LEGACY_FAILURES) if legacy else 0
    passes = 0 if legacy else count
    stats = f"pass:{passes} fail:{failures} skip:{count-passes-failures} total:{count}"
    expected = ["KTAP version 1", "1..1", "KTAP version 1",
                f"# Subtest: {suite}", f"1..{count}"]
    for i, name in enumerate(cases, 1):
        status = "not ok" if i <= failures else "ok"
        skip = " # SKIP needs the 6E.1 lifecycle" if legacy and i > failures else ""
        expected.append(f"{status} {i} {name}{skip}")
    expected += [f"# {suite}: {stats}", f"# Totals: {stats}",
                 ("not ok" if legacy else "ok") + f" 1 {suite}", "reboot: Power down"]

    sites = set()
    pos = 0
    with open(log, errors="replace") as stream:
        for line in stream:
            line = line.strip()
            if RECORD.match(line):
                if pos >= len(expected) or line != expected[pos]:
                    sys.exit(f"{mode}: unexpected KTAP record {pos + 1}: {line}")
                pos += 1
            if SPLAT.search(line):
                match = UAF.fullmatch(line) if legacy else None
                # The unprepared and prepared teardown tests are cases 2 and 4.
                case = pos - 4
                if not match or case not in (2, 4) or (
                        case == 2 and match[1] != "drm_panel_remove_follower"):
                    sys.exit(f"{mode}: unexpected kernel diagnostic: {line}")
                sites.add((case, match[1]))
            if "allocation faults injected into probe" in line:
                print(line)
    if pos != len(expected):
        sys.exit(f"{mode}: incomplete run, missing {expected[pos]}")
    if legacy and sites != {(2, "drm_panel_remove_follower"),
                            (4, "drm_panel_remove_follower"), (4, "panel_unpreparing")}:
        sys.exit(f"LEGACY: missing expected KASAN evidence, saw {sorted(sites)}")
    print(f"PASS {mode} KTAP {stats}, " +
          ("only expected follower use-after-free reports" if legacy else "no kernel splats"))


# Hardware stock powers from L6B (yupik: UFS PHY, USB3/DP QMP PHY, PCIe PHYs,
# DSI controller, eDP/DP). Any of it enabled must name L6B as a supply, so a
# display-off cycle can never vote the rail off under it (phase-6e1, M4).
L6B_HARDWARE = (b"qmp-ufs-phy", b"qmp-usb3-dp-phy", b"qmp-gen3x1-pcie-phy",
                b"qmp-gen3x2-pcie-phy", b"dsi-ctrl", b"sc7280-edp", b"sc7280-dp\0")


def rail_errors(nodes):
    import phase6a as gate
    import phase6d
    l6b = nodes[phase6d.L6B]["phandle"]
    l10c = nodes[phase6d.L10C]["phandle"]
    errs = []
    for path, props in nodes.items():
        compat = props.get("compatible", b"")
        if not gate.enabled(nodes, path) or not any(h in compat for h in L6B_HARDWARE):
            continue
        if not any(k.endswith("-supply") and v == l6b for k, v in props.items()):
            errs.append(f"{path} is enabled without naming L6B")
    usb = nodes[phase6d.USBPHY]
    if not gate.enabled(nodes, phase6d.USBPHY) or usb.get("vdda-pll-supply") != l10c:
        errs.append("the USB HS PHY (ACM shell) must stay enabled on L10C")
    holders = phase6d.supply_consumers(nodes, phase6d.L10C)
    if gate.enabled(nodes, phase6d.PHY) and (phase6d.USBPHY, "vdda-pll-supply") not in holders:
        errs.append("the DSI PHY must never be L10C's only holder")
    return errs


def rails(dtb):
    import copy
    from pathlib import Path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import phase6a as gate
    import phase6d
    nodes = gate.flatten(gate.Fdt(gate.read_regular_file(Path(dtb))).root)
    errs = rail_errors(nodes)
    if errs:
        sys.exit("\n".join(errs))
    soc = phase6d.SOC
    l6b = nodes[phase6d.L6B]["phandle"]
    # Each must be rejected: co-consumers enabled bare, or the ACM rail broken.
    mutations = [
        ("UFS PHY enabled without L6B", soc + "phy@1d87000", "status", b"okay\0"),
        ("USB3/DP PHY enabled without L6B", soc + "phy@88e8000", "status", b"okay\0"),
        ("PCIe PHY enabled without L6B", soc + "phy@1c06000", "status", b"okay\0"),
        ("DSI controller loses L6B", phase6d.DSI, "vdda-supply", None),
        ("USB HS PHY loses L10C", phase6d.USBPHY, "vdda-pll-supply", None),
        ("USB HS PHY disabled", phase6d.USBPHY, "status", b"disabled\0"),
    ]
    for name, path, key, value in mutations:
        m = copy.deepcopy(nodes)
        if value is None:
            m[path].pop(key)
        else:
            m[path][key] = value
        if not rail_errors(m):
            sys.exit("mutation accepted: " + name)
    # And the sanctioned form passes: the UFS PHY enabled with L6B named.
    m = copy.deepcopy(nodes)
    m[soc + "phy@1d87000"]["status"] = b"okay\0"
    m[soc + "phy@1d87000"]["vdda-pll-supply"] = l6b
    if rail_errors(m):
        sys.exit("a co-consumer naming L6B was rejected")
    print("PASS rails: L10C held by the USB HS PHY beside the DSI PHY, every enabled "
          "L6B consumer names L6B; %d mutations rejected" % len(mutations))


# A kernel meant for an image must not carry these (review R3). The KUnit
# option lets tests replace the pinned firmware digest; the user helper and
# EXTRA_FIRMWARE would bypass the private, hash-checked initramfs fragment.
PRODUCTION_FORBIDDEN = {
    "CONFIG_TOUCHSCREEN_NT36536_KUNIT_TEST": "test hook that replaces the firmware digest",
    "CONFIG_KUNIT": "KUnit test framework",
    "CONFIG_FW_LOADER_USER_HELPER": "userspace firmware fallback",
    "CONFIG_FAULT_INJECTION": "fault injection",
}


def production_config(path):
    values = {}
    with open(path) as stream:
        for line in stream:
            m = re.fullmatch(r"(CONFIG_\w+)=(.*)", line.strip())
            if m:
                values[m[1]] = m[2]
    errs = [f"{k}={values[k]}: {why}" for k, why in PRODUCTION_FORBIDDEN.items()
            if values.get(k, "n") != "n"]
    if values.get("CONFIG_EXTRA_FIRMWARE", '""') != '""':
        errs.append("CONFIG_EXTRA_FIRMWARE is set: firmware must come from the "
                    "private hash-checked fragment")
    if errs:
        sys.exit("production-config REFUSED " + path + ":\n  " + "\n  ".join(errs))
    print(f"PASS production config: no test hooks or firmware bypass ({os.path.basename(path)})")


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "fixtures":
        fixtures(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "ktap":
        ktap(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == "rails":
        rails(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "production-config":
        production_config(sys.argv[2])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
