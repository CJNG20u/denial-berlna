/* SPDX-License-Identifier: GPL-2.0-only */
/* Kernel-side checks shared with the virtual transport. No activation API. */
#include <linux/uuid.h>
#include "write-window.h"
#include "target.h"

static bool bound_io(struct scsi_cmnd *cmd, struct gendisk *disk)
{
	struct request *rq = scsi_cmd_to_rq(cmd);
	const struct media_binding media = {
		get_capacity(disk) * 512ULL, cmd->device->sector_size, 4, 1
	};
	const u8 *c = cmd->cmnd;
	struct bio *bio;
	u64 cursor, remaining;
	guid_t guid;

	if (cmd->device->lun != 4 || cmd->device->channel || cmd->device->id ||
	    media.block_size != 4096 || media.capacity_bytes != 253361127424ULL ||
	    scsi_prot_sg_count(cmd) || blk_rq_is_passthrough(rq))
		return false;
	/* A block-layer flush has no data bio. Scope to the already bound LU. */
	if (req_op(rq) == REQ_OP_FLUSH)
		return ((cmd->cmd_len == 10 && c[0] == SYNCHRONIZE_CACHE) ||
			(cmd->cmd_len == 16 && c[0] == SYNCHRONIZE_CACHE_16)) &&
			!memchr_inv(c+1, 0, cmd->cmd_len-1) && !scsi_bufflen(cmd) &&
			cmd->sc_data_direction == DMA_NONE;
	if (req_op(rq) != REQ_OP_WRITE || !rq->bio ||
	    !userdata_transfer(&media, c, cmd->cmd_len,
			       cmd->sc_data_direction == DMA_TO_DEVICE, scsi_bufflen(cmd)))
		return false;
	cursor = big_endian_field(c+2, cmd->cmd_len == 10 ? 4 : 8) * 8;
	remaining = scsi_bufflen(cmd) / 512;
	if (blk_rq_pos(rq) != cursor || blk_rq_sectors(rq) != remaining)
		return false;
	/* Reject raw disk aliases, mixed merges, stale GUIDs and remap errors. */
	__rq_for_each_bio(bio, rq) {
		struct block_device *b = bio->bi_bdev;
		struct partition_meta_info *meta = b->bd_meta_info;
		if (b != rq->bio->bi_bdev || b->bd_disk != disk || bdev_partno(b) != 27 ||
		    b->bd_start_sect != 31229952 || bdev_nr_sectors(b) != 463615960 ||
		    !meta || strcmp(meta->volname, "userdata") ||
		    guid_parse(meta->uuid, &guid) || memcmp(&guid, expected_uuid, sizeof(guid)) ||
		    bio_op(bio) != REQ_OP_WRITE || bio->bi_iter.bi_sector != cursor ||
		    !bio_sectors(bio) || bio_sectors(bio) > remaining)
			return false;
		cursor += bio_sectors(bio);
		remaining -= bio_sectors(bio);
	}
	return !remaining;
}
