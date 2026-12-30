// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * test-mdw-proto.c - offline unit tests for mdw_proto.c (wire IPI messages,
 * v4 command buffer layout/builder, MDLA v2.0 info/code buffers).
 */
#include "mdw_proto.h"

#include <errno.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static int checks, failed;

#define CHECK(cond, name) do { \
	checks++; \
	if (!(cond)) { \
		failed++; \
		fprintf(stderr, "FAIL: %s (line %d)\n", name, __LINE__); \
	} \
} while (0)

static uint32_t get_le32(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
	       ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint64_t get_le64(const uint8_t *p)
{
	return (uint64_t)get_le32(p) | ((uint64_t)get_le32(p + 4) << 32);
}

static void test_wire_layout(void)
{
	CHECK(sizeof(struct mdw_ipi_msg) == 0x48, "sizeof mdw_ipi_msg==72");
	CHECK(offsetof(struct mdw_ipi_msg, sync_id) == 0x00, "msg sync_id@0");
	CHECK(offsetof(struct mdw_ipi_msg, id) == 0x08, "msg id@8");
	CHECK(offsetof(struct mdw_ipi_msg, ret) == 0x0c, "msg ret@12");
	CHECK(offsetof(struct mdw_ipi_msg, c) == 0x10, "msg c@16");
	CHECK(offsetof(struct mdw_ipi_msg, h) == 0x10, "msg h@16");
	CHECK(offsetof(struct mdw_ipi_handshake, basic) == 0x08,
	      "hs basic union@8");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.magic) == 0x18,
	      "hs basic magic@0x18");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.version) == 0x20,
	      "hs basic version@0x20");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.dev_bmp) == 0x28,
	      "hs basic dev_bmp@0x28");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.mem_bmp) == 0x30,
	      "hs basic mem_bmp@0x30");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.stat_iova) == 0x38,
	      "hs basic stat_iova@0x38");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.stat_size) == 0x40,
	      "hs basic stat_size@0x40");
	CHECK(offsetof(struct mdw_ipi_msg, h.basic.power_gain_time) == 0x44,
	      "hs basic power_gain@0x44");
	CHECK(offsetof(struct mdw_ipi_msg, h.dev.type) == 0x18,
	      "hs dev type@0x18");
	CHECK(offsetof(struct mdw_ipi_msg, h.mem.type) == 0x18,
	      "hs mem type@0x18");
	CHECK(offsetof(struct mdw_ipi_msg, h.mem.start) == 0x20,
	      "hs mem start@0x20");
	CHECK(offsetof(struct mdw_ipi_msg, h.mem.size) == 0x28,
	      "hs mem size@0x28");
	CHECK(offsetof(struct mdw_ipi_msg, c.start_ts_ns) == 0x10,
	      "apu_cmd start_ts@0x10");
	CHECK(offsetof(struct mdw_ipi_msg, c.iova) == 0x18,
	      "apu_cmd iova@0x18");
	CHECK(offsetof(struct mdw_ipi_msg, c.size) == 0x20,
	      "apu_cmd size@0x20");
	CHECK(sizeof(struct mdw_rv_msg_cmd_v4) == 0x70, "v4 header 0x70");
	CHECK(offsetof(struct mdw_rv_msg_cmd_v4, cmd_done) == 0x6c,
	      "v4 cmd_done@0x6c");
	CHECK(sizeof(struct mdw_rv_msg_sc_v4) == 0x4c, "v4 sc 0x4c");
	CHECK(sizeof(struct mdw_rv_msg_cb_v4) == 0x0c, "v4 cb 0x0c");
	CHECK(sizeof(struct mdw_rv_msg_ammu_v4) == 0x0c, "v4 ammu 0x0c");
	CHECK(sizeof(struct mdw_rv_sc_link_v4) == 0x24, "v4 link 0x24");
	CHECK(sizeof(struct mdla_cmd_data_v2_0_run_cmd_sync) == 0x48,
	      "mdla run_cmd_sync 0x48");
	CHECK(offsetof(struct mdla_cmd_data_v2_0_run_cmd_sync, res) == 0x20,
	      "run_cmd_sync res@0x20");
	CHECK(offsetof(struct mdla_cmd_data_v2_0_run_cmd_sync, mdla_id) == 0x40,
	      "run_cmd_sync mdla_id@0x40");
}

static void test_ipi_builders(void)
{
	struct mdw_ipi_msg m;
	uint8_t *b = (uint8_t *)&m;

	CHECK(mdw_ipi_build_hs_basic(&m, 0x1122334455667788ULL,
				     0x20000000ULL, 0x180) == 0,
	      "build hs basic");
	CHECK(sizeof(m) == 72, "hs basic message size 72");
	CHECK(get_le64(b + 0) == 0x1122334455667788ULL, "sync_id bytes");
	CHECK(get_le32(b + 8) == MDW_IPI_HANDSHAKE, "id HANDSHAKE bytes");
	CHECK(get_le32(b + 12) == 0, "ret 0");
	CHECK(get_le32(b + 0x10) == MDW_IPI_HS_BASIC, "h_id BASIC bytes");
	CHECK(get_le64(b + 0x38) == 0x20000000ULL, "stat_iova bytes");
	CHECK(get_le32(b + 0x40) == 0x180, "stat_size bytes");
	CHECK(mdw_ipi_build_hs_basic(NULL, 0, 0, 0) == -EINVAL,
	      "hs basic null rejected");

	CHECK(mdw_ipi_build_hs_dev(&m, 7, 2) == 0, "build hs dev");
	CHECK(get_le32(b + 8) == MDW_IPI_HANDSHAKE, "dev id");
	CHECK(get_le32(b + 0x10) == MDW_IPI_HS_DEV_NUM, "dev h_id");
	CHECK(get_le32(b + 0x18) == 2, "dev type");

	CHECK(mdw_ipi_build_hs_mem(&m, 8, 1) == 0, "build hs mem");
	CHECK(get_le32(b + 0x10) == MDW_IPI_HS_MEM_INFO, "mem h_id");
	CHECK(get_le32(b + 0x18) == 1, "mem type");

	CHECK(mdw_ipi_build_apu_cmd(&m, 9, 0x123456789aULL,
				    0x2abc0000ULL, 0x1000) == 0,
	      "build apu_cmd");
	CHECK(get_le32(b + 8) == MDW_IPI_APU_CMD, "apu_cmd id");
	CHECK(get_le64(b + 0x10) == 0x123456789aULL, "apu_cmd start_ts");
	CHECK(get_le64(b + 0x18) == 0x2abc0000ULL, "apu_cmd iova");
	CHECK(get_le32(b + 0x20) == 0x1000, "apu_cmd size");
	/* bytes after the 20-byte packed payload must be zero */
	{
		bool zero = true;
		for (int i = 0x24; i < 72; i++)
			if (b[i])
				zero = false;
		CHECK(zero, "apu_cmd trailing bytes zero");
	}

	CHECK(mdw_ipi_build_param(&m, 10, 1, 2, 3) == 0, "build param");
	CHECK(get_le32(b + 8) == MDW_IPI_PARAM, "param id");
	CHECK(get_le32(b + 0x10) == 1 && get_le32(b + 0x14) == 2 &&
	      get_le32(b + 0x18) == 3, "param fields");
	CHECK(mdw_ipi_build_param(NULL, 0, 0, 0, 0) == -EINVAL,
	      "param null rejected");

	CHECK(mdw_status_to_errno(0) == 0, "status 0");
	CHECK(mdw_status_to_errno(1) == -EBUSY, "status BUSY");
	CHECK(mdw_status_to_errno(2) == -EREMOTEIO, "status ERR");
	CHECK(mdw_status_to_errno(3) == -ETIME, "status TIMEOUT");
	CHECK(mdw_status_to_errno(4) == -EINTR, "status ABORT");
	CHECK(mdw_status_to_errno(99) == -EREMOTEIO, "status unknown");
	CHECK(!strcmp(mdw_ipi_id_name(MDW_IPI_APU_CMD), "APU_CMD"),
	      "id name APU_CMD");
	CHECK(!strcmp(mdw_ipi_id_name(999), "UNKNOWN"), "id name unknown");
}

static void test_v4_layout(void)
{
	struct mdw_v4_layout l;
	int i;

	CHECK(mdw_v4_layout(1, 1, 0, 0x4c, &l) == 0, "layout 1/1/0");
	CHECK(l.header_size == 0x70 && l.adj_offset == 0x70 &&
	      l.adj_size == 1 && l.sc_offset == 0x80 && l.sc_size == 0x4c &&
	      l.cb_offset == 0xd0 && l.cb_size == 0x0c &&
	      l.ammu_offset == 0xe0 && l.ammu_size == 0x0c &&
	      l.exec_offset == 0xec && l.exec_size == 0x4c &&
	      l.link_offset == 0 && l.link_size == 0 &&
	      l.total == 0x138 && l.page_total == 0x1000,
	      "layout 1/1/0 offsets");

	CHECK(mdw_v4_layout(1, 0, 0, 0x4c, &l) == 0, "layout 1/0/0");
	CHECK(l.cb_offset == 0xd0 && l.ammu_offset == 0xd0 &&
	      l.exec_offset == 0xdc && l.total == 0x128,
	      "layout 1/0/0 offsets");

	CHECK(mdw_v4_layout(2, 3, 1, 0x78, &l) == 0, "layout 2/3/1");
	CHECK(l.adj_offset == 0x70 && l.sc_offset == 0x80 &&
	      l.cb_offset == 0x120 && l.ammu_offset == 0x150 &&
	      l.exec_offset == 0x15c && l.link_offset == 0x1d4 &&
	      l.total == 0x1f8 && l.page_total == 0x1000,
	      "layout 2/3/1 offsets");

	CHECK(mdw_v4_layout(0, 0, 0, 0, &l) == -EINVAL, "layout nsc=0");
	CHECK(mdw_v4_layout(65, 0, 0, 0, &l) == -EINVAL, "layout nsc=65");
	CHECK(mdw_v4_layout(1, 0, 0, 0x20, &l) == -EINVAL,
	      "layout wrong exec size");
	CHECK(mdw_v4_layout(1, 257, 0, 0x4c, &l) == -EINVAL,
	      "layout >256 cmdbufs");
	CHECK(mdw_v4_layout(1, 0, 65, 0x4c, &l) == -EINVAL,
	      "layout >64 links");
	CHECK(mdw_v4_layout(1, 0, 0, 0x4c, NULL) == -EINVAL,
	      "layout null out");

	for (i = 1; i <= 64; i++) {
		struct mdw_v4_layout ll;
		uint32_t es = 0x20u + 0x2cu * (uint32_t)i;

		if (mdw_v4_layout((uint32_t)i, (uint32_t)i, 0, es, &ll) ||
		    ll.exec_size != es) {
			CHECK(false, "layout nsc sweep");
			break;
		}
	}
	CHECK(i == 65, "layout nsc 1..64 sweep");
}

static void test_v4_build(void)
{
	uint8_t buf[8192];
	struct mdw_v4_build_req req;
	struct mdw_v4_build_sc sc[2];
	struct mdw_rv_msg_cb_v4 cb[3];
	struct mdw_rv_sc_link_v4 link;
	uint8_t adj2[4] = { 0, 1, 0, 0 };
	uint8_t adj_bad[1] = { 1 };
	struct mdw_v4_layout l;
	int i;

	/* one MDLA subcmd, one cmdbuf */
	memset(&req, 0, sizeof(req));
	memset(sc, 0, sizeof(sc));
	memset(cb, 0, sizeof(cb));
	req.session_id = 0x1111;
	req.cmd_id = 0x2222;
	req.inference_id = 0x3333;
	req.pid = 100;
	req.tgid = 200;
	req.priority = 5;
	req.hardlimit = 10;
	req.softlimit = 20;
	req.fastmem_ms = 1;
	req.power_plcy = 2;
	req.power_dtime = 3;
	req.power_etime = 4;
	req.app_type = 5;
	req.inference_ms = 6;
	req.tolerance_ms = 7;
	req.num_subcmds = 1;
	sc[0].type = 2;
	sc[0].boost = 50;
	sc[0].pack_id = 0;
	sc[0].num_cmdbufs = 1;
	cb[0].device_va = 0x20001000ULL;
	cb[0].size = 0x1000;
	sc[0].cmdbufs = cb;
	req.subcmds = sc;
	req.adj_matrix = adj_bad;
	req.adj_matrix = (const uint8_t *)&(uint8_t){ 0 };
	req.cb_head_device_va = 0x30000000;
	memset(buf, 0x5a, sizeof(buf));
	CHECK(mdw_v4_build(buf, sizeof(buf), &req, &l) == 0,
	      "build v4 1/1");
	CHECK(l.total == 0x138 && l.page_total == 0x1000, "build 1/1 layout");
	{
		struct mdw_rv_msg_cmd_v4 *h = (struct mdw_rv_msg_cmd_v4 *)buf;

		CHECK(h->session_id == 0x1111 && h->cmd_id == 0x2222 &&
		      h->inference_id == 0x3333 && h->pid == 100 &&
		      h->tgid == 200 && h->priority == 5 &&
		      h->hardlimit == 10 && h->softlimit == 20 &&
		      h->fastmem_ms == 1 && h->power_plcy == 2 &&
		      h->power_dtime == 3 && h->power_etime == 4 &&
		      h->app_type == 5 && h->num_subcmds == 1 &&
		      h->subcmds_offset == 0x80 && h->num_cmdbufs == 1 &&
		      h->cmdbuf_infos_offset == 0xd0 &&
		      h->apummu_tbl_infos_offset == 0xe0 &&
		      h->adj_matrix_offset == 0x70 &&
		      h->exec_infos_offset == 0xec && h->num_links == 0 &&
		      h->link_offset == 0 && h->inference_ms == 6 &&
		      h->tolerance_ms == 7 && h->cmd_done == 0,
		      "v4 header fields");
	}
	{
		struct mdw_rv_msg_sc_v4 *s =
			(struct mdw_rv_msg_sc_v4 *)(buf + 0x80);
		struct mdw_rv_msg_cb_v4 *c =
			(struct mdw_rv_msg_cb_v4 *)(buf + 0xd0);
		struct mdw_rv_msg_ammu_v4 *a =
			(struct mdw_rv_msg_ammu_v4 *)(buf + 0xe0);

		CHECK(s->type == 2 && s->boost == 50 &&
		      s->cmdbuf_start_idx == 0 && s->num_cmdbufs == 1,
		      "v4 sc fields");
		CHECK(c->device_va == 0x20001000ULL && c->size == 0x1000,
		      "v4 cb fields");
		CHECK(a->cb_head_device_va == 0x30000000 &&
		      a->table_head_device_va == 0 && a->table_size == 0,
		      "v4 ammu fields");
	}
	{
		bool zero = true;
		for (i = 0xec; i < 0x138; i++)
			if (buf[i])
				zero = false;
		for (i = 0x138; i < 0x1000; i++)
			if (buf[i] != 0)
				zero = false;
		CHECK(zero, "v4 exec + page padding zeroed");
	}
	CHECK(get_le32(buf + 0x6c) == 0, "v4 cmd_done byte offset zero");

	/* two subcmds, three cmdbufs, one link */
	memset(&req, 0, sizeof(req));
	memset(sc, 0, sizeof(sc));
	memset(cb, 0, sizeof(cb));
	memset(&link, 0, sizeof(link));
	req.num_subcmds = 2;
	req.subcmds = sc;
	req.adj_matrix = adj2;
	req.num_links = 1;
	req.links = &link;
	sc[0].type = 2;
	sc[0].num_cmdbufs = 2;
	sc[0].cmdbufs = &cb[0];
	sc[1].type = 2;
	sc[1].num_cmdbufs = 1;
	sc[1].cmdbufs = &cb[2];
	cb[0].device_va = 0x1000;
	cb[0].size = 0x40;
	cb[1].device_va = 0x2000;
	cb[1].size = 0x1c0;
	cb[2].device_va = 0x3000;
	cb[2].size = 0x1000;
	link.producer_idx = 0;
	link.consumer_idx = 1;
	link.vid = 7;
	link.va = 0x44;
	link.x = 0x55;
	link.y = 0x66;
	memset(buf, 0x5a, sizeof(buf));
	CHECK(mdw_v4_build(buf, sizeof(buf), &req, &l) == 0,
	      "build v4 2/3/1");
	CHECK(l.total == 0x1f8, "build 2/3/1 total");
	{
		struct mdw_rv_msg_cmd_v4 *h = (struct mdw_rv_msg_cmd_v4 *)buf;
		struct mdw_rv_msg_sc_v4 *s0 =
			(struct mdw_rv_msg_sc_v4 *)(buf + 0x80);
		struct mdw_rv_msg_sc_v4 *s1 =
			(struct mdw_rv_msg_sc_v4 *)(buf + 0x80 + 0x4c);
		struct mdw_rv_msg_cb_v4 *cbs =
			(struct mdw_rv_msg_cb_v4 *)(buf + 0x120);
		struct mdw_rv_sc_link_v4 *lk =
			(struct mdw_rv_sc_link_v4 *)(buf + 0x1d4);

		CHECK(h->num_subcmds == 2 && h->num_cmdbufs == 3 &&
		      h->num_links == 1 && h->link_offset == 0x1d4,
		      "v4 2/3/1 header");
		CHECK(s0->cmdbuf_start_idx == 0 && s0->num_cmdbufs == 2 &&
		      s1->cmdbuf_start_idx == 2 && s1->num_cmdbufs == 1,
		      "v4 sc start indices");
		CHECK(cbs[0].device_va == 0x1000 && cbs[0].size == 0x40 &&
		      cbs[1].device_va == 0x2000 && cbs[1].size == 0x1c0 &&
		      cbs[2].device_va == 0x3000 && cbs[2].size == 0x1000,
		      "v4 cb array");
		CHECK(lk->producer_idx == 0 && lk->consumer_idx == 1 &&
		      lk->vid == 7 && lk->va == 0x44 && lk->x == 0x55 &&
		      lk->y == 0x66, "v4 link copy");
		CHECK(buf[0x70] == 0 && buf[0x71] == 1 && buf[0x72] == 0 &&
		      buf[0x73] == 0, "v4 adj matrix bytes");
	}

	/* validation failures */
	{
		struct mdw_v4_build_req bad;
		struct mdw_v4_build_sc bsc;
		struct mdw_rv_msg_cb_v4 bcb;
		struct mdw_rv_sc_link_v4 blink;
		uint8_t badadj[1] = { 0 };
		uint8_t selfadj[1] = { 1 };
		uint8_t bothadj[4] = { 0, 1, 1, 0 };

		memset(&bad, 0, sizeof(bad));
		memset(&bsc, 0, sizeof(bsc));
		memset(&bcb, 0, sizeof(bcb));
		bad.num_subcmds = 1;
		bsc.type = 2;
		bsc.num_cmdbufs = 1;
		bcb.device_va = 0x1000;
		bcb.size = 0x40;
		bsc.cmdbufs = &bcb;
		bad.subcmds = &bsc;
		bad.adj_matrix = badadj;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == 0,
		      "build baseline valid");
		CHECK(mdw_v4_build(buf, 0x100, &bad, &l) == -ENOSPC,
		      "build tiny buffer rejected");
		bad.priority = 32;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build priority 32 rejected");
		bad.priority = 0;
		bsc.boost = 101;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build boost 101 rejected");
		bsc.boost = 0;
		bsc.vlm_ctx_id = 64;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build vlm_ctx_id 64 rejected");
		bsc.vlm_ctx_id = 0;
		bsc.pack_id = 64;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build pack_id 64 rejected");
		bsc.pack_id = 0;
		bsc.type = 64;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build type 64 rejected");
		bsc.type = 2;
		bsc.num_cmdbufs = 0;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build zero cmdbufs rejected");
		bsc.num_cmdbufs = 65;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build >64 cmdbufs/subcmd rejected");
		bsc.num_cmdbufs = 1;
		bsc.cmdbufs = NULL;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build null cmdbufs rejected");
		bsc.cmdbufs = &bcb;
		bad.adj_matrix = selfadj;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build self adjacency rejected");
		bad.num_subcmds = 2;
		bad.subcmds = (struct mdw_v4_build_sc[2]){ bsc, bsc };
		bad.adj_matrix = bothadj;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build mutual adjacency rejected");
		bad.adj_matrix = (const uint8_t[4]){ 0 };
		bad.num_links = 1;
		memset(&blink, 0, sizeof(blink));
		blink.producer_idx = 3;
		blink.consumer_idx = 0;
		blink.va = 1;
		blink.x = 1;
		blink.y = 1;
		bad.links = &blink;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build bad link producer rejected");
		blink.producer_idx = 2;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build link producer == num_subcmds rejected");
		blink.producer_idx = 0;
		blink.consumer_idx = 2;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build link consumer == num_subcmds rejected");
		blink.producer_idx = 0;
		blink.consumer_idx = 1;
		blink.va = 0;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build zero link va rejected");
		blink.va = 1;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == 0,
		      "build valid link accepted");
		bad.links = NULL;
		CHECK(mdw_v4_build(buf, 0x1000, &bad, &l) == -EINVAL,
		      "build null links rejected");
	}
}

static void test_mdla_builders(void)
{
	uint8_t entry[MDLA_CMD_ENTRY_SIZE];
	struct mdla_cmd_data_v2_0_run_cmd_sync info;

	mdla_run_cmd_info_init(&info, 0x20002000, 0x1000, 1, 0);
	CHECK(info.req.offset_code_buf == 0 && info.req.reserved == 0 &&
	      info.req.size == 0x1000 && info.req.mva == 0x20002000 &&
	      info.req.offset == 0 && info.req.count == 1 &&
	      info.req.id == 0 && info.res.id == 0 && info.res.result == 0 &&
	      info.res.queue_time == 0 && info.res.busy_time == 0 &&
	      info.res.bandwidth == 0 && info.mdla_id == 0,
	      "mdla run_cmd_sync init");

	memset(entry, 0x5a, sizeof(entry));
	mdla_cmd_entry_init(entry, 0x20003000, 0x20004000, 0x20005000,
			    0x1u << 25, 0);
	CHECK(sizeof(entry) == 0x1c0, "mdla entry size 0x1c0");
	CHECK(get_le32(entry + 0x000) == 0x20003000, "entry input act addr");
	CHECK(get_le32(entry + 0x004) == 0x20004000, "entry input wt addr");
	CHECK(get_le32(entry + 0x008) == 0x20005000, "entry output addr");
	CHECK(get_le32(entry + 0x070) ==
	      (MDLA_CMD_LAYER_END | MDLA_CMD_AXI_MAX_BURST_LEN),
	      "entry general_ctrl0 bits");
	CHECK(get_le32(entry + 0x154) == MDLA_CMD_SWCMD_FINISH_INT_EN,
	      "entry tile_cnt_int bits");
	CHECK(get_le32(entry + 0x15c) == MDLA_CMD_INT_SWCMD_DONE,
	      "entry general_ctrl1 bits");
	{
		bool zero = true;

		for (int i = 0; i < 0x1c0; i++) {
			if (i < 0xc)
				continue;
			if (i >= 0x70 && i < 0x74)
				continue;
			if (i >= 0x154 && i < 0x158)
				continue;
			if (i >= 0x15c && i < 0x160)
				continue;
			if (entry[i] != 0)
				zero = false;
		}
		CHECK(zero, "entry other bytes zeroed");
	}
	mdla_cmd_entry_init(entry, 0, 0, 0, 0, MDLA_CMD_WAIT_SWCMD_DONE);
	CHECK(get_le32(entry + 0x15c) ==
	      (MDLA_CMD_INT_SWCMD_DONE | MDLA_CMD_WAIT_SWCMD_DONE),
	      "entry extra ctrl1 bit");
}

int main(void)
{
	test_wire_layout();
	test_ipi_builders();
	test_v4_layout();
	test_v4_build();
	test_mdla_builders();
	printf("{\"ok\": %s, \"checks\": %d, \"failed\": %d}\n",
	       failed ? "false" : "true", checks, failed);
	return failed ? 1 : 0;
}
