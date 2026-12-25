// SPDX-License-Identifier: MIT
// Let Android system binaries run on a Linux userspace without SELinux.
//
// servicemanager checks `selinux_status_open(true) >= 0` and aborts when the
// kernel has no selinuxfs (CONFIG_SECURITY_SELINUX is not set here). This shim
// answers the libselinux calls it makes: status opens cleanly, every check is
// allowed, and a service context handle is returned.
//
// Binder: no LSM gives binder security contexts here, so a node that asks for
// its callers' context (FLAT_BINDER_FLAG_TXN_SECURITY_CTX) fails every
// transaction. servicemanager's own node asks, through
// BINDER_SET_CONTEXT_MGR_EXT; the shim makes that ioctl fail, and libbinder
// falls back to the plain BINDER_SET_CONTEXT_MGR, whose node never asks. A
// caller's context then comes back NULL, and servicemanager would abort ("Did
// not get context from PID N"), so getCallingSid() answers the fixed context
// getpidcon() gives; a real context, if one ever arrives, still wins. Nodes
// never ask for contexts either (setRequestingSid does nothing). This is the
// fingerprint stack's way (omamobile-fp-shim), and keeps the kernel's binder
// as it is for every other binder user.
//
// Freestanding so it loads into bionic without a libc match. The TPU chain
// preloads it into servicemanager (libselinuxshim.so);
// android-selinux-allow.map gives its definitions libselinux's and libc's
// symbol versions so they interpose.
static char service_context[] = "u:object_r:system_service:s0";

int selinux_status_open(int fallback)
{
	(void)fallback;
	return 0;
}

void selinux_status_close(void)
{
}

int selinux_status_updated(void)
{
	return 0;
}

int selinux_status_getenforce(void)
{
	return 0;
}

int selinux_check_access(const char *scon, const char *tcon, const char *tclass,
			 const char *perm, void *auditdata)
{
	(void)scon;
	(void)tcon;
	(void)tclass;
	(void)perm;
	(void)auditdata;
	return 0;
}

void selinux_set_callback(int type, void *cb)
{
	(void)type;
	(void)cb;
}

void selinux_log_callback(int type, const char *fmt, ...)
{
	(void)type;
	(void)fmt;
}

int selinux_android_service_context_handle(void)
{
	return 1;
}

int selinux_android_setcon(const char *scon)
{
	(void)scon;
	return 0;
}

int is_selinux_enabled(void)
{
	return 0;
}

int selinux_getenforce(void)
{
	return 0;
}

int security_policyvers(void)
{
	return 30;
}

int security_getenforce(void)
{
	return 0;
}

int selinux_android_restorecon(const char *path, unsigned int flags)
{
	(void)path;
	(void)flags;
	return 0;
}

int getcon(char **con)
{
	if (con)
		*con = service_context;
	return 0;
}

void freecon(char *con)
{
	(void)con;
}

int getpidcon(int pid, char **con)
{
	(void)pid;
	if (con)
		*con = service_context;
	return 0;
}

void *selabel_open(int backend, const void *opts, unsigned nopts)
{
	(void)backend;
	(void)opts;
	(void)nopts;
	return (void *)1;
}

void selabel_close(void *handle)
{
	(void)handle;
}

int selabel_lookup(void *handle, char **con, const char *key, int type)
{
	(void)handle;
	(void)key;
	(void)type;
	if (con)
		*con = service_context;
	return 0;
}

/* ------------------------------------------------------------------ */
/* binder                                                              */

typedef unsigned long size_t;
extern int *__errno(void);
extern void *dlsym(void *, const char *);
#define RTLD_NEXT ((void *)-1L)
#define EINVAL 22

/* _IOW('b', 13, struct flat_binder_object): 24 bytes on 64-bit */
#define BINDER_SET_CONTEXT_MGR_EXT 0x4018620dU

static long sys_ioctl(long fd, long request, long arg)
{
	register long x0 __asm__("x0") = fd;
	register long x1 __asm__("x1") = request;
	register long x2 __asm__("x2") = arg;
	register long x8 __asm__("x8") = 29; /* __NR_ioctl */

	__asm__ volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
	return x0;
}

int ioctl(int fd, int request, ...)
{
	__builtin_va_list ap;
	long arg, rc;

	__builtin_va_start(ap, request);
	arg = __builtin_va_arg(ap, long);
	__builtin_va_end(ap);

	if ((unsigned int)request == BINDER_SET_CONTEXT_MGR_EXT) {
		*__errno() = EINVAL;
		return -1;
	}
	rc = sys_ioctl(fd, (unsigned int)request, arg);
	if (rc < 0 && rc > -4096) {
		*__errno() = (int)-rc;
		return -1;
	}
	return (int)rc;
}

/* android::IPCThreadState::getCallingSid() const */
typedef const char *(*calling_sid_fn)(const void *self);

const char *_ZNK7android14IPCThreadState13getCallingSidEv(const void *self)
{
	static calling_sid_fn real;
	const char *sid = 0;

	if (!real)
		real = (calling_sid_fn)dlsym(RTLD_NEXT, "_ZNK7android14IPCThreadState13getCallingSidEv");
	if (real)
		sid = real(self);
	return sid ? sid : service_context;
}

/* android::BBinder::setRequestingSid(bool): nodes never ask for contexts */
void _ZN7android7BBinder16setRequestingSidEb(void *self, _Bool requesting)
{
	(void)self;
	(void)requesting;
}
