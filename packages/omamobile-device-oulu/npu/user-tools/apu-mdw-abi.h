/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * apu-mdw-abi.h - clean-room description of the MediaTek APUSys MDW UAPI
 * that the stock oulu (MT6878) userspace uses on /dev/apusys and /dev/apuext.
 *
 * Facts were recovered from the owner's stock firmware binaries (read-only,
 * not redistributed) and cross-checked against the GPL-2.0 kernel source
 * MotorolaMobilityLLC/kernel-kernel_device_modules-6.1,
 * drivers/misc/mediatek/apusys/midware/2.0 (all files) (tag MMI-V2VDS35.63-38-4-1-2,
 * and the android-16 branch).  This header is licensed GPL-2.0-or-later
 * because its ABI layouts were written with the GPL-2.0 kernel sources open;
 * it contains no vendor code or binaries.  See ../USERSPACE-RE.md for the
 * evidence and offsets.
 *
 * Sizes/offsets are for aarch64 (LP64), matching the ioctl size fields:
 *   HANDSHAKE 0xc0284120  MEM 0xc0304121  CMD 0xc0984122  UTIL 0xc0204123
 * (older CMD layouts accepted by older libapu_mdw builds: 0xc0604122 v2,
 *  0xc0784122 v3; the stock v4 library uses 0xc0984122.)
 */
#ifndef APU_MDW_ABI_H
#define APU_MDW_ABI_H

#include <stddef.h>
#include <stdint.h>

/* Kernel mdw limits (drivers/soc/mediatek/apu/mtk-apu.h). */
#define APU_MDW_DEV_MAX         64u
#define APU_MDW_SUBCMD_MAX      64u
#define APU_MDW_LINK_MAX        64u
#define APU_MDW_PRIORITY_MAX    32u
#define APU_MDW_BOOST_MAX       100u
#define APU_MDW_META_SIZE       32u
#define APU_MDW_MEM_MAX_SIZE    (256u * 1024u * 1024u)
#define APU_MDW_PAGE_SIZE       4096u

#define APU_IOC(dir, type, nr, size) \
	(((uint32_t)(dir) << 30) | ((uint32_t)(type) << 8) | \
	 ((uint32_t)(nr) & 0xffu) | ((uint32_t)(size) << 16))

#define APU_MDW_IOCTL_HANDSHAKE APU_IOC(3, 'A', 32, 40)
#define APU_MDW_IOCTL_MEM       APU_IOC(3, 'A', 33, 48)
#define APU_MDW_IOCTL_CMD_V2    APU_IOC(3, 'A', 34, 0x60)
#define APU_MDW_IOCTL_CMD_V3    APU_IOC(3, 'A', 34, 0x78)
#define APU_MDW_IOCTL_CMD_V4    APU_IOC(3, 'A', 34, 0x98)
#define APU_MDW_IOCTL_UTIL      APU_IOC(3, 'A', 35, 0x20)

/* /dev/apusys legacy probe seen in libapu_mdw (nr 0, 0x28 bytes). */
#define APU_MDW_IOCTL_PROBE_NR0 APU_IOC(3, 'A', 0, 40)

#define APU_MDW_EXT_IOCTL_HS    APU_IOC(3, 'E', 1, 0x20)
#define APU_MDW_EXT_IOCTL_CMD   APU_IOC(3, 'E', 2, 0x20)

/* ---- /dev/apusys handshake (nr 32) ---- */
enum mdw_hs_op {
	MDW_HS_BASIC = 0,
	MDW_HS_DEV = 1,
	MDW_HS_MEM = 2,
};

enum mdw_mem_type {
	MDW_MEM_MAIN = 0,
	MDW_MEM_VLM = 1,
	MDW_MEM_LOCAL = 2,
	MDW_MEM_SYSTEM = 3,
	MDW_MEM_SYSTEM_ISP = 4,
	MDW_MEM_SYSTEM_APU = 5,
	MDW_MEM_TYPE_MAX = 6,
};

enum mdw_mem_flag {
	MDW_MEM_F_CACHEABLE = 1u << 0,
	MDW_MEM_F_32BIT = 1u << 1,
	MDW_MEM_F_HIGHADDR = 1u << 2,
};

/* Names matching the kernel UAPI macros (same bit values). */
#define F_MDW_MEM_CACHEABLE MDW_MEM_F_CACHEABLE
#define F_MDW_MEM_32BIT     MDW_MEM_F_32BIT
#define F_MDW_MEM_HIGHADDR  MDW_MEM_F_HIGHADDR
#define MDW_DEV_META_SIZE   APU_MDW_META_SIZE

enum mdw_mem_op {
	MDW_MEM_ALLOC = 0,
	MDW_MEM_FREE = 1,
	MDW_MEM_MAP = 2,
	MDW_MEM_UNMAP = 3,
	MDW_MEM_FLUSH = 4,
	MDW_MEM_INVALIDATE = 5,
};

struct mdw_hs_in {
	uint32_t op;
	uint32_t _pad;
	uint64_t flags;
	union {
		struct { uint32_t type; } dev;
		struct { uint32_t type; } mem;
	};
};

struct mdw_hs_out {
	union {
		struct {
			uint64_t version;      /* kernel mdw_rv uapi version: 4 */
			uint64_t dev_bitmask;  /* APUSYS_DEVICE_* bits, MDLA=2 */
			uint64_t mem_bitmask;  /* MDW_MEM_* bits */
			uint64_t flags;
			uint32_t meta_size;    /* 32 */
			uint32_t reserved;
		} basic;
		struct {
			uint32_t type;
			uint32_t num;
			char meta[32];
		} dev;
		struct {
			uint32_t type;
			uint32_t reserved;
			uint64_t start;        /* only VLM carries a device VA */
			uint32_t size;
		} mem;
	};
};

union mdw_hs_args {
	struct mdw_hs_in in;
	struct mdw_hs_out out;
};

/* ---- /dev/apusys memory (nr 33) ---- */
struct mdw_mem_in {
	uint32_t op;
	uint32_t _pad;
	uint64_t flags;
	union {
		struct {
			uint32_t type;
			uint32_t size;
			uint32_t align;
			uint32_t _pad2;
			uint64_t flags;
		} alloc;
		struct { uint64_t handle; } free;
		struct {
			uint64_t handle;       /* dma-buf fd */
			uint32_t size;
			uint32_t _pad2;
			uint64_t flags;
			uint64_t reserved;
		} map;
		struct { uint64_t handle; } unmap;
		struct {
			uint64_t handle;
			uint32_t offset;
			uint32_t size;
		} flush, invalidate;
	};
};

struct mdw_mem_out {
	union {
		struct { uint64_t handle; } alloc; /* new dma-buf fd */
		struct {
			uint32_t type;
			uint64_t device_va;    /* firmware-visible IOVA */
		} map;
		struct {
			uint64_t device_va;
			uint32_t size;
		} import;
	};
};

union mdw_mem_args {
	struct mdw_mem_in in;
	struct mdw_mem_out out;
};

/* ---- /dev/apusys command (nr 34) ---- */
enum mdw_cmd_op {
	MDW_CMD_RUN = 0,       /* create + run */
	MDW_CMD_RUN_STALE = 1, /* re-run remembered id */
	MDW_CMD_DEL = 2,
	MDW_CMD_ENQ = 3,       /* create only; return id + input fence */
};

enum mdw_cmdbuf_dir {
	MDW_CB_BIDIRECTIONAL = 0,
	MDW_CB_IN = 1,
	MDW_CB_OUT = 2,
};

enum mdw_power_policy {
	MDW_POWERPOLICY_DEFAULT = 0,
	MDW_POWERPOLICY_SUSTAINABLE = 1,
	MDW_POWERPOLICY_PERFORMANCE = 2,
	MDW_POWERPOLICY_POWERSAVING = 3,
};

struct mdw_subcmd_exec_info {
	uint32_t driver_time;
	uint32_t ip_time;
	uint32_t ip_start_ts;
	uint32_t ip_end_ts;
	uint32_t bw;
	uint32_t boost;
	uint32_t tcm_usage;
	int32_t ret;
	uint32_t was_preempted;
	uint32_t executed_core_bitmap;
	uint32_t reserved;
};

struct mdw_cmd_exec_info {
	uint64_t sc_rets;
	int64_t ret;
	uint64_t total_us;
	uint64_t inference_id;
};

struct mdw_subcmd_cmdbuf {
	uint64_t handle;       /* MDW memory handle from ALLOC/IMPORT */
	uint32_t size;
	uint32_t align;
	uint32_t direction;
};

struct mdw_subcmd_info {
	uint32_t type;         /* APUSYS_DEVICE_*: MDLA=2 */
	uint32_t suggest_time;
	uint32_t vlm_usage;
	uint32_t vlm_ctx_id;
	uint32_t vlm_force;
	uint32_t boost;
	uint32_t turbo_boost;
	uint32_t min_boost;
	uint32_t max_boost;
	uint32_t hse_en;
	uint32_t pack_id;
	uint32_t driver_time;
	uint32_t ip_time;
	uint32_t bw;
	uint32_t affinity;
	uint32_t trigger_type;
	uint32_t num_cmdbufs;
	uint64_t cmdbufs;      /* userspace pointer to mdw_subcmd_cmdbuf[] */
};

struct mdw_subcmd_link_v1 {
	uint32_t producer_idx;
	uint32_t consumer_idx;
	uint32_t vid;
	uint64_t va;
	uint64_t x;
	uint64_t y;
};

struct mdw_cmd_in {
	uint32_t op;
	uint32_t _pad;
	uint64_t reserved;
	int64_t id;            /* input for RUN_STALE/DEL, output for RUN */
	union {
		struct {
			uint64_t uid;      /* cmd object/uid for history table */
			uint32_t priority;
			uint32_t hardlimit;
			uint32_t softlimit;
			uint32_t fastmem_ms;
			uint32_t power_save;
			uint32_t power_plcy;
			uint32_t power_dtime;
			uint32_t power_etime;
			uint32_t app_type;
			uint32_t flags;
			uint32_t num_subcmds;
			uint32_t _pad2;
			uint64_t subcmd_infos;
			uint64_t adj_matrix;
			uint64_t fence;        /* input wait sync_file fd, -1 none */
			uint64_t exec_infos;   /* MDW memory handle */
			uint32_t num_links;
			uint32_t _pad3;
			uint64_t links;
			uint32_t inference_ms;
			uint32_t tolerance_ms;
			uint64_t is_dtime_set;
			uint32_t u_pid;
			uint32_t _pad4;
		} exec;
	};
};

struct mdw_cmd_out {
	union {
		struct {
			uint64_t id;
			uint64_t fence;        /* output dma-fence sync_file fd */
			uint64_t cmd_done_usr; /* 0 = init, 1 = done */
			uint64_t ext_id;
			uint64_t reserved;
		} exec;
	};
};

union mdw_cmd_args {
	struct mdw_cmd_in in;
	struct mdw_cmd_out out;
};

/* ---- /dev/apusys util (nr 35) ---- */
enum mdw_util_op {
	MDW_UTIL_SETPOWER = 0,
	MDW_UTIL_UCMD = 1,
	MDW_UTIL_INFO = 2,
};

struct mdw_util_in {
	uint32_t op;
	union {
		struct {
			uint32_t dev_type;
			uint32_t core_idx;
			uint32_t boost;
			uint64_t reserve;
		} power;
		struct {
			uint32_t dev_type;
			uint32_t size;
			uint64_t handle;
		} ucmd;
		struct {
			uint32_t type;
			uint64_t value;
			uint64_t reserve;
		} info;
	};
};

union mdw_util_args { struct mdw_util_in in; };

/* ---- /dev/apuext (nr 1/2) ---- */
union mdw_ext_hs_args {
	struct {
		uint64_t op;
		uint64_t reserve[3];
	} in;
	struct { uint64_t out[4]; } out;
};

union mdw_ext_cmd_args {
	struct {
		uint64_t ext_id;
		uint64_t reserve[3];
	} in;
	struct {
		int64_t fence;
		uint64_t u_done;
		uint64_t reserve[2];
	} out;
};

/* ---- apu-mdw-rpmsg wire structures (kernel <-> RV33 firmware) ---- */
enum mdw_ipi_id {
	MDW_IPI_NONE = 0,
	MDW_IPI_APU_CMD = 1,
	MDW_IPI_HANDSHAKE = 2,
	MDW_IPI_PARAM = 3,
};

enum mdw_ipi_status {
	MDW_IPI_STATUS_OK = 0,
	MDW_IPI_STATUS_BUSY = 1,
	MDW_IPI_STATUS_ERR = 2,
	MDW_IPI_STATUS_TIMEOUT = 3,
	MDW_IPI_STATUS_ABORT = 4,
};

enum mdw_hs_id {
	MDW_IPI_HS_BASIC = 0,
	MDW_IPI_HS_DEV_NUM = 1,
	MDW_IPI_HS_TASK_NUM = 2,
	MDW_IPI_HS_MEM_INFO = 3,
};

struct mdw_ipi_ucmd {
	uint32_t dev_type;
	uint32_t dev_idx;
	uint64_t iova;
	uint32_t size;
} __attribute__((packed));

struct mdw_ipi_apu_cmd {
	uint64_t start_ts_ns;
	uint64_t iova;
	uint32_t size;
} __attribute__((packed));

struct mdw_ipi_handshake {
	uint32_t h_id;
	union {
		struct {
			uint64_t magic;
			uint32_t version;
			uint64_t dev_bmp;
			uint64_t mem_bmp;
			uint64_t stat_iova;
			uint32_t stat_size;
			uint32_t power_gain_time;
		} basic;
		struct {
			uint32_t type;
			uint32_t num;
			uint8_t meta[32];
		} dev;
		struct {
			uint32_t type;
			uint64_t start;
			uint32_t size;
		} mem;
		struct {
			uint32_t type;
			uint32_t norm_task_num;
			uint32_t deadline_task_num;
		} task;
	};
};

struct mdw_ipi_param {
	uint32_t type;
	uint32_t dir;
	uint32_t value;
} __attribute__((packed));

/* sizeof(mdw_ipi_msg) = 0x48 (72): 16-byte header + 0x38 handshake union. */
struct mdw_ipi_msg {
	uint64_t sync_id;
	uint32_t id;
	int32_t ret;
	union {
		struct mdw_ipi_apu_cmd c;
		struct mdw_ipi_handshake h;
		struct mdw_ipi_param p;
		struct mdw_ipi_ucmd u;
	};
} __attribute__((packed));

/* v4 command buffer (built by kernel mdw_rv_cmd_v4.c, executed by APU FW). */
struct mdw_rv_msg_cmd_v4 {
	uint64_t session_id;
	uint64_t cmd_id;
	uint64_t inference_id;
	uint32_t pid;
	uint32_t tgid;
	uint32_t priority;
	uint32_t hardlimit;
	uint32_t softlimit;
	uint32_t fastmem_ms;
	uint32_t power_plcy;
	uint32_t power_dtime;
	uint32_t power_etime;
	uint32_t app_type;
	uint32_t num_subcmds;
	uint32_t subcmds_offset;
	uint32_t num_cmdbufs;
	uint32_t cmdbuf_infos_offset;
	uint32_t apummu_tbl_infos_offset;
	uint32_t adj_matrix_offset;
	uint32_t exec_infos_offset;
	uint32_t num_links;
	uint32_t link_offset;
	uint32_t inference_ms;
	uint32_t tolerance_ms;
	uint32_t cmd_done; /* zeroed by kernel before submit; FW sets to 1 */
} __attribute__((packed));

struct mdw_rv_msg_sc_v4 {
	uint32_t type;
	uint32_t suggest_time;
	uint32_t vlm_usage;
	uint32_t vlm_ctx_id;
	uint32_t vlm_force;
	uint32_t boost;
	uint32_t turbo_boost;
	uint32_t min_boost;
	uint32_t max_boost;
	uint32_t hse_en;
	uint32_t driver_time;
	uint32_t ip_time;
	uint32_t bw;
	uint32_t pack_id;
	uint32_t affinity;
	uint32_t trigger_type;
	uint32_t cmdbuf_start_idx;
	uint32_t num_cmdbufs;
	uint32_t history_ip_time;
} __attribute__((packed));

struct mdw_rv_msg_cb_v4 {
	uint64_t device_va;
	uint32_t size;
} __attribute__((packed));

struct mdw_rv_msg_ammu_v4 {
	uint32_t cb_head_device_va;
	uint32_t table_head_device_va;
	uint32_t table_size;
} __attribute__((packed));

struct mdw_rv_sc_link_v4 {
	uint32_t producer_idx;
	uint32_t consumer_idx;
	uint32_t vid;
	uint64_t va;
	uint64_t x;
	uint64_t y;
} __attribute__((packed));

/* MDLA "microP" debug/control IPI on mdla-tx-rpmsg / mdla-rx-rpmsg. */
struct mdla_ipi_data {
	uint32_t type0;
	uint16_t type1;
	uint16_t dir; /* 0 read, 1 write */
	uint64_t data;
};

/* Legacy /dev/mdlactl UAPI (only probed when the MDLA DT node is enabled;
 * the split board leaves mdla disabled, so /dev/mdlactl is absent by default). */
enum mdla_cmd_result { MDLA_CMD_SUCCESS = 0, MDLA_CMD_TIMEOUT = 1 };

struct mdla_ioctl_malloc {
	uint32_t size;
	uint32_t mva;
	void *pa;
	void *kva;
	uint8_t type;
	void *data;
};

struct mdla_ioctl_run_cmd {
	struct {
		uint32_t size;
		uint32_t mva;
		void *pa;
		void *kva;
		uint32_t id;
		uint8_t type;
		void *data;
		int32_t ion_share_fd;
		int32_t ion_handle;
		uint64_t ion_khandle;
	} buf;
	uint32_t offset;
	uint32_t count;
	uint32_t id;
	uint8_t priority;
	uint8_t boost_value;
};

struct mdla_ioctl_wait_cmd {
	uint32_t id;
	int32_t result;
	uint64_t queue_time;
	uint64_t busy_time;
	uint32_t bandwidth;
};

struct mdla_cmd_data_v2_0_run_cmd {
	uint32_t offset_code_buf;
	uint32_t reserved;
	uint32_t size;
	uint32_t mva;
	uint32_t offset;
	uint32_t count;
	uint32_t id;
};

/* GPL mdla/interface/mdla_cmd_data_v2_0.h (firmware-side info cmdbuf). */
struct mdla_wait_cmd_v2_0 {
	uint32_t id;
	int32_t result;
	uint64_t queue_time;
	uint64_t busy_time;
	uint32_t bandwidth;
};

struct mdla_cmd_data_v2_0_run_cmd_sync {
	struct mdla_cmd_data_v2_0_run_cmd req;
	struct mdla_wait_cmd_v2_0 res;
	uint32_t mdla_id;
};

/* MDLA v2.0 command entry register image (GPL mdla_hw_reg_v2_0.h). */
#define MDLA_CMD_ENTRY_SIZE          0x1c0u
#define MDLA_CMD_ENTRY_INPUT_ACTI    0x000u
#define MDLA_CMD_ENTRY_INPUT_WT      0x004u
#define MDLA_CMD_ENTRY_OUTPUT_ACTI   0x008u
#define MDLA_CMD_ENTRY_GENERAL_CTRL0 0x070u
#define MDLA_CMD_ENTRY_TILE_CNT_INT  0x154u
#define MDLA_CMD_ENTRY_GENERAL_CTRL1 0x15cu
#define MDLA_CMD_LAYER_END           (1u << 12)
#define MDLA_CMD_AXI_MAX_BURST_LEN   (1u << 25)
#define MDLA_CMD_SWCMD_FINISH_INT_EN (1u << 24)
#define MDLA_CMD_INT_SWCMD_DONE      (1u << 15)
#define MDLA_CMD_WAIT_SWCMD_DONE     (1u << 16)

/* MDLA subcmd cmdbuf indices (mdla/utilities/mdla_util.h). */
#define MDLA_MIN_CMDBUF_NUM     2u
#define MDLA_MAX_CMDBUF_NUM     5u
#define MDLA_CMD_INFO_IDX       0u
#define MDLA_CMD_CODEBUF_IDX    1u
#define MDLA_CMD_PMU_INFO_IDX   2u
#define MDLA_CMD_PMU_BUF0_IDX   3u
#define MDLA_CMD_PMU_BUF1_IDX   4u

/* Compile-time layout checks (LP64/aarch64 ABI; verified with gcc -m64). */
_Static_assert(sizeof(union mdw_hs_args) == 0x28, "mdw_hs_args size");
_Static_assert(sizeof(union mdw_mem_args) == 0x30, "mdw_mem_args size");
_Static_assert(sizeof(union mdw_cmd_args) == 0x98, "mdw_cmd_args size");
_Static_assert(sizeof(union mdw_util_args) == 0x20, "mdw_util_args size");
_Static_assert(sizeof(struct mdw_subcmd_info) == 0x50, "subcmd_info size");
_Static_assert(sizeof(struct mdw_subcmd_cmdbuf) == 0x18, "subcmd_cmdbuf size");
_Static_assert(sizeof(struct mdw_subcmd_link_v1) == 0x28, "subcmd_link size");
_Static_assert(sizeof(struct mdw_subcmd_exec_info) == 0x2c, "subcmd_exec_info size");
_Static_assert(sizeof(struct mdw_cmd_exec_info) == 0x20, "cmd_exec_info size");
_Static_assert(sizeof(union mdw_ext_hs_args) == 0x20, "ext_hs size");
_Static_assert(sizeof(union mdw_ext_cmd_args) == 0x20, "ext_cmd size");
_Static_assert(sizeof(struct mdw_ipi_msg) == 0x48, "mdw_ipi_msg size");
_Static_assert(sizeof(struct mdw_rv_msg_cmd_v4) == 0x70, "rv msg cmd size");
_Static_assert(sizeof(struct mdw_rv_msg_sc_v4) == 0x4c, "rv msg sc size");
_Static_assert(sizeof(struct mdw_rv_msg_cb_v4) == 0x0c, "rv msg cb size");
_Static_assert(sizeof(struct mdw_rv_msg_ammu_v4) == 0x0c, "rv msg ammu size");
_Static_assert(sizeof(struct mdw_rv_sc_link_v4) == 0x24, "rv sc link size");
_Static_assert(sizeof(struct mdla_ipi_data) == 0x10, "mdla_ipi_data size");
_Static_assert(sizeof(struct mdla_cmd_data_v2_0_run_cmd) == 0x1c,
	       "mdla v2_0 run_cmd size");
_Static_assert(sizeof(struct mdla_wait_cmd_v2_0) == 0x20,
	       "mdla v2_0 wait_cmd size");
_Static_assert(sizeof(struct mdla_cmd_data_v2_0_run_cmd_sync) == 0x48,
	       "mdla v2_0 run_cmd_sync size");
_Static_assert(offsetof(struct mdla_cmd_data_v2_0_run_cmd_sync, req) == 0,
	       "run_cmd_sync req offset");
_Static_assert(offsetof(struct mdla_cmd_data_v2_0_run_cmd_sync, res) == 0x20,
	       "run_cmd_sync res offset");
_Static_assert(offsetof(struct mdla_cmd_data_v2_0_run_cmd_sync, mdla_id) == 0x40,
	       "run_cmd_sync mdla_id offset");

/* Kernel/UAPI offset checks (mtk-apu.h / mtk-apu-mdw.c). */
_Static_assert(offsetof(struct mdw_hs_in, flags) == 0x08, "hs_in flags");
_Static_assert(offsetof(struct mdw_hs_out, basic.version) == 0x00,
	       "hs out basic version");
_Static_assert(offsetof(struct mdw_mem_in, alloc) == 0x10, "mem alloc offset");
_Static_assert(offsetof(struct mdw_mem_in, map) == 0x10, "mem map offset");
_Static_assert(offsetof(struct mdw_cmd_in, exec.uid) == 0x18, "cmd uid");
_Static_assert(offsetof(struct mdw_cmd_in, exec.num_subcmds) == 0x48,
	       "cmd num_subcmds");
_Static_assert(offsetof(struct mdw_cmd_in, exec.subcmd_infos) == 0x50,
	       "cmd subcmd_infos");
_Static_assert(offsetof(struct mdw_cmd_in, exec.exec_infos) == 0x68,
	       "cmd exec_infos");
_Static_assert(offsetof(struct mdw_cmd_in, exec.links) == 0x78, "cmd links");
_Static_assert(offsetof(struct mdw_cmd_in, exec.u_pid) == 0x90, "cmd u_pid");
_Static_assert(sizeof(struct mdw_cmd_in) == 0x98, "cmd_in size");
_Static_assert(offsetof(struct mdw_ipi_msg, c) == 0x10, "ipi c offset");
_Static_assert(offsetof(struct mdw_ipi_msg, h) == 0x10, "ipi h offset");
_Static_assert(offsetof(struct mdw_rv_msg_cmd_v4, cmd_done) == 0x6c,
	       "rv cmd_v4 cmd_done offset");
_Static_assert(offsetof(struct mdw_rv_msg_cmd_v4, inference_id) == 0x10,
	       "rv cmd_v4 inference_id");
_Static_assert(offsetof(struct mdw_rv_msg_sc_v4, cmdbuf_start_idx) == 0x40,
	       "rv sc_v4 cmdbuf_start_idx");
_Static_assert(offsetof(struct mdw_rv_msg_sc_v4, history_ip_time) == 0x48,
	       "rv sc_v4 history_ip_time");

#endif /* APU_MDW_ABI_H */
