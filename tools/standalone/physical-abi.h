/* SPDX-License-Identifier: GPL-2.0-only */
/* Approval-gated physical SM7325 UFS installer ABI. */
#ifndef BERLNA_PHYSICAL_ABI_H
#define BERLNA_PHYSICAL_ABI_H
#ifdef __KERNEL__
#include <linux/ioctl.h>
#include <linux/types.h>
#else
#include <stdint.h>
#include <sys/ioctl.h>
#endif

#define BERLNA_PHYSICAL_ABI_VERSION 1
#define BERLNA_PHYSICAL_FIRST_LBA 3903744ULL
#define BERLNA_PHYSICAL_LAST_LBA 61855739ULL
#define BERLNA_PHYSICAL_MAX_REQUEST_BYTES (4ULL << 20)
#define BERLNA_PHYSICAL_MAX_SESSION_MS 3600000ULL
#define BERLNA_PHYSICAL_THERMAL_MS 3000ULL
#define BERLNA_PHYSICAL_GATE_LEN 64

/*
 * Board thermistor limits in ADC7 raw table units (1024 counts per degC).
 * All four board zones in kernel/phase8/berlna-thermal.dtsi share a passive
 * trip at 45000 and a critical trip at 60000.  chg-skin also has the
 * charge-current cooling trips 37888/39936/41984 in berlna-glink.dtsi; those
 * are active cooling below the passive ceiling, not a shutdown limit.  The
 * installer fails closed above the kernel passive trip while preserving the
 * battery <40000 check and the 60000 critical shutdown.  The host monitor
 * scripts/host/phonewave_install_monitor.py enforces the same ceiling.
 */
#define BERLNA_PHYSICAL_BOARD_MIN 10240
#define BERLNA_PHYSICAL_BOARD_MAX 45000

struct berlna_physical_arm {
	uint32_t version;
	int32_t target_fd;
	uint64_t diskseq;
	uint64_t first_lba;
	uint64_t last_lba;
	uint64_t max_requests;
	uint64_t deadline_ms;
	uint64_t reset_epoch;
	char gate_token[BERLNA_PHYSICAL_GATE_LEN];
};

struct berlna_physical_thermal {
	uint32_t version;
	uint32_t reserved;
	int32_t xo;
	int32_t quiet;
	int32_t sdm_skin;
	int32_t chg_skin;
	int32_t pm7325;
	int32_t batt;
	int32_t gpuss0;
	int32_t gpuss1;
	char gate_token[BERLNA_PHYSICAL_GATE_LEN];
};

#define BERLNA_PHYSICAL_IOC_MAGIC 0xB7
#define BERLNA_PHYSICAL_IOC_ARM \
	_IOWR(BERLNA_PHYSICAL_IOC_MAGIC, 1, struct berlna_physical_arm)
#define BERLNA_PHYSICAL_IOC_DISARM \
	_IOR(BERLNA_PHYSICAL_IOC_MAGIC, 2, char)
#define BERLNA_PHYSICAL_IOC_THERMAL \
	_IOW(BERLNA_PHYSICAL_IOC_MAGIC, 3, struct berlna_physical_thermal)
struct berlna_physical_epoch {
	uint32_t version;
	uint32_t reserved;
	uint64_t epoch;
	char gate_token[BERLNA_PHYSICAL_GATE_LEN];
};
#define BERLNA_PHYSICAL_IOC_FINISH _IOW(BERLNA_PHYSICAL_IOC_MAGIC, 5, struct berlna_physical_epoch)
#define BERLNA_PHYSICAL_IOC_EPOCH \
	_IOWR(BERLNA_PHYSICAL_IOC_MAGIC, 4, struct berlna_physical_epoch)
#endif
