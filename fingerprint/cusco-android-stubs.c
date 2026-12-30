// SPDX-License-Identifier: MIT
/*
 * Small stand-ins for the Android system libraries that cusco's fingerprint
 * libraries link with. Makefile.cusco builds this once and gives the result
 * each library's name, so the chroot needs nothing from Android but its libc
 * and linker.
 *
 *   liblog                 warnings and errors go to stderr, so to the journal
 *   libcutils              properties live in this process only
 *   libion, libdmabufheap  buffers come from the kernel's qseecom carve-out
 *   libxml2                no configuration file is found
 *   libutils, libc++, libdiag   linked, but nothing of theirs is called
 */
#include "bionic-min.h"

#define ANDROID_LOG_WARN	5
#define PROPERTY_MAX		92

int __android_log_print(int prio, const char *tag, const char *fmt, ...)
{
	char line[1024];
	va_list ap;

	if (prio < ANDROID_LOG_WARN)
		return 0;
	va_start(ap, fmt);
	vsnprintf(line, sizeof(line), fmt, ap);
	va_end(ap);
	return dprintf(STDERR_FILENO, "%s: %s\n", tag ? tag : "", line);
}

int __android_log_write(int prio, const char *tag, const char *text)
{
	return __android_log_print(prio, tag, "%s", text);
}

/* The uapi of drivers/firmware/qcom/qcom_qseecom_compat.c */
struct qseecom_compat_alloc {
	uint64_t len;
	uint32_t flags;
	int32_t fd;
};
#define QSEECOM_COMPAT_IOCTL_ALLOC ((int)0xc01097c0)	/* _IOWR(0x97, 0xc0, ...) */

void *CreateDmabufHeapBufferAllocator(void)
{
	static int allocator;

	return &allocator;
}

void FreeDmabufHeapBufferAllocator(void *allocator)
{
	(void)allocator;
}

int MapDmabufHeapNameToIonHeap(void *allocator, const char *heap, const char *ion,
			       unsigned int flags, unsigned int mask, unsigned int legacy)
{
	(void)allocator; (void)heap; (void)ion; (void)flags; (void)mask; (void)legacy;
	return 0;
}

int DmabufHeapAlloc(void *allocator, const char *heap, size_t len, unsigned int flags,
		    size_t align)
{
	struct qseecom_compat_alloc req = { .len = len, .fd = -1 };
	int fd = open("/dev/qseecom", O_RDWR | O_CLOEXEC), ret;

	(void)allocator; (void)heap; (void)flags; (void)align;
	if (fd < 0)
		return -errno;
	ret = ioctl(fd, QSEECOM_COMPAT_IOCTL_ALLOC, &req) ? -errno : req.fd;
	close(fd);
	return ret;
}

int ion_close(int fd)
{
	return close(fd);
}

static struct {
	char name[96], value[PROPERTY_MAX];
} properties[64];

int property_get(const char *name, char *value, const char *fallback)
{
	const char *found = fallback ? fallback : "";
	size_t i;

	for (i = 0; i < 64 && properties[i].name[0]; i++)
		if (!strcmp(properties[i].name, name))
			found = properties[i].value;
	snprintf(value, PROPERTY_MAX, "%s", found);
	return (int)strlen(value);
}

int property_set(const char *name, const char *value)
{
	size_t i;

	for (i = 0; i < 64 && properties[i].name[0]; i++)
		if (!strcmp(properties[i].name, name))
			break;
	if (i == 64)
		return -1;
	snprintf(properties[i].name, sizeof(properties[i].name), "%s", name);
	snprintf(properties[i].value, sizeof(properties[i].value), "%s", value);
	return 0;
}

uint64_t atrace_get_enabled_tags(void) { return 0; }
void atrace_begin_body(const char *name) { (void)name; }
void atrace_end_body(void) {}

/*
 * The control-flow check of code built for Android's system image, which has a
 * checker this chroot lacks. Without this, the libraries don't load.
 */
void __cfi_slowpath(uint64_t type, void *target)
{
	(void)type;
	(void)target;
}

void *xmlParseFile(const char *name) { (void)name; return NULL; }
void *xmlDocGetRootElement(void *doc) { (void)doc; return NULL; }
void *xmlNodeGetContent(const void *node) { (void)node; return NULL; }
void xmlFreeDoc(void *doc) { (void)doc; }
static void free_nothing(void *p) { free(p); }
void (*xmlFree)(void *) = free_nothing;
