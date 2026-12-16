#!/usr/bin/env python3
"""P8-1T-ADSP: summarize ownership and GPIO2 evidence in a saved log.

HOST ONLY. Reads a private saved ACM log; no device access, no clearance.
It reports:
  - the arbiter's own PPID -> APID / write-EE table (cmdline dyndbg of
    _pmic_arb_read_apid_map), the selected entry for PM7325B GPIO2 (0x389)
    and which other SID 3 peripherals share its write owner
  - the probe-time GPIO2 signature, the ADSP "is now up" time, and every
    read-only watch change with the codes that followed it
A favourable result supports the owner-firmware hypothesis. It is not a
thermal clearance and does not authorize KMS.
"""
import re
import sys
from pathlib import Path

GPIO2 = 0x389
BASELINE = "type=10 subtype=11 mode=00 pull=04 enable=80"
EXPECTED = "type=10 subtype=11 mode=00 pull=05 enable=80"
LOW, HIGH = 5511, 11088  # Unchanged launcher interval for 10-40 C.
STAMP = re.compile(r"K\[\s*(\d+\.\d+)\]")
ROW = re.compile(r"spmi spmi-\d+: 0X([0-9A-F]{1,3})\s+(\d+)\s+(\d+)\s+(\d+)$")
ADSP_UP = "remote processor 3700000.remoteproc is now up"


def stamp(line):
    m = STAMP.search(line)
    return float(m[1]) if m else None


def ownership(lines):
    rows, seen = {}, False
    for line in lines:
        if "PPID APID Write-EE IRQ-EE" in line:
            if seen:
                raise ValueError("ownership table dumped more than once")
            seen = True
            continue
        m = ROW.search(line)
        if m:
            if not seen:
                raise ValueError("ownership row before the table header")
            ppid = int(m[1], 16)
            if ppid in rows:
                raise ValueError(f"duplicate ownership row {ppid:#x}")
            rows[ppid] = tuple(int(x) for x in m.group(2, 3, 4))
    return seen, rows


def inspect(lines):
    out = []
    seen, rows = ownership(lines)
    if not seen:
        out.append("ownership: no table (cmdline dyndbg absent)")
    elif GPIO2 not in rows:
        raise ValueError("ownership table has no 0x389 entry")
    else:
        apid, wee, iee = rows[GPIO2]
        peers = sorted(p for p, r in rows.items() if p >> 8 == 3 and r[1] == wee and p != GPIO2)
        out.append(f"ownership: 0x389 apid={apid} write_ee={wee} irq_ee={iee}; "
                   f"{len(peers)} other SID 3 peripherals share write_ee {wee}: "
                   + " ".join(f"{p:#x}" for p in peers))
        if wee == 0:
            raise ValueError("0x389 is mapped to EE0, contradicting the tenth-boot refusal")
    adc = [(stamp(l), l.partition("BERLNA-ADC ")[2]) for l in lines if "BERLNA-ADC " in l]
    if any(" rc=" in r or "unavailable" in r for _, r in adc):
        raise ValueError("ADC diagnostic or watch error")
    base = [r for _, r in adc if r.startswith("gpio2 type=")]
    if base != ["gpio2 " + BASELINE]:
        raise ValueError("missing or unexpected probe-time GPIO2 signature")
    up = [stamp(l) for l in lines if ADSP_UP in l]
    if len(up) > 1:
        raise ValueError("ADSP came up more than once (crash or restart)")
    if any("remoteproc" in l and ("crash" in l or "fatal error" in l) for l in lines):
        raise ValueError("ADSP crash reported")
    changes = [(t, r) for t, r in adc if r.startswith("gpio2 changed ")]
    after = [int(r.rpartition("=")[2]) for _, r in adc if r.startswith("gpio2 after-change raw=")]
    out.append(f"adsp: {'up at %.3f s' % up[0] if up else 'never up'}; "
               f"{len(changes)} GPIO2 change(s); after-change codes {after}")
    for t, r in changes:
        out.append(f"  {t} s {r}")
    if not up:
        if changes:
            raise ValueError("GPIO2 changed without the ADSP: another writer")
        return out, "no ADSP start: hypothesis untested"
    if not changes:
        return out, "ADSP up but GPIO2 unchanged: owner-firmware hypothesis not supported"
    first = changes[0][0]
    if first is None or first < up[0]:
        raise ValueError("GPIO2 changed before the ADSP was up")
    if len(changes) != 1 or not re.fullmatch(rf"gpio2 changed {EXPECTED} raw=\d+", changes[0][1]):
        return out, "GPIO2 changed to an unreviewed state: stop and review, no admission"
    if len(after) != 2:
        raise ValueError("need two after-change codes")
    if not all(LOW <= c <= HIGH for c in after):
        return out, "bias removed but codes outside 5511-11088: investigate"
    return out, "supports owner-firmware configuration: bias removed by the ADSP, codes in 5511-11088"


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        sys.exit("usage: phase8-adsp-result.py SAVED_LOG")
    try:
        lines, verdict = inspect(Path(sys.argv[1]).read_text(errors="replace").splitlines())
    except ValueError as error:
        sys.exit(f"INCONCLUSIVE: {error}")
    print("\n".join(lines))
    print(verdict)
    print("Evidence summary only. Thermal trend, peers and clearance are separate. No KMS clearance.")
