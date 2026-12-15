// SPDX-License-Identifier: GPL-2.0-only
/* Isolated PM7325B model. See reports/phase-6b-progress.md for evidence. */
#include "pm7325b.h"

static int sample(struct pm6 *p, unsigned int addr, unsigned int *value)
{
	struct pm6_ram *r = p->ram;

	if (addr < CTRL || addr >= LCDB + 0x100)
		return -EINVAL;
	if (++r->reads == r->fail_read)
		return -EIO;
	*value = r->reg[addr - CTRL];
	return 0;
}

static int update(struct pm6 *p, unsigned int addr, unsigned int mask, unsigned int value)
{
	struct pm6_ram *r = p->ram;
	unsigned char *reg;

	/* No voltage, calibration, protection, VDDIO or shared rail registers. */
	switch (addr) {
	case ENABLE:
	case WEN:
	case LSB:
	case MSB:
	case SYNC_A:
		break;
	default:
		return -EPERM;
	}
	if (++r->writes == r->fail_write ||
	    (r->fail_shutdown && !value && (addr == WEN || addr == ENABLE)))
		return -EIO;
	reg = &r->reg[addr - CTRL];
	*reg = (*reg & ~mask) | (value & mask);
	if (addr == ENABLE && !value)
		r->reg[STATUS - CTRL] &= ~READY;
	return 0;
}

static int check_field(struct pm6 *p, unsigned int addr, unsigned int mask,
		       unsigned int expected)
{
	unsigned int value;
	int ret = sample(p, addr, &value);

	if (ret)
		return ret;
	return (value & mask) == expected ? 0 : -ERANGE;
}

static int bias_limits(struct pm6 *p)
{
	unsigned int code, boost, i, uv;
	int ret;

	/* Motorola qpnp-lcdb-regulator.c, PM7325B selector ranges only. */
	ret = check_field(p, DELAYS, 0x0f, 0x0f); /* 8 ms up and down */
	if (ret)
		return ret;
	ret = sample(p, BOOST, &code);
	if (ret)
		return ret;
	boost = 2000000 + 25000 * code;
	if (boost < 4700000 || boost > 6400000)
		return -ERANGE;
	for (i = 0; i < 2; i++) {
		ret = sample(p, i == LAB ? LDO : NCP, &code);
		if (ret)
			return ret;
		if (i == IBB && (code & 0x80))
			return -EOPNOTSUPP; /* symmetry needs separate review */
		code &= 0x3f;
		if (code < 23 || code > 31)
			return -ERANGE;
		uv = 4950000 + (code - 10) * 50000;
		if (boost < uv + 150000 || (p->initialized && p->uv[i] != uv))
			return -ERANGE;
		p->uv[i] = uv;
	}
	return 0;
}

static int light_limits(struct pm6 *p)
{
	/* WLED5 functions in qcom-spmi-wled.c. Validate, never retune. */
	static const struct {
		unsigned int addr, mask, value;
	} checks[] = {
		{ WFAULT, 0x17, 0 }, { WSTATUS, 2, 0 },
		{ OVP, 15, 10 }, /* 38500 - 1500 * 10 = 23500 mV */
		{ ILIM, 7, 3 }, /* 525 + 175 * 3 = 1050 mA */
		{ STRINGS, 0xf0, 0x70 }, { WIDTH, 1, 0 },
		{ FSC, 15, 10 }, { FSC + 0x10, 15, 10 }, { FSC + 0x20, 15, 10 },
		/* Each 25000 uA sink must use modulator A. */
		{ FSC + 1, 3, 0 }, { FSC + 0x11, 3, 0 }, { FSC + 0x21, 3, 0 },
	};
	unsigned int i;
	int ret;

	for (i = 0; i < sizeof(checks) / sizeof(checks[0]); i++) {
		ret = check_field(p, checks[i].addr, checks[i].mask, checks[i].value);
		if (ret)
			return ret;
	}
	return 0;
}

int pm6_probe(struct pm6 *p, struct pm6_ram *ram)
{
	struct pm6 next = { .ram = ram };
	unsigned int en, status, light, low, high;
	int ret;

	if (p->initialized)
		return -EBUSY;
	if (!ram || ram->l10c_uv != USB_UV ||
	    (ram->vddio_uv && ram->vddio_uv != 1800000))
		return -EPERM;
	ret = sample(&next, ENABLE, &en);
	if (!ret)
		ret = sample(&next, STATUS, &status);
	if (!ret)
		ret = sample(&next, WEN, &light);
	if (!ret)
		ret = bias_limits(&next);
	if (!ret)
		ret = light_limits(&next);
	if (ret)
		return ret;
	next.inherited = !!(en & MODULE_ON);
	next.inherited_light = !!(light & MODULE_ON);
	if ((en & 0x40) || (status & SHORTED) || next.inherited != !!(status & READY) ||
	    (next.inherited && !ram->vddio_uv) || (next.inherited_light && !next.inherited))
		return -EIO;
	if (next.inherited_light) {
		ret = sample(&next, LSB, &low);
		if (!ret)
			ret = sample(&next, MSB, &high);
		if (ret)
			return ret;
		next.brightness = low | ((high & 15) << 8);
		if (next.brightness < MIN_LEVEL)
			return -ERANGE;
	}
	next.initialized = true;
	*p = next;
	return 0;
}

static bool held(const struct pm6 *p)
{
	return p->inherited || p->users[LAB] || p->users[IBB];
}

static void release_io(struct pm6 *p)
{
	if (p->owns_io && !held(p) && !(p->ram->reg[ENABLE - CTRL] & MODULE_ON)) {
		p->ram->vddio_uv = 0;
		p->owns_io = false;
	}
}

static int health(struct pm6 *p)
{
	int ret;

	if (!p->initialized || p->fault || p->ram->l10c_uv != USB_UV ||
	    (held(p) && p->ram->vddio_uv != 1800000))
		return -EPERM;
	ret = check_field(p, WEN, MODULE_ON, p->brightness ? MODULE_ON : 0);
	if (!ret)
		ret = bias_limits(p);
	if (!ret)
		ret = check_field(p, ENABLE, 0xc0, held(p) ? MODULE_ON : 0);
	if (!ret)
		ret = check_field(p, STATUS, READY | SHORTED, held(p) ? READY : 0);
	if (ret)
		p->fault = true;
	return ret;
}

int pm6_get(struct pm6 *p, unsigned int rail)
{
	struct pm6_ram *r = p->ram;
	unsigned int status;
	int ret;

	if (rail > IBB || !p->initialized || r->vddio_uv != 1800000)
		return -EINVAL;
	if (p->users[rail] == ~0U)
		return -EOVERFLOW;
	ret = health(p);
	if (ret)
		return ret;
	if (!held(p)) {
		ret = update(p, ENABLE, MODULE_ON, MODULE_ON);
		if (ret)
			goto failed;
		/* Ten mock samples. No guessed debounce or settling interval. */
		for (r->polls = 1; r->polls <= 10; r->polls++) {
			if (r->polls == r->ready_poll)
				r->reg[STATUS - CTRL] |= READY;
			if (r->polls == r->short_poll)
				r->reg[STATUS - CTRL] |= SHORTED;
			ret = sample(p, STATUS, &status);
			if (ret || (status & SHORTED)) {
				ret = -EIO;
				break;
			}
			if (status & READY)
				goto acquired;
			ret = -ETIMEDOUT;
		}
		if (update(p, ENABLE, MODULE_ON, 0))
			ret = -EIO;
		goto failed;
	}
acquired:
	p->users[rail]++;
	return 0;
failed:
	p->fault = true;
	return ret;
}

static int drop_vote(struct pm6 *p, unsigned int rail)
{
	int ret;

	if (!p->initialized || rail > IBB || !p->users[rail])
		return -EINVAL;
	if (!p->inherited && !p->users[!rail] && p->users[rail] == 1) {
		if (p->brightness || (p->ram->reg[WEN - CTRL] & MODULE_ON))
			return -EBUSY;
		ret = update(p, ENABLE, MODULE_ON, 0);
		if (ret) {
			p->fault = true;
			return ret;
		}
	}
	p->users[rail]--;
	release_io(p);
	return 0;
}

int pm6_put(struct pm6 *p, unsigned int rail)
{
	/* External releases cannot consume either of the panel's two votes. */
	if (rail > IBB || (p->panel && p->users[rail] == 1))
		return -EINVAL;
	return drop_vote(p, rail);
}

/* Mock GPIO levels and elapsed time only. No DCS, PHY or GPIO backend. */
int pm6_prepare(struct pm6 *p)
{
	int ret;

	if (!p->initialized || p->panel || p->fault || p->ram->l10c_uv != USB_UV)
		return -EPERM;
	if (!p->ram->vddio_uv && held(p))
		return -EIO;
	if (!p->ram->vddio_uv) {
		p->ram->vddio_uv = 1800000;
		p->owns_io = true;
		p->ram->elapsed_ms += 20;
	}
	ret = pm6_get(p, LAB);
	if (ret)
		goto fail;
	ret = pm6_get(p, IBB);
	if (ret) {
		if (pm6_put(p, LAB))
			ret = -EIO;
		goto fail;
	}
	p->ram->elapsed_ms += 20;
	p->panel = true;
	if (!p->inherited) {
		/* Stock reset 1/10, 0/2, 1/10. Model failure before sleep-out. */
		p->ram->reset_high = true;
		p->ram->elapsed_ms += 10;
		p->ram->reset_high = false;
		p->ram->elapsed_ms += 2;
		p->ram->reset_high = true;
		p->ram->elapsed_ms += 10;
		if (p->ram->fail_panel_init) {
			p->fault = true;
			p->ram->reset_high = false;
			pm6_unprepare(p);
			return -EIO;
		}
		if (!p->trace_commands)
			p->ram->elapsed_ms += 80;
	}
	return 0;
fail:
	release_io(p);
	return ret;
}

static int step(struct pm6 *p, unsigned int level)
{
	int ret = light_limits(p);

	if (!ret)
		ret = update(p, LSB, 0xff, level);
	if (!ret)
		ret = update(p, MSB, 15, level >> 8);
	if (!ret)
		ret = update(p, SYNC_A, 1, 0);
	if (!ret)
		ret = update(p, SYNC_A, 1, 1);
	if (!ret && !p->brightness)
		ret = update(p, WEN, MODULE_ON, MODULE_ON);
	if (!ret)
		p->brightness = level;
	return ret;
}

static int blank(struct pm6 *p)
{
	int ret = update(p, WEN, MODULE_ON, 0);

	if (ret)
		p->fault = true;
	else
		p->brightness = 0;
	return ret;
}

int pm6_monitor(struct pm6 *p)
{
	int ret = health(p);

	if (!ret)
		ret = light_limits(p);
	if (ret && p->initialized) {
		p->fault = true;
		/* Contain only locally owned light. No automatic rail cycling. */
		if (!p->inherited_light && p->brightness && blank(p))
			return -EIO;
	}
	return ret;
}

int pm6_brightness(struct pm6 *p, unsigned int level)
{
	static const unsigned int threshold[] = { 490, 2047 };
	static const unsigned int delay[] = { 5, 6 };
	unsigned int i;
	int ret;

	if (!p->initialized || p->inherited_light)
		return -EPERM;
	if (!level)
		return p->brightness ? blank(p) : 0;
	if (level < MIN_LEVEL || level > MAX_LEVEL)
		return -ERANGE;
	if (!p->panel || !p->scanout || !p->ram->vddio_uv) {
		if (p->brightness && blank(p))
			return -EIO;
		return -EPERM;
	}
	ret = health(p);
	for (i = 0; !ret && i < 2; i++) {
		if (p->brightness < threshold[i] && level > threshold[i]) {
			ret = step(p, threshold[i]);
			if (!ret)
				p->ram->elapsed_ms += delay[i];
		}
	}
	if (!ret)
		ret = step(p, level);
	if (ret) {
		p->fault = true;
		if (p->brightness && blank(p))
			return -EIO;
	}
	return ret;
}

int pm6_unprepare(struct pm6 *p)
{
	int ret;

	if (!p->panel)
		return -EINVAL;
	if (!p->inherited_light && p->brightness && blank(p))
		return -EIO;
	p->scanout = false;
	if (!p->inherited && p->ram->reset_high) {
		if (p->ram->fail_panel_sleep) {
			p->fault = true;
			return -EIO;
		}
		if (!p->trace_commands)
			p->ram->elapsed_ms += 16 + 70; /* display-off and sleep-in */
		p->ram->reset_high = false;
	}
	ret = drop_vote(p, IBB);
	if (ret)
		return ret;
	ret = drop_vote(p, LAB);
	if (ret) {
		/* LAB remains held. Restore the paired vote for a safe retry. */
		p->users[IBB]++;
		return ret;
	}
	p->panel = false;
	release_io(p);
	return 0;
}
