#!/usr/bin/env python3
# Usage: chromatix_lsc.py com.qti.tuned.<module>.bin <name>  > shading.toml (braun [[shading]] blocks)
"""Lens shading from a Chromatix tuned .bin: three CCT sets of R, Gr, Gb, B
17x13 float grids, each set after its [start, end] kelvin trigger."""
import struct, sys
b = open(sys.argv[1], 'rb').read(); n = len(b) // 4
f = struct.unpack_from('<%df' % n, b, 0)
i, grids = 0, []
while i < n - 221:
    g = f[i:i + 221]
    if all(0.99 < x < 10 for x in g) and g[0] > g[110] * 1.3:
        grids.append(i); i += 221
    else:
        i += 1
assert len(grids) >= 12, len(grids)
grids = grids[:12]  # the colour-temperature sets come first
sets = []
for s in range(3):
    first = grids[s * 4]
    assert all(grids[s * 4 + k] == first + 221 * k for k in range(4))
    lo, hi = f[first - 2], f[first - 1]
    assert 1500 <= lo < hi <= 12000, (lo, hi)
    mid = 1e6 / ((1e6 / lo + 1e6 / min(hi, 6500.0)) / 2)
    r, gr, gb, bl = (f[first + 221 * k: first + 221 * (k + 1)] for k in range(4))
    sets.append((round(mid / 100) * 100, lo, hi, r, [(a + c) / 2 for a, c in zip(gr, gb)], bl))
fmt = lambda v: '[' + ', '.join('%.4f' % x for x in v) + ']'
out = ['', '# Lens shading from the stock Chromatix tuning (%s): its three' % sys.argv[2],
       '# trigger sets, R, the mean of Gr and Gb, and B, 17 x 13 in sensor order.']
for ct, lo, hi, r, g, bl in sets:
    out += ['', '[[shading]]  # stock %d-%d K' % (lo, hi), 'ct = %.1f' % ct,
            'red = ' + fmt(r), 'green = ' + fmt(g), 'blue = ' + fmt(bl)]
print('\n'.join(out))
