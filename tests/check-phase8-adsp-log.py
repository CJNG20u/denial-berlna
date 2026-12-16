#!/usr/bin/env python3
"""Host test of scripts/host/phase8-adsp-result.py (P8-1T-ADSP r2) on synthetic
logs whose lines use the exact kernel formats (pinned Perpetua: remoteproc
"remote processor adsp is now up", crash and PAS messages, the arbiter dump
"%#03X %3u %2u %2u"; 0004 watch and 0005 manual-start lines), and on the
private ninth- and tenth-boot logs when present (expected: refused)."""
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
inspect = runpy.run_path(str(ROOT / "scripts/host/phase8-adsp-result.py"))["inspect"]

ADC = "K[{t:12.6f}] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC {r}"
ARB = "K[{t:12.6f}] <7> spmi spmi-0: {r}"


def adc(t, r):
    return ADC.format(t=t, r=r)


def row(t, ppid, apid, wee, iee):
    return ARB.format(t=t, r="%#03X %3u %2u %2u" % (ppid, apid, wee, iee)).replace("0x", "0X")


def table(wee389=3, rows=None, t=0.1):
    rows = rows or [(0x10, 12, 0, 0), (0x310, 199, 3, 3), (0x326, 200, 3, 3), (0x389, 230, wee389, 255)]
    return [ARB.format(t=t, r="PPID APID Write-EE IRQ-EE")] + [row(t, *r) for r in rows] + \
        ["K[    0.200000] <6> spmi spmi-0: PMIC arbiter version v5 (0x50020000)"]


MANUAL = ("K[    0.250000] <6> qcom_q6v5_pas 3700000.remoteproc: "
          "BERLNA-ADSP manual start only: auto_boot=0 recovery=disabled")
BASE = adc(0.34, "gpio2 type=10 subtype=11 mode=00 pull=04 enable=80")
P1, P2 = adc(0.6, "channel=34b attempt=1 status=01 raw=3197"), adc(1.6, "channel=34b attempt=2 status=01 raw=3201")
UP = "K[   20.000000] <6> remoteproc remoteproc0: remote processor adsp is now up"
CHANGE = adc(21.0, "gpio2 changed type=10 subtype=11 mode=00 pull=05 enable=80 raw=3197")
A1, A2 = adc(22.0, "gpio2 after-change raw=7150"), adc(23.0, "gpio2 after-change raw=7200")
PRE = table() + [MANUAL, BASE, P1, P2]
good = PRE + [UP, CHANGE, A1, A2]
cases = 0


def verdict(lines):
    global cases
    cases += 1
    return inspect(lines)[1]


def refused(lines):
    global cases
    cases += 1
    try:
        inspect(lines)
    except ValueError:
        return True
    return False


assert verdict(good).startswith("supports owner-firmware"), inspect(good)
summary = inspect(good)[0][0]
assert "2 other SID 3 peripherals share write_ee 3: 0x310 0x326" in summary and "correlation only" in summary
assert verdict(PRE) == "no ADSP start: hypothesis untested"
assert verdict(PRE + [UP]).startswith("ADSP up but no GPIO2 change recorded")
for bad_state in ("mode=03 pull=05", "mode=00 pull=00"):
    c = adc(21, f"gpio2 changed type=10 subtype=11 {bad_state} enable=80 raw=3197")
    assert verdict(PRE + [UP, c, A1, A2]).startswith("GPIO2 changed to an unreviewed state")
two = [CHANGE, adc(21.5, "gpio2 changed type=10 subtype=11 mode=00 pull=04 enable=80 raw=3197"), A1, A2]
assert verdict(PRE + [UP] + two).startswith("GPIO2 changed to an unreviewed state or more than once")
assert verdict(PRE + [UP, CHANGE, adc(22, "gpio2 after-change raw=3300"), A2]).startswith("bias removed but")
assert verdict(PRE + [UP, CHANGE, A1, adc(23, "gpio2 after-change raw=12000")]).startswith("bias removed but")
warm = table() + [MANUAL, BASE, adc(0.6, "channel=34b attempt=1 status=01 raw=7000"), P2]
assert verdict(warm + [UP, CHANGE, A1, A2]).startswith("pre-start codes already in 5511-11088")
# Unrelated kernel lines may sit between table rows (concurrent probes).
noisy = table()[:3] + ["K[    0.100000] <6> some-driver: probed"] + table()[3:] + good[len(table()):]
assert verdict(noisy).startswith("supports owner-firmware")

# --- the two Codex false positives of r1, reproduced -------------------------
# On the r1 fixture with only the up string corrected to the kernel's name:
R1T = ["K[    0.100000] <7> spmi spmi-0: PPID APID Write-EE IRQ-EE", "K[    0.100000] <7> spmi spmi-0: 0X10  12  0  0",
       "K[    0.100000] <7> spmi spmi-0: 0X326 200  3  3", "K[    0.100000] <7> spmi spmi-0: 0X310 199  3  3",
       "K[    0.100000] <7> spmi spmi-0: 0X389 230  3  3"]
r1good = R1T + [BASE, UP, CHANGE, A1, A2]
assert refused(r1good[-5:])                                       # 1: no ownership table at all
assert refused(r1good[:-3] + r1good[-2:] + r1good[-3:-2])         # 2: change after its after-change codes
assert refused(r1good)                                            # r1 table out of PPID order, no 0005 line
# And on the r2 fixture:
assert refused(good[len(table()):])                               # 1: everything but the table
assert refused(good[:-3] + good[-2:] + good[-3:-2])               # 2: change moved behind both samples

bad = {
    "table missing": [MANUAL, BASE, P1, P2, UP, CHANGE, A1, A2],
    "table header twice": table() + table(t=0.15)[:-1] + good[len(table()):],
    "rows without header": table()[1:] + good[len(table()):],
    "header without rows": table()[:1] + table()[-1:] + good[len(table()):],
    "no 0x389 row": table(rows=[(0x10, 12, 0, 0), (0x310, 199, 3, 3)]) + good[len(table()):],
    "0x389 on EE0": table(wee389=0) + good[len(table()):],
    "rows out of PPID order": table(rows=[(0x10, 12, 0, 0), (0x326, 200, 3, 3), (0x310, 199, 3, 3),
                                          (0x389, 230, 3, 255)]) + good[len(table()):],
    "duplicate PPID row": table(rows=[(0x10, 12, 0, 0), (0x310, 199, 3, 3), (0x310, 201, 3, 3),
                                      (0x389, 230, 3, 255)]) + good[len(table()):],
    "APID mapped twice": table(rows=[(0x10, 12, 0, 0), (0x310, 230, 3, 3), (0x389, 230, 3, 255)]) + good[len(table()):],
    "irq EE contradicts write EE": table(rows=[(0x10, 12, 0, 0), (0x389, 230, 3, 2)]) + good[len(table()):],
    "row from another bus": table()[:3] + [table()[3].replace("spmi-0", "spmi-1")] + table()[4:] + good[len(table()):],
    "row after the block": good + [row(30, 0x400, 300, 3, 3)],
    "table cut off": table()[:-1],
    "unstamped row": table()[:2] + ["spmi spmi-0: 0X310 199  3  3"] + table()[3:] + good[len(table()):],
    "no manual-start line": table() + [BASE, P1, P2, UP, CHANGE, A1, A2],
    "manual-start line twice": table() + [MANUAL, MANUAL.replace("0.250000", "0.260000"), BASE, P1, P2, UP, CHANGE, A1, A2],
    "up before manual line": table() + [UP.replace("20.000000", "0.220000"), MANUAL, BASE, P1, P2],
    "baseline missing": table() + [MANUAL, P1, P2, UP, CHANGE, A1, A2],
    "baseline twice": table() + [MANUAL, BASE, adc(0.35, BASE.split("BERLNA-ADC ")[1]), P1, P2, UP, CHANGE, A1, A2],
    "unexpected baseline": table() + [MANUAL, adc(0.34, "gpio2 type=10 subtype=11 mode=00 pull=05 enable=80"),
                                      P1, P2, UP],
    "duplicated line": good + [A2],
    "change before up": PRE + [adc(19.0, CHANGE.split("BERLNA-ADC ")[1]), UP, A1, A2],
    "change without ADSP": PRE + [CHANGE, A1, A2],
    "stale after-change (before change)": PRE + [UP, adc(20.5, "gpio2 after-change raw=7150"), CHANGE, A2],
    "after-change before up": PRE + [adc(10, "gpio2 after-change raw=7150"), UP, CHANGE, A2],
    "after-change without change": PRE + [UP, A1, A2],
    "one after-change code": PRE + [UP, CHANGE, A1],
    "three after-change codes": PRE + [UP, CHANGE, A1, A2, adc(24, "gpio2 after-change raw=7100")],
    "out-of-order stamps": PRE + [UP, CHANGE, A2, A1],
    "equal change and sample stamps": PRE + [UP, CHANGE, adc(21.0, "gpio2 after-change raw=7150"), A2],
    "no pre-start codes": table() + [MANUAL, BASE, UP, CHANGE, A1, A2],
    "pre-start code error": table() + [MANUAL, BASE, adc(0.6, "channel=34b attempt=1 rc=-110"), P2, UP, CHANGE, A1, A2],
    "malformed ADC line": PRE + [UP, adc(21, "gpio2 changed pull=05"), A1, A2],
    "second ADC device": PRE + [UP, CHANGE.replace("adc@3100", "adc@3000"), A1, A2],
    "r1 up name": PRE + [UP.replace("adsp is", "3700000.remoteproc is"), CHANGE, A1, A2],
    "other processor up": PRE + [UP.replace("adsp is", "cdsp is"), CHANGE, A1, A2],
    "ADSP up twice": PRE + [UP, CHANGE, A1, A2, UP.replace("20.000000", "40.000000")],
    "crash": PRE + [UP, "K[   30.000000] <3> remoteproc remoteproc0: crash detected in adsp: type fatal error",
                    CHANGE, A1, A2],
    "fatal error": PRE + [UP, CHANGE, A1, A2,
                          "K[   30.000000] <3> qcom_q6v5_pas 3700000.remoteproc: fatal error received: x"],
    "boot failed": PRE + ["K[   20.000000] <3> remoteproc remoteproc0: Boot failed: -110"],
    "start timed out": PRE + ["K[   25.000000] <3> qcom_q6v5_pas 3700000.remoteproc: start timed out"],
    "helper terminal": PRE + ["BERLNA-ADSP: TERMINAL: start write still blocked after 30 s, state 'offline'."],
    "watch error": good + [adc(40, "gpio2 watch stopped rc=-5")],
    "watch limit": good + [adc(40, "gpio2 watch stopped rc=limit")],
}
for name, lines in bad.items():
    assert refused(lines), name
for name in ("ninthboot-20261216T044830Z.log", "tenthboot-20261216T051225Z.log"):
    saved = ROOT.parent / "denial-berlna-logs" / name
    if saved.is_file():
        assert refused(saved.read_text(errors="replace").splitlines()), name
        print(f"PASS private {name.split('-')[0]} log refused (no ownership table, no r2 kernel)")
    else:
        print(f"SKIP private {name} absent")
print(f"PASS {cases} ADSP saved-log cases ({len(bad)} malformed or contradictory logs refused,"
      " both r1 false positives refused)")
