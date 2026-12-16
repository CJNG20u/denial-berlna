#!/usr/bin/env python3
"""Offline P8-1T r2 routing and register replay. No device or kernel build."""
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[1]
out = Path(os.environ.get("OUT_DIR", repo.parent / "denial-berlna-out"))
src = Path(os.environ.get("SRC_DIR", repo.parent / "denial-berlna-src"))
gate = runpy.run_path(str(repo / "scripts/host/phase8-thermal.py"))
cells, require = gate["cells"], gate["require"]
base = "/soc/qcom,spmi@c440000/"
pmk = base + "qcom,pmk8350@0/"
label = "pm7325b_chg_skin_therm"


def route(path, stock):
    if not stock:
        require(hashlib.sha256(path.read_bytes()).hexdigest() ==
                "f2e26acee3f6beb49e32963ffec46a61c17bb873bc5cceb67772be13f732a048",
                "expected reviewed eighth-boot payload")
    nodes = gate["dtb"](path)
    z = "/soc/thermal-zones/chg_therm" if stock else "/thermal-zones/chg-skin-thermal"
    tm = pmk + "adc_tm@3400" if stock else gate["ADCTM"]
    adc = pmk + "vadc@3100" if stock else gate["VADC"]
    mon = tm + "/" + (label if stock else "chg-skin-therm@3")
    inp = adc + "/" + (label if stock else "channel@34b")
    for p in (z, tm, adc, mon, inp):
        require(gate["gate"].enabled(nodes, p), "disabled " + p)
    require(nodes[adc]["compatible"] == b"qcom,spmi-adc7\0", "unexpected calibration path")
    require(nodes[tm]["compatible"] == (b"qcom,adc-tm7\0" if stock else b"qcom,spmi-adc-tm5-gen2\0"),
            "unexpected monitor")
    require(nodes[inp]["label"] == label.encode() + b"\0", "ADC label")
    channel, = cells(nodes[inp]["reg"])
    ref, = cells(nodes[mon]["reg"])
    require(channel == 0x34b and ref == (channel if stock else 3), "SID or channel")
    require(cells(nodes[z]["thermal-sensors"]) == (*cells(nodes[tm]["phandle"]), ref), "zone wiring")
    io = cells(nodes[tm if stock else mon]["io-channels"])
    require(list(zip(io[::2], io[1::2])).count((*cells(nodes[adc]["phandle"]), channel)) == 1,
            "ambiguous IIO route")
    for p in (inp, mon):
        settle = "qcom,hw-settle-time" + ("-us" if p == mon and not stock else "")
        require("qcom,ratiometric" in nodes[p] and cells(nodes[p][settle]) == (200,), "cal/settle")
        require(not {"qcom,avg-samples", "qcom,decimation"} & nodes[p].keys(), "non-default sampling")
    require(cells(nodes[inp]["qcom,pre-scaling"]) == (1, 1), "prescale")
    if stock:
        gpio = base + "qcom,pm7325b@3/pinctrl@8800"
        require(not any(p.startswith(gpio + "/") for p in nodes), "GPIO states need review")
        handle = nodes[gpio]["phandle"]
        for props in nodes.values():
            for name, value in props.items():
                if name.endswith(("gpios", "gpio")):
                    require(handle not in value, "PM7325B GPIO consumer needs review")
        # adc-tm.c assigns btm_ch by child iteration, not io-channels order.
        slot = [p for p in nodes if p.rpartition("/")[0] == tm].index(mon)
    else:
        slot = ref
    print(f"PASS {path.name}: {z.split('/')[-1]} -> monitor slot {slot} -> SID 3, channel 0x4b")
    return slot


def git_source(tree, rev, file):
    return subprocess.check_output(["git", "-C", src/tree, "show", rev + ":" + file], text=True)


def replay(work, stock, slots):
    tree, rev = (("moto-kernel-msm", "78c86034c0606de627dd3592d889543749703f4d") if stock else
                 ("linux-perpetua", "0c4e7e76fc3d54fdea38b6994f89443a24aa73b8"))
    adc = git_source(tree, rev, "drivers/iio/adc/qcom-spmi-adc5.c")
    tm = git_source(tree, rev, "drivers/thermal/qcom/" +
                    ("adc-tm7.c" if stock else "qcom-spmi-adc-tm5.c"))
    # Keep direct configuration intact. For ADC-TM exercise only the fields
    # before thresholds, independent of IRQ policy and handshake.
    with (work/"setup.h").open("w") as h:
        for line in (adc + "\n" + tm).splitlines():
            if re.match(r"^#define (ADC5_USR_|ADC_APP_|ADC_TM_)", line):
                print(line, file=h)
        for name in ("static void adc5_update_dig_param(", "static int adc7_configure("):
            start = adc.index(name)
            print(adc[start:adc.index("\n}", start)+2], file=h)
        start = tm.index("buf[0] =", tm.index("static int adc_tm7_configure(" if stock else
                                              "static int adc_tm5_gen2_configure("))
        end = tm.index(";", tm.index("buf[5] =", start)) + 1
        print("static void monitor(u8 *buf, struct params *" +
              ("sensor" if stock else "channel") + ") {", tm[start:end], "}", file=h)
    binary = work/"replay"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Werror", "-I", work,
                    Path(__file__).with_name("phase8-charging.c"), "-o", binary], check=True)
    for slot in slots:
        subprocess.run([binary, str(slot)], check=True)
    print("PASS", tree, "direct and monitor setup, 256 inherited byte values per slot")


if __name__ == "__main__":
    live = route(out/"device-backup/images/live-abl-fdt.dtb", True)
    effective = route(out/"firmware/effective/berlna-effective.dtb", True)
    linux = route(out/"preserved-phase8-p8-1t-eighth-boot/UNSAFE-chainload-phase8-p8-1t/payload.dtb", False)
    with tempfile.TemporaryDirectory() as tmp:
        replay(Path(tmp), True, [live, effective])
        replay(Path(tmp), False, [linux])
