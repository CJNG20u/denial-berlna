/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Physical SM7325 UFS bounded multi-request confinement and approval-gated
 * installer control device. The misc device is registered only when the
 * kernel command line carries the exact compiled-in approval gate token.
 * Even then, arming requires the same token, an exclusive verified userdata
 * handle, fresh kernel-validated thermal heartbeat, and explicit ioctl.
 */
#include <linux/atomic.h>
#include <linux/blkdev.h>
#include <linux/device.h>
#include <linux/fcntl.h>
#include <linux/fs.h>
#include <linux/file.h>
#include <linux/init.h>
#include <linux/ioctl.h>
#include <linux/miscdevice.h>
#include <linux/mutex.h>
#include <linux/platform_device.h>
#include <linux/spinlock.h>
#include <linux/types.h>
#include <linux/uaccess.h>
#include <linux/workqueue.h>

#include "ufs-bound.h"
#include "install-window.h"
#include "physical-abi.h"
#include "physical-gate.h"

struct install_window berlna_physical_window = {
	.first_lba = BERLNA_PHYSICAL_FIRST_LBA,
	.last_lba = BERLNA_PHYSICAL_LAST_LBA,
	.max_requests = BERLNA_PHYSICAL_LAST_LBA - BERLNA_PHYSICAL_FIRST_LBA,
	.armed = 0,
};

static DEFINE_SPINLOCK(berlna_physical_lock);
static DEFINE_MUTEX(berlna_physical_mutex);
static void berlna_physical_revoke(void);
void berlna_physical_fault(void);
struct file *berlna_physical_target;
static struct file *berlna_physical_owner;
static bool berlna_physical_gate_ok;
static bool berlna_physical_faulted;
static bool berlna_physical_boot_done, berlna_physical_used;
static u64 berlna_physical_generation = 1;
static u64 berlna_physical_thermal_ms;
static u64 berlna_physical_epoch = 1;
static bool berlna_physical_accepted;
static int32_t gpuss0_history[4], gpuss1_history[4];
static unsigned int thermal_history_count;

static void thermal_expiry_work(struct work_struct *work);
static DECLARE_DELAYED_WORK(berlna_physical_thermal_work, thermal_expiry_work);

static void thermal_expiry_work(struct work_struct *work)
{
	unsigned long flags;
	u64 now = ktime_get_boottime_ns() / 1000000;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	if ((READ_ONCE(berlna_physical_window.armed) || berlna_physical_accepted) &&
	    (!READ_ONCE(berlna_physical_thermal_ms) ||
	     now - READ_ONCE(berlna_physical_thermal_ms) >=
	     BERLNA_PHYSICAL_THERMAL_MS)) {
		WRITE_ONCE(berlna_physical_window.armed, 0);
		berlna_physical_window.completed = 0;
		berlna_physical_accepted = false;
		WRITE_ONCE(berlna_physical_faulted, true);
		WRITE_ONCE(berlna_physical_thermal_ms, 0);
		pr_info("P10 INSTALL thermal timeout\n");
	}
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
}

static int __init berlna_physical_gate_setup(char *value)
{
	if (!strcmp(value, BERLNA_PHYSICAL_GATE_TOKEN))
		berlna_physical_gate_ok = true;
	return 1;
}
__setup("berlna.physical_gate=", berlna_physical_gate_setup);

static bool berlna_physical_controller(const struct ufs_hba *hba)
{
	struct device *dev = hba ? hba->dev : NULL;

	return dev && dev_is_platform(dev) && dev->of_node;
}

static bool gate_token_ok(const char token[BERLNA_PHYSICAL_GATE_LEN])
{
	return !memcmp(token, BERLNA_PHYSICAL_GATE_TOKEN,
		       BERLNA_PHYSICAL_GATE_LEN);
}

/* Clean revocation: clears the session without latching a boot fault. */
void berlna_physical_revoke(void)
{
	unsigned long flags;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	WRITE_ONCE(berlna_physical_window.armed, 0);
	berlna_physical_window.completed = 0;
	berlna_physical_accepted = false;
	berlna_physical_epoch++;
	spin_unlock_irqrestore(&berlna_physical_lock, flags);
}

/* Reset/error/failed-request path: close and forbid rearm until reboot. */
void berlna_physical_fault(void)
{
	unsigned long flags;
	bool active;

	spin_lock_irqsave(&berlna_physical_lock, flags);
	berlna_physical_epoch++;
	active = READ_ONCE(berlna_physical_window.armed) || berlna_physical_accepted;
	if (active) {
		WRITE_ONCE(berlna_physical_window.armed, 0);
		berlna_physical_window.completed = 0;
		berlna_physical_accepted = false;
		WRITE_ONCE(berlna_physical_faulted, true);
		WRITE_ONCE(berlna_physical_thermal_ms, 0);
	}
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
		WRITE_ONCE(berlna_physical_faulted, true);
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
			WRITE_ONCE(berlna_physical_boot_done, true);
			pr_info("P10 INSTALL admission-complete bytes=%llu requests=%llu\n",
				berlna_physical_window.accepted_bytes,
				berlna_physical_window.requests);
		} else if (before / (256ULL << 20) !=
			   READ_ONCE(berlna_physical_window.accepted_bytes) / (256ULL << 20)) {
			pr_info("P10 INSTALL progress bytes=%llu requests=%llu\n",
				berlna_physical_window.accepted_bytes,
				berlna_physical_window.requests);
		}
	} else {
		berlna_physical_window.armed = 0;
		berlna_physical_window.completed = 0;
		berlna_physical_accepted = false;
		WRITE_ONCE(berlna_physical_faulted, true);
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
	    bound_io(cmd, disk)) {
		ok = true;
	} else if (READ_ONCE(berlna_physical_window.armed) ||
		   berlna_physical_accepted) {
		WRITE_ONCE(berlna_physical_window.armed, 0);
		berlna_physical_window.completed = 0;
		berlna_physical_accepted = false;
		WRITE_ONCE(berlna_physical_faulted, true);
	}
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
	if ((berlna_physical_accepted ||
	     READ_ONCE(berlna_physical_boot_done)) &&
	    hba == berlna_physical_window.controller &&
	    system_state == SYSTEM_POWER_OFF &&
	    cmd->device->lun == 4 && !cmd->device->channel && !cmd->device->id &&
	    req_op(rq) == REQ_OP_DRV_IN && (rq->rq_flags & RQF_PM) &&
	    ((cmd->cmd_len == 10 && cmd->cmnd[0] == SYNCHRONIZE_CACHE) ||
	     (cmd->cmd_len == 16 && cmd->cmnd[0] == SYNCHRONIZE_CACHE_16)) &&
	    !memchr_inv(cmd->cmnd + 1, 0, cmd->cmd_len - 1) &&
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
	case REQ_OP_READ:
		/* Fall through to the discovery CDB allowlist for readback. */
		return false;
	case REQ_OP_WRITE:
		cmd->allowed = 0;
		if (cmd->retries) {
			berlna_physical_fault();
			return false;
		}
		return berlna_physical_write(hba, cmd);
	case REQ_OP_FLUSH:
		return berlna_physical_flush(hba, cmd, disk);
	case REQ_OP_DRV_IN:
		return berlna_physical_shutdown_flush(hba, cmd);
	default:
		if (READ_ONCE(berlna_physical_window.armed) ||
		    berlna_physical_accepted)
			berlna_physical_fault();
		return false;
	}
}

static int thermal_sample_ok(const struct berlna_physical_thermal *t)
{
	int32_t board[] = { t->xo, t->quiet, t->sdm_skin, t->chg_skin };

	for (unsigned i = 0; i < 4; i++)
		if (board[i] < BERLNA_PHYSICAL_BOARD_MIN ||
		    board[i] > BERLNA_PHYSICAL_BOARD_MAX)
			return 0;
	if (t->pm7325 != 37000 || t->batt < 10000 || t->batt >= 40000 ||
	    t->gpuss0 < 10000 || t->gpuss0 >= 55000 ||
	    t->gpuss1 < 10000 || t->gpuss1 >= 55000)
		return 0;
	for (unsigned i = 1; i < 4; i++) {
		gpuss0_history[i - 1] = gpuss0_history[i];
		gpuss1_history[i - 1] = gpuss1_history[i];
	}
	gpuss0_history[3] = t->gpuss0;
	gpuss1_history[3] = t->gpuss1;
	if (++thermal_history_count >= 4 &&
	    ((gpuss0_history[0] < gpuss0_history[1] &&
	      gpuss0_history[1] < gpuss0_history[2] &&
	      gpuss0_history[2] < gpuss0_history[3]) ||
	     (gpuss1_history[0] < gpuss1_history[1] &&
	      gpuss1_history[1] < gpuss1_history[2] &&
	      gpuss1_history[2] < gpuss1_history[3])))
		return 0;
	return 1;
}

struct berlna_scsi_disk {
	struct scsi_device *device;
};

static long berlna_physical_ioctl(struct file *file, unsigned int cmd,
				  unsigned long arg)
{
	struct berlna_physical_arm arm;
	struct berlna_physical_thermal thermal;
	struct berlna_physical_epoch proof;
	unsigned long flags;
	struct fd target = {0};
	struct block_device *bdev;
	struct gendisk *disk;
	struct scsi_device *sdev;
	struct ufs_hba *hba;
	guid_t guid;
	struct partition_meta_info *meta;
	struct file *held = NULL;
	int result = -EINVAL;
	u64 now = ktime_get_boottime_ns() / 1000000;

	if (!READ_ONCE(berlna_physical_gate_ok))
		return -ENODEV;
	switch (cmd) {
	case BERLNA_PHYSICAL_IOC_ARM:
		if (copy_from_user(&arm, (void __user *)arg, sizeof(arm)) ||
		    arm.version != BERLNA_PHYSICAL_ABI_VERSION ||
		    !gate_token_ok(arm.gate_token)) {
			berlna_physical_fault();
			return -EINVAL;
		}
		mutex_lock(&berlna_physical_mutex);
		spin_lock_irqsave(&berlna_physical_lock, flags);
		if (berlna_physical_target || berlna_physical_owner ||
		    READ_ONCE(berlna_physical_window.armed) ||
		    READ_ONCE(berlna_physical_faulted) ||
		    READ_ONCE(berlna_physical_boot_done) ||
		    arm.reset_epoch != READ_ONCE(berlna_physical_epoch)) {
			spin_unlock_irqrestore(&berlna_physical_lock, flags);
			mutex_unlock(&berlna_physical_mutex);
			return -EPERM;
		}
		spin_unlock_irqrestore(&berlna_physical_lock, flags);
		target = fdget(arm.target_fd);
		if (!fd_file(target)) {
			mutex_unlock(&berlna_physical_mutex);
			return -EBADF;
		}
		if (!S_ISBLK(file_inode(fd_file(target))->i_mode) ||
		    !(fd_file(target)->f_mode & FMODE_WRITE) ||
		    !fd_file(target)->private_data) {
			fdput(target);
			mutex_unlock(&berlna_physical_mutex);
			return -EBADF;
		}
		bdev = file_bdev(fd_file(target));
		meta = bdev ? bdev->bd_meta_info : NULL;
		if (!bdev || !bdev_fua(bdev) || bdev_partno(bdev) != 27 ||
		    bdev->bd_start_sect != 31229952 ||
		    bdev_nr_sectors(bdev) != 463615960 || bdev_read_only(bdev) ||
		    !meta || strcmp(meta->volname, "userdata") ||
		    guid_parse(meta->uuid, &guid) ||
		    memcmp(&guid, expected_uuid, sizeof(guid)) ||
		    !bdev->bd_disk || !bdev->bd_disk->private_data ||
		    READ_ONCE(bdev->bd_disk->diskseq) != arm.diskseq) {
			fdput(target);
			mutex_unlock(&berlna_physical_mutex);
			return -EINVAL;
		}
		disk = bdev->bd_disk;
		sdev = ((struct berlna_scsi_disk *)disk->private_data)->device;
		if (!sdev || !sdev->host) {
			fdput(target);
			mutex_unlock(&berlna_physical_mutex);
			return -ENODEV;
		}
		hba = shost_priv(sdev->host);
		if (!berlna_physical_controller(hba) ||
		    arm.first_lba != BERLNA_PHYSICAL_FIRST_LBA ||
		    arm.last_lba <= arm.first_lba ||
		    arm.last_lba != BERLNA_PHYSICAL_LAST_LBA ||
		    !arm.max_requests ||
		    arm.max_requests > arm.last_lba - arm.first_lba ||
		    !arm.deadline_ms ||
		    arm.deadline_ms > BERLNA_PHYSICAL_MAX_SESSION_MS) {
			fdput(target);
			mutex_unlock(&berlna_physical_mutex);
			return -EINVAL;
		}
		held = get_file(fd_file(target));
		fdput(target);
		spin_lock_irqsave(&berlna_physical_lock, flags);
		now = ktime_get_boottime_ns() / 1000000;
		if (berlna_physical_used || berlna_physical_faulted ||
		    arm.reset_epoch != berlna_physical_epoch ||
		    arm.diskseq != READ_ONCE(disk->diskseq) ||
		    !READ_ONCE(berlna_physical_thermal_ms) ||
		    now - READ_ONCE(berlna_physical_thermal_ms) >=
		    BERLNA_PHYSICAL_THERMAL_MS) {
			spin_unlock_irqrestore(&berlna_physical_lock, flags);
			fput(held);
			mutex_unlock(&berlna_physical_mutex);
			return -EAGAIN;
		}
		berlna_physical_used = true;
		berlna_physical_owner = file;
		berlna_physical_target = held;
		berlna_physical_window.controller = hba;
		berlna_physical_window.partition = bdev;
		berlna_physical_window.diskseq = arm.diskseq;
		berlna_physical_generation++;
		berlna_physical_window.generation = berlna_physical_generation;
		berlna_physical_window.start_ms = now;
		berlna_physical_window.deadline_ms = arm.deadline_ms;
		berlna_physical_window.first_lba = arm.first_lba;
		berlna_physical_window.last_lba = arm.last_lba;
		berlna_physical_window.max_requests = arm.max_requests;
		berlna_physical_window.accepted_bytes = 0;
		berlna_physical_window.requests = 0;
		berlna_physical_window.completed = 0;
		berlna_physical_window.armed = 1;
		berlna_physical_accepted = false;
		spin_unlock_irqrestore(&berlna_physical_lock, flags);
		mutex_unlock(&berlna_physical_mutex);
		mod_delayed_work(system_wq, &berlna_physical_thermal_work,
				 msecs_to_jiffies(BERLNA_PHYSICAL_THERMAL_MS));
		return 0;
	case BERLNA_PHYSICAL_IOC_EPOCH:
		if (copy_from_user(&proof, (void __user *)arg, sizeof(proof)) ||
		    proof.version != BERLNA_PHYSICAL_ABI_VERSION || proof.reserved ||
		    !gate_token_ok(proof.gate_token))
			return -EINVAL;
		spin_lock_irqsave(&berlna_physical_lock, flags);
		proof.epoch = READ_ONCE(berlna_physical_epoch);
		spin_unlock_irqrestore(&berlna_physical_lock, flags);
		if (copy_to_user((void __user *)arg, &proof, sizeof(proof)))
			return -EFAULT;
		return 0;
	case BERLNA_PHYSICAL_IOC_FINISH:
		if (copy_from_user(&proof, (void __user *)arg, sizeof(proof)) ||
		    proof.version != BERLNA_PHYSICAL_ABI_VERSION || proof.reserved ||
		    !gate_token_ok(proof.gate_token))
			return -EINVAL;
		mutex_lock(&berlna_physical_mutex);
		spin_lock_irqsave(&berlna_physical_lock, flags);
		now = ktime_get_boottime_ns() / 1000000;
		result = -EPERM;
		if (berlna_physical_owner == file && berlna_physical_target &&
		    proof.epoch == berlna_physical_epoch && !berlna_physical_faulted &&
		    berlna_physical_accepted && berlna_physical_boot_done &&
		    !berlna_physical_window.armed && berlna_physical_window.completed &&
		    berlna_physical_window.accepted_bytes == install_span_bytes(&berlna_physical_window) &&
		    berlna_physical_thermal_ms && now - berlna_physical_thermal_ms < BERLNA_PHYSICAL_THERMAL_MS &&
		    READ_ONCE(file_bdev(berlna_physical_target)->bd_disk->diskseq) ==
			berlna_physical_window.diskseq) {
			berlna_physical_window.completed = 0;
			berlna_physical_accepted = false;
			result = 0;
		}
		spin_unlock_irqrestore(&berlna_physical_lock, flags);
		mutex_unlock(&berlna_physical_mutex);
		return result;
	case BERLNA_PHYSICAL_IOC_DISARM:
		mutex_lock(&berlna_physical_mutex);
		if (berlna_physical_owner != file) {
			mutex_unlock(&berlna_physical_mutex);
			return -EPERM;
		}
		berlna_physical_revoke();
		held = berlna_physical_target;
		berlna_physical_target = NULL;
		berlna_physical_owner = NULL;
		mutex_unlock(&berlna_physical_mutex);
		if (held)
			fput(held);
		return 0;
	case BERLNA_PHYSICAL_IOC_THERMAL:
		if (copy_from_user(&thermal, (void __user *)arg, sizeof(thermal)) ||
		    thermal.version != BERLNA_PHYSICAL_ABI_VERSION ||
		    thermal.reserved || !gate_token_ok(thermal.gate_token)) {
			berlna_physical_fault();
			return -EINVAL;
		}
		spin_lock_irqsave(&berlna_physical_lock, flags);
		if ((READ_ONCE(berlna_physical_window.armed) ||
		     berlna_physical_accepted) &&
		    (!READ_ONCE(berlna_physical_thermal_ms) ||
		     now - READ_ONCE(berlna_physical_thermal_ms) >=
		     BERLNA_PHYSICAL_THERMAL_MS)) {
			WRITE_ONCE(berlna_physical_thermal_ms, 0);
			WRITE_ONCE(berlna_physical_window.armed, 0);
			berlna_physical_window.completed = 0;
			berlna_physical_accepted = false;
			WRITE_ONCE(berlna_physical_faulted, true);
			result = -ERANGE;
		} else if (!thermal_sample_ok(&thermal)) {
			WRITE_ONCE(berlna_physical_thermal_ms, 0);
			WRITE_ONCE(berlna_physical_window.armed, 0);
			berlna_physical_window.completed = 0;
			berlna_physical_accepted = false;
			WRITE_ONCE(berlna_physical_faulted, true);
			result = -ERANGE;
		} else {
			WRITE_ONCE(berlna_physical_thermal_ms, now);
			result = 0;
		}
		spin_unlock_irqrestore(&berlna_physical_lock, flags);
		if (result == 0)
			mod_delayed_work(system_wq, &berlna_physical_thermal_work,
					 msecs_to_jiffies(BERLNA_PHYSICAL_THERMAL_MS));
		return result;
	default:
		return -ENOTTY;
	}
}

static int berlna_physical_open(struct inode *inode, struct file *file)
{
	if (!READ_ONCE(berlna_physical_gate_ok))
		return -ENODEV;
	return 0;
}

static int berlna_physical_release(struct inode *inode, struct file *file)
{
	struct file *held = NULL;

	mutex_lock(&berlna_physical_mutex);
	if (berlna_physical_owner == file) {
		berlna_physical_revoke();
		held = berlna_physical_target;
		berlna_physical_target = NULL;
		berlna_physical_owner = NULL;
	}
	mutex_unlock(&berlna_physical_mutex);
	if (held)
		fput(held);
	return 0;
}

static const struct file_operations berlna_physical_fops = {
	.owner = THIS_MODULE,
	.unlocked_ioctl = berlna_physical_ioctl,
	.open = berlna_physical_open,
	.release = berlna_physical_release,
	.llseek = noop_llseek,
};

static struct miscdevice berlna_physical_device = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "berlna_physical",
	.fops = &berlna_physical_fops,
	.mode = 0600,
};

static int __init berlna_physical_init(void)
{
	if (!READ_ONCE(berlna_physical_gate_ok))
		return 0;
	return misc_register(&berlna_physical_device);
}
late_initcall(berlna_physical_init);
