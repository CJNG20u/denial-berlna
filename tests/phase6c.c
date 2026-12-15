// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include "panel.h"

static struct berlna b;
static struct pm6_ram r;
#define REG(a) r.reg[(a) - CTRL]

static void cold(void)
{
	b = (struct berlna){ .lp11_ready = true, .touch_released = true };
	r = (struct pm6_ram){ .l10c_uv = USB_UV, .ready_poll = 1 };
	/* Same synthetic lower-bound RAM fixture as 6B. */
	REG(LDO) = REG(NCP) = 23;
	REG(BOOST) = 150;
	REG(DELAYS) = 15;
	REG(OVP) = 10;
	REG(ILIM) = 3;
	REG(STRINGS) = 0x70;
	REG(FSC) = REG(FSC + 16) = REG(FSC + 32) = 10;
	assert(!pm6_probe(&b.pm, &r));
}

static void dark(void)
{
	assert(r.l10c_uv == USB_UV && !REG(WEN) && !REG(ENABLE));
	assert(!r.reset_high && !r.vddio_uv && !b.pm.panel && !b.prepared);
	assert(!b.pm.users[LAB] && !b.pm.users[IBB]);
}

static void held(void)
{
	assert(r.l10c_uv == USB_UV && !REG(WEN) && REG(ENABLE) == MODULE_ON);
	assert(b.pm.fault && b.pm.panel && r.vddio_uv == 1800000);
	assert(b.pm.users[LAB] == 1 && b.pm.users[IBB] == 1);
	assert(berlna_prepare(&b) && berlna_unprepare(&b));
}

/* Return the actual recorded packet stream only to the offline comparator. */
static void cycle(void)
{
	cold();
	assert(berlna_unprepare(&b));
	assert(!berlna_prepare(&b));
	assert(r.elapsed_ms == 142 && r.reset_high && b.pps_staged && b.count == 46);
	assert(berlna_prepare(&b) && !b.pm.scanout && !REG(WEN));
	assert(!berlna_unprepare(&b));
	assert(r.elapsed_ms == 233 && b.count == 48 && !b.pps_staged);
	dark();
	for (unsigned int i = 0; i < b.count; i++) {
		const struct packet *p = b.trace[i];
		unsigned char header[] = {p->type, p->last, p->vc, p->ack, p->wait_ms, 0, p->length};

		assert(fwrite(header, 1, sizeof(header), stdout) == sizeof(header));
		assert(fwrite(p->payload, 1, p->length, stdout) == p->length);
	}
	assert(!berlna_prepare(&b) && !berlna_unprepare(&b));
	assert(r.elapsed_ms == 466);
	dark();
}

static void packet_failures(void)
{
	for (unsigned int i = 1; i <= 48; i++) {
		cold();
		b.fail_at = i;
		if (i <= 46) {
			assert(berlna_prepare(&b) == -EIO);
			assert(!b.pps_staged);
		} else {
			assert(!berlna_prepare(&b));
			assert(berlna_unprepare(&b) == -EIO);
		}
		assert(b.count == i - 1 && r.reset_high);
		assert(r.elapsed_ms == 62U + (i > 45 ? 80 : 0) + (i > 47 ? 16 : 0));
		held();
	}
	cold();
	b.fail_pps = true;
	assert(berlna_prepare(&b) && b.count == 46 && !b.pps_staged);
	held();
}

static void power_faults(void)
{
	cold();
	r.ready_poll = 0;
	assert(berlna_prepare(&b) == -ETIMEDOUT && !b.count);
	dark();
	cold();
	r.short_poll = 1;
	assert(berlna_prepare(&b) && !b.count);
	dark();
	cold();
	r.fail_panel_init = true;
	assert(berlna_prepare(&b) && !b.count);
	dark();
	cold();
	assert(!berlna_prepare(&b));
	REG(STATUS) |= SHORTED;
	assert(berlna_unprepare(&b) && b.count == 46);
	held();
	cold();
	assert(!berlna_prepare(&b));
	r.fail_shutdown = true;
	assert(berlna_unprepare(&b) && b.count == 48);
	held();
}

static void ownership(void)
{
	cold();
	b.lp11_ready = false;
	assert(berlna_prepare(&b) && !r.writes);
	b.lp11_ready = true;
	b.touch_released = false;
	assert(berlna_prepare(&b) && !r.writes);
	b.touch_released = true;
	assert(!berlna_prepare(&b));
	b.touch_released = false;
	assert(berlna_unprepare(&b) && b.count == 46 && r.reset_high);
	assert(REG(ENABLE) == MODULE_ON && r.vddio_uv == 1800000);
	b.touch_released = true;
	assert(!berlna_unprepare(&b));
	dark();
	cold();
	b.pm = (struct pm6){0};
	r.vddio_uv = 1800000;
	r.reset_high = true;
	REG(ENABLE) = MODULE_ON;
	REG(STATUS) = READY;
	REG(WEN) = MODULE_ON;
	REG(MSB) = 8;
	assert(!pm6_probe(&b.pm, &r));
	assert(berlna_prepare(&b) && !b.count && !r.writes && r.reset_high);
	assert(REG(WEN) == MODULE_ON && REG(ENABLE) == MODULE_ON);
	cold();
	r.vddio_uv = 1800000;
	assert(!pm6_get(&b.pm, LAB));
	assert(berlna_prepare(&b) && !b.count && b.pm.users[LAB] == 1);
	cold();
	assert(!berlna_prepare(&b));
	assert(!pm6_get(&b.pm, IBB) && !berlna_unprepare(&b));
	assert(b.pm.users[IBB] == 1 && REG(ENABLE) == MODULE_ON && r.vddio_uv);
	assert(!pm6_put(&b.pm, IBB));
	dark();
	cold();
	r.l10c_uv--;
	assert(berlna_prepare(&b) && !r.writes && !b.count && r.l10c_uv == USB_UV - 1);
	cold();
	assert(!berlna_prepare(&b));
	r.l10c_uv++;
	assert(berlna_unprepare(&b) && b.count == 46 && r.l10c_uv == USB_UV + 1);
	assert(REG(ENABLE) == MODULE_ON && b.pm.fault);
}

int main(void)
{
	assert(WIDTH_PX == 1080 && HEIGHT_PX == 2460 && HFP == 32 && HSW == 4 && HBP == 16);
	assert(VFP == 60 + 2540 * (144 - 60) / 60 && VSW == 10 && VBP == 10);
	assert(CLOCK_KHZ == 414040 && LANES == 4 && INPUT_BPC == 8 && DSC_BPP_X16 == 128);
	assert(SLICE_W == 540 && SLICE_H == 20 && SLICES == 2);
	cycle();
	packet_failures();
	power_faults();
	ownership();
}
