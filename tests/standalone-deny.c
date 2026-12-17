// Adversarial direct I/O on the disposable virtual PCI UFS disk only.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <unistd.h>
#include <limits.h>
int main(int argc, char **argv)
{
	static unsigned char buf[4096] __attribute__((aligned(4096)));
	char sys[128], path[PATH_MAX];
	if (argc != 3 || strncmp(argv[1], "/dev/sd", 7) || strchr(argv[1]+5, '/'))
		return __LINE__;
	snprintf(sys, sizeof sys, "/sys/class/block/%s", argv[1]+5);
	if (!realpath(sys, path) || !strstr(path, "/pci0000:00/") || !strstr(path, ":0:0:4/block/"))
		return __LINE__;
	int fd = open(argv[1], O_DIRECT | O_RDWR | O_EXCL | O_NOFOLLOW);
	memset(buf, 0x5a, sizeof buf);
	if (fd < 0 || pwrite(fd, buf, sizeof buf, 4096L*atol(argv[2])) != -1)
		return __LINE__;
	int failure = errno;
	printf("P10 denied errno=%d\n", failure);
	return failure != EIO && failure != EACCES && failure != EROFS && failure != EILSEQ && failure != EREMOTEIO;
}
