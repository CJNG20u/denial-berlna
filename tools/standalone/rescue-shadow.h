// SPDX-License-Identifier: GPL-2.0-only
// Read-only physical binding. Request bytes below never leave process memory.
#include <endian.h>
#include "write-window.h"

struct held_target {
	int disk, part;
	uint64_t seq;
	char letter;
};

static int same_media(struct held_target *h)
{
	uint64_t parent, child;
	int ro;
	return !ioctl(h->disk, BLKGETDISKSEQ, &parent) && parent && parent == h->seq &&
		!ioctl(h->part, BLKGETDISKSEQ, &child) && child == parent &&
		!ioctl(h->disk, BLKROGET, &ro) && ro == 1 &&
		!ioctl(h->part, BLKROGET, &ro) && ro == 1;
}

static int unit_field(char disk, const char *field, const char *expected)
{
	char path[160], value[64];
	snprintf(path, sizeof(path), "/sys/class/block/sd%c/device/unit_descriptor/%s",
		 disk, field);
	FILE *f = fopen(path, "r");
	if (!f)
		return 0;
	int ok = fgets(value, sizeof(value), f) && !strcmp(value, expected);
	fclose(f);
	return ok;
}

static int descriptor(struct held_target *h, uint64_t capacity)
{
	char count[32];
	snprintf(count, sizeof(count), "0x%016llX\n", (unsigned long long)(capacity / sector));
	return unit_field(h->letter, "logical_block_size", "0x0C\n") &&
		unit_field(h->letter, "logical_block_count", count) &&
		unit_field(h->letter, "lun_write_protect", "0x00\n");
}

static int model(const struct media_binding *m, uint64_t offset, uint32_t blocks)
{
	uint8_t cdb[16] = {0x8a};
	uint64_t start = htobe64(offset);
	uint32_t count = htobe32(blocks);
	memcpy(cdb+2, &start, sizeof(start));
	memcpy(cdb+10, &count, sizeof(count));
	return userdata_transfer(m, cdb, sizeof(cdb), 1, blocks * (uint64_t)sector);
}

static int shadow(struct held_target *h)
{
	struct media_binding m = { .lun = 4 };
	uint64_t size;
	int block;
	if (!same_media(h) || !same_media(h+1) || h[0].seq == h[1].seq ||
	    !descriptor(h, 1258291200ULL) || !descriptor(h+1, 253361127424ULL) ||
	    ioctl(h[1].disk, BLKGETSIZE64, &m.capacity_bytes) ||
	    ioctl(h[1].part, BLKGETSIZE64, &size) ||
	    ioctl(h[1].part, BLKSSZGET, &block) || size != 237371371520ULL || block != sector)
		return 0;
	m.block_size = block;
	m.live_match = 1;
	const uint64_t first = 3903744, limit = first + size / sector;
	for (uint64_t pos = first; pos < limit;) {
		uint32_t n = limit - pos < 1024 ? limit - pos : 1024;
		if (!model(&m, pos, n))
			return 0;
		pos += n;
	}
	if (model(&m, first-1, 2) || model(&m, limit-1, 2) ||
	    model(&m, limit, 1) || model(&m, first, 0))
		return 0;
	m.lun = 3;
	if (model(&m, first, 1))
		return 0;
	m.lun = 4;
	m.live_match = 0;
	return !model(&m, first, 1) && same_media(h) && same_media(h+1);
}
