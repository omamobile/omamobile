// SPDX-License-Identifier: MIT
/*
 * omamobile-fp-bridge-cusco: fingerprint bridge daemon for the Motorola Edge
 * 50 Fusion (cusco, SM6450, JIIOV JV0301 optical UDFPS + QSEE ancapp64 TA).
 *
 * Calls Motorola's vendor anc.hal.so inside the isolated Android chroot and
 * serves the line protocol of libfprint's omamobile_udfps driver and
 * omamobile-fp-ctl:
 *
 *   -> ENROLL | AUTH | LIST | DELETE <id> | CANCEL | RESETLOCKOUT | STATUS
 *   <- READY <x> <y> <radius>
 *      FINGER NEEDED | FINGER DOWN | FINGER UP
 *      ACQUIRED <code> <vendor>
 *      PROGRESS <id> <remaining>
 *      ENROLLED <id> | MATCH <id> | NOMATCH | LIST [<id>...] | DELETED <id>
 *      LOCKOUT <ms> | ERROR <code> | OK
 *
 * Unlike the HALs of the other phones, this library has no session, thread or
 * lockout of its own: every step is one blocking call. So the rules are here:
 *
 *  - MATCH is sent only when the comparison returned 500, the finger was on
 *    the sensor from start to end, the screen stayed on, the client is still
 *    waiting, and the id is one the trusted app lists. Every other end of an
 *    attempt is a rejection.
 *  - An attempt is counted on disk before it runs, and taken back only for a
 *    match or a cancel, so a crash or a restart never gives free attempts.
 *    After MAX_FAILURES the sensor answers LOCKOUT until the password was
 *    used (--password-seen, or RESETLOCKOUT).
 *  - A call that hangs ends the process (HAL_LIMIT_S). The client then loses
 *    the connection, which fprintd reports as a failure.
 *  - The circle is lit for one capture only. Every way out of the process
 *    turns it off; the panel driver's own time limit covers SIGKILL.
 *
 * The password never goes through here (omarchy-lock-password is a separate
 * PAM conversation), so nothing in this file can stop it from working.
 */

#ifdef OMAMOBILE_FP_HOST
/* The computer's own libc, for fingerprint/test/cusco */
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>
#else
#include "../bionic-min.h"

/* --- bionic start-up (no crtbegin needed) --- */

typedef struct {
	void (**preinit_array)(void);
	void (**init_array)(void);
	void (**fini_array)(void);
	size_t preinit_array_count;
	size_t init_array_count;
	size_t fini_array_count;
} structors_array_t;

extern void __libc_init(void *raw_args, void (*onexit)(void),
			int (*slingshot)(int, char **, char **),
			structors_array_t const *const structors)
	__attribute__((noreturn));
int main(int argc, char **argv, char **envp);

static const structors_array_t structors;

__attribute__((used, noreturn)) void omamobile_start_main(void *raw_args)
{
	__libc_init(raw_args, NULL, main, &structors);
}

__asm__(".text\n"
	".global _start\n"
	".type _start, %function\n"
	"_start:\n"
	"	mov x0, sp\n"
	"	b omamobile_start_main\n");
#endif

/* --- anc.hal.so: plain C, 0 is success unless noted --- */

static struct {
	int (*open)(void);
	int (*init_sensor)(void);
	int (*chip_id)(unsigned int *id);
	int (*algorithm_init)(void);
	int (*load_calibration)(void);
	int (*set_group)(unsigned int gid, const char *path);
	int (*load_templates)(void);
	int (*list)(unsigned int *ids, unsigned int max, unsigned int *count);
	int (*remove)(unsigned int id, unsigned char *flag);
	int (*power_mode)(int mode);
	int (*abnormal_expo)(void);
	int (*verify_start)(int first, int unused);
	int (*verify_capture)(int mode, unsigned char *info, unsigned int len);
	int (*verify_extract)(int retry, int abnormal, int finger_state, int *ratio);
	int (*verify_compare)(int *id, unsigned int *need_study, int *status);
	int (*verify_end)(void);
	int (*enroll_start)(void);
	int (*enroll_capture)(void);
	int (*enroll_extract)(void);
	int (*enroll_add)(int *remaining, int *id);
	int (*enroll_end)(int *id, int save, unsigned char *flag);
} hal;

#define CHIP_JV0301		0x5446
#define MODE_IDLE		2
#define MODE_ENROLL		8
#define MODE_VERIFY		10
#define MAX_FINGERS		5
#define CAPTURE_INFO_LEN	91

/* The library's results, the ones that need telling apart */
enum {
	R_MOVED = 105,
	R_LOW_LIGHT = 107,
	R_LOW_ENV_LIGHT = 108,
	R_HIGH_ENV_LIGHT = 109,
	R_FINGER_UP = 113,
	R_EXTRACT_OK = 300,
	R_PARTIAL = 303,
	R_ENROLL_DONE = 400,
	R_ENROLL_MORE = 401,
	R_ENROLL_SAME_AREA = 403,
	R_MATCH = 500,
	R_NO_MATCH = 501,
	R_NO_MATCH_STOP = 502,
};

/* jiiov-fp */
#define JIIOV_RESET		0x6100
#define JIIOV_REQUEST		0x6101
#define JIIOV_POWER_ON		0x610b

/* android.hardware.biometrics.fingerprint Error and AcquiredInfo */
enum {
	ERR_HW_UNAVAILABLE = 1,
	ERR_UNABLE_TO_PROCESS = 2,
	ERR_TIMEOUT = 3,
	ERR_CANCELED = 5,
	ERR_UNABLE_TO_REMOVE = 6,
};
enum {
	ACQ_GOOD = 1,
	ACQ_PARTIAL = 2,
	ACQ_INSUFFICIENT = 3,
	ACQ_TOO_FAST = 6,
	ACQ_TOO_DARK = 9,
	ACQ_TOO_BRIGHT = 10,
	ACQ_IMMOBILE = 11,
	ACQ_LIFT_TOO_SOON = 13,
};

/* --- configuration (cusco's panel and sensor) --- */

#define MAX_FAILURES		5
#define MAX_BAD_ENROLL		10	/* in a row, as the vendor's service */
#define ENROLL_LIMIT_MS		180000
#define STILL_MS		300
#define LIGHT_SETTLE_MS		100
#define LIGHT_MS		"2000"
#define INHIBIT_FRESH_S		15

static const char *socket_path = "/dev/socket/omamobile-fp/bridge.sock";
static const char *hal_path = "anc.hal.so";
static const char *sensor_path = "/dev/jiiov_fp";
static const char *store_path = "/data/vendor_de/0/fpdata";
static const char *attempts_path = "/data/omamobile-attempts";
static const char *touch_path = "/dev/input/touchscreen";
static const char *light_path = "/dev/cusco-lhbm";
static const char *dpms_path;
static const char *password_dir;
static const char *ui_state_path;
static const char *inhibit_dir;
static int hal_limit_s = 10;

static const int32_t sensor_x = 540, sensor_y = 2154, sensor_r = 91;
static const int32_t panel_w = 1080, panel_h = 2400;

static void say(const char *fmt, ...)
{
	char line[512];
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(line, sizeof(line) - 1, fmt, ap);
	va_end(ap);
	if (n < 0)
		return;
	if (n > (int)sizeof(line) - 2)
		n = sizeof(line) - 2;
	line[n++] = '\n';
	(void)!write(STDERR_FILENO, line, (size_t)n);
}

static int64_t now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static bool read_text(const char *path, char *buf, size_t size)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return false;
	n = read(fd, buf, size - 1);
	close(fd);
	if (n < 0)
		return false;
	buf[n] = '\0';
	return true;
}

/* The sensor's and the touchscreen's ioctls; the tests have neither */
static int device_ioctl(int fd, unsigned int cmd, struct input_absinfo *abs)
{
#ifdef OMAMOBILE_FP_HOST
	(void)fd;
	if (abs)
		abs->maximum = cmd == EVIOCGABS(ABS_MT_POSITION_X) ? 17279 : 38399;
	return 0;
#else
	return ioctl(fd, (int)cmd, abs);
#endif
}

/* --- the circle --- */

/*
 * Two kinds of switch: a device that stays lit while it is held open (closing
 * it, however the process ends, turns it off), or a sysfs attribute that
 * takes 1 and 0. light_off() runs in signal handlers: system calls only.
 */
static volatile int light_fd = -1;
static volatile int light_lit;
static volatile int stop_flag;

static bool light_off(void)
{
	int fd = light_fd;
	bool ok = true;

	if (!light_lit)
		return true;
	light_lit = 0;
	light_fd = -1;
	if (fd >= 0)
		return close(fd) == 0;
	fd = open(light_path, O_WRONLY | O_CLOEXEC);
	if (fd < 0)
		return false;
	ok = write(fd, "0\n", 2) == 2;
	close(fd);
	return ok;
}

static bool light_on(void)
{
	int fd = open(light_path, O_WRONLY | O_CLOEXEC | O_NONBLOCK);
	struct stat st;
	bool ok;

	if (fd < 0 || fstat(fd, &st)) {
		if (fd >= 0)
			close(fd);
		return false;
	}
	/* lit before the write: a signal in between must turn it off */
	if (S_ISREG(st.st_mode)) {
		light_lit = 1;
		ok = write(fd, "1\n", 2) == 2;
		close(fd);
	} else {
		light_fd = fd;
		light_lit = 1;
		ok = write(fd, LIGHT_MS, sizeof(LIGHT_MS) - 1) == (ssize_t)sizeof(LIGHT_MS) - 1;
	}
	/* a stop signal just before the write would have left it lit */
	if (stop_flag)
		light_lit = 1;
	if (!ok || stop_flag) {
		light_off();
		return false;
	}
	return true;
}

static bool screen_on(void)
{
	char state[16];

	if (!dpms_path)
		return true;
	return read_text(dpms_path, state, sizeof(state)) && !strncmp(state, "On", 2);
}

/* --- ways out --- */

static void on_stop(int sig)
{
	(void)sig;
	light_off();
	stop_flag = 1;
}

static void on_fatal(int sig)
{
	static const char hung[] = "a call into the trusted app hung: stopping\n";
	static const char crashed[] = "the vendor library crashed: stopping\n";

	light_off();
	if (sig == SIGALRM)
		(void)!write(STDERR_FILENO, hung, sizeof(hung) - 1);
	else
		(void)!write(STDERR_FILENO, crashed, sizeof(crashed) - 1);
	_exit(4);
}

/* --- UI state --- */

enum op_kind { OP_IDLE, OP_ENROLL, OP_AUTH };

static enum op_kind cur_op = OP_IDLE;
static bool finger_down;
static bool touch_contact;
static int32_t ui_seq;
static int32_t ui_acquired;
static int32_t ui_remaining = -1;
static int32_t ui_error;
static const char *ui_last = "none";

static void write_ui_state(void)
{
	static const char *const names[] = { "idle", "enroll", "auth" };
	char tmp[PATH_MAX], buf[512];
	int fd, n;
	bool ok;

	if (!ui_state_path)
		return;
	n = snprintf(buf, sizeof(buf),
		     "{\"op\":\"%s\",\"finger\":%s,\"x\":%d,\"y\":%d,\"r\":%d,"
		     "\"w\":%d,\"h\":%d,\"seq\":%d,\"acquired\":%d,\"remaining\":%d,"
		     "\"error\":%d,\"last\":\"%s\",\"contact\":%s}\n",
		     names[cur_op], finger_down ? "true" : "false",
		     sensor_x, sensor_y, sensor_r, panel_w, panel_h,
		     ui_seq, ui_acquired, ui_remaining, ui_error,
		     ui_last, touch_contact ? "true" : "false");
	if (snprintf(tmp, sizeof(tmp), "%s.new", ui_state_path) >= (int)sizeof(tmp))
		return;
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return;
	ok = write(fd, buf, (size_t)n) == (ssize_t)n;
	close(fd);
	if (ok) {
		chmod(tmp, 0644);
		rename(tmp, ui_state_path);
	} else {
		unlink(tmp);
	}
}

/* --- the client --- */

static int client_fd = -1;
static char client_buf[512];
static size_t client_len;

static void reply(const char *fmt, ...)
{
	char line[256];
	va_list ap;
	int n;

	if (client_fd < 0)
		return;
	va_start(ap, fmt);
	n = vsnprintf(line, sizeof(line) - 1, fmt, ap);
	va_end(ap);
	if (n < 0 || n > (int)sizeof(line) - 2)
		return;
	line[n++] = '\n';
	if (write(client_fd, line, (size_t)n) != (ssize_t)n) {
		close(client_fd);
		client_fd = -1;
	}
}

static void acquired(int code, int vendor)
{
	ui_acquired = code;
	ui_seq++;
	write_ui_state();
	reply("ACQUIRED %d %d", code, vendor);
}

/* --- failed attempts --- */

static int failures;

static bool save_failures(int n)
{
	char tmp[PATH_MAX], text[16];
	int fd, len = snprintf(text, sizeof(text), "%d\n", n);
	bool ok;

	if (snprintf(tmp, sizeof(tmp), "%s.new", attempts_path) >= (int)sizeof(tmp))
		return false;
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
	if (fd < 0)
		return false;
	ok = write(fd, text, (size_t)len) == (ssize_t)len && fsync(fd) == 0;
	close(fd);
	if (!ok || rename(tmp, attempts_path)) {
		unlink(tmp);
		return false;
	}
	failures = n;
	return true;
}

static void load_failures(void)
{
	char text[16], *end;
	long n;

	if (access(attempts_path, F_OK) && errno == ENOENT)
		return;
	failures = MAX_FAILURES;	/* anything unreadable asks for the password */
	if (!read_text(attempts_path, text, sizeof(text)))
		return;
	n = strtol(text, &end, 10);
	if (end != text && *end == '\n' && n >= 0 && n < MAX_FAILURES)
		failures = (int)n;
}

/*
 * Whether the password was used since the lockout. pam_faillock empties the
 * user's tally file (/run/faillock/<user>) on every right password and adds a
 * record on every wrong one, so a file that changed and is empty is a right
 * password. Only a file that was there when the lockout began can say so: one
 * that is new or was replaced is only remembered, because an empty file that
 * someone just created (the runner does, at boot) is no password. Without the
 * file, only RESETLOCKOUT ends a lockout.
 */
static struct {
	char name[64];
	uint64_t inode;
	struct timespec changed;
} tally[8];
static int tallies;

static bool password_used(bool remember)
{
	char path[PATH_MAX];
	struct dirent *entry;
	struct stat st;
	bool used = false;
	DIR *dir;
	int i;

	if (remember)
		tallies = 0;
	if (!password_dir)
		return false;
	dir = opendir(password_dir);
	if (!dir)
		return false;
	while ((entry = readdir(dir))) {
		if (entry->d_name[0] == '.' || strlen(entry->d_name) >= sizeof(tally[0].name) ||
		    snprintf(path, sizeof(path), "%s/%s", password_dir,
			     entry->d_name) >= (int)sizeof(path) ||
		    stat(path, &st) || !S_ISREG(st.st_mode))
			continue;
		for (i = 0; i < tallies && strcmp(tally[i].name, entry->d_name); i++)
			;
		if (i == (int)(sizeof(tally) / sizeof(tally[0])))
			continue;
		if (i == tallies || tally[i].inode != st.st_ino) {
			strcpy(tally[i].name, entry->d_name);
			tally[i].inode = st.st_ino;
			tally[i].changed = st.st_mtim;
			if (i == tallies)
				tallies++;
			continue;
		}
		if (st.st_size == 0 &&
		    (tally[i].changed.tv_sec != st.st_mtim.tv_sec ||
		     tally[i].changed.tv_nsec != st.st_mtim.tv_nsec))
			used = true;
	}
	closedir(dir);
	return used;
}

static bool locked_out(void)
{
	if (failures < MAX_FAILURES)
		return false;
	if (!password_used(false) || !save_failures(0))
		return true;
	say("the password was used: fingerprint attempts start again");
	return false;
}

/* --- the end of an operation --- */

static bool verify_open, enroll_open;
static int bad_enroll;
static int64_t enroll_since;
static bool broken;		/* the circle or the trusted app cannot be trusted */

/* Closes whatever the trusted app has open. Safe to call at any time. */
static void hal_rest(void)
{
	if (!light_off()) {
		say("the circle did not take its off command");
		broken = true;
	}
	if (verify_open) {
		verify_open = false;
		if (hal.verify_end())
			broken = true;
	}
	if (enroll_open) {
		unsigned char flag = 0;
		int id = 0;

		enroll_open = false;
		if (hal.enroll_end(&id, 0, &flag))
			broken = true;
	}
	if (hal.power_mode(MODE_IDLE))
		broken = true;
}

static void finger_state(bool down)
{
	if (finger_down == down)
		return;
	finger_down = down;
	write_ui_state();
	reply(down ? "FINGER DOWN" : "FINGER UP");
}

static void end_op(const char *last)
{
	alarm((unsigned int)hal_limit_s);
	hal_rest();
	alarm(0);
	finger_state(false);
	cur_op = OP_IDLE;
	ui_last = last;
	ui_seq++;
	write_ui_state();
}

static void fail_op(int code)
{
	ui_error = code;
	end_op("error");
	reply("ERROR %d", code);
}

static void drop_client(void)
{
	if (client_fd >= 0)
		close(client_fd);
	client_fd = -1;
	client_len = 0;
	if (cur_op != OP_IDLE)
		end_op("none");
}

/* Reads what the client sent without acting on it; it may have gone. */
static void client_read(void)
{
	ssize_t n;

	while (client_fd >= 0) {
		if (client_len == sizeof(client_buf) - 1) {
			say("the client sent an overlong line");
			drop_client();
			return;
		}
		n = read(client_fd, client_buf + client_len,
			 sizeof(client_buf) - 1 - client_len);
		if (n < 0 && errno == EINTR)
			continue;
		if (n < 0 && errno == EAGAIN)
			return;
		if (n <= 0) {
			drop_client();
			return;
		}
		client_len += (size_t)n;
		client_buf[client_len] = '\0';
	}
}

/* The client no longer waits for the answer: it left, or its CANCEL is in */
static bool unwanted(void)
{
	client_read();
	return client_fd < 0 || stop_flag ||
	       (client_len && strstr(client_buf, "CANCEL\n"));
}

/* --- the touchscreen --- */

#define MAX_SLOTS 10
static int touch_fd = -1;
static int32_t touch_max_x, touch_max_y;
static struct {
	int32_t id, x, y;
} slots[MAX_SLOTS];
static int cur_slot;
static int64_t contact_since;
static bool needs_lift;		/* one capture per touch */

static bool touch_open(void)
{
	struct input_absinfo ax, ay;
	int i;

	memset(&ax, 0, sizeof(ax));
	memset(&ay, 0, sizeof(ay));
	for (i = 0; i < MAX_SLOTS; i++)
		slots[i].id = -1;
	touch_fd = open(touch_path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	/* This touchscreen counts 16 to a pixel: without its range, no guess */
	if (touch_fd < 0 ||
	    device_ioctl(touch_fd, EVIOCGABS(ABS_MT_POSITION_X), &ax) ||
	    device_ioctl(touch_fd, EVIOCGABS(ABS_MT_POSITION_Y), &ay) ||
	    ax.maximum <= 0 || ay.maximum <= 0)
		return false;
	touch_max_x = ax.maximum;
	touch_max_y = ay.maximum;
	return true;
}

static void touch_eval(void)
{
	bool inside = false;
	int i;

	for (i = 0; i < MAX_SLOTS && !inside; i++) {
		int64_t dx, dy;

		if (slots[i].id < 0)
			continue;
		dx = (int64_t)slots[i].x * panel_w / (touch_max_x + 1) - sensor_x;
		dy = (int64_t)slots[i].y * panel_h / (touch_max_y + 1) - sensor_y;
		inside = dx * dx + dy * dy <= (int64_t)sensor_r * sensor_r;
	}
	if (inside == touch_contact)
		return;
	touch_contact = inside;
	contact_since = now_ms();
	if (!inside)
		needs_lift = false;
	write_ui_state();
}

/* True while the touchscreen works */
static bool touch_drain(void)
{
	struct input_event ev[32];
	ssize_t n, i;

	while ((n = read(touch_fd, ev, sizeof(ev))) > 0) {
		for (i = 0; i < n / (ssize_t)sizeof(ev[0]); i++) {
			if (ev[i].type == EV_SYN && ev[i].code == SYN_DROPPED) {
				/* events were lost: nothing counts as a touch */
				for (int s = 0; s < MAX_SLOTS; s++)
					slots[s].id = -1;
				touch_eval();
				continue;
			}
			if (ev[i].type == EV_SYN && ev[i].code == SYN_REPORT) {
				touch_eval();
				continue;
			}
			if (ev[i].type != EV_ABS)
				continue;
			if (ev[i].code == ABS_MT_SLOT)
				cur_slot = ev[i].value;
			if (cur_slot < 0 || cur_slot >= MAX_SLOTS)
				continue;
			if (ev[i].code == ABS_MT_TRACKING_ID)
				slots[cur_slot].id = ev[i].value;
			else if (ev[i].code == ABS_MT_POSITION_X)
				slots[cur_slot].x = ev[i].value;
			else if (ev[i].code == ABS_MT_POSITION_Y)
				slots[cur_slot].y = ev[i].value;
		}
	}
	return n < 0 && (errno == EAGAIN || errno == EINTR);
}

/* The on-screen keyboard is over the sensor: its keys are not a finger */
static bool inhibited(void)
{
	char path[PATH_MAX];
	struct dirent *entry;
	struct stat st;
	bool found = false;
	time_t now;
	DIR *dir;

	if (!inhibit_dir)
		return false;
	dir = opendir(inhibit_dir);
	if (!dir)
		return false;
	now = time(NULL);
	while (!found && (entry = readdir(dir))) {
		if (entry->d_name[0] == '.' ||
		    snprintf(path, sizeof(path), "%s/%s", inhibit_dir,
			     entry->d_name) >= (int)sizeof(path) ||
		    stat(path, &st) || !S_ISREG(st.st_mode))
			continue;
		found = st.st_mtim.tv_sec <= now + INHIBIT_FRESH_S &&
			now - st.st_mtim.tv_sec <= INHIBIT_FRESH_S;
	}
	closedir(dir);
	return found;
}

/* --- one touch --- */

/* The ids the trusted app holds; -1 when it cannot say */
static int enrolled_ids(unsigned int *ids)
{
	unsigned int count = 0;

	memset(ids, 0, MAX_FINGERS * sizeof(*ids));
	if (hal.list(ids, MAX_FINGERS, &count) || count > MAX_FINGERS)
		return -1;
	return (int)count;
}

static bool is_enrolled(int id)
{
	unsigned int ids[MAX_FINGERS];
	int i, count = enrolled_ids(ids);

	for (i = 0; id && i < count; i++)
		if (ids[i] == (unsigned int)id)
			return true;
	return false;
}

/* A capture's code for the client: what the user should do differently */
static int acquired_code(int result)
{
	switch (result) {
	case R_MOVED:
		return ACQ_TOO_FAST;
	case R_FINGER_UP:
		return ACQ_LIFT_TOO_SOON;
	case R_LOW_LIGHT:
	case R_LOW_ENV_LIGHT:
		return ACQ_TOO_DARK;
	case R_HIGH_ENV_LIGHT:
		return ACQ_TOO_BRIGHT;
	case R_PARTIAL:
		return ACQ_PARTIAL;
	case R_ENROLL_SAME_AREA:
		return ACQ_IMMOBILE;
	default:
		return ACQ_INSUFFICIENT;
	}
}

/* One lit capture: 0, the library's code, or -1. The circle is off after. */
static int capture(bool enroll)
{
	unsigned char info[CAPTURE_INFO_LEN];
	int64_t since = contact_since;
	int r = -1;

	if (!light_on()) {
		say("the circle did not light");
		return -1;
	}
	if (hal.power_mode(enroll ? MODE_ENROLL : MODE_VERIFY) == 0) {
		usleep(LIGHT_SETTLE_MS * 1000);
		r = enroll ? hal.enroll_capture() :
			     hal.verify_capture(1, info, sizeof(info));
		memset(info, 0, sizeof(info));
	}
	if (!light_off()) {
		say("the circle did not take its off command");
		broken = true;
		return -1;
	}
	/* The same touch has to be there at the end too, with the screen on */
	if (!touch_drain() || (r == 0 && (!touch_contact || contact_since != since)))
		return R_FINGER_UP;
	return screen_on() ? r : -1;
}

static void auth_touch(void)
{
	int before = failures, id = 0, status = 0, ratio = 0;
	/* one per step: no code of one step may pass for another's */
	int started, captured = -1, extracted = -1, compared = -1;
	unsigned int need_study = 0;
	bool matched;

	if (!save_failures(before + 1)) {
		say("cannot count the attempt (errno=%d)", errno);
		fail_op(ERR_HW_UNAVAILABLE);
		return;
	}
	if (failures >= MAX_FAILURES)
		password_used(true);
	alarm((unsigned int)hal_limit_s);
	verify_open = true;	/* even a failed start leaves it open */
	started = hal.verify_start(1, 0);
	if (started == 0)
		captured = capture(false);
	if (captured == 0)
		extracted = hal.verify_extract(0, hal.abnormal_expo() & 0xff, 0, &ratio);
	if (extracted == R_EXTRACT_OK)
		compared = hal.verify_compare(&id, &need_study, &status);
	matched = extracted == R_EXTRACT_OK && compared == R_MATCH && is_enrolled(id);
	hal_rest();
	alarm(0);
	touch_drain();
	matched = matched && !broken && screen_on();

	if (unwanted()) {
		/* CANCEL is answered by its own command; a mismatch still counts */
		if (extracted != R_EXTRACT_OK || compared == R_MATCH)
			save_failures(before);
		return;
	}
	if (matched && save_failures(0)) {
		finger_state(false);
		reply("MATCH %d", id);
		end_op("match");
		return;
	}
	say("rejected: start %d, capture %d, extraction %d, comparison %d, attempt %d of %d",
	    started, captured, extracted, compared, failures, MAX_FAILURES);
	if (extracted == R_EXTRACT_OK)
		acquired(ACQ_GOOD, 0);
	else if (captured == 0)
		acquired(acquired_code(extracted), extracted > 0 ? extracted : 0);
	else
		acquired(acquired_code(captured), captured > 0 ? captured : 0);
	finger_state(false);
	if (broken) {
		fail_op(ERR_HW_UNAVAILABLE);
		return;
	}
	end_op("nomatch");
	reply("NOMATCH");
}

static void enroll_finish(void)
{
	unsigned char flag = 0;
	int id = 0, r;

	enroll_open = false;
	r = hal.enroll_end(&id, 1, &flag);
	alarm(0);
	if (r || !is_enrolled(id)) {
		say("the finger was not saved: %d", r);
		fail_op(ERR_UNABLE_TO_PROCESS);
		return;
	}
	end_op("enrolled");
	reply("ENROLLED %d", id);
}

static void enroll_touch(void)
{
	int captured, extracted = -1, added = -1, r, id = 0, remaining = -1;

	alarm((unsigned int)hal_limit_s);
	captured = capture(true);
	if (captured == 0)
		extracted = hal.enroll_extract();
	if (extracted == R_EXTRACT_OK)
		added = hal.enroll_add(&remaining, &id);
	if (unwanted()) {
		alarm(0);
		return;
	}
	if (added == R_ENROLL_MORE || added == R_ENROLL_DONE) {
		bad_enroll = 0;
		ui_remaining = added == R_ENROLL_DONE ? 0 : remaining;
		acquired(ACQ_GOOD, 0);
		reply("PROGRESS 0 %d", ui_remaining);
		if (added == R_ENROLL_DONE)
			enroll_finish();
		alarm(0);
		return;
	}
	alarm(0);
	r = captured ? captured : extracted != R_EXTRACT_OK ? extracted : added;
	say("enrollment touch not used: capture %d, extraction %d, result %d",
	    captured, extracted, added);
	if (r <= 0 || broken || ++bad_enroll >= MAX_BAD_ENROLL) {
		fail_op(ERR_UNABLE_TO_PROCESS);
		return;
	}
	acquired(acquired_code(r), r);
}

/* A still finger on the sensor, once per touch */
static void touch_step(void)
{
	if (cur_op == OP_IDLE)
		return;
	if (cur_op == OP_ENROLL && now_ms() - enroll_since > ENROLL_LIMIT_MS) {
		fail_op(ERR_TIMEOUT);
		return;
	}
	if (!touch_contact) {
		finger_state(false);
		return;
	}
	if (needs_lift || now_ms() - contact_since < STILL_MS)
		return;
	needs_lift = true;
	if (!screen_on() || inhibited())
		return;
	finger_state(true);
	if (cur_op == OP_AUTH)
		auth_touch();
	else
		enroll_touch();
}

/* --- commands --- */

static void start_op(enum op_kind op)
{
	cur_op = op;
	ui_acquired = 0;
	ui_remaining = -1;
	ui_error = 0;
	ui_last = "none";
	ui_seq++;
	write_ui_state();
	reply("FINGER NEEDED");
}

static bool parse_id(const char *text, int *id)
{
	char *end;
	long v = strtol(text, &end, 10);

	if (end == text || *end || v != (int)v || !v)
		return false;
	*id = (int)v;
	return true;
}

static void list_fingers(void)
{
	unsigned int ids[MAX_FINGERS];
	char out[128] = "LIST";
	int i, n = 4, count = enrolled_ids(ids);

	if (count < 0) {
		reply("ERROR %d", ERR_HW_UNAVAILABLE);
		return;
	}
	for (i = 0; i < count; i++)
		n += snprintf(out + n, sizeof(out) - (size_t)n, " %d", (int)ids[i]);
	reply("%s", out);
}

static void handle_command(const char *line)
{
	int id;

	if (!strcmp(line, "CANCEL")) {
		if (cur_op == OP_IDLE)
			reply("ERROR %d", ERR_CANCELED);
		else
			fail_op(ERR_CANCELED);
		return;
	}
	if (!strcmp(line, "STATUS")) {
		reply("OK");
		return;
	}
	if (cur_op != OP_IDLE) {
		reply("ERROR %d", ERR_UNABLE_TO_PROCESS);
		return;
	}
	alarm((unsigned int)hal_limit_s);
	if (!strcmp(line, "RESETLOCKOUT")) {
		if (save_failures(0))
			reply("OK");
		else
			reply("ERROR %d", ERR_UNABLE_TO_PROCESS);
	} else if (!strcmp(line, "LIST")) {
		list_fingers();
	} else if (!strncmp(line, "DELETE ", 7)) {
		unsigned char flag = 0;

		if (parse_id(line + 7, &id) && is_enrolled(id) &&
		    !hal.remove((unsigned int)id, &flag) && !is_enrolled(id))
			reply("DELETED %d", id);
		else
			reply("ERROR %d", ERR_UNABLE_TO_REMOVE);
	} else if (broken) {
		reply("ERROR %d", ERR_HW_UNAVAILABLE);
	} else if (!strcmp(line, "AUTH")) {
		if (locked_out()) {
			ui_last = "lockout";
			ui_seq++;
			write_ui_state();
			reply("LOCKOUT -1");
		} else {
			start_op(OP_AUTH);
		}
	} else if (!strcmp(line, "ENROLL")) {
		bad_enroll = 0;
		enroll_since = now_ms();
		enroll_open = true;
		if (hal.enroll_start()) {
			fail_op(ERR_HW_UNAVAILABLE);
		} else {
			start_op(OP_ENROLL);
		}
	} else {
		reply("ERROR %d", ERR_UNABLE_TO_PROCESS);
	}
	alarm(0);
}

/* Acts on the whole lines that came in; a partial one waits for its end */
static void client_lines(void)
{
	char line[sizeof(client_buf)], *nl;
	size_t used;

	while (client_len && (nl = strchr(client_buf, '\n'))) {
		used = (size_t)(nl - client_buf) + 1;
		memcpy(line, client_buf, used);
		line[used - 1] = '\0';
		client_len -= used;
		memmove(client_buf, nl + 1, client_len + 1);
		handle_command(line);
	}
}

/* --- start --- */

static bool load_hal(void)
{
	void *dl = dlopen(hal_path, RTLD_NOW);

	if (!dl) {
		say("dlopen(%s) failed: %s", hal_path, dlerror());
		return false;
	}
#define SYM(field, name) do { \
	hal.field = dlsym(dl, name); \
	if (!hal.field) { \
		say("%s lacks %s", hal_path, name); \
		return false; \
	} \
} while (0)
	SYM(open, "AncCaOpen");
	SYM(init_sensor, "InitSensor");
	SYM(chip_id, "SensorGetChipId");
	SYM(algorithm_init, "AlgorithmInit");
	SYM(load_calibration, "ExtensionLoadCalibration");
	SYM(set_group, "TemplateSetActiveGroup");
	SYM(load_templates, "TemplateLoadDatabase");
	SYM(list, "GetAllFingerprintsId");
	SYM(remove, "DeleteFingerprint");
	SYM(power_mode, "SensorSetPowerMode");
	SYM(abnormal_expo, "SensorIsAbnormalExpo");
	SYM(verify_start, "AlgoInitVerify");
	SYM(verify_capture, "SensorCaptureImageWithMode");
	SYM(verify_extract, "AlgoVerifyExtractFeature");
	SYM(verify_compare, "AlgoCompareFeature");
	SYM(verify_end, "AlgoDeinitVerify");
	SYM(enroll_start, "AlgoInitEnroll");
	SYM(enroll_capture, "SensorCaptureImage");
	SYM(enroll_extract, "AlgoEnrollExtractFeature");
	SYM(enroll_add, "AlgoEnrollFeature");
	SYM(enroll_end, "AlgoDeinitEnroll");
#undef SYM
	return true;
}

static bool start_sensor(void)
{
	unsigned int chip = 0;
	/* held open for the life of the process: it keeps the sensor powered */
	int fd = open(sensor_path, O_RDWR | O_CLOEXEC);

	if (fd < 0 || device_ioctl(fd, JIIOV_REQUEST, NULL) ||
	    device_ioctl(fd, JIIOV_POWER_ON, NULL)) {
		say("cannot power the sensor (errno=%d)", errno);
		return false;
	}
	usleep(20000);
	if (device_ioctl(fd, JIIOV_RESET, NULL)) {
		say("cannot reset the sensor (errno=%d)", errno);
		return false;
	}
	usleep(200000);
#define STEP(call) do { \
	int r_ = call; \
	if (r_) { \
		say(#call " = %d", r_); \
		return false; \
	} \
} while (0)
	STEP(hal.open());
	STEP(hal.init_sensor());
	STEP(hal.chip_id(&chip));
	if (chip != CHIP_JV0301) {
		say("chip 0x%x is not the JV0301", chip);
		return false;
	}
	STEP(hal.algorithm_init());
	STEP(hal.load_calibration());
	STEP(hal.set_group(0, store_path));
	STEP(hal.load_templates());
	STEP(hal.power_mode(MODE_IDLE));
#undef STEP
	return true;
}

static int listen_on(const char *path)
{
	struct sockaddr_un addr;
	int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);

	memset(&addr, 0, sizeof(addr));
	addr.sun_family = AF_UNIX;
	if (fd < 0 || strlen(path) >= sizeof(addr.sun_path))
		return -1;
	strcpy(addr.sun_path, path);
	unlink(path);
	umask(0177);
	if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) || listen(fd, 4))
		return -1;
	return fd;
}

int main(int argc, char **argv, char **envp)
{
	static const struct {
		const char *name;
		const char **value;
	} options[] = {
		{ "--socket", &socket_path }, { "--hal", &hal_path },
		{ "--sensor", &sensor_path }, { "--store", &store_path },
		{ "--attempts", &attempts_path }, { "--touch", &touch_path },
		{ "--lhbm", &light_path }, { "--dpms", &dpms_path },
		{ "--password-seen", &password_dir },
		{ "--ui-state", &ui_state_path }, { "--inhibit", &inhibit_dir },
	};
	static const int fatal[] = { SIGALRM, SIGSEGV, SIGBUS, SIGABRT, SIGILL, SIGFPE };
	size_t o;
	int srv_fd, i;

	(void)envp;
	for (i = 1; i + 1 < argc; i += 2) {
		if (!strcmp(argv[i], "--hal-limit")) {
			hal_limit_s = atoi(argv[i + 1]);
			continue;
		}
		for (o = 0; o < sizeof(options) / sizeof(options[0]); o++)
			if (!strcmp(argv[i], options[o].name))
				break;
		if (o == sizeof(options) / sizeof(options[0]))
			break;
		*options[o].value = argv[i + 1];
	}
	if (i < argc || hal_limit_s <= 0) {
		say("unknown or incomplete option: %s", i < argc ? argv[i] : "--hal-limit");
		return 2;
	}

	signal(SIGPIPE, SIG_IGN);
	signal(SIGTERM, on_stop);
	signal(SIGINT, on_stop);
	signal(SIGHUP, on_stop);
	for (o = 0; o < sizeof(fatal) / sizeof(fatal[0]); o++)
		signal(fatal[o], on_fatal);

	load_failures();
	password_used(true);
	if (!touch_open()) {
		say("cannot use the touchscreen %s (errno=%d)", touch_path, errno);
		return 1;
	}
	if (!load_hal())
		return 1;
	alarm(30);
	if (!start_sensor())
		return 1;
	alarm(0);
	srv_fd = listen_on(socket_path);
	if (srv_fd < 0) {
		say("cannot listen on %s (errno=%d)", socket_path, errno);
		return 1;
	}
	write_ui_state();
	say("cusco bridge: ready, %d failed attempts so far", failures);

	while (!stop_flag) {
		struct pollfd fds[3] = {
			{ srv_fd, POLLIN, 0 },
			{ touch_fd, POLLIN, 0 },
			{ client_fd, POLLIN, 0 },	/* -1 is skipped */
		};

		if (poll(fds, 3, cur_op == OP_IDLE ? 2000 : 50) < 0 && errno != EINTR)
			break;
		if (stop_flag)
			break;
		if (!touch_drain()) {
			say("lost the touchscreen");
			break;
		}
		if (fds[0].revents & POLLIN) {
			int fd = accept4(srv_fd, NULL, NULL, SOCK_NONBLOCK | SOCK_CLOEXEC);

			if (fd >= 0) {
				drop_client();	/* a new client replaces the old one */
				client_fd = fd;
				reply("READY %d %d %d", sensor_x, sensor_y, sensor_r);
			}
		}
		client_read();
		client_lines();
		touch_step();
		client_lines();
		if (client_fd < 0 && cur_op != OP_IDLE)
			drop_client();
	}

	drop_client();
	unlink(socket_path);
	if (ui_state_path)
		unlink(ui_state_path);
	return stop_flag ? 0 : 1;
}
