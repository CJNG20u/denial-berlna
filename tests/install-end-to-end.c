/* Host integration test: actual installer core + actual bounded write policy.
 * No device access and no virtual UFS transport. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../tools/standalone/install-core.h"
#include "../tools/standalone/install-window.h"
#include "../tools/standalone/sha256.h"

#define CHUNK 8192
#define SIZE 24576
#define FRAMES ((SIZE + CHUNK - 1) / CHUNK)
#define FIRST INSTALL_FIRST_LBA

static uint8_t image[SIZE], media[4096 + SIZE + 4096];
#define target (media + 4096)
#define protected_bytes (media)
static uint8_t table[FRAMES * INSTALL_HEADER_SIZE];
static uint8_t stream[FRAMES * (INSTALL_HEADER_SIZE + CHUNK)];
static size_t stream_len, stream_pos, fail_after = (size_t)-1;
static struct install_window policy;
static int healthy_controller, healthy_partition, fail_flush;
static int saw_write, saw_readback;
static unsigned progress_writes, progress_readbacks;

static void put32(uint8_t *p, uint32_t v)
{
	for (int i = 3; i >= 0; i--, v >>= 8) p[i] = v;
}
static void put64(uint8_t *p, uint64_t v)
{
	for (int i = 7; i >= 0; i--, v >>= 8) p[i] = v;
}
static void hex(const uint8_t d[32], char out[65])
{
	for (int i = 0; i < 32; i++)
		sprintf(out + 2*i, "%02x", d[i]);
}

static int sread(void *ctx, void *buf, size_t len)
{
	(void)ctx;
	if (fail_after != (size_t)-1 && stream_pos + len > fail_after)
		return -1;
	if (stream_pos + len > stream_len)
		return -1;
	memcpy(buf, stream + stream_pos, len);
	stream_pos += len;
	return 0;
}

static int policy_take(uint64_t lba, uint64_t blocks)
{
	return install_take(&policy, &healthy_controller, &healthy_partition, 7,
			    policy.generation, 2000, 1900, lba, blocks,
			    blocks * 4096, 1, 1);
}

static int twrite(void *ctx, uint64_t offset, const void *buf, size_t len)
{
	(void)ctx;
	if (offset % 4096 || len % 4096 || offset + len > SIZE)
		return -1;
	for (size_t off = 0; off < len; off += 4096)
		if (!policy_take(FIRST + (offset + off) / 4096, 1))
			return -1;
	memcpy(target + offset, buf, len);
	saw_write = 1;
	return 0;
}
static int tread(void *ctx, uint64_t offset, void *buf, size_t len)
{
	(void)ctx;
	if (offset + len > SIZE)
		return -1;
	memcpy(buf, target + offset, len);
	saw_readback = 1;
	return 0;
}
static int tflush(void *ctx)
{
	(void)ctx;
	return fail_flush ? -1 : 0;
}
static void progress(void *ctx, int phase, uint64_t bytes, uint64_t frames)
{
	(void)ctx; (void)bytes; (void)frames;
	if (phase == INSTALL_PHASE_WRITE) progress_writes++;
	else progress_readbacks++;
}

static void build(void)
{
	memset(image, 0, sizeof(image));
	for (size_t i = 0; i < 3000; i++) image[i] = (uint8_t)(i * 7 + 3);
	for (size_t i = CHUNK; i < CHUNK + 1700; i++) image[i] = (uint8_t)(i ^ 0x5a);
	for (size_t i = 0; i < 4096; i++) {
		media[i] = (uint8_t)(i * 13 + 0xa5);
		media[4096 + SIZE + i] = (uint8_t)(i * 7 + 0x3c);
	}
	stream_len = stream_pos = 0;
	for (unsigned f = 0; f < FRAMES; f++) {
		size_t off = f * CHUNK, len = SIZE - off < CHUNK ? SIZE - off : CHUNK;
		uint8_t *h = table + f * INSTALL_HEADER_SIZE, digest[32];
		struct sha256_state s;
		sha256_init(&s); sha256_update(&s, image + off, len); sha256_final(&s, digest);
		int nonzero = memcmp(image + off, (uint8_t[CHUNK]){0}, len) != 0;
		put64(h, off); put32(h + 8, len); h[12] = nonzero; memcpy(h + 13, digest, 32);
		memcpy(stream + stream_len, h, INSTALL_HEADER_SIZE); stream_len += INSTALL_HEADER_SIZE;
		if (nonzero) { memcpy(stream + stream_len, image + off, len); stream_len += len; }
	}
}

static void start_generation(uint64_t generation)
{
	policy = (struct install_window){
		.controller = &healthy_controller, .partition = &healthy_partition,
		.diskseq = 7, .generation = generation, .start_ms = 1000,
		.deadline_ms = 100000, .first_lba = FIRST,
		.last_lba = FIRST + SIZE / 4096, .max_requests = SIZE / 4096,
		.armed = 1,
	};
	stream_pos = 0;
}

int main(void)
{
	build();
	char table_hex[65], wire_hex[65];
	uint8_t d[32];
	struct sha256_state s;
	sha256_init(&s); sha256_update(&s, table, sizeof(table)); sha256_final(&s, d);
	hex(d, table_hex);
	sha256_init(&s); sha256_update(&s, stream, stream_len); sha256_final(&s, d);
	hex(d, wire_hex);
	struct install_pins pins = { SIZE, CHUNK, table_hex, wire_hex };
	struct install_ops ops = { sread, twrite, tread, tflush, progress };

	/* Interrupt the authenticated stream after the first frame; the bounded
	 * policy remains active but no protected partition byte is touched. */
	start_generation(1);
	memset(target, 0xcc, SIZE);
	fail_after = INSTALL_HEADER_SIZE + CHUNK;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	assert(policy.armed && policy.accepted_bytes == CHUNK);
	assert(memcmp(target, image, CHUNK) == 0);
	assert(target[CHUNK] == 0xcc);
	for (size_t i = 0; i < 4096; i++) {
		assert(media[i] == (uint8_t)(i * 13 + 0xa5));
		assert(media[4096 + SIZE + i] == (uint8_t)(i * 7 + 0x3c));
	}

	/* Restart from zero in the next authorized generation, complete writes,
	 * flush, verify full readback and leave protected bytes unchanged. */
	fail_after = (size_t)-1;
	start_generation(2);
	saw_write = saw_readback = 0;
	progress_writes = progress_readbacks = 0;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) == 0);
	assert(policy.completed && !policy.armed);
	assert(policy.accepted_bytes == SIZE && policy.requests == SIZE / 4096);
	assert(saw_write && saw_readback && progress_writes == FRAMES &&
	       progress_readbacks == FRAMES);
	assert(memcmp(target, image, sizeof(image)) == 0);
	for (size_t i = 0; i < 4096; i++) {
		assert(media[i] == (uint8_t)(i * 13 + 0xa5));
		assert(media[4096 + SIZE + i] == (uint8_t)(i * 7 + 0x3c));
	}

	/* Flush failure refuses and does not mark durable success. */
	fail_flush = 1;
	start_generation(6);
	memset(target, 0xdd, SIZE);
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	assert(!policy.armed && policy.completed);
	fail_flush = 0;
	/* Any out-of-range request is refused and closes a fresh session. */
	start_generation(3);
	assert(!policy_take(FIRST - 1, 1));
	assert(!policy.armed);
	/* A retry of the protected/super boundary after refusal stays refused. */
	assert(!policy_take(FIRST, 1));
	/* Adjacent beyond the bounded range is refused too. */
	start_generation(4);
	assert(!policy_take(FIRST + SIZE / 4096, 1));
	assert(!policy.armed);
	/* Stale thermal witness refuses and latches closed. */
	start_generation(5);
	assert(!install_take(&policy, &healthy_controller, &healthy_partition, 7, 5,
			     10000, 6000, FIRST, 1, 4096, 1, 1));
	assert(!policy_take(FIRST, 1));
	puts("PASS end-to-end authenticated streaming, bounded writes, interruption restart, readback and protected-range preservation");
	return 0;
}
