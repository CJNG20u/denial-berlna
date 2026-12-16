#!/usr/bin/env python3
"""Phase 8 thermal layer: DT delta, stock cross-check, trip limits, mutations.

Host-only. Reads compiled DTBs from scratch and the private effective stock
DTB. Never touches a device, a payload or the 5H snapshot.

    phase8-thermal.py BASE.dtb CANDIDATE.dtb STOCK.dtb

BASE is the display (or display-touch) DTB; CANDIDATE is the same plus
kernel/phase8/berlna-thermal.dtsi. The candidate must add exactly the four
ADC7 thermistor channels, their ADC-TM5 monitors and four board thermal zones,
enable the ADC-TM, hold DSI refgen on and change nothing else. Every channel must equal the stock
berlna channel of the same label. Trips stay at or below 45000 (passive) and
60000 (critical), as the ADC7 table reports them (°C x 1024, so they fire
at 43.9 and 58.6 °C; tests/phase8-thermal-scale.c). TSENS, QFPROM, GPU
and UFS must be untouched.
"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase6a as gate
import phase6d
from phase6a import cells, require

SOC = gate.SOC
REFGEN = SOC + "regulator@88e7000"
PMK = SOC + "spmi@c440000/pmic@0"
VADC = PMK + "/adc@3100"
ADCTM = PMK + "/adc-tm@3400"
TZ = "/thermal-zones"
CPU = "/cpus/cpu@%x"
OKAY, OFF = phase6d.OKAY, phase6d.OFF
u32 = phase6d.u32

# label -> (stock/upstream channel, ADC-TM index, zone)
CHANNELS = {
    "pmk8350_xo_therm": (0x044, 0, "xo-thermal"),
    "pm7325_quiet_therm": (0x144, 1, "quiet-thermal"),
    "pm7325_sdm_skin_therm": (0x146, 2, "sdm-skin-thermal"),
    "pm7325b_chg_skin_therm": (0x34B, 3, "chg-skin-thermal"),
}
TM_NAMES = ["xo-therm@0", "quiet-therm@1", "sdm-skin-therm@2", "chg-skin-therm@3"]
PASSIVE_MAX, CRITICAL_MAX = 45000, 60000
POLL_MAX_MS = 1000
# One cooling device per cpufreq domain: the policy CPU of each (kodiak.dtsi
# qcom,freq-domain 0: cpu0-3, 1: cpu4-6, 2: cpu7).
COOLING = (0x0, 0x400, 0x700)
THERMAL_NO_LIMIT = 0xFFFFFFFF
# Never enabled or changed by this layer.
UNTOUCHED = (SOC + "thermal-sensor@c263000", SOC + "thermal-sensor@c265000", SOC + "efuse@784000",
             SOC + "gpu@3d00000", SOC + "ufshc@1d84000", SOC + "cpufreq@18591000")

CHAN_NODES = {VADC + "/channel@%x" % c for c, _, _ in CHANNELS.values()}
TM_NODES = {ADCTM + "/" + n for n in TM_NAMES}
ZONE_NODES = set()
for _, _, zone in CHANNELS.values():
    z = TZ + "/" + zone
    ZONE_NODES |= {z, z + "/trips", z + "/trips/trip-passive", z + "/trips/trip-critical",
                   z + "/cooling-maps", z + "/cooling-maps/map0"}
NEW_NODES = CHAN_NODES | TM_NODES | ZONE_NODES
# Properties the layer may add to existing nodes: the status of the ADC7
# (enabled by default in pmk8350.dtsi) and of the ADC-TM (disabled there), and
# phandles on the two PMIC blocks the new nodes reference.
ADDED = {(REFGEN, "regulator-always-on"), (VADC, "status"), (VADC, "phandle"), (ADCTM, "phandle")}
CHANGED = {(ADCTM, "status")}


def dtb(path):
    return gate.flatten(gate.Fdt(gate.read_regular_file(Path(path))).root)


def check_delta(base, cand):
    require(set(cand) - set(base) == NEW_NODES, "unexpected node set: %s"
            % sorted((set(cand) - set(base)) ^ NEW_NODES))
    require(not set(base) - set(cand), "node removed")
    mapping = phase6d.phandle_map(base, cand)
    for path in base:
        b, c = base[path], cand[path]
        for key in sorted(set(b) | set(c)):
            if key not in b:
                require((path, key) in ADDED, "added %s:%s" % (path, key))
                continue
            require(key in c, "removed %s:%s" % (path, key))
            if key == "phandle":
                continue
            if (path, key) in CHANGED:
                require(b[key] == OFF and c[key] == OKAY, "status " + path)
                continue
            require(phase6d.same_modulo_phandles(b[key], c[key], mapping),
                    "changed %s:%s" % (path, key))


def stock_channels(stock):
    """label -> props of each child of the stock PMK8350 ADC7 (vadc@3100)."""
    found = {}
    for path, props in stock.items():
        parent = path.rsplit("/", 1)[0]
        if parent.endswith("/vadc@3100") and props.get("compatible") is None and "label" in props:
            found[props["label"].rstrip(b"\0").decode()] = props
    require(len(found) > 4, "stock ADC7 channels not found")
    tm = {}
    for path, props in stock.items():
        if path.rsplit("/", 1)[0].endswith("/adc_tm@3400") and "reg" in props:
            tm[cells(props["reg"])[0]] = props
    require(len(tm) >= 4, "stock ADC-TM channels not found")
    return found, tm


def check_thermal(nodes, stock):
    found, stock_tm = stock_channels(stock)
    vadc, tm = nodes[VADC], nodes[ADCTM]
    require(vadc["compatible"] == b"qcom,spmi-adc7\0" and cells(vadc["reg"]) == (0x3100,), "ADC7 identity")
    require(tm["compatible"] == b"qcom,spmi-adc-tm5-gen2\0" and cells(tm["reg"]) == (0x3400,),
            "ADC-TM identity")
    require(gate.enabled(nodes, VADC) and gate.enabled(nodes, ADCTM), "ADC7 or ADC-TM off")
    vh = vadc["phandle"]
    for label, (chan, idx, zone) in CHANNELS.items():
        ch = nodes[VADC + "/channel@%x" % chan]
        st = found[label]
        require(cells(ch["reg"]) == (chan,) == cells(st["reg"]), label + " channel differs from stock")
        require(ch["label"] == label.encode() + b"\0", label + " label")
        require("qcom,ratiometric" in ch and "qcom,ratiometric" in st, label + " not ratiometric")
        require(cells(ch["qcom,hw-settle-time"]) == cells(st["qcom,hw-settle-time"]) == (200,),
                label + " settle time")
        require(cells(ch["qcom,pre-scaling"]) == cells(st["qcom,pre-scaling"]) == (1, 1),
                label + " pre-scaling")
        require(set(ch) == {"reg", "label", "qcom,ratiometric", "qcom,hw-settle-time", "qcom,pre-scaling"},
                label + " extra property")
        m = nodes[ADCTM + "/" + TM_NAMES[idx]]
        require(cells(m["reg"]) == (idx,) and m["io-channels"] == vh + u32(chan), label + " ADC-TM channel")
        require("qcom,ratiometric" in m and cells(m["qcom,hw-settle-time-us"]) == (200,),
                label + " ADC-TM calibration")
        require(set(m) == {"reg", "io-channels", "qcom,ratiometric", "qcom,hw-settle-time-us"},
                label + " ADC-TM extra property")
        require(chan in {cells(p["reg"])[0] for p in stock_tm.values()}, label + " not monitored by stock")
        check_zone(nodes, TZ + "/" + zone, tm["phandle"], idx)
    # Only the four channels exist under both blocks.
    require({p for p in nodes if p.startswith(VADC + "/")} == CHAN_NODES, "extra ADC7 channel")
    require({p for p in nodes if p.startswith(ADCTM + "/")} == TM_NODES, "extra ADC-TM channel")
    # Every sensor reference to the ADC-TM is one of the four zones.
    users = [p for p, n in nodes.items()
             if n.get("thermal-sensors", b"")[:4] == tm["phandle"]]
    require(sorted(users) == sorted(TZ + "/" + z for _, _, z in CHANNELS.values()), "ADC-TM users")
    for path in UNTOUCHED:
        require(path in nodes, "missing " + path)
    for path in (SOC + "efuse@784000", SOC + "gpu@3d00000", SOC + "ufshc@1d84000"):
        require(not gate.enabled(nodes, path), "enabled " + path)
    for path, props in nodes.items():
        require(b"qfprom" not in props.get("compatible", b"") or not gate.enabled(nodes, path),
                "QFPROM enabled at " + path)


def check_zone(nodes, zone, tm_handle, idx):
    z = nodes[zone]
    require(z["thermal-sensors"] == tm_handle + u32(idx), zone + " sensor")
    for key in ("polling-delay", "polling-delay-passive"):
        require(0 < cells(z[key])[0] <= POLL_MAX_MS, zone + " " + key)
    trips = {p: nodes[p] for p in nodes if p.startswith(zone + "/trips/")}
    kinds = sorted(t["type"].rstrip(b"\0").decode() for t in trips.values())
    require(kinds == ["critical", "passive"], zone + " trip set")
    temps = {t["type"].rstrip(b"\0").decode(): cells(t["temperature"])[0] for t in trips.values()}
    require(0 < temps["passive"] <= PASSIVE_MAX, zone + " passive above %d" % PASSIVE_MAX)
    require(temps["passive"] < temps["critical"] <= CRITICAL_MAX, zone + " critical above %d" % CRITICAL_MAX)
    passive = nodes[zone + "/trips/trip-passive"]
    require(cells(passive["hysteresis"])[0] <= 5000, zone + " hysteresis")
    m = nodes[zone + "/cooling-maps/map0"]
    require(m["trip"] == passive["phandle"], zone + " map trip")
    want = b"".join(nodes[CPU % c]["phandle"] + u32(THERMAL_NO_LIMIT, THERMAL_NO_LIMIT) for c in COOLING)
    require(m["cooling-device"] == want, zone + " cooling devices")
    for c in COOLING:
        require(cells(nodes[CPU % c]["#cooling-cells"]) == (2,), "cpu %x not a cooling device" % c)


def check(base, cand, stock):
    require(cand[REFGEN].get("regulator-always-on") == b"", "missing or malformed refgen hold")
    require(cand[phase6d.DSI]["refgen-supply"] == cand[REFGEN]["phandle"], "DSI refgen supply")
    check_delta(base, cand)
    check_thermal(cand, stock)


def mutations(cand):
    vh = cand[VADC]["phandle"]
    z = TZ + "/sdm-skin-thermal"
    yield "refgen unprotected", REFGEN, "regulator-always-on", None
    yield "refgen malformed", REFGEN, "regulator-always-on", u32(0)
    yield "DSI wrong refgen", phase6d.DSI, "refgen-supply", vh
    yield "quiet on THM2", VADC + "/channel@144", "reg", u32(0x145)
    yield "skin not ratiometric", VADC + "/channel@146", "qcom,ratiometric", None
    yield "settle 100 us", VADC + "/channel@44", "qcom,hw-settle-time", u32(100)
    yield "pre-scaling 1/3", VADC + "/channel@34b", "qcom,pre-scaling", u32(1, 3)
    yield "wrong label", VADC + "/channel@44", "label", b"pm7325_quiet_therm\0"
    yield "ADC-TM on die temp", ADCTM + "/xo-therm@0", "io-channels", vh + u32(0x03)
    yield "ADC-TM disabled", ADCTM, "status", OFF
    yield "ADC7 disabled", VADC, "status", OFF
    yield "critical 70 C", z + "/trips/trip-critical", "temperature", u32(70000)
    yield "passive 50 C", z + "/trips/trip-passive", "temperature", u32(50000)
    yield "critical as hot", z + "/trips/trip-critical", "type", b"hot\0"
    yield "no polling", z, "polling-delay", u32(0)
    yield "slow polling", z, "polling-delay-passive", u32(5000)
    yield "sensor index 4", z, "thermal-sensors", cand[ADCTM]["phandle"] + u32(4)
    yield "cooling on cpu1 only", z + "/cooling-maps/map0", "cooling-device", None
    yield "no cooling map trip", z + "/cooling-maps/map0", "trip", None
    yield "TSENS0 changed", SOC + "thermal-sensor@c263000", "status", OKAY
    yield "eFuse enabled", SOC + "efuse@784000", "status", OKAY
    yield "GPU enabled", SOC + "gpu@3d00000", "status", OKAY
    yield "UFS enabled", SOC + "ufshc@1d84000", "status", OKAY
    yield "extra channel", VADC + "/channel@3", "reg", u32(0x03)
    yield "zone on TSENS", z, "thermal-sensors", None


def mutate(nodes, name, path, key, value):
    changed = copy.deepcopy(nodes)
    if name == "cooling on cpu1 only":
        value = changed[CPU % 0x100]["phandle"] + u32(THERMAL_NO_LIMIT, THERMAL_NO_LIMIT)
    elif name == "zone on TSENS":
        value = changed[SOC + "thermal-sensor@c263000"]["phandle"] + u32(1)
    elif name == "extra channel":
        changed[path] = {}
    if value is None:
        del changed[path][key]
    else:
        changed[path][key] = value
    return changed


def check_mutations(base, cand, stock):
    rejected = 0
    for name, path, key, value in mutations(cand):
        try:
            check(base, mutate(cand, name, path, key, value), stock)
        except (ValueError, KeyError, IndexError, StopIteration):
            rejected += 1
            continue
        sys.exit("accepted unsafe thermal change: " + name)
    return rejected


def main(argv):
    base, cand, stock = (dtb(p) for p in argv)
    check(base, cand, stock)
    rejected = check_mutations(base, cand, stock)
    print("PASS DSI refgen always on and thermal delta: 4 stock ADC7 thermistor channels, 4 ADC-TM monitors, 4 zones "
          "(passive <= %d, critical <= %d in the ADC7 table unit, °C x 1024; cooling on 3 cpufreq domains); "
          "TSENS, eFuse, GPU, UFS untouched; %d rejected mutations" % (PASSIVE_MAX, CRITICAL_MAX, rejected))


if __name__ == "__main__":
    main(sys.argv[1:])
