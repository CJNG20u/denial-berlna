#!/usr/bin/env python3
"""P8-1T-ADSP r2: summarize ownership and GPIO2 evidence in a saved log.

HOST ONLY. Reads a private saved ACM log; no device access, no clearance.

Every evidence line must carry a valid kernel stamp, and the evidence must be
in non-decreasing time in file order. Anything missing, malformed,
duplicated, contradictory or out of order makes the result INCONCLUSIVE
(exit 1). The reported lines are:
  - the arbiter's own PPID -> APID / write-EE table (cmdline dyndbg of
    _pmic_arb_read_apid_map): exactly one header on one bus, followed by one
    block of rows (no other evidence between them; unrelated kernel lines
    may interleave) in strictly increasing PPID order, distinct APIDs, and
    a later stamped line, so the block is not cut off; the 0x389 (PM7325B GPIO2) row, its
    write EE (not EE0) and which SID 3 peripherals share it. A shared write
    EE is a correlation; it does not identify the writer.
  - the kernel's manual-start line (0005), exactly once and before any up;
  - the probe-time GPIO2 signature, the pre-start 0x34b codes, the single
    "remote processor adsp is now up", and every read-only watch change with
    the two codes that followed it.
A supporting verdict needs all of that, in the order
  table, manual start, baseline, pre-start codes < up < change < after1 < after2,
with every pre-start code outside and both later codes inside 5511-11088.
Sampling can miss a transient change, so "unchanged" is not proof of absence.
No verdict here is a thermal clearance, and none authorizes KMS or graphics.
"""
import re
import sys
from pathlib import Path

GPIO2 = 0x389
BASELINE = "gpio2 type=10 subtype=11 mode=00 pull=04 enable=80"
EXPECTED = "type=10 subtype=11 mode=00 pull=05 enable=80"
LOW, HIGH = 5511, 11088  # Unchanged launcher interval for 10-40 C.
INVALID_EE = 255
STAMP = re.compile(r"K\[\s*(\d+)\.(\d{6})\] ")
HEADER = re.compile(r"\bspmi (spmi-\d+): PPID APID Write-EE IRQ-EE$")
ROW = re.compile(r"\bspmi (spmi-\d+): 0X([0-9A-F]{1,3})\s+(\d+)\s+(\d+)\s+(\d+)$")
ADC = re.compile(r"\bqcom-spmi-adc5 (\S+): BERLNA-ADC (.*)$")
MANUAL = re.compile(r"\bqcom_q6v5_pas 3700000\.remoteproc: "
                    r"BERLNA-ADSP manual start only: auto_boot=0 recovery=disabled$")
UP = re.compile(r"\bremoteproc remoteproc\d+: remote processor (\S+) is now up$")
FAIL = re.compile(r"crash detected in|handling crash|fatal error|watchdog|Boot failed|start timed out|"
                  r"failed to authenticate|Failed to load program segments|request_firmware_nowait|"
                  r"BERLNA-ADSP: TERMINAL")
ADC_FORMS = (
    re.compile(r"gpio2 type=[0-9a-f]{2} subtype=[0-9a-f]{2} mode=[0-9a-f]{2} pull=[0-9a-f]{2} enable=[0-9a-f]{2}"),
    re.compile(r"gpio2 changed type=[0-9a-f]{2} subtype=[0-9a-f]{2} mode=[0-9a-f]{2} pull=[0-9a-f]{2} "
               r"enable=[0-9a-f]{2} raw=\d+"),
    re.compile(r"gpio2 after-change raw=\d+"),
    re.compile(r"channel=[0-9a-f]{3} attempt=[12] status=[0-9a-f]{2} raw=\d+"),
    re.compile(r"(inherited|post-charge) sid=[0-9a-f]{2} dig=[0-9a-f]{2} avg=[0-9a-f]{2} mux=[0-9a-f]{2} "
               r"settle=[0-9a-f]{2}"),
)


class Evidence(ValueError):
    pass


def stamp(line):
    m = STAMP.search(line)
    if not m:
        raise Evidence(f"evidence line without a kernel stamp: {line.strip()[:100]}")
    return int(m[1]) * 1000000 + int(m[2])


def seconds(us):
    return f"{us / 1e6:.6f}"


def collect(lines):
    """Stamped evidence events in file order: (index, us, kind, match)."""
    events, seen = [], set()
    for i, line in enumerate(lines):
        line = line.rstrip("\r\n")
        for kind, rx in (("header", HEADER), ("row", ROW), ("adc", ADC), ("manual", MANUAL), ("up", UP)):
            m = rx.search(line)
            if m:
                break
        else:
            if FAIL.search(line) and ("remoteproc" in line or "adsp" in line or "BERLNA-ADSP" in line):
                raise Evidence(f"ADSP failure reported: {line.strip()[:120]}")
            continue
        us = stamp(line)
        key = (us, line[STAMP.search(line).end():])
        if key in seen:
            raise Evidence(f"duplicated evidence line at {seconds(us)} s")
        seen.add(key)
        events.append((i, us, kind, m))
    for (_, a, _, _), (i, b, _, _) in zip(events, events[1:]):
        if b < a:
            raise Evidence(f"evidence out of time order at line {i + 1} ({seconds(b)} s after {seconds(a)} s)")
    return events


def ownership(events, lines):
    headers = [e for e in events if e[2] == "header"]
    if not headers:
        raise Evidence("no ownership table (cmdline dyndbg absent or filtered)")
    if len(headers) > 1:
        raise Evidence("ownership table dumped more than once")
    bus = headers[0][3][1]
    pos = events.index(headers[0])
    block = []
    for e in events[pos + 1:]:
        if e[2] != "row":
            break
        block.append(e)
    if len([e for e in events if e[2] == "row"]) != len(block):
        raise Evidence("ownership row outside the contiguous table block")
    if not block:
        raise Evidence("ownership table has no rows")
    # Unrelated kernel lines may interleave; the block must end before the log does.
    if not any(STAMP.search(line) for line in lines[block[-1][0] + 1:]):
        raise Evidence("ownership table truncated at the end of the log")
    rows, apids, last = {}, set(), -1
    for _, _, _, m in block:
        if m[1] != bus:
            raise Evidence(f"ownership rows from {m[1]} under the {bus} header")
        ppid, apid, wee, iee = int(m[2], 16), int(m[3]), int(m[4]), int(m[5])
        if ppid <= last:
            raise Evidence(f"ownership rows not in increasing PPID order at {ppid:#x}")
        if apid in apids:
            raise Evidence(f"APID {apid} mapped to two PPIDs")
        if apid >= 512 or wee > 7 or iee not in (wee, INVALID_EE):
            raise Evidence(f"ownership row {ppid:#x} has impossible values {apid} {wee} {iee}")
        last = ppid
        apids.add(apid)
        rows[ppid] = (apid, wee, iee)
    if GPIO2 not in rows:
        raise Evidence("ownership table has no 0x389 entry")
    apid, wee, iee = rows[GPIO2]
    if wee == 0:
        raise Evidence("0x389 is mapped to EE0, contradicting the tenth-boot refusal")
    peers = sorted(p for p, r in rows.items() if p >> 8 == 3 and r[1] == wee and p != GPIO2)
    return (f"ownership: {bus} {len(rows)} rows; 0x389 apid={apid} write_ee={wee} irq_ee={iee}; "
            f"{len(peers)} other SID 3 peripherals share write_ee {wee}: " + " ".join(f"{p:#x}" for p in peers)
            + " (correlation only, not the writer's identity)")


def inspect(lines):
    events = collect(lines)
    out = [ownership(events, lines)]
    manual = [e for e in events if e[2] == "manual"]
    if len(manual) != 1:
        raise Evidence("need exactly one kernel manual-start line (0005): "
                       f"found {len(manual)}; not an r2 kernel or a repeated probe")
    adc = [e for e in events if e[2] == "adc"]
    if len({e[3][1] for e in adc}) > 1:
        raise Evidence("BERLNA-ADC lines from more than one ADC device")
    for e in adc:
        text = e[3][2]
        if " rc=" in text or "unavailable" in text or "unknown" in text:
            raise Evidence(f"ADC diagnostic or watch error: {text}")
        if not any(f.fullmatch(text) for f in ADC_FORMS):
            raise Evidence(f"malformed BERLNA-ADC line: {text}")
    base = [e for e in adc if e[3][2].startswith("gpio2 type=")]
    if len(base) != 1 or base[0][3][2] != BASELINE:
        raise Evidence("missing, repeated or unexpected probe-time GPIO2 signature")
    ups = [e for e in events if e[2] == "up"]
    if any(e[3][1] != "adsp" for e in ups):
        raise Evidence("a remote processor other than adsp came up: " + ", ".join(e[3][1] for e in ups))
    if len(ups) > 1:
        raise Evidence("ADSP came up more than once (crash or restart)")
    up = ups[0][1] if ups else None
    if up is not None and not manual[0][1] < up:
        raise Evidence("ADSP up before the kernel's manual-start line")
    if up is not None and not base[0][1] < up:
        raise Evidence("ADSP up before the probe-time GPIO2 signature")
    before = [(e[1], int(e[3][2].rpartition("=")[2])) for e in adc if e[3][2].startswith("channel=34b ")]
    changes = [e for e in adc if e[3][2].startswith("gpio2 changed ")]
    after = [e for e in adc if e[3][2].startswith("gpio2 after-change ")]
    out.append(f"adsp: {'up at %s s' % seconds(up) if up is not None else 'never up'}; "
               f"pre-start 0x34b codes {[c for _, c in before]}; {len(changes)} GPIO2 change(s); "
               f"after-change codes {[int(e[3][2].rpartition('=')[2]) for e in after]}")
    for e in changes:
        out.append(f"  {seconds(e[1])} s {e[3][2]}")
    if any(e[1] < base[0][1] for e in changes + after):
        raise Evidence("GPIO2 change reported before the probe-time signature")
    if up is None:
        if changes or after:
            raise Evidence("GPIO2 changed without the ADSP: another writer")
        return out, "no ADSP start: hypothesis untested"
    if any(e[1] <= up for e in changes + after):
        raise Evidence("GPIO2 change or after-change sample at or before the ADSP was up")
    if not changes:
        if after:
            raise Evidence("after-change samples without a change")
        return out, ("ADSP up but no GPIO2 change recorded: owner-firmware hypothesis not supported "
                     "(the watch samples only at 0x34b conversions and can miss a transient change)")
    if len(changes) > 1 or not re.fullmatch(rf"gpio2 changed {EXPECTED} raw=\d+", changes[0][3][2]):
        return out, "GPIO2 changed to an unreviewed state or more than once: stop and review, no admission"
    change = changes[0]
    if len(after) != 2:
        raise Evidence(f"need exactly two after-change codes after the change, found {len(after)}")
    if not (change[0] < after[0][0] < after[1][0] and change[1] < after[0][1] < after[1][1]):
        raise Evidence("after-change codes are not the two samples following the change")
    codes = [int(e[3][2].rpartition("=")[2]) for e in after]
    if not before or any(t >= up for t, _ in before):
        raise Evidence("need valid pre-start 0x34b codes, all before the ADSP was up")
    if any(LOW <= c <= HIGH for _, c in before):
        return out, "pre-start codes already in 5511-11088: the change cannot be credited, no supporting inference"
    if not all(LOW <= c <= HIGH for c in codes):
        return out, "bias removed but codes outside 5511-11088: investigate"
    return out, ("supports owner-firmware configuration: one change to the expected bias after the ADSP was up, "
                 "pre-start codes outside and both following codes in 5511-11088")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        sys.exit("usage: phase8-adsp-result.py SAVED_LOG")
    try:
        lines, verdict = inspect(Path(sys.argv[1]).read_text(errors="replace").splitlines())
    except Evidence as error:
        sys.exit(f"INCONCLUSIVE: {error}")
    print("\n".join(lines))
    print(verdict)
    print("Evidence summary only. Thermal trend, peers and clearance are separate. No KMS or graphics clearance.")
