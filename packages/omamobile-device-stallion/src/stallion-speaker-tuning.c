// SPDX-License-Identifier: MIT
/*
 * Give the AoC's speaker protection on the Pixel 10a what stock's audio HAL
 * gives it once the sound card is up (device/stallion/BRINGUP-M2.md, the
 * 2026-11-28 evening entries): TI's speaker protection runs in the AoC's
 * speaker sink (block 16, component 29) and starts on TI's default
 * parameters, with no calibration and in mode 0 (the earpiece's).
 *
 *   1. The tuning, one channel per key (18 left, top speaker; 19 right,
 *      bottom), from the owner's ti_sp_tuning.bin (tools/extract-vendor-firmware,
 *      never shipped): a header with the channel count and the total size
 *      at offset 72, the data from offset 88.
 *   2. The calibration (key 20): for each channel the coil's resistance and
 *      temperature in Q19 and a done flag. Stock reads the factory values
 *      from persist, which Linux never touches, and otherwise uses the
 *      defaults of its platform configuration, which this sends: 5.815 and
 *      6.88 ohm at 25 degrees C.
 *   3. The driver op mode (key 25): parameter 0x20010f0e, 3 (speaker).
 *   4. The library mode (key 17): 2, the protection on.
 *
 * Each bulk payload {u32 key, u32 size, data} goes into a 16 KiB buffer
 * written to /dev/acd-audio_bulk_tx, then CMD_AUDIO_OUTPUT_SET_PARAMETER_BULK
 * (210) goes to /dev/acd-audio_output_tuning; the library mode is a
 * CMD_AUDIO_OUTPUT_SET_PARAMETER (209). The AoC answers each command with
 * its header, whose reply field is 0 when it took it. It stops at the first
 * command the AoC does not take.
 *
 *   stallion-speaker-tuning [FILE]      send it (default: the firmware path)
 *   stallion-speaker-tuning --check FILE  parse FILE only, print the plan
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define TUNING_FILE "/usr/lib/firmware/updates/ti_sp_tuning-stallion.bin"
#define CTL_DEV "/dev/acd-audio_output_tuning"
#define TX_DEV "/dev/acd-audio_bulk_tx"
#define COMPATIBLE "/proc/device-tree/compatible"
#define MACHINE "google,zumapro-stallion"

#define BLOCK_SPEAKER 16
#define ASP_ID_PROT 29
#define CMD_SET_PARAMETER 209
#define CMD_SET_PARAMETER_BULK 210
#define BULK_BUF 16384

#define HDR_OFFSET 72
#define DATA_OFFSET 88
#define CHANNELS 2
#define MAX_CHANNEL_SIZE 4096

#define KEY_LIB_MODE 17
#define KEY_TUNING_LEFT 18
#define KEY_CALIBRATION 20
#define KEY_DRIVER_OP_MODE 25
#define DRV_OP_MODE_PARAM 0x20010f0eu
#define DRV_OP_MODE_SPEAKER 3
#define LIB_MODE_PROTECTION 2

static const double default_re[CHANNELS] = { 5.815, 6.88 };
static const double default_temp = 25.0;

struct __attribute__((packed)) cmd_hdr {
	uint8_t type;
	uint8_t cntr;
	uint16_t len;
	uint16_t id;
	int16_t reply;
};

struct __attribute__((packed)) cmd_set_parameter {
	struct cmd_hdr hdr;
	uint8_t block;
	uint8_t component;
	uint32_t key;
	uint32_t val;
};

struct __attribute__((packed)) cmd_set_parameter_bulk {
	struct cmd_hdr hdr;
	uint8_t block;
	uint8_t component;
	uint32_t tx_offset;
	uint32_t tx_address;
	uint32_t tx_size;
};

static int ctl = -1, tx = -1;
static uint8_t cntr;

static uint32_t get32(const uint8_t *p)
{
	return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static void put32(uint8_t *p, uint32_t v)
{
	p[0] = v;
	p[1] = v >> 8;
	p[2] = v >> 16;
	p[3] = v >> 24;
}

static uint32_t q19(double x)
{
	return (uint32_t)(x * (1 << 19) + 0.5);
}

/* The AoC's answer to the command just written: 0 when it took it. */
static int reply(const char *what, uint16_t id)
{
	uint8_t buf[256];
	struct pollfd pfd = { .fd = ctl, .events = POLLIN };
	struct cmd_hdr hdr;
	ssize_t n;
	int ret;

	ret = poll(&pfd, 1, 2000);
	if (ret <= 0) {
		fprintf(stderr, "%s: no answer from the AoC\n", what);
		return -1;
	}
	n = read(ctl, buf, sizeof(buf));
	if (n < (ssize_t)sizeof(hdr)) {
		fprintf(stderr, "%s: short answer (%zd bytes)\n", what, n);
		return -1;
	}
	memcpy(&hdr, buf, sizeof(hdr));
	if (hdr.id != id || hdr.reply != 0) {
		fprintf(stderr, "%s: the AoC answered id %u, reply %d\n", what,
			hdr.id, hdr.reply);
		return -1;
	}
	printf("%s: taken\n", what);
	return 0;
}

static int send_bulk(uint32_t key, const uint8_t *data, uint32_t size,
		     const char *what)
{
	static uint8_t buf[BULK_BUF];
	struct cmd_set_parameter_bulk cmd = {
		.hdr = { .len = sizeof(cmd), .id = CMD_SET_PARAMETER_BULK },
		.block = BLOCK_SPEAKER,
		.component = ASP_ID_PROT,
	};

	if (size + 8 > sizeof(buf))
		return -1;
	memset(buf, 0, sizeof(buf));
	put32(buf, key);
	put32(buf + 4, size);
	memcpy(buf + 8, data, size);
	if (write(tx, buf, sizeof(buf)) != (ssize_t)sizeof(buf)) {
		fprintf(stderr, "%s: %s: %s\n", what, TX_DEV, strerror(errno));
		return -1;
	}
	cmd.hdr.cntr = cntr++;
	cmd.tx_size = size + 8;
	if (write(ctl, &cmd, sizeof(cmd)) != (ssize_t)sizeof(cmd)) {
		fprintf(stderr, "%s: %s: %s\n", what, CTL_DEV, strerror(errno));
		return -1;
	}
	return reply(what, CMD_SET_PARAMETER_BULK);
}

static int send_scalar(uint32_t key, uint32_t val, const char *what)
{
	struct cmd_set_parameter cmd = {
		.hdr = { .len = sizeof(cmd), .id = CMD_SET_PARAMETER },
		.block = BLOCK_SPEAKER,
		.component = ASP_ID_PROT,
		.key = key,
		.val = val,
	};

	cmd.hdr.cntr = cntr++;
	if (write(ctl, &cmd, sizeof(cmd)) != (ssize_t)sizeof(cmd)) {
		fprintf(stderr, "%s: %s: %s\n", what, CTL_DEV, strerror(errno));
		return -1;
	}
	return reply(what, CMD_SET_PARAMETER);
}

/* The tuning file, checked as stock's HAL checks it; the channel size or -1. */
static long parse(const uint8_t *d, size_t len, const char *path)
{
	uint32_t word, channels, total;

	if (len < DATA_OFFSET) {
		fprintf(stderr, "%s: %zu bytes, too short\n", path, len);
		return -1;
	}
	word = get32(d + HDR_OFFSET + 4);
	channels = word >> 24;
	total = word & 0xffff;
	if (channels != CHANNELS || total % channels ||
	    total / channels == 0 || total / channels > MAX_CHANNEL_SIZE ||
	    DATA_OFFSET + (size_t)total > len) {
		fprintf(stderr,
			"%s: not the layout expected (%u channels, %u bytes, file %zu bytes)\n",
			path, channels, total, len);
		return -1;
	}
	return total / channels;
}

static int is_stallion(void)
{
	char buf[512];
	ssize_t n;
	int fd;

	fd = open(COMPATIBLE, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return 0;
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n <= 0)
		return 0;
	buf[n] = 0;
	return strcmp(buf, MACHINE) == 0;
}

int main(int argc, char **argv)
{
	static uint8_t file[65536];
	const char *path = TUNING_FILE;
	uint8_t cal[CHANNELS * 12], mode[8];
	char what[64];
	int check = 0, fd, ch;
	ssize_t len;
	long size;

	if (argc == 3 && strcmp(argv[1], "--check") == 0) {
		check = 1;
		path = argv[2];
	} else if (argc == 2 && argv[1][0] != '-') {
		path = argv[1];
	} else if (argc != 1) {
		fprintf(stderr, "usage: stallion-speaker-tuning [FILE] | --check FILE\n");
		return 2;
	}

	fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0) {
		fprintf(stderr, "%s: %s\n", path, strerror(errno));
		return 1;
	}
	len = read(fd, file, sizeof(file));
	close(fd);
	if (len < 0) {
		fprintf(stderr, "%s: %s\n", path, strerror(errno));
		return 1;
	}
	size = parse(file, len, path);
	if (size < 0)
		return 1;
	if (check) {
		for (ch = 0; ch < CHANNELS; ch++)
			printf("tuning channel %d: key %d, %ld bytes\n", ch,
			       KEY_TUNING_LEFT + ch, size);
		printf("calibration: key %d, %.3f and %.3f ohm at %.0f C\n",
		       KEY_CALIBRATION, default_re[0], default_re[1],
		       default_temp);
		printf("driver op mode: key %d, %d\n", KEY_DRIVER_OP_MODE,
		       DRV_OP_MODE_SPEAKER);
		printf("library mode: key %d, %d\n", KEY_LIB_MODE,
		       LIB_MODE_PROTECTION);
		return 0;
	}

	if (!is_stallion()) {
		fprintf(stderr, "not a Pixel 10a (%s), nothing sent\n", MACHINE);
		return 1;
	}
	ctl = open(CTL_DEV, O_RDWR | O_NONBLOCK | O_CLOEXEC);
	tx = open(TX_DEV, O_WRONLY | O_NONBLOCK | O_CLOEXEC);
	if (ctl < 0 || tx < 0) {
		fprintf(stderr, "the AoC's tuning devices are not there (%s, %s): is the AoC up?\n",
			CTL_DEV, TX_DEV);
		return 1;
	}
	/* Drop answers left from an earlier caller. */
	{
		uint8_t junk[256];
		struct pollfd pfd = { .fd = ctl, .events = POLLIN };

		while (poll(&pfd, 1, 50) > 0 && read(ctl, junk, sizeof(junk)) > 0)
			;
	}

	for (ch = 0; ch < CHANNELS; ch++) {
		snprintf(what, sizeof(what), "tuning channel %d (key %d)", ch,
			 KEY_TUNING_LEFT + ch);
		if (send_bulk(KEY_TUNING_LEFT + ch, file + DATA_OFFSET + ch * size,
			      size, what))
			return 1;
	}
	for (ch = 0; ch < CHANNELS; ch++) {
		put32(cal + ch * 12, q19(default_re[ch]));
		put32(cal + ch * 12 + 4, q19(default_temp));
		put32(cal + ch * 12 + 8, 1);
	}
	if (send_bulk(KEY_CALIBRATION, cal, sizeof(cal), "calibration (key 20, stock's defaults)"))
		return 1;
	put32(mode, DRV_OP_MODE_PARAM);
	put32(mode + 4, DRV_OP_MODE_SPEAKER);
	if (send_bulk(KEY_DRIVER_OP_MODE, mode, sizeof(mode), "driver op mode (key 25)"))
		return 1;
	if (send_scalar(KEY_LIB_MODE, LIB_MODE_PROTECTION, "library mode (key 17)"))
		return 1;
	return 0;
}
