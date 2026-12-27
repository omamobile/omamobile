// SPDX-License-Identifier: MIT
// tpu-svcwait: wait until binder services are registered, as init's
// "wait_for_service" would, so the Edge TPU chain starts each service once the
// one before it answers instead of after a fixed sleep.
//
//   tpu-svcwait TIMEOUT_MS NAME...
//
// Polls AServiceManager_checkService(NAME) every 20 ms for each NAME in turn;
// exits 0 once all are registered, 1 on timeout, 2 on usage or load errors.
// Which service manager it asks follows the libbinder the library path picks,
// as for the services themselves: the vendor copy (/vendor/lib64 first) talks
// to /dev/vndbinder, the system copy to /dev/binder. A service manager that is
// not up yet is waited for the same way (libbinder retries the context object).
// The name "manager" is the service manager itself.
//
// Freestanding, like the server: built with clang alone (bionic/Makefile).
typedef unsigned long size_t;
typedef struct AIBinder AIBinder;
struct timespec { long tv_sec, tv_nsec; };

extern void __libc_init(void *, void *, int (*)(int, char **, char **), void *);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
extern long atol(const char *);
extern int clock_gettime(int, struct timespec *);
extern int nanosleep(const struct timespec *, struct timespec *);
extern long write(int, const void *, size_t);

#define RTLD_NOW 2
#define CLOCK_MONOTONIC 1

// bionic's crt is not in the vendor chroot; __libc_init does its job.
struct structors_array {
	void (**preinit_array)(void);
	size_t preinit_array_size;
	void (**init_array)(void);
	size_t init_array_size;
	void (**fini_array)(void);
	size_t fini_array_size;
};
struct structors_array structors;
int main(int argc, char **argv);

__attribute__((naked)) void _start(void)
{
	__asm__ volatile(
		"mov x0, sp\n"
		"mov x1, xzr\n"
		"adrp x2, main\n"
		"add x2, x2, :lo12:main\n"
		"adrp x3, structors\n"
		"add x3, x3, :lo12:structors\n"
		"bl __libc_init\n");
}

// say("a", "b", ...): the strings, then a newline, on stderr
static void say(const char *a, const char *b)
{
	const char *s[] = { "tpu-svcwait: ", a, b, "\n" };

	for (int i = 0; i < 4; i++) {
		size_t n = 0;

		if (!s[i])
			continue;
		while (s[i][n])
			n++;
		write(2, s[i], n);
	}
}

static long now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
}

int main(int argc, char **argv)
{
	AIBinder *(*check)(const char *);
	void (*dec)(AIBinder *);
	struct timespec tick = { 0, 20 * 1000000L };
	long deadline;
	void *ndk;
	int i;

	if (argc < 3) {
		say("usage: tpu-svcwait TIMEOUT_MS NAME...", 0);
		return 2;
	}
	ndk = dlopen("libbinder_ndk.so", RTLD_NOW);
	if (!ndk) {
		say(dlerror(), 0);
		return 2;
	}
	check = (AIBinder *(*)(const char *))dlsym(ndk, "AServiceManager_checkService");
	dec = (void (*)(AIBinder *))dlsym(ndk, "AIBinder_decStrong");
	if (!check || !dec) {
		say("libbinder_ndk lacks checkService", 0);
		return 2;
	}
	deadline = now_ms() + atol(argv[1]);
	for (i = 2; i < argc; i++) {
		AIBinder *b;

		while (!(b = check(argv[i]))) {
			if (now_ms() > deadline) {
				say(argv[i], " not registered");
				return 1;
			}
			nanosleep(&tick, 0);
		}
		dec(b);
	}
	return 0;
}
