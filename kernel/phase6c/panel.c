// SPDX-License-Identifier: GPL-2.0-only
#include "panel.h"
#include "commands.h" /* Generated in scratch after stock and public DT comparison. */

_Static_assert(sizeof(on_table) / sizeof(*on_table) == ON_COUNT, "on count");
_Static_assert(sizeof(off_table) / sizeof(*off_table) == OFF_COUNT, "off count");

/* No transport callback. Even brightness and CABC packets are trace data only. */
static int record_lp(struct berlna *b, const struct packet *cmd)
{
	struct pm6 *p = &b->pm;

	if (pm6_monitor(p) || !p->ram->reset_high || p->brightness || p->scanout ||
	    !p->users[LAB] || !p->users[IBB] || b->count >= ON_COUNT + OFF_COUNT ||
	    b->fail_at == b->count + 1) {
		p->fault = true;
		return -EIO;
	}
	b->trace[b->count++] = cmd;
	p->ram->elapsed_ms += cmd->wait_ms;
	return 0;
}

int berlna_prepare(struct berlna *b)
{
	struct pm6 *p = &b->pm;
	unsigned int i;
	int ret;

	/* Only a known cold, unowned mock can be reset. */
	if (!b->lp11_ready || !b->touch_released || !p->initialized ||
	    p->fault || p->panel || p->scanout || b->prepared ||
	    p->inherited || p->inherited_light || p->ram->reset_high ||
	    p->ram->vddio_uv || p->users[LAB] || p->users[IBB] || pm6_monitor(p))
		return -EPERM;
	b->count = 0;
	p->trace_commands = true;
	ret = pm6_prepare(p);
	if (ret) {
		p->trace_commands = false;
		return ret;
	}
	for (i = 0; i < ON_COUNT; i++) {
		ret = record_lp(b, &on_table[i]);
		if (ret)
			return ret; /* Unknown receiver state. Hold votes, block retries. */
	}
	/* L dsi_display_enable orders PPS after panel enable, before video. */
	if (b->fail_pps) {
		p->fault = true;
		return -EIO;
	}
	b->pps_staged = true;
	b->prepared = true;
	return 0;
}

int berlna_unprepare(struct berlna *b)
{
	unsigned int i;
	int ret;

	if (!b->prepared || !b->pps_staged || b->pm.fault || b->pm.scanout ||
	    !b->lp11_ready || !b->touch_released)
		return -EPERM;
	for (i = 0; i < OFF_COUNT; i++)
		if (record_lp(b, &off_table[i]))
			return -EIO;
	b->prepared = false;
	b->pps_staged = false;
	/* Separate from packet delays. L dsi_panel_power_off, full-off path. */
	b->pm.ram->elapsed_ms += 5;
	ret = pm6_unprepare(&b->pm);
	b->pm.trace_commands = false;
	return ret;
}
