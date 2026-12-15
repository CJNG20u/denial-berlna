// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 6D host test: pinned Perpetua 7 nm D-PHY timing and PLL fraction
 * math against the stock berlna PHY table. Pure calculation, no registers.
 * phy.h is generated into scratch by scripts/host/phase6d.py phy.
 */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "tianma.h"

typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;
typedef uint64_t u64;
#define NSEC_PER_MSEC 1000000L
#define DIV_ROUND_UP(n, d) (((n) + (d) - 1) / (d))
#define mult_frac(x, n, d) ((x) / (d) * (n) + (x) % (d) * (n) / (d))
#define max_t(t, a, b) ((t)(a) > (t)(b) ? (t)(a) : (t)(b))
#define DBG(...)
#define EINVAL 22
static u64 div_u64(u64 a, u32 b) { return a / b; }
static u64 div_u64_rem(u64 a, u32 b, u32 *r) { *r = a % b; return a / b; }

/* Test doubles for the fields dsi_pll_calc_dec_frac() reads. */
enum { DSI_PHY_7NM_QUIRK_V4_0 = 1, DSI_PHY_7NM_QUIRK_V4_1 = 2,
       DSI_PHY_7NM_QUIRK_V5_2 = 4, DSI_PHY_7NM_QUIRK_V7_2 = 8 };
struct msm_dsi_phy_cfg { u32 quirks; };
struct msm_dsi_phy { const struct msm_dsi_phy_cfg *cfg; };
struct dsi_pll_7nm { struct msm_dsi_phy *phy; u64 vco_current_rate; };

#include "phy.h"

/* S timing@0 qcom,mdss-dsi-panel-phy-timings, L dsi_phy_timing_v4_0.c order. */
static const u8 stock[14] = { 0x00, 0x1e, 0x08, 0x07, 0x18, 0x16, 0x08,
			      0x08, 0x08, 0x02, 0x04, 0x00, 0x1a, 0x0c };

int main(void)
{
	/* 6C: P DSC pixel clock and byte clock for this line rate. */
	const u64 pclk = (u64)TM_CLOCK_KHZ * 1000 * 412 / TM_HTOTAL;
	const u64 byte = pclk * 24 / (8 * TM_LANES);
	const u64 bit = byte * 8;
	struct msm_dsi_phy_clk_request req = { .bitclk_rate = bit, .escclk_rate = 19200000 };
	struct msm_dsi_dphy_timing t = { 0 };
	const struct msm_dsi_phy_cfg cfg = { DSI_PHY_7NM_QUIRK_V4_1 };	/* sc7280 */
	struct msm_dsi_phy phy = { &cfg };
	struct dsi_pll_7nm pll = { &phy, bit };
	struct dsi_pll_config pc = { 0 };
	u64 vco;

	assert(pclk == 150693003 && byte == 113019752 && bit == 904158016);
	/* Same rates as the 6C 60 Hz candidate: only VTOTAL differs. */
	assert((u64)TM_HTOTAL * TM_VTOTAL * 144 == 1132ULL * 6096 * 60);

	/* 7 nm PLL: within sc7280 VCO range, bit = VCO, byte = VCO / 8. */
	assert(bit >= 600000000ULL && bit <= 5000000000ULL);
	dsi_pll_calc_dec_frac(&pll, &pc);
	vco = ((u64)pc.decimal_div_start << FRAC_BITS | pc.frac_div_start) *
	      (2 * VCO_REF_CLK_RATE) >> FRAC_BITS;	/* inverse, test-only */
	assert(pc.decimal_div_start == 23 && pc.pll_clock_inverters == 0xa0);
	assert(bit - vco < 2 * VCO_REF_CLK_RATE >> FRAC_BITS);
	/* msm takes a boot stream over only within 1/8192 of the mode's rates. */
	assert(bit - vco <= bit / 8192 && (bit - vco) / 6 <= pclk / 8192);
	/* DSI OPP ceiling is on the byte clock: 187.5 MHz lowest level. */
	assert(byte <= 187500000);
	printf("PASS PLL dec %u frac %u, VCO %llu Hz (-%llu), byte %llu, pclk %llu\n",
	       pc.decimal_div_start, pc.frac_div_start, (unsigned long long)vco,
	       (unsigned long long)(bit - vco), (unsigned long long)vco / 8,
	       (unsigned long long)vco / 6);

	assert(!msm_dsi_dphy_timing_calc_v4(&t, &req));
	{
		const u32 calc[14] = { 0, t.clk_zero, t.clk_prepare, t.clk_trail,
				       t.hs_exit, t.hs_zero, t.hs_prepare, t.hs_trail,
				       t.hs_rqst, 2, 4, 0, t.shared_timings.clk_pre,
				       t.shared_timings.clk_post };
		static const char *name[14] = { "lane_cfg", "clk_zero", "clk_prepare",
			"clk_trail", "hs_exit", "hs_zero", "hs_prepare", "hs_trail",
			"hs_rqst", "ta_go", "ta_sure", "ta_get", "clk_pre", "clk_post" };
		int differ = 0;

		for (int i = 0; i < 14; i++) {
			printf("%-11s stock 0x%02x calc 0x%02x%s\n", name[i], stock[i],
			       calc[i], stock[i] == calc[i] ? "" : "  DIFF");
			differ += stock[i] != calc[i];
			/* Every computed field fits its 8-bit register. */
			assert(calc[i] <= 0xff);
		}
		/*
		 * Recorded finding, not a pass condition: a restarted link uses
		 * these computed values, a taken-over stream keeps ABL's.
		 */
		printf("RESULT %d of 14 PHY timing bytes differ from stock\n", differ);
	}
	return 0;
}
