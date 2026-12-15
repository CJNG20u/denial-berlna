/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Phase 6D SIMULATION. Models the order of ownership, rail references and
 * atomic state in the simpledrm-to-MSM handoff on RAM only. It contains no
 * driver code, register access or Linux API, and proves nothing about
 * hardware timing. Each step mirrors a named Perpetua code path (see
 * reports/phase-6d-progress.md); the model is only as good as that reading.
 */
#ifndef BERLNA_KMS_SIM_H
#define BERLNA_KMS_SIM_H
#include <stdbool.h>
#include <stdint.h>

#define EPROBE_DEFER 517	/* Linux internal errno, for the model only */

enum owner { OWN_NONE, OWN_SIMPLEDRM, OWN_MSM };
enum scanout { SCAN_DARK, SCAN_SPLASH, SCAN_MSM };

struct sim_config {
	bool late_reset;	/* 0001 patch: SC7280 + memory-region waits */
	bool splash_mapped;	/* iommu-addresses identity map present */
	bool vtotal_fits;	/* ABL's VTOTAL equals the mode's */
	bool panel_binds;	/* all panel suppliers present (else defers) */
	bool bias_owned;	/* avdd/avee supplies described */
	unsigned int fail_pps_at;	/* Nth panel prepare fails at PPS, 0 never */
};

struct sim_rail { unsigned int uv, users; bool on; };

struct sim {
	struct sim_config cfg;
	enum owner owner;
	enum scanout scan;
	unsigned int violations;
	const char *last_violation;
	/* Rails: L10C shared with USB, L6B DSI, L12C panel VDDI. */
	struct sim_rail l10c, l6b, l12c;
	bool acm_up, usb_holds_l10c, dsi_holds_l10c, panel_holds_vddi;
	bool bias_on, bias_inherited;
	/* Components and DPU state. */
	bool mdss_probed, dsi_bound, panel_bound, msm_bound;
	bool reset_pending, stream_held;
	unsigned int prepares, panel_resets;
	/* KMS. */
	bool crtc_active, flip_pending;
	unsigned int front, back, pending;
	uint64_t vblanks, events;
	uint32_t latched_crc;
	uint32_t *fb[2];
	unsigned int width, height, pitch;	/* pixels */
	unsigned int msm_writes_before_owner;
};

void sim_boot(struct sim *s, const struct sim_config *cfg, uint32_t *fb0, uint32_t *fb1);
int sim_probe_all(struct sim *s);
int sim_atomic_check(const struct sim *s, unsigned int w, unsigned int h,
		     unsigned int vtotal, uint32_t fourcc, unsigned int dsc_engines);
int sim_commit_flip(struct sim *s, unsigned int buffer);
void sim_vblank(struct sim *s);
int sim_blank(struct sim *s);
int sim_unblank(struct sim *s);
void sim_underrun(struct sim *s);
void sim_usb_unbind(struct sim *s);
uint32_t sim_crc(const uint32_t *buf, unsigned int n);
void sim_pattern(uint32_t *buf, unsigned int w, unsigned int h, unsigned int seed);
#endif
