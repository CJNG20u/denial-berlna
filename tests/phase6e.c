// SPDX-License-Identifier: GPL-2.0-only
/*
 * Phase 6E host tests. Compiles the candidate's report decoder
 * (nt36xxx_report.h) and functions extracted verbatim from the patched
 * driver, the unpatched Perpetua driver and the pinned Lineage driver
 * (extracted.h, from scripts/host/phase6e.py extract). No device, no SPI.
 *
 *   phase6e [FIRMWARE...]   all tests; parse each private firmware image given
 *   phase6e orig-oob        run the unpatched parser on a crafted header
 *                           (expected to fail under AddressSanitizer)
 */
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
#define GFP_KERNEL 0
#define kzalloc(n, flags) calloc(1, (n))
#define unlikely(x) (x)
#define NVT_LOG(...) do { } while (0)
#define NVT_ERR(...) do { } while (0)
#define TOUCH_FORCE_NUM 1000	/* Lineage nova_0flash_mmi/nt36xxx.h */
#define EVENT_MAP_RESET_COMPLETE 0x60
typedef enum {
	RESET_STATE_INIT = 0xA0,
	RESET_STATE_REK,
	RESET_STATE_REK_FINISH,
	RESET_STATE_NORMAL_RUN,
	RESET_STATE_MAX = 0xAF
} RST_COMPLETE_STATE;

/* Globals of nt36xxx_fw_update.c the parser uses. */
struct nvt_ts_bin_map {
	char name[12];
	uint32_t BIN_addr;
	uint32_t SRAM_addr;
	uint32_t size;
	uint32_t crc;
};
static struct nvt_ts_bin_map *bin_map;
static uint32_t partition;
static uint8_t ilm_dlm_num = 2;
static uint8_t cascade_2nd_header_info;

struct fake_mmap { uint32_t EVENT_BUF_ADDR; };
static const struct fake_mmap nt36675_mmap = { 0x22D00 };
static struct { uint8_t hw_crc; const struct fake_mmap *mmap; void *client; }
	ts_data = { 2 /* HWCRC_LEN_3Bytes */, &nt36675_mmap, NULL }, *ts = &ts_data;

/* SPI and timer doubles for nvt_check_fw_reset_state(). */
static const uint8_t *script;
static unsigned int script_len, reads, slept_us;
static uint32_t page;
static void nvt_set_page(uint32_t addr) { page = addr; }
static int32_t CTP_SPI_READ(void *client, uint8_t *buf, uint16_t len)
{
	(void)client;
	if (buf[0] != EVENT_MAP_RESET_COMPLETE)
		abort();
	memset(buf + 1, 0, len - 1);
	buf[1] = script[reads < script_len ? reads : script_len - 1];
	reads++;
	return 0;
}
static void usleep_range(unsigned long min, unsigned long max) { (void)max; slept_us += min; }

#include "nt36xxx_report.h"
#include "extracted.h"

static int failures;
#define CHECK(cond) do { if (!(cond)) { \
	fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); failures++; } } while (0)

#define LEN NVT_PACKED_REPORT_LEN
#define MAX_X 1079u
#define MAX_Y 2459u
#define SLOTS 10
static const struct nvt_report_fmt berlna = { LEN, true, true, 1000 };

static uint64_t rng = 0x6e36675;
static uint32_t rnd(void)
{
	rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17;
	return (uint32_t)rng;
}

/* A frame as the berlna firmware builds it: buf[0] dummy, buf[1..65]. */
struct frame { uint8_t b[LEN + 1]; };
static void put(struct frame *f, unsigned int i, unsigned int id, unsigned int state,
		uint32_t x, uint32_t y, uint8_t major, uint16_t pressure)
{
	uint8_t *c = &f->b[1 + 6 * i];

	c[0] = (uint8_t)(id << 3 | state);
	c[1] = (uint8_t)(x >> 4);
	c[2] = (uint8_t)(y >> 4);
	c[3] = (uint8_t)((x & 0xf) << 4 | (y & 0xf));
	c[4] = major;
	c[5] = (uint8_t)pressure;
	if (i < 2)
		f->b[63 + i] = (uint8_t)(pressure >> 8);
}
static void seal(struct frame *f)
{
	uint8_t sum = 0;

	for (int i = 1; i < LEN; i++)
		sum += f->b[i];
	f->b[LEN] = (uint8_t)-sum;
}

/* The work function's reporting, as the patch writes it, over MT slots. */
struct slot { bool down; uint32_t x, y, major, pressure; };
struct screen { struct slot s[SLOTS]; bool btn; unsigned int frames, dropped; };
static void deliver(struct screen *scr, const struct frame *f)
{
	struct nvt_contact c[SLOTS];
	uint8_t pressed[SLOTS] = { 0 };
	unsigned int n, i;

	if (!nvt_report_checksum_ok(f->b, LEN)) {
		scr->dropped++;
		return;
	}
	n = nvt_report_contacts(f->b, &berlna, SLOTS, MAX_X, MAX_Y, c, pressed);
	for (i = 0; i < n; i++)
		scr->s[c[i].slot] = (struct slot){ true, c[i].x, c[i].y, c[i].major, c[i].pressure };
	for (i = 0; i < SLOTS; i++)
		if (!pressed[i])
			scr->s[i].down = false;
	scr->btn = n > 0;
	scr->frames++;
}
static unsigned int down(const struct screen *scr)
{
	unsigned int n = 0;

	for (int i = 0; i < SLOTS; i++)
		n += scr->s[i].down;
	return n;
}

static void test_differential(void)
{
	unsigned int frames = 200000, contacts = 0, sums = 0;

	for (unsigned int k = 0; k < frames; k++) {
		struct frame f;
		struct nvt_contact c[SLOTS];
		uint8_t pressed[SLOTS] = { 0 }, seen[SLOTS] = { 0 };
		unsigned int n, expect = 0;

		for (unsigned int i = 0; i <= LEN; i++)
			f.b[i] = (uint8_t)rnd();
		/* Mostly plausible contacts, so both paths are exercised. */
		for (unsigned int i = 0; i < SLOTS; i++)
			if (rnd() % 4)
				put(&f, i, 1 + rnd() % 11, 1 + rnd() % 3, rnd() % 1200, rnd() % 2600,
				    (uint8_t)rnd(), (uint16_t)(rnd() % 1300));
		if (rnd() % 2)
			seal(&f);
		/* Lineage's checksum agrees with the candidate's. */
		bool ok = nvt_report_checksum_ok(f.b, LEN);
		CHECK(ok == (nvt_ts_point_data_checksum(f.b, LEN) == 0));
		sums += ok;

		n = nvt_report_contacts(f.b, &berlna, SLOTS, MAX_X, MAX_Y, c, pressed);
		for (unsigned int i = 0; i < SLOTS; i++) {
			const uint8_t *p = &f.b[1 + 6 * i];
			unsigned int id = p[0] >> 3, state = p[0] & 7;
			uint32_t x, y, major, pr;

			if (!id || id > SLOTS || (state != 1 && state != 2) || seen[id - 1])
				continue;
			if (!lineage_contact(f.b, i, MAX_X, MAX_Y, &x, &y, &major, &pr))
				continue;
			seen[id - 1] = 1;
			CHECK(expect < n);
			if (expect >= n)
				break;
			CHECK(c[expect].slot == id - 1 && c[expect].x == x && c[expect].y == y &&
			      c[expect].major == major && c[expect].pressure == pr);
			expect++;
		}
		CHECK(expect == n);
		contacts += n;
	}
	printf("PASS decoder equals Lineage's 12-bit decode and checksum: %u frames, "
	       "%u contacts, %u sealed\n", frames, contacts, sums);
}

static void test_replay(void)
{
	struct screen scr = { 0 };
	struct frame f;

	/* One finger: enter, move, lift. */
	memset(&f, 0, sizeof(f)); put(&f, 0, 1, 1, 540, 1230, 7, 300); seal(&f); deliver(&scr, &f);
	CHECK(scr.btn && down(&scr) == 1 && scr.s[0].x == 540 && scr.s[0].y == 1230 &&
	      scr.s[0].major == 7 && scr.s[0].pressure == 300);
	memset(&f, 0, sizeof(f)); put(&f, 0, 1, 2, 541, 1300, 8, 1200); seal(&f); deliver(&scr, &f);
	CHECK(scr.s[0].y == 1300 && scr.s[0].pressure == 1000);	/* capped like stock */
	memset(&f, 0, sizeof(f)); seal(&f); deliver(&scr, &f);
	CHECK(!scr.btn && down(&scr) == 0);

	/* Ids 1 and 3 keep slots 0 and 2 while the other lifts. */
	memset(&f, 0, sizeof(f));
	put(&f, 0, 1, 1, 0, 0, 1, 1); put(&f, 1, 3, 1, MAX_X, MAX_Y, 1, 1); seal(&f);
	deliver(&scr, &f);
	CHECK(scr.s[0].down && scr.s[2].down && down(&scr) == 2 &&
	      scr.s[2].x == MAX_X && scr.s[2].y == MAX_Y && scr.s[0].x == 0);
	memset(&f, 0, sizeof(f)); put(&f, 0, 3, 2, 1000, 2000, 1, 1); seal(&f); deliver(&scr, &f);
	CHECK(!scr.s[0].down && scr.s[2].down && scr.s[2].x == 1000 && down(&scr) == 1);

	/* Ten fingers, in reverse slot order; pressure high bytes only for 0, 1. */
	memset(&f, 0, sizeof(f));
	for (unsigned int i = 0; i < SLOTS; i++)
		put(&f, i, SLOTS - i, 2, 100 * i, 240 * i, (uint8_t)(i + 1), (uint16_t)(0x105 + i));
	seal(&f); deliver(&scr, &f);
	CHECK(down(&scr) == SLOTS && scr.s[9].pressure == 0x105 && scr.s[8].pressure == 0x106 &&
	      scr.s[7].pressure == 0x07 && scr.s[0].x == 900 && scr.s[0].y == 2160);

	/* A corrupted frame changes nothing; the next good one applies. */
	struct screen before = scr;
	memset(&f, 0, sizeof(f)); seal(&f); f.b[LEN] ^= 1; deliver(&scr, &f);
	CHECK(scr.dropped == 1 && down(&scr) == SLOTS && !memcmp(scr.s, before.s, sizeof(scr.s)));
	memset(&f, 0, sizeof(f)); seal(&f); deliver(&scr, &f);
	CHECK(down(&scr) == 0 && !scr.btn);
	printf("PASS replay: enter/move/lift, stable slots, 10 contacts, release, "
	       "corrupt frame ignored (%u frames)\n", scr.frames);
}

static void test_malformed(void)
{
	struct frame f;
	struct nvt_contact c[SLOTS];
	unsigned int rejected = 0;
	struct { const char *name; unsigned int id, state; uint32_t x, y; } bad[] = {
		{ "id 0", 0, 1, 10, 10 }, { "id 11", 11, 1, 10, 10 }, { "id 31", 31, 2, 10, 10 },
		{ "state 0", 1, 0, 10, 10 }, { "state 3 (leave)", 1, 3, 10, 10 },
		{ "state 5 (palm)", 1, 5, 10, 10 }, { "state 7", 1, 7, 10, 10 },
		{ "x 1080", 1, 1, 1080, 10 }, { "y 2460", 1, 1, 10, 2460 },
		{ "x 4095", 1, 2, 4095, 10 },
	};

	for (unsigned int k = 0; k < sizeof(bad) / sizeof(bad[0]); k++) {
		uint8_t pressed[SLOTS] = { 0 };

		memset(&f, 0, sizeof(f));
		put(&f, 0, bad[k].id, bad[k].state, bad[k].x, bad[k].y, 1, 1);
		seal(&f);
		CHECK(nvt_report_checksum_ok(f.b, LEN));
		if (nvt_report_contacts(f.b, &berlna, SLOTS, MAX_X, MAX_Y, c, pressed) == 0) {
			rejected++;
		} else {
			fprintf(stderr, "FAIL accepted %s\n", bad[k].name);
			failures++;
		}
	}
	/* A duplicated id keeps the first contact only. */
	uint8_t pressed[SLOTS] = { 0 };
	memset(&f, 0, sizeof(f));
	put(&f, 0, 4, 1, 10, 20, 1, 1); put(&f, 1, 4, 1, 30, 40, 1, 1); seal(&f);
	CHECK(nvt_report_contacts(f.b, &berlna, SLOTS, MAX_X, MAX_Y, c, pressed) == 1 &&
	      c[0].slot == 3 && c[0].x == 10);
	/* A floating bus (all 0xFF) fails its checksum; all-zero is "no contact". */
	memset(&f, 0xff, sizeof(f));
	CHECK(!nvt_report_checksum_ok(f.b, LEN));
	memset(&f, 0, sizeof(f));
	CHECK(nvt_report_checksum_ok(f.b, LEN));
	/* Every single-bit error in a sealed frame is caught. */
	unsigned int flips = 0;
	memset(&f, 0, sizeof(f)); put(&f, 0, 1, 1, 77, 88, 3, 4); seal(&f);
	for (unsigned int byte = 1; byte <= LEN; byte++)
		for (unsigned int bit = 0; bit < 8; bit++) {
			f.b[byte] ^= (uint8_t)(1u << bit);
			CHECK(!nvt_report_checksum_ok(f.b, LEN));
			f.b[byte] ^= (uint8_t)(1u << bit);
			flips++;
		}
	printf("PASS malformed contacts rejected: %u kinds, duplicate id, floating bus, "
	       "%u single-bit errors\n", rejected + 1, flips);
}

static void test_recovery(void)
{
	uint8_t st[8] = { 0 };
	unsigned int hit_c = 0, hit_l = 0;

	memset(st + 1, 0x77, 6);
	CHECK(nvt_fw_recovery(st) && lineage_fw_recovery(st));
	st[6] = 0x76;
	CHECK(!nvt_fw_recovery(st) && !lineage_fw_recovery(st));

	/* The watchdog pattern must persist: the 11th consecutive frame recovers. */
	memset(st + 1, 0xFD, 6);
	for (int i = 1; i <= 10; i++)
		CHECK(!nvt_wdt_fw_recovery(st));
	CHECK(nvt_wdt_fw_recovery(st));
	for (int i = 1; i <= 10; i++)
		CHECK(!lineage_wdt_fw_recovery(st));
	CHECK(lineage_wdt_fw_recovery(st));
	/* Same verdicts as Lineage over random sequences. */
	for (int k = 0; k < 100000; k++) {
		for (int i = 1; i < 7; i++)
			st[i] = rnd() % 16 ? (rnd() % 2 ? 0xFD : 0xFE) : (uint8_t)rnd();
		uint8_t a = nvt_wdt_fw_recovery(st), b = lineage_wdt_fw_recovery(st);
		CHECK(a == b);
		hit_c += a; hit_l += b;
	}
	CHECK(hit_c == hit_l);
	printf("PASS recovery patterns: 0x77 handshake, WDT after 11 frames, "
	       "%u recoveries equal to Lineage\n", hit_c);
}

static int poll(const uint8_t *s, unsigned int n, RST_COMPLETE_STATE want)
{
	script = s; script_len = n; reads = slept_us = 0; page = 0;
	return nvt_check_fw_reset_state(want);
}

static void test_timeouts(void)
{
	static const uint8_t ready[] = { 0x00, 0x00, 0xA0 };
	static const uint8_t never[] = { 0x00 };
	static const uint8_t floating[] = { 0xFF };
	static const uint8_t init_only[] = { 0xA0 };
	static const uint8_t rek[] = { 0xA0, 0xA0, 0xA3 };

	CHECK(poll(ready, 3, RESET_STATE_INIT) == 0 && reads == 3 && slept_us == 20000 &&
	      page == nt36675_mmap.EVENT_BUF_ADDR);
	CHECK(poll(never, 1, RESET_STATE_INIT) == -1 && reads == 11 && slept_us == 100000);
	CHECK(poll(floating, 1, RESET_STATE_INIT) == -1 && reads == 11);
	CHECK(poll(init_only, 1, RESET_STATE_REK) == -1 && reads == 51 && slept_us == 500000);
	CHECK(poll(rek, 3, RESET_STATE_REK) == 0 && reads == 3);
	printf("PASS reset-state timeouts: INIT gives up after 11 reads/100 ms, REK after "
	       "51/500 ms, floating bus never ready\n");
}

/* A minimal image: ILM, DLM and one header section, as the parser expects. */
static uint8_t *image(size_t size)
{
	uint8_t *d = calloc(1, size);
	uint32_t w[] = { 0x100, 0, 0x100, 0x200, 0x1000, 0x100 };

	memcpy(d, w, sizeof(w));
	d[0] = 0x00; d[1] = 0x01;			/* header end 0x100 */
	uint32_t hdr[] = { 0x3000, 0x40, 0, 0 };	/* size != 0, BIN 0: header end */
	memcpy(d + 0x30, hdr, sizeof(hdr));
	return d;
}

static int parse(int (*fn)(const u8 *, size_t), const uint8_t *src, size_t size,
		 struct nvt_ts_bin_map *out, uint32_t *parts)
{
	uint8_t *copy = malloc(size ? size : 1);	/* exact size: ASan sees overreads */

	memcpy(copy, src, size);
	bin_map = NULL; partition = 0; cascade_2nd_header_info = 0;
	int ret = fn(copy, size);
	if (!ret) {
		for (uint32_t i = 0; i < partition; i++)
			if ((u64)bin_map[i].BIN_addr + bin_map[i].size > size)
				ret = -1000;
		if (out)
			memcpy(out, bin_map, partition * sizeof(*out));
		if (parts)
			*parts = partition;
	}
	free(bin_map);
	free(copy);
	return ret;
}

static int cand_parse(const u8 *d, size_t n) { return cand_bin_header_parser(d, n); }
static int orig_parse(const u8 *d, size_t n) { return orig_bin_header_parser(d, n); }

static void test_parser(int nfw, char **fw)
{
	size_t size = 0x1000;
	uint8_t *d = image(size);
	unsigned int ok = 0, refused = 0;

	CHECK(parse(cand_parse, d, size, NULL, NULL) == 0);
	/* The original parser reads past the end here: the candidate refuses. */
	uint32_t w[] = { 0xF00, 0, 0x400 };
	memcpy(d, w, sizeof(w));
	CHECK(parse(cand_parse, d, size, NULL, NULL) == -EINVAL);
	free(d);

	/* Header bytes and lengths at random: no overread, every range inside. */
	for (int k = 0; k < 20000; k++) {
		size_t n = 0x40 + rnd() % 0x1000;
		uint8_t *m = image(0x1100);

		for (int j = rnd() % 8; j >= 0; j--) {
			unsigned int at = rnd() % 0x60;
			m[at] = (uint8_t)rnd();
			if (rnd() % 4 == 0)
				m[at | 3] = (uint8_t)(rnd() % 2 ? 0x80 : 0);
		}
		if (rnd() % 3 == 0)
			m[0x20] |= 0x02;	/* cascade */
		if (rnd() % 3 == 0)
			m[0x28] = (uint8_t)(0x10 | rnd() % 16);	/* overlays */
		int ret = parse(cand_parse, m, n, NULL, NULL);
		CHECK(ret != -1000);
		ret ? refused++ : ok++;
		free(m);
	}
	for (int i = 0; i < 0x40; i++) {
		uint8_t *m = image(0x1000);
		CHECK(parse(cand_parse, m, (size_t)i, NULL, NULL) == -EINVAL);
		free(m);
	}
	printf("PASS firmware header parser bounds: %u parsed, %u refused, no overread\n",
	       ok, refused);

	for (int i = 0; i < nfw; i++) {
		FILE *f = fopen(fw[i], "rb");
		static uint8_t buf[1 << 20];
		struct nvt_ts_bin_map a[64], b[64];
		uint32_t pa = 0, pb = 0;
		size_t n;

		CHECK(f != NULL);
		if (!f)
			continue;
		n = fread(buf, 1, sizeof(buf), f);
		fclose(f);
		CHECK(parse(cand_parse, buf, n, a, &pa) == 0);
		CHECK(parse(orig_parse, buf, n, b, &pb) == 0);
		CHECK(pa == pb && pa <= 64 && !memcmp(a, b, pa * sizeof(a[0])));
		printf("PASS private image %d: %zu bytes, %u partitions (", i + 1, n, pa);
		for (uint32_t j = 0; j < pa && j < 64; j++)
			printf("%s%s", j ? " " : "", a[j].name);
		printf("), same map as the original parser\n");
	}
}

int main(int argc, char **argv)
{
	if (argc == 2 && !strcmp(argv[1], "orig-oob")) {
		uint8_t *d = image(0x1000);
		uint32_t w[] = { 0xF00, 0, 0x400 };

		memcpy(d, w, sizeof(w));
		return parse(orig_parse, d, 0x1000, NULL, NULL) ? 2 : 0;
	}
	test_differential();
	test_replay();
	test_malformed();
	test_recovery();
	test_timeouts();
	test_parser(argc - 1, argv + 1);
	if (failures) {
		fprintf(stderr, "%d failures\n", failures);
		return 1;
	}
	return 0;
}
