// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 6E.1 USERSPACE SIMULATION (not a kernel runtime test): the shared
 * report decoder of the 6E.1 driver, built on the host under ASan/UBSan.
 * Every 12-bit x and y is decoded and compared with the stock acceptance
 * rule (Lineage nova_0flash_mmi: x <= 1080 and y <= 2460, the stock
 * def-max-resolution) and the 6E.1 clamp onto the axis maximum (audit L1).
 * With -DNVT_6E, the same table must show the 6E defect: exactly the
 * stock edge row and column dropped.
 */
#include <stdio.h>
#include <string.h>

#include "nt36xxx_report.h"

#define LEN NVT_PACKED_REPORT_LEN
#define MAX_X 1079u
#define MAX_Y 2459u
#define SLOTS 10

static const struct nvt_report_fmt berlna = { LEN, true, true, 1000 };

static unsigned int decode(uint32_t x, uint32_t y, struct nvt_contact *c)
{
	uint8_t b[LEN + 1] = { 0 }, pressed[SLOTS] = { 0 }, sum = 0;
	uint8_t *p = &b[1];
	unsigned int i;

	p[0] = 1 << 3 | NVT_CONTACT_ENTER;
	p[1] = x >> 4;
	p[2] = y >> 4;
	p[3] = (x & 0xf) << 4 | (y & 0xf);
	p[4] = 3;
	p[5] = 40;
	for (i = 1; i < LEN; i++)
		sum += b[i];
	b[LEN] = -sum;
	if (!nvt_report_checksum_ok(b, LEN))
		return 99;
	return nvt_report_contacts(b, &berlna, SLOTS, MAX_X, MAX_Y, c, pressed);
}

int main(void)
{
	unsigned int failures = 0, kept = 0, clamped = 0, dropped = 0, edge_drops = 0;
	struct nvt_contact c[SLOTS];
	uint32_t x, y;

	for (x = 0; x < 4096; x += 1) {
		for (y = 0; y < 4096; y += (x % 97 == 0 || x >= 1076) ? 1 : 61) {
			unsigned int n = decode(x, y, c);
			int stock = x <= MAX_X + 1 && y <= MAX_Y + 1;

#ifdef NVT_6E
			if (stock && !n && (x == MAX_X + 1 || y == MAX_Y + 1)) {
				edge_drops++;
				continue;
			}
#endif
			if (n > 1 || (n == 1) != stock) {
				if (failures++ < 10)
					fprintf(stderr, "FAIL x=%u y=%u: %u contacts, stock %d\n",
						x, y, n, stock);
				continue;
			}
			if (!n) {
				dropped++;
				continue;
			}
			if (c[0].x != (x > MAX_X ? MAX_X : x) || c[0].y != (y > MAX_Y ? MAX_Y : y) ||
			    c[0].slot != 0 || c[0].major != 3 || c[0].pressure != 40) {
				if (failures++ < 10)
					fprintf(stderr, "FAIL x=%u y=%u decoded %u,%u\n",
						x, y, c[0].x, c[0].y);
				continue;
			}
			if (x > MAX_X || y > MAX_Y)
				clamped++;
			else
				kept++;
		}
	}
#ifdef NVT_6E
	if (!edge_drops || clamped) {
		fprintf(stderr, "FAIL the 6E decoder was expected to drop the stock edge\n");
		failures++;
	}
#else
	if (!clamped || edge_drops) {
		fprintf(stderr, "FAIL no edge contact was clamped\n");
		failures++;
	}
#endif
	printf("%s decoder: %u kept, %u stock-edge clamped, %u stock-edge dropped, "
	       "%u out of range dropped\n",
#ifdef NVT_6E
	       "6E",
#else
	       "6E.1",
#endif
	       kept, clamped, edge_drops, dropped);
	return failures ? 1 : 0;
}
