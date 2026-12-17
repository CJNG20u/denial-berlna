#!/usr/bin/env python3
"""P8-G2 DTB delta check. HOST ONLY; reads two DTBs with dtc, writes nothing.

  phase8-gpu-dtb.py BASE.dtb GPU.dtb

BASE is the reviewed P8-G1/P8-T2 display-touch-thermal-glink DTB. GPU may
differ from it only by:
  - /soc@0/gpu@3d00000: status "okay"; nvmem-cells and nvmem-cell-names
    removed (the eFuse stays disabled, Phase 6F F2);
  - its OPP table: only opp-315000000 and opp-450000000 remain, both without
    opp-supported-hw (Phase 6F F1/F2: every stock bin supports both);
  - its zap-shader: firmware-name "qcom/sm7325/motorola/berlna/a660_zap.mdt"
    added; the node and its memory-region stay (Phase 6F F3);
  - status "disabled" on exactly the 25 TSENS zones other than gpuss0/gpuss1.
A cell that differs is accepted only when both values are phandles naming the
same node (dtc renumbers phandles when nodes are deleted). Every other node
and property must be identical. It also requires: eFuse and UFS disabled;
GMU, GPUCC, the Adreno SMMU and both TSENS blocks enabled; gpuss0/gpuss1
with their kodiak trips (passive 95 C mapped to the GPU, critical 110 C);
display, touch and the G1 thermal zones unchanged.
Runs its own mutation self-test on the parsed GPU DTB after the check.
"""
import copy
import re
import subprocess
import sys

SOC = "/soc@0"
GPU = SOC + "/gpu@3d00000"
OPP = GPU + "/opp-table"
ZAP = GPU + "/zap-shader"
ZAPFW = '"qcom/sm7325/motorola/berlna/a660_zap.mdt"'
KEEP_OPP = ("opp-315000000", "opp-450000000")
GONE_OPP = ("opp-550000000-0", "opp-550000000-1", "opp-608000000", "opp-700000000",
            "opp-812000000", "opp-840000000", "opp-900000000")
TZ = "/thermal-zones"
OFF_ZONES = tuple(f"cpu{i}-thermal" for i in range(12)) + (
    "aoss0-thermal", "aoss1-thermal", "cpuss0-thermal", "cpuss1-thermal", "nspss0-thermal",
    "nspss1-thermal", "video-thermal", "ddr-thermal", "mdmss0-thermal", "mdmss1-thermal",
    "mdmss2-thermal", "mdmss3-thermal", "camera0-thermal")
GPU_ZONES = ("gpuss0-thermal", "gpuss1-thermal")
ON = (SOC + "/gmu@3d6a000", SOC + "/clock-controller@3d90000", SOC + "/iommu@3da0000",
      SOC + "/thermal-sensor@c263000", SOC + "/thermal-sensor@c265000",
      SOC + "/display-subsystem@ae00000", SOC + "/geniqup@ac0000/spi@a94000")
OFF = (SOC + "/efuse@784000", SOC + "/ufshc@1d84000")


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


def status(nodes, n):
    return nodes.get(n, {}).get("status", '"okay"')


def check(base, bph, gpu, gph):
    errors = []
    expect = {k: dict(v) for k, v in base.items()}
    g = expect.get(GPU)
    if g is None or g.get("status") != '"disabled"' or "nvmem-cells" not in g:
        errors.append("base GPU is not the disabled G1 node with its speed-bin cell")
        g = g or {}
    g["status"] = '"okay"'
    g.pop("nvmem-cells", None)
    g.pop("nvmem-cell-names", None)
    # The speed-bin cell is no longer referenced, so dtc drops its phandle.
    cell = expect.get(SOC + "/efuse@784000/gpu-speed-bin@1e9")
    if cell is None or "phandle" not in cell:
        errors.append("base has no referenced gpu-speed-bin cell")
    else:
        cell.pop("phandle")
    for o in GONE_OPP:
        if f"{OPP}/{o}" not in expect:
            errors.append(f"base has no {OPP}/{o}")
        expect.pop(f"{OPP}/{o}", None)
    for o in KEEP_OPP:
        if "opp-supported-hw" not in expect.get(f"{OPP}/{o}", {}):
            errors.append(f"base {o} has no opp-supported-hw")
        expect.get(f"{OPP}/{o}", {}).pop("opp-supported-hw", None)
    z = expect.get(ZAP, {})
    if "firmware-name" in z or "memory-region" not in z:
        errors.append("base zap-shader is not the unnamed kodiak node")
    z["firmware-name"] = ZAPFW
    for name in OFF_ZONES:
        n = f"{TZ}/{name}"
        if n not in expect or "status" in expect[n]:
            errors.append(f"base zone {name} missing or already has a status")
        expect.setdefault(n, {})["status"] = '"disabled"'

    for node in sorted(set(expect) | set(gpu)):
        if node not in gpu or node not in expect:
            errors.append(f"node {'removed' if node not in gpu else 'added'}: {node}")
            continue
        b, c = expect[node], gpu[node]
        if set(b) != set(c):
            errors.append(f"{node}: properties {sorted(set(b) ^ set(c))}")
            continue
        for key in b:
            if b[key] != c[key]:
                same_value(node, key, b[key], c[key], bph, gph, errors)

    # Invariants stated directly, independent of the base.
    for n in ON:
        if n not in gpu or status(gpu, n) != '"okay"':
            errors.append(f"{n} is not enabled")
    for n in OFF:
        if status(gpu, n) != '"disabled"':
            errors.append(f"{n} is not disabled")
    if sorted(n.rsplit("/", 1)[1] for n in gpu if n.startswith(OPP + "/opp-")) != list(KEEP_OPP):
        errors.append("OPP table is not exactly 315 and 450 MHz")
    if any("opp-supported-hw" in gpu.get(f"{OPP}/{o}", {}) for o in KEEP_OPP):
        errors.append("an OPP keeps opp-supported-hw")
    if "nvmem-cells" in gpu.get(GPU, {}):
        errors.append("GPU reads the speed-bin fuse")
    if gpu.get(ZAP, {}).get("firmware-name") != ZAPFW or "memory-region" not in gpu.get(ZAP, {}) \
            or status(gpu, ZAP) != '"okay"':
        errors.append("zap-shader is not the berlna ZAP with its carve-out")
    zones = sorted(n.split("/")[2] for n in gpu if n.count("/") == 2 and n.startswith(TZ + "/"))
    tsens = {ph for ph, n in gph.items() if n.startswith(SOC + "/thermal-sensor@")}
    for name in zones:
        sens = gpu[f"{TZ}/{name}"].get("thermal-sensors", "")
        uses_tsens = any(num(t) in tsens for t in tokens(sens))
        on = status(gpu, f"{TZ}/{name}") == '"okay"'
        if uses_tsens and on and name not in GPU_ZONES:
            errors.append(f"TSENS zone {name} is enabled")
        if name in GPU_ZONES and not (uses_tsens and on):
            errors.append(f"{name} is not an enabled TSENS zone")
    for i, name in enumerate(GPU_ZONES):
        zone = f"{TZ}/{name}"
        trips = {n: p for n, p in gpu.items() if n.startswith(zone + "/trips/")}
        kinds = sorted((p.get("type"), p.get("temperature")) for p in trips.values())
        if kinds != [('"critical"', "<0x1adb0>"), ('"passive"', "<0x17318>")]:
            errors.append(f"{name} trips changed: {kinds}")
        passive = [n for n, p in trips.items() if p.get("type") == '"passive"']
        maps = [p for n, p in gpu.items() if n.startswith(zone + "/cooling-maps/")]
        ok = False
        for m in maps:
            t = [x for x in tokens(m.get("trip", "")) if x not in "<>"]
            cd = [x for x in tokens(m.get("cooling-device", "")) if x not in "<>"]
            ok |= (len(t) == 1 and passive and gph.get(num(t[0])) == passive[0]
                   and len(cd) == 3 and gph.get(num(cd[0])) == GPU)
        if not ok:
            errors.append(f"{name}: no passive map to the GPU")
    for name in ("xo-thermal", "quiet-thermal", "sdm-skin-thermal", "chg-skin-thermal", "pm7325-thermal"):
        if status(gpu, f"{TZ}/{name}") != '"okay"':
            errors.append(f"G1 zone {name} is not enabled")
    return errors


def selftest(base, bph, gpu, gph):
    """Each mutation of the passing GPU DTB must be rejected."""
    def m(fn):
        g = copy.deepcopy(gpu)
        fn(g)
        return g
    cases = {
        "CPU TSENS zone re-enabled": lambda g: g[f"{TZ}/cpu0-thermal"].pop("status"),
        "gpuss0 disabled": lambda g: g[f"{TZ}/gpuss0-thermal"].__setitem__("status", '"disabled"'),
        "gpuss1 passive trip raised": lambda g: [p.__setitem__("temperature", "<0x186a0>") for n, p in g.items()
                                                  if n.startswith(f"{TZ}/gpuss1-thermal/trips/")
                                                  and p.get("type") == '"passive"'],
        "gpuss0 cooling map dropped": lambda g: [g.pop(n) for n in list(g)
                                                  if n.startswith(f"{TZ}/gpuss0-thermal/cooling-maps/")],
        "550 MHz OPP kept": lambda g: g.__setitem__(f"{OPP}/opp-550000000-0", {"opp-hz": "<0x00 0x20c85580>"}),
        "450 MHz OPP masked": lambda g: g[f"{OPP}/opp-450000000"].__setitem__("opp-supported-hw", "<0x02>"),
        "speed-bin cell kept": lambda g: g[GPU].__setitem__("nvmem-cells", "<0x1>"),
        "eFuse enabled": lambda g: g[SOC + "/efuse@784000"].__setitem__("status", '"okay"'),
        "UFS enabled": lambda g: g[SOC + "/ufshc@1d84000"].__setitem__("status", '"okay"'),
        "zap firmware renamed": lambda g: g[ZAP].__setitem__("firmware-name", '"qcom/a660_zap.mbn"'),
        "zap disabled": lambda g: g[ZAP].__setitem__("status", '"disabled"'),
        "zap carve-out dropped": lambda g: g[ZAP].pop("memory-region"),
        "GPU disabled": lambda g: g[GPU].__setitem__("status", '"disabled"'),
        "GMU disabled": lambda g: g[SOC + "/gmu@3d6a000"].__setitem__("status", '"disabled"'),
        "Adreno SMMU disabled": lambda g: g[SOC + "/iommu@3da0000"].__setitem__("status", '"disabled"'),
        "TSENS block disabled": lambda g: g[SOC + "/thermal-sensor@c265000"].__setitem__("status", '"disabled"'),
        "chg-skin zone disabled": lambda g: g[f"{TZ}/chg-skin-thermal"].__setitem__("status", '"disabled"'),
        "display disabled": lambda g: g[SOC + "/display-subsystem@ae00000"].__setitem__("status", '"disabled"'),
        "touch SPI disabled": lambda g: g[SOC + "/geniqup@ac0000/spi@a94000"].__setitem__("status", '"disabled"'),
        "unrelated property": lambda g: g[SOC + "/remoteproc@3700000"].__setitem__("status", '"disabled"'),
    }
    for name, fn in cases.items():
        if not check(base, bph, m(fn), gph):
            sys.exit(f"FAIL G2 DTB self-test: mutation accepted: {name}")
    return len(cases)


def main():
    (base, bph), (gpu, gph) = (load(p) for p in sys.argv[1:3])
    errors = check(base, bph, gpu, gph)
    if errors:
        sys.exit("FAIL G2 DTB:\n  " + "\n  ".join(errors))
    n = selftest(base, bph, gpu, gph)
    moved = {v for v in bph if gph.get(v) != bph[v]}
    print("PASS G2 DTB: G1 + GPU okay (no speed-bin cell; OPPs 315/450 MHz only; berlna ZAP with its "
          "carve-out) + 25 non-GPU TSENS zones disabled; gpuss0/1 keep 95 C passive -> GPU, 110 C "
          f"critical; eFuse and UFS off; GMU, GPUCC, Adreno SMMU, TSENS, display and touch on; "
          f"{n} mutations rejected; otherwise only {len(moved)} renumbered phandles")


if __name__ == "__main__":
    main()
