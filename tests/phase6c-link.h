// SPDX-License-Identifier: GPL-2.0-only
/* Minimal host types for pinned, unmodified calculation functions. */
typedef int32_t s32;
#define DSI_DEBUG(...)
#define DSI_ERR(...) abort()
#define pr_err(...)
#define drm_warn_once(...) abort()
#define max(a, b) ((a) > (b) ? (a) : (b))
#define do_div(a, b) ((a) /= (b))
#define mult_frac(a, b, c) ((u64)(a) * (b) / (c))
#define MIPI_DSI_MODE_VIDEO BIT(0)
#define MIPI_DSI_MODE_VIDEO_BURST BIT(1)
#define MIPI_DSI_MODE_LPM BIT(11)
#define MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT BIT(13)
struct drm_display_mode {
	u32 clock, hdisplay, htotal, vdisplay, vtotal, vsync_start, vsync_end;
};
struct mipi_dsi_host { int unused; };
enum drm_mode_status { MODE_OK, MODE_H_ILLEGAL, MODE_V_ILLEGAL };
#define msm_dsi_host_is_wide_bus_enabled(h) false
struct msm_dsi_host {
	struct mipi_dsi_host base;
	struct drm_display_mode *mode;
	struct drm_dsc_config *dsc;
	u32 mode_flags, lanes, dsc_slice_per_pkt, video_word;
	bool cphy_mode;
};
#define to_msm_dsi_host(h) ((struct msm_dsi_host *)(h))
#define mipi_dsi_pixel_format_to_bpp(f) 24

/* P registers/display/dsi.xml. Capture video control in RAM. Reject command mode. */
#define MIPI_DSI_COMPRESSED_PIXEL_STREAM 0x0b
#define DSI_VIDEO_COMPRESSION_MODE_CTRL_DATATYPE(n) ((n) << 8)
#define DSI_VIDEO_COMPRESSION_MODE_CTRL_PKT_PER_LINE(n) ((n) << 6)
#define DSI_VIDEO_COMPRESSION_MODE_CTRL_EOL_BYTE_NUM(n) ((n) << 4)
#define DSI_VIDEO_COMPRESSION_MODE_CTRL_EN 1
#define DSI_VIDEO_COMPRESSION_MODE_CTRL_WC(n) ((n) << 16)
#define DSI_COMMAND_COMPRESSION_MODE_CTRL_STREAM0_DATATYPE(n) (abort(), 0)
#define DSI_COMMAND_COMPRESSION_MODE_CTRL2_STREAM0_SLICE_WIDTH__MASK 0
#define DSI_COMMAND_COMPRESSION_MODE_CTRL2_STREAM0_SLICE_WIDTH(n) (abort(), 0)
#define dsi_read(h, reg) (abort(), 0)
#define dsi_write(h, reg, value) ((h)->video_word = (value))

struct dpu_perf_cfg { u32 min_prefill_lines, clk_inefficiency_factor; };
struct dpu_mdss_cfg { const struct dpu_perf_cfg *perf; };
struct msm_format { int bpp; };
struct rect { int width, height; };
struct dpu_sw_pipe_cfg { struct rect src_rect, dst_rect; };
#define drm_rect_width(r) ((r)->width)
#define drm_rect_height(r) ((r)->height)
static int drm_mode_vrefresh(const struct drm_display_mode *mode)
{
	u32 dots = mode->htotal * mode->vtotal;

	return (mode->clock * 1000 + dots / 2) / dots;
}

#define DPU_ERROR(...)
enum { PINGPONG_0 = 0, PINGPONG_MAX = 4 };
struct dpu_rm { bool dsc_blks[1]; };
struct dpu_global_state {
	u32 pingpong_to_crtc_id[PINGPONG_MAX], dsc_to_crtc_id[1];
};
struct msm_display_topology { int num_dsc; };

#include "link.h"

static void check_route(void)
{
	struct dpu_rm rm = { .dsc_blks = { true } };
	struct dpu_global_state s = { .pingpong_to_crtc_id = { 1 } };
	struct msm_display_topology top = { .num_dsc = 1 };

	assert(!_dpu_rm_dsc_alloc(&rm, &s, 1, &top) && s.dsc_to_crtc_id[0] == 1);
	s.pingpong_to_crtc_id[0] = 2;
	assert(_dpu_rm_dsc_alloc(&rm, &s, 2, &top) == -ENAVAIL);
	s.dsc_to_crtc_id[0] = 0;
	s.pingpong_to_crtc_id[0] = 0;
	s.pingpong_to_crtc_id[3] = 2;
	assert(_dpu_rm_dsc_alloc(&rm, &s, 2, &top) == -ENAVAIL);
	s.pingpong_to_crtc_id[2] = 2;
	assert(!_dpu_rm_dsc_alloc(&rm, &s, 2, &top));
	top.num_dsc = 2;
	assert(_dpu_rm_dsc_alloc(&rm, &s, 2, &top) == -ENAVAIL);
}

static void check_link(struct drm_dsc_config *p)
{
	struct drm_display_mode mode = {
		CLOCK_KHZ, WIDTH_PX, HTOTAL, HEIGHT_PX, VTOTAL,
		HEIGHT_PX + VFP, HEIGHT_PX + VFP + VSW,
	};
	struct msm_dsi_host host = {
		.mode = &mode, .dsc = p, .mode_flags = BERLNA_FLAGS, .lanes = LANES,
		.dsc_slice_per_pkt = (BERLNA_FLAGS & MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT) ?
				     p->slice_count : 1,
	};
	struct dpu_perf_cfg perf = { 24, 105 };
	struct dpu_mdss_cfg catalog = { &perf };
	struct msm_format xrgb = { 4 };
	struct dpu_sw_pipe_cfg pipe = { { WIDTH_PX, HEIGHT_PX }, { WIDTH_PX, HEIGHT_PX } };
	u32 vfp;
	u64 clk, bw;

	check_route();
	assert(msm_dsi_host_check_dsc(&host.base, &mode) == MODE_OK);
	mode.vdisplay = 2408;
	assert(msm_dsi_host_check_dsc(&host.base, &mode) == MODE_V_ILLEGAL);
	mode.vdisplay = HEIGHT_PX;
	mode.hdisplay--;
	assert(msm_dsi_host_check_dsc(&host.base, &mode) == MODE_H_ILLEGAL);
	mode.hdisplay++;
	assert(dsi_line_pclks(&host, false) == 360);
	assert(!dsi_display_dfps_calc_front_porch(144, 60, 412, 2540, 60, &vfp));
	assert(vfp == VFP && drm_mode_vrefresh(&mode) == 60);
	assert(dsi_get_pclk_rate(&host, &mode, false) == 150693003);
	assert(dsi_byte_clk_get_rate(&host.base, false, &mode) == 113019752);
	assert(dpu_encoder_dsc_initial_line_calc(p, WIDTH_PX) == 2);
	dsi_update_dsc_timing(&host, false);
	assert(host.video_word == 0x04380b01);
	host.dsc_slice_per_pkt = 1;
	dsi_update_dsc_timing(&host, false);
	assert(host.video_word == 0x021c0b41);
	clk = _dpu_plane_calc_clk(&mode, &pipe);
	assert(dpu_core_perf_adjusted_mode_clk(clk, &perf) == 414771840);
	bw = _dpu_plane_calc_bw(&catalog, &xrgb, &mode, &pipe);
	assert(bw == 1580083200 && bw * 120 / 100 == 1896099840);
	puts("PASS pinned VFP, DSC geometry/grouping, DSI clocks, DPU route and plane rates");
}
