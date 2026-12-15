"""Phase 6E host checks: touch candidate DT delta and SPI clock arithmetic.

Host-only. Reads compiled DTBs from scratch and pinned Git blobs. Never
touches a device, a payload or the 5H snapshot.

    phase6e.py BASE_6D.dtb CANDIDATE_6E.dtb   DT delta, ownership, mutations
    phase6e.py clock PERPETUA_TREE            GENI SE clock choice for 9.6 MHz
"""
import copy
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase6a as gate
import phase6c
import phase6d
from phase6a import cells, require

SOC = gate.SOC
QUP1 = SOC + "geniqup@ac0000"
SPI13 = QUP1 + "/spi@a94000"
TOUCH = SPI13 + "/touchscreen@0"
GPI1 = SOC + "dma-controller@a00000"
TLMM = gate.TLMM
ACTIVE = (TLMM + "/qup-spi13-data-clk-state", TLMM + "/qup-spi13-cs-state")
SLEEP = (TLMM + "/spi13-sleep-state", TLMM + "/spi13-cs-sleep-state")
OKAY, OFF = phase6d.OKAY, phase6d.OFF
u32 = phase6d.u32

FIRMWARE = b"novatek/novatek_ts-NT36675-21061805-603a-berlna.bin\0"
SPI_PINS, IRQ, RESET = {52, 53, 54, 55}, 81, 105
MAX_HZ = 9600000

NEW_NODES = {TOUCH} | set(SLEEP)
ENABLED = {QUP1, SPI13, GPI1}
ADDED = {(SPI13, "pinctrl-1")} | {(p, k) for p in ACTIVE for k in ("drive-strength", "bias-disable")}
CHANGED = {(SPI13, "pinctrl-names")}
# The panel gains a phandle because the touch node points at it.
REFERENCED = {phase6d.PANEL}


def check_delta(base, cand):
    """The candidate is the 6D candidate plus exactly the reviewed touch delta."""
    require(set(cand) - set(base) == NEW_NODES, "unexpected node set")
    require(not set(base) - set(cand), "node removed")
    mapping = phase6d.phandle_map(base, cand)
    for path in base:
        b, c = base[path], cand[path]
        for key in sorted(set(b) | set(c)):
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
            if key == "phandle" or (path, key) in CHANGED:
                continue
            require(phase6d.same_modulo_phandles(b[key], c[key], mapping),
                    "changed %s:%s" % (path, key))


def state_pins(nodes, handle):
    """TLMM pins a pinctrl state handle configures, with each config node."""
    base = next(p for p, n in nodes.items() if n.get("phandle") == handle)
    found = []
    for path, props in nodes.items():
        if path == base or path.startswith(base + "/"):
            pins = [int(p[4:]) for p in props.get("pins", b"").split(b"\0")
                    if re.fullmatch(rb"gpio\d+", p)]
            if pins:
                found.append((pins, props))
    return base, found


def pin_owners(nodes):
    """Enabled consumers of each TLMM pin, through pinctrl or GPIO specifiers."""
    tlmm = nodes[TLMM]["phandle"]
    owners = {}
    for path, props in nodes.items():
        if not gate.enabled(nodes, path) or path.startswith(TLMM + "/"):
            continue
        for key, value in props.items():
            pins = []
            if re.fullmatch(r"pinctrl-\d+", key):
                for ref, in struct.iter_unpack(">4s", value):
                    base, found = state_pins(nodes, ref)
                    if base.startswith(TLMM + "/"):
                        pins += [p for group, _ in found for p in group]
            elif key.endswith(("gpios", "-gpio")):
                raw = cells(value)
                pins += [pin for ph, pin in zip(raw, raw[1:]) if u32(ph) == tlmm]
            for pin in pins:
                owners.setdefault(pin, set()).add(path)
    return owners


def check_touch(nodes):
    """SPI13 and the NT36675 exactly as the stock evidence, and nothing else."""
    gate.check_gpio(nodes)
    smmu = nodes[phase6d.SMMU]["phandle"]
    for path in (QUP1, SPI13, GPI1, phase6d.SMMU):
        require(gate.enabled(nodes, path), "off " + path)
    # Only SE5 of wrapper 1 runs: the I2C and UART personalities of the same
    # engine and every other engine stay off.
    for path in nodes:
        if path.startswith(QUP1 + "/") and path.count("/") == QUP1.count("/") + 1:
            require(gate.enabled(nodes, path) == (path == SPI13), "wrapper 1 child " + path)
    require(nodes[QUP1]["iommus"] == smmu + u32(0x43, 0), "QUP1 stream")
    gpi = nodes[GPI1]
    require(gpi["iommus"] == smmu + u32(0x56, 0) and cells(gpi["dma-channel-mask"]) == (0x1e,),
            "GPI DMA 1 stream and channels")
    spi = nodes[SPI13]
    require(spi["compatible"] == b"qcom,geni-spi\0", "SPI13 compatible")
    require(cells(spi["reg"]) == (0, 0xa94000, 0, 0x4000), "SPI13 address")
    require(spi["dmas"] == gpi["phandle"] + u32(0, 5, 1) + gpi["phandle"] + u32(1, 5, 1),
            "GPI channel 5, SPI protocol")
    require(spi["pinctrl-names"] == b"default\0sleep\0", "pin states")

    # Pin states as the stock qupv3_se13_spi_active/_sleep/_cs_sleep.
    def states(key, expected):
        got = []
        for ref, in struct.iter_unpack(">4s", spi[key]):
            got += state_pins(nodes, ref)[1]
        require(len(got) == len(expected), key)
        for (pins, props), (want, function, bias) in zip(got, expected):
            require(pins == want and props.get("function") == function and
                    cells(props.get("drive-strength", b"")) == (6,) and bias in props and
                    not {"bias-pull-up", "bias-pull-down", "bias-disable"} - {bias} & set(props),
                    "%s pins %s" % (key, pins))
    states("pinctrl-0", [([52, 53, 54], b"qup15\0", "bias-disable"),
                         ([55], b"qup15\0", "bias-disable")])
    states("pinctrl-1", [([52, 53, 54], b"gpio\0", "bias-disable"),
                         ([55], b"gpio\0", "bias-pull-up")])

    # The controller, CS0 at 9.6 MHz at most, IRQ 81, reset 105, no rail.
    t = nodes[TOUCH]
    tlmm = nodes[TLMM]["phandle"]
    require(t["compatible"] == b"novatek,nt36675-spi\0" and cells(t["reg"]) == (0,), "touch identity")
    require(0 < cells(t["spi-max-frequency"])[0] <= MAX_HZ, "SPI clock")
    require(t["irq-gpios"] == tlmm + u32(IRQ, 0), "IRQ TLMM 81 active high")
    require(t["reset-gpios"] == tlmm + u32(RESET, 1), "reset TLMM 105 active low")
    require(t["panel"] == nodes[phase6d.PANEL]["phandle"], "panel follower")
    require(t["firmware-name"] == FIRMWARE, "approved firmware name")
    require(cells(t["novatek,spi-rd-fast-addr"]) == (0x3f310,), "fast read window")
    require(cells(t["touchscreen-size-x"]) == (1080,) and cells(t["touchscreen-size-y"]) == (2460,),
            "touch size equals the panel mode")
    for key in t:
        require(not key.endswith("-supply"), "touch rail " + key)
        require(not key.startswith(("novatek,pen", "touchscreen-inverted", "touchscreen-swapped")),
                "orientation or pen " + key)
        require(key not in ("interrupts", "interrupts-extended", "spi-cpha", "spi-cpol",
                            "spi-cs-high", "wakeup-source"), "unexpected " + key)
    for path, props in nodes.items():
        require(path == TOUCH or "firmware-name" not in props, "firmware on " + path)

    # Each touch line has exactly one owner.
    owners = pin_owners(nodes)
    for pin in SPI_PINS:
        require(owners.get(pin) == {SPI13}, "SPI pin %d owners" % pin)
    require(owners.get(IRQ) == {TOUCH} and owners.get(RESET) == {TOUCH}, "touch line owners")


def check(base, cand):
    """6D invariants on the base, the delta, then the touch invariants."""
    phase6d.check_candidate(base)
    check_delta(base, cand)
    check_touch(cand)


MUTATIONS = [
    ("12 MHz", TOUCH, "spi-max-frequency", u32(12000000)),
    ("CS1", TOUCH, "reg", u32(1)),
    ("IRQ 80", TOUCH, "irq-gpios", None),
    ("IRQ active low", TOUCH, "irq-gpios", None),
    ("reset 104", TOUCH, "reset-gpios", None),
    ("reset active high", TOUCH, "reset-gpios", None),
    ("reset on reserved 48", TOUCH, "reset-gpios", None),
    ("no panel", TOUCH, "panel", None),
    ("other firmware", TOUCH, "firmware-name", b"novatek/mp-novatek_ts-NT36675.bin\0"),
    ("touch rail", TOUCH, "vdd-supply", None),
    ("pen", TOUCH, "novatek,pen-support", b""),
    ("swapped axes", TOUCH, "touchscreen-swapped-x-y", b""),
    ("1079 wide", TOUCH, "touchscreen-size-x", u32(1079)),
    ("I2C13 enabled", QUP1 + "/i2c@a94000", "status", OKAY),
    ("UART13 enabled", QUP1 + "/serial@a94000", "status", OKAY),
    ("SPI14 enabled", QUP1 + "/spi@a98000", "status", OKAY),
    ("GPI off", GPI1, "status", OFF),
    ("no sleep state", SPI13, "pinctrl-1", None),
    ("CS sleep pull-down", SLEEP[1], "bias-pull-down", b""),
    ("wrong DMA channel", SPI13, "dmas", None),
    ("UFS enabled", SOC + "ufshc@1d84000", "status", OKAY),
    ("L10C third consumer", TOUCH, "vcc-supply", None),
    ("panel firmware", phase6d.PANEL, "firmware-name", b"x\0"),
]


def mutate(nodes, name, path, key, value):
    changed = copy.deepcopy(nodes)
    tlmm = changed[TLMM]["phandle"]
    special = {
        "IRQ 80": tlmm + u32(80, 0), "IRQ active low": tlmm + u32(IRQ, 1),
        "reset 104": tlmm + u32(104, 1), "reset active high": tlmm + u32(RESET, 0),
        "reset on reserved 48": tlmm + u32(48, 1),
    }
    if name in special:
        value = special[name]
    elif name == "touch rail":
        value = changed[phase6d.L12C]["phandle"]
    elif name == "L10C third consumer":
        value = changed[phase6d.L10C]["phandle"]
    elif name == "wrong DMA channel":
        gpi = changed[GPI1]["phandle"]
        value = gpi + u32(0, 6, 1) + gpi + u32(1, 6, 1)
    if value is None:
        del changed[path][key]
    else:
        changed[path][key] = value
    return changed


def check_mutations(base, cand):
    rejected = 0
    for name, path, key, value in MUTATIONS:
        try:
            check(base, mutate(cand, name, path, key, value))
        except (ValueError, KeyError, StopIteration):
            rejected += 1
            continue
        sys.exit("accepted unsafe candidate change: " + name)
    return rejected


def clock(perpetua):
    """GENI SE clock and divider for 9.6 MHz, from the pinned tables and code."""
    gcc = phase6c.source(perpetua, phase6c.PERPETUA, "drivers/clk/qcom/gcc-sc7280.c")
    spi = phase6c.source(perpetua, phase6c.PERPETUA, "drivers/spi/spi-geni-qcom.c")
    geni = phase6c.source(perpetua, phase6c.PERPETUA, "drivers/soc/qcom/qcom-geni-se.c")
    # Wrapper 1 SE5 runs from the wrap0_s2 table (gcc_qupv3_wrap1_s5_clk_src).
    src = gcc[gcc.index("static struct clk_rcg2 gcc_qupv3_wrap1_s5_clk_src"):]
    table = re.search(r"\.freq_tbl = (\w+),", src[:src.index("};")]).group(1)
    body = gcc[gcc.index("static const struct freq_tbl %s[]" % table):]
    rates = [int(r) for r in re.findall(r"F\((\d+),", body[:body.index("};")])]
    # The algorithm as pinned: first exact, else smallest shortfall.
    require("divider = DIV_ROUND_UP(tbl[i], req_freq);" in geni and
            "new_delta = req_freq - tbl[i] / divider;" in geni, "geni_se_clk_freq_match changed")
    require("*clk_div = DIV_ROUND_UP(sclk_freq, mas->oversampling * speed_hz);" in spi,
            "get_spi_clk_cfg changed")
    out = []
    for oversampling in (1, 2):
        req = MAX_HZ * oversampling
        best = None
        for rate in rates:
            delta = req - rate // -(-rate // req)
            if best is None or delta < best[1]:
                best = (rate, delta)
            if delta == 0:
                break
        rate = best[0]
        div = -(-rate // (oversampling * MAX_HZ))
        out.append((oversampling, rate, div, rate // (oversampling * div)))
    return table, rates, out


# 6D PHY timing bytes at 904,158,016 bit/s (tests/phase6d-phy.c verifies both):
# S timing@0 qcom,mdss-dsi-panel-phy-timings and P msm_dsi_dphy_timing_calc_v4.
PHY_FIELDS = ("clk_zero", "clk_prepare", "clk_trail", "hs_exit", "hs_zero", "hs_prepare",
              "hs_trail", "hs_rqst", "clk_pre", "clk_post")
PHY_STOCK = dict(zip(PHY_FIELDS, (0x1e, 0x08, 0x07, 0x18, 0x16, 0x08, 0x08, 0x08, 0x1a, 0x0c)))
PHY_CALC = dict(zip(PHY_FIELDS, (0x1e, 0x08, 0x09, 0x24, 0x22, 0x08, 0x08, 0x05, 0x1c, 0x18)))
BIT_RATE = 904158016


def phy_margins(t):
    """MIPI D-PHY v1.2 minima in ns, in the register units the v4 formulas use.

    A field whose formula subtracts one (clk_zero, hs_zero, hs_trail, hs_exit,
    and hs_rqst through its - 8 UI) lasts one byte clock longer than its value.
    """
    ui = 1e9 / BIT_RATE
    byte = 8 * ui
    ns = {k: (t[k] + 1) * byte for k in ("clk_zero", "hs_zero", "hs_trail", "hs_exit", "hs_rqst")}
    ns.update({k: t[k] * byte for k in ("clk_prepare", "clk_trail", "hs_prepare")})
    rules = [
        ("T_CLK-PREPARE >= 38", ns["clk_prepare"], 38),
        ("T_CLK-PREPARE <= 95", 95, ns["clk_prepare"]),
        ("T_CLK-PREPARE + T_CLK-ZERO >= 300", ns["clk_prepare"] + ns["clk_zero"], 300),
        ("T_CLK-TRAIL >= 60", ns["clk_trail"], 60),
        ("T_HS-PREPARE >= 40 + 4 UI", ns["hs_prepare"], 40 + 4 * ui),
        ("T_HS-PREPARE <= 85 + 6 UI", 85 + 6 * ui, ns["hs_prepare"]),
        ("T_HS-PREPARE + T_HS-ZERO >= 145 + 10 UI", ns["hs_prepare"] + ns["hs_zero"], 145 + 10 * ui),
        ("T_HS-TRAIL >= 60 + 4 UI", ns["hs_trail"], 60 + 4 * ui),
        ("T_HS-EXIT >= 100", ns["hs_exit"], 100),
        ("T_LPX >= 50", ns["hs_rqst"], 50),
        ("T_CLK-POST >= 60 + 52 UI", (t["clk_post"] + 1) * 16 * ui, 60 + 52 * ui),
        ("T_CLK-PRE >= 8 UI", (t["clk_pre"] + 1) * 16 * ui, 8 * ui),
    ]
    return [(name, have - need) for name, have, need in rules]


def phy(perpetua):
    """Which timing set a link uses, and how far each is from the minima."""
    nm7 = phase6c.source(perpetua, phase6c.PERPETUA, "drivers/gpu/drm/msm/dsi/phy/dsi_phy_7nm.c")
    # The saved boot timing is set once, at takeover, and never cleared: any
    # later enable within 1/256 of that bit rate loads it again.
    require(nm7.count("boot_bitclk_rate =") == 1 and
            "pll->boot_bitclk_rate = clk_req->bitclk_rate;" in function(
                nm7, "static void dsi_7nm_phy_save_boot_timing("), "boot timing saved once")
    load = function(nm7, "static void dsi_7nm_phy_load_boot_timing(")
    require("abs_diff(clk_req->bitclk_rate, pll->boot_bitclk_rate) >\n\t    pll->boot_bitclk_rate / 256"
            in load and "timing->hs_rqst = t[8];" in load, "boot timing reload rule")
    enable = function(nm7, "static int dsi_7nm_phy_enable(")
    require(enable.index("dsi_7nm_phy_load_boot_timing(phy, clk_req);") <
            enable.index("dsi_7nm_phy_save_boot_timing(phy, clk_req);"), "load before save")
    return {"stock": phy_margins(PHY_STOCK), "computed": phy_margins(PHY_CALC)}


def function(data, signature):
    start = data.index(signature)
    return data[start:data.index("\n}", start) + 2] + "\n"


def extract(patched, lineage, original):
    """Verbatim functions for the host tests, wrapped so the names stay apart.

    patched:  the 6E driver directory (the patch applied to the pinned tree)
    lineage:  the pinned Lineage kernel repository (git objects only)
    original: the pinned, unpatched Perpetua driver directory
    """
    drv = Path(patched)
    cand, fw = (drv / "nt36xxx.c").read_text(), (drv / "nt36xxx_fw_update.c").read_text()
    orig_fw = (Path(original) / "nt36xxx_fw_update.c").read_text()
    lin = phase6c.source(lineage, phase6c.LINEAGE,
                         "drivers/input/touchscreen/nova_0flash_mmi/nt36xxx.c")
    out = ["/* Generated by scripts/host/phase6e.py extract: do not edit. */\n"]

    # Candidate recovery checks and the reset-state poll, as built.
    out.append("static uint8_t recovery_cnt;\n")
    for sig in ("static uint8_t nvt_fw_recovery(", "static uint8_t nvt_wdt_fw_recovery(",
                "int32_t nvt_check_fw_reset_state("):
        out.append(function(cand, sig))
    # Firmware header parser, patched and original, with their helpers.
    for name, text in (("cand", fw), ("orig", orig_fw)):
        out.append("#define nvt_bin_header_parser %s_bin_header_parser\n" % name)
        out.append("#define CheckSum %s_CheckSum\n#define Crc32 %s_Crc32\n"
                   "#define byte_to_word %s_byte_to_word\n" % (name, name, name))
        for sig in ("static uint32_t CheckSum(", "static uint32_t Crc32(",
                    "static uint32_t byte_to_word(", "static int32_t nvt_bin_header_parser("):
            out.append(function(text, sig))
        out.append("#undef nvt_bin_header_parser\n#undef CheckSum\n#undef Crc32\n#undef byte_to_word\n")

    # Lineage: frame checksum, recovery patterns and the berlna (12-bit) decode.
    out.append("#define recovery_cnt lineage_recovery_cnt\n#define nvt_fw_recovery lineage_fw_recovery\n"
               "#define nvt_wdt_fw_recovery lineage_wdt_fw_recovery\n"
               "static uint8_t lineage_recovery_cnt;\n")
    for sig in ("static int32_t nvt_ts_point_data_checksum(", "static uint8_t nvt_fw_recovery(",
                "static uint8_t nvt_wdt_fw_recovery("):
        out.append(function(lin, sig))
    out.append("#undef recovery_cnt\n#undef nvt_fw_recovery\n#undef nvt_wdt_fw_recovery\n")
    work = function(lin, "static irqreturn_t nvt_ts_work_func(")
    # The #else (12-bit) branch of each CONFIG_INPUT_HIGH_RESOLUTION_N test:
    # the coordinate block, then the finger pressure (not the palm one).
    branches = re.findall(r"#ifdef CONFIG_INPUT_HIGH_RESOLUTION_N\n.*?\n#else\n(.*?)#endif",
                          work, re.S)
    blocks = [b for b in branches if "point_data[position + 1] << 4" in b or "i + 63" in b]
    require(len(branches) == 3 and len(blocks) == 2 and "<< 4" in blocks[0] and
            "i + 63" in blocks[1], "Lineage packed layout")
    out.append("""
/* Lineage berlna build: CONFIG_INPUT_HIGH_RESOLUTION_N unset, PALM_GESTURE unset. */
static int lineage_contact(const uint8_t *point_data, uint32_t i, uint32_t abs_x_max,
                           uint32_t abs_y_max, uint32_t *x, uint32_t *y,
                           uint32_t *major, uint32_t *p)
{
	const struct { uint32_t abs_x_max, abs_y_max; } lim = { abs_x_max, abs_y_max }, *ts = &lim;
	uint32_t position = 1 + 6 * i, input_x, input_y, input_major, input_p;
	for (int once = 0; once < 1; once++) {
		{
%s		}
		{
%s		}
		*x = input_x; *y = input_y; *major = input_major; *p = input_p == 0 ? 1 : input_p;
		return 1;
	}
	return 0;
}
""" % (blocks[0], blocks[1]))
    return "".join(out)


def main(argv):
    if argv[:1] == ["phy"]:
        sets = phy(argv[1])
        for name, margins in sets.items():
            low = min(margins, key=lambda m: m[1])
            require(low[1] >= 0, "%s timing below %s" % (name, low[0]))
            print("PASS %s PHY timing meets all %d D-PHY minima; least margin %s by %.1f ns"
                  % (name, len(margins), low[0], low[1]))
        lpx = dict(sets["computed"])["T_LPX >= 50"], dict(sets["stock"])["T_LPX >= 50"]
        print("NOTE T_LPX margin: computed %.1f ns, stock %.1f ns; after a takeover every "
              "enable within 1/256 of the boot bit rate reloads the stock bytes" % lpx)
        return
    if argv[:1] == ["extract"]:
        sys.stdout.write(extract(*argv[1:4]))
        return
    if argv[:1] == ["clock"]:
        table, rates, out = clock(argv[1])
        for oversampling, rate, div, hz in out:
            require(hz == MAX_HZ, "9.6 MHz not exact")
            print("PASS %s: oversampling %d, SE clock %d Hz, divider %d, SCLK %d Hz"
                  % (table, oversampling, rate, div, hz))
        return
    base, cand = (gate.flatten(gate.Fdt(gate.read_regular_file(Path(p))).root) for p in argv)
    check(base, cand)
    rejected = check_mutations(base, cand)
    print("PASS touch delta, SPI13/GPI/pin ownership and %d rejected mutations" % rejected)


if __name__ == "__main__":
    main(sys.argv[1:])
