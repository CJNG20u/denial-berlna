/* Host test of the actual stream receiver/writer/readback core. No device. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../tools/standalone/install-core.h"
#include "../tools/standalone/sha256.h"

#define CHUNK 8192
#define SIZE 20480
#define FRAMES ((SIZE + CHUNK - 1) / CHUNK)

static uint8_t image[SIZE], target[SIZE], table[FRAMES * INSTALL_HEADER_SIZE];
static uint8_t stream[FRAMES * (INSTALL_HEADER_SIZE + CHUNK)];
static size_t stream_len, stream_pos;
static int fail_write, fail_read, fail_flush, corrupt_once;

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
	if (stream_pos + len > stream_len) return -1;
	memcpy(buf, stream + stream_pos, len);
	stream_pos += len;
	return 0;
}
static int twrite(void *ctx, uint64_t off, const void *buf, size_t len)
{
	(void)ctx;
	if (fail_write || off + len > sizeof(target)) return -1;
	memcpy(target + off, buf, len);
	if (corrupt_once) { target[off] ^= 1; corrupt_once = 0; }
	return 0;
}
static int tread(void *ctx, uint64_t off, void *buf, size_t len)
{
	(void)ctx;
	if (fail_read || off + len > sizeof(target)) return -1;
	memcpy(buf, target + off, len);
	return 0;
}
static int tflush(void *ctx) { (void)ctx; return fail_flush ? -1 : 0; }
static void progress(void *ctx, int phase, uint64_t bytes, uint64_t frames)
{
	(void)ctx; (void)phase; (void)bytes; (void)frames;
}

static void build(void)
{
	memset(image, 0, sizeof(image));
	for (size_t i = 0; i < 3000; i++) image[i] = (uint8_t)(i * 7 + 3);
	for (size_t i = CHUNK; i < CHUNK + 1700; i++) image[i] = (uint8_t)(i ^ 0x5a);
	stream_len = stream_pos = 0;
	for (unsigned f = 0; f < FRAMES; f++) {
		size_t off = f * CHUNK, len = SIZE - off < CHUNK ? SIZE - off : CHUNK;
		uint8_t *h = table + f * INSTALL_HEADER_SIZE;
		uint8_t digest[32];
		struct sha256_state s;
		sha256_init(&s); sha256_update(&s, image + off, len); sha256_final(&s, digest);
		int nonzero = memcmp(image + off, (uint8_t[CHUNK]){0}, len) != 0;
		put64(h, off); put32(h + 8, len); h[12] = nonzero;
		memcpy(h + 13, digest, 32);
		memcpy(stream + stream_len, h, INSTALL_HEADER_SIZE); stream_len += INSTALL_HEADER_SIZE;
		if (nonzero) {
			memcpy(stream + stream_len, image + off, len); stream_len += len;
		}
	}
}

int main(void)
{
	uint8_t abc[32];
	struct sha256_state vs;
	sha256_init(&vs); sha256_update(&vs, "abc", 3); sha256_final(&vs, abc);
	char abchex[65]; hex(abc, abchex);
	assert(!strcmp(abchex, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"));
	build();
	char table_hex[65], wire_hex[65], image_hex[65];
	uint8_t d[32];
	struct sha256_state s;
	sha256_init(&s); sha256_update(&s, table, sizeof(table)); sha256_final(&s, d);
	hex(d, table_hex);
	sha256_init(&s); sha256_update(&s, stream, stream_len); sha256_final(&s, d);
	hex(d, wire_hex);
	sha256_init(&s); sha256_update(&s, image, sizeof(image)); sha256_final(&s, d);
	hex(d, image_hex);
	(void)image_hex;
	struct install_pins pins = { SIZE, CHUNK, table_hex, wire_hex };
	struct install_ops ops = { sread, twrite, tread, tflush, progress };

	/* Authenticated stream writes every frame, including explicit zero runs. */
	fail_write = fail_read = 0;
	stream_pos = 0; memset(target, 0xaa, sizeof(target));
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) == 0);
	assert(memcmp(target, image, sizeof(image)) == 0);

	/* Wrong table pin, changed header, changed payload, early EOF and readback
	 * mutation are all refused; no partial-success return is possible. */
	table_hex[0] = table_hex[0] == '0' ? '1' : '0';
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	build();
	sha256_init(&s); sha256_update(&s, table, sizeof(table)); sha256_final(&s, d);
	hex(d, table_hex);
	stream[INSTALL_HEADER_SIZE + 5] ^= 1;
	stream_pos = 0;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	build();
	uint8_t saved = stream[5]; stream[5] ^= 1; stream_pos = 0;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	stream[5] = saved;
	stream_pos = stream_len - 1;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	build(); stream_pos = 0; fail_write = 1;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	/* Corruption after a successful write is caught by readback only. */
	build(); stream_pos = 0; fail_write = 0; corrupt_once = 1;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	/* A failing flush refuses before claiming success. */
	build(); stream_pos = 0; fail_flush = 1;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) != 0);
	build(); stream_pos = 0; fail_flush = 0;
	assert(install_run(&pins, NULL, &ops, table, sizeof(table), 1) == 0);
	puts("PASS actual installer core: pinned table, frame payloads, zero runs, writer, readback and refusal cases");
	return 0;
}
