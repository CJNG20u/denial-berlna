// SPDX-License-Identifier: GPL-2.0-only
#include <arpa/inet.h>
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "panel.h"

typedef uint8_t u8;
typedef uint16_t u16, __be16;
typedef uint32_t u32;
typedef uint64_t u64;
#define __packed __attribute__((packed))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof(*(a)))
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
#define BIT(n) (1U << (n))
#define BUILD_BUG_ON(x) _Static_assert(!(x), "layout")
#define WARN_ON_ONCE(x) ((x) ? (abort(), 1) : 0)
#define cpu_to_be16 htons
#define DP_SDP_PPS_HEADER_PAYLOAD_BYTES_MINUS_1 127
#define EXPORT_SYMBOL(x)
#define DRM_DEBUG_KMS(...) abort()
#include "helpers.h"
#include "phase6c-link.h"

int main(void)
{
	struct drm_dsc_config p = BERLNA_DSC;
	struct msm_display_dsc_info l = { .config = p, .slice_per_pkt = SLICES };
	struct drm_dsc_picture_parameter_set packed;
	char expected[128];

	assert(!sde_dsc_populate_dsc_config(&l.config, 0));
	assert(!sde_dsc_populate_dsc_private_params(&l, WIDTH_PX));
	assert(l.bytes_in_slice == 540 && l.bytes_per_pkt == 1080);
	assert(l.pkt_per_line == 1 && !l.eol_byte_num && l.pclk_per_line == 360);
	assert(!sde_dsc_create_pps_buf_cmd(&l, expected, 0, sizeof(expected)));

	/* P dsi_populate_dsc_params, DSC 1.1, 8 bpc branch. */
	p.convert_rgb = true;
	drm_dsc_set_const_params(&p);
	drm_dsc_set_rc_buf_thresh(&p);
	assert(!drm_dsc_setup_rc_params(&p, DRM_DSC_1_1_PRE_SCR));
	p.initial_scale_value = drm_dsc_initial_scale_value(&p);
	p.line_buf_depth = p.bits_per_component + 1;
	assert(!drm_dsc_compute_rc_parameters(&p));
	assert(p.slice_chunk_size == 540 && p.initial_xmit_delay == 512);
	check_link(&p);
	drm_dsc_pps_payload_pack(&packed, &p);
	for (size_t i = 0; i < sizeof(expected); i++)
		if (((unsigned char *)&packed)[i] != (unsigned char)expected[i]) {
			fprintf(stderr, "PPS differs at byte %zu\n", i);
			return 1;
		}
	puts("PASS 128/128 PPS bytes and downstream packet calculations");
}
