"""Phase 6D host checks: display candidate DT delta and pinned PHY math.

Host-only. Reads compiled DTBs from scratch and pinned Git blobs. Never
touches a device, a payload or the 5H snapshot.
"""
import copy
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase6a as gate
import phase6c
from phase6a import cells, require

SOC = gate.SOC
MDSS = SOC + "display-subsystem@ae00000"
MDP = MDSS + "/display-controller@ae01000"
DSI = MDSS + "/dsi@ae94000"
PHY = MDSS + "/phy@ae94400"
PANEL = DSI + "/panel@0"
RSC = SOC + "rsc@18200000/"
L10C, L6B, L12C = RSC + "regulators-1/ldo10", RSC + "regulators-0/ldo6", RSC + "regulators-1/ldo12"
USBPHY = SOC + "phy@88e3000"
SMMU = SOC + "iommu@15000000"
SPLASH = "/reserved-memory/splash@e1000000"
FB = "/chosen/framebuffer@e1000000"
OKAY, OFF = b"okay\0", b"disabled\0"

NEW_NODES = {L6B, L12C, PANEL, PANEL + "/port", PANEL + "/port/endpoint"}
ENABLED = {FB, MDSS, DSI, PHY}  # MDP has no status: MDSS gates it
ADDED = {(FB, "memory-region"), (FB, "interconnects"), (SPLASH, "iommu-addresses"),
         (MDSS, "memory-region"), (DSI, "vdda-supply"), (PHY, "vdds-supply"),
         (DSI + "/ports/port@1/endpoint", "data-lanes"),
         (DSI + "/ports/port@1/endpoint", "remote-endpoint")}
# Nodes that gained a phandle because the candidate references them.
REFERENCED = {SPLASH, MDSS, DSI + "/ports/port@1/endpoint"}


def u32(*values):
    return b"".join(struct.pack(">I", v) for v in values)


def phandle_map(base, cand):
    return {base[p]["phandle"]: cand[p]["phandle"] for p in base
            if "phandle" in base[p] and p in cand and "phandle" in cand[p]}


def same_modulo_phandles(a, b, mapping):
    if a == b:
        return True
    if len(a) != len(b) or len(a) % 4:
        return False
    for i in range(0, len(a), 4):
        x, y = a[i:i + 4], b[i:i + 4]
        if x != y and mapping.get(x) != y:
            return False
    return True


def check_delta(base, cand):
    """The candidate is the 5H board plus exactly the reviewed display delta."""
    require(set(cand) - set(base) == NEW_NODES, "unexpected node set")
    require(not set(base) - set(cand), "node removed")
    mapping = phandle_map(base, cand)
    for path in base:
        b, c = base[path], cand[path]
        keys = set(b) | set(c)
        for key in sorted(keys):
            if key == "phandle" and key not in b:
                require(path in REFERENCED, "new phandle on " + path)
                continue
            if key == "status" and path in ENABLED:
                require(b.get(key) == OFF and c.get(key) == OKAY, "status " + path)
                continue
            if key not in b:
                require((path, key) in ADDED, "added %s:%s" % (path, key))
                continue
            require(key in c, "removed %s:%s" % (path, key))
            if key == "phandle":
                continue
            require(same_modulo_phandles(b[key], c[key], mapping),
                    "changed %s:%s" % (path, key))


def supply_consumers(nodes, rail):
    handle = nodes[rail]["phandle"]
    return sorted((path, key) for path, props in nodes.items() if gate.enabled(nodes, path)
                  for key, value in props.items()
                  if key.endswith("-supply") and value == handle)


def check_candidate(nodes):
    """Ownership invariants that must hold before any review of a handoff."""
    gate.check_gpio(nodes)
    for name in ("ufshc@1d84000", "phy@88e8000", "gpu@3d00000", "efuse@784000",
                 "geniqup@ac0000/spi@a94000"):
        require(nodes[SOC + name].get("status") == OFF, name)
    for path, props in nodes.items():
        require("firmware-name" not in props, "unapproved firmware")
        compat = props.get("compatible", b"").lower()
        if any(s in compat for s in (b"ufs", b"sdhci", b"mmc", b"nvme", b"wled", b"lcdb",
                                     b"novatek", b"pm7325b")):
            require(not gate.enabled(nodes, path), "unapproved peripheral " + path)
    require(nodes[SOC + "watchdog@17c10000"]["status"] == b"reserved\0", "watchdog")

    # ACM transport and its three rails exactly as 5H.
    usb = nodes[SOC + "usb@a600000"]
    require(usb["status"] == nodes[USBPHY]["status"] == OKAY and
            usb["dr_mode"] == b"peripheral\0", "ACM transport")
    # L10C: fixed 880 mV, no load or mode changes, exactly USB PLL + DSI PHY.
    rail = nodes[L10C]
    require(rail["regulator-min-microvolt"] == rail["regulator-max-microvolt"] == u32(880000),
            "L10C voltage")
    for path in (L10C, L6B, L12C):
        for key in ("regulator-allow-set-load", "regulator-allow-bypass",
                    "regulator-boot-on", "regulator-always-on", "regulator-allowed-modes"):
            require(key not in nodes[path], "rail policy %s:%s" % (path, key))
    require(supply_consumers(nodes, L10C) == sorted([(USBPHY, "vdda-pll-supply"), (PHY, "vdds-supply")]),
            "L10C consumers")
    require(supply_consumers(nodes, L6B) == [(DSI, "vdda-supply")], "L6B consumers")
    require(supply_consumers(nodes, L12C) == [(PANEL, "vddi-supply")], "L12C consumers")
    for path, uv in ((L6B, 1200000), (L12C, 1800000)):
        require(nodes[path]["regulator-min-microvolt"] ==
                nodes[path]["regulator-max-microvolt"] == u32(uv), "voltage " + path)

    # Splash: reserved no-map, identity mapped for MDSS, one owner then msm.
    splash = nodes[SPLASH]
    require("no-map" in splash and cells(splash["reg"]) == (0, 0xe1000000, 0, 0x2400000),
            "splash reservation")
    require(splash["iommu-addresses"] == nodes[MDSS]["phandle"] + u32(0, 0xe1000000, 0, 0x2400000),
            "splash identity mapping")
    fb = nodes[FB]
    require(fb["status"] == OKAY and fb["memory-region"] == splash["phandle"], "boot framebuffer")
    require(cells(fb["reg"])[:2] == (0, 0xe1000000) and cells(fb["stride"]) == (4320,), "fb geometry")
    require(nodes[MDSS]["memory-region"] == splash["phandle"], "boot display handover")
    require(nodes[MDSS]["iommus"] == nodes[SMMU]["phandle"] + u32(0x900, 0x402), "MDSS stream")
    require(len(cells(fb["interconnects"])) == 6, "fb interconnect hold")
    require(fb["interconnects"] == nodes[MDSS]["interconnects"][:24], "fb path equals mdp0-mem")

    # One DSI link, four lanes, reciprocal graph, reset on a free TLMM line.
    panel = nodes[PANEL]
    require(panel["compatible"] == b"motorola,berlna-tianma-nt36672e\0" and
            cells(panel["reg"]) == (0,), "panel identity")
    require(not {"avdd-supply", "avee-supply", "backlight"} & set(panel), "bias or light handle")
    tlmm = nodes[gate.TLMM]
    require(panel["reset-gpios"] == tlmm["phandle"] + u32(44, 1), "reset TLMM 44 active low")
    out, inp = nodes[DSI + "/ports/port@1/endpoint"], nodes[PANEL + "/port/endpoint"]
    require(out["remote-endpoint"] == inp["phandle"] and inp["remote-endpoint"] == out["phandle"],
            "DSI graph")
    require(cells(out["data-lanes"]) == (0, 1, 2, 3), "lanes")
    dsi_in = nodes[DSI + "/ports/port@0/endpoint"]
    intf1 = nodes[MDP + "/ports/port@0/endpoint"]
    require(dsi_in["remote-endpoint"] == intf1["phandle"], "INTF1 to DSI0")
    require(nodes[DSI]["phys"] == nodes[PHY]["phandle"], "DSI PHY")
    for p in (MDSS, MDP, DSI, PHY):
        require(gate.enabled(nodes, p), "display node off " + p)
    for p in (MDSS + "/displayport-controller@ae90000", MDSS + "/edp@aea0000"):
        require(not gate.enabled(nodes, p), "extra display output " + p)


MUTATIONS = [
    ("L10C retune", L10C, "regulator-max-microvolt", u32(900000)),
    ("L10C load control", L10C, "regulator-allow-set-load", b""),
    ("L12C always-on", L12C, "regulator-always-on", b""),
    ("no handover", MDSS, "memory-region", None),
    ("no splash map", SPLASH, "iommu-addresses", None),
    ("splash shifted", SPLASH, "iommu-addresses", None),
    ("UFS enabled", SOC + "ufshc@1d84000", "status", OKAY),
    ("GPU enabled", SOC + "gpu@3d00000", "status", OKAY),
    ("SPI13 enabled", SOC + "geniqup@ac0000/spi@a94000", "status", OKAY),
    ("reserved reset", PANEL, "reset-gpios", None),
    ("reset polarity", PANEL, "reset-gpios", None),
    ("bias handle", PANEL, "avdd-supply", None),
    ("third L10C consumer", PANEL, "vddi-supply", None),
    ("two lanes", DSI + "/ports/port@1/endpoint", "data-lanes", u32(0, 1)),
    ("fb removed", FB, "status", OFF),
    ("eDP enabled", MDSS + "/edp@aea0000", "status", OKAY),
    ("firmware", PANEL, "firmware-name", b"x\0"),
]


def mutate(nodes, name, path, key, value):
    changed = copy.deepcopy(nodes)
    tlmm = changed[gate.TLMM]["phandle"]
    if name == "splash shifted":
        value = changed[MDSS]["phandle"] + u32(0, 0xe1001000, 0, 0x2400000)
    elif name == "reserved reset":
        value = tlmm + u32(48, 1)
    elif name == "reset polarity":
        value = tlmm + u32(44, 0)
    elif name == "bias handle":
        value = changed[L12C]["phandle"]
    elif name == "third L10C consumer":
        value = changed[L10C]["phandle"]
    if value is None:
        del changed[path][key]
    else:
        changed[path][key] = value
    return changed


def check_mutations(nodes):
    rejected = 0
    for name, path, key, value in MUTATIONS:
        try:
            check_candidate(mutate(nodes, name, path, key, value))
        except (ValueError, KeyError):
            rejected += 1
            continue
        sys.exit("accepted unsafe candidate change: " + name)
    return rejected


def phy_helpers(perpetua):
    """Whole pinned functions for the 7 nm D-PHY timing and PLL fraction."""
    def msm(path):
        return phase6c.source(perpetua, phase6c.PERPETUA, "drivers/gpu/drm/msm/" + path)

    def function(data, signature):
        start = data.index(signature)
        return data[start:data.index("\n}", start) + 2] + "\n"

    def block(data, start, end):
        a = data.index(start)
        return data[a:data.index(end, a) + len(end)] + "\n"

    dsi_h, phy_h, phy, nm7 = (msm("dsi/dsi.h"), msm("dsi/phy/dsi_phy.h"),
                              msm("dsi/phy/dsi_phy.c"), msm("dsi/phy/dsi_phy_7nm.c"))
    return "".join([
        block(dsi_h, "struct msm_dsi_phy_shared_timings {", "};"),
        block(dsi_h, "struct msm_dsi_phy_clk_request {", "};"),
        block(phy_h, "struct msm_dsi_dphy_timing {", "};"),
        block(phy, "#define S_DIV_ROUND_UP(n, d)", "\n}"),
        function(phy, "int msm_dsi_dphy_timing_calc_v4("),
        block(nm7, "#define VCO_REF_CLK_RATE", "\n"),
        block(nm7, "#define FRAC_BITS", "\n"),
        block(nm7, "struct dsi_pll_config {", "};"),
        function(nm7, "static void dsi_pll_calc_dec_frac("),
    ])


def main(argv):
    if argv[:1] == ["phy"]:
        sys.stdout.write(phy_helpers(argv[1]))
        return
    base, cand = (gate.flatten(gate.Fdt(gate.read_regular_file(Path(p))).root) for p in argv)
    check_delta(base, cand)
    check_candidate(cand)
    rejected = check_mutations(cand)
    print("PASS candidate delta, ownership invariants and %d rejected mutations" % rejected)


if __name__ == "__main__":
    main(sys.argv[1:])
