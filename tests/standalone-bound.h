/* Fixture only. Even a forged lease cannot select the phone controller. */
#include <linux/pci.h>
#include <linux/blkdev.h>
#include "ufs-bound.h"
#include "qualification-window.h"
#include "window-payload.h"

static DEFINE_SPINLOCK(test_lock);
static u64 test_seq, test_end;
static bool test_revoked, closed, drained, wrote;
static struct qualification_window test_window;
static struct file *test_partition_file;
static u64 test_thermal_ms;
static bool test_window_used, test_accepted;

/* Revocation shares test_lock with trial_command dispatch. */
static void test_revoke(void)
{
	unsigned long flags;
	spin_lock_irqsave(&test_lock, flags);
	WRITE_ONCE(test_revoked, true);
	test_window.armed = 0;
	spin_unlock_irqrestore(&test_lock, flags);
}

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

static int test_thermal(const char *value, const struct kernel_param *kp)
{
	u64 ms;
	unsigned long flags;

	if (kstrtou64(value, 10, &ms) || !ms)
		return -EINVAL;
	spin_lock_irqsave(&test_lock, flags);
	test_thermal_ms = ms;
	spin_unlock_irqrestore(&test_lock, flags);
	return 0;
}
static const struct kernel_param_ops thermal_ops = { .set = test_thermal };
module_param_cb(qemu_thermal, &thermal_ops, NULL, 0200);

struct fixture_scsi_disk {
	struct scsi_device *device;
};

static int test_window_arm(const char *value, const struct kernel_param *kp)
{
	u64 seq, generation, lba;
	char path[96];
	struct file *file;
	struct block_device *bdev;
	struct gendisk *disk;
	struct scsi_device *sdev;
	struct ufs_hba *hba;
	unsigned long flags;
	int result = -EINVAL;

	if (!strcmp(value, "0")) {
		spin_lock_irqsave(&test_lock, flags);
		closed = true;
		test_window.armed = 0;
		spin_unlock_irqrestore(&test_lock, flags);
		return 0;
	}
	if (sscanf(value, "%llu %llu %llu %95s", &seq, &generation, &lba, path) != 4)
		return -EINVAL;
	file = bdev_file_open_by_path(path, BLK_OPEN_READ, NULL, NULL);
	if (IS_ERR(file))
		return PTR_ERR(file);
	bdev = file_bdev(file);
	disk = bdev->bd_disk;
	if (!disk || !disk->private_data) {
		fput(file);
		return -ENODEV;
	}
	sdev = ((struct fixture_scsi_disk *)disk->private_data)->device;
	if (!sdev || !sdev->host) {
		fput(file);
		return -ENODEV;
	}
	hba = shost_priv(sdev->host);
	spin_lock_irqsave(&test_lock, flags);
	if (!closed && !test_window_used && !READ_ONCE(test_revoked) &&
	    !test_seq && READ_ONCE(disk->diskseq) == seq && bdev_partno(bdev) == 27 &&
	    bdev->bd_start_sect == 31229952 && bdev_nr_sectors(bdev) == 463615960) {
		test_partition_file = file;
		test_window.controller = hba;
		test_window.partition = bdev;
		test_window.diskseq = seq;
		test_window.generation = generation;
		test_window.start_ms = ktime_get_boottime_ns() / 1000000;
		test_window.lba = lba;
		memcpy(test_window.payload, expected_payload,
		       sizeof(test_window.payload));
		test_window.armed = 1;
		test_window_used = true;
		result = 0;
	}
	spin_unlock_irqrestore(&test_lock, flags);
	if (result)
		fput(file);
	return result;
}
static const struct kernel_param_ops window_ops = { .set = test_window_arm };
module_param_cb(qemu_window, &window_ops, NULL, 0200);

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
	if (test_window_used) {
		if (!closed && !READ_ONCE(test_revoked) && test_window.armed &&
		    req_op(rq) == REQ_OP_WRITE) {
			ok = qualification_request(&test_window, hba, cmd,
						   1, test_thermal_ms);
			if (ok) {
				test_accepted = true;
				wrote = true;
				pr_info("P10 window write admitted\n");
			} else {
				pr_info("P10 window write denied\n");
			}
		} else if (!closed && !READ_ONCE(test_revoked) && test_accepted &&
			   req_op(rq) == REQ_OP_FLUSH && bound_io(cmd, disk)) {
			ok = true;
			pr_info_once("P10 window flush admitted\n");
		} else if (req_op(rq) == REQ_OP_WRITE) {
			pr_info("P10 window write denied\n");
		}
	} else if (test_seq && test_seq == READ_ONCE(disk->diskseq) &&
	    !READ_ONCE(test_revoked) && ktime_get_boottime_seconds() < test_end) {
		if (!closed && !hba->shutting_down && !hba->pm_op_in_progress) {
			ok = bound_io(cmd, disk);
			if (ok && req_op(rq) == REQ_OP_WRITE)
				wrote = true;
			if (ok && req_op(rq) == REQ_OP_FLUSH)
				pr_info_once("P10 block flush admitted\n");
		}
	}
	if (!ok && closed && wrote && !drained && system_state == SYSTEM_POWER_OFF &&
		   cmd->device->lun == 4 && !cmd->device->channel && !cmd->device->id &&
		   req_op(rq) == REQ_OP_DRV_IN && (rq->rq_flags & RQF_PM) &&
		   cmd->cmd_len == 10 && cmd->cmnd[0] == SYNCHRONIZE_CACHE &&
		   !memchr_inv(cmd->cmnd+1, 0, 9) &&
		   cmd->sc_data_direction == DMA_NONE && !scsi_bufflen(cmd)) {
		/* sd_shutdown's single zero-payload cache drain after revoke. */
		pr_info("P10 final cache drain\n");
		drained = ok = true;
	}
	spin_unlock_irqrestore(&test_lock, flags);
	return ok;
}
