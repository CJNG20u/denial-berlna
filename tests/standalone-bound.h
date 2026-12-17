/* Fixture only. Even a forged lease cannot select the phone controller. */
#include <linux/pci.h>
#include "ufs-bound.h"
static DEFINE_SPINLOCK(test_lock);
static u64 test_seq, test_end;
static bool test_revoked, closed, drained, wrote;

static int test_lease(const char *value, const struct kernel_param *kp)
{
	u64 seq;
	unsigned long flags;
	int result = -EPERM;

	if (kstrtou64(value, 10, &seq))
		return -EINVAL;
	spin_lock_irqsave(&test_lock, flags);
	if (!seq) {
		closed = true;
		result = 0;
	} else if (!closed && !test_seq && !READ_ONCE(test_revoked)) {
		test_seq = seq;
		test_end = ktime_get_boottime_seconds() + 60;
		result = 0;
	}
	spin_unlock_irqrestore(&test_lock, flags);
	return result;
}
static const struct kernel_param_ops test_ops = { .set = test_lease };
module_param_cb(qemu_sequence, &test_ops, NULL, 0200);

static bool trial_command(struct ufs_hba *hba, struct scsi_cmnd *cmd)
{
	struct gendisk *disk = scsi_cmd_to_rq(cmd)->q->disk;
	unsigned long flags;
	struct request *rq = scsi_cmd_to_rq(cmd);
	bool ok = false;

	if (!dev_is_pci(hba->dev) || to_pci_dev(hba->dev)->vendor != PCI_VENDOR_ID_REDHAT ||
	    to_pci_dev(hba->dev)->device != 0x13 || !disk ||
	    hba->ufshcd_state != UFSHCD_STATE_OPERATIONAL)
		return false;
	spin_lock_irqsave(&test_lock, flags);
	if (test_seq && test_seq == READ_ONCE(disk->diskseq) &&
	    !READ_ONCE(test_revoked) && ktime_get_boottime_seconds() < test_end) {
		if (!closed && !hba->shutting_down && !hba->pm_op_in_progress) {
			ok = bound_io(cmd, disk);
			if (ok && req_op(rq) == REQ_OP_WRITE)
				wrote = true;
			if (ok && req_op(rq) == REQ_OP_FLUSH)
				pr_info_once("P10 block flush admitted\n");
		} else if (closed && wrote && !drained && system_state == SYSTEM_POWER_OFF &&
			   cmd->device->lun == 4 && !cmd->device->channel && !cmd->device->id &&
			   req_op(rq) == REQ_OP_DRV_IN && (rq->rq_flags & RQF_PM) &&
			   cmd->cmd_len == 10 && cmd->cmnd[0] == SYNCHRONIZE_CACHE &&
			   !memchr_inv(cmd->cmnd+1, 0, 9) &&
			   cmd->sc_data_direction == DMA_NONE && !scsi_bufflen(cmd)) {
			/* sd_shutdown's single zero-payload cache drain after revoke. */
			pr_info("P10 final cache drain\n");
			drained = ok = true;
		}
	}
	spin_unlock_irqrestore(&test_lock, flags);
	return ok;
}
