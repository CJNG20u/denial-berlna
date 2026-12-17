// Virtual Red Hat PCI UFS only, linked into a throwaway QEMU initramfs.
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/fs.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <scsi/sg.h>

static unsigned char data[8192] __attribute__((aligned(4096)));
static int attempt(int fd, long block, size_t count, int allow)
{
	ssize_t n = pwrite(fd, data, count, block * 4096);
	printf("P10 virtual %ld %zu %zd\n", block, count, n);
	return allow ? n == (ssize_t)count : n == -1;
}

int main(void)
{
	int passed = 0;
	memset(data, 0x5a, sizeof data);
	for (char d = 'a'; d <= 'b'; d++) {
		char path[128], real[4096];
		snprintf(path, sizeof path, "/sys/class/block/sd%c", d);
		if (!realpath(path, real) || !strstr(real, "/pci0000:00/"))
			return 1;
		printf("P10 %s\n", real);
		snprintf(path, sizeof path, "/dev/sd%c", d);
		int fd = open(path, O_DIRECT | O_RDWR | O_EXCL | O_NOFOLLOW);
		uint64_t size;
		int sector;
		if (fd < 0 || ioctl(fd, BLKGETSIZE64, &size) || size != 253361127424ULL ||
		    ioctl(fd, BLKSSZGET, &sector) || sector != 4096)
			return 2;
		if (strstr(real, ":0:0:4/block/")) {
			if (!attempt(fd, 3903744, 4096, 1) || !attempt(fd, 61855738, 4096, 1) ||
			    !attempt(fd, 3903743, 4096, 0) || !attempt(fd, 61855739, 4096, 0) ||
			    !attempt(fd, 3903743, 8192, 0) || !attempt(fd, 61855738, 8192, 0))
				return 3;
			unsigned char flush[10] = {0x35};
			sg_io_hdr_t hdr = {.interface_id='S', .dxfer_direction=SG_DXFER_NONE,
				.cmdp=flush, .cmd_len=10, .timeout=3000};
			if (ioctl(fd, SG_IO, &hdr) || hdr.info != SG_INFO_OK)
				return 4;
			puts("P10 FLUSH");
			passed |= 1;
		} else if (strstr(real, ":0:0:0/block/") && attempt(fd, 3903744, 4096, 0))
			passed |= 2;
		close(fd);
	}
	return passed != 3;
}
