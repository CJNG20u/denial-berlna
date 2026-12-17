/* SPDX-License-Identifier: GPL-2.0-only */
/* Host-only discovery experiment. Numeric wire values are checked against
 * the pinned kernel at compile time. No general passthrough or ordinary power commands. */
static inline int berlna_discovery_cdb(unsigned int opcode, unsigned int action,
				      unsigned int len, int data_in, int no_data)
{
	if (opcode == 0) /* TEST UNIT READY */
		return len == 6 && no_data;
	if (!data_in)
		return 0;
	switch (opcode) {
	case 0x03: /* REQUEST SENSE */
	case 0x08: /* READ(6) */
	case 0x12: /* INQUIRY */
	case 0x1a: /* MODE SENSE(6) */
		return len == 6;
	case 0x25: /* READ CAPACITY(10) */
	case 0x28: /* READ(10) */
	case 0x5a: /* MODE SENSE(10) */
		return len == 10;
	case 0xa0: /* REPORT LUNS */
	case 0xa8: /* READ(12) */
		return len == 12;
	case 0x88: /* READ(16) */
		return len == 16;
	case 0x9e: /* SERVICE ACTION IN(16), READ CAPACITY only */
		return len == 16 && action == 0x10;
	default:
		return 0;
	}
}

static inline int berlna_discovery_query(unsigned int opcode, unsigned int idn,
					unsigned int index, unsigned int selector)
{
	/* Read descriptor/attribute/flag, or request device initialization. */
	return opcode == 1 || opcode == 3 || opcode == 5 ||
	       (opcode == 6 && idn == 1 && !index && !selector);
}

/* ufshcd_execute_start_stop() on the device WLUN at final shutdown only. */
static inline int berlna_powerdown(const unsigned char *cdb, unsigned int len,
				  int no_data, int empty, int wlun, int shutdown,
				  int pm_active, int pm_request)
{
	return len == 6 && no_data && empty && wlun && shutdown &&
	       pm_active && pm_request && cdb[0] == 0x1b && !cdb[1] &&
	       !cdb[2] && !cdb[3] && cdb[4] == 0x30 && !cdb[5];
}
