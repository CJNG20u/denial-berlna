/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Physical SM7325 UFS single-request confinement candidate.
 *
 * Activation is deliberately disabled in this candidate: there is no sysfs,
 * debugfs, module-parameter, command-line or exported-symbol arming path.
 * The window remains disarmed unless a separately reviewed kernel grant
 * issuer modifies it while holding the physical lock. Even if armed, the
 * thermal witness defaults to zero (stale), so requests are denied until a
 * trusted witness updates it.
 */
#include <linux/blkdev.h>
#include <linux/device.h>
#include <linux/platform_device.h>
#include <linux/spinlock.h>
#include <linux/types.h>

#include "ufs-bound.h"
#include "qualification-window.h"
#include "physical-payload.h"

struct qualification_window berlna_physical_window = {
	.lba = 3903744,
	.armed = 0,
	.payload = BERLNA_PHYSICAL_PAYLOAD_INIT,
};

static DEFINE_SPINLOCK(berlna_physical_lock);
static u64 berlna_physical_generation = 1;
static u64 berlna_physical_thermal_ms;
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
	berlna_physical_accepted = false;
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
}

static bool berlna_physical_write(struct ufs_hba *hba,
				  struct scsi_cmnd *cmd)
{
	unsigned long flags;
	bool ok = false;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	if (READ_ONCE(berlna_physical_window.armed) &&
	    hba == berlna_physical_window.controller &&
	    hba->ufshcd_state == UFSHCD_STATE_OPERATIONAL &&
	    !hba->eh_flags && !hba->shutting_down && !hba->pm_op_in_progress) {
		ok = qualification_request(&berlna_physical_window, hba, cmd,
					   berlna_physical_generation,
					   READ_ONCE(berlna_physical_thermal_ms));
		if (ok)
			berlna_physical_accepted = true;
	}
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
