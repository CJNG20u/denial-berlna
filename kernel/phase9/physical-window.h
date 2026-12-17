/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Physical SM7325 UFS bounded multi-request confinement candidate.
 *
 * Activation is disabled: there is no sysfs, debugfs, module-parameter,
 * command-line or exported-symbol arming path. The window starts disarmed
 * and the thermal witness starts stale, so even an accidental armed bit
 * cannot admit a request until a separately reviewed grant issuer and
 * trusted thermal witness update them under berlna_physical_lock.
 */
#include <linux/blkdev.h>
#include <linux/device.h>
#include <linux/platform_device.h>
#include <linux/spinlock.h>
#include <linux/types.h>

#include "ufs-bound.h"
#include "install-window.h"

struct install_window berlna_physical_window = {
	.first_lba = INSTALL_FIRST_LBA,
	.last_lba = INSTALL_LAST_LBA,
	.max_requests = INSTALL_LAST_LBA - INSTALL_FIRST_LBA,
	.armed = 0,
};

static DEFINE_SPINLOCK(berlna_physical_lock);
static u64 berlna_physical_generation = 1;
static u64 berlna_physical_thermal_ms;
static u64 berlna_physical_reported;
static bool berlna_physical_accepted;

static bool berlna_physical_controller(const struct ufs_hba *hba)
{
	struct device *dev = hba ? hba->dev : NULL;

	return dev && dev_is_platform(dev) && dev->of_node;
}

void berlna_physical_revoke(void)
{
	unsigned long flags;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	WRITE_ONCE(berlna_physical_window.armed, 0);
	berlna_physical_window.completed = 0;
	berlna_physical_accepted = false;
	berlna_physical_reported = 0;
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
}

static bool berlna_physical_write(struct ufs_hba *hba,
				  struct scsi_cmnd *cmd)
{
	unsigned long flags;
	bool ok = false;
	u64 before;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	if (!READ_ONCE(berlna_physical_window.armed))
		goto out;
	if (hba != berlna_physical_window.controller ||
	    hba->ufshcd_state != UFSHCD_STATE_OPERATIONAL ||
	    hba->eh_flags || hba->shutting_down || hba->pm_op_in_progress) {
		berlna_physical_window.armed = 0;
		berlna_physical_accepted = false;
		goto out;
	}
	before = READ_ONCE(berlna_physical_window.accepted_bytes);
	ok = install_request(&berlna_physical_window, hba, cmd,
			     berlna_physical_generation,
			     READ_ONCE(berlna_physical_thermal_ms));
	if (ok) {
		berlna_physical_accepted = true;
		/* Coarse progress evidence for the host monitor. */
		if (READ_ONCE(berlna_physical_window.completed)) {
			pr_info("P10 INSTALL complete bytes=%llu requests=%llu\n",
				berlna_physical_window.accepted_bytes,
				berlna_physical_window.requests);
		} else if (before / (256ULL << 20) !=
			   READ_ONCE(berlna_physical_window.accepted_bytes) / (256ULL << 20)) {
			berlna_physical_reported = READ_ONCE(berlna_physical_window.accepted_bytes);
			pr_info("P10 INSTALL progress bytes=%llu requests=%llu\n",
				berlna_physical_reported,
				berlna_physical_window.requests);
		}
	} else {
		berlna_physical_window.armed = 0;
		berlna_physical_window.completed = 0;
		berlna_physical_accepted = false;
	}
out:
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
	return ok;
}

static bool berlna_physical_flush(struct ufs_hba *hba,
				  struct scsi_cmnd *cmd, struct gendisk *disk)
{
	unsigned long flags;
	bool ok = false;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	if (berlna_physical_accepted &&
	    hba == berlna_physical_window.controller && disk &&
	    READ_ONCE(disk->diskseq) == berlna_physical_window.diskseq &&
	    bound_io(cmd, disk))
		ok = true;
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
	return ok;
}

static bool berlna_physical_shutdown_flush(struct ufs_hba *hba,
					   struct scsi_cmnd *cmd)
{
	struct request *rq = scsi_cmd_to_rq(cmd);
	unsigned long flags;
	bool ok = false;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	if (berlna_physical_accepted &&
	    hba == berlna_physical_window.controller &&
	    system_state == SYSTEM_POWER_OFF && hba->shutting_down &&
	    cmd->device->lun == 4 && !cmd->device->channel && !cmd->device->id &&
	    req_op(rq) == REQ_OP_DRV_IN && (rq->rq_flags & RQF_PM) &&
	    cmd->cmd_len == 10 && cmd->cmnd[0] == SYNCHRONIZE_CACHE &&
	    !memchr_inv(cmd->cmnd + 1, 0, 9) &&
	    cmd->sc_data_direction == DMA_NONE && !scsi_bufflen(cmd))
		ok = true;
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
	return ok;
}

static bool berlna_physical_command(struct ufs_hba *hba,
				    struct scsi_cmnd *cmd)
{
	struct request *rq = scsi_cmd_to_rq(cmd);
	enum req_op op = req_op(rq);
	struct gendisk *disk = rq->q ? rq->q->disk : NULL;

	if (!berlna_physical_controller(hba))
		return false;
	switch (op) {
	case REQ_OP_WRITE:
		return berlna_physical_write(hba, cmd);
	case REQ_OP_FLUSH:
		return berlna_physical_flush(hba, cmd, disk);
	case REQ_OP_DRV_IN:
		return berlna_physical_shutdown_flush(hba, cmd);
	default:
		return false;
	}
}
