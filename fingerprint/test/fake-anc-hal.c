// SPDX-License-Identifier: MIT
/*
 * A stand-in for Motorola's anc.hal.so, for fingerprint/test/cusco. Holds no
 * vendor code: every call returns what the test wrote in $FAKE_HAL:
 *   verify   "<start> <capture> <extract> <compare> <id>" for each attempt
 *   enroll   one result per touch: 400, 401, 403...; a capture code below 300
 *   ids      the enrolled ids, one per line
 *   delay    how long a capture takes, in ms (default 60)
 * A result of 9999 hangs the call and 9998 crashes it. Every call is added
 * to $FAKE_HAL/calls.
 */
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int v[5], enroll_result, enroll_left = 20;

static FILE *file(const char *name, const char *mode)
{
	char path[512];

	snprintf(path, sizeof(path), "%s/%s", getenv("FAKE_HAL"), name);
	return fopen(path, mode);
}

static int result(const char *call, int r)
{
	FILE *f = file("calls", "a");

	fprintf(f, "%s %d\n", call, r);
	fclose(f);
	if (r == 9999)
		for (;;)
			pause();
	if (r == 9998)
		raise(SIGSEGV);
	return r;
}

/* Takes the first line of a file */
static int next(const char *name, char *line, int size)
{
	char rest[4096];
	size_t n;
	FILE *f = file(name, "r");

	if (!f)
		return 0;
	if (!fgets(line, size, f)) {
		fclose(f);
		return 0;
	}
	n = fread(rest, 1, sizeof(rest), f);
	fclose(f);
	f = file(name, "w");
	fwrite(rest, 1, n, f);
	fclose(f);
	return 1;
}

static void wait_capture(void)
{
	FILE *f = file("delay", "r");
	int ms = 60;

	if (f) {
		if (fscanf(f, "%d", &ms) != 1)
			ms = 60;
		fclose(f);
	}
	for (; ms > 0; ms -= 10)
		usleep(10000);
}

int AncCaOpen(void) { return result("open", 0); }
int InitSensor(void) { return result("init", 0); }
int SensorGetChipId(unsigned int *id) { *id = 0x5446; return 0; }
int AlgorithmInit(void) { return 0; }
int ExtensionLoadCalibration(void) { return 0; }
int TemplateSetActiveGroup(unsigned int gid, const char *path) { (void)gid; (void)path; return 0; }
int TemplateLoadDatabase(void) { return 0; }
int SensorSetPowerMode(int mode) { return result(mode == 2 ? "idle" : "power", 0); }
int SensorIsAbnormalExpo(void) { return 0; }

int GetAllFingerprintsId(unsigned int *ids, unsigned int max, unsigned int *count)
{
	FILE *f = file("ids", "r");

	*count = 0;
	if (!f)
		return 0;
	while (*count < max && fscanf(f, "%u", &ids[*count]) == 1)
		(*count)++;
	fclose(f);
	return 0;
}

int DeleteFingerprint(unsigned int id, unsigned char *flag)
{
	unsigned int ids[5], n, i;
	FILE *f;

	*flag = 0;
	GetAllFingerprintsId(ids, 5, &n);
	f = file("ids", "w");
	for (i = 0; i < n; i++)
		if (ids[i] != id)
			fprintf(f, "%u\n", ids[i]);
	fclose(f);
	return result("delete", 0);
}

int AlgoInitVerify(int first, int unused)
{
	char line[128];

	(void)first;
	(void)unused;
	memset(v, 0, sizeof(v));
	v[0] = -1;	/* an attempt the test did not write down fails */
	if (next("verify", line, sizeof(line)))
		sscanf(line, "%d %d %d %d %d", &v[0], &v[1], &v[2], &v[3], &v[4]);
	return result("verify-start", v[0]);
}

int SensorCaptureImageWithMode(int mode, unsigned char *info, unsigned int len)
{
	(void)mode;
	memset(info, 0xff, len);
	result("capture-start", 0);
	wait_capture();
	return result("capture", v[1]);
}

int AlgoVerifyExtractFeature(int retry, int abnormal, int state, int *ratio)
{
	(void)retry;
	(void)abnormal;
	(void)state;
	*ratio = 0;
	return result("extract", v[2]);
}

int AlgoCompareFeature(int *id, unsigned int *study, int *status)
{
	*id = v[4];
	*study = 0;
	*status = 0;
	return result("compare", v[3]);
}

int AlgoDeinitVerify(void) { return result("verify-end", 0); }
int AlgoInitEnroll(void) { enroll_left = 20; return result("enroll-start", 0); }

int SensorCaptureImage(void)
{
	char line[32];

	enroll_result = next("enroll", line, sizeof(line)) ? atoi(line) : -1;
	result("capture-start", 0);
	wait_capture();
	return result("capture", enroll_result < 300 || enroll_result > 9000 ? enroll_result : 0);
}

int AlgoEnrollExtractFeature(void) { return result("extract", 300); }

int AlgoEnrollFeature(int *left, int *id)
{
	*id = 0;
	if (enroll_result == 401 || enroll_result == 400)
		enroll_left--;
	*left = enroll_left;
	return result("enroll", enroll_result);
}

int AlgoDeinitEnroll(int *id, int save, unsigned char *flag)
{
	FILE *f;

	*flag = 0;
	*id = 0;
	if (save) {
		*id = 777001;
		f = file("ids", "a");
		fprintf(f, "%d\n", *id);
		fclose(f);
	}
	return result(save ? "enroll-save" : "enroll-cancel", 0);
}
