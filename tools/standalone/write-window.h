// SPDX-License-Identifier: GPL-2.0-only
// Offline transport-policy model only. No command submission or gate opener.
// Future enforcement must derive the UFS LUN and transfer length in the driver
// and invalidate the binding on reset, revalidation, timeout and media change.
#ifdef __KERNEL__
#include <linux/types.h>
#else
#include <stdint.h>
#endif

struct media_binding {
	uint64_t capacity_bytes;
	uint32_t block_size;
	unsigned int lun;
	int live_match;
};

static inline uint64_t big_endian_field(const uint8_t *field, unsigned int length)
{
	uint64_t result = 0;
	while (length--)
		result = (result << 8) | *field++;
	return result;
}

static inline int userdata_transfer(const struct media_binding *m,
				    const uint8_t *cdb, unsigned int len,
				    int outbound_only, uint64_t payload_bytes)
{
	const uint64_t first = 3903744, limit = 61855739;
	uint64_t start, blocks;
	if (!m || !cdb || m->live_match != 1 || m->lun != 4 ||
	    m->capacity_bytes != 253361127424ULL || m->block_size != 4096 ||
	    outbound_only != 1 || (len != 10 && len != 16))
		return 0;
	// Only plain or FUA data writes, no protection, group or control flags.
	if ((cdb[1] & ~8U) || cdb[len-1])
		return 0;
	if (len == 10 && cdb[0] == 0x2a && !cdb[6]) {
		start = big_endian_field(cdb + 2, 4);
		blocks = big_endian_field(cdb + 7, 2);
	} else if (len == 16 && cdb[0] == 0x8a && !cdb[14]) {
		start = big_endian_field(cdb + 2, 8);
		blocks = big_endian_field(cdb + 10, 4);
	} else {
		return 0;
	}
	return start >= first && start < limit && blocks && blocks <= limit - start &&
	       payload_bytes == blocks * 4096ULL;
}
