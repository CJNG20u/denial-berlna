/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef BERLNA_SHA256_H
#define BERLNA_SHA256_H
#include <stddef.h>
#include <stdint.h>
struct sha256_state {
	uint32_t h[8];
	uint64_t bits;
	uint8_t buf[64];
	size_t used;
};
void sha256_init(struct sha256_state *s);
void sha256_update(struct sha256_state *s, const void *data, size_t len);
void sha256_final(struct sha256_state *s, uint8_t out[32]);
int sha256_hex(const uint8_t digest[32], const char hex[65]);
#endif
