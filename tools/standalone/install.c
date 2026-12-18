/* SPDX-License-Identifier: GPL-2.0-only */
/* Physical RAM-initramfs userdata installer. Opens the approval-gated
 * /dev/berlna_physical control device and arms its bounded session. */
#define _GNU_SOURCE
#include "install-core.h"
#include "sha256.h"
#include "install-pins.h"
#include "physical-abi.h"
#include "physical-gate.h"

#define main inspect_all
#include "../../kernel/phase9/inspect.c"
#undef main
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/fs.h>
#include <netinet/in.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/select.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#define TABLE_BYTES (((BERLNA_INSTALL_SIZE + BERLNA_INSTALL_CHUNK - 1) / \
		      BERLNA_INSTALL_CHUNK) * INSTALL_HEADER_SIZE)

struct conn {
	int fd;
	uint8_t buf[65536];
	size_t pos, len;
};

struct target {
	int fd;
	uint64_t diskseq;
	int last_phase;
	uint64_t last_report;
	uint64_t last_ms;
};

struct install_ctx {
	struct conn stream;
	struct target target;
};

static int sys_text(const char *path, char *out, size_t size)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
	ssize_t n = fd < 0 ? -1 : read(fd, out, size - 1);
	if (fd >= 0)
		close(fd);
	if (n <= 0 || (size_t)n >= size)
		return -1;
	out[n] = 0;
	while (n && (out[n-1] == '\n' || out[n-1] == '\r'))
		out[--n] = 0;
	return 0;
}

static int sys_u64(const char *path, uint64_t *value)
{
	char text[64], *end;
	if (sys_text(path, text, sizeof(text)))
		return -1;
	errno = 0;
	unsigned long long v = strtoull(text, &end, 10);
	if (errno || end == text || *end)
		return -1;
	*value = v;
	return 0;
}

static int http_open(const char *host, const char *port, const char *path,
		     struct conn *c, long long expected)
{
	struct sockaddr_in sa = { .sin_family = AF_INET };
	char req[256], hdr[4096];
	size_t hlen = 0;
	if (inet_pton(AF_INET, host, &sa.sin_addr) != 1 ||
	    (sa.sin_port = htons((unsigned)atoi(port))) == 0)
		return -1;
	c->fd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (c->fd < 0)
		return -1;
	int sflags = fcntl(c->fd, F_GETFL, 0);
	if (sflags < 0 || fcntl(c->fd, F_SETFL, sflags | O_NONBLOCK))
		return -1;
	int cret = connect(c->fd, (struct sockaddr *)&sa, sizeof(sa));
	if (cret < 0 && errno == EINPROGRESS) {
		fd_set wf;
		FD_ZERO(&wf); FD_SET(c->fd, &wf);
		struct timeval tv = { .tv_sec = 10 };
		if (select(c->fd + 1, NULL, &wf, NULL, &tv) != 1) {
			return -1;
		}
		int err = 0;
		socklen_t elen = sizeof(err);
		if (getsockopt(c->fd, SOL_SOCKET, SO_ERROR, &err, &elen) || err)
			return -1;
	} else if (cret < 0) {
		return -1;
	}
	fcntl(c->fd, F_SETFL, sflags);
	struct timeval tv = { .tv_sec = 30 };
	setsockopt(c->fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	setsockopt(c->fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
	int n = snprintf(req, sizeof(req), "GET %s HTTP/1.0\r\nHost: %s\r\n\r\n",
			 path, host);
	if (n <= 0 || send(c->fd, req, n, 0) != n)
		return -1;
	while (hlen < sizeof(hdr) - 1) {
		ssize_t got = recv(c->fd, hdr + hlen, sizeof(hdr) - 1 - hlen, 0);
		if (got <= 0)
			return -1;
		hlen += got;
		hdr[hlen] = 0;
		char *end = strstr(hdr, "\r\n\r\n");
		if (!end)
			continue;
		if (strncmp(hdr, "HTTP/1.", 7) || !strstr(hdr, " 200"))
			return -1;
		char *cl = strstr(hdr, "Content-Length:");
		if (cl) {
			long long length = strtoll(cl + 15, NULL, 10);
			if (expected >= 0 && length != expected)
				return -1;
		} else if (expected >= 0) {
			return -1;
		}
		size_t hdr_len = (size_t)(end + 4 - hdr);
		c->len = hlen - hdr_len;
		if (c->len > sizeof(c->buf))
			return -1;
		memcpy(c->buf, hdr + hdr_len, c->len);
		c->pos = 0;
		return 0;
	}
	return -1;
}

static int conn_read(void *ctx, void *buf, size_t len)
{
	struct conn *c = ctx;
	uint8_t *out = buf;
	while (len) {
		if (c->pos < c->len) {
			size_t n = c->len - c->pos;
			if (n > len)
				n = len;
			memcpy(out, c->buf + c->pos, n);
			c->pos += n; out += n; len -= n;
			continue;
		}
		ssize_t got = recv(c->fd, out, len, 0);
		if (got <= 0)
			return -1;
		out += got; len -= (size_t)got;
	}
	return 0;
}

static void conn_close(struct conn *c)
{
	if (c->fd >= 0)
		close(c->fd);
	c->fd = -1;
}

static int http_download(const char *host, const char *port, const char *path,
			 uint8_t *buf, size_t len)
{
	struct conn c = { .fd = -1 };
	if (http_open(host, port, path, &c, (long long)len) ||
	    conn_read(&c, buf, len)) {
		conn_close(&c);
		return -1;
	}
	conn_close(&c);
	return 0;
}

static int pwrite_full(int fd, const void *buf, size_t len, uint64_t offset)
{
	const uint8_t *p = buf;
	while (len) {
		ssize_t n = pwrite(fd, p, len, (off_t)offset);
		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0)
			return -1;
		p += n; offset += n; len -= (size_t)n;
	}
	return 0;
}

static int pread_full(int fd, void *buf, size_t len, uint64_t offset)
{
	uint8_t *p = buf;
	while (len) {
		ssize_t n = pread(fd, p, len, (off_t)offset);
		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0)
			return -1;
		p += n; offset += n; len -= (size_t)n;
	}
	return 0;
}

static int stream_read_ctx(void *ctx, void *buf, size_t len)
{
	struct install_ctx *c = ctx;
	return conn_read(&c->stream, buf, len);
}

static int target_write(void *ctx, uint64_t offset, const void *buf, size_t len)
{
	struct install_ctx *c = ctx;
	struct target *t = &c->target;
	return pwrite_full(t->fd, buf, len, offset) ? -1 : 0;
}

static int target_read(void *ctx, uint64_t offset, void *buf, size_t len)
{
	struct install_ctx *c = ctx;
	struct target *t = &c->target;
	return pread_full(t->fd, buf, len, offset) ? -1 : 0;
}

static int target_flush(void *ctx)
{
	struct install_ctx *c = ctx;
	struct target *t = &c->target;
	return fsync(t->fd) ? -1 : 0;
}

static uint64_t monotonic_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (uint64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void progress(void *ctx, int phase, uint64_t bytes, uint64_t frames)
{
	struct install_ctx *c = ctx;
	struct target *t = &c->target;
	uint64_t now = monotonic_ms();
	if (phase != t->last_phase || bytes == BERLNA_INSTALL_SIZE ||
	    now - t->last_ms >= 1000 || bytes - t->last_report >= (64ULL << 20)) {
		printf("P10 INSTALL %s bytes=%llu frames=%llu\n",
		       phase == INSTALL_PHASE_WRITE ? "progress" : "readback",
		       (unsigned long long)bytes, (unsigned long long)frames);
		fflush(stdout);
		t->last_phase = phase;
		t->last_report = bytes;
		t->last_ms = now;
	}
}

static int open_target(const char *device, struct target *t)
{
	char name[32], path[PATH_MAX], resolved[PATH_MAX], disk[32], text[128];
	uint64_t size, start, diskseq, parent_seq, block;
	int sector, ro;
	if (strncmp(device, "/dev/", 5) ||
	    snprintf(name, sizeof(name), "%s", device + 5) <= 0 ||
	    strlen(name) != 5 || strncmp(name, "sd", 2) ||
	    name[2] < 'a' || name[2] > 'f' || strcmp(name + 3, "27"))
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s", name);
	if (!realpath(path, resolved) ||
	    !strstr(resolved, "/sys/devices/platform/soc@0/1d84000.ufshc/") ||
	    !strstr(resolved, ":0:0:4/block/"))
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s/partition", name);
	if (sys_u64(path, &start) || start != 27)
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s/start", name);
	if (sys_u64(path, &start) || start != 31229952)
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s/size", name);
	if (sys_u64(path, &size) || size != BERLNA_INSTALL_SIZE / 512)
		return -1;
	snprintf(disk, sizeof(disk), "sd%c", name[2]);
	snprintf(path, sizeof(path), "/sys/class/block/%s/diskseq", disk);
	if (sys_u64(path, &parent_seq) || !parent_seq)
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s/queue/logical_block_size", disk);
	if (sys_u64(path, &block) || block != 4096)
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s/ro", disk);
	if (sys_text(path, text, sizeof(text)) || strcmp(text, "0"))
		return -1;
	snprintf(path, sizeof(path), "/sys/class/block/%s/ro", name);
	if (sys_text(path, text, sizeof(text)) || strcmp(text, "0"))
		return -1;
	t->fd = open(device, O_RDWR | O_DIRECT | O_DSYNC | O_EXCL | O_NOFOLLOW | O_CLOEXEC);
	if (t->fd < 0)
		return -1;
	struct stat st;
	if (fstat(t->fd, &st) || !S_ISBLK(st.st_mode) ||
	    ioctl(t->fd, BLKGETSIZE64, &size) || size != BERLNA_INSTALL_SIZE ||
	    ioctl(t->fd, BLKSSZGET, &sector) || sector != 4096 ||
	    ioctl(t->fd, BLKROGET, &ro) || ro != 0 ||
	    ioctl(t->fd, BLKGETDISKSEQ, &diskseq) || diskseq != parent_seq) {
		close(t->fd);
		t->fd = -1;
		return -1;
	}
	t->diskseq = diskseq;
	return 0;
}

static void arm_token(char token[BERLNA_PHYSICAL_GATE_LEN])
{
	memcpy(token, BERLNA_PHYSICAL_GATE_TOKEN, BERLNA_PHYSICAL_GATE_LEN);
}

static int open_control(int *misc_fd)
{
	int fd = open("/dev/berlna_physical", O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return -1;
	*misc_fd = fd;
	return 0;
}

static int query_epoch(int misc_fd, uint64_t *epoch)
{
	struct berlna_physical_epoch proof = {
		.version = BERLNA_PHYSICAL_ABI_VERSION,
	};
	arm_token(proof.gate_token);
	if (ioctl(misc_fd, BERLNA_PHYSICAL_IOC_EPOCH, &proof))
		return -1;
	*epoch = proof.epoch;
	return *epoch ? 0 : -1;
}

static int arm_physical(struct target *t, int misc_fd, uint64_t epoch)
{
	struct berlna_physical_arm arm = {
		.version = BERLNA_PHYSICAL_ABI_VERSION,
		.target_fd = t->fd,
		.diskseq = t->diskseq,
		.first_lba = BERLNA_PHYSICAL_FIRST_LBA,
		.last_lba = BERLNA_PHYSICAL_LAST_LBA,
		.max_requests = BERLNA_PHYSICAL_LAST_LBA - BERLNA_PHYSICAL_FIRST_LBA,
		.deadline_ms = BERLNA_PHYSICAL_MAX_SESSION_MS,
		.reset_epoch = epoch,
	};
	arm_token(arm.gate_token);
	return ioctl(misc_fd, BERLNA_PHYSICAL_IOC_ARM, &arm) ? -1 : 0;
}

static int finish_physical(int fd, uint64_t epoch)
{
	struct berlna_physical_epoch proof = {
		.version = BERLNA_PHYSICAL_ABI_VERSION, .epoch = epoch,
	};
	int flag = open("/run/readback-done", O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
	if (flag < 0 || close(flag))
		return -1;
	arm_token(proof.gate_token);
	for (int i = 0; i < 300; i++) {
		if (!access("/run/finish-ack", F_OK))
			return ioctl(fd, BERLNA_PHYSICAL_IOC_FINISH, &proof);
		usleep(10000);
	}
	return -1;
}

static void disarm_physical(int fd)
{
	if (fd >= 0) {
		ioctl(fd, BERLNA_PHYSICAL_IOC_DISARM, 0);
		close(fd);
	}
}

int main(int argc, char **argv)
{
	int misc_fd = -1, rc = 7;
	uint8_t *table = NULL;
	struct install_ctx ctx = {
		.stream = { .fd = -1 },
		.target = { .fd = -1, .last_phase = 0 },
	};

	if (argc != 4) {
		fprintf(stderr, "usage: install DEVICE HOST PORT\n");
		return 2;
	}
	if (open_target(argv[1], &ctx.target)) {
		fprintf(stderr, "P10 INSTALL refused binding\n");
		return 3;
	}
	if (open_control(&misc_fd)) {
		fprintf(stderr, "P10 INSTALL refused control\n");
		goto out;
	}
	uint64_t reset_epoch;
	if (query_epoch(misc_fd, &reset_epoch)) {
		fprintf(stderr, "P10 INSTALL refused epoch\n");
		goto out;
	}
	/* Repeat the complete six-LUN GPT inspection while the exclusive
	 * writable userdata descriptor is held; ARM then pins this same
	 * descriptor and rejects any reset/re-enumeration epoch change. */
	if (inspect_all()) {
		fprintf(stderr, "P10 INSTALL refused binding-repeat\n");
		goto out;
	}
	puts("P10 BINDING six LUNs GPT and userdata handle verified under lock");
	fflush(stdout);
	table = malloc(TABLE_BYTES);
	if (!table) {
		fprintf(stderr, "P10 INSTALL refused memory\n");
		goto out;
	}
	if (http_download(argv[2], argv[3], "/table", table, TABLE_BYTES)) {
		fprintf(stderr, "P10 INSTALL refused table-transfer\n");
		goto out;
	}
	if (arm_physical(&ctx.target, misc_fd, reset_epoch)) {
		fprintf(stderr, "P10 INSTALL refused arm-or-thermal\n");
		goto out;
	}
	if (http_open(argv[2], argv[3], "/stream", &ctx.stream, -1)) {
		fprintf(stderr, "P10 INSTALL refused stream-open\n");
		goto out;
	}
	struct install_pins pins = {
		.size = BERLNA_INSTALL_SIZE,
		.chunk = BERLNA_INSTALL_CHUNK,
		.table_hex = BERLNA_INSTALL_TABLE_PIN,
		.wire_hex = BERLNA_INSTALL_WIRE_PIN,
	};
	struct install_ops ops = {
		.stream_read = stream_read_ctx, .target_write = target_write,
		.target_read = target_read, .target_flush = target_flush,
		.progress = progress,
	};
	rc = install_run(&pins, &ctx, &ops, table, TABLE_BYTES, 1);
	if (rc || finish_physical(misc_fd, reset_epoch)) {
		fprintf(stderr, "P10 INSTALL refused failed\n");
		rc = 7;
	} else {
		printf("P10 INSTALL verified bytes=%llu frames=%llu\n",
		       (unsigned long long)BERLNA_INSTALL_SIZE,
		       (unsigned long long)((BERLNA_INSTALL_SIZE +
					    BERLNA_INSTALL_CHUNK - 1) / BERLNA_INSTALL_CHUNK));
		fflush(stdout);
		rc = 0;
	}
out:
	conn_close(&ctx.stream);
	disarm_physical(misc_fd);
	free(table);
	if (ctx.target.fd >= 0 && close(ctx.target.fd))
		rc = 7;
	return rc;
}
