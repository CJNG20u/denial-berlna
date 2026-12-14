/* SPDX-License-Identifier: GPL-2.0+ */
/*
 * denial-berlna load-address allocation for board_late_init().
 *
 * This is the single implementation of the "allocate a buffer with LMB and
 * publish its address in the environment" sequence. It is compiled into:
 *   - the Snapdragon board code (arch/arm/mach-snapdragon/board.c, patch 0004),
 *   - the QEMU emulation board (emulation patch 0002), so the QEMU chainload
 *     tests run the real sequence against the real lib/lmb.c,
 *   - the host unit test tests/test-berlna-lmb.py, with mocked primitives.
 *
 * Phase 5G: patch 0004 used to treat a negated lmb_alloc() result as a
 * failure. But lmb_alloc_mem() returns 0 on success and a negative errno, so
 * every successful allocation made board_late_init() return -ENOMEM, and
 * INITCALL() then hung U-Boot. This helper is the only place that interprets
 * the return value: nonzero is failure, zero is success.
 *
 * The header deliberately includes no U-Boot header. Before including it,
 * the including file must define:
 *
 *   int berlna_lmb_alloc_any(unsigned long long size, unsigned long long align,
 *                            unsigned long long *addr);
 *       lmb_alloc_mem(LMB_MEM_ALLOC_ANY, align, addr, size, LMB_NONE) with
 *       *addr preset to LMB_ALLOC_ANYWHERE (0). Returns 0 on success.
 *   int berlna_lmb_set_hex(const char *var, unsigned long long value);
 *       env_set_hex(). Returns 0 on success.
 *   int berlna_lmb_range_ok(unsigned long long base, unsigned long long size);
 *       Nonzero when [base, base + size) lies inside one DRAM bank.
 *   void berlna_lmb_progress(unsigned int state);
 *       Called after each step with a BERLNA_LMB_STATE_* value. It may do
 *       nothing; the diagnostic build writes a framebuffer beacon.
 */
#ifndef __BERLNA_LMB_H__
#define __BERLNA_LMB_H__

#define BERLNA_LMB_ALIGN		0x200000ULL	/* SZ_2M, as upstream */
#define BERLNA_LMB_KERNEL_SIZE		0x8000000ULL	/* SZ_128M */
#define BERLNA_LMB_RAMDISK_SIZE		0x8000000ULL	/* SZ_128M */
#define BERLNA_LMB_KERNEL_COMP_SIZE	0x4000000ULL	/* SZ_64M */
#define BERLNA_LMB_SCRIPT_SIZE		0x400000ULL	/* SZ_4M */
#define BERLNA_LMB_PXEFILE_SIZE		0x400000ULL	/* SZ_4M */
#define BERLNA_LMB_FDT_SIZE		0x200000ULL	/* SZ_2M */
#define BERLNA_LMB_FDTOVERLAY_SIZE	0x100000ULL	/* SZ_1M */

/* Errno values (identical in U-Boot and on the host). */
#define BERLNA_LMB_ENOMEM		12
#define BERLNA_LMB_EFAULT		14
#define BERLNA_LMB_EINVAL		22

/* Progress states; equal to the Phase 5F BERLNA_DIAG_STATE_* codes 22..29. */
#define BERLNA_LMB_STATE_LOADADDR	22
#define BERLNA_LMB_STATE_RAMDISK	23
#define BERLNA_LMB_STATE_KERNEL_COMP	24
#define BERLNA_LMB_STATE_SCRIPTADDR	25
#define BERLNA_LMB_STATE_PXEFILE	26
#define BERLNA_LMB_STATE_FASTBOOT	27
#define BERLNA_LMB_STATE_FDT_ADDR	28
#define BERLNA_LMB_STATE_OVERLAY	29

/*
 * Reserve @size bytes, 2 MiB aligned, and publish the base address in @var.
 * Publish nothing unless LMB reports success AND the address is non-zero,
 * aligned, free of overflow and inside one DRAM bank. Upstream
 * _lmb_alloc_base() can return 0 without writing *addr when recording the
 * region fails; the address is then still LMB_ALLOC_ANYWHERE (0), and the
 * zero check rejects it.
 *
 * Kept out of line so the binary check in scripts/validate-chainload.sh can
 * verify the compiled success and failure paths of the lmb_alloc_mem() call.
 */
static int __attribute__((__noinline__, __unused__))
berlna_alloc_env(const char *var, unsigned long long size,
		 unsigned long long *out)
{
	unsigned long long addr = 0;
	int ret;

	if (!var || !size)
		return -BERLNA_LMB_EINVAL;

	ret = berlna_lmb_alloc_any(size, BERLNA_LMB_ALIGN, &addr);
	if (ret)
		return ret < 0 ? ret : -BERLNA_LMB_ENOMEM;

	if (!addr || (addr & (BERLNA_LMB_ALIGN - 1)) ||
	    size > ~0ULL - addr || !berlna_lmb_range_ok(addr, size))
		return -BERLNA_LMB_EFAULT;

	ret = berlna_lmb_set_hex(var, addr);
	if (ret)
		return ret < 0 ? ret : -BERLNA_LMB_EINVAL;

	if (out)
		*out = addr;
	return 0;
}

/*
 * The upstream qcom board_late_init() allocation order and sizes, failing on
 * the first error. ${loadaddr} and ${kernel_addr_r} share one 128 MiB buffer
 * unless fastboot moves ${loadaddr} to its own buffer. Returns 0 and sets
 * @fdt_addr on success, or a negative errno.
 */
static inline __attribute__((__always_inline__)) int
berlna_alloc_load_addrs(int fastboot, unsigned long long fastboot_size,
			int fdt_overlay, unsigned long long *fdt_addr)
{
	unsigned long long addr = 0;
	int ret;

	ret = berlna_alloc_env("loadaddr", BERLNA_LMB_KERNEL_SIZE, &addr);
	if (ret)
		return ret;
	ret = berlna_lmb_set_hex("kernel_addr_r", addr);
	if (ret)
		return -BERLNA_LMB_EINVAL;
	berlna_lmb_progress(BERLNA_LMB_STATE_LOADADDR);

	ret = berlna_alloc_env("ramdisk_addr_r", BERLNA_LMB_RAMDISK_SIZE, 0);
	if (ret)
		return ret;
	berlna_lmb_progress(BERLNA_LMB_STATE_RAMDISK);

	ret = berlna_alloc_env("kernel_comp_addr_r",
			       BERLNA_LMB_KERNEL_COMP_SIZE, 0);
	if (ret)
		return ret;
	ret = berlna_lmb_set_hex("kernel_comp_size",
				 BERLNA_LMB_KERNEL_COMP_SIZE);
	if (ret)
		return -BERLNA_LMB_EINVAL;
	berlna_lmb_progress(BERLNA_LMB_STATE_KERNEL_COMP);

	ret = berlna_alloc_env("scriptaddr", BERLNA_LMB_SCRIPT_SIZE, 0);
	if (ret)
		return ret;
	berlna_lmb_progress(BERLNA_LMB_STATE_SCRIPTADDR);

	ret = berlna_alloc_env("pxefile_addr_r", BERLNA_LMB_PXEFILE_SIZE, 0);
	if (ret)
		return ret;
	berlna_lmb_progress(BERLNA_LMB_STATE_PXEFILE);

	if (fastboot) {
		/*
		 * Upstream overrides ${loadaddr} with the fastboot buffer so
		 * ${loadaddr} and ${kernel_addr_r} differ for Android boot
		 * images.
		 */
		ret = berlna_alloc_env("fastboot_addr_r", fastboot_size, &addr);
		if (ret)
			return ret;
		ret = berlna_lmb_set_hex("loadaddr", addr);
		if (ret)
			return -BERLNA_LMB_EINVAL;
		berlna_lmb_progress(BERLNA_LMB_STATE_FASTBOOT);
	}

	ret = berlna_alloc_env("fdt_addr_r", BERLNA_LMB_FDT_SIZE, fdt_addr);
	if (ret)
		return ret;
	berlna_lmb_progress(BERLNA_LMB_STATE_FDT_ADDR);

	if (fdt_overlay) {
		ret = berlna_alloc_env("fdtoverlay_addr_r",
				       BERLNA_LMB_FDTOVERLAY_SIZE, 0);
		if (ret)
			return ret;
	}
	berlna_lmb_progress(BERLNA_LMB_STATE_OVERLAY);

	return 0;
}

#endif /* __BERLNA_LMB_H__ */
