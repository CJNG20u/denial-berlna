/* SPDX-License-Identifier: GPL-2.0-only */
/* Bounded multi-request userdata write policy. No activation API. */
#define INSTALL_FIRST_LBA 3903744ULL
#define INSTALL_LAST_LBA 61855739ULL
#define INSTALL_MAX_REQUEST_BYTES (4ULL << 20)
#define INSTALL_THERMAL_MS 3000ULL

struct install_window {
	const void *controller, *partition;
	uint64_t diskseq, generation;
	uint64_t start_ms, deadline_ms;
	uint64_t first_lba, last_lba;
	uint64_t accepted_bytes, requests, max_requests;
	int armed, completed;
};

static inline uint64_t install_span_bytes(const struct install_window *w)
{
	return (w->last_lba - w->first_lba) * 4096ULL;
}

/* One failed or out-of-policy request closes the whole bounded session. */
static inline int install_take(struct install_window *w,
		const void *controller, const void *partition, uint64_t seq,
		uint64_t generation, uint64_t now_ms, uint64_t thermal_ms,
		uint64_t lba, uint64_t blocks, uint64_t bytes,
		int healthy, int exact_request)
{
	int ok;
	if (!w || w->armed != 1)
		return 0;
	ok = healthy == 1 && exact_request == 1 && controller && partition &&
		controller == w->controller && partition == w->partition &&
		seq && seq == w->diskseq && generation == w->generation &&
		w->start_ms && w->deadline_ms && now_ms >= w->start_ms &&
		now_ms - w->start_ms < w->deadline_ms &&
		thermal_ms && thermal_ms <= now_ms &&
		now_ms - thermal_ms < INSTALL_THERMAL_MS &&
		w->first_lba >= INSTALL_FIRST_LBA && w->last_lba > w->first_lba &&
		w->last_lba <= INSTALL_LAST_LBA && lba >= w->first_lba &&
		lba < w->last_lba && blocks && blocks <= w->last_lba - lba &&
		bytes == blocks * 4096ULL && bytes <= INSTALL_MAX_REQUEST_BYTES &&
		w->requests < w->max_requests &&
		bytes <= install_span_bytes(w) - w->accepted_bytes;
	if (!ok) {
		w->armed = 0;
		return 0;
	}
	w->accepted_bytes += bytes;
	w->requests++;
	if (w->accepted_bytes == install_span_bytes(w)) {
		w->armed = 0;
		w->completed = 1;
	}
	return 1;
}

#ifdef __KERNEL__
/* Must run under the caller's lock so reset/error revocation is serialized. */
static inline bool install_request(struct install_window *w,
		struct ufs_hba *hba, struct scsi_cmnd *cmd, uint64_t generation,
		uint64_t thermal_ms)
{
	struct request *rq = scsi_cmd_to_rq(cmd);
	struct gendisk *disk = rq->q->disk;
	struct bio *bio = rq->bio;
	struct block_device *part = bio ? bio->bi_bdev : NULL;
	u64 bytes = scsi_bufflen(cmd);
	u64 blocks = bytes / 4096;
	bool healthy = cmd->device->host == hba->host &&
		hba->ufshcd_state == UFSHCD_STATE_OPERATIONAL && !hba->eh_flags &&
		!hba->pm_op_in_progress && !hba->shutting_down;
	bool exact = healthy && part && disk && req_op(rq) == REQ_OP_WRITE &&
		(rq->cmd_flags & REQ_FUA) && bytes && bytes % 4096 == 0 &&
		bytes <= INSTALL_MAX_REQUEST_BYTES &&
		(cmd->cmd_len == 10 || cmd->cmd_len == 16) &&
		cmd->cmnd[1] == 8 && !(blk_rq_pos(rq) & 7) && bound_io(cmd, disk);

	return install_take(w, hba, part,
		disk ? READ_ONCE(disk->diskseq) : 0, generation,
		ktime_get_boottime_ns() / 1000000, thermal_ms,
		blk_rq_pos(rq) / 8, blocks, bytes, healthy, exact);
}
#endif
