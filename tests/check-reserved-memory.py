#!/usr/bin/env python3
"""Check that every fixed firmware carveout of the stock berlna firmware is
covered by an ENABLED /reserved-memory region of our DTB.

The same DTB is U-Boot's control devicetree (LMB honours it) and the DTB
Linux boots with, so this protects both stages.

Downstream values: LineageOS android_kernel_motorola_sm7325 @ 78ec2cb07da6,
arch/arm64/boot/dts/vendor/qcom/ (file:line given per entry). Phase 3.6: the
table equals, entry for entry, the fixed carveouts of the INSTALLED firmware
(T1RM33.1-110-17-8-2 vendor_boot + dtbo, and the live ABL FDT).
Usage: tests/check-reserved-memory.py <dtb> [--quiet]
"""
import struct
import subprocess
import sys

# (name, base, size, source)
DOWNSTREAM = [
    ("hyp", 0x80000000, 0x600000, "yupik.dtsi hyp_mem"),
    ("xbl_aop", 0x80700000, 0x160000, "yupik.dtsi xbl_aop_mem"),
    ("cmd_db", 0x80860000, 0x20000, "yupik.dtsi cmd_db"),
    ("reserved_xbl_uefi", 0x80880000, 0x14000, "yupik.dtsi reserved_xbl_uefi"),
    ("secdata_apss", 0x808FF000, 0x1000, "yupik.dtsi secdata_apss_mem"),
    ("smem", 0x80900000, 0x200000, "yupik.dtsi smem_mem"),
    ("fw", 0x80B00000, 0x100000, "yupik.dtsi fw_mem"),
    ("wlan_fw", 0x80C00000, 0xC00000, "yupik.dtsi wlan_fw_mem"),
    ("cdsp_secure_heap", 0x81800000, 0x1E00000, "yupik.dtsi cdsp_secure_heap_mem"),
    ("pil_cvp", 0x86200000, 0x500000, "yupik.dtsi pil_cvp_mem"),
    ("pil_adsp", 0x86700000, 0x2800000, "yupik.dtsi pil_adsp_mem"),
    ("pil_cdsp", 0x88F00000, 0x1E00000, "yupik.dtsi pil_cdsp_mem"),
    ("pil_camera", 0x8AD00000, 0x500000, "yupik.dtsi pil_camera_mem"),
    ("pil_video", 0x8B200000, 0x500000, "yupik.dtsi pil_video_mem"),
    ("pil_ipa_fw", 0x8B700000, 0x10000, "yupik.dtsi pil_ipa_fw_mem"),
    ("pil_ipa_gsi", 0x8B710000, 0xA000, "yupik.dtsi pil_ipa_gsi_mem"),
    ("pil_gpu_micro_code", 0x8B71A000, 0x2000, "yupik.dtsi pil_gpu_micro_code_mem"),
    ("pil_mpss", 0x8B800000, 0xF600000, "yupik.dtsi pil_mpss_mem"),
    ("pil_wpss", 0x9AE00000, 0x1900000, "yupik.dtsi pil_wpss_mem"),
    ("removed", 0xC0000000, 0x5100000, "yupik.dtsi removed_mem"),
    ("cont_splash", 0xE1000000, 0x2300000, "yupik.dtsi splash_memory"),
    ("dfps_data", 0xE3300000, 0x100000, "yupik.dtsi dfps_data_memory"),
    ("wdog_cpuctx", 0xADF90000, 0x5C00 * 8, "yupik-moto-extra-overlay.dtsi wdog_cpuctx_mem"),
    ("mmi_annotate", 0xADFCF800, 0x800, "yupik-moto-extra-overlay.dtsi mmi_annotate_mem"),
    ("tzlog", 0xADFD0000, 0x30000, "yupik-moto-extra-overlay.dtsi"),
    ("moto_ramoops", 0xAE000000, 0xC0000, "yupik-moto-extra-overlay.dtsi ramoops"),
]


def list_dtb(dtb, flag, node):
    return subprocess.run(
        ["fdtget", flag, dtb, node],
        check=True, capture_output=True, text=True,
    ).stdout


def properties(dtb, node):
    return set(list_dtb(dtb, "-p", node).split())


def prop_bytes(dtb, node, prop):
    result = subprocess.run(
        ["fdtget", "-t", "bx", dtb, node, prop],
        check=True, capture_output=True, text=True,
    )
    return bytes(int(value, 16) for value in result.stdout.split())


def parse_reserved(dtb):
    root = "/reserved-memory"
    for cell in ("#address-cells", "#size-cells"):
        if prop_bytes(dtb, root, cell) != struct.pack(">I", 2):
            raise ValueError(f"{root}: expected two {cell}")
    if prop_bytes(dtb, root, "ranges"):
        raise ValueError(f"{root}: expected empty ranges")

    regions = []
    for name in list_dtb(dtb, "-l", root).split():
        node = f"{root}/{name}"
        props = properties(dtb, node)
        status = prop_bytes(dtb, node, "status") if "status" in props else b"okay\0"
        if status not in (b"okay\0", b"ok\0", b"disabled\0", b"reserved\0"):
            raise ValueError(f"{node}: unexpected status")
        if "reg" not in props:
            if "size" not in props:
                raise ValueError(f"{node}: missing reg or size")
            continue  # Dynamic reservations do not prove fixed interval coverage.
        reg = prop_bytes(dtb, node, "reg")
        if not reg or len(reg) % 16:
            raise ValueError(f"{node}: expected complete 64-bit address/size tuples")
        for base, size in struct.iter_unpack(">QQ", reg):
            if not size or base + size >= 1 << 64:
                raise ValueError(f"{node}: empty or overflowing range")
            regions.append((name, base, size, status in (b"okay\0", b"ok\0"), "no-map" in props))
    return regions


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    quiet = "--quiet" in sys.argv
    try:
        ours = parse_reserved(sys.argv[1])
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"FAIL invalid reserved-memory: {error}", file=sys.stderr)
        return 1
    on = sorted((b, b + s) for _, b, s, en, _ in ours if en and s)
    fail = 0
    for previous, current in zip(on, on[1:]):
        if previous[1] > current[0]:
            print(f"FAIL overlapping enabled reservations: {previous!r} and {current!r}")
            fail = 1
    if not quiet:
        print("%-20s %-12s %-10s %s" % ("downstream", "base", "size", "covered by (enabled, ours)"))
    for name, base, size, src in DOWNSTREAM:
        end = base + size
        # union coverage of [base, end)
        pos = base
        for b, e in on:
            if b <= pos < e:
                pos = max(pos, e)
        covered = pos >= end
        by = [n for n, b, s, en, _ in ours if en and b < end and base < b + s]
        if not quiet or not covered:
            print("%-20s 0x%09x 0x%-8x %s %s" % (name, base, size,
                  "PASS" if covered else "FAIL uncovered from 0x%x" % pos, ",".join(by)))
        fail |= not covered
    disabled = [(n, b, s) for n, b, s, en, _ in ours if not en]
    for n, b, s in disabled:
        overlap = [d for d in DOWNSTREAM if b < d[1] + d[2] and d[1] < b + s]
        print("INFO  disabled region %s 0x%x+0x%x%s" % (n, b, s,
              " OVERLAPS downstream " + ",".join(d[0] for d in overlap) if overlap else
              " (no downstream carveout here; memory is usable)"))
        fail |= bool(overlap)
    print("reserved-memory coverage:", "FAIL" if fail else "PASS",
          "(%d downstream carveouts, %d enabled regions)" % (len(DOWNSTREAM), len(on)))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
