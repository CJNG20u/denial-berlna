// SPDX-License-Identifier: GPL-2.0-only
/*
 * P8-1 review H1/M1: a host-only LD_PRELOAD stub of the DRM KMS ioctls that
 * tools/kms-test/berlna-kms-test.c issues, so strict mode can be exercised
 * end to end without a phone. The "card" is a regular scratch file passed
 * with --card; every DRM ioctl ('d') on any fd is answered here, and poll()
 * and read() on the card fd deliver page-flip events at a fixed rate.
 *
 * It models the KMS API contract only (names, objects, events), not msm,
 * DSI or the panel. Environment:
 *   KSTUB_DRIVER       DRM_IOCTL_VERSION name          (msm-kms)
 *   KSTUB_CONNECTOR    connector type                  (16, DSI)
 *   KSTUB_W, KSTUB_H   running mode                    (1080, 2460)
 *   KSTUB_FLIP_US      microseconds per flip           (6944, ~144 Hz)
 *   KSTUB_FLIP_US_AT   per-flip override "N=US,M=US"    (none; 0-based flip index)
 *   KSTUB_STALL_AFTER  stop completing flips after N   (never)
 *   KSTUB_LOG          append one line per mode ioctl  (off)
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <poll.h>
#include <fcntl.h>
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <drm/drm.h>
#include <drm/drm_mode.h>

static int card = -1, pending, flips;
static uint64_t dumb_size;

/* Keep discovery off host devices. Eighth boot lost card0 on takeover. */
int open(const char *path, int flags, ...)
{
	mode_t mode = 0;

	if (flags & O_CREAT) {
		va_list ap;
		va_start(ap, flags);
		mode = va_arg(ap, int);
		va_end(ap);
	}
	if (!strncmp(path, "/dev/", 5)) {
		const char *scratch = getenv("KSTUB_CARD1");
		if (!scratch || strcmp(path, "/dev/dri/card1")) {
			errno = ENOENT;
			return -1;
		}
		path = scratch;
	}
	return openat(AT_FDCWD, path, flags, mode);
}

static long env(const char *name, long dflt)
{
	const char *v = getenv(name);

	return v && *v ? strtol(v, NULL, 0) : dflt;
}

static void logf_(const char *fmt, ...)
{
	const char *path = getenv("KSTUB_LOG");
	va_list ap;
	FILE *f;

	if (!path || !(f = fopen(path, "a")))
		return;
	va_start(ap, fmt);
	vfprintf(f, fmt, ap);
	va_end(ap);
	fputc('\n', f);
	fclose(f);
}

static void mode(struct drm_mode_modeinfo *m)
{
	memset(m, 0, sizeof(*m));
	m->hdisplay = env("KSTUB_W", 1080);
	m->vdisplay = env("KSTUB_H", 2460);
	m->htotal = m->hdisplay + 52;
	m->vtotal = m->vdisplay + 80;
	m->vrefresh = 144;
	m->clock = (uint64_t)m->htotal * m->vtotal * 144 / 1000;
	strcpy(m->name, "stub");
}

static int stub(int fd, unsigned long req, void *arg)
{
	switch (req) {
	case DRM_IOCTL_VERSION: {
		struct drm_version *v = arg;
		const char *name = getenv("KSTUB_DRIVER") ? getenv("KSTUB_DRIVER") : "msm-kms";
		size_t len = strlen(name);

		card = fd;
		if (v->name && v->name_len)
			memcpy(v->name, name, len < v->name_len ? len : v->name_len);
		v->name_len = len;
		return 0;
	}
	case DRM_IOCTL_SET_MASTER:
		return 0;
	case DRM_IOCTL_MODE_GETRESOURCES: {
		struct drm_mode_card_res *r = arg;

		int pair = getenv("KSTUB_CARD1") != NULL;
		if (r->connector_id_ptr && r->count_connectors >= 1U + pair) {
			uint32_t *ids = (void *)(uintptr_t)r->connector_id_ptr;
			ids[0] = pair ? 31 : 30;
			ids[pair] = 30;
		}
		if (r->crtc_id_ptr)
			*(uint32_t *)(uintptr_t)r->crtc_id_ptr = 20;
		if (r->encoder_id_ptr)
			*(uint32_t *)(uintptr_t)r->encoder_id_ptr = 25;
		r->count_connectors = 1 + pair;
		r->count_crtcs = r->count_encoders = 1;
		r->min_width = r->min_height = 1;
		r->max_width = r->max_height = 4096;
		return 0;
	}
	case DRM_IOCTL_MODE_GETCONNECTOR: {
		struct drm_mode_get_connector *c = arg;

		c->connector_type = c->connector_id == 31 ? DRM_MODE_CONNECTOR_WRITEBACK :
			env("KSTUB_CONNECTOR", DRM_MODE_CONNECTOR_DSI);
		c->connection = 1;
		c->encoder_id = 25;
		return 0;
	}
	case DRM_IOCTL_MODE_GETENCODER:
		((struct drm_mode_get_encoder *)arg)->crtc_id = 20;
		return 0;
	case DRM_IOCTL_MODE_GETCRTC: {
		struct drm_mode_crtc *c = arg;

		c->mode_valid = 1;
		mode(&c->mode);
		return 0;
	}
	case DRM_IOCTL_MODE_CREATE_DUMB: {
		struct drm_mode_create_dumb *d = arg;
		static uint32_t handle;

		d->pitch = d->width * 4;
		d->size = (uint64_t)d->pitch * d->height;
		d->handle = ++handle;
		/* Back both buffers with the scratch card file, page aligned. */
		dumb_size = (d->size + 0xffff) & ~(uint64_t)0xffff;
		if (ftruncate(fd, 2 * dumb_size))
			return -1;
		return 0;
	}
	case DRM_IOCTL_MODE_ADDFB2: {
		struct drm_mode_fb_cmd2 *f = arg;

		f->fb_id = 100 + f->handles[0];
		return 0;
	}
	case DRM_IOCTL_MODE_MAP_DUMB: {
		struct drm_mode_map_dumb *m = arg;

		m->offset = (m->handle - 1) * dumb_size;
		return 0;
	}
	case DRM_IOCTL_MODE_SETCRTC: {
		struct drm_mode_crtc *c = arg;
		struct drm_mode_modeinfo cur;

		mode(&cur);
		logf_("SETCRTC crtc=%u fb=%u mode=%ux%u same=%d", c->crtc_id, c->fb_id,
		      c->mode.hdisplay, c->mode.vdisplay, !memcmp(&cur, &c->mode, sizeof(cur)));
		return 0;
	}
	case DRM_IOCTL_MODE_PAGE_FLIP:
		pending = 1;
		return 0;
	}
	logf_("UNEXPECTED ioctl %#lx", req);
	return -1;
}

int ioctl(int fd, unsigned long req, ...)
{
	static int (*real)(int, unsigned long, ...);
	va_list ap;
	void *arg;

	va_start(ap, req);
	arg = va_arg(ap, void *);
	va_end(ap);
	if (_IOC_TYPE(req) == DRM_IOCTL_BASE)
		return stub(fd, req, arg);
	if (!real)
		real = (int (*)(int, unsigned long, ...))dlsym(RTLD_NEXT, "ioctl");
	return real(fd, req, arg);
}

/* Microseconds until flip N completes: KSTUB_FLIP_US, or the KSTUB_FLIP_US_AT
 * entry "N=US" for that flip (P8-1 re-review M1: a late final flip). */
static long flip_us(int n)
{
	const char *v = getenv("KSTUB_FLIP_US_AT");
	char *e;

	while (v && *v) {
		long at = strtol(v, &e, 0), us;

		if (e == v || *e != '=')
			break;
		v = e + 1;
		us = strtol(v, &e, 0);
		if (e == v)
			break;
		if (at == n)
			return us;
		v = *e == ',' ? e + 1 : e;
	}
	return env("KSTUB_FLIP_US", 6944);
}

/* glibc declares poll()'s array write-only; the stub must read fd from it. */
static int stub_poll(struct pollfd *p, nfds_t n, int timeout)
{
	static int (*real)(struct pollfd *, nfds_t, int);

	if (n == 1 && p->fd == card && card >= 0) {
		long stall = env("KSTUB_STALL_AFTER", -1);

		if (!pending || (stall >= 0 && flips >= stall)) {
			usleep(timeout > 0 ? timeout * 1000 : 0);
			return 0;
		}
		usleep(flip_us(flips));
		p->revents = POLLIN;
		return 1;
	}
	if (!real)
		real = (int (*)(struct pollfd *, nfds_t, int))dlsym(RTLD_NEXT, "poll");
	return real(p, n, timeout);
}

int poll(struct pollfd *p, nfds_t n, int timeout)
{
	return stub_poll(p, n, timeout);
}

int __poll_chk(struct pollfd *p, nfds_t n, int timeout, size_t len)
{
	(void)len;
	return stub_poll(p, n, timeout);
}

ssize_t read(int fd, void *buf, size_t len)
{
	static ssize_t (*real)(int, void *, size_t);

	if (fd == card && card >= 0 && pending && len >= sizeof(struct drm_event_vblank)) {
		struct drm_event_vblank e = { .base = { DRM_EVENT_FLIP_COMPLETE, sizeof(e) } };

		pending = 0;
		flips++;
		memcpy(buf, &e, sizeof(e));
		return sizeof(e);
	}
	if (!real)
		real = (ssize_t (*)(int, void *, size_t))dlsym(RTLD_NEXT, "read");
	return real(fd, buf, len);
}

ssize_t __read_chk(int fd, void *buf, size_t len, size_t buflen)
{
	(void)buflen;
	return read(fd, buf, len);
}
