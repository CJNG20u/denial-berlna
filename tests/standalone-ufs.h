/* QEMU-only exercise of the transport filter. No platform controller can opt in.
 * A bounded test lease replaces an actual authenticated media binding here. */
#include <linux/pci.h>
#include "write-window.h"
static bool test_revoked;
static bool trial_command(struct ufs_hba *hba, struct scsi_cmnd *cmd)
{
	struct scsi_device *s = cmd->device;
	struct request *rq = scsi_cmd_to_rq(cmd);
	struct gendisk *disk = rq->q->disk;
	struct media_binding m;
	const u8 *c = cmd->cmnd;
	if (!dev_is_pci(hba->dev) || to_pci_dev(hba->dev)->vendor != PCI_VENDOR_ID_REDHAT ||
	    to_pci_dev(hba->dev)->device != 0x13 || s->lun != 4 || s->channel || s->id ||
	    !disk || hba->ufshcd_state != UFSHCD_STATE_OPERATIONAL ||
	    hba->shutting_down || hba->pm_op_in_progress || READ_ONCE(test_revoked) ||
	    ktime_get_boottime_seconds() >= 80 || scsi_prot_sg_count(cmd))
		return false;
	m = (struct media_binding){get_capacity(disk) * 512ULL, s->sector_size, 4, 1};
	if (m.capacity_bytes != 253361127424ULL || m.block_size != 4096)
		return false;
	if (c[0] == SYNCHRONIZE_CACHE)
		return cmd->cmd_len == 10 && !memchr_inv(c+1, 0, 9) &&
		       !scsi_bufflen(cmd) && cmd->sc_data_direction == DMA_NONE;
	return userdata_transfer(&m, c, cmd->cmd_len, cmd->sc_data_direction == DMA_TO_DEVICE,
				 scsi_bufflen(cmd));
}
