/* SPDX-License-Identifier: MIT */
/*
 * Minimal aarch64 Android bionic ABI declarations so r8q's fingerprint shim
 * and bridge compile directly with the repo's pinned Android clang + lld
 * against the extracted bionic libc.so / libdl.so, without requiring an NDK.
 */
#ifndef OMAMOBILE_BIONIC_MIN_H
#define OMAMOBILE_BIONIC_MIN_H

#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef long ssize_t;
typedef long off_t;
typedef int pid_t;
typedef unsigned int uid_t;
typedef unsigned int gid_t;
typedef unsigned int mode_t;
typedef unsigned int socklen_t;
typedef long time_t;
typedef long suseconds_t;
typedef unsigned int useconds_t;
typedef uint64_t dev_t;
typedef uint64_t ino_t;
typedef uint32_t nlink_t;
typedef int64_t blksize_t;
typedef int64_t blkcnt_t;

#define STDIN_FILENO	0
#define STDOUT_FILENO	1
#define STDERR_FILENO	2

#define PATH_MAX	4096

/* open() flags (arm64 asm-generic) */
#define O_RDONLY	00000000
#define O_WRONLY	00000001
#define O_RDWR		00000002
#define O_CREAT		00000100
#define O_TRUNC		00001000
#define O_NONBLOCK	00004000
#define O_CLOEXEC	02000000

#define F_OK		0
#define R_OK		4

/* errno (arm64 asm-generic) */
extern int *__errno(void);
#define errno		(*__errno())
#define EPERM		1
#define ENOENT		2
#define EINTR		4
#define EIO		5
#define EBADF		9
#define EAGAIN		11
#define ENOMEM		12
#define EACCES		13
#define EFAULT		14
#define EBUSY		16
#define EEXIST		17
#define EINVAL		22
#define EPIPE		32
#define ENOSYS		38
#define ETIMEDOUT	110

/* dlfcn (Android bionic aarch64) */
#define RTLD_LAZY	0x00001
#define RTLD_NOW	0x00002
#define RTLD_GLOBAL	0x00100
#define RTLD_NEXT	((void *)-1)

void *dlopen(const char *filename, int flag);
void *dlsym(void *handle, const char *symbol);
int dlclose(void *handle);
char *dlerror(void);

/* time */
#define CLOCK_REALTIME	0
#define CLOCK_MONOTONIC	1

struct timespec {
	time_t tv_sec;
	long tv_nsec;
};

int clock_gettime(int clk_id, struct timespec *tp);
int usleep(useconds_t usec);
unsigned int sleep(unsigned int seconds);
time_t time(time_t *tloc);

/* stat (arm64 asm-generic / bionic 64-bit) */
struct stat {
	dev_t st_dev;
	ino_t st_ino;
	mode_t st_mode;
	nlink_t st_nlink;
	uid_t st_uid;
	gid_t st_gid;
	dev_t st_rdev;
	unsigned long __pad1;
	off_t st_size;
	int st_blksize;
	int __pad2;
	blkcnt_t st_blocks;
	struct timespec st_atim;
	struct timespec st_mtim;
	struct timespec st_ctim;
	unsigned int __unused4;
	unsigned int __unused5;
};

#define S_ISREG(m)	(((m) & 0170000) == 0100000)

int stat(const char *path, struct stat *buf);
int fstat(int fd, struct stat *buf);
int chmod(const char *path, mode_t mode);
int mkdir(const char *path, mode_t mode);
mode_t umask(mode_t mask);

/* dirent (arm64 bionic) */
typedef struct DIR DIR;
struct dirent {
	uint64_t d_ino;
	int64_t d_off;
	uint16_t d_reclen;
	uint8_t d_type;
	char d_name[256];
};

DIR *opendir(const char *name);
struct dirent *readdir(DIR *dirp);
int closedir(DIR *dirp);

/* pthread (arm64 bionic: 40 bytes, all-zero initializer) */
typedef struct {
	int32_t __private[10];
} pthread_mutex_t;
#define PTHREAD_MUTEX_INITIALIZER	{ { 0 } }

int pthread_mutex_lock(pthread_mutex_t *mutex);
int pthread_mutex_unlock(pthread_mutex_t *mutex);

/* poll */
struct pollfd {
	int fd;
	short events;
	short revents;
};
#define POLLIN		0x0001
#define POLLERR		0x0008
#define POLLHUP		0x0010

int poll(struct pollfd *fds, unsigned long nfds, int timeout);

/* sockets */
#define AF_UNIX		1
#define SOCK_STREAM	1
#define SOCK_NONBLOCK	00004000
#define SOCK_CLOEXEC	02000000

struct sockaddr {
	uint16_t sa_family;
	char sa_data[14];
};
struct sockaddr_un {
	uint16_t sun_family;
	char sun_path[108];
};

int socket(int domain, int type, int protocol);
int bind(int sockfd, const struct sockaddr *addr, socklen_t addrlen);
int listen(int sockfd, int backlog);
int accept4(int sockfd, struct sockaddr *addr, socklen_t *addrlen, int flags);
int pipe2(int pipefd[2], int flags);

/* signals */
#define SIGHUP		1
#define SIGINT		2
#define SIGILL		4
#define SIGABRT		6
#define SIGBUS		7
#define SIGFPE		8
#define SIGSEGV		11
#define SIGPIPE		13
#define SIGALRM		14
#define SIGTERM		15
#define SIG_IGN		((void (*)(int))1)

void (*signal(int signum, void (*handler)(int)))(int);

/* linux input (arm64 64-bit) */
struct input_event {
	int64_t tv_sec;
	int64_t tv_usec;
	uint16_t type;
	uint16_t code;
	int32_t value;
};
struct input_absinfo {
	int32_t value;
	int32_t minimum;
	int32_t maximum;
	int32_t fuzz;
	int32_t flat;
	int32_t resolution;
};
#define EV_SYN			0x00
#define EV_ABS			0x03
#define SYN_REPORT		0
#define SYN_DROPPED		3
#define ABS_MT_SLOT		0x2f
#define ABS_MT_POSITION_X	0x35
#define ABS_MT_POSITION_Y	0x36
#define ABS_MT_TRACKING_ID	0x39
#define EVIOCGABS(abs)		(0x80184540U + (unsigned int)(abs))

/* standard libc */
int open(const char *pathname, int flags, ...);
ssize_t read(int fd, void *buf, size_t count);
ssize_t write(int fd, const void *buf, size_t count);
int close(int fd);
int fsync(int fd);
int access(const char *pathname, int mode);
int unlink(const char *pathname);
int rename(const char *oldpath, const char *newpath);
int ioctl(int fd, int request, ...);
pid_t getpid(void);
pid_t gettid(void);
int pause(void);
unsigned int alarm(unsigned int seconds);
void abort(void) __attribute__((noreturn));
void _exit(int status) __attribute__((noreturn));

void *malloc(size_t size);
void *calloc(size_t nmemb, size_t size);
void free(void *ptr);
char *getenv(const char *name);
int atoi(const char *nptr);
long strtol(const char *nptr, char **endptr, int base);
unsigned long long strtoull(const char *nptr, char **endptr, int base);

void *memset(void *s, int c, size_t n);
void *memcpy(void *dest, const void *src, size_t n);
void *memmove(void *dest, const void *src, size_t n);
size_t strlen(const char *s);
int strcmp(const char *s1, const char *s2);
int strncmp(const char *s1, const char *s2, size_t n);
char *strchr(const char *s, int c);
char *strcpy(char *dest, const char *src);
char *strstr(const char *haystack, const char *needle);
char *strdup(const char *s);

int snprintf(char *str, size_t size, const char *format, ...);
int vsnprintf(char *str, size_t size, const char *format, va_list ap);
int dprintf(int fd, const char *format, ...);

#endif /* OMAMOBILE_BIONIC_MIN_H */
