// SPDX-License-Identifier: MIT
/*
 * omamobile-fp-shim-r8q: LD_PRELOAD library for the Android binaries in the
 * Samsung Galaxy S20 FE (r8q, SM8250) fingerprint / QSEE chroot.
 *
 * Bridges Android userspace expectations to mainline Linux 7.3 without
 * Android init, logd, SELinux, legacy /dev/ion, or downstream UFS ioctls:
 *
 *  - liblog: routes __android_log_* to stderr (systemd journal).
 *  - properties: file-backed directory at OMAMOBILE_FP_PROPS
 *    (default /dev/__omamobile_props__).
 *  - libion: maps ion_open / ion_alloc_fd / ion_close to mainline Linux
 *    DMA-BUF heap /dev/dma_heap/default_cma_region (physically contiguous CMA).
 *  - UFS_IOCTL_QUERY (0x5388): answers librpmb.so's three read-descriptor
 *    queries (DEVICE, GEOMETRY, RPMB UNIT) from mainline UFS sysfs so
 *    librpmb.so proceeds to standard SCSI SG_IO (0x2285) on the RPMB LUN.
 *  - SELinux / wake locks: permissive stubs (chroot is the trust boundary).
 *  - OMAMOBILE_FP_KEEP_ROOT=1: no-ops setuid/setgid/capset for qseecomd
 *    inside the private mount namespace so it retains access to /dev/sg*
 *    and /dev/qseecom without Android capability configuration.
 */

#include "../bionic-min.h"

#define EXPORT __attribute__((visibility("default")))

#define PROP_NAME_MAX	256
#define PROP_VALUE_MAX	92
#define FIXED_CONTEXT	"u:r:omamobile_fp:s0"

static const char *props_dir(void)
{
	const char *d = getenv("OMAMOBILE_FP_PROPS");

	return d && *d ? d : "/dev/__omamobile_props__";
}

/* ------------------------------------------------------------------ */
/* logging                                                             */

static int log_min_prio = -1;

static int min_prio(void)
{
	if (log_min_prio < 0) {
		const char *s = getenv("OMAMOBILE_FP_LOGLEVEL");

		log_min_prio = s && *s ? atoi(s) : 3;
	}
	return log_min_prio;
}

static void log_line(int prio, const char *tag, const char *msg)
{
	static const char letters[] = "??VDIWEFS";
	char c = prio >= 0 && prio < (int)sizeof(letters) - 1 ? letters[prio] : '?';

	if (prio < min_prio())
		return;
	dprintf(STDERR_FILENO, "%c %s[%d]: %s\n", c, tag ? tag : "-", gettid(),
		msg ? msg : "");
}

struct __android_log_message {
	size_t struct_size;
	int32_t buffer_id;
	int32_t priority;
	const char *tag;
	const char *file;
	uint32_t line;
	const char *message;
};

EXPORT void __android_log_write_log_message(struct __android_log_message *m)
{
	if (m)
		log_line(m->priority, m->tag, m->message);
}

EXPORT int __android_log_write(int prio, const char *tag, const char *text)
{
	log_line(prio, tag, text);
	return 1;
}

EXPORT int __android_log_buf_write(int buf, int prio, const char *tag,
				   const char *text)
{
	(void)buf;
	log_line(prio, tag, text);
	return 1;
}

EXPORT int __android_log_vprint(int prio, const char *tag, const char *fmt,
				va_list ap)
{
	char buf[1024];

	if (prio < min_prio())
		return 0;
	vsnprintf(buf, sizeof(buf), fmt, ap);
	log_line(prio, tag, buf);
	return 1;
}

EXPORT int __android_log_print(int prio, const char *tag, const char *fmt, ...)
{
	va_list ap;
	int ret;

	va_start(ap, fmt);
	ret = __android_log_vprint(prio, tag, fmt, ap);
	va_end(ap);
	return ret;
}

EXPORT int __android_log_buf_print(int buf, int prio, const char *tag,
				   const char *fmt, ...)
{
	va_list ap;
	int ret;

	(void)buf;
	va_start(ap, fmt);
	ret = __android_log_vprint(prio, tag, fmt, ap);
	va_end(ap);
	return ret;
}

EXPORT void __android_log_assert(const char *cond, const char *tag,
				 const char *fmt, ...)
{
	char buf[1024] = "assertion failed";
	va_list ap;

	if (fmt) {
		va_start(ap, fmt);
		vsnprintf(buf, sizeof(buf), fmt, ap);
		va_end(ap);
	} else if (cond) {
		snprintf(buf, sizeof(buf), "assertion failed: %s", cond);
	}
	log_line(7, tag, buf);
	abort();
}

EXPORT int __android_log_is_loggable(int prio, const char *tag, int def)
{
	(void)tag;
	(void)def;
	return prio >= min_prio();
}

EXPORT int __android_log_is_loggable_len(int prio, const char *tag,
					 size_t len, int def)
{
	(void)len;
	return __android_log_is_loggable(prio, tag, def);
}

/* ------------------------------------------------------------------ */
/* properties                                                          */

struct prop_info {
	struct prop_info *next;
	char name[PROP_NAME_MAX];
};

static struct prop_info *prop_cache;
static pthread_mutex_t prop_lock = PTHREAD_MUTEX_INITIALIZER;

static bool prop_name_ok(const char *name)
{
	size_t len = name ? strlen(name) : 0;

	if (!len || len >= PROP_NAME_MAX || name[0] == '.')
		return false;
	return !strchr(name, '/') && !strstr(name, "..");
}

static int prop_path(const char *name, char *path, size_t size)
{
	int n = snprintf(path, size, "%s/%s", props_dir(), name);

	return n > 0 && (size_t)n < size ? 0 : -1;
}

static int prop_read(const char *name, char *value)
{
	char path[PATH_MAX];
	ssize_t n;
	int fd;

	value[0] = '\0';
	if (!prop_name_ok(name) || prop_path(name, path, sizeof(path)))
		return -1;
	fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;
	n = read(fd, value, PROP_VALUE_MAX - 1);
	close(fd);
	if (n < 0)
		n = 0;
	value[n] = '\0';
	while (n > 0 && value[n - 1] == '\n')
		value[--n] = '\0';
	return (int)n;
}

static uint32_t prop_serial(const char *name)
{
	char path[PATH_MAX];
	struct stat st;

	if (!prop_name_ok(name) || prop_path(name, path, sizeof(path)) ||
	    stat(path, &st))
		return 0;
	return (uint32_t)(st.st_mtim.tv_nsec ^ st.st_mtim.tv_sec ^ st.st_ino);
}

static const struct prop_info *prop_get_info(const char *name)
{
	struct prop_info *pi;

	pthread_mutex_lock(&prop_lock);
	for (pi = prop_cache; pi; pi = pi->next)
		if (!strcmp(pi->name, name))
			break;
	if (!pi) {
		pi = calloc(1, sizeof(*pi));
		if (pi) {
			snprintf(pi->name, sizeof(pi->name), "%s", name);
			pi->next = prop_cache;
			prop_cache = pi;
		}
	}
	pthread_mutex_unlock(&prop_lock);
	return pi;
}

EXPORT const struct prop_info *__system_property_find(const char *name)
{
	char value[PROP_VALUE_MAX];

	if (prop_read(name, value) < 0)
		return NULL;
	return prop_get_info(name);
}

EXPORT int __system_property_get(const char *name, char *value)
{
	int n = prop_read(name, value);

	return n < 0 ? 0 : n;
}

EXPORT int __system_property_read(const struct prop_info *pi, char *name,
				  char *value)
{
	if (name)
		snprintf(name, 32, "%s", pi->name);
	return __system_property_get(pi->name, value);
}

EXPORT void __system_property_read_callback(const struct prop_info *pi,
	void (*cb)(void *cookie, const char *name, const char *value,
		   uint32_t serial),
	void *cookie)
{
	char value[PROP_VALUE_MAX];

	prop_read(pi->name, value);
	cb(cookie, pi->name, value, prop_serial(pi->name));
}

EXPORT uint32_t __system_property_serial(const struct prop_info *pi)
{
	return prop_serial(pi->name);
}

EXPORT uint32_t __system_property_area_serial(void)
{
	struct stat st;

	if (stat(props_dir(), &st))
		return 0;
	return (uint32_t)(st.st_mtim.tv_nsec ^ st.st_mtim.tv_sec);
}

EXPORT int __system_property_foreach(void (*cb)(const struct prop_info *pi,
						void *cookie),
				     void *cookie)
{
	const struct prop_info *pi;
	struct dirent *de;
	DIR *dir = opendir(props_dir());

	if (!dir)
		return -1;
	while ((de = readdir(dir))) {
		if (de->d_name[0] == '.')
			continue;
		pi = prop_get_info(de->d_name);
		if (pi)
			cb(pi, cookie);
	}
	closedir(dir);
	return 0;
}

EXPORT int __system_property_set(const char *name, const char *value)
{
	char path[PATH_MAX], tmp[PATH_MAX];
	size_t len = value ? strlen(value) : 0;
	int fd;

	if (!prop_name_ok(name) || prop_path(name, path, sizeof(path)))
		return -1;
	if (!strncmp(name, "ro.", 3) && !access(path, F_OK))
		return -1;
	if (len >= PROP_VALUE_MAX && strncmp(name, "ro.", 3))
		return -1;
	if (snprintf(tmp, sizeof(tmp), "%s/.%s.%d", props_dir(), name,
		     getpid()) >= (int)sizeof(tmp))
		return -1;
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return -1;
	if (len && write(fd, value, len) != (ssize_t)len) {
		close(fd);
		unlink(tmp);
		return -1;
	}
	close(fd);
	if (rename(tmp, path)) {
		unlink(tmp);
		return -1;
	}
	log_line(4, "omamobile-fp-shim", name);
	return 0;
}

EXPORT bool __system_property_wait(const struct prop_info *pi,
				   uint32_t old_serial, uint32_t *new_serial,
				   const struct timespec *timeout)
{
	struct timespec end, now;
	uint32_t serial;

	clock_gettime(CLOCK_MONOTONIC, &end);
	if (timeout) {
		end.tv_sec += timeout->tv_sec;
		end.tv_nsec += timeout->tv_nsec;
		if (end.tv_nsec >= 1000000000L) {
			end.tv_sec++;
			end.tv_nsec -= 1000000000L;
		}
	}
	for (;;) {
		serial = pi ? prop_serial(pi->name) : __system_property_area_serial();
		if (serial != old_serial) {
			*new_serial = serial;
			return true;
		}
		clock_gettime(CLOCK_MONOTONIC, &now);
		if (timeout && (now.tv_sec > end.tv_sec ||
				(now.tv_sec == end.tv_sec && now.tv_nsec >= end.tv_nsec)))
			return false;
		usleep(20000);
	}
}

EXPORT uint32_t __system_property_wait_any(uint32_t old_serial)
{
	uint32_t serial;

	__system_property_wait(NULL, old_serial, &serial, NULL);
	return serial;
}

/* ------------------------------------------------------------------ */
/* ION -> mainline CMA DMA-BUF heap                                    */

#define DMA_HEAP_IOCTL_ALLOC	0xc0184800U

struct dma_heap_allocation_data {
	uint64_t len;
	uint32_t fd;
	uint32_t fd_flags;
	uint64_t heap_flags;
};

typedef int (*ioctl_fn)(int, int, ...);

static int call_real_ioctl(int fd, int request, void *arg)
{
	static ioctl_fn real_ioctl;

	if (!real_ioctl)
		real_ioctl = (ioctl_fn)dlsym(RTLD_NEXT, "ioctl");
	return real_ioctl(fd, request, arg);
}

EXPORT int ion_open(void)
{
	const char *heap = getenv("OMAMOBILE_FP_DMA_HEAP");
	int fd;

	if (!heap || !*heap)
		heap = "/dev/dma_heap/default_cma_region";
	fd = open(heap, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		log_line(6, "omamobile-fp-shim", "ion_open: failed to open CMA dma_heap");
	return fd;
}

EXPORT int ion_close(int fd)
{
	return close(fd);
}

EXPORT int ion_alloc_fd(int fd, size_t len, size_t align,
			unsigned int heap_mask, unsigned int flags,
			int *handle_fd)
{
	struct dma_heap_allocation_data alloc;

	(void)align;
	(void)heap_mask;
	(void)flags;

	if (!handle_fd || !len)
		return -EINVAL;

	memset(&alloc, 0, sizeof(alloc));
	alloc.len = ((uint64_t)len + 4095ULL) & ~4095ULL;
	alloc.fd_flags = O_RDWR | O_CLOEXEC;

	if (call_real_ioctl(fd, (int)DMA_HEAP_IOCTL_ALLOC, &alloc) < 0)
		return -errno;

	*handle_fd = (int)alloc.fd;
	return 0;
}

EXPORT int ion_is_legacy(int fd)
{
	(void)fd;
	return 0;
}

EXPORT int ion_sync_fd(int fd, int handle_fd)
{
	(void)fd;
	(void)handle_fd;
	return 0;
}

/* ------------------------------------------------------------------ */
/* UFS_IOCTL_QUERY (0x5388) emulation for librpmb.so                   */

#define UFS_IOCTL_QUERY			0x5388U
#define UPIU_QUERY_OPCODE_READ_DESC	1
#define QUERY_DESC_IDN_DEVICE		0
#define QUERY_DESC_IDN_UNIT		2
#define QUERY_DESC_IDN_GEOMETRY		7

struct ufs_ioctl_query_data {
	uint32_t opcode;
	uint8_t idn;
	uint8_t _pad;
	uint16_t buf_size;
	uint8_t buffer[];
};

static bool read_sysfs_u64(const char *path, uint64_t *out)
{
	char buf[64];
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return false;
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n <= 0)
		return false;
	buf[n] = '\0';
	*out = strtoull(buf, NULL, 0);
	return true;
}

static int handle_ufs_query(struct ufs_ioctl_query_data *q)
{
	uint64_t val = 0;

	if (!q || q->opcode != UPIU_QUERY_OPCODE_READ_DESC) {
		errno = EINVAL;
		return -1;
	}

	memset(q->buffer, 0, q->buf_size);

	switch (q->idn) {
	case QUERY_DESC_IDN_DEVICE:
		if (q->buf_size >= 16) {
			q->buffer[0] = 0x40;	/* bLength */
			q->buffer[1] = 0x00;	/* bDescriptorType */
			q->buffer[4] = 0x00;	/* bDeviceSubClass (bit 1 == 0) */
			q->buffer[5] = 0x01;	/* bNumberLU / boot_enable */
			q->buffer[6] = 0x04;	/* bNumberLU */
			q->buffer[7] = 0x04;	/* bNumberWLU */
			q->buffer[8] = 0x01;	/* bBootEnable */
		}
		return 0;

	case QUERY_DESC_IDN_GEOMETRY:
		if (!read_sysfs_u64("/sys/devices/platform/soc@0/1d84000.ufshc/geometry_descriptor/rpmb_rw_size", &val))
			val = 0x40;
		if (q->buf_size > 0x17) {
			q->buffer[0] = 0x48;
			q->buffer[1] = 0x07;
			q->buffer[0x17] = (uint8_t)(val & 0xff);
		}
		return 0;

	case QUERY_DESC_IDN_UNIT:
		if (!read_sysfs_u64("/sys/class/scsi_generic/sg1/device/unit_descriptor/logical_block_count", &val))
			val = 0x10000ULL;
		if (q->buf_size >= 0x13) {
			q->buffer[0] = 0x23;
			q->buffer[1] = 0x02;
			q->buffer[2] = 0x44;	/* RPMB W-LUN */
			q->buffer[3] = 0x01;	/* bLUEnable */
			q->buffer[0x0a] = 0x08;	/* bLogicalBlockSize = 2^8 = 256 */
			/* qLogicalBlockCount (big-endian u64 at 0x0b..0x12) */
			q->buffer[0x0b] = (uint8_t)(val >> 56);
			q->buffer[0x0c] = (uint8_t)(val >> 48);
			q->buffer[0x0d] = (uint8_t)(val >> 40);
			q->buffer[0x0e] = (uint8_t)(val >> 32);
			q->buffer[0x0f] = (uint8_t)(val >> 24);
			q->buffer[0x10] = (uint8_t)(val >> 16);
			q->buffer[0x11] = (uint8_t)(val >> 8);
			q->buffer[0x12] = (uint8_t)(val);
		}
		return 0;

	default:
		errno = EINVAL;
		return -1;
	}
}

EXPORT int ioctl(int fd, int request, ...)
{
	va_list ap;
	void *arg;

	va_start(ap, request);
	arg = va_arg(ap, void *);
	va_end(ap);

	if ((unsigned int)request == UFS_IOCTL_QUERY)
		return handle_ufs_query((struct ufs_ioctl_query_data *)arg);

	return call_real_ioctl(fd, request, arg);
}

/* Redirect Samsung /sys/class/lcd/panel/{lcd_type,window_type} to chroot /tmp/lcd/panel/ */
static const char *remap_lcd_path(const char *path)
{
	if (!path)
		return path;
	if (!strcmp(path, "/sys/class/lcd/panel/lcd_type") ||
	    !strcmp(path, "sys/class/lcd/panel/lcd_type"))
		return "/tmp/lcd/panel/lcd_type";
	if (!strcmp(path, "/sys/class/lcd/panel/window_type") ||
	    !strcmp(path, "sys/class/lcd/panel/window_type"))
		return "/tmp/lcd/panel/window_type";
	return path;
}

EXPORT int open(const char *pathname, int flags, ...)
{
	static int (*real_open)(const char *, int, ...);
	mode_t mode = 0;

	if (flags & O_CREAT) {
		va_list ap;

		va_start(ap, flags);
		mode = (mode_t)va_arg(ap, int);
		va_end(ap);
	}
	if (!real_open)
		real_open = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open");
	return real_open(remap_lcd_path(pathname), flags, mode);
}

/* ------------------------------------------------------------------ */
/* privilege-drop bypass inside private namespace (qseecomd)           */

static bool keep_root(void)
{
	const char *s = getenv("OMAMOBILE_FP_KEEP_ROOT");

	return s && !strcmp(s, "1");
}

EXPORT int setuid(uid_t uid)
{
	static int (*real_setuid)(uid_t);

	if (keep_root())
		return 0;
	if (!real_setuid)
		real_setuid = (int (*)(uid_t))dlsym(RTLD_NEXT, "setuid");
	return real_setuid ? real_setuid(uid) : 0;
}

EXPORT int setgid(gid_t gid)
{
	static int (*real_setgid)(gid_t);

	if (keep_root())
		return 0;
	if (!real_setgid)
		real_setgid = (int (*)(gid_t))dlsym(RTLD_NEXT, "setgid");
	return real_setgid ? real_setgid(gid) : 0;
}

EXPORT int capset(void *hdrp, const void *datap)
{
	static int (*real_capset)(void *, const void *);

	if (keep_root())
		return 0;
	if (!real_capset)
		real_capset = (int (*)(void *, const void *))dlsym(RTLD_NEXT, "capset");
	return real_capset ? real_capset(hdrp, datap) : 0;
}

/* ------------------------------------------------------------------ */
/* SELinux & wake locks                                                */

static int fixed_context(char **con)
{
	*con = strdup(FIXED_CONTEXT);
	return *con ? 0 : -1;
}

EXPORT int is_selinux_enabled(void) { return 0; }
EXPORT int security_getenforce(void) { return 0; }
EXPORT int getcon(char **con) { return fixed_context(con); }
EXPORT int getprevcon(char **con) { return fixed_context(con); }
EXPORT int getpidcon(pid_t pid, char **con) { (void)pid; return fixed_context(con); }
EXPORT int getpeercon(int fd, char **con) { (void)fd; return fixed_context(con); }
EXPORT int getfilecon(const char *path, char **con) { (void)path; return fixed_context(con); }
EXPORT int lgetfilecon(const char *path, char **con) { (void)path; return fixed_context(con); }
EXPORT int fgetfilecon(int fd, char **con) { (void)fd; return fixed_context(con); }
EXPORT void freecon(char *con) { free(con); }
EXPORT int setcon(const char *con) { (void)con; return 0; }
EXPORT int setexeccon(const char *con) { (void)con; return 0; }
EXPORT int setfscreatecon(const char *con) { (void)con; return 0; }
EXPORT int selinux_check_access(const char *a, const char *b, const char *c,
				const char *d, void *e)
{
	(void)a; (void)b; (void)c; (void)d; (void)e;
	return 0;
}
EXPORT int selinux_android_restorecon(const char *p, unsigned int f)
{
	(void)p; (void)f;
	return 0;
}

EXPORT int acquire_wake_lock(int lock, const char *id)
{
	(void)lock;
	(void)id;
	return 0;
}

EXPORT int release_wake_lock(const char *id)
{
	(void)id;
	return 0;
}
