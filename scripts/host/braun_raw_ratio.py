#!/usr/bin/env python3
"""R/G and B/G of the middle of a braun raw frame (packed RAW10), over black."""
import sys, re
notes = open(sys.argv[1] + '.txt').read()
num = lambda k: float(re.search(k + r'\D*?([-\d.]+)', notes).group(1))
w, h, stride, black = int(num('width')), int(num('height')), int(num('stride')), num('black')
order = re.search(r'(RGGB|GRBG|GBRG|BGGR)', notes, re.I).group(1).upper()
raw = open(sys.argv[1] + '.raw', 'rb').read()
def px(x, y):
    o = y * stride + (x // 4) * 5
    return ((raw[o + x % 4] << 2) | ((raw[o + 4] >> (2 * (x % 4))) & 3)) - black
sums = {'R': 0.0, 'G': 0.0, 'B': 0.0}; n = {'R': 0, 'G': 0, 'B': 0}; clip = 0
x0, x1, y0, y1 = int(w * .4) & ~1, int(w * .6) & ~1, int(h * .4) & ~1, int(h * .6) & ~1
for y in range(y0, y1, 2):
    for x in range(x0, x1, 2):
        cell = [(order[dy * 2 + dx], px(x + dx, y + dy)) for dy in (0, 1) for dx in (0, 1)]
        if max(v for _, v in cell) + black > 950:
            clip += 1; continue
        for c, v in cell:
            sums[c] += v; n[c] += 1
R, G, B = (sums[c] / n[c] for c in 'RGB')
print('%s %dx%d black %g: R %.1f G %.1f B %.1f  rg %.4f bg %.4f  clipped cells %d' % (order, w, h, black, R, G, B, R / G, B / G, clip))
