// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 6D host tests of the SIMULATED handoff (kernel/phase6d/kms-sim.c).
 * Every pass here is a statement about the model, not about the phone.
 */
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include "kms-sim.h"

#define W 1080
#define H 2460
#define XR24 0x34325258u

static uint32_t *fb0, *fb1;
static const struct sim_config good = {
	.late_reset = true, .splash_mapped = true, .vtotal_fits = true,
	.panel_binds = true,
};

static void boot(struct sim *s, struct sim_config cfg)
{
	sim_boot(s, &cfg, fb0, fb1);
	assert(!s->violations);
}

static void steady(struct sim *s)
{
	assert(!s->violations && s->acm_up && s->l10c.on && s->l10c.uv == 880000);
	assert(s->owner == OWN_MSM);
}

/* The candidate as designed: seamless takeover, no reset, no rail change. */
static void takeover(void)
{
	struct sim s;

	boot(&s, good);
	assert(!sim_probe_all(&s));
	steady(&s);
	assert(s.panel_resets == 0 && s.prepares == 1 && s.scan == SCAN_MSM);
	assert(s.l10c.users == 2 && s.l6b.users == 1 && s.l12c.users == 1);
	assert(s.bias_on && s.bias_inherited);
	puts("PASS takeover: one owner throughout, no panel reset, L10C 2 users");
}

/* VTOTAL mismatch (e.g. the 6C 60 Hz mode): link and panel restart. */
static void restart(void)
{
	struct sim s;
	struct sim_config cfg = good;

	cfg.vtotal_fits = false;
	boot(&s, cfg);
	assert(!sim_probe_all(&s));
	steady(&s);
	assert(s.panel_resets == 1 && s.bias_inherited);
	assert(s.l6b.users == 1 && s.l10c.users == 2);
	puts("PASS restart: reset+ON+PPS on inherited bias, rails balanced");
}

/* Unpatched SC7280: probe-time reset darkens simpledrm's scanout. */
static void early_reset(void)
{
	struct sim s;
	struct sim_config cfg = good;

	cfg.late_reset = false;
	boot(&s, cfg);
	sim_probe_all(&s);
	assert(s.violations && s.panel_resets == 1);
	cfg.panel_binds = false;
	boot(&s, cfg);
	assert(sim_probe_all(&s) == -EPROBE_DEFER);
	assert(s.owner == OWN_SIMPLEDRM && s.scan == SCAN_DARK && s.violations);
	puts("PASS unpatched reset rejected: dark under simpledrm, forever if panel defers");
}

/* Patched, panel never binds: simpledrm console survives untouched. */
static void deferred(void)
{
	struct sim s;
	struct sim_config cfg = good;

	cfg.panel_binds = false;
	boot(&s, cfg);
	assert(sim_probe_all(&s) == -EPROBE_DEFER);
	assert(!s.violations && s.owner == OWN_SIMPLEDRM && s.scan == SCAN_SPLASH);
	assert(s.acm_up && s.l10c.users == 1);
	puts("PASS deferred panel: 5H console and ACM unchanged");
}

static void unmapped(void)
{
	struct sim s;
	struct sim_config cfg = good;

	cfg.splash_mapped = false;
	boot(&s, cfg);
	sim_probe_all(&s);
	assert(s.violations);
	puts("PASS missing identity map rejected (IOMMU fault on splash)");
}

/* CPU-rendered patterns, page flips, vblank latching and events. */
static void flips(void)
{
	struct sim s;
	uint32_t crc0, crc1;

	sim_pattern(fb0, W, H, 0);
	sim_pattern(fb1, W, H, 3);
	crc0 = sim_crc(fb0, W * H);
	crc1 = sim_crc(fb1, W * H);
	assert(crc0 != crc1);
	boot(&s, good);
	assert(!sim_probe_all(&s));
	assert(!sim_atomic_check(&s, W, H, 2540, XR24, 1));
	assert(sim_atomic_check(&s, W, 2408, 2540, XR24, 1) == -EINVAL);
	assert(sim_atomic_check(&s, W, H, 6096, XR24, 1) == -EINVAL);
	assert(sim_atomic_check(&s, W, H, 2540, 0x34325241u, 1) == -EINVAL);
	assert(sim_atomic_check(&s, W, H, 2540, XR24, 2) == -ENOSPC);
	sim_vblank(&s);
	assert(s.latched_crc == crc0 && s.events == 1);
	for (unsigned int i = 1; i <= 120; i++) {
		unsigned int back = i & 1;
		uint64_t before = s.vblanks;

		assert(!sim_commit_flip(&s, back));
		assert(sim_commit_flip(&s, back) == -EBUSY);
		/* Drawing into the other buffer never reaches the screen. */
		assert(s.latched_crc == (back ? crc0 : crc1));
		sim_vblank(&s);
		assert(s.vblanks == before + 1 && s.events == i + 1);
		assert(s.latched_crc == (back ? crc1 : crc0));
	}
	steady(&s);
	puts("PASS 120 flips: latched only at vblank, one event each, EBUSY on double flip");
}

/* Underrun is reported, then blank/unblank recovers; no automatic retry. */
static void recovery(void)
{
	struct sim s;
	struct sim_config cfg = good;
	uint64_t v;

	cfg.fail_pps_at = 3;
	boot(&s, cfg);
	assert(!sim_probe_all(&s));
	sim_underrun(&s);
	assert(s.violations == 1);
	s.violations = 0;
	assert(!sim_blank(&s));
	assert(s.l10c.on && s.l10c.users == 1 && s.acm_up && s.l6b.users == 0);
	assert(s.bias_on && s.l12c.on);	/* inherited bias: VDDI never dropped */
	v = s.vblanks;
	sim_vblank(&s);
	assert(s.vblanks == v);	/* no vblank while off */
	assert(sim_commit_flip(&s, 1) == -EINVAL);
	assert(!sim_unblank(&s));	/* prepare #2: reset + ON + PPS */
	assert(s.panel_resets == 1 && s.crtc_active);
	sim_vblank(&s);
	assert(s.vblanks == v + 1);
	assert(!sim_blank(&s));
	assert(sim_unblank(&s) == -EIO);	/* prepare #3: PPS failure */
	assert(!s.crtc_active && s.l10c.users == 1 && s.acm_up && s.l12c.on);
	assert(s.prepares == 3);	/* no automatic retry */
	assert(!s.violations);
	puts("PASS blank/unblank recovery, PPS failure contained, ACM and L10C kept");
}

/* Owned bias (future, needs an LCDB driver): balanced cold cycles. */
static void owned_bias(void)
{
	struct sim s;
	struct sim_config cfg = good;

	cfg.bias_owned = true;
	boot(&s, cfg);
	assert(!sim_probe_all(&s));
	assert(!s.bias_inherited && s.l12c.users == 1);
	for (int i = 0; i < 3; i++) {
		assert(!sim_blank(&s));
		assert(!s.bias_on && s.l12c.users == 0);
		assert(!sim_unblank(&s));
		assert(s.bias_on && s.l12c.users == 1);
	}
	steady(&s);
	puts("PASS owned bias: three cold cycles, VDDI refcount balanced");
}

/* The DSI PHY's own L10C reference keeps the link if USB lets go. */
static void shared_rail(void)
{
	struct sim s;

	boot(&s, good);
	assert(!sim_probe_all(&s));
	sim_usb_unbind(&s);
	assert(s.l10c.on && s.l10c.users == 1 && !s.violations);
	assert(!sim_blank(&s));
	assert(!s.l10c.on);	/* last user: rail off, as RPMh would */
	puts("PASS L10C: display holds its own reference, never drops USB's");
}

int main(void)
{
	fb0 = calloc((size_t)W * H, sizeof(*fb0));
	fb1 = calloc((size_t)W * H, sizeof(*fb1));
	assert(fb0 && fb1);
	takeover();
	restart();
	early_reset();
	deferred();
	unmapped();
	flips();
	recovery();
	owned_bias();
	shared_rail();
	free(fb0);
	free(fb1);
	puts("PASS 9 simulated handoff groups (SIMULATION ONLY)");
	return 0;
}
