// SPDX-License-Identifier: MIT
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
		names[count++] = strdup(de->d_name);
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

static int usage(void)
{
	fprintf(stderr, "usage: npu-file ls DIR | cat FILE... | mkdir DIR\n");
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
		if (mkdir(argv[2], 0755) && errno != EEXIST) {
			fprintf(stderr, "npu-file: mkdir %s: %s\n", argv[2],
				strerror(errno));
			return 1;
		}
		return 0;
	}
	return usage();
}
