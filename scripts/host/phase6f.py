#!/usr/bin/env python3
"""Phase 6F host checks: Adreno 642L candidate. HOST ONLY: never touches a
device, a payload, firmware or the 5H snapshot.

  sources CATALOG A6XX_GPU ADRENO_GPU KODIAK
        pinned Perpetua facts the candidate relies on (blobs from git show)
  stock STOCK_DTB
        the private effective stock DT agrees with the facts below
  speedbins KODIAK_DTB
        per-fuse OPP ceiling in Perpetua against stock (findings F1, F2)
  dt BASE_DTB CANDIDATE_DTB
        the candidate is the 5H board plus exactly the GPU delta, keeps the
        ownership invariants, and every unsafe mutation is rejected
  cmdline FILE
        the required command-line tokens (separate_gpu_kms and 5H's)
  efuse QFPROM_C NVMEM_CORE_C TSENS_C TSENS_V2_C THERMAL_KCONFIG CANDIDATE_DTB PROPOSAL_DTB
        F6: why TSENS is blocked, and the two reviewed-proposal options
"""
import copy
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase6a as gate
from phase6a import cells, require

SOC = gate.SOC
GPU = SOC + "gpu@3d00000"
OPP = GPU + "/opp-table"
ZAP = GPU + "/zap-shader"
GMU = SOC + "gmu@3d6a000"
GPUCC = SOC + "clock-controller@3d90000"
GSMMU = SOC + "iommu@3da0000"
EFUSE = SOC + "efuse@784000"
MDSS = SOC + "display-subsystem@ae00000"
ZAPMEM = "/reserved-memory/zap@8b71a000"
OKAY, OFF = b"okay\0", b"disabled\0"
CHIP_ID = 0x06030500
ZAP_NAME = b"qcom/sm7325/motorola/berlna/a660_zap.mdt\0"

# RPMh corners (dt-bindings/power/qcom-rpmpd.h).
LOW_SVS, SVS, SVS_L1, SVS_L2, NOM, NOM_L1 = 64, 128, 192, 224, 256, 320
MHZ = 1000000
# Stock KGSL gpu-pwrlevel-bins: speed-bin fuse -> {MHz: RPMh level}.
# Verified against the private effective DT by "stock".
_ALL = {812: NOM_L1, 700: NOM, 608: SVS_L2, 550: SVS_L1, 450: SVS, 315: LOW_SVS}
STOCK_BINS = {
    0x00: _ALL,
    0xAC: _ALL,
    0x94: {f: v for f, v in _ALL.items() if f <= 700},
    0x81: {f: v for f, v in _ALL.items() if f <= 608},
    0x75: {f: v for f, v in _ALL.items() if f <= 550},
    0x60: {f: v for f, v in _ALL.items() if f <= 450},
}
STOCK_LEVEL = _ALL
CEILING = min(max(b) for b in STOCK_BINS.values())  # 450 MHz
# Stock gpuss-0/1-step passive trip (S: 0x17318 millidegrees).
STOCK_GPU_PASSIVE_MC = 95000
# Perpetua a6xx_catalog.c, chip 0x06030500: fuse -> supported-hw bit.
P_SPEEDBINS = {0: 0, 117: 0, 129: 4, 172: 2, 190: 1}
DELETED_OPPS = {OPP + "/opp-" + n for n in (
    "550000000-0", "550000000-1", "608000000", "700000000", "812000000",
    "840000000", "900000000")}
KEPT_OPPS = {OPP + "/opp-315000000", OPP + "/opp-450000000"}


def u32(*values):
    return b"".join(struct.pack(">I", v) for v in values)


def u64(value):
    return struct.pack(">Q", value)


def load(path):
    return gate.flatten(gate.Fdt(gate.read_regular_file(Path(path))).root)


# ---- pinned sources -----------------------------------------------------

def check_sources(catalog, a6xx, adreno, kodiak):
    cat, a6, ad, ko = (Path(p).read_text() for p in (catalog, a6xx, adreno, kodiak))
    m = re.search(r"ADRENO_CHIP_IDS\(0x06030500\),(.*?)\n\t\}, \{", cat, re.S)
    require(m, "catalog entry 0x06030500")
    e = m[1]
    for want in ('[ADRENO_FW_SQE] = "a660_sqe.fw"', '[ADRENO_FW_GMU] = "a660_gmu.bin"',
                 ".gmem = SZ_512K", '.zapfw = "a660_zap.mbn"', ".family = ADRENO_6XX_GEN4"):
        require(want in e, "catalog: " + want)
    bins = {int(f): int(b) for f, b in re.findall(r"\{\s*(\d+),\s*(\d+)\s*\}",
                                                  e.split("ADRENO_SPEEDBINS", 1)[1])}
    require(bins == P_SPEEDBINS, "catalog speed bins %s" % bins)
    require("ADRENO_QUIRK_SOFTFUSE" not in e, "no soft fuse on A642L")
    require(re.search(r"#define GPU_PAS_ID 13\b", a6), "GPU PAS id 13")
    # F1: an unknown fuse falls back to supported-hw BIT(0).
    require(re.search(r"supp_hw == UINT_MAX\).*?supp_hw = BIT\(0\);", a6, re.S), "BIT(0) fallback")
    # F2: no speed-bin cell (-ENOENT) leaves supported-hw unset.
    require(re.search(r"if \(ret == -ENOENT\) \{\s*return 0;", a6), "-ENOENT: no mask")
    # F3: an absent or disabled zap-shader node selects the SECVID write.
    require('of_get_available_child_by_name(dev->of_node, "zap-shader")' in ad, "zap lookup")
    require(re.search(r"ret == -ENODEV\).*?REG_A6XX_RBBM_SECVID_TRUST_CNTL, 0x0\)", a6, re.S),
            "SECVID fallback")
    require(re.search(r"gpu_zap_mem: zap@8b71a000 \{\s*reg = <0 0x8b71a000 0 0x2000>;\s*no-map;",
                      ko), "kodiak ZAP carve-out")
    require(re.search(r"gpu_speed_bin: gpu-speed-bin@1e9 \{\s*reg = <0x1e9 0x2>;\s*bits = <5 8>;",
                      ko), "kodiak speed-bin cell")
    print("PASS pinned sources: 0x06030500 = a660 SQE/GMU/ZAP, 512 KiB GMEM, PAS 13, "
          "speed bins %s; F1/F2/F3 code paths present" % sorted(P_SPEEDBINS.items()))


# ---- stock cross-check ----------------------------------------------------

def check_stock(nodes):
    def one(suffix):
        hits = [p for p in nodes if p.endswith(suffix)]
        require(len(hits) == 1, suffix)
        return hits[0]

    kgsl = one("/qcom,kgsl-3d0@3d00000")
    k = nodes[kgsl]
    require(cells(k["qcom,chipid"]) == (CHIP_ID,), "stock chip id")
    require(cells(k["interrupts"]) == (0, 300, 4), "stock GPU IRQ")
    gmu = nodes[one("/qcom,gmu@3d69000")]
    require(cells(gmu["reg"]) == (0x3d6a000, 0x34000, 0xb290000, 0x10000), "stock GMU regs")
    require(cells(gmu["interrupts"]) == (0, 304, 4, 0, 305, 4), "stock GMU IRQs")
    require(cells(gmu["iommus"])[1:] == (5, 0x400), "stock GMU stream")
    pil = nodes[one("/qcom,kgsl-hyp")]
    require(cells(pil["qcom,pas-id"]) == (13,) and pil["qcom,firmware-name"] == b"a660_zap\0",
            "stock ZAP PAS and name")
    mem = [p for p in nodes if p.startswith("/reserved-memory/")
           and "phandle" in nodes[p] and nodes[p]["phandle"] == pil["memory-region"]]
    require(len(mem) == 1, "stock ZAP region")
    require(cells(nodes[mem[0]]["reg"]) == (0, 0x8b71a000, 0, 0x2000) and
            "no-map" in nodes[mem[0]], "stock ZAP carve-out")
    fuse = nodes[one("/gpu_speed_bin@1e9")]
    require(cells(fuse["reg"]) == (0x1e9, 2) and cells(fuse["bits"]) == (5, 8), "stock fuse cell")
    seen = {}
    for p in nodes:
        m = re.search(r"/qcom,gpu-pwrlevel-bins/qcom,gpu-pwrlevels-\d+$", p)
        if not m or not p.startswith(kgsl):
            continue
        b, = cells(nodes[p]["qcom,speed-bin"])
        levels = {}
        for c in nodes:
            if c.startswith(p + "/qcom,gpu-pwrlevel@"):
                f, = cells(nodes[c]["qcom,gpu-freq"])
                levels[f // MHZ] = cells(nodes[c]["qcom,level"])[0]
        seen[b] = levels
    require(seen == STOCK_BINS, "stock power-level bins %s" % seen)
    print("PASS stock: chip 0x06030500, IRQs, GMU, PAS 13 a660_zap at 0x8b71a000+0x2000, "
          "fuse 0x1e9 bits 5..12, %d power-level bins match" % len(seen))


# ---- speed-bin analysis -------------------------------------------------------

def opps(nodes, table=OPP):
    out = []
    for p, props in nodes.items():
        if p.startswith(table + "/opp-"):
            hz = int.from_bytes(props["opp-hz"], "big")
            hw = cells(props["opp-supported-hw"])[0] if "opp-supported-hw" in props else None
            out.append((hz // MHZ, cells(props["opp-level"])[0], hw))
    return sorted(out)


def effective(table, supp_hw):
    """OPPs the OPP core keeps for a supported-hw mask (None: no mask set)."""
    return [(f, lv) for f, lv, hw in table if supp_hw is None or hw is None or hw & supp_hw]


def check_speedbins(kodiak_nodes):
    table = opps(kodiak_nodes)
    over, under = [], []
    for fuse, stock in sorted(STOCK_BINS.items()):
        bit = P_SPEEDBINS.get(fuse)
        got = effective(table, 1 << (0 if bit is None else bit))
        top = max(f for f, _ in got)
        for f, lv in got:
            require(f not in STOCK_LEVEL or STOCK_LEVEL[f] == lv, "level of %d MHz" % f)
        if top > max(stock):
            over.append((fuse, top, max(stock)))
        elif top < max(stock):
            under.append((fuse, top, max(stock)))
    # F1: only fuse 0x60 is driven above its stock ceiling (BIT(0) fallback).
    require(over == [(0x60, 550, 450)], "F1 over-ceiling set %s" % over)
    require(under == [(0x00, 550, 812), (0x94, 550, 700)], "under-ceiling set %s" % under)
    # F2: without any speed-bin cell every OPP is enabled.
    nomask = max(f for f, _ in effective(table, None))
    require(nomask == 900 and nomask > max(max(b) for b in STOCK_BINS.values()), "F2")
    print("PASS speed bins: F1 fuse 0x60 runs to 550 MHz in Perpetua (stock 450); "
          "F2 no speed bin enables %d MHz (stock max 812); fuses 0x00/0x94 capped low" % nomask)


# ---- candidate DT ------------------------------------------------------------

def phandle_map(base, cand):
    return {base[p]["phandle"]: cand[p]["phandle"] for p in base
            if "phandle" in base[p] and p in cand and "phandle" in cand[p]}


def same_modulo_phandles(a, b, mapping):
    if a == b:
        return True
    if len(a) != len(b) or len(a) % 4:
        return False
    return all(a[i:i + 4] == b[i:i + 4] or mapping.get(a[i:i + 4]) == b[i:i + 4]
               for i in range(0, len(a), 4))


def check_delta(base, cand):
    """The candidate is the 5H board plus exactly the reviewed GPU delta."""
    require(not set(cand) - set(base), "node added")
    require(set(base) - set(cand) == DELETED_OPPS, "removed nodes")
    mapping = phandle_map(base, cand)
    # dtc drops the speed-bin cell's phandle once nothing references it.
    allowed_removed = {(GPU, "nvmem-cells"), (GPU, "nvmem-cell-names"),
                       (EFUSE + "/gpu-speed-bin@1e9", "phandle")} | {
        (p, "opp-supported-hw") for p in KEPT_OPPS}
    for path in cand:
        b, c = base[path], cand[path]
        for key in sorted(set(b) | set(c)):
            if (path, key) == (GPU, "status"):
                require(b[key] == OFF and c[key] == OKAY, "GPU status")
            elif key not in c:
                require((path, key) in allowed_removed, "removed %s:%s" % (path, key))
            elif key not in b:
                require((path, key) == (ZAP, "firmware-name"), "added %s:%s" % (path, key))
            elif key != "phandle":
                require(same_modulo_phandles(b[key], c[key], mapping),
                        "changed %s:%s" % (path, key))


def reserved(nodes):
    out = []
    for p, props in nodes.items():
        if p.startswith("/reserved-memory/") and p.count("/") == 2 and "reg" in props:
            v = cells(props["reg"])
            out.append((p, (v[0] << 32) | v[1], (v[2] << 32) | v[3]))
    return out


def check_candidate(nodes):
    """Ownership and safety invariants of a GPU candidate."""
    gate.check_gpio(nodes)
    require(gate.enabled(nodes, GPU), "GPU enabled")
    for p in (GMU, GPUCC, GSMMU):
        require(gate.enabled(nodes, p), p + " must not be disabled")
    for name in ("ufshc@1d84000", "phy@88e8000", "geniqup@ac0000/spi@a94000",
                 "display-subsystem@ae00000"):
        require(nodes[SOC + name].get("status") == OFF, name + " stays disabled")
    # QFPROM keeps its Phase 3 status, so the GPU must not name a fuse cell.
    require(nodes[EFUSE].get("status") == OFF, "eFuse stays disabled")
    require("nvmem-cells" not in nodes[GPU], "no speed-bin cell without eFuse")
    # Zap shader: present, available, berlna-named, on the stock carve-out.
    require(ZAP in nodes and gate.enabled(nodes, ZAP), "zap-shader present and available")
    z = nodes[ZAP]
    require(z.get("firmware-name") == ZAP_NAME, "berlna ZAP name")
    for path, props in nodes.items():
        if "firmware-name" in props:
            require(path == ZAP, "unapproved firmware-name on " + path)
    mem = [p for p in nodes if nodes[p].get("phandle") == z.get("memory-region")]
    require(mem == [ZAPMEM], "ZAP memory-region")
    require(cells(nodes[ZAPMEM]["reg"]) == (0, 0x8b71a000, 0, 0x2000) and
            "no-map" in nodes[ZAPMEM], "ZAP carve-out")
    regions = reserved(nodes)
    for p, start, size in regions:
        for q, s2, z2 in regions:
            if p < q:
                require(start + size <= s2 or s2 + z2 <= start, "overlap %s %s" % (p, q))
    # Translation: GPU streams 0/1, GMU stream 5, all on the Adreno SMMU.
    smmu = nodes[GSMMU]["phandle"]
    require(nodes[GPU].get("iommus") == smmu + u32(0, 0x400) + smmu + u32(1, 0x400), "GPU streams")
    require(nodes[GMU]["iommus"] == smmu + u32(5, 0x400), "GMU stream")
    require(nodes[GPU]["qcom,gmu"] == nodes[GMU]["phandle"], "GMU link")
    require(cells(nodes[GPU]["interrupts"]) == (0, 300, 4), "GPU IRQ")
    # Thermal: both GPU zones read an enabled TSENS, trip passive at the stock
    # 95 C (gpuss-N-step), critical at 110 C, and cool the GPU itself.
    gpu = nodes[GPU]["phandle"]
    for z in ("gpuss0-thermal", "gpuss1-thermal"):
        base = "/thermal-zones/" + z
        sensor = nodes[base]["thermal-sensors"][:4]
        src = [p for p in nodes if nodes[p].get("phandle") == sensor]
        require(len(src) == 1 and gate.enabled(nodes, src[0]) and "thermal-sensor@" in src[0], z + " sensor")
        trips = {nodes[p]["type"]: cells(nodes[p]["temperature"])[0]
                 for p in nodes if p.startswith(base + "/trips/")}
        require(trips.get(b"passive\0", 10**9) <= STOCK_GPU_PASSIVE_MC, z + " passive trip")
        require(trips.get(b"critical\0", 10**9) <= 110000, z + " critical trip")
        require(any(nodes[p].get("cooling-device", b"")[:4] == gpu
                    for p in nodes if p.startswith(base + "/cooling-maps/")), z + " cools the GPU")
    # OPPs: none above what every stock bin supports, each at its stock level.
    table = opps(nodes)
    require(table and all(hw is None for _, _, hw in table), "no supported-hw masks")
    for f, lv, _ in table:
        require(f <= CEILING, "OPP %d MHz above the %d MHz ceiling" % (f, CEILING))
        require(STOCK_LEVEL.get(f) == lv, "OPP %d MHz at level %d" % (f, lv))


def mutate(nodes, name):
    m = copy.deepcopy(nodes)
    if name == "zap-shader deleted":
        del m[ZAP]
    elif name == "zap-shader disabled":
        m[ZAP]["status"] = OFF
    elif name == "dubai ZAP":
        m[ZAP]["firmware-name"] = b"qcom/sm7325/motorola/dubai/a660_zap.mbn\0"
    elif name == "squashed ZAP name":
        m[ZAP]["firmware-name"] = b"qcom/sm7325/motorola/berlna/a660_zap.mbn\0"
    elif name == "a615 ZAP":
        m[ZAP]["firmware-name"] = b"qcom/sm7325/motorola/berlna/a615_zap.mdt\0"
    elif name == "legacy ZAP lookup":
        del m[ZAP]["firmware-name"]
    elif name == "ZAP region dropped":
        del m[ZAP]["memory-region"]
    elif name == "ZAP region shifted":
        m[ZAPMEM]["reg"] = u32(0, 0x8b71b000, 0, 0x2000)
    elif name == "ZAP region mappable":
        del m[ZAPMEM]["no-map"]
    elif name == "IPA GSI over ZAP":
        m["/reserved-memory/ipa-gsi@8b710000"]["reg"] = u32(0, 0x8b710000, 0, 0xb000)
    elif name == "speed-bin cell":
        m[EFUSE + "/gpu-speed-bin@1e9"]["phandle"] = u32(0xfffe)
        m[GPU]["nvmem-cells"] = u32(0xfffe)
    elif name == "eFuse enabled":
        m[EFUSE]["status"] = OKAY
    elif name == "550 MHz":
        m[OPP + "/opp-550000000"] = {"opp-hz": u64(550 * MHZ), "opp-level": u32(SVS_L1)}
    elif name == "900 MHz":
        m[OPP + "/opp-900000000"] = {"opp-hz": u64(900 * MHZ), "opp-level": u32(448)}
    elif name == "450 MHz undervolt":
        m[OPP + "/opp-450000000"]["opp-level"] = u32(LOW_SVS)
    elif name == "mask kept":
        m[OPP + "/opp-450000000"]["opp-supported-hw"] = u32(0x17)
    elif name == "GMU disabled":
        m[GMU]["status"] = OFF
    elif name == "GPUCC disabled":
        m[GPUCC]["status"] = OFF
    elif name == "Adreno SMMU disabled":
        m[GSMMU]["status"] = OFF
    elif name == "GPU bypasses SMMU":
        del m[GPU]["iommus"]
    elif name == "GPU on apps SMMU":
        m[GPU]["iommus"] = m[SOC + "iommu@15000000"]["phandle"] + u32(0, 0x400)
    elif name == "MDSS enabled":
        m[MDSS]["status"] = OKAY
    elif name == "UFS enabled":
        m[SOC + "ufshc@1d84000"]["status"] = OKAY
    elif name == "GPU passive trip raised":
        trip = [q for q in m if q.startswith("/thermal-zones/gpuss0-thermal/trips/")
                and m[q]["type"] == b"passive\0"][0]
        m[trip]["temperature"] = u32(115000)
    elif name == "GPU cooling map dropped":
        for q in [q for q in m if q.startswith("/thermal-zones/gpuss1-thermal/cooling-maps/")]:
            del m[q]
    elif name == "TSENS disabled":
        handle = m["/thermal-zones/gpuss0-thermal"]["thermal-sensors"][:4]
        m[[q for q in m if m[q].get("phandle") == handle][0]]["status"] = OFF
    elif name == "GPU disabled":
        m[GPU]["status"] = OFF
    else:
        raise AssertionError(name)
    return m


MUTATIONS = ("zap-shader deleted", "zap-shader disabled", "dubai ZAP", "a615 ZAP", "squashed ZAP name",
             "legacy ZAP lookup", "ZAP region dropped", "ZAP region shifted",
             "ZAP region mappable", "IPA GSI over ZAP", "speed-bin cell", "eFuse enabled",
             "550 MHz", "900 MHz", "450 MHz undervolt", "mask kept", "GMU disabled",
             "GPUCC disabled", "Adreno SMMU disabled", "GPU bypasses SMMU",
             "GPU on apps SMMU", "MDSS enabled", "UFS enabled", "GPU disabled",
             "GPU passive trip raised", "GPU cooling map dropped", "TSENS disabled")


def check_mutations(nodes):
    for name in MUTATIONS:
        try:
            check_candidate(mutate(nodes, name))
        except (ValueError, KeyError):
            continue
        sys.exit("accepted unsafe candidate change: " + name)
    return len(MUTATIONS)


def check_dt(base_path, cand_path):
    base, cand = load(base_path), load(cand_path)
    require(base[GPU]["status"] == OFF, "5H keeps the GPU disabled")
    check_delta(base, cand)
    check_candidate(cand)
    n = check_mutations(cand)
    table = ", ".join("%d MHz@%d" % (f, lv) for f, lv, _ in opps(cand))
    print("PASS candidate: 5H board plus the GPU delta only; OPPs %s; "
          "%d unsafe mutations rejected" % (table, n))


def check_cmdline(path):
    tokens = [t for line in Path(path).read_text().splitlines()
              if not line.startswith("#") for t in line.split()]
    require(set(tokens) == {"msm.separate_gpu_kms=1", "clk_ignore_unused", "pd_ignore_unused"},
            "cmdline tokens %s" % tokens)
    print("PASS command-line requirement: msm.separate_gpu_kms=1 with 5H's clock/PD policy")


def check_efuse(qfprom, core, tsens, tsens_v2, kconfig, cand_dtb, prop_dtb):
    q, c, t, v2, k = (Path(p).read_text() for p in (qfprom, core, tsens, tsens_v2, kconfig))
    # The blocker: TSENS depends on the eFuse driver in Kconfig.
    require(re.search(r"config QCOM_TSENS\n(?:\t.*\n)*?\tdepends on NVMEM_QCOM_QFPROM\n", k),
            "QCOM_TSENS depends on NVMEM_QCOM_QFPROM")
    # Option A: SC7280 (qcom,tsens-v2) uses ops with no calibrate hook.
    require(re.search(r'\.compatible = "qcom,tsens-v2",\s*\.data = &data_tsens_v2', t), "tsens-v2 data")
    ops = re.search(r"static const struct tsens_ops ops_generic_v2 = \{(.*?)\};", v2, re.S)[1]
    require("calibrate" not in ops, "ops_generic_v2 has no calibrate hook")
    require(re.search(r"struct tsens_plat_data data_tsens_v2 = \{\s*\.ops\s*= &ops_generic_v2,", v2),
            "data_tsens_v2 uses ops_generic_v2")
    # Option B: QFPROM writes need a second register region.
    probe = q[q.index("static int qfprom_probe("):]
    second = probe.index("platform_get_resource(pdev, IORESOURCE_MEM, 1);")
    require(probe.index("qfprom_reg_write") > second and "if (res) {" in probe[second:second + 80],
            "qfprom_reg_write only with resource 1")
    require('device_property_present(config->dev, "read-only")' in c, "nvmem honours read-only")
    cand, prop = load(cand_dtb), load(prop_dtb)
    require(cand[EFUSE].get("status") == OFF, "the candidate keeps the eFuse node disabled (option A)")
    # No other node may offer the QFPROM driver a device.
    for path, props in cand.items():
        if b"qfprom" in props.get("compatible", b""):
            require(not gate.enabled(cand, path), "an enabled QFPROM node: " + path)
    e = prop[EFUSE]
    require(gate.enabled(prop, EFUSE) and "read-only" in e and
            cells(e["reg"]) == (0, 0x784000, 0, 0xa20), "option B: one corrected-values region, read-only")
    print("PASS F6: TSENS is blocked only by Kconfig (depends on NVMEM_QCOM_QFPROM); SC7280 tsens-v2 "
          "reads no eFuse (option A: driver built, node disabled); QFPROM writes need a second "
          "region (option B: one region, read-only)")


def main(argv):
    cmd, args = argv[0] if argv else "", argv[1:]
    if cmd == "sources" and len(args) == 4:
        check_sources(*args)
    elif cmd == "stock" and len(args) == 1:
        check_stock(load(args[0]))
    elif cmd == "speedbins" and len(args) == 1:
        check_speedbins(load(args[0]))
    elif cmd == "dt" and len(args) == 2:
        check_dt(*args)
    elif cmd == "cmdline" and len(args) == 1:
        check_cmdline(args[0])
    elif cmd == "efuse" and len(args) == 7:
        check_efuse(*args)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
