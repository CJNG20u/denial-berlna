#!/usr/bin/env bash
source "$(dirname "$0")/../scripts/lib.sh"
assert_no_device_ops
cd "$REPO_ROOT"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp kernel/phase8/berlna-adc-diag.h "$work/"
patch -s --batch --fuzz=0 -d "$work" -p1 <kernel/phase8/0003-berlna-gpio2.patch
cc -std=c11 -Wall -Wextra -Werror -I"$work" -Ikernel/phase8 tests/phase8-gpio.c -o "$work/probe"
"$work/probe"
python3 -I -B - <<'PY'
from contextlib import redirect_stdout
from io import StringIO
import runpy
inspect = runpy.run_path("scripts/host/phase8-gpio-result.py")["inspect"]
before = "BERLNA-ADC gpio2 type=10 subtype=11 mode=00 pull=04 enable=80"
after = "BERLNA-ADC gpio2 verified sid=03 mode=00 pull=05 enable=80"
def sample(i, code):
    return f"BERLNA-ADC channel=34b attempt={i} status=01 raw={code}"
a, b = sample(1, 7129), sample(2, 7304)
with redirect_stdout(StringIO()):
    assert "inside" in inspect([before, after, a, b])
    assert "closer" in inspect([before, after, sample(1, 6500), b])
    assert "overshoot" in inspect([before, after, a, sample(2, 8200)])
    for records in ([before, a, b], [before, a, after, b], [before, after, b, a],
                    [before, after, sample(1, 3349), b], [before, after, a, a, b],
                    [before, after, a, b, "BERLNA-ADC post-charge config unavailable rc=-5"]):
        try:
            inspect(records)
        except ValueError:
            continue
        raise AssertionError("accepted conflicting evidence")
print("PASS 9 saved-log comparison cases")
PY
