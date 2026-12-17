// QEMU-only adversarial one-shot window client. No platform device access.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static unsigned char data[4096] __attribute__((aligned(4096)));
static unsigned char readback[4096] __attribute__((aligned(4096)));

static int put_file(const char *path, const char *text)
{
	int fd = open(path, O_WRONLY | O_CLOEXEC);
	ssize_t n = fd < 0 ? -1 : write(fd, text, strlen(text));
	if (fd >= 0 && close(fd))
		n = -1;
	return n == (ssize_t)strlen(text) ? 0 : -1;
}

static int get_u64(const char *path, unsigned long long *out)
{
	char buf[64];
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n = fd < 0 ? -1 : read(fd, buf, sizeof(buf) - 1);
	if (fd >= 0)
		close(fd);
	if (n <= 0)
		return -1;
	buf[n] = 0;
	char *end;
	*out = strtoull(buf, &end, 10);
	return end != buf ? 0 : -1;
}

static int attempt(int fd, long block, off_t offset, int expect_ok)
{
	ssize_t n = pwrite(fd, data, sizeof(data), offset);
	int saved = errno;
	printf("P10 window %s lba=%ld offset=%lld result=%zd errno=%d\n",
	       expect_ok ? "write" : "denial", block, (long long)offset, n, saved);
	if (expect_ok)
		return n == (ssize_t)sizeof(data) ? 0 : -1;
	return n == -1 ? 0 : -1;
}

int main(int argc, char **argv)
{
	char sys[PATH_MAX], seqpath[PATH_MAX], line[128], text[160];
	unsigned long long seq, ms = 0;
	const char *mode = argc == 7 ? argv[6] : "full";
	double uptime = 0;
	ssize_t n;
	char *end;

	if ((argc != 6 && argc != 7) || strncmp(argv[1], "/dev/sd", 7) ||
	    strchr(argv[1] + 5, '/'))
		return 10;
	const char *dev = argv[1], *thermal = argv[3], *window = argv[4];
	long block = atol(argv[5]);
	if (block != 3903744 ||
	    (strcmp(mode, "full") && strcmp(mode, "stale") && strcmp(mode, "wrong")))
		return 10;
	/* The test payload is a fixed 4096-byte ramp, pinned by digest in the fixture. */
	for (size_t i = 0; i < sizeof(data); i++)
		data[i] = i & 0xff;

	snprintf(sys, sizeof(sys), "/sys/class/block/%s", strrchr(dev, '/') + 1);
	if (!realpath(sys, seqpath) || !strstr(seqpath, "/pci0000:00/") ||
	    !strstr(seqpath, ":0:0:4/block/"))
		return 11;
	int fd = open(dev, O_DIRECT | O_DSYNC | O_RDWR | O_EXCL | O_NOFOLLOW);
	if (fd < 0) {
		perror("open exclusive partition");
		return 12;
	}
	/* The partition starts at the pinned userdata LBA; offsets are partition-relative. */
	if (attempt(fd, block, 0, 0))
		return 13;
	if (get_u64(argv[2], &seq) || !seq)
		return 14;
	int uptime_fd = open("/proc/uptime", O_RDONLY | O_CLOEXEC);
	n = uptime_fd < 0 ? -1 : read(uptime_fd, line, sizeof(line) - 1);
	if (uptime_fd >= 0)
		close(uptime_fd);
	if (n <= 0)
		return 15;
	line[n] = 0;
	uptime = strtod(line, &end);
	if (end == line || uptime <= 0)
		return 16;
	ms = (unsigned long long)(uptime * 1000.0);
	snprintf(text, sizeof(text), "%llu", ms);
	if (put_file(thermal, text))
		return 17;
	snprintf(text, sizeof(text), "%llu 1 %ld %s", seq, block, dev);
	if (put_file(window, text)) {
		perror("arm window");
		return 18;
	}
	if (!strcmp(mode, "stale")) {
		/* Force a stale thermal witness after arming. */
		if (put_file(thermal, "1000"))
			return 30;
		sleep(4);
		if (attempt(fd, block, 0, 0))
			return 30;
		puts("P10 stale denied");
		puts("P10 stale closed");
		if (put_file(window, "0"))
			return 31;
		close(fd);
		return 0;
	}
	if (!strcmp(mode, "wrong")) {
		/* Same exact request shape, one changed payload bit. */
		for (size_t i = 0; i < sizeof(data); i++)
			data[i] = (i & 0xff) ^ (i == 0);
		if (attempt(fd, block, 0, 0))
			return 32;
		puts("P10 wrong denied");
		if (put_file(window, "0"))
			return 33;
		close(fd);
		return 0;
	}
	if (attempt(fd, block, 0, 1))
		return 19;
	if (fsync(fd)) {
		perror("flush");
		return 20;
	}
	puts("P10 window fsync ok");
	/* One retry of the identical request, plus an adjacent LBA, must both fail. */
	if (attempt(fd, block, 0, 0))
		return 21;
	if (attempt(fd, block + 1, 4096, 0))
		return 22;
	if (put_file(window, "0")) {
		perror("close window");
		return 23;
	}
	if (attempt(fd, block, 0, 0))
		return 24;
	close(fd);
	fd = open(dev, O_RDONLY | O_DIRECT | O_NOFOLLOW);
	if (fd < 0 || pread(fd, readback, sizeof(readback), 0) !=
			(ssize_t)sizeof(readback) ||
	    memcmp(readback, data, sizeof(data))) {
		perror("readback");
		return 25;
	}
	close(fd);
	puts("P10 window readback ok");
	return 0;
}
