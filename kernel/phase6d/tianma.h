/* SPDX-License-Identifier: GPL-2.0-only */
/* Shared by the 6D panel driver and the host tests. No kernel headers. */
#ifndef BERLNA_TIANMA_H
#define BERLNA_TIANMA_H

/*
 * The stock timing@0 tuple (S), the only complete one: 144 Hz base. The
 * 6C 60 Hz candidate keeps this line rate and stretches VFP to 3616; both
 * need the same pixel, byte and fetch rates. This one alone can match a
 * stream ABL started from the same tuple (VTOTAL is compared at takeover).
 */
enum {
	TM_W = 1080, TM_HFP = 32, TM_HSW = 4, TM_HBP = 16,
	TM_H = 2460, TM_VFP = 60, TM_VSW = 10, TM_VBP = 10,
	TM_HTOTAL = TM_W + TM_HFP + TM_HSW + TM_HBP,
	TM_VTOTAL = TM_H + TM_VFP + TM_VSW + TM_VBP,
	/* 1132 x 2540 x 144 = 414,040,320 Hz, truncated to kHz as 6C. */
	TM_CLOCK_KHZ = TM_HTOTAL * TM_VTOTAL * 144 / 1000,
	TM_LANES = 4, TM_BPC = 8, TM_BPP_X16 = 128,
	TM_SLICE_W = 540, TM_SLICE_H = 20,
	TM_ON_COUNT = 46, TM_OFF_COUNT = 2,
	TM_WIDTH_MM = 69, TM_HEIGHT_MM = 157,
};

/* Layout of the 6C generated tables (commands.h, scratch only). */
struct packet {
	unsigned char type, last, vc, ack, wait_ms, length, payload[6];
};

#endif
