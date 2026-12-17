/* SPDX-License-Identifier: GPL-2.0-only */
/* Admission predicate only. No grant creator, driver hook, or submission.
 * Caller must serialize invalidation with dispatch, pin both objects and
 * supply trusted boottime, fault generation and thermal evidence. */
struct qualification_window {
	const void *controller, *partition;
	uint64_t diskseq, generation, start_ms, lba;
	int armed;
};

static inline int qualification_take(struct qualification_window *w,
		const void *controller, const void *partition, uint64_t seq,
		uint64_t generation, uint64_t now_ms, uint64_t thermal_ms,
		uint64_t lba, int healthy, int exact_request)
{
	if (!w || w->armed != 1)
		return 0;
	/* Even a rejected candidate consumes the only permitted attempt. */
	w->armed = 0;
	return healthy == 1 && exact_request == 1 && controller && partition &&
		controller == w->controller && partition == w->partition &&
		seq && seq == w->diskseq && generation == w->generation &&
		w->start_ms && now_ms >= w->start_ms && now_ms - w->start_ms < 3000 &&
		thermal_ms && thermal_ms <= now_ms && now_ms - thermal_ms < 3000 &&
		lba == w->lba && lba >= 3903744 && lba <= 61855738;
}

#ifdef __KERNEL__
/* Must be called only for candidate mutations. A block-layer retry must
 * pass the same consumed gate. This does not authenticate payload bytes. */
static inline bool qualification_request(struct qualification_window *w,
		struct ufs_hba *hba, struct scsi_cmnd *cmd, uint64_t generation,
		uint64_t thermal_ms)
{
	struct request *rq = scsi_cmd_to_rq(cmd);
	struct gendisk *disk = rq->q->disk;
	struct bio *bio = rq->bio;
	struct block_device *part = bio ? bio->bi_bdev : NULL;
	bool healthy = cmd->device->host == hba->host &&
		hba->ufshcd_state == UFSHCD_STATE_OPERATIONAL && !hba->eh_flags &&
		!hba->pm_op_in_progress && !hba->shutting_down;
	bool exact = healthy && part && disk && !bio->bi_next &&
		req_op(rq) == REQ_OP_WRITE && (rq->cmd_flags & REQ_FUA) &&
		(cmd->cmd_len == 10 || cmd->cmd_len == 16) && cmd->cmnd[1] == 8 &&
		scsi_bufflen(cmd) == 4096 && bio->bi_iter.bi_size == 4096 &&
		!(blk_rq_pos(rq) & 7) && bound_io(cmd, disk);
	return qualification_take(w, hba, part, disk ? READ_ONCE(disk->diskseq) : 0,
		generation, ktime_get_boottime_ns() / 1000000, thermal_ms,
		blk_rq_pos(rq) / 8, healthy, exact);
}
#endif
