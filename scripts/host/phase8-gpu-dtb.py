#!/usr/bin/env python3
"""P8-G2 DTB delta check. HOST ONLY; runs dtc on its arguments, writes nothing.

  phase8-gpu-dtb.py BASE.pp BASE.dtb GPU.pp GPU.dtb

BASE is the reviewed P8-G1/P8-T2 display-touch-thermal-glink DTB, GPU the G2
DTB; each .pp is the preprocessed source the runner compiled it from.

r2 (independent review B1): no phandle normalization. dtc compiles each .pp
to a DTB that must equal the given one byte for byte, and its source-to-source
output keeps every reference symbolic (<&label ...>, &{/path}). The two
symbolic trees are compared literally, with only the generated `phandle`
properties dropped (they carry no meaning once every reference is a label),
and /memreserve/ entries compared too. A changed integer anywhere is a
difference, whatever value it has.

GPU may differ from BASE only by:
  - /soc@0/gpu@3d00000: status "okay"; nvmem-cells and nvmem-cell-names
    removed (the eFuse stays disabled, Phase 6F F2);
  - its OPP table: only opp-315000000 and opp-450000000 remain, both without
    opp-supported-hw (Phase 6F F1/F2: every stock bin supports both);
  - its zap-shader: firmware-name "qcom/sm7325/motorola/berlna/a660_zap.mdt"
    added; the node and its memory-region stay (Phase 6F F3);
  - status "disabled" on exactly the 25 TSENS zones other than gpuss0/gpuss1.
It also requires: eFuse and UFS disabled; GMU, GPUCC, the Adreno SMMU and both
TSENS blocks enabled; gpuss0/gpuss1 with their kodiak trips (passive 95 C
mapped to the GPU, critical 110 C); display, touch and the G1 zones enabled;
every label naming the same node in both sources. Then it rejects every
mutation of its self-test, among them the review's CPU reg change.
"""
import copy
import re
import subprocess
import sys
import tempfile
from pathlib import Path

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
RESERVE = "/memreserve/"


def load(pp, dtb):
    """The symbolic tree of PP, after proving PP compiles to DTB exactly."""
    with tempfile.TemporaryDirectory() as t:
        out = Path(t, "x.dtb")
        subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", str(out), pp], check=True)
        if out.read_bytes() != Path(dtb).read_bytes():
            sys.exit(f"FAIL G2 DTB: {pp} does not compile to {dtb}")
    text = subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dts", pp],
                          check=True, capture_output=True, text=True).stdout
    nodes, labels, stack = {RESERVE: {}}, {}, []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line == "/dts-v1/;":
            continue
        if line.startswith("/memreserve/"):
            nodes[RESERVE][line] = ""
            continue
        if line.endswith("{"):
            *labs, name = line[:-1].split()
            stack.append(name)
            path = "/" + "/".join(stack[1:])
            nodes.setdefault(path, {})
            for lab in labs:
                if not lab.endswith(":") or labels.get(lab[:-1], path) != path:
                    sys.exit(f"FAIL G2 DTB: cannot parse node line {line!r}")
                labels[lab[:-1]] = path
            continue
        if line == "};":
            stack.pop()
            continue
        if not line.endswith(";"):
            sys.exit(f"FAIL G2 DTB: multi-line or unparsed property {line!r}")
        key, _, val = line[:-1].partition(" = ")
        key = key.split()[-1]  # drop property labels
        if key == "phandle":
            continue
        nodes["/" + "/".join(stack[1:])][key] = val.strip()
    if stack:
        sys.exit("FAIL G2 DTB: unbalanced source")
    return nodes, labels


def tokens(v):
    return re.findall(r'"[^"]*"|<|>|\[|\]|,|[^\s,<>\[\]]+', v)


def ref(labels, tok):
    """The node a symbolic reference names, or None."""
    if tok.startswith("&{") and tok.endswith("}"):
        return tok[2:-1]
    if tok.startswith("&"):
        return labels.get(tok[1:])
    return None


def status(nodes, n):
    return nodes.get(n, {}).get("status", '"okay"')


def check(base, gpu, labels):
    errors = []
    expect = {k: dict(v) for k, v in base.items()}
    g = expect.get(GPU)
    if g is None or g.get("status") != '"disabled"' or "nvmem-cells" not in g:
        errors.append("base GPU is not the disabled G1 node with its speed-bin cell")
        g = g or {}
    g["status"] = '"okay"'
    g.pop("nvmem-cells", None)
    g.pop("nvmem-cell-names", None)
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
        for key in sorted(set(b) | set(c)):
            if b.get(key) != c.get(key):
                errors.append(f"{node} {key}: {b.get(key)} -> {c.get(key)}")

    # Invariants stated directly, independent of the base.
    for n in ON:
        if n not in gpu or status(gpu, n) != '"okay"':
            errors.append(f"{n} is not enabled")
    for n in OFF:
        if n not in gpu or status(gpu, n) != '"disabled"':
            errors.append(f"{n} is not disabled")
    if GPU not in gpu or status(gpu, GPU) != '"okay"':
        errors.append("GPU is not enabled")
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
    for name in zones:
        sens = [ref(labels, t) for t in tokens(gpu[f"{TZ}/{name}"].get("thermal-sensors", ""))]
        uses_tsens = any(s and s.startswith(SOC + "/thermal-sensor@") for s in sens)
        on = status(gpu, f"{TZ}/{name}") == '"okay"'
        if uses_tsens and on and name not in GPU_ZONES:
            errors.append(f"TSENS zone {name} is enabled")
        if name in GPU_ZONES and not (uses_tsens and on):
            errors.append(f"{name} is not an enabled TSENS zone")
    for name in GPU_ZONES:
        zone = f"{TZ}/{name}"
        trips = {n: p for n, p in gpu.items() if n.startswith(zone + "/trips/")}
        kinds = sorted((p.get("type"), p.get("temperature")) for p in trips.values())
        if kinds != [('"critical"', "<0x1adb0>"), ('"passive"', "<0x17318>")]:
            errors.append(f"{name} trips changed: {kinds}")
        passive = [n for n, p in trips.items() if p.get("type") == '"passive"']
        ok = False
        for n, m in gpu.items():
            if not n.startswith(zone + "/cooling-maps/"):
                continue
            t = [x for x in tokens(m.get("trip", "")) if x not in "<>"]
            cd = [x for x in tokens(m.get("cooling-device", "")) if x not in "<>"]
            ok |= (len(t) == 1 and bool(passive) and ref(labels, t[0]) == passive[0]
                   and len(cd) == 3 and ref(labels, cd[0]) == GPU)
        if not ok:
            errors.append(f"{name}: no passive map to the GPU")
    for name in ("xo-thermal", "quiet-thermal", "sdm-skin-thermal", "chg-skin-thermal", "pm7325-thermal"):
        if status(gpu, f"{TZ}/{name}") != '"okay"':
            errors.append(f"G1 zone {name} is not enabled")
    return errors


def selftest(base, gpu, labels):
    """Each mutation of the passing GPU tree must be rejected."""
    def setp(node, key, val):
        return lambda g: g[node].__setitem__(key, val)
    cases = {
        # The independent review's demonstrated false acceptance (B1).
        "CPU reg 0x100 -> 0xff": setp("/cpus/cpu@100", "reg", "<0x00 0xff>"),
        "interrupt number": setp(GPU, "interrupts", "<0x00 0x12d 0x04>"),
        "reference retargeted": setp(GPU, "qcom,gmu", "<&gpu>"),
        "memreserve added": lambda g: g[RESERVE].__setitem__("/memreserve/ 0x80000000 0x1000;", ""),
        "CPU TSENS zone re-enabled": lambda g: g[f"{TZ}/cpu0-thermal"].pop("status"),
        "gpuss0 disabled": setp(f"{TZ}/gpuss0-thermal", "status", '"disabled"'),
        "gpuss1 passive trip raised": lambda g: [p.__setitem__("temperature", "<0x186a0>") for n, p in g.items()
                                                  if n.startswith(f"{TZ}/gpuss1-thermal/trips/")
                                                  and p.get("type") == '"passive"'],
        "gpuss0 cooling map dropped": lambda g: [g.pop(n) for n in list(g)
                                                  if n.startswith(f"{TZ}/gpuss0-thermal/cooling-maps/")],
        "550 MHz OPP kept": lambda g: g.__setitem__(f"{OPP}/opp-550000000-0", {"opp-hz": "<0x00 0x20c85580>"}),
        "450 MHz OPP masked": setp(f"{OPP}/opp-450000000", "opp-supported-hw", "<0x02>"),
        "speed-bin cell kept": setp(GPU, "nvmem-cells", "<&gpu_speed_bin>"),
        "eFuse enabled": setp(SOC + "/efuse@784000", "status", '"okay"'),
        "UFS enabled": setp(SOC + "/ufshc@1d84000", "status", '"okay"'),
        "zap firmware renamed": setp(ZAP, "firmware-name", '"qcom/a660_zap.mbn"'),
        "zap disabled": setp(ZAP, "status", '"disabled"'),
        "zap carve-out dropped": lambda g: g[ZAP].pop("memory-region"),
        "GPU disabled": setp(GPU, "status", '"disabled"'),
        "GMU disabled": setp(SOC + "/gmu@3d6a000", "status", '"disabled"'),
        "Adreno SMMU disabled": setp(SOC + "/iommu@3da0000", "status", '"disabled"'),
        "TSENS block disabled": setp(SOC + "/thermal-sensor@c265000", "status", '"disabled"'),
        "chg-skin zone disabled": setp(f"{TZ}/chg-skin-thermal", "status", '"disabled"'),
        "display disabled": setp(SOC + "/display-subsystem@ae00000", "status", '"disabled"'),
        "touch SPI disabled": setp(SOC + "/geniqup@ac0000/spi@a94000", "status", '"disabled"'),
        "unrelated property": setp(SOC + "/remoteproc@3700000", "status", '"disabled"'),
        "node added": lambda g: g.__setitem__(SOC + "/extra@0", {}),
    }
    for name, fn in cases.items():
        g = copy.deepcopy(gpu)
        fn(g)
        if not check(base, g, labels):
            sys.exit(f"FAIL G2 DTB self-test: mutation accepted: {name}")
    return len(cases)


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: phase8-gpu-dtb.py BASE.pp BASE.dtb GPU.pp GPU.dtb")
    base, blabels = load(sys.argv[1], sys.argv[2])
    gpu, labels = load(sys.argv[3], sys.argv[4])
    errors = check(base, gpu, labels)
    if blabels != labels:
        errors.append("labels differ: " + str(sorted(set(blabels.items()) ^ set(labels.items()))[:6]))
    if errors:
        sys.exit("FAIL G2 DTB:\n  " + "\n  ".join(errors))
    n = selftest(base, gpu, labels)
    print("PASS G2 DTB (symbolic, literal): each source compiles to its DTB byte for byte; G1 + GPU okay "
          "(no speed-bin cell; OPPs 315/450 MHz only; berlna ZAP with its carve-out) + 25 non-GPU TSENS zones "
          "disabled; gpuss0/1 keep 95 C passive -> GPU, 110 C critical; eFuse and UFS off; GMU, GPUCC, "
          f"Adreno SMMU, TSENS, display and touch on; labels and memreserve equal; {n} mutations rejected")


if __name__ == "__main__":
    main()
