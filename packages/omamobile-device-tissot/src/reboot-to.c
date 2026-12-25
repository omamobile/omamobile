// SPDX-License-Identifier: MIT
// reboot-to: reboot with a reason the bootloader understands,
// e.g. "reboot-to bootloader" lands in fastboot.
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

/* From <linux/reboot.h> (stable ABI); musl's sysroot has no kernel headers */
#define LINUX_REBOOT_MAGIC1		0xfee1dead
#define LINUX_REBOOT_MAGIC2		672274793
#define LINUX_REBOOT_CMD_RESTART2	0xA1B2C3D4

#ifndef NOTE_DIR
#define NOTE_DIR "/var/lib/omamobile"
#endif
#define NOTE NOTE_DIR "/deliberate-restart"

static int marker_names_boot(const char *path, const char *id)
{
	char buf[256], want[80], *p;
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return 0;
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n <= 0)
		return 0;
	buf[n] = '\0';
	/* No printf family here: the initramfs links this file against musl
	 * without compiler builtins, and musl's vfprintf needs them. */
	strcpy(want, "boot ");
	strcat(want, id);
	for (p = strstr(buf, want); p; p = strstr(p + 1, want)) {
		char end = p[strlen(want)];

		if (end == '\n' || end == '\0')
			return 1;
	}
	return 0;
}

static void note_deliberate_restart(void)
{
	char id[64];
	FILE *f = fopen("/proc/sys/kernel/random/boot_id", "r");
	int fd, dir;

	if (!f)
		return;
	if (!fgets(id, sizeof(id), f)) {
		fclose(f);
		return;
	}
	fclose(f);
	id[strcspn(id, "\n")] = '\0';
	if (!marker_names_boot(NOTE_DIR "/modem-up", id) &&
	    !marker_names_boot(NOTE_DIR "/modem-bringup-started", id))
		return;
	strcat(id, "\n");
	fd = open(NOTE ".new", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return;
	if (write(fd, id, strlen(id)) != (ssize_t)strlen(id) || fsync(fd)) {
		close(fd);
		unlink(NOTE ".new");
		return;
	}
	close(fd);
	if (rename(NOTE ".new", NOTE))
		return;
	dir = open(NOTE_DIR, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (dir >= 0) {
		fsync(dir);
		close(dir);
	}
}

int main(int argc, char **argv)
{
	const char *reason = argc > 1 ? argv[1] : "bootloader";

	if (reason[0] == '-') {
		static const char usage[] =
			"usage: reboot-to [REASON]\n"
			"Reboot with REASON (default: bootloader), e.g. bootloader or recovery.\n";
		ssize_t written = write(STDOUT_FILENO, usage, sizeof(usage) - 1);

		(void)written;
		return strcmp(reason, "-h") && strcmp(reason, "--help") ? 2 : 0;
	}

	note_deliberate_restart();
	sync();
	syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
		LINUX_REBOOT_CMD_RESTART2, reason);
	perror("reboot");
	return 1;
}
