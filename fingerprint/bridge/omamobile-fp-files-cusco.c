// SPDX-License-Identifier: MIT
/*
 * omamobile-fp-files-cusco: the file services cusco's fingerprint trusted app
 * asks for (it keeps its templates and calibration as files), in place of the
 * vendor's qseecomd.
 *
 * qseecomd also serves RPMB and SSD, whose writes can't be undone. This
 * starts only the two file listeners of the vendor's libdrmfs.so, 0xa (file
 * system) and 0x7000 (GlobalPlatform storage), inside the chroot, where every
 * path is a private copy. Any other listener is refused here, and again by
 * the kernel (qcom_qseecom_compat's listener_allowlist and allow_rpmb=N).
 *
 *   omamobile-fp-files-cusco READY_FILE
 *
 * READY_FILE is created once both listeners are registered.
 */

#include "../bionic-min.h"

typedef struct {
	void (**preinit_array)(void);
	void (**init_array)(void);
	void (**fini_array)(void);
	size_t preinit_array_count;
	size_t init_array_count;
	size_t fini_array_count;
} structors_array_t;

extern void __libc_init(void *raw_args, void (*onexit)(void),
			int (*slingshot)(int, char **, char **),
			structors_array_t const *const structors)
	__attribute__((noreturn));
int main(int argc, char **argv);

static const structors_array_t structors;

__attribute__((used, noreturn)) void omamobile_start_main(void *raw_args)
{
	__libc_init(raw_args, NULL, (int (*)(int, char **, char **))main, &structors);
}

__asm__(".text\n"
	".global _start\n"
	".type _start, %function\n"
	"_start:\n"
	"	mov x0, sp\n"
	"	b omamobile_start_main\n");

#define FS_LISTENER	0xa
#define GPFS_LISTENER	0x7000

static int registered;

/*
 * libdrmfs finds this one before libQSEEComAPI's: the program's symbols come
 * first. It keeps the listeners to the two above and counts them.
 */
int QSEECom_register_listener(void **handle, uint32_t id, uint32_t size, uint32_t flags)
{
	int (*real)(void **, uint32_t, uint32_t, uint32_t);
	void *dl = dlopen("libQSEEComAPI.so", RTLD_NOW);
	int ret = -1;

	real = dl ? dlsym(dl, "QSEECom_register_listener") : NULL;
	if (real && (id == FS_LISTENER || id == GPFS_LISTENER))
		ret = real(handle, id, size, flags);
	dprintf(STDERR_FILENO, "listener 0x%x: %d\n", id, ret);
	if (!ret)
		__atomic_add_fetch(&registered, 1, __ATOMIC_SEQ_CST);
	return ret;
}

/* libdrmfs runs shell commands to make directories; there is no shell here */
int system(const char *command)
{
	(void)command;
	return -1;
}

int main(int argc, char **argv)
{
	void *dl = dlopen("libdrmfs.so", RTLD_NOW);
	int (*fs)(unsigned int), (*gpfs)(unsigned int);
	int fd;

	if (argc != 2 || !dl) {
		dprintf(STDERR_FILENO, "libdrmfs.so: %s\n", dl ? "no READY_FILE given" : dlerror());
		return 1;
	}
	fs = dlsym(dl, "fs_start");
	gpfs = dlsym(dl, "gpfs_start");
	if (!fs || !gpfs || fs(FS_LISTENER) || gpfs(GPFS_LISTENER)) {
		dprintf(STDERR_FILENO, "libdrmfs.so did not start\n");
		return 1;
	}
	for (fd = 0; fd < 50 && __atomic_load_n(&registered, __ATOMIC_SEQ_CST) < 2; fd++)
		usleep(100000);
	if (__atomic_load_n(&registered, __ATOMIC_SEQ_CST) != 2) {
		dprintf(STDERR_FILENO, "the file listeners did not register\n");
		return 1;
	}
	fd = open(argv[1], O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
	if (fd < 0)
		return 1;
	close(fd);
	for (;;)
		pause();
}
