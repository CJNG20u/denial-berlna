#!/usr/bin/env python3
"""P8-G1 DTB delta check. HOST ONLY; reads two DTBs with dtc, writes nothing.

  phase8-glink-dtb.py BASE.dtb GLINK.dtb

BASE is the reviewed display-touch-thermal DTB. GLINK may differ from it only by:
  - /soc@0/remoteproc@3700000: status "okay" and the berlna firmware-name;
  - a new /pmic-glink node (spacewar/dubai compatible list, cells, two cooling
    cells, the stock berlna 7-level charge-current table, no child node);
  - three passive trips on chg-skin-thermal (37888, 39936, 41984) and three
    cooling maps from them to /pmic-glink states 4, 5 and 7.
dtc renumbers phandles when nodes are added. A cell that differs is accepted
only when both values are phandles naming the same node (dtc resolves every
&label against one numbering; the G1 source uses no literal phandle). Every
other node and property must be identical: CPU and critical trips, the other
remoteprocs (disabled) and the peripheral-only USB node included.
"""
import re
import subprocess
import sys

ADSP = "/soc@0/remoteproc@3700000"
GLINK = "/pmic-glink"
CHG = "/thermal-zones/chg-skin-thermal"
USB = "/soc@0/usb@a600000"
TABLE = [6000000, 5000000, 4000000, 3000000, 1500000, 1000000, 500000]
TRIPS = {"3a": (37888, 4), "1a5": (39936, 5), "0a5": (41984, 7)}


def load(path):
    out = subprocess.run(["dtc", "-q", "-I", "dtb", "-O", "dts", "-s", path],
                         check=True, capture_output=True, text=True).stdout
    nodes, stack = {}, []
    for raw in out.splitlines():
        line = raw.strip()
        if not line or line.startswith("/dts-v1/") or line.startswith("/memreserve/"):
            continue
        if line.endswith("{"):
            stack.append(line[:-1].strip())
            nodes.setdefault("/" + "/".join(stack[1:]), {})
            continue
        if line == "};":
            stack.pop()
            continue
        key, _, val = line.rstrip(";").partition(" = ")
        nodes["/" + "/".join(stack[1:])][key.strip()] = val.strip()
    ph = {int(p["phandle"].strip("<>"), 16): n for n, p in nodes.items() if "phandle" in p}
    return nodes, ph


def tokens(v):
    return re.findall(r'"[^"]*"|<|>|\[|\]|,|[^\s,<>\[\]]+', v)


def num(t):
    return int(t, 16) if re.fullmatch(r"0x[0-9a-f]+", t or "") else None


def same_value(node, key, bv, gv, bph, gph, errors):
    bt, gt = tokens(bv), tokens(gv)
    if len(bt) != len(gt):
        errors.append(f"{node} {key}: {bv} -> {gv}")
        return
    for b, g in zip(bt, gt):
        nb, ng = num(b), num(g)
        if b == g and nb is None:
            continue
        if key == "phandle":
            if bph.get(nb) == node and gph.get(ng) == node:
                continue
            errors.append(f"{node} phandle: {bv} -> {gv}")
            return
        if b == g:
            continue
        if nb is None or ng is None or nb not in bph or bph[nb] != gph.get(ng):
            errors.append(f"{node} {key}: {bv} -> {gv}")
            return


def main():
    (base, bph), (glink, gph) = (load(p) for p in sys.argv[1:3])
    errors = []
    # dtc compiles every &label reference against the same renumbering, so a
    # reference cannot keep a stale number; the G1 layer itself must not use a
    # literal phandle (checked on the source by tests/check-phase8.sh).
    moved = {v for v in bph if gph.get(v) != bph[v]}
    expect = {k: dict(v) for k, v in base.items()}
    a = expect.get(ADSP, {})
    if a.get("status") != '"disabled"' or "firmware-name" in a:
        errors.append("base ADSP is not the disabled 5H node")
    a.update({"status": '"okay"', "firmware-name": '"qcom/sm7325/motorola/berlna/adsp.mdt"'})

    gl = dict(glink.get(GLINK, {}))
    gl_ph = gl.pop("phandle", None)
    want = {"compatible": '"qcom,sm7325-pmic-glink", "qcom,qcm6490-pmic-glink", "qcom,pmic-glink"',
            "#address-cells": "<0x01>", "#size-cells": "<0x00>", "#cooling-cells": "<0x02>",
            "qcom,charge-current-limits-microamp": "<" + " ".join("0x%x" % x for x in TABLE) + ">"}
    if gl != want or gl_ph is None:
        errors.append(f"pmic-glink node: {glink.get(GLINK)}")
    new = {GLINK}
    for tag, (temp, state) in TRIPS.items():
        tp, mp = f"{CHG}/trips/trip-charge-{tag}", f"{CHG}/cooling-maps/map-charge-{tag}"
        t = dict(glink.get(tp, {}))
        tph = t.pop("phandle", None)
        if t != {"temperature": "<0x%x>" % temp, "hysteresis": "<0x800>", "type": '"passive"'} or tph is None:
            errors.append(f"{tp}: {glink.get(tp)}")
        m = glink.get(mp, {})
        mt = [x for x in tokens(m.get("trip", "")) if x not in "<>"]
        cd = [x for x in tokens(m.get("cooling-device", "")) if x not in "<>"]
        if (set(m) != {"trip", "cooling-device"} or len(mt) != 1 or gph.get(num(mt[0])) != tp
                or len(cd) != 3 or gph.get(num(cd[0])) != GLINK or cd[1:] != ["0x%02x" % state] * 2):
            errors.append(f"{mp}: {m}")
        new |= {tp, mp}

    for node in sorted(set(expect) | set(glink)):
        if node in new:
            if node in base:
                errors.append(f"{node} already exists in BASE")
            continue
        if node not in glink or node not in expect:
            errors.append(f"node {'removed' if node not in glink else 'added'}: {node}")
            continue
        b, g = expect[node], glink[node]
        if set(b) != set(g):
            errors.append(f"{node}: properties {sorted(set(b) ^ set(g))}")
            continue
        for key in b:
            if b[key] != g[key]:
                same_value(node, key, b[key], g[key], bph, gph, errors)
    if any(n.startswith(GLINK + "/") for n in glink):
        errors.append("pmic-glink has a child node (connector)")
    for node in ("/soc@0/remoteproc@4080000", "/soc@0/remoteproc@8a00000", "/soc@0/remoteproc@a300000"):
        if glink.get(node, {}).get("status") != '"disabled"':
            errors.append(f"{node} is not disabled")
    if glink.get(USB, {}).get("dr_mode") != '"peripheral"':
        errors.append("USB is not peripheral-only")
    crit = glink.get(f"{CHG}/trips/trip-critical", {})
    if crit.get("temperature") != "<0xea60>" or crit.get("type") != '"critical"':
        errors.append("chg-skin critical trip changed")
    if errors:
        sys.exit("FAIL G1 DTB:\n  " + "\n  ".join(errors))
    print("PASS G1 DTB: display-touch-thermal + ADSP status/firmware-name + pmic-glink (stock 7-level "
          "charge table, no connector) + chg-skin charge trips 37888/39936/41984 -> states 4/5/7; "
          "CPU and critical trips, MPSS/CDSP/WPSS off, peripheral-only USB unchanged; "
          f"otherwise only {len(moved)} renumbered phandles")


if __name__ == "__main__":
    main()
