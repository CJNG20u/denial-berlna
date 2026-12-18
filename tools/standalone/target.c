// SPDX-License-Identifier: GPL-2.0-only
// Read-only bootstrap binding. Reuse the exact r6 parser and six-LUN check.
#define main inspect_all
#include "../../kernel/phase9/inspect.c"
#undef main
#include <sys/sysmacros.h>
#include <sys/mount.h>
#include "target.h"
#ifdef PHONEWAVE_ROOT
#include "sha256.h"
#ifndef INSTALL_BIND
#error "installed root requires full writable binding checks"
#endif

static int phonewave_root(int boot, int data)
{
	uint64_t seq, again;
	unsigned char buf[65536], digest[32];
	struct sha256_state hash;
	char source[64];

	/* Only inspect immutable fields. First boot grows this filesystem. */
	if (ioctl(data, BLKGETDISKSEQ, &seq) || !seq ||
	    pread(data, buf, 1024, 1024) != 1024 ||
	    buf[56] != 0x53 || buf[57] != 0xef ||
	    memcmp(buf + 104, root_uuid, 16))
		return 1;
	sha256_init(&hash);
	for (size_t pos = 0; pos < 14249984; ) {
		size_t n = 14249984 - pos;
		if (n > sizeof(buf))
			n = sizeof(buf);
		if (pread(boot, buf, n, 29609984 + pos) != (ssize_t)n)
			return 1;
		sha256_update(&hash, buf, n);
		pos += n;
	}
	sha256_final(&hash, digest);
	if (sha256_hex(digest, "46ddf69bd13f74e2ba023717ca6540358bcada0e2db449c0a13fca9d2aa5c194"))
		return 1;

	/* ext4 may replay its journal even on an initial read-only mount. */
	int gate = open("/dev/berlna_root", O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
	if (gate < 0 || ioctl(data, BLKGETDISKSEQ, &again) || again != seq ||
	    write(gate, &seq, sizeof(seq)) != sizeof(seq) || close(gate))
		return 1;
	snprintf(source, sizeof(source), "/proc/self/fd/%d", data);
	if (mount(source, "/newroot", "ext4", MS_RDONLY, "nodiscard"))
		return 1;
	snprintf(source, sizeof(source), "/proc/self/fd/%d", boot);
	return mount(source, "/newroot/usr/lib/modules", "erofs", MS_RDONLY,
		     "fsoffset=29609984") != 0;
}
#endif
#ifdef RESCUE_SHADOW
#include "rescue-shadow.h"
#endif

static int bound(const struct part *parts)
{
	const struct part *p = parts + 26;
	return !memcmp(p->guid, expected_uuid, 16) &&
		p->first == 3903744 && p->last == 61855738 &&
		parts[25].last + 1 == p->first;
}

static int boot_bound(const struct part *parts)
{
	const struct part *p = parts + 18;
	return p->first == 163552 && p->last == 188127 &&
		parts[17].last + 1 == p->first && p->last + 1 == parts[19].first &&
		!memcmp(p->guid, boot_uuid, 16);
}

#ifndef TARGET_TEST
static int opened(char disk, int partition, uint64_t bytes, int expected_ro)
{
	char name[64], path[128], value[64];
	struct stat st;
	int ro, size;
	uint64_t length;
	if (partition)
		snprintf(name, sizeof(name), "sd%c%d", disk, partition);
	else
		snprintf(name, sizeof(name), "sd%c", disk);
	snprintf(path, sizeof(path), "/dev/%s", name);
	int flags = O_RDONLY | O_NOFOLLOW | O_CLOEXEC;
#ifdef RESCUE_SHADOW
	if (partition)
		flags |= O_EXCL;
#endif
	int fd = open(path, flags);
	if (fd < 0)
		return -1;
	if (fstat(fd, &st) || !S_ISBLK(st.st_mode) ||
	    ioctl(fd, BLKROGET, &ro) || ro != expected_ro ||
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
#ifdef RESCUE_SHADOW
	struct held_target held[2] = {0};
#else
	int boot = -1, data = -1;
#endif
	unsigned seen = 0;
	for (char disk = 'a'; disk <= 'f'; disk++) {
		char path[128], resolved[PATH_MAX], expected[256];
		unsigned host, lun;
		snprintf(path, sizeof(path), "/sys/class/block/sd%c", disk);
		if (!realpath(path, resolved) ||
		    sscanf(resolved, "/sys/devices/platform/soc@0/1d84000.ufshc/host%u/target%*u:0:0/%*u:0:0:%u/",
			   &host, &lun) != 2 || lun >= 6 || (seen & (1U << lun)))
			return 1;
		seen |= 1U << lun;
		snprintf(expected, sizeof(expected),
			 "/sys/devices/platform/soc@0/1d84000.ufshc/host%u/target%u:0:0/%u:0:0:%u/block/sd%c",
			 host, host, host, lun, disk);
		if (strcmp(expected, resolved))
			return 1;
		if (lun != 3 && lun != 4)
			continue;
		const int index = lun == 3 ? 19 : 27;
		const uint64_t capacity = lun == 3 ? 1258291200ULL : 253361127424ULL;
		const uint64_t size = lun == 3 ? 100663296ULL : 237371371520ULL;
		snprintf(path, sizeof(path), "/sys/class/block/sd%c%d", disk, index);
		size_t n = strlen(expected);
		snprintf(expected+n, sizeof(expected)-n, "/sd%c%d", disk, index);
#ifdef INSTALL_BIND
		const int want_ro = lun == 4 ? 0 : 1;
#else
		const int want_ro = 1;
#endif
		if (!realpath(path, resolved) || strcmp(expected, resolved) ||
		    !sysvalue(disk, index, "partition", index) ||
		    !sysvalue(disk, index, "ro", want_ro) ||
		    !sysvalue(disk, index, "start", lun == 3 ? 163552*8 : 31229952) ||
		    !sysvalue(disk, index, "size", size/512))
			return 1;
		int fd = opened(disk, 0, capacity, want_ro),
		    part = opened(disk, index, size, want_ro);
		struct part parts[maxparts] = {0};
		if (fd < 0 || part < 0 || !tables(fd, capacity, parts) ||
		    !matches('a' + lun, capacity, parts) ||
		    !(lun == 3 ? boot_bound(parts) : bound(parts)))
			return 1;
#ifdef RESCUE_SHADOW
		struct held_target *h = &held[lun-3];
		*h = (struct held_target){ .disk = fd, .part = part, .letter = disk };
		if (ioctl(fd, BLKGETDISKSEQ, &h->seq) || !same_media(h))
			return 1;
#else
		close(fd);
		if (lun == 3)
			boot = part;
		else
			data = part;
#endif
	}
#ifdef RESCUE_SHADOW
	if (seen != 63 || !shadow(held))
		return 1;
	puts("exclusive paired targets RO descriptor geometry WP0 shadow passed");
	return 0;
#else
	if (seen != 63 || boot < 0 || data < 0)
		return 1;
#ifdef PHONEWAVE_ROOT
	return phonewave_root(boot, data);
#elif defined(QUALIFY)
	// Only the pre-installation RAM trial compares the installed Android
	// backup. No userdata content is opened for reading or mounted.
	if (dup2(boot, STDIN_FILENO) < 0 || fflush(stdout))
		return 1;
	execl("/bin/busybox", "busybox", "sha256sum", (char *)NULL);
	return 1;
#elif defined(INSTALL_BIND)
	/* Installer binding: both target GPT identities and all six LUNs must
	 * match before the installer may open the exclusive userdata device. */
	close(boot);
	close(data);
	puts("P10 BINDING six LUNs GPT and userdata UUID verified");
	return 0;
#else
	// Keep the validated descriptor alive until mount resolves its dev_t.
	char source[64];
	snprintf(source, sizeof(source), "/proc/self/fd/%d", data);
	return mount(source, "/store", "ext4", MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC,
		     "noload") != 0;
#endif
#endif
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
	p = parts + 18;
	p->first = 163552;
	p->last = 188127;
	parts[17].last = 163551;
	parts[19].first = 188128;
	assert(!boot_bound(parts));
	memcpy(p->guid, expected_uuid, 16);
	assert(!boot_bound(parts));
	memcpy(p->guid, boot_uuid, 16);
	assert(boot_bound(parts));
	for (int i = 0; i < 16; i++) {
		p->guid[i] ^= 1;
		assert(!boot_bound(parts));
		p->guid[i] ^= 1;
	}
	parts[17].last--;
	assert(!boot_bound(parts));
	parts[17].last++;
	p->last++;
	assert(!boot_bound(parts));
	puts("PASS private UUID, userdata and boot_a boundaries, adjacent partitions");
}
#endif
