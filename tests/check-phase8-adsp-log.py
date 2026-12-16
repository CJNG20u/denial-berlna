#!/usr/bin/env python3
"""Host test of scripts/host/phase8-adsp-result.py on synthetic logs, and on
the private tenth-boot log when it is present (expected: hypothesis untested)."""
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
inspect = runpy.run_path(str(ROOT / "scripts/host/phase8-adsp-result.py"))["inspect"]

ADC = "K[    {t:.6f}] <6> qcom-spmi-adc5 c440000.spmi:pmic@0:adc@3100: BERLNA-ADC {r}"
ARB = "K[    0.100000] <7> spmi spmi-0: {r}"


def adc(t, r):
    return ADC.format(t=t, r=r)


def table(wee389=3, extra=()):
    rows = [ARB.format(r="PPID APID Write-EE IRQ-EE"),
            ARB.format(r="0X10  12  0  0"),
            ARB.format(r="0X326 200  3  3"),
            ARB.format(r="0X310 199  3  3"),
            ARB.format(r=f"0X389 230  {wee389}  3")]
    return rows + list(extra)


BASE = adc(0.34, "gpio2 type=10 subtype=11 mode=00 pull=04 enable=80")
UP = "K[   20.000000] <6> remoteproc remoteproc0: remote processor 3700000.remoteproc is now up"
CHANGE = adc(21.0, "gpio2 changed type=10 subtype=11 mode=00 pull=05 enable=80 raw=3197")
A1, A2 = adc(22.0, "gpio2 after-change raw=7150"), adc(23.0, "gpio2 after-change raw=7200")
good = table() + [BASE, UP, CHANGE, A1, A2]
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


assert verdict(good).startswith("supports owner-firmware")
assert "shared" not in inspect(good)[0][0] and "2 other SID 3 peripherals share write_ee 3: 0x310 0x326" in inspect(good)[0][0]
assert verdict([BASE]) == "no ADSP start: hypothesis untested"
assert verdict(table() + [BASE, UP]).startswith("ADSP up but GPIO2 unchanged")
assert verdict(table() + [BASE, UP, adc(21, "gpio2 changed type=10 subtype=11 mode=03 pull=05 enable=80 raw=3197"),
                          A1, A2]).startswith("GPIO2 changed to an unreviewed state")
assert verdict(table() + [BASE, UP, adc(21, "gpio2 changed type=10 subtype=11 mode=00 pull=00 enable=80 raw=3197"),
                          A1, A2]).startswith("GPIO2 changed to an unreviewed state")
assert verdict(table() + [BASE, UP, CHANGE, adc(22, "gpio2 after-change raw=3300"), A2]).startswith("bias removed but")
assert verdict(table() + [BASE, UP, CHANGE, A1, adc(23, "gpio2 after-change raw=12000")]).startswith("bias removed but")
for bad in (
    table(wee389=0) + [BASE, UP, CHANGE, A1, A2],                        # EE0 owner contradicts tenth boot
    table() + table() + [BASE],                                           # table twice
    [ARB.format(r="0X389 230  3  3"), BASE],                              # row without header
    table()[:-1] + [BASE],                                                # no 0x389 row
    table() + [BASE, BASE, UP, CHANGE, A1, A2],                           # duplicate signature
    table() + [adc(0.34, "gpio2 type=10 subtype=11 mode=00 pull=05 enable=80"), UP],
    table() + [BASE, adc(19.0, "gpio2 changed type=10 subtype=11 mode=00 pull=05 enable=80 raw=3197"),
               UP, A1, A2],                                               # change before ADSP up
    table() + [BASE, CHANGE],                                             # change without ADSP
    table() + [BASE, UP, UP, CHANGE, A1, A2],                             # ADSP restarted
    table() + [BASE, UP, "K[   30.0] <3> remoteproc remoteproc0: crash detected in 3700000.remoteproc: type fatal error",
               CHANGE, A1, A2],
    table() + [BASE, UP, CHANGE, A1],                                     # one after-change code
    table() + [BASE, UP, CHANGE, A1, A2, adc(40, "gpio2 watch stopped rc=-5")],
    table() + [BASE, UP, CHANGE, A1, A2, adc(40, "gpio2 watch stopped rc=limit")],
):
    assert refused(bad), bad
tenth = ROOT.parent / "denial-berlna-logs/tenthboot-20261216T051225Z.log"
if tenth.is_file():
    lines = tenth.read_text(errors="replace").splitlines()
    # The tenth boot carried the GPIO write attempt, so its own error lines
    # must make the parser refuse rather than report anything favourable.
    assert refused(lines)
    print("PASS private tenth-boot log refused (write-attempt error lines, no ADSP)")
print(f"PASS {cases} ADSP saved-log cases")
