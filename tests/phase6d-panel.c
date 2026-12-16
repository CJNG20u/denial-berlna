// SPDX-License-Identifier: GPL-2.0-only
/*
 * P8-1 review H2: host regression tests of the REAL panel driver source
 * (kernel/phase6d/panel-motorola-berlna-tianma.c) compiled against a minimal
 * shim of the Linux APIs it calls. The shim models regulator reference
 * counting as the pinned core does (drivers/regulator/core.c: the last
 * consumer enable dropped turns the rail off; a put while enabled WARNs and
 * leaks the rail's use count), devres release after a failed probe, and
 * injectable GPIO and DSI attach failures.
 *
 * What passes here is a statement about the driver's reference counting,
 * not about the phone: the actual rail response is Inaccessible on the host.
 *
 * Built by tests/check-phase6d.sh: the driver's #include lines resolve to
 * empty headers, and commands.h is a zero-filled table of the right size.
 */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

/* ---- shim ---------------------------------------------------------------- */

#define EPROBE_DEFER 517
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define IS_ERR(p) ((unsigned long)(p) >= (unsigned long)-4095)
#define PTR_ERR(p) ((long)(p))
#define ERR_PTR(e) ((void *)(long)(e))
#define MODULE_DEVICE_TABLE(a, b)
#define MODULE_DESCRIPTION(s)
#define MODULE_LICENSE(s)
#define module_mipi_dsi_driver(d)

static int violations, warns;
static const char *last_violation;
#define VIOLATION(why) do { violations++; last_violation = (why); } while (0)
#define WARN_ON(c) ({ bool _c = (c); if (_c) VIOLATION("WARN_ON"); _c; })

struct mutex { int held; };
#define DEFINE_MUTEX(m) struct mutex m
static void mutex_lock(struct mutex *m) { assert(!m->held); m->held = 1; }
static void mutex_unlock(struct mutex *m) { assert(m->held); m->held = 0; }

static void msleep(unsigned int ms) { (void)ms; }
static void usleep_range(unsigned long a, unsigned long b) { (void)a; (void)b; }

struct device { const char *name; };

static int dev_err_probe(const struct device *d, int err, const char *fmt, ...)
{
	(void)d; (void)fmt;
	return err;
}
#define dev_err(d, ...) ((void)(d))
#define dev_warn(d, ...) ((void)(d), warns++)

/* Regulators: the rail and its consumers, as core.c counts them. */
struct rail { const char *name; bool on; int use_count, off_events, handles; };
struct regulator { struct rail *rail; int enable_count; };
static struct rail l12c, avdd_rail, avee_rail;
static bool have_bias;	/* avdd/avee described in the DT */

static struct regulator *reg_new(struct rail *r)
{
	struct regulator *g = calloc(1, sizeof(*g));

	g->rail = r;
	r->handles++;
	return g;
}

static struct regulator *regulator_get(struct device *d, const char *id)
{
	(void)d;
	assert(!strcmp(id, "vddi"));
	return reg_new(&l12c);
}

static struct regulator *regulator_get_optional(struct device *d, const char *id)
{
	(void)d;
	if (!have_bias)
		return ERR_PTR(-ENODEV);
	return reg_new(!strcmp(id, "avdd") ? &avdd_rail : &avee_rail);
}

static int regulator_enable(struct regulator *g)
{
	g->enable_count++;
	g->rail->use_count++;
	g->rail->on = true;
	return 0;
}

static int regulator_disable(struct regulator *g)
{
	if (!g->enable_count) {
		VIOLATION("unbalanced disable");
		return -EIO;
	}
	g->enable_count--;
	if (!--g->rail->use_count) {
		g->rail->on = false;
		g->rail->off_events++;
	}
	return 0;
}

static void regulator_put(struct regulator *g)
{
	if (!g || IS_ERR(g))
		return;
	if (g->enable_count)	/* core.c _regulator_put: WARN, count leaks */
		VIOLATION("put while enabled");
	g->rail->handles--;
	free(g);
}

/* GPIO 44, active low: ABL leaves a lit panel output-high (not in reset). */
enum { GPIOD_ASIS };
enum { GPIO_LINE_DIRECTION_OUT = 0, GPIO_LINE_DIRECTION_IN = 1 };
struct gpio_desc { int dir, value; };
static struct gpio_desc gpio44;
static int fail_direction_output;

/* devres: what a failed probe or unbind releases. */
static void *devres[8];
static int ndevres;

static struct gpio_desc *devm_gpiod_get(struct device *d, const char *id, int flags)
{
	(void)d; (void)id; (void)flags;
	return &gpio44;
}
static int gpiod_get_direction(struct gpio_desc *g) { return g->dir; }
/* GPIO_ACTIVE_LOW: the logical value is the inverse of the raw level. */
static int gpiod_get_value_cansleep(struct gpio_desc *g) { return !g->value; }
static void gpiod_set_value_cansleep(struct gpio_desc *g, int v) { g->value = !v; }
static int gpiod_direction_output(struct gpio_desc *g, int v)
{
	if (fail_direction_output) {
		fail_direction_output--;
		return -EIO;
	}
	g->dir = GPIO_LINE_DIRECTION_OUT;
	g->value = !v;
	return 0;
}

/* DRM, DSC and DSI: only what the driver touches. */
#define DRM_MODE_CONNECTOR_DSI 16
#define DRM_MODE_TYPE_PREFERRED (1 << 3)
#define DRM_MODE_TYPE_DRIVER (1 << 6)
#define MIPI_DSI_FMT_RGB888 0
#define MIPI_DSI_MODE_VIDEO (1 << 0)
#define MIPI_DSI_MODE_VIDEO_BURST (1 << 1)
#define MIPI_DSI_MODE_LPM (1 << 11)
#define MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT (1 << 14)
#define MIPI_DSI_MSG_USE_LPM (1 << 0)

struct drm_connector { int unused; };
struct drm_display_mode {
	int clock, hdisplay, hsync_start, hsync_end, htotal;
	int vdisplay, vsync_start, vsync_end, vtotal, width_mm, height_mm, type;
};
struct drm_dsc_config {
	int dsc_version_major, dsc_version_minor, pic_width, pic_height;
	int slice_width, slice_height, slice_count, bits_per_component, bits_per_pixel;
	bool block_pred_enable;
};
struct drm_dsc_picture_parameter_set { unsigned char b[128]; };
static void drm_dsc_pps_payload_pack(struct drm_dsc_picture_parameter_set *p,
				     const struct drm_dsc_config *c)
{
	(void)c;
	memset(p, 0, sizeof(*p));
}

struct drm_panel;
struct drm_panel_funcs {
	int (*prepare)(struct drm_panel *);
	int (*unprepare)(struct drm_panel *);
	int (*get_modes)(struct drm_panel *, struct drm_connector *);
};
struct drm_panel { const struct drm_panel_funcs *funcs; bool prepare_prev_first; };
static int panels_added;
static void drm_panel_add(struct drm_panel *p) { (void)p; panels_added++; }
static void drm_panel_remove(struct drm_panel *p) { (void)p; panels_added--; }
static int drm_connector_helper_get_modes_fixed(struct drm_connector *c,
						const struct drm_display_mode *m)
{
	(void)c; (void)m;
	return 1;
}

static void *devm_panel_alloc(struct device *d, size_t size, size_t off,
			      const struct drm_panel_funcs *funcs)
{
	char *p = calloc(1, size);

	(void)d;
	((struct drm_panel *)(p + off))->funcs = funcs;
	assert(ndevres < 8);
	devres[ndevres++] = p;
	return p;
}
#define devm_drm_panel_alloc(dev, type, member, funcs, ct) \
	((type *)devm_panel_alloc(dev, sizeof(type), offsetof(type, member), funcs))

struct mipi_dsi_msg {
	unsigned int channel;
	unsigned char type;
	unsigned int flags;
	size_t tx_len;
	const void *tx_buf;
};
struct mipi_dsi_host;
struct mipi_dsi_host_ops {
	ssize_t (*transfer)(struct mipi_dsi_host *, const struct mipi_dsi_msg *);
};
struct mipi_dsi_host { const struct mipi_dsi_host_ops *ops; bool boot_stream; };
struct mipi_dsi_device {
	struct device dev;
	struct mipi_dsi_host *host;
	unsigned int channel, lanes;
	int format;
	unsigned long mode_flags;
	struct drm_dsc_config *dsc;
	void *drvdata;
};
struct mipi_dsi_multi_context { struct mipi_dsi_device *dsi; int accum_err; };
static int transfers, attach_fail_left, attach_error, attached;

static ssize_t host_transfer(struct mipi_dsi_host *h, const struct mipi_dsi_msg *m)
{
	(void)h;
	transfers++;
	return m->tx_len;
}
static const struct mipi_dsi_host_ops host_ops = { .transfer = host_transfer };

static void mipi_dsi_msleep(struct mipi_dsi_multi_context *c, unsigned int ms) { (void)c; (void)ms; }
static void mipi_dsi_picture_parameter_set_multi(struct mipi_dsi_multi_context *c,
						  const struct drm_dsc_picture_parameter_set *p)
{
	(void)p;
	if (!c->accum_err)
		transfers++;
}
static int mipi_dsi_attach(struct mipi_dsi_device *d)
{
	(void)d;
	if (attach_fail_left) {
		attach_fail_left--;
		return attach_error;
	}
	attached++;
	return 0;
}
static int mipi_dsi_detach(struct mipi_dsi_device *d) { (void)d; attached--; return 0; }
static void mipi_dsi_set_drvdata(struct mipi_dsi_device *d, void *p) { d->drvdata = p; }
static void *mipi_dsi_get_drvdata(struct mipi_dsi_device *d) { return d->drvdata; }

struct of_device_id { char compatible[128]; };
struct mipi_dsi_driver {
	int (*probe)(struct mipi_dsi_device *);
	void (*remove)(struct mipi_dsi_device *);
	struct { const char *name; const struct of_device_id *of_match_table; } driver;
};

/* ---- the driver under test ---------------------------------------------- */

#include "panel-motorola-berlna-tianma.c"

/* ---- harness ------------------------------------------------------------- */

static struct mipi_dsi_host host = { .ops = &host_ops };
static struct mipi_dsi_device dsi = { .dev = { "panel@0" }, .host = &host };

static void release_devres(void)
{
	while (ndevres)
		free(devres[--ndevres]);
}

/* The driver core: a failed probe releases devres at once. */
static int probe(void)
{
	int ret = tianma_driver.probe(&dsi);

	if (ret)
		release_devres();
	return ret;
}

static void unbind(void)
{
	tianma_driver.remove(&dsi);
	release_devres();
}

/* ABL handoff: panel lit, L12C on with no Linux consumer, bias as given. */
static void boot(bool lit, bool bias)
{
	if (ndevres)
		release_devres();
	memset(&tianma_parked, 0, sizeof(tianma_parked));
	l12c = (struct rail){ .name = "l12c", .on = true };
	avdd_rail = (struct rail){ .name = "avdd", .on = lit };
	avee_rail = (struct rail){ .name = "avee", .on = lit };
	have_bias = bias;
	gpio44 = lit ? (struct gpio_desc){ GPIO_LINE_DIRECTION_OUT, 1 }
		     : (struct gpio_desc){ GPIO_LINE_DIRECTION_IN, 0 };
	violations = warns = transfers = attached = panels_added = 0;
	fail_direction_output = attach_fail_left = 0;
	last_violation = "";
	host.boot_stream = false;
}

/* L12C held by exactly one Linux vote and never switched off. */
static void vddi_held_once(const char *when)
{
	if (!l12c.on || l12c.use_count != 1 || l12c.off_events || violations) {
		fprintf(stderr, "FAIL %s: l12c on=%d use=%d off=%d violations=%d (%s)\n", when,
			l12c.on, l12c.use_count, l12c.off_events, violations, last_violation);
		exit(1);
	}
}

static void lit_ok(void)
{
	boot(true, false);
	assert(!probe());
	vddi_held_once("lit probe");
	assert(attached == 1 && panels_added == 1 && l12c.handles == 1);
	puts("PASS lit panel, inherited bias: probe holds one VDDI vote");
}

static void gpio_failure_then_reprobe(void)
{
	boot(true, false);
	fail_direction_output = 1;
	assert(probe() == -EIO);
	vddi_held_once("after GPIO direction failure");
	assert(l12c.handles == 1 && tianma_parked.dev == &dsi.dev && !attached);
	assert(!probe());
	vddi_held_once("reprobe after GPIO failure");
	assert(l12c.handles == 1 && !tianma_parked.dev && attached == 1);
	puts("PASS GPIO direction failure keeps VDDI on; reprobe adopts it (1 vote)");
}

static void attach_failures_then_reprobe(int error, int times)
{
	boot(true, false);
	attach_fail_left = times;
	attach_error = error;
	for (int i = 0; i < times; i++) {
		assert(probe() == error);
		vddi_held_once("after DSI attach failure");
		assert(l12c.handles == 1 && !panels_added && !attached);
	}
	assert(!probe());
	vddi_held_once("reprobe after DSI attach failures");
	assert(l12c.handles == 1 && attached == 1 && panels_added == 1);
	printf("PASS %d DSI attach failures (%d) keep one VDDI vote; reprobe adopts it\n",
	       times, error);
}

static void unbind_rebind(void)
{
	boot(true, false);
	assert(!probe());
	unbind();
	vddi_held_once("after unbind");
	assert(l12c.handles == 1 && !attached && !panels_added);
	assert(!probe());
	vddi_held_once("after rebind");
	puts("PASS unbind parks VDDI (no put while enabled); rebind holds one vote");
}

static void cold_without_bias(void)
{
	boot(false, false);
	assert(probe() == -ENODEV);
	assert(!l12c.use_count && !l12c.handles && !violations && !tianma_parked.dev);
	puts("PASS cold start without bias refused; nothing held, handles put");
}

static void owned_bias(void)
{
	struct tianma *t;

	boot(true, true);
	attach_fail_left = 1;
	attach_error = -EINVAL;
	assert(probe() == -EINVAL);
	assert(l12c.on && avdd_rail.on && avee_rail.on && !violations);
	assert(l12c.use_count == 1 && avdd_rail.use_count == 1 && avee_rail.use_count == 1);
	assert(!probe());
	assert(l12c.use_count == 1 && avdd_rail.use_count == 1 && avee_rail.use_count == 1);
	t = mipi_dsi_get_drvdata(&dsi);
	/* First prepare restarts the stopped stream, then a full unprepare. */
	assert(!t->panel.funcs->prepare(&t->panel));
	assert(transfers == TM_ON_COUNT + 1 && l12c.use_count == 1);
	assert(!t->panel.funcs->unprepare(&t->panel));
	assert(!l12c.on && !avdd_rail.on && !avee_rail.on && !violations);
	unbind();
	assert(!l12c.handles && !avdd_rail.handles && !avee_rail.handles && !violations);
	puts("PASS owned bias: failure parks all three; unprepare then unbind puts handles");
}

static void lit_prepare_paths(void)
{
	struct tianma *t;

	boot(true, false);
	host.boot_stream = true;
	assert(!probe());
	t = mipi_dsi_get_drvdata(&dsi);
	assert(!t->panel.funcs->prepare(&t->panel) && transfers == 0);
	assert(!t->panel.funcs->unprepare(&t->panel));
	vddi_held_once("unprepare with inherited bias");
	assert(transfers == TM_OFF_COUNT);
	puts("PASS retained stream: no packets on prepare; unprepare keeps VDDI");
}

int main(void)
{
	lit_ok();
	gpio_failure_then_reprobe();
	attach_failures_then_reprobe(-EPROBE_DEFER, 5);
	attach_failures_then_reprobe(-EINVAL, 1);
	unbind_rebind();
	cold_without_bias();
	owned_bias();
	lit_prepare_paths();
	release_devres();
	puts("PASS panel driver fault and reprobe paths (host shim, not hardware)");
	return 0;
}
