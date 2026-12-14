/* SPDX-License-Identifier: GPL-2.0+ */
/*
 * Phase 5F denial-berlna diagnostic state codes and framebuffer geometry.
 *
 * Diagnostic builds only. The beacon writes a six-band black/white code into
 * the first display frame of the validated ABL/control-DTB splash
 * intersection. The geometry is the control DTB's /chosen/framebuffer node
 * (a8r8g8b8, 1080x2460, stride 4320) and is checked against the DTB by the
 * host tests. bit 5 is the top band; 1 = white, 0 = black.
 *
 * Code 0 (all black) and 63 (all white, reserved for the legacy stage 1
 * solid white) are never used as state or fatal codes.
 */
#ifndef __BERLNA_DIAG_H__
#define __BERLNA_DIAG_H__

#define BERLNA_DIAG_BANDS		6
#define BERLNA_DIAG_WIDTH		1080
#define BERLNA_DIAG_HEIGHT		2460
#define BERLNA_DIAG_STRIDE		4320
#define BERLNA_DIAG_BAND_ROWS		(BERLNA_DIAG_HEIGHT / BERLNA_DIAG_BANDS)
#define BERLNA_DIAG_FRAME_BYTES		((unsigned long long)BERLNA_DIAG_STRIDE * BERLNA_DIAG_HEIGHT)
#define BERLNA_DIAG_WHITE		0xffffffffu
#define BERLNA_DIAG_BLACK		0x00000000u

/* Linear progress states, written after the named step succeeds. */
enum berlna_diag_state {
	BERLNA_DIAG_STATE_GUARDS_OK		= 1,
	BERLNA_DIAG_STATE_BDINFO		= 2,
	BERLNA_DIAG_STATE_PRERELOC_END		= 3,
	BERLNA_DIAG_STATE_MMU_ENTRY		= 4,
	BERLNA_DIAG_STATE_MMU_DONE		= 5,
	BERLNA_DIAG_STATE_PGPROT_DONE		= 6,
	BERLNA_DIAG_STATE_MALLOC_DONE		= 7,
	BERLNA_DIAG_STATE_OF_LIVE_PRE		= 8,
	BERLNA_DIAG_STATE_OF_LIVE_DONE		= 9,
	BERLNA_DIAG_STATE_DM_SCAN_DONE		= 10,
	BERLNA_DIAG_STATE_DM_DONE		= 11,
	BERLNA_DIAG_STATE_BOARD_INIT_ENTRY	= 12,
	BERLNA_DIAG_STATE_BOARD_INIT_DONE	= 13,
	BERLNA_DIAG_STATE_LMB_DONE		= 14,
	BERLNA_DIAG_STATE_SERIAL_DONE		= 15,
	BERLNA_DIAG_STATE_ENV_DONE		= 16,
	BERLNA_DIAG_STATE_STDIO_DONE		= 17,
	BERLNA_DIAG_STATE_CONSOLE_DONE		= 18,
	BERLNA_DIAG_STATE_BOARDINFO_DONE	= 19,
	BERLNA_DIAG_STATE_LATE_ENTRY		= 20,
	BERLNA_DIAG_STATE_PREVBL_RESERVED	= 21,
	BERLNA_DIAG_STATE_LOADADDR_DONE		= 22,
	BERLNA_DIAG_STATE_RAMDISK_DONE		= 23,
	BERLNA_DIAG_STATE_KERNEL_COMP_DONE	= 24,
	BERLNA_DIAG_STATE_SCRIPTADDR_DONE	= 25,
	BERLNA_DIAG_STATE_PXEFILE_DONE		= 26,
	BERLNA_DIAG_STATE_FASTBOOT_DONE		= 27,
	BERLNA_DIAG_STATE_FDT_ADDR_DONE		= 28,
	BERLNA_DIAG_STATE_OVERLAY_DONE		= 29,
	BERLNA_DIAG_STATE_LATE_DONE		= 30,
	BERLNA_DIAG_STATE_LAST_STAGE_INIT	= 31,
	BERLNA_DIAG_STATE_MAIN_LOOP		= 32,
};

/* Fatal states. The first fatal code written wins. */
enum berlna_diag_fatal {
	/* Phase 5G: board_late_init() load-address allocation/env failure. */
	BERLNA_DIAG_FATAL_LATE_ALLOC		= 48,
	BERLNA_DIAG_FATAL_GUARD_ABL_FDT		= 50,
	BERLNA_DIAG_FATAL_GUARD_EMPTY_WINDOW	= 51,
	BERLNA_DIAG_FATAL_GUARD_OUTSIDE_BANK	= 52,
	BERLNA_DIAG_FATAL_GUARD_OVERLAP_FDT	= 53,
	BERLNA_DIAG_FATAL_GUARD_OVERLAP_INITRD	= 54,
	BERLNA_DIAG_FATAL_PREVBL_FDT_INVALID	= 55,
	BERLNA_DIAG_FATAL_PREVBL_RESERVE_FDT	= 56,
	BERLNA_DIAG_FATAL_PREVBL_RESERVE_INITRD	= 57,
	BERLNA_DIAG_FATAL_OF_LIVE		= 58,
	BERLNA_DIAG_FATAL_DM_BIND		= 59,
	BERLNA_DIAG_FATAL_CMD_DB_BASE		= 60,
	BERLNA_DIAG_FATAL_CMD_DB_MAGIC		= 61,
	BERLNA_DIAG_FATAL_DM_INIT		= 62,
};

/*
 * Phase 5H: Linux early-boot breadcrumbs (kernel patch
 * kernel/patches/0003-*), written with the same six-band encoding after
 * U-Boot hands over. Off unless the kernel command line has
 * "berlna.breadcrumb=1". Codes 33-44 are disjoint from U-Boot's 1-32 and
 * 48-62. A kernel panic redraws the last code with magenta instead of white
 * bands (magenta is the same colour if the panel swaps red and blue).
 */
enum berlna_diag_linux {
	BERLNA_DIAG_LINUX_SETUP_ARCH		= 33,	/* entered; FDT + memblock ready */
	BERLNA_DIAG_LINUX_SETUP_ARCH_DONE	= 34,	/* paging, unflatten, PSCI, CPUs */
	BERLNA_DIAG_LINUX_MM_DONE		= 35,	/* mm_core_init() */
	BERLNA_DIAG_LINUX_IRQ_DONE		= 36,	/* init_IRQ() (GIC) */
	BERLNA_DIAG_LINUX_TIMER_DONE		= 37,	/* time_init() + calibrate_delay() */
	BERLNA_DIAG_LINUX_KERNEL_INIT		= 38,	/* kernel_init_freeable() entry */
	BERLNA_DIAG_LINUX_SMP_DONE		= 39,	/* smp_init(): secondary CPUs */
	BERLNA_DIAG_LINUX_ARCH_INITCALLS	= 40,	/* before arch initcalls */
	BERLNA_DIAG_LINUX_ARCH_INITCALLS_DONE	= 41,	/* platform devices (ramoops, TLMM) */
	BERLNA_DIAG_LINUX_DEVICE_INITCALLS	= 42,	/* subsys/fs done (GCC); before drivers */
	BERLNA_DIAG_LINUX_INITCALLS_DONE	= 43,	/* all initcalls done */
	BERLNA_DIAG_LINUX_RUN_INIT		= 44,	/* executing the initramfs /init */
};

#define BERLNA_DIAG_PANIC_ON		0xffff00ffu	/* magenta (a8r8g8b8) */

static inline int berlna_diag_code_ok(unsigned int code)
{
	return code > 0 && code < 63;
}

/* Return the 32-bit solid word for one horizontal band of the code. */
static inline unsigned int berlna_diag_band_word(unsigned int code,
						 unsigned int band)
{
	unsigned int shift;

	if (band >= BERLNA_DIAG_BANDS || !berlna_diag_code_ok(code))
		return BERLNA_DIAG_BLACK;
	shift = BERLNA_DIAG_BANDS - 1 - band;
	return (code & (1u << shift)) ? BERLNA_DIAG_WHITE :
					BERLNA_DIAG_BLACK;
}

/* Same, with @on drawn for the 1 bands (Linux panic: BERLNA_DIAG_PANIC_ON). */
static inline unsigned int berlna_diag_band_word_on(unsigned int code,
						    unsigned int band,
						    unsigned int on)
{
	return berlna_diag_band_word(code, band) == BERLNA_DIAG_WHITE ?
		on : BERLNA_DIAG_BLACK;
}

#ifdef CONFIG_BERLNA_DIAG
int berlna_diag_early(void);
void berlna_diag_state(unsigned int code);
void berlna_diag_fatal(unsigned int code);
#else
static inline int berlna_diag_early(void) { return 0; }
static inline void berlna_diag_state(unsigned int code) { }
static inline void berlna_diag_fatal(unsigned int code) { }
#endif

#endif /* __BERLNA_DIAG_H__ */
