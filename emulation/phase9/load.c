// SPDX-License-Identifier: GPL-2.0-only
// QEMU fixture. PID 1 has already copied and verified these files in RAM.
#include <fcntl.h>
#include <linux/reboot.h>
#include <stdio.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(void)
{
	const char args[] = "console=ttyAMA0 rdinit=/init panic=-1 quiet p9.second=1";
	int kernel = open("/Image", O_RDONLY | O_NOFOLLOW);
	int ramdisk = open("/second.gz", O_RDONLY | O_NOFOLLOW);

	if (kernel < 0 || ramdisk < 0) {
		perror("open");
		return 1;
	}
	if (syscall(SYS_kexec_file_load, kernel, ramdisk, sizeof(args), args, 0UL)) {
		perror("kexec_file_load");
		return 1;
	}
	close(kernel);
	close(ramdisk);
	sync();
	if (reboot(LINUX_REBOOT_CMD_KEXEC)) {
		perror("kexec reboot");
		return 1;
	}
	return 1;
}
