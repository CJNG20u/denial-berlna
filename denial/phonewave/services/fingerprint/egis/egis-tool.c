/* SPDX-License-Identifier: LGPL-2.1-or-later */
/* egis-tool: drive the Egis ET5xx app step by step (bring-up and tests). */
#include "egis.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define APP "/run/egis-probe/egtzappf.elf"
#define STORE "/var/lib/phonewave-fingerprint/egis"

static uint32_t g32(const uint8_t *p, int o) { uint32_t v; memcpy(&v, p + o, 4); return v; }

static void show(const char *what, const uint8_t *b, size_t n)
{
	size_t last = 0;
	for (size_t i = 0; i < n; i++) if (b[i]) last = i + 1;
	printf("%s (nonzero to %#zx):", what, last);
	for (size_t i = 0; i < last; i += 4) {
		if (!(i % 32)) printf("\n  %04zx:", i);
		printf(" %08x", g32(b, i));
	}
	printf("\n");
}

/* Call cmd, then follow opcodes and call again while the app asks. */
static int run(struct egis *e, uint32_t cmd, uint8_t *b1, int steps, int irq_ms, int32_t *code)
{
	for (int i = 0; i < steps; i++) {
		struct egis_call c = { .cmd = cmd, .block1 = b1 };
		int r = egis_call(e, &c, code);
		printf("cmd %#x step %d: r=%d code=%d op=%u arg=%u flags=%#x\n", cmd, i, r, *code,
		       g32(b1, 0), g32(b1, 4), g32(b1, 8));
		if (r) return r;
		if (!g32(b1, 0)) return 0;
		r = egis_opcode(e, b1, irq_ms);
		if (r) { printf("  opcode %u: %s\n", g32(b1, 0), r > 0 ? "timeout" : "error"); return r; }
	}
	return 1;
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr, "usage: egis-tool init|list|prepare|enroll [steps]|verify [steps]|remove ID|raw CMD [outcap]\n");
		return 2;
	}
	setvbuf(stdout, NULL, _IOLBF, 0);
	const char *app = getenv("EGIS_APP") ? getenv("EGIS_APP") : APP;
	const char *store = getenv("EGIS_STORE") ? getenv("EGIS_STORE") : STORE;
	struct egis *e = egis_open(app, store, true);
	if (!e) return 1;
	uint8_t b1[EGIS_BLOCK1] = {0}, b2[EGIS_BLOCK2] = {0}, out[0x2000];
	int32_t code = 0;
	int r = 0;
	const char *op = argv[1];

	/* fpm_start_app: data_init returns two bytes of sensor information. */
	uint32_t n = 2;
	struct egis_call init = { .cmd = EGIS_DATA_INIT, .out = out, .out_len = &n };
	r = egis_call(e, &init, &code);
	printf("data_init: r=%d code=%d bytes=%u: %02x %02x\n", r, code, n, out[0], out[1]);
	if (r || code) goto done;
	if (!strcmp(op, "init")) goto done;

	memset(b1, 0, sizeof(b1));
	r = run(e, EGIS_PREPARE, b1, 20, 3000, &code);
	printf("prepare: r=%d code=%d\n", r, code);
	if (!strcmp(op, "prepare")) goto cleanup;

	if (!strcmp(op, "list")) {
		memset(b2, 0, sizeof(b2));
		b2[0x124] = 3;
		struct egis_call c = { .cmd = EGIS_EXTRA_COMMAND, .block2 = b2 };
		r = egis_call(e, &c, &code);
		uint32_t count = g32(b2, 0x104);
		printf("list: r=%d code=%d count=%u:", r, code, count);
		for (uint32_t i = 0; i < count && i < 5; i++) printf(" %u", g32(b2, 0x110 + 4 * i));
		printf("\n");
	} else if (!strcmp(op, "challenge")) {
		/* EXCMD 22 (stock pre_enroll): subcmd 0xe, output at 0x128, length at 0x328. */
		memset(b2, 0, sizeof(b2));
		b2[0x124] = 0xe;
		struct egis_call c = { .cmd = EGIS_EXTRA_COMMAND, .block2 = b2 };
		r = egis_call(e, &c, &code);
		uint32_t n = g32(b2, 0x328);
		printf("challenge: r=%d code=%d len=%u nonzero=%d\n", r, code, n, n == 8 && g32(b2, 0x128) | g32(b2, 0x12c) ? 1 : 0);
	} else if (!strcmp(op, "remove") && argc > 2) {
		memset(b2, 0, sizeof(b2));
		b2[0x124] = 0xb;
		uint32_t id = strtoul(argv[2], NULL, 0);
		memcpy(b2 + 0x100, &id, 4);
		struct egis_call c = { .cmd = EGIS_EXTRA_COMMAND, .block2 = b2 };
		r = egis_call(e, &c, &code);
		printf("remove %u: r=%d code=%d\n", id, r, code);
	} else if (!strcmp(op, "enroll") || !strcmp(op, "verify")) {
		bool enroll = !strcmp(op, "enroll");
		/* EGIS_PRE="sub[:u64],sub...": extra commands first (thread_enroll
		 * sends 0xa with its argument at 0x108, then 2). */
		char *pre = getenv("EGIS_PRE") ? strdup(getenv("EGIS_PRE")) : NULL;
		for (char *t = pre ? strtok(pre, ",") : NULL; t; t = strtok(NULL, ",")) {
			memset(b2, 0, sizeof(b2));
			uint32_t sub = strtoul(t, NULL, 0);
			char *colon = strchr(t, ':');
			uint64_t v = colon ? strtoull(colon + 1, NULL, 0) : 0;
			memcpy(b2 + 0x124, &sub, 4);
			memcpy(b2 + 0x108, &v, 8);
			char *at = strchr(t, '@');
			if (at) { memset(b2, 0, 0x100); strncpy((char *)b2, at + 1, 0xff); memcpy(b2 + 0x124, &sub, 4); }
			struct egis_call x = { .cmd = EGIS_EXTRA_COMMAND, .block2 = b2 };
			int rx = egis_call(e, &x, &code);
			printf("pre extra %#x (%#llx): r=%d code=%d\n", sub, (unsigned long long)v, rx, code);
			if (getenv("EGIS_SHOW")) show("  block2", b2, sizeof(b2));
		}
		free(pre);
		int steps = argc > 2 ? atoi(argv[2]) : 60;
		memset(b1, 0, sizeof(b1));
		struct egis_call c = { .cmd = enroll ? EGIS_INIT_ENROLL : EGIS_INIT_IDENTIFY, .block1 = b1,
				       .q4e8 = getenv("EGIS_ARG") ? strtoull(getenv("EGIS_ARG"), NULL, 0) : 0 };
		r = egis_call(e, &c, &code);
		printf("%s init: r=%d code=%d op=%u flags=%#x\n", op, r, code, g32(b1, 0), g32(b1, 8));
		while (!r && g32(b1, 0)) {
			if ((r = egis_opcode(e, b1, 3000))) break;
			r = egis_call(e, &c, &code);
			printf("  init again: r=%d code=%d op=%u\n", r, code, g32(b1, 0));
		}
		printf(">>> touch the sensor now (lift and touch again when asked)\n");
		fflush(stdout);
		for (int i = 0; !r && i < steps; i++) {
			uint32_t w = 0, olen = sizeof(out);
			memset(out, 0, sizeof(out));
			struct egis_call d = { .cmd = enroll ? EGIS_DO_ENROLL : EGIS_DO_IDENTIFY, .block1 = b1 };
			if (enroll) { d.out = out; d.out_len = &olen; } else d.w4e0 = &w;
			r = egis_call(e, &d, &code);
			printf("%s step %d: r=%d code=%d op=%u arg=%u flags=%#x w=%u out=%u\n", op, i, r,
			       code, g32(b1, 0), g32(b1, 4), g32(b1, 8), w, enroll ? olen : 0);
			if (enroll && olen) show("  out", out, olen);
			fflush(stdout);
			if (r) break;
			if (!g32(b1, 0) && code != 0x27 && code != 0x29) {
				if (!enroll || (g32(b1, 8) & 0x8000000)) break;
			}
			int o = egis_opcode(e, b1, 10000);
			if (o < 0) { r = o; break; }
			if (o > 0) printf("  (no touch for 10 s)\n");
		}
		uint32_t olen = sizeof(out);
		memset(out, 0, sizeof(out));
		struct egis_call f = { .cmd = enroll ? EGIS_FINAL_ENROLL : EGIS_FINAL_IDENTIFY,
				       .block1 = b1, .out = out, .out_len = &olen };
		int r2 = egis_call(e, &f, &code);
		printf("%s final: r=%d code=%d out=%u\n", op, r2, code, olen);
		if (olen) show("  final out", out, olen);
		show("  block1", b1, sizeof(b1));
	} else if (!strcmp(op, "raw") && argc > 2) {
		uint32_t cap = argc > 3 ? strtoul(argv[3], NULL, 0) : 0;
		memset(b1, 0, sizeof(b1));
		struct egis_call c = { .cmd = strtoul(argv[2], NULL, 0), .block1 = b1,
				       .out = out, .out_len = cap ? &cap : NULL };
		r = egis_call(e, &c, &code);
		printf("raw: r=%d code=%d out=%u\n", r, code, cap);
		show("  block1", b1, sizeof(b1));
		if (cap) show("  out", out, cap);
	}
cleanup:
	memset(b1, 0, sizeof(b1));
	{
		struct egis_call c = { .cmd = EGIS_CLEANUP, .block1 = b1 };
		int r2 = egis_call(e, &c, &code);
		printf("cleanup: r=%d code=%d\n", r2, code);
	}
done:
	{
		struct egis_call c = { .cmd = EGIS_DATA_UNINIT };
		int r2 = egis_call(e, &c, &code);
		printf("data_uninit: r=%d code=%d\n", r2, code);
	}
	egis_close(e);
	return r ? 1 : 0;
}
