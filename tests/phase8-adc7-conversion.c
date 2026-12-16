// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 8, host test of adc7_do_conversion() (seventh-boot finding).
 *
 * tests/check-phase8-thermal.sh extracts the function, unedited, from three
 * sources and renames it:
 *   pinned_adc7_do_conversion   Perpetua 0c4e7e76 (the seventh-boot kernel)
 *   patched_adc7_do_conversion  the same file with
 *                               kernel/phase8/0001-iio-adc-qcom-spmi-adc5-*.patch
 *   stock_adc7_do_conversion    LineageOS android_kernel_motorola_sm7325
 *                               78ec2cb0 (the stock Motorola/Qualcomm driver)
 * Each is preceded by its own source's ADC7_CONV_TIMEOUT(_MS) definition. This
 * file supplies one mocked PMIC ADC: a conversion that finishes after a given
 * time (or never), a status register and a result register that keeps its
 * previous (stale) value until a conversion finishes.
 *
 * Required: the patched function equals stock in every case (return code,
 * whether the result register is read, the value returned), its timeout
 * equals stock's 501 ms, and the lock is balanced. The pinned function is
 * also run, to show the defect: a late or missing conversion returns rc 0
 * with stale data (code 0 maps to the hottest thermistor entry; see
 * tests/phase8-thermal-scale.c).
 */
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
#define BIT(n) (1U << (n))
#define HZ 1000
#define msecs_to_jiffies(ms) ((unsigned long)(ms))
#define jiffies_to_msecs(j) ((unsigned int)(j))

#define ADC5_USR_STATUS1 0x8
#define ADC5_USR_STATUS1_CONV_FAULT BIT(7)
#define ADC5_USR_STATUS1_REQ_STS BIT(1)
#define ADC5_USR_STATUS1_EOC BIT(0)

struct device { int unused; };
struct mutex { int held; };
struct completion { int unused; };
struct adc5_chip { struct device *dev; struct mutex lock; struct completion complete; };
struct adc5_channel_prop { unsigned int channel; const char *datasheet_name; };
struct iio_chan_spec { int unused; };

/* The mocked PMIC. */
static struct {
	int configure_ret;
	long eoc_ms;        /* conversion finishes after this many ms; < 0: never */
	u8 fault;           /* extra status bits once finished (CONV_FAULT) */
	bool spurious_irq;  /* completion fires at once but EOC never sets */
	u16 result;         /* value a finished conversion leaves */
	u16 stale;          /* value the result register holds before that */
	/* observed */
	long waited_ms;
	bool finished;
	int data_reads;
	int locks;
	unsigned long timeout_seen;
} hw;

static int logs;
#define dev_err(dev, ...) (logs++)
#define dev_dbg(dev, ...) ((void)0)
#define pr_err(...) (logs++)
#define pr_warn(...) (logs++)

static void mutex_lock(struct mutex *m) { m->held++; hw.locks++; }
static void mutex_unlock(struct mutex *m) { m->held--; }

static int adc7_configure(struct adc5_chip *adc, struct adc5_channel_prop *prop)
{
	(void)adc; (void)prop;
	return hw.configure_ret;
}

static unsigned long wait_for_completion_timeout(struct completion *c, unsigned long timeout)
{
	(void)c;
	hw.timeout_seen = timeout;
	if (hw.spurious_irq) {
		hw.waited_ms = 0;
		return timeout;
	}
	if (hw.eoc_ms >= 0 && (unsigned long)hw.eoc_ms <= timeout) {
		hw.waited_ms = hw.eoc_ms;
		hw.finished = true;
		return timeout - hw.eoc_ms > 0 ? timeout - hw.eoc_ms : 1;
	}
	hw.waited_ms = timeout;
	return 0;
}

static int adc5_read(struct adc5_chip *adc, u16 offset, u8 *data, int len)
{
	(void)adc; (void)len;
	if (offset != ADC5_USR_STATUS1)
		abort();
	*data = hw.finished ? (u8)(ADC5_USR_STATUS1_EOC | hw.fault) : 0;
	return 0;
}

static int adc5_read_voltage_data(struct adc5_chip *adc, u16 *data)
{
	(void)adc;
	hw.data_reads++;
	*data = hw.finished ? hw.result : hw.stale;
	return 0;
}

#include "adc7-extracted.c"

typedef int (*conv_fn)(struct adc5_chip *, struct adc5_channel_prop *,
		       struct iio_chan_spec const *, u16 *, u16 *);

struct outcome { int rc; int reads; u16 value; unsigned long timeout; };

struct scenario {
	const char *name;
	int configure_ret;
	long eoc_ms;
	u8 fault;
	bool spurious_irq;
};

static struct outcome run(conv_fn fn, const struct scenario *s)
{
	struct device dev = { 0 };
	struct adc5_chip adc = { .dev = &dev };
	struct adc5_channel_prop prop = { .channel = 0x4b, .datasheet_name = "gpio2_pu2" };
	struct iio_chan_spec chan = { 0 };
	u16 v = 0xdead, cur = 0;
	struct outcome o;

	memset(&hw, 0, sizeof(hw));
	hw.configure_ret = s->configure_ret;
	hw.eoc_ms = s->eoc_ms;
	hw.fault = s->fault;
	hw.spurious_irq = s->spurious_irq;
	hw.result = 0x2000;	/* half scale: 25 °C */
	hw.stale = 0;		/* reset value: reads as the hottest entry */
	o.rc = fn(&adc, &prop, &chan, &v, &cur);
	if (adc.lock.held != 0 || hw.locks != 1) {
		fprintf(stderr, "FAIL %s: unbalanced lock\n", s->name);
		exit(1);
	}
	o.reads = hw.data_reads;
	o.value = o.reads ? v : 0xdead;
	o.timeout = hw.timeout_seen;
	return o;
}

int main(void)
{
	static const struct scenario sc[] = {
		{ "normal (2 ms)", 0, 2, 0, false },
		{ "late but valid (40 ms, arbiter contention)", 0, 40, 0, false },
		{ "never finishes", 0, -1, 0, false },
		{ "conversion fault", 0, 3, ADC5_USR_STATUS1_CONV_FAULT, false },
		{ "completion without EOC", 0, -1, 0, true },
		{ "configure fails", -EIO, 2, 0, false },
	};
	int fail = 0;

	for (size_t i = 0; i < sizeof(sc) / sizeof(sc[0]); i++) {
		struct outcome p = run(pinned_adc7_do_conversion, &sc[i]);
		struct outcome n = run(patched_adc7_do_conversion, &sc[i]);
		struct outcome s = run(stock_adc7_do_conversion, &sc[i]);
		bool same = n.rc == s.rc && n.reads == s.reads && n.value == s.value;

		printf("%-44s pinned rc=%-4d value=%-6s patched rc=%-4d stock rc=%-4d %s\n",
		       sc[i].name, p.rc, p.reads ? (p.value == 0 ? "STALE0" : "ok") : "-",
		       n.rc, s.rc, same ? "patched==stock" : "MISMATCH");
		if (!same)
			fail = 1;
		/* Whatever happens, the patched driver never returns data that no
		 * finished, fault-free conversion produced. */
		if (n.rc == 0 && n.value != 0x2000)
			fail = 1;
	}
	/* The defect the patch removes, as seen on the seventh boot's kernel. */
	struct outcome p = run(pinned_adc7_do_conversion, &sc[1]);
	if (!(p.rc == 0 && p.value == 0)) {
		fprintf(stderr, "FAIL the pinned driver no longer returns stale data on a late conversion\n");
		fail = 1;
	}
	struct outcome n = run(patched_adc7_do_conversion, &sc[1]);
	struct outcome s = run(stock_adc7_do_conversion, &sc[1]);
	if (n.timeout != 501 || s.timeout != 501 || p.timeout != 10) {
		fprintf(stderr, "FAIL timeouts: pinned %lu, patched %lu, stock %lu ms\n", p.timeout, n.timeout, s.timeout);
		fail = 1;
	}
	if (fail)
		return 1;
	printf("PASS ADC7 conversion: patched equals stock in all 6 cases (timeout 501 ms, -ETIMEDOUT, EOC check, "
	       "fault -EIO); the pinned 10 ms version returns stale code 0 when late or missing\n");
	return 0;
}
