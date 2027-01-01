// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * mdw-proto-tool.c - tiny CLI for the clean-room MDW wire/v4/MDLA builders.
 * Useful for offline inspection and for generating a 0x1C0 MDLA probe entry.
 *
 *   mdw-proto-tool ipi-basic [--sync N] [--stat-iova N] [--stat-size N]
 *   mdw-proto-tool ipi-cmd [--sync N] [--iova N] [--size N]
 *   mdw-proto-tool v4 [--out FILE] [--cb-va N]
 *   mdw-proto-tool mdla-entry [--out FILE] [--in VA] [--wt VA] [--out-va VA]
 */
#include "mdw_proto.h"

#include <errno.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint64_t parse_u64(const char *s, uint64_t def)
{
	char *end = NULL;
	unsigned long long v;

	if (!s)
		return def;
	v = strtoull(s, &end, 0);
	if (!end || *end)
		return def;
	return (uint64_t)v;
}

static int write_file(const char *path, const void *buf, size_t len)
{
	FILE *f = path ? fopen(path, "wb") : stdout;

	if (!f) {
		fprintf(stderr, "mdw-proto-tool: %s: %s\n", path,
			strerror(errno));
		return 1;
	}
	if (fwrite(buf, 1, len, f) != len) {
		fprintf(stderr, "mdw-proto-tool: write failed\n");
		if (f != stdout)
			fclose(f);
		return 1;
	}
	if (f != stdout)
		fclose(f);
	return 0;
}

int main(int argc, char **argv)
{
	const char *cmd;
	const char *out = NULL;
	uint64_t sync = 0x1122334455667788ULL;
	uint64_t stat_iova = 0x20000000ULL;
	uint64_t size = 0x1000, iova = 0x20000000ULL;
	uint64_t cb_va = 0x20002000ULL, in_va = 0x20003000ULL;
	uint64_t wt_va = 0x20004000ULL, out_va = 0x20005000ULL;
	struct mdw_ipi_msg m;

	if (argc < 2) {
		fprintf(stderr, "usage: mdw-proto-tool ipi-basic|ipi-cmd|v4|mdla-entry [options]\n");
		return 2;
	}
	cmd = argv[1];
	for (int i = 2; i < argc; i++) {
		if (!strcmp(argv[i], "--out") && i + 1 < argc)
			out = argv[++i];
		else if (!strcmp(argv[i], "--sync") && i + 1 < argc)
			sync = parse_u64(argv[++i], sync);
		else if (!strcmp(argv[i], "--stat-iova") && i + 1 < argc)
			stat_iova = parse_u64(argv[++i], stat_iova);
		else if (!strcmp(argv[i], "--stat-size") && i + 1 < argc)
			size = parse_u64(argv[++i], size);
		else if (!strcmp(argv[i], "--iova") && i + 1 < argc)
			iova = parse_u64(argv[++i], iova);
		else if (!strcmp(argv[i], "--size") && i + 1 < argc)
			size = parse_u64(argv[++i], size);
		else if (!strcmp(argv[i], "--cb-va") && i + 1 < argc)
			cb_va = parse_u64(argv[++i], cb_va);
		else if (!strcmp(argv[i], "--in") && i + 1 < argc)
			in_va = parse_u64(argv[++i], in_va);
		else if (!strcmp(argv[i], "--wt") && i + 1 < argc)
			wt_va = parse_u64(argv[++i], wt_va);
		else if (!strcmp(argv[i], "--out-va") && i + 1 < argc)
			out_va = parse_u64(argv[++i], out_va);
		else {
			fprintf(stderr, "mdw-proto-tool: unknown option %s\n",
				argv[i]);
			return 2;
		}
	}

	if (!strcmp(cmd, "ipi-basic")) {
		if (mdw_ipi_build_hs_basic(&m, sync, stat_iova,
					   (uint32_t)size)) {
			fprintf(stderr, "build failed\n");
			return 1;
		}
		if (write_file(out, &m, sizeof(m)))
			return 1;
		fprintf(stderr, "wrote mdw_ipi_msg HANDSHAKE BASIC (%zu bytes)\n",
			sizeof(m));
		return 0;
	}
	if (!strcmp(cmd, "ipi-cmd")) {
		if (mdw_ipi_build_apu_cmd(&m, sync, 0, iova, (uint32_t)size)) {
			fprintf(stderr, "build failed\n");
			return 1;
		}
		if (write_file(out, &m, sizeof(m)))
			return 1;
		fprintf(stderr, "wrote mdw_ipi_msg APU_CMD (%zu bytes)\n",
			sizeof(m));
		return 0;
	}
	if (!strcmp(cmd, "v4")) {
		uint8_t buf[4096];
		struct mdw_v4_build_req req;
		struct mdw_v4_build_sc sc;
		struct mdw_rv_msg_cb_v4 cb[2];
		struct mdw_v4_layout l;
		uint8_t adj[1] = { 0 };

		memset(&req, 0, sizeof(req));
		memset(&sc, 0, sizeof(sc));
		memset(cb, 0, sizeof(cb));
		cb[0].device_va = cb_va;
		cb[0].size = 0x1000;
		cb[1].device_va = cb_va + 0x1000;
		cb[1].size = 0x1000;
		sc.type = 2;
		sc.num_cmdbufs = 2;
		sc.cmdbufs = cb;
		req.session_id = 0x1111;
		req.cmd_id = 0x2222;
		req.inference_id = 0x3333;
		req.pid = 1;
		req.tgid = 1;
		req.num_subcmds = 1;
		req.subcmds = &sc;
		req.adj_matrix = adj;
		req.cb_head_device_va = (uint32_t)cb_va;
		if (mdw_v4_build(buf, sizeof(buf), &req, &l)) {
			fprintf(stderr, "v4 build failed\n");
			return 1;
		}
		if (write_file(out, buf, l.page_total))
			return 1;
		fprintf(stderr,
			"wrote v4 cmd buffer: total=0x%x page_total=0x%x "
			"sc@0x%x cb@0x%x ammu@0x%x exec@0x%x\n",
			l.total, l.page_total, l.sc_offset, l.cb_offset,
			l.ammu_offset, l.exec_offset);
		return 0;
	}
	if (!strcmp(cmd, "mdla-entry")) {
		uint8_t e[MDLA_CMD_ENTRY_SIZE];

		mdla_cmd_entry_init(e, (uint32_t)in_va, (uint32_t)wt_va,
				    (uint32_t)out_va, 0, 0);
		if (write_file(out, e, sizeof(e)))
			return 1;
		fprintf(stderr,
			"wrote MDLA 0x1C0 probe entry in=0x%" PRIx64
			" wt=0x%" PRIx64 " out=0x%" PRIx64 "\n",
			in_va, wt_va, out_va);
		return 0;
	}
	fprintf(stderr, "mdw-proto-tool: unknown command %s\n", cmd);
	return 2;
}
