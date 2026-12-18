// SPDX-License-Identifier: GPL-2.0-only
// Read-only UFS inventory. No partition data, GUIDs or device identities logged.
// Build only on little-endian hosts. The supported GPT layout is deliberately narrow.
#define _GNU_SOURCE
#include <fcntl.h>
#include <limits.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error little endian required
#endif
enum { sector = 4096, maxparts = 128 };
struct part {
	unsigned char type[16], guid[16];
	uint64_t first, last, attr;
	uint16_t name[36];
};
struct header {
	char sig[8];
	uint32_t revision, len, crc, reserved;
	uint64_t current, other, first, last;
	unsigned char disk[16];
	uint64_t start;
	uint32_t count, width, table_crc;
};
_Static_assert(sizeof(struct part) == 128 && __builtin_offsetof(struct header, table_crc) == 88,
	       "GPT layout");

static uint32_t crc32(const void *buf, size_t len)
{
	const unsigned char *b = buf;
	uint32_t c = ~0U;
	while (len--) {
		c ^= *b++;
		for (int i = 0; i < 8; ++i)
			c = (c >> 1) ^ ((c & 1) ? 0xedb88320U : 0);
	}
	return ~c;
}

/* Only fixed labels and bounded ordinals may reach the diagnostic console. */
static const char *stage = "unknown";
static unsigned slot;
static char placement[112];
static uint64_t inspected_bytes;
static unsigned entry_count, used_entries, unused_entries, partial_unused_entries;

enum {
	ENTRY_BAD_UNIQUE_GUID = 1U << 0,
	ENTRY_BAD_REVERSED_RANGE = 1U << 1,
	ENTRY_BAD_USABLE_RANGE = 1U << 2,
	ENTRY_CONFLICT_GUID = 1U << 0,
	ENTRY_CONFLICT_OVERLAP = 1U << 1,
};

static int unused_entry(const struct part *p)
{
	/* UEFI 2.10 §5.3.3 Table 5.6: a zero PartitionTypeGUID is unused. */
	return !memcmp(p->type, (char[16]){0}, 16);
}

static int reject(const char *why, unsigned index)
{
	stage = why;
	slot = index;
	return 0;
}

static int header_ok(int fd, struct header *h, uint64_t at, uint64_t other)
{
	if (pread(fd, h, 92, at * sector) != 92)
		return reject("header-read", at == 1 ? 1 : 2);
	unsigned copy = at == 1 ? 1 : 2;
	uint32_t saved = h->crc;
	h->crc = 0;
	if (memcmp(h->sig, "EFI PART", 8) || h->revision != 0x10000 ||
	    h->len != 92 || h->reserved || h->current != at || h->other != other)
		return reject("header-layout", copy);
	if (!h->count || h->count > maxparts || h->width != sizeof(struct part))
		return reject("entry-format", copy);
	if (!memcmp(h->disk, (char[16]){0}, 16))
		return reject("disk-guid", copy);
	return crc32(h, 92) == saved || reject("header-crc", copy);
}

static int tables(int fd, uint64_t bytes, struct part *parts)
{
	struct header a, b;
	struct part mirror[maxparts];
	inspected_bytes = bytes;
	entry_count = used_entries = unused_entries = partial_unused_entries = 0;
	placement[0] = '\0';
	if (bytes < 12 * sector || bytes % sector || bytes > (1ULL << 40))
		return reject("capacity", 0);
	uint64_t end = bytes / sector - 1;
	if (!header_ok(fd, &a, 1, end) || !header_ok(fd, &b, end, 1))
		return 0;
	ssize_t n = a.count * sizeof(*parts);
	uint64_t blocks = (n + sector - 1) / sector;
	if (memcmp(a.disk, b.disk, 16) || a.first != b.first || a.last != b.last ||
	    a.first > a.last || a.count != b.count || a.table_crc != b.table_crc)
		return reject("header-pair", 0);
	/* Never search for a table. Follow only the CRC-checked header LBAs.
	 * Require 16 KiB reserved at each end. Limit reads to the first
	 * and last 32 sectors, outside the usable range and the headers.
	 * Check bounds before subtraction or conversion to byte offsets. */
	const char *why = NULL;
	if (a.first < 6 || a.last >= end - 4)
		why = "reserved-space";
	else if (a.start < 2 || a.start > 32 - blocks || a.start > a.first - blocks)
		why = "primary-location";
	else if (b.start <= a.last || b.start > end - blocks ||
		 (end >= 32 && b.start <= end - 32))
		why = "backup-location";
	if (why) {
		/* 33 means outside the diagnostic window, including invalid LBAs. */
		snprintf(placement, sizeof(placement),
			 " entries=%u primary=%u first=%u last-gap=%u backup-gap=%u",
			 a.count, a.start <= 32 ? (unsigned)a.start : 33,
			 a.first <= 32 ? (unsigned)a.first : 33,
			 a.last <= end && end - a.last <= 32 ? (unsigned)(end - a.last) : 33,
			 b.start <= end && end - b.start <= 32 ? (unsigned)(end - b.start) : 33);
		return reject(why, 0);
	}
	if (pread(fd, parts, n, a.start * sector) != n ||
	    pread(fd, mirror, n, b.start * sector) != n)
		return reject("table-read", 0);
	if (memcmp(parts, mirror, n))
		return reject("table-pair", 0);
	if (crc32(parts, n) != a.table_crc)
		return reject("table-crc", 0);
	entry_count = a.count;
	/* Summarize unused slots in memory; do not emit their bytes or identities. */
	for (unsigned i = 0; i < a.count; i++) {
		struct part *p = parts + i;
		if (unused_entry(p)) {
			unused_entries++;
			if (memcmp(p, &(struct part){0}, sizeof(*p)))
				partial_unused_entries++;
			continue;
		}
		used_entries++;
	}
	for (unsigned i = 0; i < a.count; i++) {
		struct part *p = parts + i;
		if (unused_entry(p))
			continue;
		unsigned checks = 0;
		if (!memcmp(p->guid, (char[16]){0}, 16))
			checks |= ENTRY_BAD_UNIQUE_GUID;
		if (p->first > p->last)
			checks |= ENTRY_BAD_REVERSED_RANGE;
		if (p->first < a.first || p->last > a.last)
			checks |= ENTRY_BAD_USABLE_RANGE;
		if (checks) {
			const char *why = checks & ENTRY_BAD_UNIQUE_GUID ? "entry-unique-guid" :
					  checks & ENTRY_BAD_REVERSED_RANGE ? "entry-range-order" :
					  "entry-outside-usable";
			snprintf(placement, sizeof(placement),
				 " checks=0x%02x entries=%u used=%u unused=%u unused-partial=%u",
				 checks, entry_count, used_entries, unused_entries,
				 partial_unused_entries);
			return reject(why, i+1);
		}
		unsigned conflicts = 0;
		for (unsigned j = 0; j < i; j++) {
			struct part *q = parts + j;
			if (unused_entry(q))
				continue;
			if (!memcmp(p->guid, q->guid, 16))
				conflicts |= ENTRY_CONFLICT_GUID;
			if (p->first <= q->last && p->last >= q->first)
				conflicts |= ENTRY_CONFLICT_OVERLAP;
		}
		if (conflicts) {
			const char *why = conflicts == ENTRY_CONFLICT_GUID ? "entry-duplicate-guid" :
					  conflicts == ENTRY_CONFLICT_OVERLAP ? "entry-overlap" :
					  "entry-guid-and-overlap";
			snprintf(placement, sizeof(placement),
				 " conflicts=0x%02x entries=%u used=%u unused=%u unused-partial=%u",
				 conflicts, entry_count, used_entries, unused_entries,
				 partial_unused_entries);
			return reject(why, i+1);
		}
	}
	return 1;
}

struct entry { char disk; int index; const char *name; uint64_t bytes; };
#include "inventory.h"

static int matches(char disk, uint64_t bytes, const struct part *parts)
{
	int present = 0, expected = 0, capacity = 0;
	for (int i = 0; i < maxparts; i++)
		present += !unused_entry(&parts[i]);
	for (size_t i = 0; i < sizeof(reference) / sizeof(*reference); i++) {
		const struct entry *e = &reference[i];
		if (disk != e->disk)
			continue;
		if (!e->index) {
			capacity = e->bytes == bytes;
			continue;
		}
		expected++;
		const struct part *p = &parts[e->index - 1];
		if (unused_entry(p) || !p->first ||
		    (p->last - p->first + 1) * sector != e->bytes)
			return reject("partition-size", e->index);
		size_t len = strlen(e->name);
		for (size_t j = 0; j < 36; j++)
			if (p->name[j] != (j < len ? e->name[j] : 0))
				return reject("partition-label", e->index);
	}
	return (capacity && expected == present) || reject("partition-count", 0);
}

#ifdef FIXTURE
int main(int argc, char **argv)
{
	struct part parts[maxparts] = {0};
	struct stat st;
	char disk = 'e';
	if (argc == 3 && argv[2][0] >= 'a' && argv[2][0] <= 'f' && !argv[2][1])
		disk = argv[2][0];
	int fd = argc >= 2 ? open(argv[1], O_RDONLY | O_NOFOLLOW) : -1;
	int ok = fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode);
	if (ok)
		ok = tables(fd, st.st_size, parts) && matches(disk, st.st_size, parts);
	if (!ok) {
#ifdef FIXTURE_DIAGNOSTICS
		printf("stage=%s index=%u bytes=%llu%s\n", stage, slot,
		       (unsigned long long)inspected_bytes, placement);
#else
		puts(stage);
#endif
	}
	if (fd >= 0)
		close(fd);
	return !ok;
}
#else
static int sysvalue(char letter, int number, const char *field, uint64_t value)
{
	char path[128], text[64], expected[64];
	snprintf(path, sizeof(path), "/sys/class/block/sd%c%d/%s", letter, number, field);
	snprintf(expected, sizeof(expected), "%llu\n", (unsigned long long)value);
	FILE *f = fopen(path, "r");
	if (!f)
		return 0;
	int ok = fgets(text, sizeof(text), f) && !strcmp(text, expected);
	fclose(f);
	return ok;
}

static int expected_ro(char letter, int partition)
{
#ifdef INSTALL_BIND
	/* Installer image: only LUN 4 (reference disk e) is writable at the
	 * block layer; every other disk/partition stays read-only. */
	(void)partition;
	return letter == 'e' ? 0 : 1;
#else
	(void)letter;
	(void)partition;
	return 1;
#endif
}

static int inspect(char letter, unsigned *seen, uint64_t *offset)
{
	char node[] = "/dev/sda", sys[] = "/sys/class/block/sda", path[PATH_MAX];
	inspected_bytes = 0;
	placement[0] = '\0';
	node[sizeof(node)-2] = sys[sizeof(sys)-2] = letter;
	if (!realpath(sys, path))
		return reject("sysfs-path", 0);
	if (!strstr(path, "/1d84000.ufshc/"))
		return reject("transport", 0);
	int fd = open(node, O_RDONLY | O_NOFOLLOW | O_CLOEXEC), ro, block;
	uint64_t bytes;
	struct stat st;
	struct part parts[maxparts] = {0};
	if (fd < 0 || fstat(fd, &st) || !S_ISBLK(st.st_mode))
		return reject("block-node", 0);
	if (ioctl(fd, BLKROGET, &ro) || ro != expected_ro(letter, 0))
		return reject("read-only", 0);
	if (ioctl(fd, BLKSSZGET, &block) || block != sector)
		return reject("logical-sector", 0);
	if (ioctl(fd, BLKGETSIZE64, &bytes))
		return reject("disk-size", 0);
	if (!tables(fd, bytes, parts))
		return 0;
	close(fd);
	/* Compare only like-sized references. Preserve each mismatch when
	 * two LUNs have equal capacity but different partition maps. */
	char reasons[192] = {0};
	for (char d = 'a'; d <= 'f'; d++) {
		int candidate = 0;
		for (size_t j = 0; j < sizeof(reference)/sizeof(*reference); j++)
			if (reference[j].disk == d && !reference[j].index && reference[j].bytes == bytes)
				candidate = 1;
		if (!candidate)
			continue;
		if (!matches(d, bytes, parts)) {
			size_t n = strlen(reasons);
			snprintf(reasons+n, sizeof(reasons)-n, " %c=%s-%u", d, stage, slot);
			continue;
		}
		unsigned bit = 1U << (d - 'a');
		if (*seen & bit)
			return reject("duplicate-lun", 0);
		*seen |= bit;
		for (int i = 0; i < maxparts; i++) {
			const struct part *p = &parts[i];
			if (unused_entry(p))
				continue;
			if (!sysvalue(letter, i+1, "ro", expected_ro(letter, i+1)))
				return reject("partition-ro", i+1);
			if (!sysvalue(letter, i+1, "start", p->first * 8))
				return reject("partition-start", i+1);
			if (!sysvalue(letter, i+1, "size", (p->last - p->first + 1) * 8))
				return reject("sysfs-size", i+1);
		}
		if (d == 'e')
			*offset = parts[26].first * sector;
		return 1;
	}
	printf("reference%s ", reasons);
	return reject("no-match", 0);
}

int main(void)
{
	unsigned seen = 0;
	uint64_t offset = 0;
	for (char d = 'a'; d <= 'f'; d++)
		if (!inspect(d, &seen, &offset)) {
			printf("lun=%c bytes=%llu stage=%s index=%u%s\n", d,
			       (unsigned long long)inspected_bytes, stage, slot, placement);
			return 1;
		}
	if (seen != 63 || !offset || !access("/sys/class/block/sdg", F_OK)) {
		puts("stage=lun-set");
		return 1;
	}
	printf("6 LUNs 77 partitions RO dual-GPT match userdata_offset=%llu\n",
	       (unsigned long long)offset);
	return 0;
}
#endif
