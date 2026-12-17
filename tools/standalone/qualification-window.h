/* SPDX-License-Identifier: GPL-2.0-only */
/* Admission predicate only. No grant creator, driver hook, or submission.
 * Caller must serialize invalidation with dispatch, pin both objects and
 * supply trusted boottime, fault generation and thermal evidence. */
struct qualification_window {
	const void *controller, *partition;
	uint64_t diskseq, generation, start_ms, lba;
	int armed;
	uint8_t payload[32];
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
#include <crypto/sha2.h>
#include <crypto/utils.h>
#include <linux/bio.h>
#include <linux/highmem.h>

/* Authenticate the exact logical payload bytes attached to one request. */
static inline bool qualification_payload(struct request *rq, uint8_t digest[32])
{
	struct sha256_ctx ctx;
	struct bio_vec bv;
	struct bvec_iter iter;
	unsigned int total = 0;

	if (!rq->bio || rq->bio->bi_iter.bi_size != 4096 || rq->bio->bi_next)
		return false;
	sha256_init(&ctx);
	bio_for_each_segment(bv, rq->bio, iter) {
		void *page;
		if (!bv.bv_len || bv.bv_len > 4096 - total)
			return false;
		page = kmap_local_page(bv.bv_page);
		sha256_update(&ctx, page + bv.bv_offset, bv.bv_len);
		kunmap_local(page);
		total += bv.bv_len;
	}
	if (total != 4096)
		return false;
	sha256_final(&ctx, digest);
	return true;
}

/* Must be called only for candidate mutations. A block-layer retry must
 * pass the same consumed gate. Caller's lock must cover revocation. */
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
	uint8_t digest[32];

	if (exact) {
		exact = qualification_payload(rq, digest) &&
			!crypto_memneq(w ? w->payload : NULL, digest,
				       sizeof(digest));
	}
	return qualification_take(w, hba, part, disk ? READ_ONCE(disk->diskseq) : 0,
		generation, ktime_get_boottime_ns() / 1000000, thermal_ms,
		blk_rq_pos(rq) / 8, healthy, exact);
}
#endif
