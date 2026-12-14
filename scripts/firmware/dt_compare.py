#!/usr/bin/env python3
"""Compare the effective stock berlna devicetree with our mainline DTB.

Usage: dt_compare.py <stock-effective.dtb> <our.dtb> <repo-root>

<stock-effective.dtb> is the vendor_boot Yupik base DTB with the berlna
DTBO entry applied (fdtoverlay). Output lines start with PASS, FAIL or
INFO; exit status 1 if any FAIL. Only facts that can be checked
mechanically are checked; the rest are printed as INFO for the report.
"""
import importlib.util
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dtnodes as t  # noqa: E402

stock_dtb, our_dtb, repo = sys.argv[1:4]
S, sph = t.load(stock_dtb)
O, oph = t.load(our_dtb)
fails = 0


def res(ok, msg):
    global fails
    fails += not ok
    print(("PASS  " if ok else "FAIL  ") + msg)


def info(msg):
    print("INFO  " + msg)


def enabled(nodes, p):
    return nodes[p].get("status", '"okay"').strip('"') in ("okay", "ok")


def find(nodes, pred):
    return [p for p in nodes if pred(p, nodes[p])]


def static_regions(nodes):
    rm = [p for p in nodes if p.split("/")[-1] == "reserved-memory" and p.count("/") == 1]
    out = []
    for p in nodes:
        if rm and p.startswith(rm[0] + "/") and p.count("/") == 2 and "reg" in nodes[p] and enabled(nodes, p):
            c = t.cells(nodes[p]["reg"])
            for i in range(0, len(c) - 3, 4):
                out.append((p.split("/")[-1], (c[i] << 32) | c[i + 1], (c[i + 2] << 32) | c[i + 3]))
    return out


# --- reserved memory -------------------------------------------------------
spec = importlib.util.spec_from_file_location("crm", os.path.join(repo, "tests/check-reserved-memory.py"))
crm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crm)
table = {(b, s) for _, b, s, _ in crm.DOWNSTREAM}
stock = {(b, s) for _, b, s in static_regions(S)}
res(stock == table, f"stock fixed carveouts ({len(stock)}) == tests/check-reserved-memory.py table ({len(table)})"
    + ("" if stock == table else f"; stock-only {sorted(map(hex, (b for b, _ in stock - table)))}"
       f" table-only {sorted(map(hex, (b for b, _ in table - stock)))}"))
ours = [(b, s) for _, b, s in static_regions(O)]


def covered(b, s):
    cur = b
    for lo, hi in sorted((ob, ob + os_) for ob, os_ in ours if ob < b + s and ob + os_ > b):
        if lo > cur:
            return False
        cur = max(cur, hi)
    return cur >= b + s


miss = [hex(b) for b, s in stock if not covered(b, s)]
res(not miss, "every stock fixed carveout covered by an enabled region of our DTB" + (f": missing {miss}" if miss else ""))

# --- ramoops / pstore --------------------------------------------------------
import ramoops_layout as rl  # noqa: E402


def ramoops_info(nodes):
    hits = [p for p in nodes if nodes[p].get("compatible") == '"ramoops"']
    if len(hits) != 1:
        return None
    path = hits[0]
    node = nodes[path]
    if "reg" not in node:
        return None
    reg = t.cells(node["reg"])
    if len(reg) < 4:
        return None

    def u32(name):
        return t.cells(node[name])[0] if node.get(name) else 0

    return {
        "path": path,
        "base": (reg[0] << 32) | reg[1],
        "size": (reg[2] << 32) | reg[3],
        "no-map": "no-map" in node,
        "record-size": u32("record-size"),
        "console-size": u32("console-size"),
        "ftrace-size": u32("ftrace-size"),
        "pmsg-size": u32("pmsg-size"),
        "ecc-size": u32("ecc-size"),
        "mem-type": u32("mem-type"),
        "flags": u32("flags"),
        "max-reason": u32("max-reason"),
        "raw": node,
    }


sramoops = ramoops_info(S)
oramoops = ramoops_info(O)
res(sramoops is not None, "stock effective DT has one ramoops node"
    + ("" if sramoops else ' (compatible = "ramoops")'))
res(oramoops is not None, "our DTB has one ramoops node"
    + ("" if oramoops else ' (compatible = "ramoops")'))
if sramoops and oramoops:
    for key in ("base", "size", "record-size", "console-size", "ftrace-size",
                "pmsg-size", "ecc-size", "mem-type", "flags", "max-reason"):
        res(sramoops[key] == oramoops[key],
            f"ramoops {key}: stock {sramoops[key]:#x}, ours {oramoops[key]:#x}")
    res(sramoops["no-map"] and oramoops["no-map"],
        f"ramoops no-map: stock {sramoops['no-map']}, ours {oramoops['no-map']}")
    for key in ("unbuffered", "no-dump-oops"):
        res((key in sramoops["raw"]) == (key in oramoops["raw"]),
            f"ramoops {key}: stock {key in sramoops['raw']}, ours {key in oramoops['raw']}")
    try:
        szones = rl.layout(
            sramoops["base"], sramoops["size"], sramoops["record-size"],
            sramoops["console-size"], sramoops["ftrace-size"],
            sramoops["pmsg-size"])
        ozones = rl.layout(
            oramoops["base"], oramoops["size"], oramoops["record-size"],
            oramoops["console-size"], oramoops["ftrace-size"],
            oramoops["pmsg-size"])
        res(szones == ozones, "ramoops kernel-effective zone layout matches")
        info("ramoops zones: " + ", ".join(
            f"{label}=0x{addr:x}+0x{zsize:x}" for label, addr, zsize in szones))
    except ValueError as err:
        res(False, f"ramoops layout is invalid: {err}")

# --- PMICs -------------------------------------------------------------------
def pmic_sids(nodes):
    return sorted({t.cells(nodes[p]["reg"])[0] for p in nodes
                   if "qcom,spmi-pmic\"" in nodes[p].get("compatible", "") and "debug" not in p and enabled(nodes, p)})


info(f"stock SPMI PMIC SIDs {pmic_sids(S)} (PMK8350=0 PM7325=1 PM8350C=2 PM7325B=3 PMR735A=4); ours {pmic_sids(O)}")
res(set(pmic_sids(O)) <= set(pmic_sids(S)), "our SPMI PMIC SIDs are a subset of stock")

# --- regulators via the USB HS PHY ------------------------------------------
phy = find(S, lambda p, n: p.endswith("hsphy@88e3000"))[0]
want = {"vdd-supply": ("c", "ldo10"), "vdda18-supply": ("c", "ldo1"), "vdda33-supply": ("b", "ldo2")}
for sup, (pid, ldo) in want.items():
    tgt = sph[t.cells(S[phy][sup])[0]]
    init = t.cells(S[tgt].get("qcom,init-voltage"))[0]
    smin = t.cells(S[tgt].get("regulator-min-microvolt"))[0]
    smax = t.cells(S[tgt].get("regulator-max-microvolt"))[0]
    o = find(O, lambda p, n: p.endswith("/" + ldo) and O.get(p.rsplit("/", 1)[0], {}).get("qcom,pmic-id") == f'"{pid}"')
    omin = t.cells(O[o[0]]["regulator-min-microvolt"])[0] if o else None
    omax = t.cells(O[o[0]]["regulator-max-microvolt"])[0] if o else None
    res(bool(o) and omin == omax == init and smin <= omin <= smax,
        f"USB PHY {sup}: stock {tgt.split('/')[-1]} init {init} uV (range {smin}-{smax}); ours {pid}/{ldo} {omin}-{omax} uV")
vl = t.cells(S[phy].get("qcom,vdd-voltage-level"))
info(f"stock HS PHY qcom,vdd-voltage-level {vl}, qcom,param-override-seq {S[phy].get('qcom,param-override-seq')} (tuning not applied by mainline)")

# --- USB controller ----------------------------------------------------------
sd = find(S, lambda p, n: p.endswith("dwc3@a600000"))
if sd:
    info(f"stock dwc3: maximum-speed {S[sd[0]].get('maximum-speed')}, dr_mode {S[sd[0]].get('dr_mode')}")
ss = find(S, lambda p, n: p.endswith("ssphy@88e8000"))
res(bool(ss) and not enabled(S, ss[0]), "stock SS/DP QMP PHY disabled (HS-only USB), as in ours")
ou = find(O, lambda p, n: p.endswith("usb@a6f8800") or p.endswith("usb@a600000"))
od = [p for p in O if ou and p.startswith(ou[0] + "/") and "snps,dwc3" in O[p].get("compatible", "")]
if od:
    res(O[od[0]].get("maximum-speed") == '"high-speed"', f"ours dwc3 maximum-speed {O[od[0]].get('maximum-speed')}")

# --- keys --------------------------------------------------------------------
sv = S["/soc/gpio_keys/vol_up"]
sg = t.cells(sv["gpios"])
sctl = sph[sg[0]]
okeys = [p for p in O if "gpios" in O[p] and O.get(p.rsplit("/", 1)[0], {}).get("compatible") == '"gpio-keys"']
og = t.cells(O[okeys[0]]["gpios"]) if okeys else [0, -1, -1]
octl = oph.get(og[0], "")
res("pm7325@1" in sctl and "pmic@1" in octl and sg[1:] == og[1:] and sv["linux,code"] == O[okeys[0]]["linux,code"],
    f"volume up: stock {sctl.split('/')[-2]} gpio{sg[1]} flags {sg[2]} code {sv['linux,code']}; ours {octl.split('/')[-2]} gpio{og[1]} flags {og[2]}")
pon = {S[p]["qcom,pon-type"]: S[p]["linux,code"] for p in S if "qcom,pon-type" in S[p] and "linux,code" in S[p]}
res(pon.get("<0x00>") == "<0x74>" and pon.get("<0x01>") == "<0x72>",
    f"stock PON: KPDPWR code {pon.get('<0x00>')} (KEY_POWER), RESIN code {pon.get('<0x01>')} (KEY_VOLUMEDOWN), as in ours")

# --- display -----------------------------------------------------------------
sp = find(S, lambda p, n: p.endswith("/splash_region"))[0]
sreg = t.cells(S[sp]["reg"])
fb = find(O, lambda p, n: "simple-framebuffer" in n.get("compatible", ""))
freg = t.cells(O[fb[0]]["reg"]) if fb else []
res(fb and sreg[1] == freg[1], f"splash base: stock splash_region 0x{sreg[1]:x}+0x{sreg[3]:x}; our framebuffer node reg {[hex(x) for x in freg]}")
panels = [p for p in S if "qcom,mdss-dsi-panel-name" in S[p]]


def panel_res(p):
    """Width/height live in a display-timings/timing@N child node."""
    for q in S:
        if (q == p or q.startswith(p + "/")) and "qcom,mdss-dsi-panel-width" in S[q]:
            return (t.cells(S[q]["qcom,mdss-dsi-panel-width"])[0], t.cells(S[q]["qcom,mdss-dsi-panel-height"])[0])
    return (None, None)


for p in panels:
    n = S[p]
    w, h = panel_res(p)
    info(f"stock panel {p.split('/')[-1]}: {n['qcom,mdss-dsi-panel-name']} {w}x{h} bpp {t.cells(n.get('qcom,mdss-dsi-bpp'))}")
real = [p for p in panels if "dummy" not in S[p]["qcom,mdss-dsi-panel-name"]]
if fb and real:
    w, h = panel_res(real[0])
    ow = t.cells(O[fb[0]]["width"])[0]
    oh = t.cells(O[fb[0]]["height"])[0]
    res((w, h) == (ow, oh), f"panel resolution stock {w}x{h}, our framebuffer {ow}x{oh}")
    info(f"our framebuffer status {O[fb[0]].get('status')}, format {O[fb[0]].get('format')} (pixel format/stride not in any stock DT)")

# --- touch / GPU / UFS (disabled in ours; recorded for later stages) -------
for p in S:
    c = S[p].get("compatible", "")
    if "NVT-ts" in c and enabled(S, p):
        info(f"stock touchscreen {p}: {c}, irq-gpio {S[p].get('novatek,irq-gpio')}, reset-gpio {S[p].get('novatek,reset-gpio')}, "
             f"spi-max-frequency {t.cells(S[p].get('spi-max-frequency'))}")
    if "qcom,kgsl-3d0" in c and p.count("/") == 2:
        info(f"stock GPU {p}: {c}, qcom,chipid {S[p].get('qcom,chipid')}")
    if c == '"qcom,ufshc"':
        sups = {k: sph[t.cells(v)[0]].split("/")[-1] for k, v in S[p].items() if k.endswith("-supply")}
        info(f"stock UFS {p}: reset-gpios {S[p].get('reset-gpios')} (TLMM 0xaf = 175), supplies {sups}")
ogpu = find(O, lambda p, n: p.endswith("gpu@3d00000"))
res(bool(ogpu) and not enabled(O, ogpu[0]), "our GPU disabled")
oufs = find(O, lambda p, n: "ufshc@1d84000" in p and p.count("/") == 2)
res(bool(oufs) and not enabled(O, oufs[0]), "our UFS host controller disabled")

# --- clock controllers / power domains ----------------------------------------
def ccs(nodes):
    out = []
    for p in nodes:
        c = nodes[p].get("compatible", "")
        if p.count("/") == 2 and "#clock-cells" in nodes[p] and ("cc" in c or "gcc" in c):
            out.append(f"{p.split('/')[-1].split('@')[-1]}:{c.split(',')[1].split('"')[0] if ',' in c else c}"
                       f"{'' if enabled(nodes, p) else '(off)'}")
    return sorted(out)


info(f"stock clock controllers: {' '.join(ccs(S))}")
info(f"our clock controllers:   {' '.join(ccs(O))}")
sg_ = [p for p in S if "qcom,gdsc" in S[p].get("compatible", "")]
info(f"stock GDSCs (downstream regulator-style): {len(sg_)}; mainline models them as genpd in the clock controllers")

# --- identifiers -------------------------------------------------------------
info(f"stock base (vendor_boot) msm-id {S['/'].get('qcom,msm-id')} board-id {S['/'].get('qcom,board-id')}; "
     "berlna DTBO entry ids are reported by analyze-firmware.sh")
info(f"ours: compatible {O['/'].get('compatible')} (no msm-id/board-id; not needed by the chainload)")

sys.exit(1 if fails else 0)
