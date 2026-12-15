// SPDX-License-Identifier: GPL-2.0-only
/* Minimal L msm_drv.h and drm_dsc.h adapter for the pure helper. */
#undef DSC_BPP
#define DSC_BPP(config) ((config).bits_per_pixel >> 4)
#define DSC_PPS_MSB_SHIFT 8
#define SDE_ERROR(...) abort()
enum { MSM_CHROMA_444, MSM_CHROMA_422, MSM_CHROMA_420 };
struct msm_display_dsc_info {
	struct drm_dsc_config config;
	int slice_per_pkt, slice_last_group_size, det_thresh_flatness;
	int eol_byte_num, pclk_per_line, bytes_in_slice, bytes_per_pkt, pkt_per_line;
	int dsc_4hsmerge_padding, dsc_4hsmerge_alignment;
};
