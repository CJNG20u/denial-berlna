/* SPDX-License-Identifier: GPL-2.0+ */
/*
 * Pure range helpers for the denial-berlna diagnostic framebuffer beacon.
 *
 * Kept free of U-Boot headers so tests/test-berlna-fb.py can compile and
 * exercise the same logic on the host.
 */
#ifndef __BERLNA_FB_H__
#define __BERLNA_FB_H__

struct berlna_fb_range {
	unsigned long long base;
	unsigned long long size;
};

/* Intersect two [base, base+size) ranges; reject zero/overflow/empty. */
static inline int berlna_fb_intersect(unsigned long long a_base,
				      unsigned long long a_size,
				      unsigned long long b_base,
				      unsigned long long b_size,
				      unsigned long long *out_base,
				      unsigned long long *out_size)
{
	unsigned long long a_end, b_end, lo, hi;

	if (!a_size || !b_size)
		return 0;
	if (a_size > ~0ULL - a_base || b_size > ~0ULL - b_base)
		return 0;
	a_end = a_base + a_size;
	b_end = b_base + b_size;
	lo = a_base > b_base ? a_base : b_base;
	hi = a_end < b_end ? a_end : b_end;
	if (lo >= hi)
		return 0;
	*out_base = lo;
	*out_size = hi - lo;
	return 1;
}

/*
 * Return nonzero only when [base, base+size) is non-empty, does not
 * overflow, lies wholly inside one bank, and overlaps no avoid range.
 */
static inline int berlna_fb_range_ok(unsigned long long base,
				     unsigned long long size,
				     const struct berlna_fb_range *banks,
				     int bank_count,
				     const struct berlna_fb_range *avoid,
				     int avoid_count)
{
	unsigned long long end;
	int i, contained = 0;

	if (!size || size > ~0ULL - base)
		return 0;
	end = base + size;

	for (i = 0; i < bank_count; i++) {
		unsigned long long bank_end;

		if (!banks[i].size ||
		    banks[i].size > ~0ULL - banks[i].base)
			continue;
		bank_end = banks[i].base + banks[i].size;
		if (base >= banks[i].base && end <= bank_end) {
			contained = 1;
			break;
		}
	}
	if (!contained)
		return 0;

	for (i = 0; i < avoid_count; i++) {
		unsigned long long avoid_end;

		if (!avoid[i].size)
			continue;
		if (avoid[i].size > ~0ULL - avoid[i].base)
			return 0;
		avoid_end = avoid[i].base + avoid[i].size;
		if (base < avoid_end && avoid[i].base < end)
			return 0;
	}

	return 1;
}

#endif /* __BERLNA_FB_H__ */
