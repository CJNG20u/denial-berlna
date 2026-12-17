// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include "../kernel/phase9/discovery.h"

int main(void)
{
	unsigned int op, action, len, allowed = 0, queries = 0;

	for (op = 0; op < 256; op++) {
		for (action = 0; action < 256; action++) {
			for (len = 0; len <= 32; len++) {
				/* Outbound and bidirectional requests have both flags clear. */
				assert(!berlna_discovery_cdb(op, action, len, 0, 0));
				assert(berlna_discovery_cdb(op, action, len, 0, 1) ==
				       (op == 0 && len == 6));
				allowed += berlna_discovery_cdb(op, action, len, 1, 0);
			}
			queries += berlna_discovery_query(op, action, 0, 0);
			assert(!berlna_discovery_query(6, action, 1, 0));
			assert(!berlna_discovery_query(6, action, 0, 1));
		}
	}
	assert(allowed == 10 * 256 + 1);
	assert(queries == 3 * 256 + 1);
	assert(berlna_discovery_cdb(0x88, 0, 16, 1, 0));
	assert(berlna_discovery_cdb(0x9e, 0x10, 16, 1, 0));
	assert(!berlna_discovery_cdb(0x42, 0, 10, 1, 0)); /* UNMAP */
	assert(!berlna_discovery_cdb(0x8a, 0, 16, 1, 0)); /* WRITE(16) */
	assert(!berlna_discovery_query(4, 1, 0, 0)); /* WRITE_ATTR */
	assert(!berlna_discovery_query(4, 15, 0, 0)); /* RTC SECONDS_PASSED */
	for (unsigned int idn = 14; idn <= 16; idn++)
		assert(!berlna_discovery_query(6, idn, 0, 0)); /* WriteBooster */
	unsigned char cdb[] = {0x1b, 0, 0, 0, 0x30, 0};
	for (unsigned int mask = 0; mask < 64; mask++)
		assert(berlna_powerdown(cdb, 6, mask&1, mask&2, mask&4, mask&8,
				       mask&16, mask&32) == (mask == 63));
	for (unsigned int j = 0; j < sizeof(cdb); j++) {
		for (unsigned int bit = 1; bit < 256; bit *= 2) {
			cdb[j] ^= bit;
			assert(!berlna_powerdown(cdb, 6, 1, 1, 1, 1, 1, 1));
			cdb[j] ^= bit;
		}
	}
	puts("PASS discovery CDB and query predicates");
}
