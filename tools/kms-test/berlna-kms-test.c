// SPDX-License-Identifier: GPL-2.0-only
/*
 * berlna-kms-test: the smallest useful native display test for berlna.
 *
 * Phase 8B. Runs from the USB ACM shell of the RAM-only initramfs, after USB
 * diagnostics are proven, so a display failure never costs the console. No
 * GPU, Mesa, Wayland or libdrm: raw KMS ioctls on dumb buffers.
 *
 *   berlna-kms-test [--card PATH] [--any] [--seconds N] [--frames N]
 *                   [--touch EVDEV] [--selftest]
 *
 * 1. Opens the card whose kernel driver is "msm-kms" (--any: any KMS driver,
 *    for emulation) and finds the connected DSI connector (--any: any
 *    connector). P8-1 boots with msm.separate_gpu_kms=1, so MDSS registers
 *    msm_kms_driver, named "msm-kms" (Perpetua msm_drv.c); "msm" would be the
 *    combined KMS+GPU driver, which P8-1 must not get (P8-1 review H1).
 * 2. Keeps the CRTC and mode that are already running (ABL's or the takeover
 *    mode). It never picks a different timing: a connector without an active
 *    CRTC is a failure, not a modeset. Only the scanout buffer changes.
 * 3. Shows a pattern made for a phone camera: a white 8-pixel border (edge
 *    check), red/green/blue/yellow corner blocks for top-left/top-right/
 *    bottom-left/bottom-right (orientation), and eight vertical bars. A band
 *    moves down the screen while page flips succeed.
 * 4. Page-flips for --frames frames and reports the measured refresh rate.
 *    Success needs every one of them completed within --seconds: an
 *    incomplete run is failure 7, never KMS-FLIP-OK (P8-1 review M1).
 *    The deadline is checked again when each flip completes, so a required
 *    flip (the final one included) that completes late is not counted and
 *    the run fails with 7 (P8-1 re-review M1).
 * 5. With --touch, draws a cross where the digitizer reports contacts and
 *    prints each contact; the edge cases print min/max seen per axis.
 *
 * Every step prints one "KMS-..." marker to stdout and /dev/kmsg. Failures
 * print "KMS-FAIL <code> <reason>" and exit with that code:
 *   2 no card  3 no connector  4 no active CRTC/mode  5 buffers  6 scanout
 *   7 page flip timeout or incomplete run  8 touch device  9 internal
 * On exit the kernel's fbdev client restores the console (drm lastclose).
 * Markers go to /dev/kmsg before stdout, so a stalled ACM reader cannot hide
 * them from the kernel log.
 * A watchdog alarm ends the program after --seconds + 15 s. Its handler
 * writes only to /dev/kmsg, never to stdout (a full ACM pipe would block it),
 * then _exit(9). No signal can end an uninterruptible ioctl or kernel
 * cleanup: the operator's own elapsed-time abort covers those.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <linux/input.h>
#include <drm/drm.h>
#include <drm/drm_mode.h>

#define MAXN 32
/* The KMS-only msm driver selected by msm.separate_gpu_kms=1. */
#define STRICT_DRIVER "msm-kms"

static int kmsg = -1;

static void marker(const char *fmt, ...)
{
	char line[256];
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(line, sizeof(line) - 1, fmt, ap);
	va_end(ap);
	if (n < 0)
		return;
	if (n > (int)sizeof(line) - 2)
		n = sizeof(line) - 2;
	line[n++] = '\n';
	/* kmsg first: stdout (the ACM shell) may block if nobody reads it. */
	if (kmsg >= 0 && write(kmsg, line, n) < 0) { /* best effort */ }
	if (write(1, line, n) < 0) { /* the console may be gone; keep going */ }
}

static void fail(int code, const char *fmt, ...)
{
	char why[200];
	va_list ap;

	va_start(ap, fmt);
	vsnprintf(why, sizeof(why), fmt, ap);
	va_end(ap);
	marker("KMS-FAIL %d %s", code, why);
	exit(code);
}

static void on_alarm(int sig)
{
	(void)sig;
	static const char m[] = "KMS-FAIL 9 watchdog: the test exceeded its time limit\n";
	/* Never stdout here: a blocked ACM write would keep us alive. */
	if (kmsg >= 0 && write(kmsg, m, sizeof(m) - 1) < 0) { }
	_exit(9);
}

static int xioctl(int fd, unsigned long req, void *arg)
{
	int r;

	do
		r = ioctl(fd, req, arg);
	while (r == -1 && (errno == EINTR || errno == EAGAIN));
	return r;
}

static double now(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec + ts.tv_nsec / 1e9;
}

/* ---- drawing (pure, also exercised by --selftest) ---------------------- */

struct canvas {
	uint32_t *px;
	uint32_t w, h, stride; /* stride in pixels */
	int64_t cy0, cy1;      /* rows drawn: [cy0, cy1) */
	int64_t band, cx, cy;  /* what this buffer currently shows */
};

/* Redraw only rows [y0, y1); everything else in the buffer stays as is. */
static void clip(struct canvas *c, int64_t y0, int64_t y1)
{
	c->cy0 = y0 < 0 ? 0 : y0;
	c->cy1 = y1 > c->h ? c->h : y1;
}

enum { WHITE = 0xffffff, BLACK = 0, RED = 0xff0000, GREEN = 0x00ff00, BLUE = 0x0000ff,
       YELLOW = 0xffff00, CYAN = 0x00ffff, MAGENTA = 0xff00ff, GREY = 0x808080 };

static void rect(struct canvas *c, int64_t x0, int64_t y0, int64_t x1, int64_t y1, uint32_t rgb)
{
	if (x0 < 0) x0 = 0;
	if (y0 < c->cy0) y0 = c->cy0;
	if (x1 > c->w) x1 = c->w;
	if (y1 > c->cy1) y1 = c->cy1;
	for (int64_t y = y0; y < y1; y++)
		for (int64_t x = x0; x < x1; x++)
			c->px[y * c->stride + x] = rgb;
}

#define BORDER 8
#define CORNER 120

static void pattern(struct canvas *c, uint32_t band_y)
{
	static const uint32_t bars[8] = { WHITE, YELLOW, CYAN, GREEN, MAGENTA, RED, BLUE, GREY };
	uint32_t bar_w = c->w / 8;

	for (int i = 0; i < 8; i++)
		rect(c, (int64_t)i * bar_w, 0, i == 7 ? c->w : (int64_t)(i + 1) * bar_w, c->h, bars[i]);
	/* moving band: proves flips reach the panel */
	rect(c, 0, band_y, c->w, (int64_t)band_y + 40, BLACK);
	/* border, then the corner blocks inside it */
	rect(c, 0, 0, c->w, BORDER, WHITE);
	rect(c, 0, c->h - BORDER, c->w, c->h, WHITE);
	rect(c, 0, 0, BORDER, c->h, WHITE);
	rect(c, c->w - BORDER, 0, c->w, c->h, WHITE);
	rect(c, BORDER, BORDER, BORDER + CORNER, BORDER + CORNER, RED);
	rect(c, c->w - BORDER - CORNER, BORDER, c->w - BORDER, BORDER + CORNER, GREEN);
	rect(c, BORDER, c->h - BORDER - CORNER, BORDER + CORNER, c->h - BORDER, BLUE);
	rect(c, c->w - BORDER - CORNER, c->h - BORDER - CORNER, c->w - BORDER, c->h - BORDER, YELLOW);
}

static void cross(struct canvas *c, int64_t x, int64_t y, uint32_t rgb)
{
	rect(c, x - 60, y - 3, x + 61, y + 4, rgb);
	rect(c, x - 3, y - 60, x + 4, y + 61, rgb);
}

/* ---- touch ------------------------------------------------------------- */

struct touch {
	int fd;
	int32_t x, y, slot_x[10], slot_y[10], slot;
	int32_t minx, maxx, miny, maxy;
	int down, contacts;
};

static void touch_init(struct touch *t)
{
	memset(t, 0, sizeof(*t));
	t->fd = -1;
	t->minx = t->miny = INT32_MAX;
	t->maxx = t->maxy = INT32_MIN;
}

/* Consume one evdev event; returns 1 on a completed contact frame. */
static int touch_event(struct touch *t, const struct input_event *e)
{
	if (e->type == EV_ABS) {
		switch (e->code) {
		case ABS_MT_SLOT:
			t->slot = e->value >= 0 && e->value < 10 ? e->value : 0;
			break;
		case ABS_MT_POSITION_X:
			t->slot_x[t->slot] = e->value;
			if (t->slot == 0) t->x = e->value;
			break;
		case ABS_MT_POSITION_Y:
			t->slot_y[t->slot] = e->value;
			if (t->slot == 0) t->y = e->value;
			break;
		case ABS_MT_TRACKING_ID:
			if (e->value >= 0)
				t->down = 1;
			break;
		}
	} else if (e->type == EV_KEY && e->code == BTN_TOUCH) {
		t->down = e->value;
	} else if (e->type == EV_SYN && e->code == SYN_REPORT && t->down) {
		t->contacts++;
		if (t->x < t->minx) t->minx = t->x;
		if (t->x > t->maxx) t->maxx = t->x;
		if (t->y < t->miny) t->miny = t->y;
		if (t->y > t->maxy) t->maxy = t->y;
		return 1;
	}
	return 0;
}

/* ---- self test (no device): pattern geometry and touch parsing ---------- */

static int selftest(void)
{
	enum { W = 108, H = 246 };
	static uint32_t buf[W * H];
	struct canvas c = { buf, W, H, W, 0, H, 0, 0, 0 };
	struct touch t;
	struct input_event ev[] = {
		{ .type = EV_ABS, .code = ABS_MT_SLOT, .value = 0 },
		{ .type = EV_ABS, .code = ABS_MT_TRACKING_ID, .value = 7 },
		{ .type = EV_ABS, .code = ABS_MT_POSITION_X, .value = 0 },
		{ .type = EV_ABS, .code = ABS_MT_POSITION_Y, .value = 2459 },
		{ .type = EV_KEY, .code = BTN_TOUCH, .value = 1 },
		{ .type = EV_SYN, .code = SYN_REPORT },
		{ .type = EV_ABS, .code = ABS_MT_POSITION_X, .value = 1079 },
		{ .type = EV_ABS, .code = ABS_MT_POSITION_Y, .value = 0 },
		{ .type = EV_SYN, .code = SYN_REPORT },
		{ .type = EV_ABS, .code = ABS_MT_TRACKING_ID, .value = -1 },
		{ .type = EV_KEY, .code = BTN_TOUCH, .value = 0 },
		{ .type = EV_SYN, .code = SYN_REPORT },
	};
	int frames = 0;

	pattern(&c, 100);
	if (buf[0] != WHITE || buf[W - 1] != WHITE || buf[(H - 1) * W] != WHITE ||
	    buf[(H - 1) * W + W - 1] != WHITE)
		return 1;
	/* corner blocks are clipped on a tiny canvas but must not overrun it */
	cross(&c, -5, -5, BLACK);
	cross(&c, W + 100, H + 100, BLACK);
	rect(&c, -1000, -1000, 5000, 5000, GREY);
	if (buf[W * H - 1] != GREY)
		return 2;
	touch_init(&t);
	for (size_t i = 0; i < sizeof(ev) / sizeof(ev[0]); i++)
		frames += touch_event(&t, &ev[i]);
	if (frames != 2 || t.minx != 0 || t.maxx != 1079 || t.miny != 0 || t.maxy != 2459)
		return 3;
	return 0;
}

/* ---- KMS ---------------------------------------------------------------- */

struct fb {
	uint32_t handle, id, pitch;
	uint64_t size;
	uint32_t *map;
};

static int is_card(const char *path, int any, char *driver, size_t dlen)
{
	struct drm_version v = { 0 };
	struct drm_mode_card_res r = { 0 };
	int fd = open(path, O_RDWR | O_CLOEXEC);

	if (fd < 0)
		return -1;
	v.name = driver;
	v.name_len = dlen - 1;
	memset(driver, 0, dlen);
	if (xioctl(fd, DRM_IOCTL_VERSION, &v) || xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &r) ||
	    !r.count_crtcs || (!any && strcmp(driver, STRICT_DRIVER))) {
		marker("KMS-SKIP %s driver=%s crtcs=%u", path, driver, r.count_crtcs);
		close(fd);
		return -1;
	}
	return fd;
}

static void make_fb(int fd, struct fb *f, uint32_t w, uint32_t h)
{
	struct drm_mode_create_dumb cd = { .width = w, .height = h, .bpp = 32 };
	struct drm_mode_fb_cmd2 fc = { .width = w, .height = h, .pixel_format = 0x34325258 /* XR24 */ };
	struct drm_mode_map_dumb md = { 0 };
	void *p;

	if (xioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &cd))
		fail(5, "create dumb %ux%u: %s", w, h, strerror(errno));
	fc.handles[0] = cd.handle;
	fc.pitches[0] = cd.pitch;
	if (xioctl(fd, DRM_IOCTL_MODE_ADDFB2, &fc))
		fail(5, "addfb2: %s", strerror(errno));
	md.handle = cd.handle;
	if (xioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &md))
		fail(5, "map dumb: %s", strerror(errno));
	p = mmap(NULL, cd.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, md.offset);
	if (p == MAP_FAILED)
		fail(5, "mmap: %s", strerror(errno));
	*f = (struct fb){ cd.handle, fc.fb_id, cd.pitch, cd.size, p };
}

static int wait_flip(int fd, int timeout_ms)
{
	struct pollfd pfd = { .fd = fd, .events = POLLIN };
	char buf[256];
	ssize_t n;

	if (poll(&pfd, 1, timeout_ms) <= 0)
		return -1;
	n = read(fd, buf, sizeof(buf));
	for (ssize_t off = 0; n > 0 && off + (ssize_t)sizeof(struct drm_event) <= n;) {
		struct drm_event *e = (struct drm_event *)(buf + off);
		if (e->type == DRM_EVENT_FLIP_COMPLETE)
			return 0;
		if (!e->length)
			break;
		off += e->length;
	}
	return -1;
}

int main(int argc, char **argv)
{
	const char *card = NULL, *touch_path = NULL;
	int any = 0, seconds = 20, frames = 300;
	char driver[64], path[64];
	int fd = -1;

	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--selftest")) {
			int r = selftest();
			printf(r ? "KMS-SELFTEST FAIL %d\n" : "KMS-SELFTEST PASS\n", r);
			return r ? 9 : 0;
		} else if (!strcmp(argv[i], "--any")) {
			any = 1;
		} else if (i + 1 < argc && !strcmp(argv[i], "--card")) {
			card = argv[++i];
		} else if (i + 1 < argc && !strcmp(argv[i], "--touch")) {
			touch_path = argv[++i];
		} else if (i + 1 < argc && !strcmp(argv[i], "--seconds")) {
			seconds = atoi(argv[++i]);
		} else if (i + 1 < argc && !strcmp(argv[i], "--frames")) {
			frames = atoi(argv[++i]);
		} else {
			fprintf(stderr, "usage: %s [--card PATH] [--any] [--seconds N] [--frames N] "
					"[--touch EVDEV] [--selftest]\n", argv[0]);
			return 9;
		}
	}
	if (seconds < 1 || seconds > 600 || frames < 1 || frames > 100000)
		fail(9, "--seconds must be 1..600 and --frames 1..100000");
	kmsg = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
	signal(SIGALRM, on_alarm);
	alarm(seconds + 15);
	marker("KMS-START seconds=%d frames=%d touch=%s", seconds, frames, touch_path ? touch_path : "off");

	if (card) {
		fd = is_card(card, any, driver, sizeof(driver));
		snprintf(path, sizeof(path), "%s", card);
	} else {
		for (int i = 0; i < 8 && fd < 0; i++) {
			snprintf(path, sizeof(path), "/dev/dri/card%d", i);
			fd = is_card(path, any, driver, sizeof(driver));
		}
	}
	if (fd < 0)
		fail(2, "no %s KMS card%s%s", any ? "" : STRICT_DRIVER, card ? " at " : "", card ? card : "");
	marker("KMS-OPEN %s driver=%s", path, driver);
	if (xioctl(fd, DRM_IOCTL_SET_MASTER, NULL))
		marker("KMS-NOTE not DRM master (%s); continuing", strerror(errno));

	uint32_t conn_ids[MAXN], crtc_ids[MAXN], enc_ids[MAXN];
	struct drm_mode_card_res res = { 0 };
	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res))
		fail(3, "resources: %s", strerror(errno));
	if (res.count_connectors > MAXN || res.count_crtcs > MAXN || res.count_encoders > MAXN)
		fail(9, "too many KMS objects");
	res.connector_id_ptr = (uintptr_t)conn_ids;
	res.crtc_id_ptr = (uintptr_t)crtc_ids;
	res.encoder_id_ptr = (uintptr_t)enc_ids;
	res.count_fbs = 0;
	res.fb_id_ptr = 0;
	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res))
		fail(3, "resources: %s", strerror(errno));

	struct drm_mode_get_connector conn = { 0 };
	uint32_t conn_id = 0;
	for (uint32_t i = 0; i < res.count_connectors && !conn_id; i++) {
		struct drm_mode_get_connector c = { .connector_id = conn_ids[i] };
		if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &c))
			continue;
		marker("KMS-CONNECTOR id=%u type=%u status=%u encoder=%u", c.connector_id,
		       c.connector_type, c.connection, c.encoder_id);
		if (c.connection == 1 && (any || c.connector_type == DRM_MODE_CONNECTOR_DSI)) {
			conn = c;
			conn_id = c.connector_id;
		}
	}
	if (!conn_id)
		fail(3, "no connected %s connector", any ? "" : "DSI");

	/* Keep what is running: the encoder's CRTC and its current mode. */
	struct drm_mode_get_encoder enc = { .encoder_id = conn.encoder_id };
	if (!conn.encoder_id || xioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) || !enc.crtc_id)
		fail(4, "connector %u has no active encoder/CRTC; refusing to choose a mode", conn_id);
	struct drm_mode_crtc crtc = { .crtc_id = enc.crtc_id };
	if (xioctl(fd, DRM_IOCTL_MODE_GETCRTC, &crtc) || !crtc.mode_valid)
		fail(4, "CRTC %u has no valid running mode; refusing to choose one", enc.crtc_id);
	struct drm_mode_modeinfo mode = crtc.mode;
	marker("KMS-MODE crtc=%u %ux%u@%u clock=%ukHz htotal=%u vtotal=%u (kept, not changed)",
	       crtc.crtc_id, mode.hdisplay, mode.vdisplay, mode.vrefresh, mode.clock,
	       mode.htotal, mode.vtotal);
	if (!any && (mode.hdisplay != 1080 || mode.vdisplay != 2460))
		fail(4, "running mode %ux%u is not the panel's 1080x2460", mode.hdisplay, mode.vdisplay);

	struct fb fb[2];
	make_fb(fd, &fb[0], mode.hdisplay, mode.vdisplay);
	make_fb(fd, &fb[1], mode.hdisplay, mode.vdisplay);
	struct canvas cv[2];
	for (int i = 0; i < 2; i++) {
		cv[i] = (struct canvas){ fb[i].map, mode.hdisplay, mode.vdisplay, fb[i].pitch / 4,
					 0, mode.vdisplay, 0, -1, -1 };
		pattern(&cv[i], 0);
	}
	marker("KMS-BUFFERS 2x %ux%u XR24 pitch=%u", mode.hdisplay, mode.vdisplay, fb[0].pitch);

	struct drm_mode_crtc set = { .crtc_id = crtc.crtc_id, .fb_id = fb[0].id, .mode = mode,
				     .mode_valid = 1, .count_connectors = 1,
				     .set_connectors_ptr = (uintptr_t)&conn_id };
	if (xioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set))
		fail(6, "scanout of the test pattern: %s", strerror(errno));
	marker("KMS-SCANOUT pattern on screen: white border, corners TL red TR green BL blue BR yellow");

	struct touch t;
	touch_init(&t);
	if (touch_path) {
		t.fd = open(touch_path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
		if (t.fd < 0)
			fail(8, "touch %s: %s", touch_path, strerror(errno));
		marker("KMS-TOUCH-OPEN %s; touch the four corners and the edges", touch_path);
	}

	double start = now(), first = 0, last = 0, end = start + seconds;
	int done = 0, cur = 1;
	uint32_t band = 0;
	while (done < frames || (t.fd >= 0 && now() < end)) {
		if (now() >= end)
			break;
		struct input_event ev[64];
		ssize_t n = t.fd >= 0 ? read(t.fd, ev, sizeof(ev)) : -1;
		for (ssize_t i = 0; n > 0 && i < n / (ssize_t)sizeof(ev[0]); i++)
			if (touch_event(&t, &ev[i]) && (t.contacts % 10) == 1)
				marker("KMS-TOUCH x=%d y=%d contacts=%d", t.x, t.y, t.contacts);
		band = (band + 8) % (mode.vdisplay > 40 ? mode.vdisplay - 40 : 1);
		/* Repaint only what changed in this buffer since it was last shown:
		 * the old and new band rows, and the old and new cross rows. */
		struct canvas *c = &cv[cur];
		int64_t nx = t.contacts ? t.x : -1, ny = t.contacts ? t.y : -1;
		int64_t rows[4][2] = { { c->band, c->band + 40 }, { band, (int64_t)band + 40 },
				       { c->cy - 60, c->cy + 61 }, { ny - 60, ny + 61 } };
		for (int r = 0; r < 4; r++) {
			if (r >= 2 && rows[r][0] < -60)
				continue; /* no cross */
			clip(c, rows[r][0], rows[r][1]);
			pattern(c, band);
			if (ny >= 0)
				cross(c, nx, ny, BLACK);
		}
		clip(c, 0, c->h);
		c->band = band;
		c->cx = nx;
		c->cy = ny;
		struct drm_mode_crtc_page_flip pf = { .crtc_id = crtc.crtc_id, .fb_id = fb[cur].id,
						     .flags = DRM_MODE_PAGE_FLIP_EVENT };
		if (xioctl(fd, DRM_IOCTL_MODE_PAGE_FLIP, &pf))
			fail(7, "page flip %d: %s", done, strerror(errno));
		if (wait_flip(fd, 1000))
			fail(7, "no flip completion within 1 s at frame %d", done);
		double completed = now();
		if (completed > end) {
			/* A required flip that completes after the deadline does not
			 * count, the last one included (P8-1 re-review M1). Extra
			 * flips during a touch session past --frames are just dropped. */
			if (done < frames)
				fail(7, "incomplete: %d of %d flips within %d s; flip %d completed %.3f s late",
				     done, frames, seconds, done + 1, completed - end);
			break;
		}
		last = completed;
		if (!done)
			first = last;
		done++;
		cur ^= 1;
	}
	if (done < frames)
		fail(7, "incomplete: %d of %d flips within %d s", done, frames, seconds);
	if (done > 1 && last > first)
		marker("KMS-FLIP-OK frames=%d measured=%.1fHz expected=%u", done, (done - 1) / (last - first),
		       mode.vrefresh);
	else
		marker("KMS-FLIP-OK frames=%d", done);
	if (t.fd >= 0) {
		if (t.contacts)
			marker("KMS-TOUCH-SUMMARY contacts=%d x=%d..%d y=%d..%d (panel 0..%u, 0..%u)", t.contacts,
			       t.minx, t.maxx, t.miny, t.maxy, mode.hdisplay - 1, mode.vdisplay - 1);
		else
			marker("KMS-TOUCH-SUMMARY contacts=0 (no touch reported)");
	}
	marker("KMS-DONE ok; console returns on exit");
	return 0;
}
