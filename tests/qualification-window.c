#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include "../tools/standalone/qualification-window.h"

int main(void)
{
	int h, p;
	for (int i = 0; i <= 15; i++) {
		struct qualification_window w = {&h, &p, 8, 3, 10000, 3903744, 1, {0}};
		uint64_t block = 3903744;
		if (i == 10) block = w.lba = 3903743;
		if (i == 11) block = w.lba = 61855739;
		if (i == 12) block = w.lba = 61855738;
		if (i == 13) block++;
		if (i == 14) w.armed = 0;
		int accepted = qualification_take(&w, i == 1 ? &p : &h,
			i == 2 ? &h : &p, i == 3 ? 9 : 8, i == 4 ? 4 : 3,
			i == 5 ? 13000 : i == 6 ? 9999 : 11000,
			i == 7 ? 8000 : i == 8 ? 11001 : 10500, block, i != 9, i != 15);
		assert(accepted == (i == 0 || i == 12));
		assert(!qualification_take(&w, &h, &p, 8, 3, 11000, 10500, w.lba, 1, 1));
	}
	puts("PASS one-shot, reset, rebind, deadline, stale telemetry, request mismatch and adjacent-LBA refusals");
}
