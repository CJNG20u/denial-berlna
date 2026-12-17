#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include "../tools/standalone/install-window.h"

static struct install_window make(int *h, int *p)
{
	return (struct install_window){
		.controller = h, .partition = p, .diskseq = 9, .generation = 3,
		.start_ms = 10000, .deadline_ms = 3600000,
		.first_lba = INSTALL_FIRST_LBA, .last_lba = INSTALL_LAST_LBA,
		.max_requests = INSTALL_LAST_LBA - INSTALL_FIRST_LBA, .armed = 1
	};
}

static int take(struct install_window *w, int *h, int *p,
		uint64_t lba, uint64_t blocks, uint64_t bytes,
		uint64_t now, uint64_t thermal, int healthy, int exact)
{
	return install_take(w, h, p, 9, 3, now, thermal,
			    lba, blocks, bytes, healthy, exact);
}

int main(void)
{
	int h, p;
	const uint64_t first = INSTALL_FIRST_LBA, last = INSTALL_LAST_LBA;
	struct install_window w = make(&h, &p);
	uint64_t cursor = first, bytes = 0, reqs = 0;

	/* Bounded sequential progress over mixed request sizes. */
	while (cursor < first + 1024) {
		uint64_t blocks = (cursor - first) % 7 == 0 ? 1 : 16;
		if (cursor + blocks > first + 1024)
			blocks = first + 1024 - cursor;
		assert(take(&w, &h, &p, cursor, blocks, blocks * 4096,
			    11000, 10500, 1, 1));
		cursor += blocks; bytes += blocks * 4096; reqs++;
		assert(w.accepted_bytes == bytes && w.requests == reqs && w.armed);
	}
	/* Out-of-order inside the bounded userdata range is allowed. */
	assert(take(&w, &h, &p, last - 8, 8, 8 * 4096, 11000, 10500, 1, 1));

	/* Each refusal below latches the closed session; no retry succeeds. */
	for (int i = 0; i < 12; i++) {
		w = make(&h, &p);
		int ok;
		switch (i) {
		case 0: ok = take(&w, &h, &p, first, 1, 4096, 11000, 10500, 0, 1); break;
		case 1: ok = take(&w, &h, &p, first, 1, 4096, 11000, 10500, 1, 0); break;
		case 2: ok = install_take(&w, &p, &p, 9, 3, 11000, 10500, first, 1, 4096, 1, 1); break;
		case 3: ok = install_take(&w, &h, &h, 9, 3, 11000, 10500, first, 1, 4096, 1, 1); break;
		case 4: ok = install_take(&w, &h, &p, 8, 3, 11000, 10500, first, 1, 4096, 1, 1); break;
		case 5: ok = install_take(&w, &h, &p, 9, 4, 11000, 10500, first, 1, 4096, 1, 1); break;
		case 6: ok = take(&w, &h, &p, first - 1, 1, 4096, 11000, 10500, 1, 1); break;
		case 7: ok = take(&w, &h, &p, last, 1, 4096, 11000, 10500, 1, 1); break;
		case 8: ok = take(&w, &h, &p, first, 1, 4096, 11000, 8000, 1, 1); break;
		case 9: ok = take(&w, &h, &p, first, 1, 4096, 11000, 11001, 1, 1); break;
		case 10: ok = take(&w, &h, &p, first, 1025, 1025 * 4096, 11000, 10500, 1, 1); break;
		default: ok = take(&w, &h, &p, first, 1, 4095, 11000, 10500, 1, 1); break;
		}
		assert(!ok && !w.armed && !w.completed);
		assert(!take(&w, &h, &p, first, 1, 4096, 11000, 10500, 1, 1));
	}

	/* Session deadline and empty/outside windows are rejected. */
	w = make(&h, &p); w.deadline_ms = 3000;
	assert(!take(&w, &h, &p, first, 1, 4096, 13000, 10500, 1, 1));
	w = make(&h, &p); w.last_lba = w.first_lba;
	assert(!take(&w, &h, &p, first, 1, 4096, 11000, 10500, 1, 1));
	w = make(&h, &p); w.first_lba = 3903743;
	assert(!take(&w, &h, &p, 3903743, 1, 4096, 11000, 10500, 1, 1));

	/* 4 MiB is the maximum request; two 4 MiB requests complete a small window. */
	w = make(&h, &p); w.first_lba = first; w.last_lba = first + 2048;
	assert(take(&w, &h, &p, first, 1024, 4 << 20, 11000, 10500, 1, 1));
	assert(w.armed && w.accepted_bytes == (4U << 20));
	assert(take(&w, &h, &p, first + 1024, 1024, 4 << 20, 11000, 10500, 1, 1));
	assert(!w.armed && w.completed && w.accepted_bytes == (8U << 20));
	assert(!take(&w, &h, &p, first, 1, 4096, 11000, 10500, 1, 1));

	/* Filling the range with fewer bytes than span is impossible. */
	w = make(&h, &p); w.first_lba = first; w.last_lba = first + 1;
	assert(!take(&w, &h, &p, first, 2, 2 * 4096, 11000, 10500, 1, 1));
	assert(!take(&w, &h, &p, first, 1, 4096, 11000, 10500, 1, 1));
	puts("PASS bounded multi-request progress, range, size, thermal deadlines, refusal latch and completion");
	return 0;
}
