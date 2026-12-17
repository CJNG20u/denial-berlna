// Pure memory fixtures. No block devices, syscalls or command transport.
#include <assert.h>
#include <stdio.h>
#include "../tools/standalone/write-window.h"

static void encode(uint8_t *p, unsigned int len, uint64_t value)
{
	while (len) {
		p[--len] = value;
		value >>= 8;
	}
}

int main(void)
{
	struct media_binding m = {253361127424ULL, 4096, 4, 1};
	const uint64_t starts[] = {0, 1, 3903743, 3903744, 3903745, 61855737,
				   61855738, 61855739, 61855743, UINT32_MAX, UINT64_MAX};
	const unsigned int counts[] = {0, 1, 2, 8, 65535, 57951995, UINT32_MAX};
	for (int wide = 0; wide < 2; wide++) {
		unsigned int len = wide ? 16 : 10, opcode = wide ? 0x8a : 0x2a;
		uint8_t cmd[16] = {0};
		cmd[0] = opcode;
		for (unsigned i = 0; i < sizeof(starts)/sizeof(*starts); i++) {
			for (unsigned j = 0; j < sizeof(counts)/sizeof(*counts); j++) {
				uint64_t lba = starts[i], n = counts[j];
				if (!wide && (lba > UINT32_MAX || n > UINT16_MAX))
					continue;
				encode(cmd+2, wide ? 8 : 4, lba);
				encode(cmd+(wide ? 10 : 7), wide ? 4 : 2, n);
				int ok = lba >= 3903744 && lba <= 61855738 && n && lba+n-1 <= 61855738;
				assert(userdata_transfer(&m, cmd, len, 1, n*4096) == ok);
				assert(!userdata_transfer(&m, cmd, len, 1, n*4096+1));
				assert(!userdata_transfer(&m, cmd, len, 0, n*4096));
			}
		}
		encode(cmd+2, wide ? 8 : 4, 3903744);
		encode(cmd+(wide ? 10 : 7), wide ? 4 : 2, 1);
		for (unsigned i = 0; i < 256; i++) {
			cmd[0] = i;
			assert(userdata_transfer(&m, cmd, len, 1, 4096) == (i == opcode));
			cmd[0] = opcode;
			cmd[1] = i;
			assert(userdata_transfer(&m, cmd, len, 1, 4096) == (i == 0 || i == 8));
			cmd[1] = 0;
			m.lun = i;
			assert(userdata_transfer(&m, cmd, len, 1, 4096) == (i == 4));
			m.lun = 4;
		}
		m.live_match = 0;
		assert(!userdata_transfer(&m, cmd, len, 1, 4096));
		m.live_match = 1;
		m.block_size = 512;
		assert(!userdata_transfer(&m, cmd, len, 1, 4096));
		m.block_size = 4096;
		m.capacity_bytes++;
		assert(!userdata_transfer(&m, cmd, len, 1, 4096));
		m.capacity_bytes--;
	}
	puts("PASS offline userdata window, adjacent super and GPT, overflow, opcode and LUN isolation");
}
