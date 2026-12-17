// SPDX-License-Identifier: GPL-2.0-only
// Read-only bootstrap binding. Reuse the exact r6 parser and six-LUN check.
#define main inspect_all
#include "../../kernel/phase9/inspect.c"
#undef main
#include <sys/sysmacros.h>
#include "target.h"

static int bound(const struct part *parts)
{
	const struct part *p = parts + 26;
	return !memcmp(p->guid, expected_uuid, 16) &&
		p->first == 3903744 && p->last == 61855738 &&
		parts[25].last + 1 == p->first;
}

#ifndef TARGET_TEST
static int opened(char disk, int partition, uint64_t bytes)
{
	char name[64], path[128], value[64];
	struct stat st;
	int ro, size;
	uint64_t length;
	snprintf(name, sizeof(name), "sd%c%s", disk, partition ? "27" : "");
	snprintf(path, sizeof(path), "/dev/%s", name);
	int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return -1;
	if (fstat(fd, &st) || !S_ISBLK(st.st_mode) ||
	    ioctl(fd, BLKROGET, &ro) || ro != 1 ||
	    ioctl(fd, BLKSSZGET, &size) || size != sector ||
	    ioctl(fd, BLKGETSIZE64, &length) || length != bytes)
		goto fail;
	snprintf(path, sizeof(path), "/sys/class/block/%s/dev", name);
	snprintf(value, sizeof(value), "%u:%u\n", major(st.st_rdev), minor(st.st_rdev));
	FILE *f = fopen(path, "r");
	if (!f)
		goto fail;
	int ok = fgets(name, sizeof(name), f) && !strcmp(name, value);
	fclose(f);
	if (ok)
		return fd;
fail:
	close(fd);
	return -1;
}

int main(void)
{
	if (inspect_all())
		return 1;
	char selected = 0;
	for (char disk = 'a'; disk <= 'f'; disk++) {
		char path[128], resolved[PATH_MAX], expected[256];
		unsigned host;
		snprintf(path, sizeof(path), "/sys/class/block/sd%c", disk);
		if (!realpath(path, resolved) ||
		    sscanf(resolved, "/sys/devices/platform/soc@0/1d84000.ufshc/host%u", &host) != 1)
			return 1;
		snprintf(expected, sizeof(expected),
			 "/sys/devices/platform/soc@0/1d84000.ufshc/host%u/target%u:0:0/%u:0:0:4/block/sd%c",
			 host, host, host, disk);
		if (strcmp(expected, resolved))
			continue;
		snprintf(path, sizeof(path), "/sys/class/block/sd%c27", disk);
		size_t n = strlen(expected);
		snprintf(expected+n, sizeof(expected)-n, "/sd%c27", disk);
		if (selected || !realpath(path, resolved) || strcmp(expected, resolved) ||
		    !sysvalue(disk, 27, "partition", 27) || !sysvalue(disk, 27, "ro", 1) ||
		    !sysvalue(disk, 27, "start", 31229952) || !sysvalue(disk, 27, "size", 463615960))
			return 1;
		const uint64_t capacity = 253361127424ULL;
		int fd = opened(disk, 0, capacity), part = opened(disk, 1, 237371371520ULL);
		struct part parts[maxparts] = {0};
		if (fd < 0 || part < 0 || !tables(fd, capacity, parts) ||
		    !matches('e', capacity, parts) || !bound(parts))
			return 1;
		close(fd);
		close(part);
		selected = disk;
	}
	if (!selected)
		return 1;
	// Private PID 1 pipe only. No path is taken from the label or command line.
	printf("/dev/sd%c27\n", selected);
	return 0;
}
#else
#include <assert.h>
int main(void)
{
	struct part parts[maxparts] = {0};
	struct part *p = parts + 26;
	memcpy(p->guid, expected_uuid, 16);
	p->first = 3903744;
	p->last = 61855738;
	parts[25].last = 3903743;
	assert(bound(parts));
	for (int i = 0; i < 16; i++) {
		p->guid[i] ^= 1;
		assert(!bound(parts));
		p->guid[i] ^= 1;
	}
	p->first++;
	assert(!bound(parts));
	p->first--;
	p->last--;
	assert(!bound(parts));
	p->last++;
	parts[25].last--;
	assert(!bound(parts));
	puts("PASS private UUID, both LBA boundaries and super adjacency");
}
#endif
