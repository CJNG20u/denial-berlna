/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef BERLNA_INSTALL_CORE_H
#define BERLNA_INSTALL_CORE_H
#include <stddef.h>
#include <stdint.h>

#define INSTALL_HEADER_SIZE 45

struct install_pins {
	uint64_t size;
	uint64_t chunk;
	const char *table_hex;
	const char *wire_hex;
	const char *image_hex;
};

struct install_ops {
	int (*stream_read)(void *ctx, void *buf, size_t len);
	int (*target_write)(void *ctx, uint64_t offset, const void *buf, size_t len);
	int (*target_read)(void *ctx, uint64_t offset, void *buf, size_t len);
	int (*target_flush)(void *ctx);
	void (*progress)(void *ctx, int phase, uint64_t bytes, uint64_t frames);
};

enum { INSTALL_PHASE_WRITE = 1, INSTALL_PHASE_READBACK = 2 };

int install_run(const struct install_pins *pins, void *ctx,
		const struct install_ops *ops, const uint8_t *table,
		size_t table_len, int verify_readback);
#endif
