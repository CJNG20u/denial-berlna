/* SPDX-License-Identifier: GPL-2.0-only */
/* Trusted thermal heartbeat and host-visible guard rows for physical install. */
#define _GNU_SOURCE
#include "physical-abi.h"
#include "physical-gate.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

struct sample {
	char name[64];
	int value;
	int seen;
};

static const char *zones[] = {
	"xo-thermal", "quiet-thermal", "sdm-skin-thermal", "chg-skin-thermal",
	"pm7325-thermal", "qcom-battmgr-bat", "gpuss0-thermal", "gpuss1-thermal"
};

static int read_text(const char *path, char *buf, size_t size)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
	ssize_t n = fd < 0 ? -1 : read(fd, buf, size - 1);
	if (fd >= 0)
		close(fd);
	if (n <= 0 || (size_t)n >= size)
		return -1;
	buf[n] = 0;
	while (n && (buf[n - 1] == '\n' || buf[n - 1] == '\r'))
		buf[--n] = 0;
	return 0;
}

static int scan(int values[8])
{
	DIR *d = opendir("/sys/class/thermal");
	if (!d)
		return -1;
	for (int i = 0; i < 8; i++)
		values[i] = -1;
	struct dirent *ent;
	while ((ent = readdir(d))) {
		if (strncmp(ent->d_name, "thermal_zone", 12))
			continue;
		char path[512], type[64], temp[64];
		snprintf(path, sizeof(path), "/sys/class/thermal/%s/type", ent->d_name);
		if (read_text(path, type, sizeof(type)))
			continue;
		snprintf(path, sizeof(path), "/sys/class/thermal/%s/temp", ent->d_name);
		if (read_text(path, temp, sizeof(temp)))
			continue;
		char *end;
		long value = strtol(temp, &end, 10);
		if (end == temp || *end)
			continue;
		for (int i = 0; i < 8; i++) {
			if (!strcmp(type, zones[i])) {
				if (values[i] != -1)
					values[i] = -1;
				else
					values[i] = (int)value;
			}
		}
	}
	closedir(d);
	for (int i = 0; i < 8; i++)
		if (values[i] <= 0)
			return -1;
	return 0;
}

int main(void)
{
	int fd = open("/dev/berlna_physical", O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		fprintf(stderr, "P10 GUARD refused device\n");
		return 1;
	}
	int first = 1;
	for (;;) {
		int v[8];
		if (scan(v)) {
			fprintf(stderr, "P10 GUARD refused zones\n");
			close(fd);
			return 1;
		}
		struct berlna_physical_thermal t = {
			.version = BERLNA_PHYSICAL_ABI_VERSION,
			.xo = v[0], .quiet = v[1], .sdm_skin = v[2],
			.chg_skin = v[3], .pm7325 = v[4], .batt = v[5],
			.gpuss0 = v[6], .gpuss1 = v[7],
		};
		memcpy(t.gate_token, BERLNA_PHYSICAL_GATE_TOKEN,
		       BERLNA_PHYSICAL_GATE_LEN);
		if (ioctl(fd, BERLNA_PHYSICAL_IOC_THERMAL, &t)) {
			fprintf(stderr, "P10 GUARD refused thermal\n");
			close(fd);
			return 1;
		}
		FILE *upf = fopen("/proc/uptime", "r");
		double up = 0;
		if (upf) {
			fscanf(upf, "%lf", &up);
			fclose(upf);
		}
		printf("P10 GUARD %s %.2f xo-thermal=%d quiet-thermal=%d "
		       "sdm-skin-thermal=%d chg-skin-thermal=%d "
		       "pm7325-thermal=%d qcom-battmgr-bat=%d "
		       "gpuss0-thermal=%d gpuss1-thermal=%d\n",
		       first ? "entry" : "running", up, v[0], v[1], v[2], v[3],
		       v[4], v[5], v[6], v[7]);
		fflush(stdout);
		first = 0;
		sleep(1);
	}
}
