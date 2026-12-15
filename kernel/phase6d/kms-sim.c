// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 6D SIMULATION of the berlna simpledrm-to-MSM handoff, atomic
 * flips, vblank and blank/unblank recovery. RAM only: every "rail",
 * "reset" and "scanout" below is a variable. Perpetua paths modelled:
 *   msm_mdss.c        msm_mdss_init() reset, msm_mdss_takeover()
 *   msm_kms.c         msm_drm_kms_init(), msm_kms_restart_display()
 *   dpu_kms.c         dpu_kms_take_over(), dpu_kms_end_boot_stream()
 *   dsi/dsi.c         msm_dsi_host_hold_boot_stream() at bind
 *   dsi/dsi_manager.c dsi_mgr_settle_boot_stream()
 *   dsi/phy/dsi_phy.c msm_dsi_phy_enable()/disable() vdds references
 *   panel-motorola-berlna-tianma.c (this directory) prepare/unprepare
 */
#include <errno.h>
#include <string.h>
#include "kms-sim.h"

#define L10C_UV 880000u
#define XRGB8888 0x34325258u	/* 'XR24' */

static void violation(struct sim *s, const char *why)
{
	s->violations++;
	s->last_violation = why;
}

static void get(struct sim_rail *r) { r->users++; r->on = true; }

static void put(struct sim *s, struct sim_rail *r)
{
	if (!r->users) {
		violation(s, "rail reference underflow");
		return;
	}
	/* RPMh: ABL's vote and Linux's share the APPS DRV. Last put drops it. */
	if (!--r->users)
		r->on = false;
}

static void check(struct sim *s)
{
	if (s->owner == OWN_SIMPLEDRM && s->scan == SCAN_DARK)
		violation(s, "simpledrm owns a dark scanout");
	if ((s->usb_holds_l10c || s->dsi_holds_l10c) && !s->l10c.on)
		violation(s, "L10C off under a holder");
	if (s->l10c.uv != L10C_UV)
		violation(s, "L10C retuned");
	if (s->usb_holds_l10c != s->acm_up)
		violation(s, "ACM state diverged from its PHY");
	if (s->bias_on && !s->l12c.on)
		violation(s, "panel bias without VDDI");
	if (s->msm_writes_before_owner)
		violation(s, "MDSS written under simpledrm");
}

uint32_t sim_crc(const uint32_t *buf, unsigned int n)
{
	uint32_t h = 2166136261u;	/* FNV-1a over pixels: a test checksum */

	for (unsigned int i = 0; i < n; i++)
		h = (h ^ buf[i]) * 16777619u;
	return h;
}

void sim_pattern(uint32_t *buf, unsigned int w, unsigned int h, unsigned int seed)
{
	static const uint32_t bars[8] = { 0xffffff, 0xffff00, 0x00ffff, 0x00ff00,
					  0xff00ff, 0xff0000, 0x0000ff, 0x000000 };

	for (unsigned int y = 0; y < h; y++)
		for (unsigned int x = 0; x < w; x++)
			buf[y * w + x] = y < h / 2 ? bars[(x * 8 / w + seed) % 8] :
				((x + seed) & 0xff) << 16 | (y & 0xff) << 8 | (seed & 0xff);
}

void sim_boot(struct sim *s, const struct sim_config *cfg, uint32_t *fb0, uint32_t *fb1)
{
	memset(s, 0, sizeof(*s));
	s->cfg = *cfg;
	/* ABL: splash scanning out, simpledrm bound to it, ACM up on L10C. */
	s->owner = OWN_SIMPLEDRM;
	s->scan = SCAN_SPLASH;
	s->l10c = (struct sim_rail){ L10C_UV, 1, true };
	s->usb_holds_l10c = s->acm_up = true;
	s->l6b.on = s->l12c.on = true;	/* ABL votes, no Linux reference */
	s->bias_on = s->bias_inherited = true;
	s->fb[0] = fb0;
	s->fb[1] = fb1;
	s->width = 1080;
	s->height = 2460;
	check(s);
}

static void power_link(struct sim *s, bool on)
{
	/* DSI host vdda (L6B) and PHY vdds (L10C) references, symmetric. */
	if (on) {
		get(&s->l6b);
		get(&s->l10c);
		s->dsi_holds_l10c = true;
	} else {
		s->dsi_holds_l10c = false;
		put(s, &s->l10c);
		put(s, &s->l6b);
	}
}

static int panel_prepare(struct sim *s)
{
	s->prepares++;
	if (s->stream_held && s->cfg.vtotal_fits)
		return 0;	/* host kept ABL's stream: touch nothing */
	if (!s->bias_on) {
		if (!s->cfg.bias_owned)
			return -ENODEV;
		get(&s->l12c);	/* cold: VDDI, LDO, NCP */
		s->panel_holds_vddi = true;
		s->bias_on = true;
	}
	s->panel_resets++;
	if (s->cfg.fail_pps_at == s->prepares) {
		if (!s->bias_inherited) {
			s->bias_on = false;
			s->panel_holds_vddi = false;
			put(s, &s->l12c);
		}
		return -EIO;
	}
	return 0;
}

static void panel_unprepare(struct sim *s)
{
	/* OFF table always; bias and VDDI only when owned. */
	if (s->bias_inherited)
		return;
	s->bias_on = false;
	s->panel_holds_vddi = false;
	put(s, &s->l12c);
}

/* Enable the CRTC/encoder/bridge chain once: the first modeset or unblank. */
static int enable_chain(struct sim *s)
{
	int ret;

	if (s->stream_held && !s->cfg.vtotal_fits) {
		/* dsi_mgr_settle_boot_stream: stop at the source, drop the hold. */
		s->stream_held = false;
		s->scan = SCAN_DARK;
		put(s, &s->l6b);
	}
	if (!s->stream_held)
		power_link(s, true);
	else {
		/* Taken over: PHY vdds is still enabled by msm_dsi_phy_enable. */
		get(&s->l10c);
		s->dsi_holds_l10c = true;
	}
	ret = panel_prepare(s);
	if (ret) {
		/* No retry and no inferred recovery: the chain stays off. */
		power_link(s, false);
		s->scan = SCAN_DARK;
		return ret;
	}
	s->stream_held = false;	/* the boot stream is used once */
	s->crtc_active = true;
	s->scan = SCAN_MSM;	/* the next vblank latches an MSM buffer */
	s->flip_pending = true;
	s->pending = s->front;
	return 0;
}

int sim_probe_all(struct sim *s)
{
	/* SMMU attach for stream 0x900/0x402. */
	if (!s->cfg.splash_mapped) {
		s->scan = SCAN_DARK;	/* every splash fetch faults */
		violation(s, "IOMMU fault on splash fetch");
	}
	/* msm_mdss_init(): reset now unless it waits for the takeover. */
	if (s->cfg.late_reset) {
		s->reset_pending = true;
	} else {
		s->msm_writes_before_owner++;
		s->scan = SCAN_DARK;
	}
	s->mdss_probed = true;
	check(s);
	s->msm_writes_before_owner = 0;	/* recorded once above */

	/* DSI bind: memory-region present, hold a running boot stream. */
	if (s->scan == SCAN_SPLASH) {
		s->stream_held = true;
		get(&s->l6b);
	}
	s->dsi_bound = true;

	/* Panel probe: lit iff ABL left it running (reset deasserted). */
	if (!s->cfg.panel_binds) {
		check(s);
		return -EPROBE_DEFER;	/* component master never binds */
	}
	/* A lit panel's rails are counted at probe; bias owned only if described. */
	if (s->scan == SCAN_SPLASH || s->bias_on) {
		get(&s->l12c);
		s->panel_holds_vddi = true;
		s->bias_inherited = !s->cfg.bias_owned;
	} else if (!s->cfg.bias_owned) {
		return -ENODEV;
	}
	s->panel_bound = true;

	/* msm_drm_kms_init(): running boot display, then take_over. */
	if (!(s->scan == SCAN_SPLASH && s->stream_held)) {
		/* restart: aperture removal, then the deferred core reset */
		s->owner = OWN_MSM;
		if (s->reset_pending) {
			s->reset_pending = false;
			s->scan = SCAN_DARK;
		}
		if (s->stream_held) {
			s->stream_held = false;
			put(s, &s->l6b);
		}
	} else {
		/* dpu_kms_take_over: CTL and INTF active; boot fb removed. */
		s->owner = OWN_MSM;
	}
	s->msm_bound = true;
	check(s);

	/* fbdev client's first commit. */
	int ret = enable_chain(s);

	check(s);
	return ret;
}

int sim_atomic_check(const struct sim *s, unsigned int w, unsigned int h,
		     unsigned int vtotal, uint32_t fourcc, unsigned int dsc_engines)
{
	if (!s->msm_bound)
		return -ENODEV;
	if (w != s->width || h != s->height || vtotal != 2540)
		return -EINVAL;	/* one fixed mode, no scaling */
	if (fourcc != XRGB8888)
		return -EINVAL;	/* CPU-rendered primary only */
	if (dsc_engines != 1)
		return -ENOSPC;	/* SC7280 catalog: DSC_0 only */
	return 0;
}

int sim_commit_flip(struct sim *s, unsigned int buffer)
{
	if (!s->crtc_active || buffer > 1)
		return -EINVAL;
	if (s->flip_pending)
		return -EBUSY;
	s->pending = buffer;
	s->flip_pending = true;
	return 0;
}

void sim_vblank(struct sim *s)
{
	if (!s->crtc_active)
		return;	/* no vblank progress while off */
	s->vblanks++;
	if (s->flip_pending) {
		s->front = s->pending;
		s->flip_pending = false;
		s->events++;
	}
	s->latched_crc = sim_crc(s->fb[s->front], s->width * s->height);
	check(s);
}

int sim_blank(struct sim *s)
{
	if (!s->crtc_active)
		return -EINVAL;
	if (s->flip_pending) {
		s->flip_pending = false;
		s->events++;	/* completed with the disable */
	}
	panel_unprepare(s);
	power_link(s, false);
	s->crtc_active = false;
	s->scan = SCAN_DARK;
	check(s);
	return 0;
}

int sim_unblank(struct sim *s)
{
	int ret;

	if (s->crtc_active || !s->msm_bound)
		return -EINVAL;
	ret = enable_chain(s);
	check(s);
	return ret;
}

void sim_underrun(struct sim *s)
{
	/* Reported, never retried automatically: the test drives recovery. */
	violation(s, "underrun");
}

void sim_usb_unbind(struct sim *s)
{
	s->usb_holds_l10c = s->acm_up = false;
	put(s, &s->l10c);
	check(s);
}
