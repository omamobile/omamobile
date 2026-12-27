// SPDX-License-Identifier: MIT
// reboot-to: reboot with a reason ABL reads from PMK8550 SDAM (nvmem-reboot-mode).
// "reboot-to bootloader" issues LINUX_REBOOT_CMD_RESTART2 without requiring libc.

#define __NR_write 64
#define __NR_sync 81
#define __NR_reboot 142
#define __NR_exit_group 94

#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART2 0xA1B2C3D4

static long scall(long n, long a, long b, long c, long d)
{
	register long x8 __asm__("x8") = n;
	register long x0 __asm__("x0") = a;
	register long x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c;
	register long x3 __asm__("x3") = d;

	__asm__ volatile("svc #0"
			 : "+r"(x0)
			 : "r"(x1), "r"(x2), "r"(x3), "r"(x8)
			 : "memory");
	return x0;
}

/* Top-level asm entry avoids any compiler prologue (GCC ignores
 * __attribute__((naked)) on aarch64). Linux puts argc at [sp] and argv at sp+8.
 */
__asm__(
	".global _start\n"
	".type _start, %function\n"
	"_start:\n"
	"\tldr x0, [sp]\n"
	"\tadd x1, sp, #8\n"
	"\tb go\n"
	".size _start, .-_start\n");

static const char usage[] = "usage: reboot-to [REASON]\n"
			    "Reboot with REASON (default: bootloader), e.g. bootloader or recovery.\n";

static int same(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a == *b;
}

void go(long argc, char **argv)
{
	const char *reason = "bootloader";

	if (argc > 1 && argv[1] && argv[1][0])
		reason = argv[1];

	if (reason[0] == '-') {
		scall(__NR_write, 1, (long)usage, sizeof(usage) - 1, 0);
		scall(__NR_exit_group, same(reason, "-h") || same(reason, "--help") ? 0 : 2, 0, 0, 0);
	}

	scall(__NR_sync, 0, 0, 0, 0);
	scall(__NR_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
	      LINUX_REBOOT_CMD_RESTART2, (long)reason);
	scall(__NR_exit_group, 1, 0, 0, 0);
	for (;;)
		;
}
