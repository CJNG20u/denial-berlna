// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pm7325b.h"

#define R(addr) r.reg[(addr) - CTRL]

static struct pm6 p;
static struct pm6_ram r;

static void cold(void)
{
	p = (struct pm6){0};
	r = (struct pm6_ram){ .l10c_uv = USB_UV, .ready_poll = 1 };
	/* Synthetic lower limit, plus the stock driver's minimum headroom. */
	R(LDO) = R(NCP) = 23;
	R(BOOST) = 150;
	R(DELAYS) = 15;
	R(OVP) = 10;
	R(ILIM) = 3;
	R(STRINGS) = 0x70;
	R(FSC) = R(FSC + 16) = R(FSC + 32) = 10;
}

static void inherit(void)
{
	cold();
	r.vddio_uv = 1800000;
	r.reset_high = true;
	R(ENABLE) = MODULE_ON;
	R(STATUS) = READY;
	R(WEN) = MODULE_ON;
	R(MSB) = 8;
}

static void dark(void)
{
	assert(!R(WEN) && !R(ENABLE) && !p.brightness && !p.panel);
	assert(!p.users[0] && !p.users[1] && !r.vddio_uv);
	assert(r.l10c_uv == USB_UV);
}

static void prepare(void)
{
	cold();
	assert(!pm6_probe(&p, &r));
	assert(!pm6_monitor(&p));
	assert(!r.writes && p.uv[LAB] == 5600000 && p.uv[IBB] == 5600000);
	assert(pm6_get(&p, LAB) < 0); /* no VDDIO */
	assert(!pm6_prepare(&p));
	assert(pm6_prepare(&p) < 0);
	assert(pm6_put(&p, LAB) < 0 && pm6_put(&p, IBB) < 0);
	assert(r.vddio_uv == 1800000 && r.reset_high && r.elapsed_ms == 142);
	assert(pm6_brightness(&p, 26) < 0);
	p.scanout = true; /* external simulated event only */
}

static void cycle(void)
{
	prepare();
	assert(pm6_brightness(&p, 25) == -ERANGE);
	assert(pm6_brightness(&p, 4096) == -ERANGE);
	assert(!pm6_brightness(&p, 26));
	assert(R(WEN) && R(LSB) == 26);
	assert(!pm6_brightness(&p, 4095));
	assert(r.elapsed_ms == 153 && R(LSB) == 255 && R(MSB) == 15);
	assert(!pm6_brightness(&p, 2048));
	assert(R(MSB) == 8 && r.elapsed_ms == 153);
	assert(!pm6_unprepare(&p));
	assert(r.elapsed_ms == 239 && !r.reset_high);
	assert(pm6_unprepare(&p) < 0);
	dark();
}

static void shared(void)
{
	unsigned int first, other;

	for (first = 0; first < 2; first++) {
		other = !first;
		cold();
		r.vddio_uv = 1800000;
		assert(!pm6_probe(&p, &r));
		assert(!pm6_get(&p, first) && !pm6_get(&p, first));
		assert(!pm6_get(&p, other));
		assert(!pm6_put(&p, first) && !pm6_put(&p, other));
		assert(R(ENABLE) && r.writes == 1);
		assert(pm6_put(&p, other) < 0 && R(ENABLE));
		assert(!pm6_put(&p, first) && !R(ENABLE));
		assert(r.vddio_uv == 1800000); /* external owner */
	}
	prepare();
	assert(!pm6_get(&p, IBB));
	assert(!pm6_unprepare(&p));
	assert(R(ENABLE) && r.vddio_uv && p.users[IBB] == 1);
	assert(!pm6_put(&p, IBB));
	dark();
}

static void inherited(void)
{
	unsigned char original[sizeof(r.reg)];

	inherit();
	memcpy(original, r.reg, sizeof(original));
	assert(!pm6_probe(&p, &r) && p.brightness == 2048);
	assert(pm6_probe(&p, &r) == -EBUSY);
	assert(!pm6_get(&p, IBB) && !pm6_put(&p, IBB));
	assert(!pm6_prepare(&p));
	p.scanout = true;
	assert(pm6_brightness(&p, 0) == -EPERM);
	assert(pm6_brightness(&p, 4095) == -EPERM);
	assert(!pm6_unprepare(&p));
	assert(!memcmp(original, r.reg, sizeof(original)));
	assert(!r.writes && r.reset_high && r.vddio_uv == 1800000);
	R(STATUS) |= SHORTED;
	assert(pm6_monitor(&p) < 0 && !r.writes);
	inherit();
	R(WEN) = 0;
	assert(!pm6_probe(&p, &r) && !pm6_prepare(&p));
	assert(!pm6_unprepare(&p) && R(ENABLE) && !r.writes);
}

static void reject_profiles(void)
{
	static const unsigned int invalid[][2] = {
		{LDO, 22}, {NCP, 32}, {NCP, 0x97}, {BOOST, 149}, {BOOST, 177},
		{DELAYS, 14}, {OVP, 8}, {ILIM, 5}, {STRINGS, 0xf0},
		{FSC, 11}, {FSC + 16, 9}, {FSC + 32, 12}, {FSC + 1, 1},
		{WIDTH, 1}, {WFAULT, 2}, {WSTATUS, 2}, {ENABLE, 0x40},
		{STATUS, SHORTED}, {STATUS, READY}, {ENABLE, MODULE_ON}, {WEN, MODULE_ON},
	};
	unsigned int i, reads;

	for (i = 0; i < sizeof(invalid) / sizeof(invalid[0]); i++) {
		cold();
		R(invalid[i][0]) = invalid[i][1];
		assert(pm6_probe(&p, &r) < 0 && !p.initialized && !r.writes);
	}
	cold();
	R(LDO) = R(NCP) = 31;
	R(BOOST) = 176;
	assert(!pm6_probe(&p, &r) && p.uv[LAB] == 6000000);
	inherit();
	assert(!pm6_probe(&p, &r));
	reads = r.reads;
	for (i = 1; i <= reads; i++) {
		inherit();
		r.fail_read = i;
		assert(pm6_probe(&p, &r) == -EIO && !r.writes && !p.initialized);
	}
}

static void faults(void)
{
	unsigned int i, n;

	cold();
	r.ready_poll = 0;
	assert(!pm6_probe(&p, &r) && pm6_prepare(&p) == -ETIMEDOUT);
	assert(p.fault && pm6_prepare(&p) < 0);
	dark();
	cold();
	r.ready_poll = 10;
	assert(!pm6_probe(&p, &r) && !pm6_prepare(&p) && r.polls == 10);
	cold();
	r.short_poll = 1;
	assert(!pm6_probe(&p, &r) && pm6_prepare(&p) == -EIO);
	dark();
	cold();
	r.fail_panel_init = true;
	assert(!pm6_probe(&p, &r) && pm6_prepare(&p) == -EIO);
	dark();
	cold();
	assert(!pm6_probe(&p, &r) && !pm6_prepare(&p));
	n = r.reads;
	for (i = 1; i <= n; i++) {
		cold();
		r.fail_read = i;
		assert(pm6_probe(&p, &r) < 0 || pm6_prepare(&p) < 0);
		dark();
	}
	prepare();
	assert(!pm6_brightness(&p, 2048));
	n = r.writes;
	for (i = 1; i <= n; i++) {
		cold();
		r.fail_write = i;
		assert(!pm6_probe(&p, &r));
		if (!pm6_prepare(&p)) {
			p.scanout = true;
			assert(pm6_brightness(&p, 2048) < 0);
			assert(!pm6_unprepare(&p));
		}
		assert(p.fault);
		dark();
	}
}

static void runtime(void)
{
	prepare();
	assert(!pm6_brightness(&p, 490));
	R(WFAULT) = 2;
	assert(pm6_monitor(&p) < 0 && !R(WEN) && R(ENABLE));
	assert(pm6_brightness(&p, 26) < 0);
	assert(!pm6_unprepare(&p));
	dark();
	prepare();
	assert(!pm6_brightness(&p, 2047) && !pm6_get(&p, LAB));
	R(STATUS) |= SHORTED;
	assert(pm6_monitor(&p) < 0 && !R(WEN));
	assert(!pm6_unprepare(&p) && R(ENABLE));
	assert(!pm6_put(&p, LAB));
	dark();
	prepare();
	assert(!pm6_brightness(&p, 26));
	p.scanout = false;
	assert(pm6_brightness(&p, 100) < 0 && !R(WEN));
	prepare();
	r.fail_panel_sleep = true;
	assert(pm6_unprepare(&p) < 0 && R(ENABLE) && r.vddio_uv);
	prepare();
	r.fail_shutdown = true;
	assert(pm6_unprepare(&p) < 0 && p.fault && R(ENABLE));
	assert(p.users[LAB] && p.users[IBB] && r.vddio_uv);
	r.fail_shutdown = false;
	assert(!pm6_unprepare(&p));
	dark();
	prepare();
	assert(!pm6_brightness(&p, 26));
	r.fail_shutdown = true;
	assert(pm6_unprepare(&p) < 0 && R(WEN) && R(ENABLE) && r.vddio_uv);
	cold();
	r.ready_poll = 0;
	r.fail_shutdown = true;
	assert(!pm6_probe(&p, &r) && pm6_prepare(&p) < 0);
	assert(p.fault && R(ENABLE) && r.vddio_uv);
}

static void drift(void)
{
	const unsigned int fault[] = { 1, 2, 4, 16 };
	unsigned int i;

	for (i = 0; i < sizeof(fault) / sizeof(fault[0]); i++) {
		prepare();
		assert(!pm6_brightness(&p, 26));
		R(WFAULT) = fault[i];
		assert(pm6_monitor(&p) < 0 && !R(WEN) && R(ENABLE));
		assert(!pm6_unprepare(&p));
		dark();
	}
	prepare();
	R(LDO)++;
	assert(pm6_brightness(&p, 26) < 0 && p.fault && !R(WEN));
	prepare();
	R(ILIM)++;
	assert(pm6_brightness(&p, 26) < 0 && p.fault && !R(WEN));
	prepare();
	assert(!pm6_brightness(&p, 2048));
	r.fail_read = r.reads + 1;
	assert(pm6_monitor(&p) < 0 && !R(WEN) && p.fault);
}

static void usb_guard(void)
{
	cold();
	r.l10c_uv++;
	assert(pm6_probe(&p, &r) < 0 && !r.writes);
	cold();
	r.vddio_uv = 1800001;
	assert(pm6_probe(&p, &r) < 0 && !r.writes);
	prepare();
	r.l10c_uv--;
	assert(pm6_brightness(&p, 2048) < 0);
	assert(!R(WEN) && r.l10c_uv == USB_UV - 1);
}

int main(void)
{
	cycle();
	shared();
	inherited();
	reject_profiles();
	faults();
	runtime();
	drift();
	usb_guard();
	puts("PASS 8 PM7325B RAM-only test groups");
	return 0;
}
