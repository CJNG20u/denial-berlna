/* SPDX-License-Identifier: GPL-2.0-only */
/* Stream receiver, confined writer and readback verifier shared by the
 * initramfs installer and the host-side implementation test. */
#define _GNU_SOURCE
#include "install-core.h"
#include "sha256.h"
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HEADER_SIZE INSTALL_HEADER_SIZE

static uint32_t be32(const uint8_t *p)
{
	return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 |
	       (uint32_t)p[2] << 8 | p[3];
}

static uint64_t be64(const uint8_t *p)
{
	uint64_t v = 0;
	for (int i = 0; i < 8; i++)
		v = (v << 8) | p[i];
	return v;
}

static int unpack(const uint8_t *h, uint64_t *offset, uint32_t *length,
		  uint8_t *kind, const uint8_t **digest)
{
	*offset = be64(h);
	*length = be32(h + 8);
	*kind = h[12];
	*digest = h + 13;
	return *kind <= 1 ? 0 : -1;
}

static int image_digest_equal(const uint8_t got[32], const uint8_t want[32])
{
	uint8_t diff = 0;
	for (int i = 0; i < 32; i++)
		diff |= got[i] ^ want[i];
	return diff == 0;
}

int install_run(const struct install_pins *pins, void *ctx,
		const struct install_ops *ops, const uint8_t *table,
		size_t table_len, int verify_readback)
{
	const uint64_t size = pins ? pins->size : 0, chunk = pins ? pins->chunk : 0;
	uint64_t frames;
	uint8_t *data = NULL, *zero = NULL;
	uint8_t digest[32], zero_full[32], zero_last[32];
	int result = -1;

	if (!pins || !ops || !ops->stream_read || !ops->target_write ||
	    !ops->target_read || !ops->target_flush || !table ||
	    !size || !chunk || size % 4096 || chunk % 4096 || chunk > (4U << 20))
		goto out;
	frames = (size + chunk - 1) / chunk;
	if (table_len != frames * HEADER_SIZE)
		goto out;
	struct sha256_state hs;
	sha256_init(&hs);
	sha256_update(&hs, table, table_len);
	sha256_final(&hs, digest);
	if (sha256_hex(digest, pins->table_hex))
		goto out;
	if (posix_memalign((void **)&data, 4096, chunk) ||
	    posix_memalign((void **)&zero, 4096, chunk))
		goto out;
	memset(zero, 0, chunk);
	sha256_init(&hs); sha256_update(&hs, zero, chunk); sha256_final(&hs, zero_full);
	uint64_t last_len = size % chunk ? size % chunk : chunk;
	if (last_len != chunk) {
		sha256_init(&hs); sha256_update(&hs, zero, last_len);
		sha256_final(&hs, zero_last);
	}

	uint64_t cursor = 0, seen_frames = 0;
	struct sha256_state wire;
	sha256_init(&wire);
	for (uint64_t fi = 0; fi < frames; fi++) {
		uint8_t header[HEADER_SIZE];
		uint64_t offset;
		uint32_t length;
		uint8_t kind;
		const uint8_t *digest_ptr;
		if (ops->stream_read(ctx, header, sizeof(header)))
			goto refuse;
		sha256_update(&wire, header, sizeof(header));
		if (memcmp(header, table + fi * HEADER_SIZE, HEADER_SIZE))
			goto refuse;
		if (unpack(header, &offset, &length, &kind, &digest_ptr) ||
		    offset != cursor || length != (uint64_t)((size - cursor < chunk) ? size - cursor : chunk) ||
		    !length || length % 4096)
			goto refuse;
		if (kind) {
			if (ops->stream_read(ctx, data, length))
				goto refuse;
			sha256_update(&wire, data, length);
			sha256_init(&hs); sha256_update(&hs, data, length);
			sha256_final(&hs, digest);
			if (!image_digest_equal(digest, digest_ptr))
				goto refuse;
		} else {
			const uint8_t *zd = last_len != chunk && cursor >= size - last_len ?
				zero_last : zero_full;
			if (!image_digest_equal(zd, digest_ptr))
				goto refuse;
		}
		if (ops->target_write(ctx, offset, kind ? data : zero, length))
			goto refuse;
		cursor += length;
		seen_frames++;
		if (ops->progress)
			ops->progress(ctx, INSTALL_PHASE_WRITE, cursor, seen_frames);
	}
	sha256_final(&wire, digest);
	if (cursor != size || seen_frames != frames ||
	    sha256_hex(digest, pins->wire_hex))
		goto refuse;
	if (ops->target_flush(ctx))
		goto refuse;

	if (verify_readback) {
		cursor = seen_frames = 0;
		for (uint64_t fi = 0; fi < frames; fi++) {
			uint64_t offset;
			uint32_t length;
			uint8_t kind;
			const uint8_t *digest_ptr;
			if (unpack(table + fi * HEADER_SIZE, &offset, &length,
				   &kind, &digest_ptr) || offset != cursor || !length)
				goto refuse;
			if (ops->target_read(ctx, offset, data, length))
				goto refuse;
			if (kind) {
				sha256_init(&hs); sha256_update(&hs, data, length);
				sha256_final(&hs, digest);
				if (!image_digest_equal(digest, digest_ptr))
					goto refuse;
			} else if (memcmp(data, zero, length)) {
				goto refuse;
			}
			cursor += length;
			seen_frames++;
			if (ops->progress)
				ops->progress(ctx, INSTALL_PHASE_READBACK, cursor, seen_frames);
		}
		if (cursor != size || seen_frames != frames)
			goto refuse;
	}
	result = 0;
	goto out;
refuse:
	fprintf(stderr, "P10 INSTALL refused phase=stream offset=%llu frame=%llu\n",
		(unsigned long long)cursor, (unsigned long long)seen_frames);
out:
	free(data);
	free(zero);
	return result;
}
