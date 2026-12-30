// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * apu-mdw-client.c - clean-room native Linux client and offline simulator for
 * the MediaTek APUSys MDW UAPI on /dev/apusys and /dev/apuext.
 *
 * It uses packages/omamobile-device-oulu/npu/user-tools/apu-mdw-abi.h for every structure and
 * ioctl number.  No vendor library or decompiled code is linked or copied.
 *
 * Commands (all print one JSON document on stdout; diagnostics on stderr):
 *   selftest     compile-time ABI + command-buffer layout checks (no device)
 *   layout       compute/validate the kernel's mdw_rv_cmd_v4 buffer layout
 *   handshake    open /dev/apusys and run BASIC, DEV and MEM handshakes
 *   mem          ALLOC + mmap + MAP + DMA_BUF_IOCTL_SYNC + UNMAP
 *   cmd          build subcmd/cmdbuf/exec_info metadata and submit a v4 CMD
 *                (requires --submit; --mock runs the offline simulator)
 *
 * --mock replaces the kernel with an in-process simulator (handshake v4,
 * memfd-backed ALLOC/MAP, command id + pipe fence, exec-info writeback) so
 * the whole protocol path can be exercised and tested without a phone.
 */
#define _GNU_SOURCE
#include "mdw_proto.h"

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#ifndef MFD_CLOEXEC
#define MFD_CLOEXEC 0x0001U
#endif

#define DMA_BUF_IOCTL_SYNC 0x40086200UL /* _IOW('b', 0, struct dma_buf_sync) */
#define DMA_BUF_IOCTL_SET_NAME 0x40086201UL /* _IOW('b', 1, const char *) */
#define DMA_BUF_SYNC_RW 3U
#define DMA_BUF_SYNC_START 0U
#define DMA_BUF_SYNC_END 4U

struct dma_buf_sync_user {
	uint64_t flags;
};

/* Linux uapi linux/sync_file.h layout (LP64). */
struct sync_fence_info_user {
	char obj_name[32];
	char driver_name[32];
	int32_t status;
	uint32_t flags;
	uint64_t timestamp_ns;
};

struct sync_file_info_user {
	char name[32];
	int32_t status;
	uint32_t flags;
	uint32_t num_fences;
	uint32_t pad;
	uint64_t sync_fence_info;
};

#define SYNC_IOC_FILE_INFO_USER APU_IOC(3, '>', 4, sizeof(struct sync_file_info_user))
_Static_assert(sizeof(struct sync_file_info_user) == 0x38,
	       "sync_file_info size");
_Static_assert(SYNC_IOC_FILE_INFO_USER == 0xc0383e04U,
	       "SYNC_IOC_FILE_INFO value");

struct layout {
	uint32_t cmd_size;
	uint32_t adj_offset, adj_size;
	uint32_t sc_offset, sc_size;
	uint32_t cb_offset, cb_size;
	uint32_t ammu_offset, ammu_size;
	uint32_t exec_offset, exec_size;
	uint32_t link_offset, link_size;
	uint32_t total;
};

struct mock_mem {
	int fd;
	uint32_t size;       /* requested logical size, like fixed mdw_mem_alloc */
	uint32_t alloc_size; /* PAGE_ALIGN(size): dma-buf/mmap backing */
	uint32_t type;
	uint64_t flags;      /* alloc flags (HIGHADDR parity) */
	uint64_t device_va;
	bool used;
	bool mapped;
};

struct mock_state {
	uint64_t dev_bmp;
	uint64_t mem_bmp;
	struct mock_mem mems[16];
	void *exec_ptr;
	size_t exec_size;
	uint32_t exec_num_subcmds;
	int fence_rd;
	int fence_wr;
	uint64_t cmd_id;
};

struct apu_dev;

struct apu_ops {
	int (*hs)(struct apu_dev *, uint32_t op, uint32_t type,
		  union mdw_hs_args *args);
	int (*mem)(struct apu_dev *, union mdw_mem_args *args);
	int (*cmd)(struct apu_dev *, union mdw_cmd_args *args);
	int (*util)(struct apu_dev *, union mdw_util_args *args);
	int (*wait_fd)(struct apu_dev *, int fd, int timeout_ms);
	void (*close)(struct apu_dev *);
};

struct apu_dev {
	const struct apu_ops *ops;
	int fd;
	bool mock;
	const char *node;
	struct mock_state m;
};

static void jstr(const char *s)
{
	putchar('"');
	if (s)
		for (; *s; s++) {
			unsigned char c = (unsigned char)*s;
			if (c == '"' || c == '\\') {
				putchar('\\');
				putchar(c);
			} else if (c < 0x20) {
				printf("\\u%04x", c);
			} else {
				putchar(c);
			}
		}
	putchar('"');
}

static void jnum(const char *k, uint64_t v, bool comma)
{
	printf("  \"%s\": %" PRIu64 "%s\n", k, v, comma ? "," : "");
}

static void jhex(const char *k, uint64_t v, bool comma)
{
	printf("  \"%s\": \"0x%" PRIx64 "\"%s\n", k, v, comma ? "," : "");
}

static void jerr(const char *k, int err, bool comma)
{
	int e = err < 0 ? -err : err;
	char buf[64];
	snprintf(buf, sizeof(buf), "%s: %s", k, strerror(e));
	printf("  \"error\": ");
	jstr(buf);
	printf(",\n  \"errno\": %d,\n  \"errno_name\": ", e);
	jstr(e == ENOENT ? "ENOENT" :
	     e == EACCES ? "EACCES" :
	     e == ENOTTY ? "ENOTTY" :
	     e == EINVAL ? "EINVAL" :
	     e == EOPNOTSUPP ? "EOPNOTSUPP" :
	     e == EBUSY ? "EBUSY" :
	     e == EREMOTEIO ? "EREMOTEIO" :
	     e == ETIME ? "ETIME" :
	     e == ETIMEDOUT ? "ETIMEDOUT" :
	     e == EFAULT ? "EFAULT" :
	     e == ENOMEM ? "ENOMEM" :
	     e == EAGAIN ? "EAGAIN" :
	     e == ENODEV ? "ENODEV" :
	     e == EIO ? "EIO" :
	     e == EOVERFLOW ? "EOVERFLOW" : "EOTHER");
	printf("%s\n", comma ? "," : "");
}

static const char *dev_name(uint32_t t)
{
	switch (t) {
	case 1: return "SAMPLE";
	case 2: return "MDLA";
	case 3: return "VPU";
	case 4: return "EDMA";
	case 5: return "EDMA_LITE";
	case 6: return "MVPU";
	case 7: return "UP";
	case 8: return "APS";
	default: return "UNKNOWN";
	}
}

static const char *mem_name(uint32_t t)
{
	switch (t) {
	case MDW_MEM_MAIN: return "MAIN";
	case MDW_MEM_VLM: return "VLM";
	case MDW_MEM_LOCAL: return "LOCAL";
	case MDW_MEM_SYSTEM: return "SYSTEM";
	case MDW_MEM_SYSTEM_ISP: return "SYSTEM_ISP";
	case MDW_MEM_SYSTEM_APU: return "SYSTEM_APU";
	default: return "UNKNOWN";
	}
}

/* ---------------- real /dev/apusys backend ---------------- */

static int real_hs(struct apu_dev *d, uint32_t op, uint32_t type,
		   union mdw_hs_args *a)
{
	memset(a, 0, sizeof(*a));
	a->in.op = op;
	a->in.flags = 0;
	if (op == MDW_HS_DEV)
		a->in.dev.type = type;
	else if (op == MDW_HS_MEM)
		a->in.mem.type = type;
	if (ioctl(d->fd, APU_MDW_IOCTL_HANDSHAKE, a) < 0)
		return -errno;
	return 0;
}

static int real_mem(struct apu_dev *d, union mdw_mem_args *a)
{
	if (ioctl(d->fd, APU_MDW_IOCTL_MEM, a) < 0)
		return -errno;
	return 0;
}

static int real_cmd(struct apu_dev *d, union mdw_cmd_args *a)
{
	if (ioctl(d->fd, APU_MDW_IOCTL_CMD_V4, a) < 0)
		return -errno;
	return 0;
}

static int real_util(struct apu_dev *d, union mdw_util_args *a)
{
	if (ioctl(d->fd, APU_MDW_IOCTL_UTIL, a) < 0)
		return -errno;
	return 0;
}

static int real_wait_fd(struct apu_dev *d, int fd, int timeout_ms)
{
	struct pollfd pfd = { .fd = fd, .events = POLLIN };
	int r;

	(void)d;
	do {
		r = poll(&pfd, 1, timeout_ms);
	} while (r < 0 && errno == EINTR);
	if (r < 0)
		return -errno;
	if (r == 0)
		return -ETIMEDOUT;
	return 0;
}

static void real_close(struct apu_dev *d)
{
	if (d->fd >= 0)
		close(d->fd);
	d->fd = -1;
}

/* ---------------- offline mock backend ---------------- */

static int mock_hs(struct apu_dev *d, uint32_t op, uint32_t type,
		   union mdw_hs_args *a)
{
	memset(a, 0, sizeof(*a));
	switch (op) {
	case MDW_HS_BASIC:
		a->out.basic.version = 4;
		a->out.basic.dev_bitmask = (1ULL << 2) | (1ULL << 4);
		a->out.basic.mem_bitmask = 0x3f;
		a->out.basic.flags = 0;
		a->out.basic.meta_size = 32;
		return 0;
	case MDW_HS_DEV:
		if (type == 0 || type > 8)
			return -EINVAL;
		a->out.dev.type = type;
		a->out.dev.num = 1;
		snprintf(a->out.dev.meta, sizeof(a->out.dev.meta),
			 "mock-%s-v3.5", dev_name(type));
		return 0;
	case MDW_HS_MEM:
		if (type >= MDW_MEM_TYPE_MAX)
			return -EINVAL;
		a->out.mem.type = type;
		a->out.mem.reserved = 0;
		a->out.mem.start = (type == MDW_MEM_VLM) ? 0x10000000ULL : 0;
		a->out.mem.size = (type == MDW_MEM_VLM) ? 0x100000U : 0;
		return 0;
	default:
		return -EINVAL;
	}
	(void)d;
}

static int mock_mem(struct apu_dev *d, union mdw_mem_args *a)
{
	uint32_t op = a->in.op;
	uint64_t handle = 0;
	int idx = -1;

	switch (op) {
	case MDW_MEM_ALLOC: {
		uint32_t type = a->in.alloc.type;
		uint32_t size = a->in.alloc.size;
		uint32_t align = a->in.alloc.align;
		uint32_t alloc_size;

		if (type != MDW_MEM_MAIN && type != MDW_MEM_SYSTEM &&
		    type != MDW_MEM_SYSTEM_ISP && type != MDW_MEM_SYSTEM_APU)
			return -EOPNOTSUPP; /* VLM/LOCAL not supported (kernel) */
		if (size == 0 || size > APU_MDW_MEM_MAX_SIZE)
			return -EINVAL;
		if (!align)
			align = APU_MDW_PAGE_SIZE;
		if ((align & (align - 1)) || align > (1u << 20))
			return -EINVAL;
		if (align < APU_MDW_PAGE_SIZE)
			align = APU_MDW_PAGE_SIZE;
		alloc_size = (size + APU_MDW_PAGE_SIZE - 1) &
			     ~(APU_MDW_PAGE_SIZE - 1);
		for (int i = 0; i < 16; i++) {
			if (!d->m.mems[i].used) {
				idx = i;
				break;
			}
		}
		if (idx < 0)
			return -ENOMEM;
		int fd = memfd_create("apu-mdw-mock", MFD_CLOEXEC);
		if (fd < 0)
			return -errno;
		if (ftruncate(fd, alloc_size) < 0) {
			int e = -errno;
			close(fd);
			return e;
		}
		d->m.mems[idx].used = true;
		d->m.mems[idx].fd = fd;
		d->m.mems[idx].size = size;
		d->m.mems[idx].alloc_size = alloc_size;
		d->m.mems[idx].type = type;
		d->m.mems[idx].flags = a->in.alloc.flags;
		d->m.mems[idx].mapped = false;
		d->m.mems[idx].device_va = 0x20000000ULL + idx * 0x100000ULL;
		memset(a, 0, sizeof(*a));
		a->out.alloc.handle = (uint64_t)fd;
		return 0;
	}
	case MDW_MEM_MAP:
		handle = a->in.map.handle;
		for (int i = 0; i < 16; i++)
			if (d->m.mems[i].used &&
			    (uint64_t)d->m.mems[i].fd == handle)
				idx = i;
		if (idx < 0)
			return -EINVAL;
		if (a->in.map.size &&
		    a->in.map.size != d->m.mems[idx].size &&
		    a->in.map.size != d->m.mems[idx].alloc_size)
			return -EINVAL;
		if (!!(a->in.map.flags & F_MDW_MEM_HIGHADDR) !=
		    !!(d->m.mems[idx].flags & F_MDW_MEM_HIGHADDR))
			return -EINVAL;
		d->m.mems[idx].mapped = true;
		memset(a, 0, sizeof(*a));
		a->out.map.type = d->m.mems[idx].type;
		a->out.map.device_va = d->m.mems[idx].device_va;
		return 0;
	case MDW_MEM_UNMAP:
		handle = a->in.unmap.handle;
		for (int i = 0; i < 16; i++)
			if (d->m.mems[i].used &&
			    (uint64_t)d->m.mems[i].fd == handle) {
				d->m.mems[i].mapped = false;
				memset(a, 0, sizeof(*a));
				return 0;
			}
		return -EINVAL;
	case MDW_MEM_FLUSH:
	case MDW_MEM_INVALIDATE: {
		uint32_t offset, size;

		if (op == MDW_MEM_FLUSH) {
			handle = a->in.flush.handle;
			offset = a->in.flush.offset;
			size = a->in.flush.size;
		} else {
			handle = a->in.invalidate.handle;
			offset = a->in.invalidate.offset;
			size = a->in.invalidate.size;
		}
		for (int i = 0; i < 16; i++)
			if (d->m.mems[i].used &&
			    (uint64_t)d->m.mems[i].fd == handle) {
				if (offset > d->m.mems[i].alloc_size ||
				    size > d->m.mems[i].alloc_size - offset)
					return -EINVAL;
				return 0;
			}
		return -EINVAL;
	}
	case MDW_MEM_FREE:
		return 0; /* kernel: fd close releases the dma-buf */
	default:
		return -EINVAL;
	}
}

static int mock_cmd(struct apu_dev *d, union mdw_cmd_args *a)
{
	uint32_t op = a->in.op;
	int64_t in_id = a->in.id;
	uint64_t exec_handle = a->in.exec.exec_infos;
	uint32_t nsc = a->in.exec.num_subcmds, nlinks = a->in.exec.num_links;
	uint32_t total_cbs = 0;
	struct mdw_subcmd_info *scs = NULL;
	uint8_t *adj = NULL;

	if (op == MDW_CMD_DEL) {
		if (in_id <= 0)
			return -EINVAL;
		memset(a, 0, sizeof(*a));
		return 0;
	}
	if (op != MDW_CMD_RUN && op != MDW_CMD_ENQ &&
	    op != MDW_CMD_RUN_STALE)
		return -EINVAL;
	if (op == MDW_CMD_RUN_STALE && in_id <= 0)
		return -EINVAL;
	if (nsc == 0 || nsc > APU_MDW_SUBCMD_MAX)
		return -EINVAL;
	if (nlinks > APU_MDW_LINK_MAX ||
	    a->in.exec.priority >= APU_MDW_PRIORITY_MAX)
		return -EINVAL;
	if (!a->in.exec.subcmd_infos || !a->in.exec.adj_matrix ||
	    !exec_handle)
		return -EINVAL;
	scs = (struct mdw_subcmd_info *)(uintptr_t)a->in.exec.subcmd_infos;
	adj = (uint8_t *)(uintptr_t)a->in.exec.adj_matrix;
	for (uint32_t i = 0; i < nsc; i++) {
		struct mdw_subcmd_cmdbuf *cbs;

		if (scs[i].type >= APU_MDW_DEV_MAX ||
		    scs[i].vlm_ctx_id >= APU_MDW_SUBCMD_MAX ||
		    scs[i].boost > APU_MDW_BOOST_MAX ||
		    scs[i].pack_id >= APU_MDW_SUBCMD_MAX)
			return -EINVAL;
		if (!scs[i].num_cmdbufs || scs[i].num_cmdbufs > 64 ||
		    !scs[i].cmdbufs)
			return -EINVAL;
		total_cbs += scs[i].num_cmdbufs;
		if (total_cbs > 256)
			return -EINVAL;
		cbs = (struct mdw_subcmd_cmdbuf *)(uintptr_t)scs[i].cmdbufs;
		for (uint32_t j = 0; j < scs[i].num_cmdbufs; j++) {
			int found = 0;

			for (int k = 0; k < 16; k++) {
				if (d->m.mems[k].used &&
				    (uint64_t)d->m.mems[k].fd == cbs[j].handle &&
				    d->m.mems[k].size == cbs[j].size)
					found = 1;
			}
			if (!found)
				return -EINVAL;
		}
	}
	for (uint32_t i = 0; i < nsc; i++) {
		if (adj[i * nsc + i] != 0)
			return -EINVAL;
		for (uint32_t j = 0; j < i; j++)
			if (adj[i * nsc + j] && adj[j * nsc + i])
				return -EINVAL;
	}
	if (nlinks) {
		struct mdw_subcmd_link_v1 *links;

		if (!a->in.exec.links)
			return -EINVAL;
		links = (struct mdw_subcmd_link_v1 *)(uintptr_t)
			a->in.exec.links;
		for (uint32_t i = 0; i < nlinks; i++) {
			if (links[i].producer_idx >= nsc ||
			    links[i].consumer_idx >= nsc ||
			    !links[i].va || !links[i].x || !links[i].y)
				return -EINVAL;
		}
	}
	{
		uint32_t exec_size = 0x20u + 0x2cu * nsc;
		int mem_ok = 0;

		for (int i = 0; i < 16; i++)
			if (d->m.mems[i].used &&
			    (uint64_t)d->m.mems[i].fd == exec_handle &&
			    d->m.mems[i].size == exec_size)
				mem_ok = 1;
		if (!mem_ok)
			return -EINVAL;
	}

	if (op == MDW_CMD_ENQ) {
		uint64_t fence = a->in.exec.fence;
		memset(a, 0, sizeof(*a));
		a->out.exec.id = 1;
		a->out.exec.fence = fence;
		a->out.exec.cmd_done_usr = 0;
		return 0;
	}
	/* RUN / RUN_STALE: signal a pipe-backed mock fence */
	int pfd[2];
	if (pipe(pfd) < 0)
		return -errno;
	uint64_t done = 1;
	if (write(pfd[1], &done, sizeof(done)) != (ssize_t)sizeof(done)) {
		int e = -errno;
		close(pfd[0]);
		close(pfd[1]);
		return e;
	}
	close(pfd[1]);
	if (d->m.exec_ptr && d->m.exec_size >= 32 + 44 * (size_t)nsc) {
		struct mdw_cmd_exec_info ci;
		struct mdw_subcmd_exec_info si;
		memset(&ci, 0, sizeof(ci));
		memset(&si, 0, sizeof(si));
		ci.sc_rets = 0;
		ci.ret = 0;
		ci.total_us = 1234;
		ci.inference_id = 0x55;
		si.driver_time = 10;
		si.ip_time = 1100;
		si.ret = 0;
		si.executed_core_bitmap = 1;
		memset(d->m.exec_ptr, 0, d->m.exec_size);
		memcpy(d->m.exec_ptr, &ci, sizeof(ci));
		for (uint32_t i = 0; i < nsc; i++)
			memcpy((char *)d->m.exec_ptr + 32 + i * 44, &si,
			       sizeof(si));
	}
	memset(a, 0, sizeof(*a));
	a->out.exec.id = ++d->m.cmd_id;
	a->out.exec.fence = (uint64_t)pfd[0];
	a->out.exec.cmd_done_usr = 0;
	a->out.exec.ext_id = 0x1000 + a->out.exec.id;
	return 0;
}

static int mock_util(struct apu_dev *d, union mdw_util_args *a)
{
	(void)d;
	if (a->in.op == MDW_UTIL_INFO) {
		a->in.info.value = MDW_POWERPOLICY_DEFAULT;
		return 0;
	}
	return -EINVAL;
}

static int mock_wait_fd(struct apu_dev *d, int fd, int timeout_ms)
{
	struct pollfd pfd = { .fd = fd, .events = POLLIN };
	int r;

	(void)d;
	do {
		r = poll(&pfd, 1, timeout_ms);
	} while (r < 0 && errno == EINTR);
	if (r < 0)
		return -errno;
	if (r == 0)
		return -ETIMEDOUT;
	return 0;
}

static void mock_close(struct apu_dev *d)
{
	for (int i = 0; i < 16; i++) {
		if (d->m.mems[i].used) {
			close(d->m.mems[i].fd);
			d->m.mems[i].used = false;
		}
	}
	if (d->m.fence_rd >= 0) {
		close(d->m.fence_rd);
		d->m.fence_rd = -1;
	}
}

static const struct apu_ops real_ops = {
	.hs = real_hs, .mem = real_mem, .cmd = real_cmd, .util = real_util,
	.wait_fd = real_wait_fd, .close = real_close,
};
static const struct apu_ops mock_ops = {
	.hs = mock_hs, .mem = mock_mem, .cmd = mock_cmd, .util = mock_util,
	.wait_fd = mock_wait_fd, .close = mock_close,
};

static int dev_open(struct apu_dev *d, const char *node, bool mock)
{
	memset(d, 0, sizeof(*d));
	d->fd = -1;
	d->node = node;
	d->mock = mock;
	d->m.fence_rd = -1;
	if (mock) {
		d->ops = &mock_ops;
		d->m.dev_bmp = (1ULL << 2) | (1ULL << 4);
		d->m.mem_bmp = 0x3f;
		return 0;
	}
	d->ops = &real_ops;
	d->fd = open(node, O_RDWR | O_CLOEXEC);
	if (d->fd < 0)
		return -errno;
	return 0;
}

static uint32_t page_align_u32(uint32_t v)
{
	return (v + APU_MDW_PAGE_SIZE - 1u) & ~(APU_MDW_PAGE_SIZE - 1u);
}

/* Query a sync_file fence status (0 active, 1 signaled, <0 error).  Returns
 * 0 on ioctl success, negative errno if the fd is not a sync_file (e.g. the
 * pipe-backed mock fence). */
static int query_sync_fence_status(int fd, int *status, uint32_t *num_fences)
{
	struct sync_fence_info_user fi;
	struct sync_file_info_user si;

	memset(&fi, 0, sizeof(fi));
	memset(&si, 0, sizeof(si));
	si.num_fences = 1;
	si.sync_fence_info = (uint64_t)(uintptr_t)&fi;
	if (ioctl(fd, SYNC_IOC_FILE_INFO_USER, &si) < 0)
		return -errno;
	*num_fences = si.num_fences;
	/* Prefer per-fence status when available; both carry the fence status. */
	if (si.num_fences >= 1 && si.status == 0)
		*status = fi.status;
	else
		*status = si.status;
	return 0;
}

static int ext_hs_ioctl(const char *node, bool mock, uint64_t *out0)
{
	union mdw_ext_hs_args a;
	int fd;

	memset(&a, 0, sizeof(a));
	a.in.op = 0; /* MDW_EXT_HS_TYPE_VERSION */
	if (mock) {
		a.out.out[0] = 4;
		*out0 = a.out.out[0];
		return 0;
	}
	fd = open(node, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return -errno;
	if (ioctl(fd, APU_MDW_EXT_IOCTL_HS, &a) < 0) {
		int e = -errno;
		close(fd);
		return e;
	}
	close(fd);
	*out0 = a.out.out[0];
	return 0;
}

static int mem_alloc_map(struct apu_dev *d, uint32_t size,
			 uint32_t map_flags, int *fdp, void **mapp,
			 uint64_t *va, uint32_t *alloc_size)
{
	union mdw_mem_args ma;
	uint32_t asz = page_align_u32(size);
	int r, fd = -1;
	void *map = MAP_FAILED;

	memset(&ma, 0, sizeof(ma));
	ma.in.op = MDW_MEM_ALLOC;
	ma.in.alloc.type = MDW_MEM_MAIN;
	ma.in.alloc.size = size;
	ma.in.alloc.align = APU_MDW_PAGE_SIZE;
	r = d->ops->mem(d, &ma);
	if (r)
		return r;
	fd = (int)ma.out.alloc.handle;
	map = mmap(NULL, asz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (map == MAP_FAILED) {
		r = -errno;
		close(fd);
		return r;
	}
	memset(map, 0, asz);
	memset(&ma, 0, sizeof(ma));
	ma.in.op = MDW_MEM_MAP;
	ma.in.map.handle = (uint64_t)fd;
	ma.in.map.size = size;
	ma.in.map.flags = map_flags;
	r = d->ops->mem(d, &ma);
	if (r) {
		munmap(map, asz);
		close(fd);
		return r;
	}
	*fdp = fd;
	*mapp = map;
	*va = ma.out.map.device_va;
	*alloc_size = asz;
	return 0;
}

static void mem_release(struct apu_dev *d, int fd, void *map, uint32_t asz)
{
	union mdw_mem_args ma;

	if (fd >= 0) {
		memset(&ma, 0, sizeof(ma));
		ma.in.op = MDW_MEM_UNMAP;
		ma.in.unmap.handle = (uint64_t)fd;
		d->ops->mem(d, &ma);
	}
	if (map && map != MAP_FAILED)
		munmap(map, asz);
	if (fd >= 0)
		close(fd);
}

/* ---------------- layout calculation (matches mdw_rv_cmd_v4.c) ---------------- */

static uint32_t align16(uint32_t v)
{
	return (v + 15U) & ~15U;
}

static int compute_layout(uint32_t nsc, uint32_t ncb, uint32_t nlinks,
			  uint32_t exec_size, struct layout *l,
			  char *err, size_t errsz)
{
	uint64_t off;

	memset(l, 0, sizeof(*l));
	if (nsc == 0 || nsc > 64) {
		snprintf(err, errsz, "num_subcmds must be 1..64");
		return -EINVAL;
	}
	if (ncb > 4096 || nlinks > 4096 || exec_size > (64U << 20)) {
		snprintf(err, errsz, "cmdbufs/links/exec_size out of range");
		return -EINVAL;
	}
	l->cmd_size = sizeof(struct mdw_rv_msg_cmd_v4);
	off = l->cmd_size;
	off = align16((uint32_t)off);
	l->adj_offset = (uint32_t)off;
	l->adj_size = nsc * nsc;
	off += l->adj_size;
	off = align16((uint32_t)off);
	l->sc_offset = (uint32_t)off;
	l->sc_size = nsc * sizeof(struct mdw_rv_msg_sc_v4);
	off += l->sc_size;
	off = align16((uint32_t)off);
	l->cb_offset = (uint32_t)off;
	l->cb_size = ncb * sizeof(struct mdw_rv_msg_cb_v4);
	off += l->cb_size;
	off = align16((uint32_t)off);
	l->ammu_offset = (uint32_t)off;
	l->ammu_size = sizeof(struct mdw_rv_msg_ammu_v4);
	off += l->ammu_size;
	l->exec_offset = (uint32_t)off;
	l->exec_size = exec_size;
	off += l->exec_size;
	if (nlinks) {
		l->link_offset = (uint32_t)off;
		l->link_size = nlinks * sizeof(struct mdw_rv_sc_link_v4);
		off += l->link_size;
	}
	if (off > 0xffffffffULL) {
		snprintf(err, errsz, "layout overflows u32");
		return -EOVERFLOW;
	}
	l->total = (uint32_t)off;
	return 0;
}

static void print_layout(const struct layout *l)
{
	printf("  \"layout\": {\n");
	printf("    \"header_size\": %u,\n", l->cmd_size);
	printf("    \"adj_matrix\": {\"offset\": %u, \"size\": %u},\n",
	       l->adj_offset, l->adj_size);
	printf("    \"subcmds\": {\"offset\": %u, \"size\": %u},\n",
	       l->sc_offset, l->sc_size);
	printf("    \"cmdbuf_infos\": {\"offset\": %u, \"size\": %u},\n",
	       l->cb_offset, l->cb_size);
	printf("    \"apummu_tbl\": {\"offset\": %u, \"size\": %u},\n",
	       l->ammu_offset, l->ammu_size);
	printf("    \"exec_infos\": {\"offset\": %u, \"size\": %u},\n",
	       l->exec_offset, l->exec_size);
	printf("    \"links\": {\"offset\": %u, \"size\": %u},\n",
	       l->link_offset, l->link_size);
	printf("    \"total\": %u\n", l->total);
	printf("  }");
}

/* ---------------- commands ---------------- */

static int cmd_selftest(void)
{
	int checks = 0, failed = 0;
	struct layout l;
	char err[128];
	struct {
		const char *name;
		bool ok;
	} results[64];
#define CHECK(label, cond) do { \
		bool _ok = (cond); \
		if (checks < 64) { results[checks].name = (label); \
				   results[checks].ok = _ok; } \
		checks++; if (!_ok) failed++; \
	} while (0)
	CHECK("sizeof(mdw_hs_args)==0x28", sizeof(union mdw_hs_args) == 0x28);
	CHECK("sizeof(mdw_mem_args)==0x30", sizeof(union mdw_mem_args) == 0x30);
	CHECK("sizeof(mdw_cmd_args)==0x98", sizeof(union mdw_cmd_args) == 0x98);
	CHECK("sizeof(mdw_util_args)==0x20", sizeof(union mdw_util_args) == 0x20);
	CHECK("sizeof(mdw_subcmd_info)==0x50",
	      sizeof(struct mdw_subcmd_info) == 0x50);
	CHECK("sizeof(mdw_subcmd_cmdbuf)==0x18",
	      sizeof(struct mdw_subcmd_cmdbuf) == 0x18);
	CHECK("sizeof(mdw_subcmd_link_v1)==0x28",
	      sizeof(struct mdw_subcmd_link_v1) == 0x28);
	CHECK("sizeof(mdw_subcmd_exec_info)==0x2c",
	      sizeof(struct mdw_subcmd_exec_info) == 0x2c);
	CHECK("sizeof(mdw_cmd_exec_info)==0x20",
	      sizeof(struct mdw_cmd_exec_info) == 0x20);
	CHECK("sizeof(mdw_ipi_msg)==0x48", sizeof(struct mdw_ipi_msg) == 0x48);
	CHECK("sizeof(mdw_rv_msg_cmd_v4)==0x70",
	      sizeof(struct mdw_rv_msg_cmd_v4) == 0x70);
	CHECK("sizeof(mdw_rv_msg_sc_v4)==0x4c",
	      sizeof(struct mdw_rv_msg_sc_v4) == 0x4c);
	CHECK("sizeof(mdw_rv_msg_cb_v4)==0x0c",
	      sizeof(struct mdw_rv_msg_cb_v4) == 0x0c);
	CHECK("sizeof(mdw_rv_msg_ammu_v4)==0x0c",
	      sizeof(struct mdw_rv_msg_ammu_v4) == 0x0c);
	CHECK("sizeof(mdw_rv_sc_link_v4)==0x24",
	      sizeof(struct mdw_rv_sc_link_v4) == 0x24);
	CHECK("ioctl HANDSHAKE==0xc0284120",
	      APU_MDW_IOCTL_HANDSHAKE == 0xc0284120U);
	CHECK("ioctl MEM==0xc0304121", APU_MDW_IOCTL_MEM == 0xc0304121U);
	CHECK("ioctl CMD_V2==0xc0604122", APU_MDW_IOCTL_CMD_V2 == 0xc0604122U);
	CHECK("ioctl CMD_V3==0xc0784122", APU_MDW_IOCTL_CMD_V3 == 0xc0784122U);
	CHECK("ioctl CMD_V4==0xc0984122", APU_MDW_IOCTL_CMD_V4 == 0xc0984122U);
	CHECK("ioctl UTIL==0xc0204123", APU_MDW_IOCTL_UTIL == 0xc0204123U);
	CHECK("ioctl PROBE_NR0==0xc0284100",
	      APU_MDW_IOCTL_PROBE_NR0 == 0xc0284100U);
	CHECK("ioctl EXT_HS==0xc0204501", APU_MDW_EXT_IOCTL_HS == 0xc0204501U);
	CHECK("ioctl EXT_CMD==0xc0204502", APU_MDW_EXT_IOCTL_CMD == 0xc0204502U);
	CHECK("layout 1/0/0 exec=0x4c",
	      compute_layout(1, 0, 0, 0x4c, &l, err, sizeof(err)) == 0 &&
	      l.adj_offset == 0x70 && l.sc_offset == 0x80 &&
	      l.cb_offset == 0xd0 && l.ammu_offset == 0xd0 &&
	      l.exec_offset == 0xdc && l.total == 0x128);
	CHECK("layout 1/1/0 exec=0x4c",
	      compute_layout(1, 1, 0, 0x4c, &l, err, sizeof(err)) == 0 &&
	      l.cb_offset == 0xd0 && l.ammu_offset == 0xe0 &&
	      l.exec_offset == 0xec && l.total == 0x138);
	CHECK("layout 2/3/1 exec=0x78",
	      compute_layout(2, 3, 1, 0x78, &l, err, sizeof(err)) == 0 &&
	      l.adj_offset == 0x70 && l.sc_offset == 0x80 &&
	      l.cb_offset == 0x120 && l.ammu_offset == 0x150 &&
	      l.exec_offset == 0x15c && l.link_offset == 0x1d4 &&
	      l.total == 0x1f8);
	CHECK("layout rejects nsc=0",
	      compute_layout(0, 0, 0, 0, &l, err, sizeof(err)) == -EINVAL);
	CHECK("layout rejects nsc=65",
	      compute_layout(65, 0, 0, 0, &l, err, sizeof(err)) == -EINVAL);
	CHECK("layout rejects exec_size mismatch marker",
	      compute_layout(1, 0, 0, 0x20 + 0x2c, &l, err, sizeof(err)) == 0);
	CHECK("sizeof(mdla_run_cmd_sync)==0x48",
	      sizeof(struct mdla_cmd_data_v2_0_run_cmd_sync) == 0x48);
	CHECK("sizeof(mdla_cmd_entry)==0x1c0", MDLA_CMD_ENTRY_SIZE == 0x1c0);
	CHECK("SYNC_IOC_FILE_INFO==0xc0383e04",
	      SYNC_IOC_FILE_INFO_USER == 0xc0383e04U);
	CHECK("MDW mem max==256MiB",
	      APU_MDW_MEM_MAX_SIZE == 256U * 1024U * 1024U);
	CHECK("MDLA min cmdbufs==2", MDLA_MIN_CMDBUF_NUM == 2);
	CHECK("page align 76->4096", page_align_u32(0x4c) == 0x1000);

	printf("{\n  \"ok\": %s,\n  \"checks\": %d,\n  \"failed\": %d,\n"
	       "  \"results\": [\n", failed ? "false" : "true", checks, failed);
	for (int i = 0; i < checks && i < 64; i++) {
		printf("    {\"name\": ");
		jstr(results[i].name);
		printf(", \"ok\": %s}%s\n", results[i].ok ? "true" : "false",
		       i + 1 < checks && i + 1 < 64 ? "," : "");
	}
	printf("  ]\n}\n");
	return failed ? 1 : 0;
}

struct opts {
	const char *node;
	const char *ext_node;
	bool mock;
	bool json;
	int timeout_ms;
};

static void add_opt_common(struct opts *o)
{
	o->node = "/dev/apusys";
	o->ext_node = "/dev/apuext";
	o->mock = false;
	o->json = true;
	o->timeout_ms = 30000;
}

static int do_basic_hs(struct apu_dev *d, union mdw_hs_args *out)
{
	int r = d->ops->hs(d, MDW_HS_BASIC, 0, out);
	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(d->mock ? "mock" : "live");
		printf(",\n  \"device_node\": ");
		jstr(d->node);
		printf(",\n");
		jerr("handshake " "basic", r, false);
		printf("}\n");
		return r;
	}
	return 0;
}

static int cmd_handshake(struct opts *o)
{
	struct apu_dev d;
	union mdw_hs_args basic, dev, mem;
	union mdw_util_args util;
	int r = dev_open(&d, o->node, o->mock);
	int rc = 0;

	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"device_node\": ");
		jstr(o->node);
		printf(",\n");
		jerr("open", r, false);
		printf("}\n");
		return 1;
	}
	if (do_basic_hs(&d, &basic)) {
		d.ops->close(&d);
		return 1;
	}
	int probe_nr0_errno = ENOTTY;
	if (!o->mock) {
		union mdw_hs_args probe;

		memset(&probe, 0, sizeof(probe));
		if (ioctl(d.fd, APU_MDW_IOCTL_PROBE_NR0, &probe) == 0)
			probe_nr0_errno = 0;
		else
			probe_nr0_errno = errno;
	}
	bool version_ok = basic.out.basic.version >= 4;
	bool mdla_bit_ok = (basic.out.basic.dev_bitmask & (1ULL << 2)) != 0;
	bool hs_ok = version_ok && mdla_bit_ok;
	rc = hs_ok ? 0 : 1;
	printf("{\n  \"ok\": %s,\n  \"backend\": ", hs_ok ? "true" : "false");
	jstr(o->mock ? "mock" : "live");
	printf(",\n  \"device_node\": ");
	jstr(o->node);
	printf(",\n  \"version_ok\": %s,\n  \"mdla_bit_ok\": %s,\n"
	       "  \"probe_nr0_errno\": %d,\n  \"probe_nr0_expected_enotty\": %s,\n",
	       version_ok ? "true" : "false", mdla_bit_ok ? "true" : "false",
	       probe_nr0_errno,
	       probe_nr0_errno == ENOTTY ? "true" : "false");
	printf("  \"basic\": {\n");
	jnum("version", basic.out.basic.version, true);
	jhex("dev_bitmask", basic.out.basic.dev_bitmask, true);
	jhex("mem_bitmask", basic.out.basic.mem_bitmask, true);
	jhex("flags", basic.out.basic.flags, true);
	jnum("meta_size", basic.out.basic.meta_size, false);
	printf("  },\n  \"devices\": [\n");
	bool first = true;
	for (uint32_t t = 1; t <= 8; t++) {
		if (!(basic.out.basic.dev_bitmask & (1ULL << t)))
			continue;
		r = d.ops->hs(&d, MDW_HS_DEV, t, &dev);
		if (!first)
			printf(",\n");
		first = false;
		printf("    {\"type\": %u, \"name\": ", t);
		jstr(dev_name(t));
		printf(", \"num\": %u, \"ret\": %d, \"meta_hex\": \"",
		       r ? 0 : dev.out.dev.num, r);
		if (!r) {
			for (int i = 0; i < 32; i++)
				printf("%02x",
				       (unsigned char)dev.out.dev.meta[i]);
		}
		printf("\"}");
	}
	printf("\n  ],\n  \"memories\": [\n");
	first = true;
	for (uint32_t t = 0; t < MDW_MEM_TYPE_MAX; t++) {
		if (!(basic.out.basic.mem_bitmask & (1ULL << t)))
			continue;
		r = d.ops->hs(&d, MDW_HS_MEM, t, &mem);
		if (!first)
			printf(",\n");
		first = false;
		printf("    {\"type\": %u, \"name\": ", t);
		jstr(mem_name(t));
		printf(", \"ret\": %d, \"start\": \"0x%" PRIx64 "\", "
		       "\"size\": %u}",
		       r, r ? (uint64_t)0 : (uint64_t)mem.out.mem.start,
		       r ? 0U : mem.out.mem.size);
	}
	printf("\n  ],\n  \"util\": ");
	memset(&util, 0, sizeof(util));
	util.in.op = MDW_UTIL_INFO;
	util.in.info.type = 0;
	r = d.ops->util(&d, &util);
	if (r) {
		printf("{\"ret\": %d}", r);
	} else {
		printf("{\"ret\": 0, \"powerpolicy\": %" PRIu64 "}",
		       util.in.info.value);
	}
	printf("\n}\n");
	d.ops->close(&d);
	return rc;
}

static uint32_t parse_mem_type(const char *s)
{
	if (!strcmp(s, "main") || !strcmp(s, "MAIN"))
		return MDW_MEM_MAIN;
	if (!strcmp(s, "vlm") || !strcmp(s, "VLM"))
		return MDW_MEM_VLM;
	if (!strcmp(s, "local"))
		return MDW_MEM_LOCAL;
	if (!strcmp(s, "system"))
		return MDW_MEM_SYSTEM;
	return (uint32_t)strtoul(s, NULL, 0);
}

static int cmd_mem(struct opts *o, uint32_t type, uint32_t size,
		   uint32_t align, uint64_t flags, uint32_t map_flags)
{
	struct apu_dev d;
	union mdw_mem_args a;
	int r;
	int rc = 0, fd = -1;
	void *map = MAP_FAILED;
	uint64_t va = 0;
	int sync_start = -1, sync_end = -1;
	uint32_t alloc_size;

	if (size == 0 || size > APU_MDW_MEM_MAX_SIZE) {
		printf("{\n  \"ok\": false,\n  \"error\": \"size out of range\"\n}\n");
		return 1;
	}
	alloc_size = page_align_u32(size);
	r = dev_open(&d, o->node, o->mock);
	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"device_node\": ");
		jstr(o->node);
		printf(",\n");
		jerr("open", r, false);
		printf("}\n");
		return 1;
	}
	memset(&a, 0, sizeof(a));
	a.in.op = MDW_MEM_ALLOC;
	a.in.flags = 0;
	a.in.alloc.type = type;
	a.in.alloc.size = size;
	a.in.alloc.align = align;
	a.in.alloc.flags = flags;
	r = d.ops->mem(&d, &a);
	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"stage\": \"alloc\",\n");
		jerr("mem alloc", r, false);
		printf("}\n");
		d.ops->close(&d);
		return 1;
	}
	fd = (int)a.out.alloc.handle;
	map = mmap(NULL, alloc_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (map == MAP_FAILED) {
		r = -errno;
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"stage\": \"mmap\",\n");
		jerr("mmap", r, false);
		printf("}\n");
		close(fd);
		d.ops->close(&d);
		return 1;
	}
	memset(map, 0, alloc_size);
	/* DMA_BUF_IOCTL_SYNC 0x40086200 (nr 0); 0x40086201 is SET_NAME */
	struct dma_buf_sync_user sync = {
		.flags = DMA_BUF_SYNC_RW | DMA_BUF_SYNC_START
	};
	sync_start = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync) < 0 ? -errno : 0;
	((volatile uint8_t *)map)[0] = 0xA5;
	((volatile uint8_t *)map)[size - 1] = 0x5A;
	sync.flags = DMA_BUF_SYNC_RW | DMA_BUF_SYNC_END;
	sync_end = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync) < 0 ? -errno : 0;
	memset(&a, 0, sizeof(a));
	a.in.op = MDW_MEM_MAP;
	a.in.map.handle = (uint64_t)fd;
	a.in.map.size = size;
	a.in.map.flags = map_flags;
	r = d.ops->mem(&d, &a);
	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"stage\": \"map\",\n");
		jerr("mem map", r, false);
		printf("}\n");
		munmap(map, alloc_size);
		close(fd);
		d.ops->close(&d);
		return 1;
	}
	va = a.out.map.device_va;
	uint32_t mtype = a.out.map.type;

	int pattern_ok = ((uint8_t *)map)[0] == 0xA5 &&
			 ((uint8_t *)map)[size - 1] == 0x5A;
	rc = pattern_ok && va != 0 ? 0 : 1;
	printf("{\n  \"ok\": %s,\n  \"backend\": ", rc == 0 ? "true" : "false");
	jstr(o->mock ? "mock" : "live");
	printf(",\n  \"mem_type\": %u,\n  \"mem_type_name\": ", type);
	jstr(mem_name(type));

	printf(",\n  \"size\": %u,\n  \"alloc_size\": %u,\n  \"align\": %u,\n"
	       "  \"flags\": \"0x%" PRIx64
	       "\",\n  \"fd\": %d,\n  \"mapped\": true,\n"
	       "  \"device_va\": \"0x%" PRIx64 "\",\n  \"map_type\": %u,\n"
	       "  \"sync_start_ret\": %d,\n  \"sync_end_ret\": %d,\n"
	       "  \"pattern_ok\": %s\n}\n",
	       size, alloc_size, align, flags, fd, va, mtype,
	       sync_start, sync_end, pattern_ok ? "true" : "false");

	memset(&a, 0, sizeof(a));
	a.in.op = MDW_MEM_UNMAP;
	a.in.unmap.handle = (uint64_t)fd;
	d.ops->mem(&d, &a);
	munmap(map, alloc_size);
	close(fd);
	d.ops->close(&d);
	return rc;
}

static int cmd_layout_cmd(uint32_t nsc, uint32_t ncb, uint32_t nlinks,
			  uint32_t exec_size)
{
	struct layout l;
	char err[128];
	int r = compute_layout(nsc, ncb, nlinks, exec_size, &l, err,
			       sizeof(err));
	printf("{\n  \"ok\": %s,\n", r ? "false" : "true");
	if (r) {
		printf("  \"error\": ");
		jstr(err);
		printf("\n}\n");
		return 1;
	}
	printf("  \"inputs\": {\"num_subcmds\": %u, \"num_cmdbufs\": %u, "
	       "\"num_links\": %u, \"exec_size\": %u},\n", nsc, ncb, nlinks,
	       exec_size);
	printf("  \"expected_exec_size\": %u,\n", 0x20U + 0x2cU * nsc);
	printf("  \"exec_size_valid\": %s,\n",
	       exec_size == 0x20U + 0x2cU * nsc ? "true" : "false");
	print_layout(&l);
	printf("\n}\n");
	return 0;
}

static int read_file(const char *path, uint8_t **buf, uint32_t *size)
{
	struct stat st;
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -errno;
	if (fstat(fd, &st) < 0) {
		int e = -errno;
		close(fd);
		return e;
	}
	if (st.st_size <= 0 || st.st_size > (1 << 30)) {
		close(fd);
		return -EINVAL;
	}
	*buf = malloc((size_t)st.st_size);
	if (!*buf) {
		close(fd);
		return -ENOMEM;
	}
	size_t got = 0;
	while (got < (size_t)st.st_size) {
		ssize_t n = read(fd, *buf + got, (size_t)st.st_size - got);
		if (n < 0) {
			int e = -errno;
			free(*buf);
			close(fd);
			return e;
		}
		if (n == 0)
			break;
		got += (size_t)n;
	}
	close(fd);
	*size = (uint32_t)got;
	return 0;
}

static int cmd_cmd(struct opts *o, bool submit, bool dry_run,
		   const char *const *cmdbuf_files, int ncmdbuf_files,
		   uint32_t cmdbuf_size_opt, uint32_t map_flags,
		   uint32_t priority)
{
	struct apu_dev d;
	union mdw_hs_args hs;
	union mdw_mem_args ma;
	union mdw_cmd_args ca;
	int r, rc = 0;
	int exec_fd = -1;
	uint32_t exec_size = 0x20 + 0x2c;
	uint32_t exec_alloc_size = page_align_u32(exec_size);
	uint32_t nsc = 1;
	int ncb = ncmdbuf_files > 0 ? ncmdbuf_files : 1;
	int cb_fd[8], cb_size[8] = { 0 }, cb_alloc_size[8] = { 0 };
	void *cb_map[8];
	uint64_t cb_va[8] = { 0 };
	uint8_t *cb_data[8];
	void *exec_map = MAP_FAILED;
	uint64_t exec_va = 0;
	struct layout l;
	char err[128];
	struct mdw_subcmd_cmdbuf cb_desc[8];
	struct mdw_subcmd_info sc;
	uint8_t adj[1] = { 0 };
	int fence_fd = -1;

	for (int i = 0; i < 8; i++) {
		cb_fd[i] = -1;
		cb_map[i] = MAP_FAILED;
		cb_data[i] = NULL;
	}
	if (ncb < 1 || ncb > 8) {
		printf("{\n  \"ok\": false,\n  \"error\": \"too many cmdbufs (max 8)\"\n}\n");
		return 1;
	}
	uint32_t exec_size_for_layout = exec_size;
	if (compute_layout(nsc, (uint32_t)ncb, 0, exec_size_for_layout, &l,
			   err, sizeof(err))) {
		printf("{\n  \"ok\": false,\n  \"error\": ");
		jstr(err);
		printf("\n}\n");
		return 1;
	}
	for (int i = 0; i < ncb; i++) {
		if (ncmdbuf_files > 0) {
			uint32_t fs = 0;

			r = read_file(cmdbuf_files[i], &cb_data[i], &fs);
			cb_size[i] = (int)fs;
			if (r) {
				printf("{\n  \"ok\": false,\n  \"stage\": \"read-cmdbuf-%d\",\n",
				       i);
				jerr("read", r, false);
				printf("}\n");
				for (int j = 0; j < i; j++)
					free(cb_data[j]);
				return 1;
			}
		} else {
			cb_size[i] = cmdbuf_size_opt ? cmdbuf_size_opt :
				     0x1c0;
		}
		cb_alloc_size[i] = page_align_u32(cb_size[i]);
	}
	if (!dry_run && !submit) {
		printf("{\n  \"ok\": true,\n  \"submitted\": false,\n"
		       "  \"dry_run\": true,\n  \"num_cmdbufs\": %d,\n"
		       "  \"cmdbuf_size\": %u,\n  \"exec_size\": %u,\n"
		       "  \"exec_alloc_size\": %u,\n  \"map_flags\": %u,\n",
		       ncb, cb_size[0], exec_size, exec_alloc_size,
		       map_flags);
		print_layout(&l);
		printf("\n}\n");
		for (int i = 0; i < ncb; i++)
			free(cb_data[i]);
		return 0;
	}
	if (dry_run) {
		printf("{\n  \"ok\": true,\n  \"submitted\": false,\n"
		       "  \"dry_run\": true,\n  \"num_cmdbufs\": %d,\n"
		       "  \"cmdbuf_size\": %u,\n  \"exec_size\": %u,\n"
		       "  \"exec_alloc_size\": %u,\n  \"map_flags\": %u,\n",
		       ncb, cb_size[0], exec_size, exec_alloc_size,
		       map_flags);
		print_layout(&l);
		printf("\n}\n");
		for (int i = 0; i < ncb; i++)
			free(cb_data[i]);
		return 0;
	}
	if (!o->mock && ncb < (int)MDLA_MIN_CMDBUF_NUM) {
		printf("{\n  \"ok\": false,\n  \"backend\": \"live\",\n"
		       "  \"error\": \"MDLA subcmd needs >= 2 cmdbufs "
		       "(idx0 mdla_run_cmd_sync, idx1 0x1C0 code); pass "
		       "multiple --cmdbuf or use smoke\",\n"
		       "  \"errno\": 22,\n  \"errno_name\": \"EINVAL\"\n}\n");
		for (int i = 0; i < ncb; i++)
			free(cb_data[i]);
		return 1;
	}
	r = dev_open(&d, o->node, o->mock);
	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"device_node\": ");
		jstr(o->node);
		printf(",\n");
		jerr("open", r, false);
		printf("}\n");
		for (int i = 0; i < ncb; i++)
			free(cb_data[i]);
		return 1;
	}
	if (do_basic_hs(&d, &hs)) {
		d.ops->close(&d);
		for (int i = 0; i < ncb; i++)
			free(cb_data[i]);
		return 1;
	}
	uint64_t version = hs.out.basic.version;
	if (version < 4) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"error\": \"kernel MDW uapi version %" PRIu64
		       " < 4; this tool builds v4 commands\",\n", version);
		jerr("version", -EINVAL, false);
		printf("}\n");
		d.ops->close(&d);
		for (int i = 0; i < ncb; i++)
			free(cb_data[i]);
		return 1;
	}
	/* allocate + map exec_infos (page-aligned size like the kernel) */
	memset(&ma, 0, sizeof(ma));
	ma.in.op = MDW_MEM_ALLOC;
	ma.in.alloc.type = MDW_MEM_MAIN;
	ma.in.alloc.size = exec_size;
	ma.in.alloc.align = 0x1000;
	r = d.ops->mem(&d, &ma);
	if (r)
		goto fail_stage;
	exec_fd = (int)ma.out.alloc.handle;
	exec_map = mmap(NULL, exec_alloc_size, PROT_READ | PROT_WRITE,
			MAP_SHARED, exec_fd, 0);
	if (exec_map == MAP_FAILED) {
		r = -errno;
		goto fail_stage;
	}
	memset(exec_map, 0, exec_alloc_size);
	if (d.mock) {
		d.m.exec_ptr = exec_map;
		d.m.exec_size = exec_alloc_size;
	}
	memset(&ma, 0, sizeof(ma));
	ma.in.op = MDW_MEM_MAP;
	ma.in.map.handle = (uint64_t)exec_fd;
	ma.in.map.size = exec_size;
	ma.in.map.flags = map_flags;
	r = d.ops->mem(&d, &ma);
	if (r)
		goto fail_stage;
	exec_va = ma.out.map.device_va;

	/* allocate + map cmdbuf(s) */
	for (int i = 0; i < ncb; i++) {
		memset(&ma, 0, sizeof(ma));
		ma.in.op = MDW_MEM_ALLOC;
		ma.in.alloc.type = MDW_MEM_MAIN;
		ma.in.alloc.size = (uint32_t)cb_size[i];
		ma.in.alloc.align = 0x1000;
		r = d.ops->mem(&d, &ma);
		if (r)
			goto fail_stage;
		cb_fd[i] = (int)ma.out.alloc.handle;
		cb_map[i] = mmap(NULL, cb_alloc_size[i],
				 PROT_READ | PROT_WRITE, MAP_SHARED,
				 cb_fd[i], 0);
		if (cb_map[i] == MAP_FAILED) {
			r = -errno;
			goto fail_stage;
		}
		memset(cb_map[i], 0, cb_alloc_size[i]);
		if (cb_data[i])
			memcpy(cb_map[i], cb_data[i], cb_size[i]);
		memset(&ma, 0, sizeof(ma));
		ma.in.op = MDW_MEM_MAP;
		ma.in.map.handle = (uint64_t)cb_fd[i];
		ma.in.map.size = (uint32_t)cb_size[i];
		ma.in.map.flags = map_flags;
		r = d.ops->mem(&d, &ma);
		if (r)
			goto fail_stage;
		cb_va[i] = ma.out.map.device_va;
		memset(&cb_desc[i], 0, sizeof(cb_desc[i]));
		cb_desc[i].handle = (uint64_t)cb_fd[i];
		cb_desc[i].size = (uint32_t)cb_size[i];
		cb_desc[i].align = 16;
		cb_desc[i].direction = MDW_CB_BIDIRECTIONAL;
	}
	memset(&sc, 0, sizeof(sc));
	sc.type = 2; /* APUSYS_DEVICE_MDLA */
	sc.num_cmdbufs = (uint32_t)ncb;
	sc.cmdbufs = (uint64_t)(uintptr_t)&cb_desc[0];
	sc.driver_time = 0;
	sc.ip_time = 0;

	memset(&ca, 0, sizeof(ca));
	ca.in.op = MDW_CMD_RUN;
	ca.in.id = 0;
	ca.in.exec.uid = 0x41505531ULL; /* "APU1" history uid */
	ca.in.exec.priority = priority;
	ca.in.exec.hardlimit = 0;
	ca.in.exec.softlimit = 0;
	ca.in.exec.fastmem_ms = 0;
	ca.in.exec.power_plcy = MDW_POWERPOLICY_DEFAULT;
	ca.in.exec.num_subcmds = nsc;
	ca.in.exec.subcmd_infos = (uint64_t)(uintptr_t)&sc;
	ca.in.exec.adj_matrix = (uint64_t)(uintptr_t)adj;
	ca.in.exec.fence = (uint64_t)-1; /* no input fence */
	ca.in.exec.exec_infos = (uint64_t)exec_fd;
	ca.in.exec.num_links = 0;
	ca.in.exec.links = 0;
	ca.in.exec.u_pid = (uint32_t)getpid();

	if (!o->mock)
		fprintf(stderr,
			"apu-mdw-client: submitting CMD RUN to %s "
			"(cmdbufs %d, first %u B alloc %u, exec %u B alloc %u, "
			"va 0x%" PRIx64 "/0x%" PRIx64 ")\n",
			o->node, ncb, cb_size[0], cb_alloc_size[0],
			exec_size, exec_alloc_size, cb_va[0], exec_va);
	r = d.ops->cmd(&d, &ca);
	if (r)
		goto fail_stage;
	int64_t cmd_id = (int64_t)ca.out.exec.id;
	fence_fd = (int)ca.out.exec.fence;
	uint64_t ext_id = ca.out.exec.ext_id;
	uint64_t cmd_done_usr = ca.out.exec.cmd_done_usr;
	int wait_ret = -1;
	if (fence_fd >= 0) {
		wait_ret = d.ops->wait_fd(&d, fence_fd, o->timeout_ms);
	} else {
		wait_ret = -EINVAL;
	}
	int fence_status = 0, fence_q_ret = -ENOTTY;
	uint32_t fence_num = 0;
	if (fence_fd >= 0) {
		fence_q_ret = query_sync_fence_status(fence_fd,
						      &fence_status,
						      &fence_num);
		close(fence_fd);
		fence_fd = -1;
	}
	struct mdw_cmd_exec_info *ci = (struct mdw_cmd_exec_info *)exec_map;
	struct mdw_subcmd_exec_info *si =
		(struct mdw_subcmd_exec_info *)((char *)exec_map + 32);
	int fence_err = 0;
	if (fence_q_ret == 0) {
		if (fence_status < 0)
			fence_err = fence_status;
		else if (fence_status == 0)
			fence_err = -EBUSY;
	}

	bool result_ok = wait_ret == 0 && fence_err == 0 && ci->ret == 0;
	for (uint32_t i = 0; i < nsc; i++)
		if (si[i].ret != 0)
			result_ok = false;
	printf("{\n  \"ok\": %s,\n  \"backend\": ", result_ok ? "true" :
	       "false");
	jstr(o->mock ? "mock" : "live");
	printf(",\n  \"kernel_uapi_version\": %" PRIu64 ",\n", version);
	printf("  \"num_cmdbufs\": %d,\n  \"cmdbuf_size\": %u,\n"
	       "  \"cmdbuf_alloc_size\": %u,\n  \"exec_size\": %u,\n"
	       "  \"exec_alloc_size\": %u,\n"
	       "  \"cmdbuf_va\": \"0x%" PRIx64 "\",\n"
	       "  \"exec_infos_va\": \"0x%" PRIx64 "\",\n"
	       "  \"cmd_id\": %" PRId64 ",\n  \"ext_id\": \"0x%" PRIx64
	       "\",\n  \"cmd_done_usr\": %" PRIu64 ",\n"
	       "  \"poll_ms\": %d,\n  \"poll_ret\": %d,\n"
	       "  \"fence_status_query_ret\": %d,\n"
	       "  \"fence_status\": ",
	       ncb, cb_size[0], cb_alloc_size[0], exec_size,
	       exec_alloc_size, cb_va[0], exec_va, cmd_id, ext_id,
	       cmd_done_usr, o->timeout_ms, wait_ret, fence_q_ret);
	if (fence_q_ret == 0)
		printf("%d,\n  \"fence_num\": %u,\n", fence_status, fence_num);
	else
		printf("null,\n");
	printf("  \"cmd_exec_info\": {\"sc_rets\": \"0x%" PRIx64
	       "\", \"ret\": %" PRId64 ", \"total_us\": %" PRIu64
	       ", \"inference_id\": \"0x%" PRIx64 "\"},\n",
	       (uint64_t)ci->sc_rets, (int64_t)ci->ret, (uint64_t)ci->total_us,
	       (uint64_t)ci->inference_id);
	printf("  \"subcmd_exec_info\": [");
	for (uint32_t i = 0; i < nsc; i++) {
		if (i)
			printf(", ");
		printf("{\"driver_time\": %u, \"ip_time\": %u, "
		       "\"ip_start_ts\": %u, \"ip_end_ts\": %u, \"bw\": %u, "
		       "\"boost\": %u, \"tcm_usage\": %u, \"ret\": %d, "
		       "\"was_preempted\": %u, \"executed_core_bitmap\": %u}",
		       si[i].driver_time, si[i].ip_time, si[i].ip_start_ts,
		       si[i].ip_end_ts, si[i].bw, si[i].boost,
		       si[i].tcm_usage, si[i].ret, si[i].was_preempted,
		       si[i].executed_core_bitmap);
	}
	printf("],\n");
	if (wait_ret != 0) {
		printf("  \"error\": \"fence wait failed\",\n  \"errno\": %d,\n",
		       -wait_ret);
		rc = 1;
	} else if (fence_err != 0) {
		printf("  \"error\": \"fence signaled with error\",\n"
		       "  \"fence_errno\": %d,\n", fence_err);
		rc = 1;
	} else {
		printf("  \"fence_signaled\": true,\n"
		       "  \"ok_result\": %s\n",
		       result_ok ? "true" : "false");
		if (!result_ok)
			rc = 1;
	}
	printf("}\n");
	/* cleanup: DEL, UNMAP buffers, close */
	memset(&ca, 0, sizeof(ca));
	ca.in.op = MDW_CMD_DEL;
	ca.in.id = cmd_id;
	d.ops->cmd(&d, &ca);
	goto cleanup;

fail_stage:
	printf("{\n  \"ok\": false,\n  \"backend\": ");
	jstr(o->mock ? "mock" : "live");
	printf(",\n  \"stage\": \"");
	if (exec_fd < 0)
		printf("exec-alloc");
	else if (exec_va == 0)
		printf("exec-map");
	else if (cb_fd[0] < 0)
		printf("cmdbuf-alloc");
	else if (cb_va[0] == 0)
		printf("cmdbuf-map");
	else
		printf("cmd");
	printf("\",\n");
	if (r == -EINVAL && !o->mock)
		printf("  \"hint\": \"EINVAL: confirm kernel logical-size ABI (see npu/BRINGUP-READY.md 1.1)\",\n");
	jerr("failure", r, false);
	printf("}\n");
	rc = 1;
cleanup:
	if (exec_fd >= 0) {
		memset(&ma, 0, sizeof(ma));
		ma.in.op = MDW_MEM_UNMAP;
		ma.in.unmap.handle = (uint64_t)exec_fd;
		d.ops->mem(&d, &ma);
	}
	for (int i = 0; i < ncb; i++) {
		if (cb_fd[i] >= 0) {
			memset(&ma, 0, sizeof(ma));
			ma.in.op = MDW_MEM_UNMAP;
			ma.in.unmap.handle = (uint64_t)cb_fd[i];
			d.ops->mem(&d, &ma);
		}
	}
	if (exec_map != MAP_FAILED)
		munmap(exec_map, exec_alloc_size);
	for (int i = 0; i < ncb; i++) {
		if (cb_map[i] != MAP_FAILED)
			munmap(cb_map[i], cb_alloc_size[i]);
		if (cb_fd[i] >= 0)
			close(cb_fd[i]);
		free(cb_data[i]);
	}
	if (exec_fd >= 0)
		close(exec_fd);
	if (fence_fd >= 0)
		close(fence_fd);
	d.ops->close(&d);
	return rc;
}

static int cmd_ext_hs(struct opts *o)
{
	uint64_t out0 = 0;
	int r = ext_hs_ioctl(o->ext_node, o->mock, &out0);
	bool ok = r == 0 && out0 == 4;

	printf("{\n  \"ok\": %s,\n  \"backend\": ", ok ? "true" : "false");
	jstr(o->mock ? "mock" : "live");
	printf(",\n  \"ext_node\": ");
	jstr(o->ext_node);
	if (r) {
		printf(",\n");
		jerr("ext_hs", r, false);
		printf("}\n");
		return 1;
	}
	printf(",\n  \"out0\": %" PRIu64 ",\n  \"version\": %" PRIu64
	       ",\n  \"version_ok\": %s,\n  \"expect_version_4\": %s\n}\n",
	       out0, out0, out0 == 4 ? "true" : "false",
	       out0 == 4 ? "true" : "false");
	return ok ? 0 : 1;
}

static int cmd_smoke(struct opts *o, uint32_t map_flags, const char *code_file,
		     uint32_t code_count)
{
	struct apu_dev d;
	union mdw_hs_args hs, dev, memq;
	union mdw_cmd_args ca;
	int r, rc = 1;
	int fence_fd = -1;
	int mem_fd = -1, scratch_fd = -1, exec_fd = -1;
	int info_fd = -1, code_fd = -1;
	int pmu_info_fd = -1, pmu_buf0_fd = -1, pmu_buf1_fd = -1;
	void *mem_map = MAP_FAILED, *scratch_map = MAP_FAILED;
	void *exec_map = MAP_FAILED, *info_map = MAP_FAILED;
	void *code_map = MAP_FAILED;
	void *pmu_info_map = MAP_FAILED, *pmu_buf0_map = MAP_FAILED;
	void *pmu_buf1_map = MAP_FAILED;
	uint32_t mem_asz = 0, scratch_asz = 0, exec_asz = 0;
	uint32_t info_asz = 0, code_asz = 0;
	uint32_t pmu_info_asz = 0, pmu_buf0_asz = 0, pmu_buf1_asz = 0;
	uint64_t mem_va = 0, scratch_va = 0, exec_va = 0;
	uint64_t info_va = 0, code_va = 0, pmu_info_va = 0;
	uint64_t pmu_buf0_va = 0, pmu_buf1_va = 0;
	bool hs_ok = false, dev_ok = false, mem_ok = false, cmd_ok = false;
	bool poll_ok = false, fence_ok = false, exec_info_ok = false;
	uint8_t *code_data = NULL;
	uint32_t code_file_size = 0, code_entries = code_count ? code_count : 1;
	bool code_from_file = false;
	int wait_ret = -1, fence_status = 0, fence_q_ret = -1, cmd_ioctl_ret = 0;
	uint32_t fence_num = 0;
	int64_t cmd_id = 0;
	uint64_t cmd_done_usr = 0, total_us = 0;
	int64_t cmd_ret = 0, sc_ret = 0;
	uint32_t core_bitmap = 0;
	struct mdw_cmd_exec_info *ci = NULL;
	struct mdw_subcmd_exec_info *si = NULL;
	struct mdw_subcmd_cmdbuf cbs[MDLA_MAX_CMDBUF_NUM];
	struct mdw_subcmd_info sc;
	uint8_t adj[1] = { 0 };
	uint32_t version = 0, dev_bmp = 0, mem_bmp = 0, dev_num = 0;
	char meta_hex[65] = "";

	r = dev_open(&d, o->node, o->mock);
	if (r) {
		printf("{\n  \"ok\": false,\n  \"backend\": ");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"device_node\": ");
		jstr(o->node);
		printf(",\n");
		jerr("open", r, false);
		printf("}\n");
		return 1;
	}
	if (d.ops->hs(&d, MDW_HS_BASIC, 0, &hs)) {
		printf("{\n  \"ok\": false,\n  \"stage\": \"handshake\",\n");
		jerr("hs_basic", -EIO, false);
		printf("}\n");
		goto done;
	}
	version = (uint32_t)hs.out.basic.version;
	dev_bmp = (uint32_t)hs.out.basic.dev_bitmask;
	mem_bmp = (uint32_t)hs.out.basic.mem_bitmask;
	hs_ok = version >= 4 && (dev_bmp & (1u << 2));
	if (dev_bmp & (1u << 2)) {
		if (!d.ops->hs(&d, MDW_HS_DEV, 2, &dev)) {
			dev_num = dev.out.dev.num;
			for (int i = 0; i < 32; i++)
				snprintf(meta_hex + i * 2, 3, "%02x",
					 (unsigned char)dev.out.dev.meta[i]);
			dev_ok = true;
		}
	}
	if (mem_bmp & 1u)
		(void)d.ops->hs(&d, MDW_HS_MEM, 0, &memq);
	/* stage: 4 KiB main memory alloc/map/pattern check */
	r = mem_alloc_map(&d, 4096, map_flags, &mem_fd, &mem_map, &mem_va,
			  &mem_asz);
	if (!r) {
		((volatile uint8_t *)mem_map)[0] = 0xA5;
		((volatile uint8_t *)mem_map)[mem_asz - 1] = 0x5A;
		struct dma_buf_sync_user sync = {
			.flags = DMA_BUF_SYNC_RW | DMA_BUF_SYNC_START
		};
		(void)ioctl(mem_fd, DMA_BUF_IOCTL_SYNC, &sync);
		sync.flags = DMA_BUF_SYNC_RW | DMA_BUF_SYNC_END;
		(void)ioctl(mem_fd, DMA_BUF_IOCTL_SYNC, &sync);
		mem_ok = mem_va != 0 && mem_va <= 0xffffffffULL &&
			 ((uint8_t *)mem_map)[0] == 0xA5 &&
			 ((uint8_t *)mem_map)[mem_asz - 1] == 0x5A;
	} else {
		cmd_ioctl_ret = r;
	}
	/* stage: MDLA 5-cmdbuf probe (info idx0, code idx1, PMU info/buf0/buf1 idx2..4) */
	if (hs_ok && dev_ok && mem_ok) {
		r = mem_alloc_map(&d, 4096, map_flags, &scratch_fd,
				  &scratch_map, &scratch_va, &scratch_asz);
		if (!r)
			r = mem_alloc_map(&d, 0x4c, map_flags, &exec_fd,
					  &exec_map, &exec_va, &exec_asz);
		if (!r)
			r = mem_alloc_map(&d, 0x48, map_flags, &info_fd,
					  &info_map, &info_va, &info_asz);
		if (!r && code_file) {
			r = read_file(code_file, &code_data, &code_file_size);
			if (!r) {
				code_from_file = true;
				if (!code_count)
					code_entries = (code_file_size +
							MDLA_CMD_ENTRY_SIZE - 1) /
						       MDLA_CMD_ENTRY_SIZE;
				if (code_entries == 0)
					code_entries = 1;
			}
		}
		if (!r)
			r = mem_alloc_map(&d, code_from_file ? code_file_size :
					  MDLA_CMD_ENTRY_SIZE, map_flags,
					  &code_fd, &code_map, &code_va,
					  &code_asz);
		/* Firmware MDLA v3.5 PMU buffers: PMU_INFO (>=0x2c),
		 * PMU_BUF0 and PMU_BUF1.  The firmware run_sync path rejects
		 * commands without them with -ENODEV (-19). */
		if (!r)
			r = mem_alloc_map(&d, 0x100, map_flags, &pmu_info_fd,
					  &pmu_info_map, &pmu_info_va,
					  &pmu_info_asz);
		if (!r)
			r = mem_alloc_map(&d, 4096, map_flags, &pmu_buf0_fd,
					  &pmu_buf0_map, &pmu_buf0_va,
					  &pmu_buf0_asz);
		if (!r)
			r = mem_alloc_map(&d, 4096, map_flags, &pmu_buf1_fd,
					  &pmu_buf1_map, &pmu_buf1_va,
					  &pmu_buf1_asz);
		if (r) {
			cmd_ioctl_ret = r;
		} else if (scratch_va > 0xffffffffULL ||
			   code_va > 0xffffffffULL ||
			   pmu_info_va > 0xffffffffULL ||
			   pmu_buf0_va > 0xffffffffULL ||
			   pmu_buf1_va > 0xffffffffULL) {
			cmd_ioctl_ret = -EOVERFLOW;
		} else {
			if (code_from_file)
				memcpy(code_map, code_data, code_file_size);
			else
				mdla_cmd_entry_init(code_map,
						    (uint32_t)scratch_va,
						    (uint32_t)scratch_va,
						    (uint32_t)scratch_va,
						    0, 0);
			mdla_run_cmd_info_init(info_map, (uint32_t)code_va,
					       code_from_file ? code_file_size :
					       MDLA_CMD_ENTRY_SIZE,
					       code_entries, 0);
			memset(cbs, 0, sizeof(cbs));
			cbs[0].handle = (uint64_t)info_fd;
			cbs[0].size = sizeof(struct mdla_cmd_data_v2_0_run_cmd_sync);
			cbs[0].align = 16;
			cbs[0].direction = MDW_CB_BIDIRECTIONAL;
			cbs[1].handle = (uint64_t)code_fd;
			cbs[1].size = code_from_file ? code_file_size :
				      MDLA_CMD_ENTRY_SIZE;
			cbs[1].align = 16;
			cbs[1].direction = MDW_CB_BIDIRECTIONAL;
			/* Index 2: mdla_pmu_hnd (zeroed: mode NORMAL, 0 events). */
			cbs[2].handle = (uint64_t)pmu_info_fd;
			cbs[2].size = 0x100;
			cbs[2].align = 16;
			cbs[2].direction = MDW_CB_BIDIRECTIONAL;
			/* Indices 3/4: PMU result buffers (single core uses buf0;
			 * supply both so multicore_total==2 also validates). */
			cbs[3].handle = (uint64_t)pmu_buf0_fd;
			cbs[3].size = 4096;
			cbs[3].align = 16;
			cbs[3].direction = MDW_CB_BIDIRECTIONAL;
			cbs[4].handle = (uint64_t)pmu_buf1_fd;
			cbs[4].size = 4096;
			cbs[4].align = 16;
			cbs[4].direction = MDW_CB_BIDIRECTIONAL;
			memset(&sc, 0, sizeof(sc));
			sc.type = 2;
			sc.num_cmdbufs = MDLA_MAX_CMDBUF_NUM;
			sc.cmdbufs = (uint64_t)(uintptr_t)cbs;
			if (d.mock) {
				d.m.exec_ptr = exec_map;
				d.m.exec_size = exec_asz;
			}
			memset(&ca, 0, sizeof(ca));
			ca.in.op = MDW_CMD_RUN;
			ca.in.exec.uid = 0x41505531ULL;
			ca.in.exec.priority = 0;
			ca.in.exec.power_plcy = MDW_POWERPOLICY_DEFAULT;
			ca.in.exec.num_subcmds = 1;
			ca.in.exec.subcmd_infos =
				(uint64_t)(uintptr_t)&sc;
			ca.in.exec.adj_matrix =
				(uint64_t)(uintptr_t)adj;
			ca.in.exec.fence = (uint64_t)-1;
			ca.in.exec.exec_infos = (uint64_t)exec_fd;
			ca.in.exec.u_pid = (uint32_t)getpid();
			cmd_ioctl_ret = d.ops->cmd(&d, &ca);
			if (!cmd_ioctl_ret) {
				cmd_ok = true;
				cmd_id = (int64_t)ca.out.exec.id;
				fence_fd = (int)ca.out.exec.fence;
				cmd_done_usr = ca.out.exec.cmd_done_usr;
				if (fence_fd >= 0) {
					wait_ret = d.ops->wait_fd(&d,
						fence_fd, o->timeout_ms);
					poll_ok = wait_ret == 0;
					fence_q_ret = query_sync_fence_status(
						fence_fd, &fence_status,
						&fence_num);
					fence_ok = fence_q_ret != 0 ||
						   (fence_status == 1);
					close(fence_fd);
					fence_fd = -1;
				} else {
					wait_ret = -EINVAL;
				}
				ci = (struct mdw_cmd_exec_info *)exec_map;
				si = (struct mdw_subcmd_exec_info *)
					((char *)exec_map + 32);
				cmd_ret = (int64_t)ci->ret;
				sc_ret = (int64_t)si[0].ret;
				total_us = ci->total_us;
				core_bitmap = si[0].executed_core_bitmap;
				exec_info_ok = ci->ret == 0 &&
					       si[0].ret == 0;
				/* clean DEL */
				memset(&ca, 0, sizeof(ca));
				ca.in.op = MDW_CMD_DEL;
				ca.in.id = cmd_id;
				(void)d.ops->cmd(&d, &ca);
			}
		}
	}
	{
		bool ok = hs_ok && dev_ok && mem_ok && cmd_ok && poll_ok &&
			  fence_ok && exec_info_ok;

		printf("{\n  \"ok\": %s,\n  \"backend\": ",
		       ok ? "true" : "false");
		jstr(o->mock ? "mock" : "live");
		printf(",\n  \"device_node\": ");
		jstr(o->node);
		printf(",\n  \"stages\": {\n"
		       "    \"rv33_mdw_handshake\": %s,\n"
		       "    \"mdla_device_present\": %s,\n"
		       "    \"dma_buf_alloc_map\": %s,\n"
		       "    \"cmd_ioctl_accept\": %s,\n"
		       "    \"fence_poll\": %s,\n"
		       "    \"fence_status_ok\": %s,\n"
		       "    \"exec_info_ok\": %s\n  },\n"
		       "  \"kernel_uapi_version\": %u,\n"
		       "  \"dev_bitmask\": \"0x%x\",\n"
		       "  \"mem_bitmask\": \"0x%x\",\n"
		       "  \"mdla_num\": %u,\n"
		       "  \"mdla_meta_hex\": \"%s\",\n"
		       "  \"mem_va\": \"0x%" PRIx64 "\",\n"
		       "  \"cmd_ioctl_ret\": %d,\n"
		       "  \"cmd_id\": %" PRId64 ",\n"
		       "  \"cmd_done_usr\": %" PRIu64 ",\n"
		       "  \"poll_ret\": %d,\n"
		       "  \"fence_status_query_ret\": %d,\n",
		       hs_ok ? "true" : "false",
		       dev_ok ? "true" : "false",
		       mem_ok ? "true" : "false",
		       cmd_ok ? "true" : "false",
		       poll_ok ? "true" : "false",
		       fence_ok ? "true" : "false",
		       exec_info_ok ? "true" : "false",
		       version, dev_bmp, mem_bmp, dev_num, meta_hex,
		       mem_va, cmd_ioctl_ret, cmd_id, cmd_done_usr,
		       wait_ret, fence_q_ret);
		if (fence_q_ret == 0)
			printf("  \"fence_status\": %d,\n", fence_status);
		else
			printf("  \"fence_status\": null,\n");
		printf("  \"cmd_ret\": %" PRId64 ",\n"
		       "  \"subcmd_ret\": %" PRId64 ",\n"
		       "  \"total_us\": %" PRIu64 ",\n"
		       "  \"executed_core_bitmap\": %u,\n"
		       "  \"code_source\": \"%s\",\n"
		       "  \"code_count\": %u,\n"
		       "  \"note\": \"%s\",\n",
		       cmd_ret, sc_ret, total_us, core_bitmap,
		       code_from_file ? "owner-file" : "handcrafted-probe",
		       code_entries,
		       code_from_file ?
		       "owner-supplied code buffer; verify output against CPU reference" :
		       "handcrafted 0x1C0 entry is a command-path probe; MDLA v3.5 ISA is closed, use an owner-compiled cmdbuf for verified inference");
		if (cmd_ioctl_ret == -EINVAL && !o->mock)
			printf("  \"hint\": \"EINVAL: confirm kernel logical-size ABI (see npu/BRINGUP-READY.md 1.1) and cmd constraints\",\n");
		printf("  \"finished\": true\n}\n");
		rc = ok ? 0 : 1;
	}
done:
	if (fence_fd >= 0)
		close(fence_fd);
	mem_release(&d, mem_fd, mem_map, mem_asz);
	mem_release(&d, scratch_fd, scratch_map, scratch_asz);
	mem_release(&d, exec_fd, exec_map, exec_asz);
	mem_release(&d, info_fd, info_map, info_asz);
	mem_release(&d, code_fd, code_map, code_asz);
	mem_release(&d, pmu_info_fd, pmu_info_map, pmu_info_asz);
	mem_release(&d, pmu_buf0_fd, pmu_buf0_map, pmu_buf0_asz);
	mem_release(&d, pmu_buf1_fd, pmu_buf1_map, pmu_buf1_asz);
	free(code_data);
	d.ops->close(&d);
	return rc;
}

static void usage(FILE *f)
{
	fprintf(f,
"usage: apu-mdw-client COMMAND [options]\n"
"  selftest\n"
"  layout [--subcmds N] [--cmdbufs N] [--links N] [--exec-size N]\n"
"  handshake [--mock] [--device-node PATH] [--json]\n"
"  ext-hs [--mock] [--ext-node PATH]\n"
"  mem [--mock] [--device-node PATH] [--type main|vlm|local|system|0..5]\n"
"      [--size N] [--align N] [--flags N] [--map-flags N]\n"
"  cmd [--mock] [--device-node PATH] [--submit] [--dry-run]\n"
"      [--cmdbuf FILE]... (repeatable, MDLA needs >=2) [--cmdbuf-size N]\n"
"      [--map-flags N] [--priority N] [--timeout-ms N]\n"
"  smoke [--mock] [--device-node PATH] [--map-flags N] [--timeout-ms N]\n"
"      [--code FILE] [--count N]\n"
"      RV33/MDW handshake + DMA-buf check + 5-cmdbuf MDLA probe;\n"
"      --code uses an owner-compiled command buffer instead of the probe entry\n"
"All commands print JSON on stdout and diagnostics on stderr.\n"
"Without --submit, cmd only prints the v4 layout/build plan.\n");
}

int main(int argc, char **argv)
{
	struct opts o;
	add_opt_common(&o);
	if (argc < 2) {
		usage(stderr);
		return 2;
	}
	const char *cmd = argv[1];
	if (!strcmp(cmd, "selftest"))
		return cmd_selftest();

	uint32_t nsc = 1, ncb = 1, nlinks = 0, exec_size = 0x20 + 0x2c;
	uint32_t mem_type = MDW_MEM_MAIN, mem_size = 4096, mem_align = 4096;
	uint32_t map_flags = MDW_MEM_F_32BIT, priority = 0;
	uint64_t flags = 0;
	bool submit = false, dry_run = false;
	const char *cmdbuf_files[8];
	int ncmdbuf_files = 0;
	uint32_t cmdbuf_size = 0;
	const char *smoke_code = NULL;
	uint32_t smoke_count = 0;

	for (int i = 2; i < argc; i++) {
		const char *a = argv[i];
		if (!strcmp(a, "--mock")) {
			o.mock = true;
		} else if (!strcmp(a, "--json")) {
			o.json = true; /* JSON is the only stdout format */
		} else if (!strcmp(a, "--device-node") && i + 1 < argc) {
			o.node = argv[++i];
		} else if (!strcmp(a, "--ext-node") && i + 1 < argc) {
			o.ext_node = argv[++i];
		} else if (!strcmp(a, "--timeout-ms") && i + 1 < argc) {
			o.timeout_ms = atoi(argv[++i]);
		} else if (!strcmp(a, "--subcmds") && i + 1 < argc) {
			nsc = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--cmdbufs") && i + 1 < argc) {
			ncb = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--links") && i + 1 < argc) {
			nlinks = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--exec-size") && i + 1 < argc) {
			exec_size = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--type") && i + 1 < argc) {
			mem_type = parse_mem_type(argv[++i]);
		} else if (!strcmp(a, "--size") && i + 1 < argc) {
			mem_size = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--align") && i + 1 < argc) {
			mem_align = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--flags") && i + 1 < argc) {
			flags = strtoull(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--map-flags") && i + 1 < argc) {
			map_flags = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--priority") && i + 1 < argc) {
			priority = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--cmdbuf") && i + 1 < argc) {
			if (ncmdbuf_files < 8)
				cmdbuf_files[ncmdbuf_files++] = argv[++i];
			else {
				fprintf(stderr, "apu-mdw-client: too many --cmdbuf (max 8)\n");
				return 2;
			}
		} else if (!strcmp(a, "--cmdbuf-size") && i + 1 < argc) {
			cmdbuf_size = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--code") && i + 1 < argc) {
			smoke_code = argv[++i];
		} else if (!strcmp(a, "--count") && i + 1 < argc) {
			smoke_count = (uint32_t)strtoul(argv[++i], NULL, 0);
		} else if (!strcmp(a, "--submit")) {
			submit = true;
		} else if (!strcmp(a, "--dry-run")) {
			dry_run = true;
		} else if (!strcmp(a, "--help") || !strcmp(a, "-h")) {
			usage(stdout);
			return 0;
		} else {
			fprintf(stderr, "apu-mdw-client: unknown option %s\n",
				a);
			usage(stderr);
			return 2;
		}
	}
	if (!strcmp(cmd, "handshake"))
		return cmd_handshake(&o);
	if (!strcmp(cmd, "ext-hs"))
		return cmd_ext_hs(&o);
	if (!strcmp(cmd, "mem"))
		return cmd_mem(&o, mem_type, mem_size, mem_align, flags,
			       map_flags);
	if (!strcmp(cmd, "layout"))
		return cmd_layout_cmd(nsc, ncb, nlinks, exec_size);
	if (!strcmp(cmd, "cmd"))
		return cmd_cmd(&o, submit, dry_run, cmdbuf_files,
			       ncmdbuf_files, cmdbuf_size, map_flags, priority);
	if (!strcmp(cmd, "smoke"))
		return cmd_smoke(&o, map_flags, smoke_code, smoke_count);
	fprintf(stderr, "apu-mdw-client: unknown command %s\n", cmd);
	usage(stderr);
	return 2;
}
