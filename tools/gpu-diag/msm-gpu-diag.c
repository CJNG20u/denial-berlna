// SPDX-License-Identifier: MIT
/*
 * msm-gpu-diag: render-node diagnostics for the berlna Adreno 642L (Phase 6F).
 *
 * Talks to the kernel UAPI directly (pinned Perpetua drm.h and msm_drm.h), so
 * it needs no Mesa or libdrm and runs from a RAM-only initramfs. It never
 * loads firmware, writes sysfs or debugfs, or touches a mode-setting node.
 *
 *   msm-gpu-diag selftest          PM4 encoding and argument checks (no device)
 *   msm-gpu-diag info [NODE]       driver, chip id, GMEM, frequency, faults
 *   msm-gpu-diag submit [NODE]     one CP_MEM_WRITE, fence wait, read-back,
 *                                  fault and timestamp deltas
 *   msm-gpu-diag syncobj [NODE]    DRM timeline syncobj create, signal, query,
 *                                  wait, transfer and timeout (explicit sync);
 *                                  works on any DRM render node
 *
 * NODE defaults to the first /dev/dri/renderD* whose driver is "msm" (for
 * syncobj: the first render node). Output is "key=value" lines; the last line
 * is "result=PASS|FAIL|SKIP reason". Exit status: 0 pass, 1 fail, 2 skip.
 *
 * HOST VALIDATION only so far: selftest under QEMU user mode, syncobj on the
 * build host's own GPU, info/submit refusing a non-msm node. No Adreno has
 * run it.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/msm_drm.h>

#define CHIP_A642L	0x06030500ULL
#define CP_TYPE7_PKT	0x70000000u
#define CP_NOP		0x10
#define CP_WAIT_MEM_WRITES 0x12
#define CP_MEM_WRITE	0x3d
#define MAGIC		0xb0d1e5edu
#define FENCE_MS	2000

enum { PASS = 0, FAIL = 1, SKIP = 2 };

static int finish(int r, const char *fmt, ...)
{
	va_list ap;

	printf("result=%s ", r == PASS ? "PASS" : r == SKIP ? "SKIP" : "FAIL");
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	putchar('\n');
	return r;
}

/* PM4 type-7 header, as Perpetua's adreno_gpu.h PKT7() builds it. */
static uint32_t pm4_parity(uint32_t v)
{
	return (0x9669 >> (0xf & (v ^ (v >> 4) ^ (v >> 8) ^ (v >> 12) ^
				  (v >> 16) ^ (v >> 20) ^ (v >> 24) ^ (v >> 28)))) & 1;
}

static uint32_t pkt7(uint32_t opcode, uint32_t cnt)
{
	return CP_TYPE7_PKT | cnt | (pm4_parity(cnt) << 15) |
	       ((opcode & 0x7f) << 16) | (pm4_parity(opcode) << 23);
}

/* The command stream submit uses: write MAGIC to iova, then wait for it. */
static unsigned int build_ib(uint32_t *ib, uint64_t iova)
{
	unsigned int n = 0;

	ib[n++] = pkt7(CP_MEM_WRITE, 3);
	ib[n++] = (uint32_t)iova;
	ib[n++] = (uint32_t)(iova >> 32);
	ib[n++] = MAGIC;
	ib[n++] = pkt7(CP_WAIT_MEM_WRITES, 0);
	ib[n++] = pkt7(CP_NOP, 0);
	return n;
}

static int selftest(void)
{
	/* Known headers: opcodes and counts with both parities. */
	static const struct { uint32_t op, cnt, hdr; } v[] = {
		{ CP_NOP, 0, 0x70108000 },
		{ CP_MEM_WRITE, 3, 0x703d8003 },
		{ CP_WAIT_MEM_WRITES, 0, 0x70928000 },
	};
	uint32_t ib[8];
	unsigned int i, n;

	for (i = 0; i < sizeof(v) / sizeof(v[0]); i++) {
		uint32_t h = pkt7(v[i].op, v[i].cnt);

		printf("pkt7_%02x_%u=0x%08x\n", v[i].op, v[i].cnt, h);
		if (h != v[i].hdr)
			return finish(FAIL, "PM4 header 0x%08x, expected 0x%08x", h, v[i].hdr);
	}
	n = build_ib(ib, 0x1000123450ULL);
	if (n != 6 || ib[1] != 0x00123450 || ib[2] != 0x10 || ib[3] != MAGIC)
		return finish(FAIL, "command stream layout");
	return finish(PASS, "selftest");
}

static int xioctl(int fd, unsigned long req, void *arg)
{
	int r;

	do
		r = ioctl(fd, req, arg);
	while (r == -1 && (errno == EINTR || errno == EAGAIN));
	return r;
}

static int driver_name(int fd, char *name, size_t len)
{
	struct drm_version v = { .name = name, .name_len = len - 1 };

	memset(name, 0, len);
	return xioctl(fd, DRM_IOCTL_VERSION, &v);
}

/* Open NODE, or the first render node (whose driver is "msm" if want_msm). */
static int open_node(const char *node, int want_msm, char *path, size_t len)
{
	char name[64];
	struct dirent *e;
	DIR *d;
	int fd;

	if (node) {
		snprintf(path, len, "%s", node);
		return open(path, O_RDWR | O_CLOEXEC);
	}
	d = opendir("/dev/dri");
	if (!d)
		return -1;
	while ((e = readdir(d))) {
		if (strncmp(e->d_name, "renderD", 7))
			continue;
		if (strlen(e->d_name) > 32)
			continue;
		snprintf(path, len, "/dev/dri/%.32s", e->d_name);
		fd = open(path, O_RDWR | O_CLOEXEC);
		if (fd < 0)
			continue;
		if (!want_msm || (!driver_name(fd, name, sizeof(name)) && !strcmp(name, "msm"))) {
			closedir(d);
			return fd;
		}
		close(fd);
	}
	closedir(d);
	errno = ENOENT;
	return -1;
}

static int get_param(int fd, uint32_t param, uint64_t *value)
{
	struct drm_msm_param p = { .pipe = MSM_PIPE_3D0, .param = param };

	if (xioctl(fd, DRM_IOCTL_MSM_GET_PARAM, &p))
		return -errno;
	*value = p.value;
	return 0;
}

/* Opens an msm render node and prints its identity; <0 on refusal. */
static int msm_open(const char *node, int *result)
{
	char path[256], name[64];
	uint64_t chip = 0, v;
	int fd;

	fd = open_node(node, 1, path, sizeof(path));
	if (fd < 0) {
		*result = finish(SKIP, "no msm render node (%s)", strerror(errno));
		return -1;
	}
	printf("node=%s\n", path);
	if (driver_name(fd, name, sizeof(name))) {
		*result = finish(FAIL, "DRM_IOCTL_VERSION: %s", strerror(errno));
		close(fd);
		return -1;
	}
	printf("driver=%s\n", name);
	if (strcmp(name, "msm")) {
		*result = finish(SKIP, "driver %s is not msm", name);
		close(fd);
		return -1;
	}
	if (get_param(fd, MSM_PARAM_CHIP_ID, &chip)) {
		*result = finish(FAIL, "MSM_PARAM_CHIP_ID unavailable: no GPU bound");
		close(fd);
		return -1;
	}
	/* Revn-less GPUs carry the speed bin in bits 32+ (adreno_get_param). */
	printf("chip_id=0x%08" PRIx64 "\nspeedbin=0x%" PRIx64 "\n",
	       (uint64_t)(chip & 0xffffffffu), (uint64_t)(chip >> 32));
	if (!get_param(fd, MSM_PARAM_GPU_ID, &v))
		printf("gpu_id=%" PRIu64 "\n", v);
	if (!get_param(fd, MSM_PARAM_GMEM_SIZE, &v))
		printf("gmem_bytes=%" PRIu64 "\n", v);
	if (!get_param(fd, MSM_PARAM_MAX_FREQ, &v))
		printf("max_freq_hz=%" PRIu64 "\n", v);
	if (!get_param(fd, MSM_PARAM_NR_RINGS, &v))
		printf("rings=%" PRIu64 "\n", v);
	if (!get_param(fd, MSM_PARAM_VA_START, &v))
		printf("va_start=0x%" PRIx64 "\n", v);
	if (!get_param(fd, MSM_PARAM_VA_SIZE, &v))
		printf("va_size=0x%" PRIx64 "\n", v);
	if (!get_param(fd, MSM_PARAM_FAULTS, &v))
		printf("faults=%" PRIu64 "\n", v);
	if (!get_param(fd, MSM_PARAM_SUSPENDS, &v))
		printf("suspends=%" PRIu64 "\n", v);
	if ((chip & 0xffffffffULL) != CHIP_A642L) {
		*result = finish(FAIL, "chip 0x%08" PRIx64 " is not the A642L (0x%08llx)",
				 (uint64_t)(chip & 0xffffffffu), CHIP_A642L);
		close(fd);
		return -1;
	}
	return fd;
}

static int info(const char *node)
{
	int r, fd = msm_open(node, &r);

	if (fd < 0)
		return r;
	close(fd);
	return finish(PASS, "A642L render node answers");
}

static int submit(const char *node)
{
	struct drm_msm_gem_new bo_new = { .size = 4096, .flags = MSM_BO_WC };
	struct drm_msm_gem_info iova = { .info = MSM_INFO_GET_IOVA };
	struct drm_msm_gem_info off = { .info = MSM_INFO_GET_OFFSET };
	struct drm_msm_submitqueue q = { .flags = 0, .prio = 0 };
	struct drm_msm_gem_submit_bo bo = { .flags = MSM_SUBMIT_BO_READ | MSM_SUBMIT_BO_WRITE };
	struct drm_msm_gem_submit_cmd cmd = { .type = MSM_SUBMIT_CMD_BUF };
	struct drm_msm_gem_submit s = { .flags = MSM_PIPE_3D0, .nr_bos = 1, .nr_cmds = 1 };
	struct drm_msm_wait_fence w = { 0 };
	struct drm_gem_close gc = { 0 };
	uint64_t faults0 = 0, faults1 = 0, ts0 = 0, ts1 = 0;
	struct timespec t0, t1, now;
	uint32_t *map, *target;
	int fe0, fe1, r, fd = msm_open(node, &r);

	if (fd < 0)
		return r;
	/* P8-G2 r3 (review B2b): an unreadable fault counter is a failure, not "unchanged". */
	fe0 = get_param(fd, MSM_PARAM_FAULTS, &faults0);
	get_param(fd, MSM_PARAM_TIMESTAMP, &ts0);
	if (xioctl(fd, DRM_IOCTL_MSM_GEM_NEW, &bo_new)) {
		r = finish(FAIL, "GEM_NEW: %s", strerror(errno));
		goto out;
	}
	gc.handle = iova.handle = off.handle = bo.handle = bo_new.handle;
	if (xioctl(fd, DRM_IOCTL_MSM_GEM_INFO, &iova) || xioctl(fd, DRM_IOCTL_MSM_GEM_INFO, &off)) {
		r = finish(FAIL, "GEM_INFO: %s", strerror(errno));
		goto out_bo;
	}
	map = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, off.value);
	if (map == MAP_FAILED) {
		r = finish(FAIL, "mmap: %s", strerror(errno));
		goto out_bo;
	}
	/* Command stream in the first half, the target word at offset 2048. */
	memset(map, 0, 4096);
	target = map + 512;
	cmd.size = build_ib(map, iova.value + 2048) * 4;
	printf("bo_iova=0x%" PRIx64 "\n", (uint64_t)iova.value);
	if (xioctl(fd, DRM_IOCTL_MSM_SUBMITQUEUE_NEW, &q)) {
		r = finish(FAIL, "SUBMITQUEUE_NEW: %s", strerror(errno));
		goto out_map;
	}
	s.bos = (uintptr_t)&bo;
	s.cmds = (uintptr_t)&cmd;
	s.queueid = q.id;
	clock_gettime(CLOCK_MONOTONIC, &t0);
	if (xioctl(fd, DRM_IOCTL_MSM_GEM_SUBMIT, &s)) {
		r = finish(FAIL, "GEM_SUBMIT: %s", strerror(errno));
		goto out_q;
	}
	printf("fence=%u\n", s.fence);
	clock_gettime(CLOCK_MONOTONIC, &now);
	w.fence = s.fence;
	w.queueid = q.id;
	w.timeout.tv_sec = now.tv_sec + FENCE_MS / 1000;
	w.timeout.tv_nsec = now.tv_nsec;
	if (xioctl(fd, DRM_IOCTL_MSM_WAIT_FENCE, &w)) {
		r = finish(FAIL, "fence %u not signalled within %d ms: %s", s.fence,
			   FENCE_MS, strerror(errno));
		goto out_faults;
	}
	clock_gettime(CLOCK_MONOTONIC, &t1);
	printf("fence_us=%ld\n", (t1.tv_sec - t0.tv_sec) * 1000000L +
	       (t1.tv_nsec - t0.tv_nsec) / 1000);
	printf("readback=0x%08x\n", *(volatile uint32_t *)target);
	r = *(volatile uint32_t *)target == MAGIC ?
	    PASS : finish(FAIL, "the GPU did not write the magic value");
out_faults:
	fe1 = get_param(fd, MSM_PARAM_FAULTS, &faults1);
	get_param(fd, MSM_PARAM_TIMESTAMP, &ts1);
	if (fe0 || fe1)
		printf("faults_delta=unavailable\n");
	else
		printf("faults_delta=%" PRIu64 "\n", faults1 - faults0);
	printf("timestamp_delta=%" PRIu64 "\n", ts1 - ts0);
	if (r == PASS)
		r = fe0 || fe1 ? finish(FAIL, "MSM_PARAM_FAULTS unreadable (%d, %d)", fe0, fe1)
		    : faults1 == faults0 ? finish(PASS, "CP_MEM_WRITE executed, fence signalled")
					 : finish(FAIL, "GPU fault counter moved");
out_q:
	xioctl(fd, DRM_IOCTL_MSM_SUBMITQUEUE_CLOSE, &q.id);
out_map:
	munmap(map, 4096);
out_bo:
	xioctl(fd, DRM_IOCTL_GEM_CLOSE, &gc);
out:
	close(fd);
	return r;
}

static int syncobj(const char *node)
{
	struct drm_syncobj_create c = { 0 };
	struct drm_syncobj_create c2 = { 0 };
	struct drm_syncobj_destroy d = { 0 };
	uint32_t h[2];
	uint64_t pt, got;
	struct drm_syncobj_timeline_array ta = { .count_handles = 1 };
	struct drm_syncobj_timeline_wait tw = { .count_handles = 1 };
	struct drm_syncobj_transfer tr = { 0 };
	struct drm_get_cap cap = { .capability = DRM_CAP_SYNCOBJ_TIMELINE };
	char path[256], name[64];
	struct timespec now;
	int r = PASS, fd;

	fd = open_node(node, 0, path, sizeof(path));
	if (fd < 0)
		return finish(SKIP, "no render node (%s)", strerror(errno));
	driver_name(fd, name, sizeof(name));
	printf("node=%s\ndriver=%s\n", path, name);
	if (xioctl(fd, DRM_IOCTL_GET_CAP, &cap) || !cap.value) {
		close(fd);
		return finish(SKIP, "driver %s has no timeline syncobjs", name);
	}
	if (xioctl(fd, DRM_IOCTL_SYNCOBJ_CREATE, &c) || xioctl(fd, DRM_IOCTL_SYNCOBJ_CREATE, &c2)) {
		close(fd);
		return finish(FAIL, "SYNCOBJ_CREATE: %s", strerror(errno));
	}
	h[0] = c.handle;
	h[1] = c2.handle;
	ta.handles = (uintptr_t)&h[0];
	ta.points = (uintptr_t)&pt;
	tw.handles = (uintptr_t)&h[0];
	tw.points = (uintptr_t)&pt;

	/* An unsignalled point times out (a relative timeout in the past). */
	pt = 1;
	clock_gettime(CLOCK_MONOTONIC, &now);
	tw.timeout_nsec = now.tv_sec * 1000000000LL + now.tv_nsec + 10000000;
	tw.flags = DRM_SYNCOBJ_WAIT_FLAGS_WAIT_FOR_SUBMIT;
	if (!xioctl(fd, DRM_IOCTL_SYNCOBJ_TIMELINE_WAIT, &tw) || errno != ETIME) {
		r = finish(FAIL, "waiting on an unsignalled point did not time out");
		goto out;
	}
	printf("unsignalled_wait=ETIME\n");

	/* Signal points 1 and 5; the payload is 5; waiting on 3 completes. */
	for (pt = 1; pt <= 5; pt += 4)
		if (xioctl(fd, DRM_IOCTL_SYNCOBJ_TIMELINE_SIGNAL, &ta)) {
			r = finish(FAIL, "TIMELINE_SIGNAL %" PRIu64 ": %s", pt, strerror(errno));
			goto out;
		}
	ta.points = (uintptr_t)&got;
	got = 0;
	if (xioctl(fd, DRM_IOCTL_SYNCOBJ_QUERY, &ta) || got != 5) {
		r = finish(FAIL, "QUERY payload %" PRIu64 ", expected 5", got);
		goto out;
	}
	printf("payload=%" PRIu64 "\n", got);
	pt = 3;
	clock_gettime(CLOCK_MONOTONIC, &now);
	tw.timeout_nsec = now.tv_sec * 1000000000LL + now.tv_nsec + 100000000;
	tw.flags = 0;
	if (xioctl(fd, DRM_IOCTL_SYNCOBJ_TIMELINE_WAIT, &tw)) {
		r = finish(FAIL, "waiting on a signalled point: %s", strerror(errno));
		goto out;
	}
	printf("signalled_wait=ok\n");

	/* Transfer point 5 of the first timeline to point 7 of the second. */
	tr.src_handle = h[0];
	tr.src_point = 5;
	tr.dst_handle = h[1];
	tr.dst_point = 7;
	if (xioctl(fd, DRM_IOCTL_SYNCOBJ_TRANSFER, &tr)) {
		r = finish(FAIL, "TRANSFER: %s", strerror(errno));
		goto out;
	}
	ta.handles = (uintptr_t)&h[1];
	got = 0;
	if (xioctl(fd, DRM_IOCTL_SYNCOBJ_QUERY, &ta) || got != 7) {
		r = finish(FAIL, "transferred payload %" PRIu64 ", expected 7", got);
		goto out;
	}
	printf("transfer_payload=%" PRIu64 "\n", got);
	r = finish(PASS, "timeline syncobjs on %s", name);
out:
	d.handle = h[0];
	xioctl(fd, DRM_IOCTL_SYNCOBJ_DESTROY, &d);
	d.handle = h[1];
	xioctl(fd, DRM_IOCTL_SYNCOBJ_DESTROY, &d);
	close(fd);
	return r;
}

int main(int argc, char **argv)
{
	const char *node = argc > 2 ? argv[2] : NULL;

	setvbuf(stdout, NULL, _IOLBF, 0);
	if (argc < 2 || argc > 3)
		goto usage;
	if (!strcmp(argv[1], "selftest") && argc == 2)
		return selftest();
	if (!strcmp(argv[1], "info"))
		return info(node);
	if (!strcmp(argv[1], "submit"))
		return submit(node);
	if (!strcmp(argv[1], "syncobj"))
		return syncobj(node);
usage:
	fprintf(stderr, "usage: %s selftest | info|submit|syncobj [/dev/dri/renderDN]\n", argv[0]);
	return FAIL;
}
