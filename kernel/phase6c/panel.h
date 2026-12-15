/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef BERLNA_PANEL_H
#define BERLNA_PANEL_H
#include "pm7325b.h"

/* Fixed 60 Hz via the stock 144 Hz VFP path. No dynamic mode changes. */
enum {
	WIDTH_PX = 1080, HFP = 32, HSW = 4, HBP = 16,
	HEIGHT_PX = 2460, VFP = 3616, VSW = 10, VBP = 10,
	HTOTAL = WIDTH_PX + HFP + HSW + HBP,
	VTOTAL = HEIGHT_PX + VFP + VSW + VBP,
	CLOCK_KHZ = HTOTAL * VTOTAL * 60 / 1000,
	LANES = 4, INPUT_BPC = 8, DSC_BPP_X16 = 128,
	SLICE_W = 540, SLICE_H = 20, SLICES = 2,
	ON_COUNT = 46, OFF_COUNT = 2,
};

#define BERLNA_FLAGS (MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST | \
                      MIPI_DSI_MODE_LPM | MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT)

#define BERLNA_DSC { \
	.dsc_version_major = 1, .dsc_version_minor = 1, \
	.pic_width = WIDTH_PX, .pic_height = HEIGHT_PX, \
	.slice_width = SLICE_W, .slice_height = SLICE_H, .slice_count = SLICES, \
	.bits_per_component = INPUT_BPC, .bits_per_pixel = DSC_BPP_X16, \
	.block_pred_enable = true, \
}

struct packet {
	unsigned char type, last, vc, ack, wait_ms, length, payload[6];
};

struct berlna {
	struct pm6 pm;
	/* Mock-only LP trace. Pointers refer to the immutable verified tables. */
	const struct packet *trace[ON_COUNT + OFF_COUNT];
	unsigned int count, fail_at;
	/* Explicit mock preconditions. Unknown PHY or touch ownership vetoes reset. */
	bool lp11_ready, touch_released;
	bool fail_pps, pps_staged, prepared;
};

int berlna_prepare(struct berlna *b);
int berlna_unprepare(struct berlna *b);
#endif
