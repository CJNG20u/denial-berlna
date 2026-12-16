// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 8 thermal layer, host test of the pinned ADC7 thermistor arithmetic.
 *
 * tests/check-phase8-thermal.sh compiles this with the pinned Perpetua
 * drivers/iio/adc/qcom-vadc-common.c (git show, never edited) and the pinned
 * include/linux/iio/adc/qcom-vadc-common.h. Every other <linux/...> header
 * it includes is an empty stub; the few kernel helpers it needs are below.
 *
 * What is checked, for the 100 kΩ pull-up ratiometric ADC7 channels used by
 * kernel/phase8/berlna-thermal.dtsi (SCALE_HW_CALIB_THERM_100K_PU_PM7):
 *   - code -> m°C is monotonic (an NTC: a higher code is colder);
 *   - half scale (R = R_PU = 100 kΩ, the NTCG104EF104 R25) reads 25600: the
 *     pinned adcmap7_100k (identical to the stock Lineage table) steps 1024
 *     per °C, so these channels report °C x 1024, not m°C. Linux and stock
 *     Android report the same numbers; a trip of N fires at N / 1.024 m°C;
 *   - for 25, 45 (passive) and 60 °C (critical), the ADC-TM5 gen2 threshold
 *     code (qcom_adc_tm5_gen2_temp_res_scale, what adc_tm5_gen2_configure
 *     programs) converts back to the same temperature within 1 °C, and the
 *     hotter trip has the lower code (the "low voltage threshold");
 *   - the failure directions: an open thermistor (code near full scale)
 *     reads cold or is rejected, a shorted one (code 0) reads the hottest
 *     table value, which is above the critical trip.
 */
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
typedef int64_t s64;
struct u32_fract { u32 numerator, denominator; };
#define BIT(n) (1UL << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define EXPORT_SYMBOL(x)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)
#define MODULE_AUTHOR(x)
#define MILLI 1000L
#define MICRO 1000000L
#define KELVINMIL_CELSIUSMIL 273150
#define DIV_ROUND_CLOSEST(x, d) ({ __typeof__(x) x_ = (x); __typeof__(d) d_ = (d); \
	(((x_) > 0) == ((d_) > 0)) ? (((x_) + ((d_) / 2)) / (d_)) : (((x_) - ((d_) / 2)) / (d_)); })
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
static inline s64 div64_s64(s64 a, s64 b) { return a / b; }
static inline s64 div_s64(s64 a, s32 b) { return a / b; }
static inline u64 div64_u64(u64 a, u64 b) { return a / b; }
static inline u64 div_u64(u64 a, u32 b) { return a / b; }
static inline bool is_power_of_2(unsigned long n) { return n && !(n & (n - 1)); }
static inline unsigned long __ffs(unsigned long w) { return __builtin_ctzl(w); }
static inline unsigned long __ffs64(u64 w) { return __builtin_ctzll(w); }
static inline long milli_kelvin_to_millicelsius(long t) { return t - KELVINMIL_CELSIUSMIL; }
#define do_div(n, base) ({ u32 b_ = (base); u32 r_ = (u64)(n) % b_; (n) = (u64)(n) / b_; r_; })
#define pr_err(...) fprintf(stderr, __VA_ARGS__)
/* include/linux/fixp-arith.h, fixp_linear_interpolate() as pinned. */
static inline int fixp_linear_interpolate(int x0, int y0, int x1, int y1, int x)
{
	if (y0 == y1 || x == x0)
		return y0;
	if (x1 == x0 || x == x1)
		return y1;
	return y0 + ((y1 - y0) * (x - x0) / (x1 - x0));
}

#include "qcom-vadc-common.c"
#include "motorola-scale.h"

static int failures;
#define CHECK(cond, ...) do { if (!(cond)) { printf("FAIL " __VA_ARGS__); printf("\n"); failures++; } } while (0)

static const struct adc5_data adc7 = { .full_scale_code_raw = RATIO_MAX_ADC7 };
static unsigned int unity; /* prescale index of qcom,pre-scaling = <1 1> */

static int to_mdec(u16 code, int *out)
{
	return qcom_adc5_hw_scale(SCALE_HW_CALIB_THERM_100K_PU_PM7, unity, &adc7, code, out);
}

int main(void)
{
	int prev = INT_MAX, t, rc;
	unsigned int code;

	rc = qcom_adc5_prescaling_from_dt(1, 1);
	CHECK(rc >= 0, "pre-scaling <1 1> not in the pinned table (%d)", rc);
	unity = rc;

	_Static_assert(ARRAY_SIZE(adcmap7_100k) == ARRAY_SIZE(mmi_adcmap7_100k), "table size");
	for (unsigned i = 0; i < ARRAY_SIZE(adcmap7_100k); i++)
		CHECK(adcmap7_100k[i].x == mmi_adcmap7_100k[i].x &&
		      adcmap7_100k[i].y == mmi_adcmap7_100k[i].y, "Motorola table row %u", i);

	/* Invert the eighth-boot charging extrema. Raw codes were not logged. */
	int matches = 0;
	for (code = 0; code < RATIO_MAX_ADC7; code++) {
		int stock = 0;
		int ret = mmi_qcom_vadc7_scale_hw_calib_therm(NULL, NULL, code, &stock);
		rc = to_mdec(code, &t);
		CHECK(rc == 0, "code %u: rc %d", code, rc);
		CHECK(ret == rc && t == stock, "code %u: Motorola %d vs Perpetua %d", code, stock, t);
		if (t == 58400 || t == 59584) {
			printf("charging sample %d -> compatible code %u, %lu ohms\n", t, code,
			       (unsigned long)code * R_PU_100K / (RATIO_MAX_ADC7 - code));
			matches++;
		}
		CHECK(t <= prev, "not monotonic at code %u (%d after %d)", code, t, prev);
		prev = t;
	}
	CHECK(matches == 2, "expected two matching codes, got %d", matches);
	if (!failures)
		printf("PASS Motorola and Perpetua ADC7 tables and all 16384 valid conversions agree\n");
	rc = to_mdec(RATIO_MAX_ADC7 / 2, &t);
	CHECK(rc == 0 && t == 25 * 1024, "half scale reads %d, not 25 °C x 1024", t);
	printf("ADC7 100K_PU: half scale (R = 100 kΩ, 25 °C) -> %d (table unit: °C x 1024)\n", t);

	static const int trips[] = { 25000, 45000, 60000 };
	u16 codes[3];
	for (int i = 0; i < 3; i++) {
		codes[i] = qcom_adc_tm5_gen2_temp_res_scale(trips[i]);
		rc = to_mdec(codes[i], &t);
		CHECK(rc == 0 && abs(t - trips[i]) <= 1000, "trip %d: code %u reads back %d", trips[i], codes[i], t);
		CHECK(codes[i] > 0 && codes[i] < RATIO_MAX_ADC7, "trip %d: code %u out of range", trips[i], codes[i]);
		printf("ADC-TM5 gen2 threshold %5d -> code %5u (0x%04x) -> reads back %d; true %.1f °C\n",
		       trips[i], codes[i], codes[i], t, trips[i] / 1024.0);
	}
	CHECK(codes[0] > codes[1] && codes[1] > codes[2], "hotter trips must have lower codes");

	rc = to_mdec(0, &t);
	CHECK(rc == 0 && t > 60000, "shorted thermistor reads %d, not above the critical trip", t);
	printf("shorted (code 0) -> %d: above the 60000 critical trip (fails safe: power-off)\n", t);
	rc = to_mdec(RATIO_MAX_ADC7 - 1, &t);
	CHECK(rc == 0 && t < 0, "open thermistor reads %d, not cold", t);
	printf("open (code 0x3fff) -> %d: reads cold (an open sensor hides heat; see the runbook baseline check)\n", t);
	rc = to_mdec(RATIO_MAX_ADC7, &t);
	CHECK(rc == -EINVAL, "full-scale code accepted (rc %d)", rc);

	if (failures) {
		printf("FAIL %d check(s)\n", failures);
		return 1;
	}
	printf("PASS ADC7 thermistor scale: monotonic, 25 °C (25600) at half scale, ADC-TM thresholds round-trip within 1000 units\n");
	return 0;
}
