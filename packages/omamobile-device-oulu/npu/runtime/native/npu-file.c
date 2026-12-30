// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
/*
 * npu-file - tiny static aarch64 helper for the confined bionic NPU chroot.
 *
 * The owner-extracted runtime allowlist has no /system/bin/sh, cat or ls, so
 * NPU model validation runs this clean-room binary inside the chroot to list
 * a /data output directory and copy .raw output files to stdout:
 *
 *   omamobile-npu-exec run /vendor/bin/litert/npu-file ls /data/npu_validate/npu
 *   omamobile-npu-exec run /vendor/bin/litert/npu-file cat /data/npu_validate/npu/out.raw > host.raw
 *
 * It only uses libc; no vendor library, no network, no device access.
 */
#include <dirent.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static int do_ls(const char *dir)
{
	DIR *d = opendir(dir);
	struct dirent *de;
	int n = 0;

	if (!d) {
		fprintf(stderr, "npu-file: opendir %s: %s\n", dir, strerror(errno));
		return 1;
	}
	/* collect and sort names so callers get deterministic output */
	char *names[1024];
	size_t count = 0;
	while ((de = readdir(d)) != NULL && count < 1024) {
		if (!strcmp(de->d_name, ".") || !strcmp(de->d_name, ".."))
			continue;
		names[count] = strdup(de->d_name);
		if (!names[count]) {
			fprintf(stderr, "npu-file: out of memory\n");
			closedir(d);
			for (size_t i = 0; i < count; i++)
				free(names[i]);
			return 1;
		}
		count++;
	}
	closedir(d);
	for (size_t i = 0; i < count; i++) {
		for (size_t j = i + 1; j < count; j++) {
			if (strcmp(names[i], names[j]) > 0) {
				char *t = names[i];
				names[i] = names[j];
				names[j] = t;
			}
		}
	}
	for (size_t i = 0; i < count; i++) {
		printf("%s\n", names[i]);
		n++;
		free(names[i]);
	}
	return n ? 0 : 1;
}

static int do_cat(int argc, char **argv)
{
	int ret = 0;

	for (int i = 0; i < argc; i++) {
		FILE *f = fopen(argv[i], "rb");
		unsigned char buf[65536];
		size_t n;

		if (!f) {
			fprintf(stderr, "npu-file: open %s: %s\n", argv[i],
				strerror(errno));
			ret = 1;
			continue;
		}
		while ((n = fread(buf, 1, sizeof(buf), f)) > 0) {
			if (fwrite(buf, 1, n, stdout) != n) {
				fprintf(stderr, "npu-file: write error\n");
				ret = 1;
				break;
			}
		}
		if (ferror(f)) {
			fprintf(stderr, "npu-file: read error %s\n", argv[i]);
			ret = 1;
		}
		fclose(f);
	}
	fflush(stdout);
	return ret;
}

static int do_mkdir_p(const char *path)
{
	char *copy = strdup(path);
	char *p;
	int ret = 0;

	if (!copy) {
		fprintf(stderr, "npu-file: out of memory\n");
		return 1;
	}
	for (p = copy + 1; *p; p++) {
		if (*p != '/')
			continue;
		*p = '\0';
		if (mkdir(copy, 0755) && errno != EEXIST) {
			fprintf(stderr, "npu-file: mkdir %s: %s\n", copy,
				strerror(errno));
			ret = 1;
			break;
		}
		*p = '/';
	}
	if (!ret && mkdir(copy, 0755) && errno != EEXIST) {
		fprintf(stderr, "npu-file: mkdir %s: %s\n", copy,
			strerror(errno));
		ret = 1;
	}
	free(copy);
	return ret;
}

static int usage(void)
{
	fprintf(stderr, "usage: npu-file ls DIR | cat FILE... | mkdir [-p] DIR\n");
	return 2;
}

int main(int argc, char **argv)
{
	if (argc < 3)
		return usage();
	if (!strcmp(argv[1], "ls"))
		return do_ls(argv[2]);
	if (!strcmp(argv[1], "cat"))
		return do_cat(argc - 2, argv + 2);
	if (!strcmp(argv[1], "mkdir")) {
		int arg = 2;

		if (arg < argc && !strcmp(argv[arg], "-p"))
			arg++;
		if (arg >= argc)
			return usage();
		return do_mkdir_p(argv[arg]);
	}
	return usage();
}
