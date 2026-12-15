/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef BERLNA_PM7325B_H
#define BERLNA_PM7325B_H

#ifdef __KERNEL__
#include <linux/errno.h>
#include <linux/types.h>
#else
#include <errno.h>
#include <stdbool.h>
#endif

/* Only this in-memory peripheral exists. No MMIO, SPMI or RPMh backend. */
enum {
	CTRL = 0xfb00, SINK = 0xfc00, LCDB = 0xfd00,
	WFAULT = CTRL + 0x08, WSTATUS = CTRL + 0x10, WEN = CTRL + 0x46,
	OVP = CTRL + 0x4d, ILIM = CTRL + 0x4e,
	STRINGS = SINK + 0x46, WIDTH = SINK + 0x52, LSB = SINK + 0x53,
	MSB = SINK + 0x54, SYNC_A = SINK + 0x65, FSC = SINK + 0x72,
	STATUS = LCDB + 0x10, BOOST = LCDB + 0x41, ENABLE = LCDB + 0x46,
	DELAYS = LCDB + 0x66, LDO = LCDB + 0x71, NCP = LCDB + 0x81,
	MODULE_ON = 0x80, READY = 1, SHORTED = 2,
	MIN_LEVEL = 26, MAX_LEVEL = 4095, USB_UV = 880000,
};

enum bias { LAB, IBB };
struct pm6_ram {
	unsigned char reg[0x300]; /* Indexed relative to CTRL */
	unsigned int vddio_uv;
	bool reset_high, fail_panel_init, fail_panel_sleep;
	unsigned int l10c_uv; /* Observation only. Never a display vote. */
	unsigned int writes, fail_write, fail_read, reads, polls;
	unsigned int ready_poll, short_poll;
	bool fail_shutdown;
	unsigned int elapsed_ms;
};

struct pm6_fixture {
	struct pm6_ram initial;
	bool simulate_scanout;
};

struct pm6 {
	struct pm6_ram *ram;
	unsigned int users[2], uv[2], brightness;
	bool initialized, inherited, inherited_light, fault;
	bool panel, scanout, owns_io;
	bool trace_commands; /* 6C supplies the waits from the verified LP trace. */
};

/* Callers serialize all operations, including simulated panel events. */
int pm6_probe(struct pm6 *p, struct pm6_ram *ram);
int pm6_get(struct pm6 *p, unsigned int rail);
int pm6_put(struct pm6 *p, unsigned int rail);
int pm6_prepare(struct pm6 *p);
int pm6_monitor(struct pm6 *p);
int pm6_brightness(struct pm6 *p, unsigned int level);
int pm6_unprepare(struct pm6 *p);
#endif
