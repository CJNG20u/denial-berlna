// SPDX-License-Identifier: GPL-2.0-only
/* Memory-only register model for check-phase8-charging.py. */
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
#define BIT(n) (1U << (n))
#define GENMASK(h,l) ((2U << (h)) - (1U << (l)))
#define FIELD_PREP(mask,v) (((v) << __builtin_ctz(mask)) & (mask))
#define MEAS_INT_1S 2
struct adc5_chip { int poll_eoc, complete; };
struct adc5_channel_prop { int sid, channel, cal_val, cal_method, decimation, avg_samples, hw_settle_time; };
struct params {
	int sid, btm_ch, meas_time, decimation, cal_sel, fast_avg_samples, adc_ch, hw_settle_time;
	int adc_channel, channel, cal_method, avg_samples;
};
static u8 bank[256];
static int step;
static void reinit_completion(int *done) { *done = 0; }
static int adc5_masked_write(struct adc5_chip *adc, int off, int mask, int val)
{
	assert(step++ == 0 && off == 0x40 && mask == 15);
	bank[off] = (bank[off] & ~mask) | (val & mask);
	return 0;
}
static int adc5_read(struct adc5_chip *adc, int off, u8 *data, int n)
{
	assert(step++ == 1 && off == 0x42 && n == 4);
	memcpy(data, bank + off, n);
	return 0;
}
static int adc5_write(struct adc5_chip *adc, int off, u8 *data, int n)
{
	assert((step == 2 && off == 0x42 && n == 4) ||
	       (step == 3 && off == 0x47 && n == 1));
	step++;
	memcpy(bank + off, data, n);
	return 0;
}
#include "setup.h"

int main(int argc, char **argv)
{
	assert(argc == 2);
	int slot = atoi(argv[1]);
	assert(slot >= 0 && slot < 8);
	/* Defaults verified against both pinned parsers. Zero means timer
	 * calibration and one sample. Decimation 2 and settle 2 are indices. */
	struct adc5_channel_prop p = { .sid = 3, .channel = 0x4b, .cal_method = 1,
		.decimation = 2, .hw_settle_time = 2 };
	struct params m = { .sid = 3, .btm_ch = slot, .meas_time = 2, .decimation = 2,
		.cal_sel = 1, .adc_ch = 0x4b, .hw_settle_time = 2,
		.adc_channel = 0x34b, .channel = slot, .cal_method = 1 };
	for (int b = 0; b < 256; b++) {
		struct adc5_chip adc = { .complete = 1 };
		u8 tm[14];
		memset(bank, b, sizeof(bank));
		memset(tm, b, sizeof(tm));
		step = 0;
		assert(!adc7_configure(&adc, &p) && step == 4 && !adc.complete);
		assert(bank[0x40] == ((b & 0xf0) | 3));
		assert(bank[0x42] == ((b & 0x83) | 0x18));
		assert(bank[0x43] == (b & 0xf8) && bank[0x44] == 0x4b);
		assert(bank[0x45] == ((b & 0xf0) | 2) && bank[0x47] == 0x80);
		monitor(tm, &m);
		assert(tm[0] == 3 && tm[1] == ((b & 0x13) | (slot << 5) | 8));
		assert(tm[2] == ((b & 0xc3) | 0x18));
		assert(tm[3] == 0x80 && tm[4] == 0x4b && tm[5] == 2);
	}
}
