/* SPDX-License-Identifier: GPL-2.0-only */
/* Installed root only. No installer gate, arbitrary range or raw disk writes. */
#include <linux/platform_device.h>
#include <linux/miscdevice.h>
#include <linux/fs.h>
#include "ufs-bound.h"

static atomic64_t root_diskseq = ATOMIC64_INIT(0);

/* Trusted early init supplies BLKGETDISKSEQ after both GPTs and GUIDs pass.
 * This can only narrow the fixed per-command policy to one disk lifetime. */
static ssize_t bind_root(struct file *file, const char __user *buf,
			 size_t len, loff_t *off)
{
	u64 seq;

	if (len != sizeof(seq) || copy_from_user(&seq, buf, len) || !seq ||
	    atomic64_cmpxchg(&root_diskseq, 0, seq))
		return -EPERM;
	return len;
}

static const struct file_operations root_ops = { .write = bind_root };
static struct miscdevice root_binding = {
	.minor = MISC_DYNAMIC_MINOR, .name = "berlna_root", .mode = 0200,
	.fops = &root_ops,
};
static int __init register_root_binding(void)
{
	return misc_register(&root_binding);
}
late_initcall(register_root_binding);

static bool installed_io(struct ufs_hba *hba, struct scsi_cmnd *cmd)
{
	struct request *rq = scsi_cmd_to_rq(cmd);
	struct gendisk *disk = rq->q->disk;
	struct resource *res;
	u64 seq = atomic64_read(&root_diskseq);

	if (!seq || !disk || seq != READ_ONCE(disk->diskseq) ||
	    cmd->device->host != hba->host || !dev_is_platform(hba->dev) ||
	    !hba->dev->of_node || hba->ufshcd_state != UFSHCD_STATE_OPERATIONAL ||
	    hba->eh_flags || cmd->retries)
		return false;
	res = platform_get_resource(to_platform_device(hba->dev), IORESOURCE_MEM, 0);
	if (!res || res->start != 0x1d84000)
		return false;
	/* sd_shutdown issues a PM passthrough before controller shutdown. */
	if (req_op(rq) == REQ_OP_DRV_IN) {
		const u8 *c = cmd->cmnd;

		return (system_state == SYSTEM_POWER_OFF || system_state == SYSTEM_RESTART ||
			system_state == SYSTEM_HALT) && (rq->rq_flags & RQF_PM) &&
			cmd->device->lun == 4 && !cmd->device->channel && !cmd->device->id &&
			!scsi_bufflen(cmd) && cmd->sc_data_direction == DMA_NONE &&
			((cmd->cmd_len == 10 && c[0] == SYNCHRONIZE_CACHE) ||
			 (cmd->cmd_len == 16 && c[0] == SYNCHRONIZE_CACHE_16)) &&
			!memchr_inv(c + 1, 0, cmd->cmd_len - 1);
	}
	if (req_op(rq) == REQ_OP_WRITE) {
		if (hba->shutting_down || hba->pm_op_in_progress)
			return false;
		cmd->allowed = 0;
	}
	return bound_io(cmd, disk);
}
