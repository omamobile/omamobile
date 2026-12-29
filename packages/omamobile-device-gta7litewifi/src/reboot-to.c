// SPDX-License-Identifier: MIT
// reboot-to: reboot with a reason string via LINUX_REBOOT_CMD_RESTART2
// (busybox reboot cannot pass a reason).
//
// On gta7litewifi, Samsung LK repeats the last boot mode kept in the `para`
// partition unless a kernel reboot-mode hook writes a magic word (0x1234567N:
// 0 boot, 1 Download mode, 4 recovery) into on-chip SRAM before the warm
// reset. Without a reboot-mode hook in the running kernel, LK ignores the
// reason string and reboots into the previous mode.
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>

/* From <linux/reboot.h> (stable ABI); musl's sysroot has no kernel headers */
#define LINUX_REBOOT_MAGIC1		0xfee1dead
#define LINUX_REBOOT_MAGIC2		672274793
#define LINUX_REBOOT_CMD_RESTART2	0xA1B2C3D4

/*
 * Kept for parity with the shared omamobile reboot-to helper: when a device's
 * modem bring-up marker exists for the current boot, this writes a deliberate-
 * restart note before bypassing systemd shutdown. gta7litewifi is Wi-Fi-only
 * (no modem markers), so note_deliberate_restart() returns without writing.
 */
#ifndef NOTE_DIR
#define NOTE_DIR "/var/lib/omamobile"
#endif
#define NOTE NOTE_DIR "/deliberate-restart"

static int marker_names_boot(const char *path, const char *id)
{
	char buf[512], want[80];
	FILE *f = fopen(path, "r");
	size_t n;
	char *p;

	if (!f)
		return 0;
	n = fread(buf, 1, sizeof(buf) - 1, f);
	fclose(f);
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

	/* An option is never a reason: "--help" or a typo prints the usage and
	 * reboots nothing, before the note below, so it writes nothing either.
	 * write(), not the printf family (see marker_names_boot). */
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
