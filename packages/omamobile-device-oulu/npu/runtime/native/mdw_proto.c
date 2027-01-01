// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * mdw_proto.c - clean-room MediaTek APUSys MDW wire/v4/MDLA buffer builders.
 */
#include "mdw_proto.h"

#include <errno.h>
#include <string.h>

static uint32_t align16(uint32_t v)
{
	return (v + 15u) & ~15u;
}

static uint32_t page_align(uint32_t v)
{
	return (v + APU_MDW_PAGE_SIZE - 1u) & ~(APU_MDW_PAGE_SIZE - 1u);
}

static void put_le32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)(v & 0xffu);
	p[1] = (uint8_t)((v >> 8) & 0xffu);
	p[2] = (uint8_t)((v >> 16) & 0xffu);
	p[3] = (uint8_t)((v >> 24) & 0xffu);
}

void mdw_ipi_zero(struct mdw_ipi_msg *msg)
{
	if (msg)
		memset(msg, 0, sizeof(*msg));
}

int mdw_ipi_build_hs_basic(struct mdw_ipi_msg *msg, uint64_t sync_id,
			   uint64_t stat_iova, uint32_t stat_size)
{
	if (!msg)
		return -EINVAL;
	memset(msg, 0, sizeof(*msg));
	msg->sync_id = sync_id;
	msg->id = MDW_IPI_HANDSHAKE;
	msg->ret = MDW_IPI_STATUS_OK;
	msg->h.h_id = MDW_IPI_HS_BASIC;
	msg->h.basic.magic = 0;
	msg->h.basic.version = 0;
	msg->h.basic.dev_bmp = 0;
	msg->h.basic.mem_bmp = 0;
	msg->h.basic.stat_iova = stat_iova;
	msg->h.basic.stat_size = stat_size;
	msg->h.basic.power_gain_time = 0;
	return 0;
}

int mdw_ipi_build_hs_dev(struct mdw_ipi_msg *msg, uint64_t sync_id,
			 uint32_t type)
{
	if (!msg)
		return -EINVAL;
	memset(msg, 0, sizeof(*msg));
	msg->sync_id = sync_id;
	msg->id = MDW_IPI_HANDSHAKE;
	msg->ret = MDW_IPI_STATUS_OK;
	msg->h.h_id = MDW_IPI_HS_DEV_NUM;
	msg->h.dev.type = type;
	return 0;
}

int mdw_ipi_build_hs_mem(struct mdw_ipi_msg *msg, uint64_t sync_id,
			 uint32_t type)
{
	if (!msg)
		return -EINVAL;
	memset(msg, 0, sizeof(*msg));
	msg->sync_id = sync_id;
	msg->id = MDW_IPI_HANDSHAKE;
	msg->ret = MDW_IPI_STATUS_OK;
	msg->h.h_id = MDW_IPI_HS_MEM_INFO;
	msg->h.mem.type = type;
	return 0;
}

int mdw_ipi_build_apu_cmd(struct mdw_ipi_msg *msg, uint64_t sync_id,
			  uint64_t start_ts_ns, uint64_t iova, uint32_t size)
{
	if (!msg)
		return -EINVAL;
	memset(msg, 0, sizeof(*msg));
	msg->sync_id = sync_id;
	msg->id = MDW_IPI_APU_CMD;
	msg->ret = MDW_IPI_STATUS_OK;
	msg->c.start_ts_ns = start_ts_ns;
	msg->c.iova = iova;
	msg->c.size = size;
	return 0;
}

int mdw_ipi_build_param(struct mdw_ipi_msg *msg, uint64_t sync_id,
			uint32_t type, uint32_t dir, uint32_t value)
{
	if (!msg)
		return -EINVAL;
	memset(msg, 0, sizeof(*msg));
	msg->sync_id = sync_id;
	msg->id = MDW_IPI_PARAM;
	msg->ret = MDW_IPI_STATUS_OK;
	msg->p.type = type;
	msg->p.dir = dir;
	msg->p.value = value;
	return 0;
}

const char *mdw_ipi_id_name(uint32_t id)
{
	switch (id) {
	case MDW_IPI_NONE: return "NONE";
	case MDW_IPI_APU_CMD: return "APU_CMD";
	case MDW_IPI_HANDSHAKE: return "HANDSHAKE";
	case MDW_IPI_PARAM: return "PARAM";
	default: return "UNKNOWN";
	}
}

int mdw_status_to_errno(int32_t ret)
{
	switch (ret) {
	case MDW_IPI_STATUS_OK: return 0;
	case MDW_IPI_STATUS_BUSY: return -EBUSY;
	case MDW_IPI_STATUS_ERR: return -EREMOTEIO;
	case MDW_IPI_STATUS_TIMEOUT: return -ETIME;
	case MDW_IPI_STATUS_ABORT: return -EINTR;
	default: return -EREMOTEIO;
	}
}

int mdw_v4_layout(uint32_t num_subcmds, uint32_t num_cmdbufs,
		  uint32_t num_links, uint32_t exec_size,
		  struct mdw_v4_layout *out)
{
	uint64_t off;

	if (!out)
		return -EINVAL;
	memset(out, 0, sizeof(*out));
	if (num_subcmds == 0 || num_subcmds > APU_MDW_SUBCMD_MAX)
		return -EINVAL;
	if (num_cmdbufs > 256 || num_links > APU_MDW_LINK_MAX)
		return -EINVAL;
	if (exec_size != sizeof(struct mdw_cmd_exec_info) +
			 sizeof(struct mdw_subcmd_exec_info) * num_subcmds)
		return -EINVAL;

	out->header_size = sizeof(struct mdw_rv_msg_cmd_v4);
	off = out->header_size;
	off = align16((uint32_t)off);
	out->adj_offset = (uint32_t)off;
	out->adj_size = num_subcmds * num_subcmds;
	off += out->adj_size;
	off = align16((uint32_t)off);
	out->sc_offset = (uint32_t)off;
	out->sc_size = num_subcmds * sizeof(struct mdw_rv_msg_sc_v4);
	off += out->sc_size;
	off = align16((uint32_t)off);
	out->cb_offset = (uint32_t)off;
	out->cb_size = num_cmdbufs * sizeof(struct mdw_rv_msg_cb_v4);
	off += out->cb_size;
	off = align16((uint32_t)off);
	out->ammu_offset = (uint32_t)off;
	out->ammu_size = sizeof(struct mdw_rv_msg_ammu_v4);
	off += out->ammu_size;
	out->exec_offset = (uint32_t)off;
	out->exec_size = exec_size;
	off += out->exec_size;
	if (num_links) {
		out->link_offset = (uint32_t)off;
		out->link_size = num_links * sizeof(struct mdw_rv_sc_link_v4);
		off += out->link_size;
	}
	if (off > 0xffffffffULL)
		return -EOVERFLOW;
	out->total = (uint32_t)off;
	out->page_total = page_align(out->total);
	return 0;
}

int mdw_v4_build(uint8_t *buf, size_t buf_size,
		 const struct mdw_v4_build_req *req,
		 struct mdw_v4_layout *out_layout)
{
	struct mdw_v4_layout l;
	uint32_t total_cbs = 0, start_idx = 0, i, j;
	int ret;

	if (!buf || !req || !req->subcmds || !req->adj_matrix)
		return -EINVAL;
	if (req->priority >= APU_MDW_PRIORITY_MAX)
		return -EINVAL;
	if (req->num_subcmds == 0 ||
	    req->num_subcmds > APU_MDW_SUBCMD_MAX)
		return -EINVAL;
	if (req->num_links > APU_MDW_LINK_MAX)
		return -EINVAL;
	if (req->num_links && !req->links)
		return -EINVAL;

	for (i = 0; i < req->num_subcmds; i++) {
		const struct mdw_v4_build_sc *sc = &req->subcmds[i];

		if (sc->type >= APU_MDW_DEV_MAX ||
		    sc->vlm_ctx_id >= APU_MDW_SUBCMD_MAX ||
		    sc->boost > APU_MDW_BOOST_MAX ||
		    sc->pack_id >= APU_MDW_SUBCMD_MAX)
			return -EINVAL;
		if (sc->num_cmdbufs == 0 || sc->num_cmdbufs > 64)
			return -EINVAL;
		total_cbs += sc->num_cmdbufs;
		if (total_cbs > 256)
			return -EINVAL;
		if (!sc->cmdbufs)
			return -EINVAL;
	}
	for (i = 0; i < req->num_subcmds; i++) {
		for (j = 0; j < i; j++) {
			uint32_t a = i * req->num_subcmds + j;
			uint32_t b = j * req->num_subcmds + i;

			if (i == j)
				continue;
			if (req->adj_matrix[a] && req->adj_matrix[b])
				return -EINVAL;
		}
		if (req->adj_matrix[i * req->num_subcmds + i] != 0)
			return -EINVAL;
	}
	for (i = 0; i < req->num_links; i++) {
		if (req->links[i].producer_idx >= req->num_subcmds ||
		    req->links[i].consumer_idx >= req->num_subcmds ||
		    !req->links[i].va || !req->links[i].x ||
		    !req->links[i].y)
			return -EINVAL;
	}
	ret = mdw_v4_layout(req->num_subcmds, total_cbs, req->num_links,
			    sizeof(struct mdw_cmd_exec_info) +
			    sizeof(struct mdw_subcmd_exec_info) *
			    req->num_subcmds, &l);
	if (ret)
		return ret;
	if (buf_size < l.page_total)
		return -ENOSPC;

	memset(buf, 0, l.page_total);
	{
		struct mdw_rv_msg_cmd_v4 *h = (struct mdw_rv_msg_cmd_v4 *)buf;

		h->session_id = req->session_id;
		h->cmd_id = req->cmd_id;
		h->inference_id = req->inference_id;
		h->pid = req->pid;
		h->tgid = req->tgid;
		h->priority = req->priority;
		h->hardlimit = req->hardlimit;
		h->softlimit = req->softlimit;
		h->fastmem_ms = req->fastmem_ms;
		h->power_plcy = req->power_plcy;
		h->power_dtime = req->power_dtime;
		h->power_etime = req->power_etime;
		h->app_type = req->app_type;
		h->num_subcmds = req->num_subcmds;
		h->subcmds_offset = l.sc_offset;
		h->num_cmdbufs = total_cbs;
		h->cmdbuf_infos_offset = l.cb_offset;
		h->apummu_tbl_infos_offset = l.ammu_offset;
		h->adj_matrix_offset = l.adj_offset;
		h->exec_infos_offset = l.exec_offset;
		h->num_links = req->num_links;
		h->link_offset = req->num_links ? l.link_offset : 0;
		h->inference_ms = req->inference_ms;
		h->tolerance_ms = req->tolerance_ms;
		h->cmd_done = 0; /* firmware sets non-zero */
	}
	memcpy(buf + l.adj_offset, req->adj_matrix,
	       req->num_subcmds * req->num_subcmds);

	for (i = 0; i < req->num_subcmds; i++) {
		const struct mdw_v4_build_sc *s = &req->subcmds[i];
		struct mdw_rv_msg_sc_v4 *sc =
			(struct mdw_rv_msg_sc_v4 *)(buf + l.sc_offset +
						    i * sizeof(*sc));

		sc->type = s->type;
		sc->suggest_time = s->suggest_time;
		sc->vlm_usage = s->vlm_usage;
		sc->vlm_ctx_id = s->vlm_ctx_id;
		sc->vlm_force = s->vlm_force;
		sc->boost = s->boost;
		sc->turbo_boost = s->turbo_boost;
		sc->min_boost = s->min_boost;
		sc->max_boost = s->max_boost;
		sc->hse_en = s->hse_en;
		sc->driver_time = s->driver_time;
		sc->ip_time = s->ip_time;
		sc->bw = s->bw;
		sc->pack_id = s->pack_id;
		sc->affinity = s->affinity;
		sc->trigger_type = s->trigger_type;
		sc->cmdbuf_start_idx = start_idx;
		sc->num_cmdbufs = s->num_cmdbufs;
		sc->history_ip_time = 0;
		for (j = 0; j < s->num_cmdbufs; j++) {
			struct mdw_rv_msg_cb_v4 *cb =
				(struct mdw_rv_msg_cb_v4 *)(buf + l.cb_offset +
							    (start_idx + j) *
							    sizeof(*cb));
			cb->device_va = s->cmdbufs[j].device_va;
			cb->size = s->cmdbufs[j].size;
		}
		start_idx += s->num_cmdbufs;
	}
	{
		struct mdw_rv_msg_ammu_v4 *amu =
			(struct mdw_rv_msg_ammu_v4 *)(buf + l.ammu_offset);

		amu->cb_head_device_va = req->cb_head_device_va;
		amu->table_head_device_va = 0;
		amu->table_size = 0;
	}
	/* exec infos already zeroed (buf + l.exec_offset) */
	if (req->num_links) {
		memcpy(buf + l.link_offset, req->links,
		       req->num_links * sizeof(struct mdw_rv_sc_link_v4));
	}
	if (out_layout)
		*out_layout = l;
	return 0;
}

void mdla_run_cmd_info_init(struct mdla_cmd_data_v2_0_run_cmd_sync *info,
			    uint32_t code_mva, uint32_t code_size,
			    uint32_t count, uint32_t offset)
{
	if (!info)
		return;
	memset(info, 0, sizeof(*info));
	info->req.offset_code_buf = 0;
	info->req.reserved = 0;
	info->req.size = code_size;
	info->req.mva = code_mva;
	info->req.offset = offset;
	info->req.count = count;
	info->req.id = 0;
	info->res.id = 0;
	info->res.result = 0;
	info->res.queue_time = 0;
	info->res.busy_time = 0;
	info->res.bandwidth = 0;
	info->mdla_id = 0;
}

void mdla_cmd_entry_init(uint8_t entry[MDLA_CMD_ENTRY_SIZE],
			 uint32_t input_act, uint32_t input_wt,
			 uint32_t output_act,
			 uint32_t general_ctrl0_extra,
			 uint32_t general_ctrl1_extra)
{
	if (!entry)
		return;
	memset(entry, 0, MDLA_CMD_ENTRY_SIZE);
	put_le32(entry + MDLA_CMD_ENTRY_INPUT_ACTI, input_act);
	put_le32(entry + MDLA_CMD_ENTRY_INPUT_WT, input_wt);
	put_le32(entry + MDLA_CMD_ENTRY_OUTPUT_ACTI, output_act);
	put_le32(entry + MDLA_CMD_ENTRY_GENERAL_CTRL0,
		 MDLA_CMD_LAYER_END | general_ctrl0_extra);
	put_le32(entry + MDLA_CMD_ENTRY_TILE_CNT_INT,
		 MDLA_CMD_SWCMD_FINISH_INT_EN);
	put_le32(entry + MDLA_CMD_ENTRY_GENERAL_CTRL1,
		 MDLA_CMD_INT_SWCMD_DONE | general_ctrl1_extra);
}
