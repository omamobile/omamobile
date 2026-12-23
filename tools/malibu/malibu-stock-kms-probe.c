// SPDX-License-Identifier: MIT
/*
 * Minimal dependency-free DRM/KMS modeset diagnostic over stock D1 vs_drm
 * (/dev/dri/card0) for Pixel 11 (grizzly) / Pixel 11 Pro XL (kodiak).
 *
 * Replaces the need to boot full Android init / servicemanager / SurfaceFlinger
 * in RAM just to trigger cold DSI0 / CGYDA / DC9x00 initialization from stock
 * kernel modules (vs_drm.ko + mipi-dsi2h.ko + mipi-cdphy.ko + panel-gs-pkcgda.ko).
 */

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_mode.h>

#define MAX_IDS 32
#define MAX_MODES 32
#define MAX_ENCODERS 16
#define MAX_PROPS 64

struct atomic_req_buf {
	uint32_t objs[MAX_IDS];
	uint32_t obj_counts[MAX_IDS];
	uint32_t props[MAX_PROPS];
	uint64_t values[MAX_PROPS];
	uint32_t num_objs;
	uint32_t num_props;
};

static int xioctl(int fd, unsigned long req, void *arg)
{
	int ret;

	do {
		ret = ioctl(fd, req, arg);
	} while (ret < 0 && errno == EINTR);
	return ret;
}

static int parse_nonneg_int(const char *s, int *out)
{
	char *end = NULL;
	long val;

	if (!s || !*s)
		return -1;
	errno = 0;
	val = strtol(s, &end, 10);
	if (errno != 0 || !end || *end != '\0' || val < 0 || val > INT_MAX)
		return -1;
	*out = (int)val;
	return 0;
}

static int set_client_cap(int fd, uint64_t cap, uint64_t val)
{
	struct drm_set_client_cap req = { .capability = cap, .value = val };

	return xioctl(fd, DRM_IOCTL_SET_CLIENT_CAP, &req);
}

static uint32_t find_obj_prop(int fd, uint32_t obj_id, uint32_t obj_type,
			      const char *want, uint64_t *val_out, int verbose)
{
	uint32_t ids[MAX_PROPS] = {0};
	uint64_t vals[MAX_PROPS] = {0};
	struct drm_mode_obj_get_properties gp = {
		.props_ptr = (uint64_t)(uintptr_t)ids,
		.prop_values_ptr = (uint64_t)(uintptr_t)vals,
		.count_props = MAX_PROPS,
		.obj_id = obj_id,
		.obj_type = obj_type,
	};

	if (xioctl(fd, DRM_IOCTL_MODE_OBJ_GETPROPERTIES, &gp) < 0)
		return 0;

	uint32_t limit = gp.count_props < MAX_PROPS ? gp.count_props : MAX_PROPS;

	for (uint32_t i = 0; i < limit; i++) {
		struct drm_mode_get_property prop = { .prop_id = ids[i] };

		if (xioctl(fd, DRM_IOCTL_MODE_GETPROPERTY, &prop) < 0)
			continue;
		if (verbose)
			printf("      prop[%u]=%s (id=%u flags=0x%x val=%llu)\n",
			       i, prop.name, prop.prop_id, prop.flags,
			       (unsigned long long)vals[i]);
		if (want && strcmp(prop.name, want) == 0) {
			if (val_out)
				*val_out = vals[i];
			return prop.prop_id;
		}
	}
	return 0;
}

static int atomic_buf_add(struct atomic_req_buf *buf, uint32_t obj_id,
			  uint32_t prop_id, uint64_t value)
{
	if (!prop_id || buf->num_props >= MAX_PROPS)
		return -1;
	if (buf->num_objs == 0 || buf->objs[buf->num_objs - 1] != obj_id) {
		if (buf->num_objs >= MAX_IDS)
			return -1;
		buf->objs[buf->num_objs] = obj_id;
		buf->obj_counts[buf->num_objs] = 0;
		buf->num_objs++;
	}
	buf->obj_counts[buf->num_objs - 1]++;
	buf->props[buf->num_props] = prop_id;
	buf->values[buf->num_props] = value;
	buf->num_props++;
	return 0;
}

static uint32_t pick_primary_plane(int fd, uint32_t crtc_idx, int dump)
{
	uint32_t plane_ids[MAX_IDS] = {0};
	struct drm_mode_get_plane_res pres = {
		.plane_id_ptr = (uint64_t)(uintptr_t)plane_ids,
		.count_planes = MAX_IDS,
	};

	if (set_client_cap(fd, DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1) < 0)
		return 0;
	if (xioctl(fd, DRM_IOCTL_MODE_GETPLANERESOURCES, &pres) < 0)
		return 0;

	if (dump)
		printf("DRM planes: count=%u\n", pres.count_planes);

	uint32_t limit = pres.count_planes < MAX_IDS ? pres.count_planes : MAX_IDS;
	uint32_t fallback = 0;

	for (uint32_t i = 0; i < limit; i++) {
		uint32_t fmts[MAX_IDS] = {0};
		struct drm_mode_get_plane p = {
			.plane_id = plane_ids[i],
			.format_type_ptr = (uint64_t)(uintptr_t)fmts,
			.count_format_types = MAX_IDS,
		};
		uint64_t ptype = 0;

		if (xioctl(fd, DRM_IOCTL_MODE_GETPLANE, &p) < 0)
			continue;
		find_obj_prop(fd, p.plane_id, DRM_MODE_OBJECT_PLANE, "type", &ptype, dump);
		if (dump) {
			printf("  plane[%u] id=%u crtc=%u fb=%u possible_crtcs=0x%x type=%llu\n",
			       i, p.plane_id, p.crtc_id, p.fb_id,
			       p.possible_crtcs, (unsigned long long)ptype);
		}
		if (p.possible_crtcs & (1U << crtc_idx)) {
			if (ptype == 1) /* DRM_PLANE_TYPE_PRIMARY */
				return p.plane_id;
			if (!fallback)
				fallback = p.plane_id;
		}
	}
	return fallback;
}

static int run_atomic_modeset(int fd, uint32_t conn_id, uint32_t crtc_id,
			      uint32_t plane_id, uint32_t fb_id,
			      const struct drm_mode_modeinfo *mode)
{
	struct drm_mode_create_blob blob = {
		.data = (uint64_t)(uintptr_t)mode,
		.length = sizeof(*mode),
	};
	struct drm_mode_destroy_blob dblob = {0};
	struct atomic_req_buf buf = {0};
	uint32_t p_conn_crtc, p_crtc_active, p_crtc_mode;
	uint32_t p_fb, p_p_crtc, p_sx, p_sy, p_sw, p_sh, p_cx, p_cy, p_cw, p_ch;

	if (set_client_cap(fd, DRM_CLIENT_CAP_ATOMIC, 1) < 0) {
		perror("DRM_CLIENT_CAP_ATOMIC");
		return -1;
	}
	if (xioctl(fd, DRM_IOCTL_MODE_CREATEPROPBLOB, &blob) < 0) {
		perror("DRM_IOCTL_MODE_CREATEPROPBLOB");
		return -1;
	}
	dblob.blob_id = blob.blob_id;

	p_conn_crtc = find_obj_prop(fd, conn_id, DRM_MODE_OBJECT_CONNECTOR, "CRTC_ID", NULL, 0);
	p_crtc_active = find_obj_prop(fd, crtc_id, DRM_MODE_OBJECT_CRTC, "ACTIVE", NULL, 0);
	p_crtc_mode = find_obj_prop(fd, crtc_id, DRM_MODE_OBJECT_CRTC, "MODE_ID", NULL, 0);
	p_fb = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "FB_ID", NULL, 0);
	p_p_crtc = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_ID", NULL, 0);
	p_sx = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_X", NULL, 0);
	p_sy = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_Y", NULL, 0);
	p_sw = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_W", NULL, 0);
	p_sh = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "SRC_H", NULL, 0);
	p_cx = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_X", NULL, 0);
	p_cy = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_Y", NULL, 0);
	p_cw = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_W", NULL, 0);
	p_ch = find_obj_prop(fd, plane_id, DRM_MODE_OBJECT_PLANE, "CRTC_H", NULL, 0);

	if (atomic_buf_add(&buf, conn_id, p_conn_crtc, crtc_id) < 0 ||
	    atomic_buf_add(&buf, crtc_id, p_crtc_active, 1) < 0 ||
	    atomic_buf_add(&buf, crtc_id, p_crtc_mode, blob.blob_id) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_fb, fb_id) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_p_crtc, crtc_id) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_sx, 0) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_sy, 0) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_sw, (uint64_t)mode->hdisplay << 16) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_sh, (uint64_t)mode->vdisplay << 16) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_cx, 0) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_cy, 0) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_cw, mode->hdisplay) < 0 ||
	    atomic_buf_add(&buf, plane_id, p_ch, mode->vdisplay) < 0) {
		fprintf(stderr, "Missing required atomic KMS property on conn/crtc/plane\n");
		xioctl(fd, DRM_IOCTL_MODE_DESTROYPROPBLOB, &dblob);
		return -1;
	}

	struct drm_mode_atomic req = {
		.flags = DRM_MODE_ATOMIC_ALLOW_MODESET,
		.count_objs = buf.num_objs,
		.objs_ptr = (uint64_t)(uintptr_t)buf.objs,
		.count_props_ptr = (uint64_t)(uintptr_t)buf.obj_counts,
		.props_ptr = (uint64_t)(uintptr_t)buf.props,
		.prop_values_ptr = (uint64_t)(uintptr_t)buf.values,
	};
	int rc = xioctl(fd, DRM_IOCTL_MODE_ATOMIC, &req);

	if (rc < 0)
		perror("DRM_IOCTL_MODE_ATOMIC");

	xioctl(fd, DRM_IOCTL_MODE_DESTROYPROPBLOB, &dblob);
	return rc;
}

static struct drm_mode_modeinfo pick_preferred_mode(const struct drm_mode_modeinfo *modes,
						    uint32_t count)
{
	uint32_t limit = count < MAX_MODES ? count : MAX_MODES;

	for (uint32_t m = 0; m < limit; m++) {
		if (modes[m].type & DRM_MODE_TYPE_PREFERRED)
			return modes[m];
	}
	return modes[0];
}

static void print_usage(const char *prog)
{
	printf("Usage: %s [--card PATH] [--hold SEC | --no-hold] [--atomic] [--dump]\n"
	       "       %s [CARD_PATH [HOLD_SEC]]\n",
	       prog, prog);
}

int main(int argc, char **argv)
{
	const char *card = "/dev/dri/card0";
	int hold_sec = 2;
	int dump_only = 0;
	int use_atomic = 0;
	int pos = 0;
	int exit_code = 1;

	for (int i = 1; i < argc; i++) {
		if (strcmp(argv[i], "--help") == 0 || strcmp(argv[i], "-h") == 0) {
			print_usage(argv[0]);
			return 0;
		} else if (strcmp(argv[i], "--dump") == 0) {
			dump_only = 1;
		} else if (strcmp(argv[i], "--atomic") == 0) {
			use_atomic = 1;
		} else if (strcmp(argv[i], "--no-hold") == 0) {
			hold_sec = 0;
		} else if (strcmp(argv[i], "--card") == 0 && i + 1 < argc) {
			card = argv[++i];
		} else if (strcmp(argv[i], "--hold") == 0 && i + 1 < argc) {
			if (parse_nonneg_int(argv[++i], &hold_sec) < 0) {
				fprintf(stderr, "Invalid --hold value: %s\n", argv[i]);
				return 2;
			}
		} else if (argv[i][0] != '-') {
			if (pos == 0) {
				card = argv[i];
			} else if (pos == 1) {
				if (parse_nonneg_int(argv[i], &hold_sec) < 0) {
					fprintf(stderr, "Invalid hold duration: %s\n", argv[i]);
					return 2;
				}
			} else {
				fprintf(stderr, "Unexpected positional argument: %s\n", argv[i]);
				print_usage(argv[0]);
				return 2;
			}
			pos++;
		} else {
			fprintf(stderr, "Unknown option: %s\n", argv[i]);
			print_usage(argv[0]);
			return 2;
		}
	}

	int fd = open(card, O_RDWR | O_CLOEXEC);
	uint32_t fb_ids[MAX_IDS] = {0}, crtc_ids[MAX_IDS] = {0};
	uint32_t conn_ids[MAX_IDS] = {0}, enc_ids[MAX_IDS] = {0};
	struct drm_mode_card_res res = {0};
	uint32_t chosen_conn = 0, chosen_crtc = 0, chosen_enc = 0, chosen_crtc_idx = 0;
	struct drm_mode_modeinfo chosen_mode = {0};
	int found = 0;

	if (fd < 0) {
		perror("open drm card");
		return 1;
	}

	res.fb_id_ptr = (uint64_t)(uintptr_t)fb_ids;
	res.crtc_id_ptr = (uint64_t)(uintptr_t)crtc_ids;
	res.connector_id_ptr = (uint64_t)(uintptr_t)conn_ids;
	res.encoder_id_ptr = (uint64_t)(uintptr_t)enc_ids;
	res.count_fbs = MAX_IDS;
	res.count_crtcs = MAX_IDS;
	res.count_connectors = MAX_IDS;
	res.count_encoders = MAX_IDS;

	if (xioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) < 0) {
		perror("DRM_IOCTL_MODE_GETRESOURCES");
		close(fd);
		return 1;
	}
	printf("DRM resources: crtcs=%u connectors=%u encoders=%u\n",
	       res.count_crtcs, res.count_connectors, res.count_encoders);

	uint32_t conn_limit = res.count_connectors < MAX_IDS ? res.count_connectors : MAX_IDS;

	for (uint32_t i = 0; i < conn_limit; i++) {
		struct drm_mode_get_connector conn = {0};
		struct drm_mode_modeinfo modes[MAX_MODES] = {0};
		uint32_t props[MAX_PROPS] = {0};
		uint64_t prop_vals[MAX_PROPS] = {0};
		uint32_t encs[MAX_ENCODERS] = {0};

		conn.connector_id = conn_ids[i];
		conn.modes_ptr = (uint64_t)(uintptr_t)modes;
		conn.props_ptr = (uint64_t)(uintptr_t)props;
		conn.prop_values_ptr = (uint64_t)(uintptr_t)prop_vals;
		conn.encoders_ptr = (uint64_t)(uintptr_t)encs;
		conn.count_modes = MAX_MODES;
		conn.count_props = MAX_PROPS;
		conn.count_encoders = MAX_ENCODERS;

		if (xioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) < 0)
			continue;

		printf("  connector[%u] id=%u type=%u conn=%u modes=%u enc=%u\n",
		       i, conn.connector_id, conn.connector_type,
		       conn.connection, conn.count_modes, conn.encoder_id);
		if (dump_only) {
			uint32_t mlimit = conn.count_modes < MAX_MODES ? conn.count_modes : MAX_MODES;

			for (uint32_t m = 0; m < mlimit; m++)
				printf("    mode[%u]: %ux%u@%u (%s)\n",
				       m, modes[m].hdisplay, modes[m].vdisplay,
				       modes[m].vrefresh, modes[m].name);
			find_obj_prop(fd, conn.connector_id, DRM_MODE_OBJECT_CONNECTOR, NULL, NULL, 1);
		}

		if (conn.connection == 1 && conn.count_modes > 0 && !found) {
			chosen_conn = conn.connector_id;
			chosen_mode = pick_preferred_mode(modes, conn.count_modes);
			chosen_enc = conn.encoder_id ? conn.encoder_id : (conn.count_encoders ? encs[0] : 0);
			found = 1;
		}
	}

	uint32_t crtc_limit = res.count_crtcs < MAX_IDS ? res.count_crtcs : MAX_IDS;

	if (dump_only) {
		for (uint32_t i = 0; i < crtc_limit; i++) {
			struct drm_mode_crtc c = { .crtc_id = crtc_ids[i] };

			if (xioctl(fd, DRM_IOCTL_MODE_GETCRTC, &c) == 0) {
				printf("  crtc[%u] id=%u fb=%u active=%u %ux%u\n",
				       i, c.crtc_id, c.fb_id, c.mode_valid,
				       c.mode.hdisplay, c.mode.vdisplay);
				find_obj_prop(fd, c.crtc_id, DRM_MODE_OBJECT_CRTC, NULL, NULL, 1);
			}
		}
		pick_primary_plane(fd, 0, 1);
		close(fd);
		return 0;
	}

	if (!found || !chosen_enc) {
		fprintf(stderr, "No connected DRM DSI/output mode ready\n");
		close(fd);
		return 1;
	}

	struct drm_mode_get_encoder enc = { .encoder_id = chosen_enc };

	if (xioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc) < 0) {
		perror("DRM_IOCTL_MODE_GETENCODER");
		close(fd);
		return 1;
	}
	chosen_crtc = enc.crtc_id;
	for (uint32_t i = 0; i < crtc_limit; i++) {
		if ((chosen_crtc && crtc_ids[i] == chosen_crtc) ||
		    (!chosen_crtc && (enc.possible_crtcs & (1U << i)))) {
			chosen_crtc = crtc_ids[i];
			chosen_crtc_idx = i;
			break;
		}
	}
	if (!chosen_crtc) {
		fprintf(stderr, "No compatible CRTC for encoder %u\n", chosen_enc);
		close(fd);
		return 1;
	}

	struct drm_mode_create_dumb dumb = {
		.width = chosen_mode.hdisplay,
		.height = chosen_mode.vdisplay,
		.bpp = 32,
	};
	if (xioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &dumb) < 0) {
		perror("DRM_IOCTL_MODE_CREATE_DUMB");
		close(fd);
		return 1;
	}
	if (dumb.size < (uint64_t)chosen_mode.vdisplay * dumb.pitch || dumb.size > SIZE_MAX) {
		fprintf(stderr, "Invalid dumb buffer size: %llu\n",
			(unsigned long long)dumb.size);
		goto out_destroy_dumb;
	}

	struct drm_mode_map_dumb map_req = { .handle = dumb.handle };

	if (xioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map_req) < 0) {
		perror("DRM_IOCTL_MODE_MAP_DUMB");
		goto out_destroy_dumb;
	}

	void *pix = mmap(NULL, (size_t)dumb.size, PROT_READ | PROT_WRITE, MAP_SHARED,
			 fd, (off_t)map_req.offset);

	if (pix == MAP_FAILED) {
		perror("mmap dumb");
		goto out_destroy_dumb;
	}
	/* Paint solid dark slate diagnostic frame (XRGB8888: 0x001e293b) */
	uint32_t *px = pix;
	size_t nwords = (size_t)dumb.size / 4;

	for (size_t k = 0; k < nwords; k++)
		px[k] = 0x001e293bU;
	munmap(pix, (size_t)dumb.size);

	struct drm_mode_fb_cmd2 fb = {
		.width = chosen_mode.hdisplay,
		.height = chosen_mode.vdisplay,
		.pixel_format = DRM_FORMAT_XRGB8888,
		.handles = { dumb.handle, 0, 0, 0 },
		.pitches = { dumb.pitch, 0, 0, 0 },
	};
	if (xioctl(fd, DRM_IOCTL_MODE_ADDFB2, &fb) < 0) {
		perror("DRM_IOCTL_MODE_ADDFB2");
		goto out_destroy_dumb;
	}

	if (use_atomic) {
		uint32_t plane_id = pick_primary_plane(fd, chosen_crtc_idx, 0);

		if (!plane_id) {
			fprintf(stderr, "No compatible plane found for crtc %u\n", chosen_crtc);
			goto out_rmfb;
		}
		if (run_atomic_modeset(fd, chosen_conn, chosen_crtc,
				       plane_id, fb.fb_id, &chosen_mode) < 0)
			goto out_rmfb;
		printf("ATOMIC OK: conn=%u crtc=%u plane=%u fb=%u mode=%ux%u@%u\n",
		       chosen_conn, chosen_crtc, plane_id, fb.fb_id,
		       chosen_mode.hdisplay, chosen_mode.vdisplay, chosen_mode.vrefresh);
	} else {
		struct drm_mode_crtc set_crtc = {
			.crtc_id = chosen_crtc,
			.fb_id = fb.fb_id,
			.set_connectors_ptr = (uint64_t)(uintptr_t)&chosen_conn,
			.count_connectors = 1,
			.mode = chosen_mode,
			.mode_valid = 1,
		};
		if (xioctl(fd, DRM_IOCTL_MODE_SETCRTC, &set_crtc) < 0) {
			perror("DRM_IOCTL_MODE_SETCRTC");
			goto out_rmfb;
		}
		printf("SETCRTC OK: conn=%u crtc=%u fb=%u mode=%ux%u@%u\n",
		       chosen_conn, chosen_crtc, fb.fb_id,
		       chosen_mode.hdisplay, chosen_mode.vdisplay, chosen_mode.vrefresh);
	}

	if (hold_sec > 0)
		sleep((unsigned int)hold_sec);
	exit_code = 0;

out_rmfb:
	xioctl(fd, DRM_IOCTL_MODE_RMFB, &fb.fb_id);
out_destroy_dumb:
	{
		struct drm_mode_destroy_dumb d = { .handle = dumb.handle };

		xioctl(fd, DRM_IOCTL_MODE_DESTROY_DUMB, &d);
	}
	close(fd);
	return exit_code;
}
