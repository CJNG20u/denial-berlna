#!/usr/bin/env python3
"""Colour matrices from a Chromatix tuned .bin: the first run of 3x3 float
matrices (rows summing to 1) each led by its [start, end] kelvin trigger."""
import struct, sys, math
b = open(sys.argv[1], 'rb').read(); n = len(b) // 4
f = struct.unpack_from('<%df' % n, b, 0)
found = []
for i in range(2, n - 9):
    m = f[i:i + 9]
    if any(math.isnan(x) or abs(x) > 4 for x in m): continue
    if all(abs(sum(m[r*3:r*3+3]) - 1) < 0.02 for r in range(3)) and all(1.0 < m[r*4] < 3.5 for r in range(3)):
        lo, hi = f[i - 2], f[i - 1]
        if 1500 <= lo < hi <= 12000: found.append((lo, hi, m))
# the first set, warm to cool, with no repeated trigger
out, seen = [], set()
for lo, hi, m in found:
    if (lo, hi) in seen: break
    seen.add((lo, hi)); out.append((lo, hi, m))
assert len(out) >= 3, out
print('\n# Colour matrices from the stock Chromatix tuning (%s).' % sys.argv[2])
for lo, hi, m in out:
    ct = 1e6 / ((1e6 / lo + 1e6 / min(hi, 8000.0)) / 2)
    print('\n[[ccm]]  # stock %d-%d K\nct = %.1f\nm = [%s]' % (lo, hi, round(ct / 100) * 100, ', '.join('%.4f' % x for x in m)))
