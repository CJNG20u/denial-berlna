#!/usr/bin/env python3
"""Compare two early 34b codes in a saved log. No device access or clearance."""
import re
import sys
from pathlib import Path

BASE = 3349
LOW, HIGH = 7129, 7304  # Estimated from prior Android A/B/A2, not admission limits.


def inspect(lines):
    records = [line.partition("BERLNA-ADC ")[2] for line in lines if "BERLNA-ADC " in line]
    gpio = [line for line in records if line.startswith("gpio2 ")]
    expected = ["gpio2 type=10 subtype=11 mode=00 pull=04 enable=80",
                "gpio2 verified sid=03 mode=00 pull=05 enable=80"]
    samples = [line for line in records if line.startswith("channel=34b ")]
    if len(samples) != 2:
        raise ValueError("need exactly two 34b attempts")
    values = []
    for i, line in enumerate(samples, 1):
        match = re.fullmatch(rf"channel=34b attempt={i} status=01 raw=([1-9][0-9]{{0,4}})", line)
        if not match or int(match[1]) >= 16384:
            raise ValueError("invalid status, order or code")
        values.append(int(match[1]))
    for i, code in enumerate(values, 1):
        distance = max(LOW - code, 0, code - HIGH)
        print(f"34b attempt {i} raw={code} delta={code - BASE:+} distance_to_stock_estimate={distance}")
    if gpio != expected or records.index(gpio[1]) > records.index(samples[0]):
        raise ValueError("missing or conflicting GPIO2 evidence before conversion")
    if any("unavailable" in line or " rc=" in line for line in records):
        raise ValueError("ADC diagnostic error")
    if any(not 5511 <= code <= 11088 for code in values):
        raise ValueError("outside the raw admission interval")
    if all(LOW <= code <= HIGH for code in values):
        return "both codes inside the Android estimate"
    if any(code > HIGH for code in values):
        return "above the Android estimate on at least one sample, investigate overshoot"
    return "both closer to the estimate, incomplete agreement"


if __name__ == "__main__":
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        sys.exit("usage: phase8-gpio-result.py SAVED_LOG")
    try:
        print(inspect(Path(sys.argv[1]).read_text(errors="replace").splitlines()))
    except ValueError as error:
        sys.exit(f"INCONCLUSIVE: {error}")
    print("Code comparison only. Review thermal trend and sensor response separately. No KMS clearance.")
