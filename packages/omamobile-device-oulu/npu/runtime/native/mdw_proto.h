/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * mdw_proto.h - clean-room builders for the MediaTek APUSys MDW wire
 * protocol (apu-mdw-rpmsg messages, v4 command buffer, MDLA v2.0 command
 * info/code buffers).  All structures come from ../../user-tools/apu-mdw-abi.h.
 *
 * These builders follow the kernel side (mtk-apu-mdw.c / vendor
 * midware/2.0/rv/mdw_rv_cmd_v4.c) and GPL mdla headers and are licensed
 * GPL-2.0-or-later; they are used by offline tests and by the userspace
 * smoke/probe tool, not to bypass the kernel driver.
 */
#ifndef MDW_PROTO_H
#define MDW_PROTO_H

#include <stddef.h>
#include <stdint.h>

#include "apu-mdw-abi.h"

/* ---- rpmsg wire messages (mdw_ipi_msg, 72 bytes) ---- */
void mdw_ipi_zero(struct mdw_ipi_msg *msg);
int mdw_ipi_build_hs_basic(struct mdw_ipi_msg *msg, uint64_t sync_id,
			   uint64_t stat_iova, uint32_t stat_size);
int mdw_ipi_build_hs_dev(struct mdw_ipi_msg *msg, uint64_t sync_id,
			 uint32_t type);
int mdw_ipi_build_hs_mem(struct mdw_ipi_msg *msg, uint64_t sync_id,
			 uint32_t type);
int mdw_ipi_build_apu_cmd(struct mdw_ipi_msg *msg, uint64_t sync_id,
			  uint64_t start_ts_ns, uint64_t iova, uint32_t size);
int mdw_ipi_build_param(struct mdw_ipi_msg *msg, uint64_t sync_id,
			uint32_t type, uint32_t dir, uint32_t value);
const char *mdw_ipi_id_name(uint32_t id);
int mdw_status_to_errno(int32_t ret);

/* ---- v4 command buffer (kernel mdw_rv_cmd_v4.c layout) ---- */
struct mdw_v4_layout {
	uint32_t header_size;
	uint32_t adj_offset, adj_size;
	uint32_t sc_offset, sc_size;
	uint32_t cb_offset, cb_size;
	uint32_t ammu_offset, ammu_size;
	uint32_t exec_offset, exec_size;
	uint32_t link_offset, link_size;
	uint32_t total;       /* exact wire size sent in msg.c.size */
	uint32_t page_total;  /* PAGE_ALIGN(total): DMA allocation size */
};

struct mdw_v4_build_sc {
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
	uint32_t num_cmdbufs;
	const struct mdw_rv_msg_cb_v4 *cmdbufs;
};

struct mdw_v4_build_req {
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
	uint32_t inference_ms;
	uint32_t tolerance_ms;
	uint32_t num_subcmds;
	const struct mdw_v4_build_sc *subcmds;
	const uint8_t *adj_matrix; /* num_subcmds * num_subcmds */
	uint32_t num_links;
	const struct mdw_rv_sc_link_v4 *links;
	uint32_t cb_head_device_va;
};

int mdw_v4_layout(uint32_t num_subcmds, uint32_t num_cmdbufs,
		  uint32_t num_links, uint32_t exec_size,
		  struct mdw_v4_layout *out);
int mdw_v4_build(uint8_t *buf, size_t buf_size,
		 const struct mdw_v4_build_req *req,
		 struct mdw_v4_layout *out_layout);

/* ---- MDLA v2.0 command info / code entry (GPL headers) ---- */
void mdla_run_cmd_info_init(struct mdla_cmd_data_v2_0_run_cmd_sync *info,
			    uint32_t code_mva, uint32_t code_size,
			    uint32_t count, uint32_t offset);
void mdla_cmd_entry_init(uint8_t entry[MDLA_CMD_ENTRY_SIZE],
			 uint32_t input_act, uint32_t input_wt,
			 uint32_t output_act,
			 uint32_t general_ctrl0_extra,
			 uint32_t general_ctrl1_extra);

#endif /* MDW_PROTO_H */
