// SPDX-License-Identifier: MIT
/*
 * omamobile-fp-bridge-r8q: fingerprint bridge daemon for the Samsung Galaxy
 * S20 FE (r8q, SM8250, Goodix GW9558 optical UDFPS + QSEE securefp TA).
 *
 * Calls Samsung's vendor libbauthserver.so (ss_fingerprint_* C API) directly
 * inside the isolated Android bionic chroot and serves the exact line protocol
 * expected by libfprint's omamobile_udfps driver and omamobile-fp-ctl:
 *
 *   -> ENROLL | AUTH | LIST | DELETE <id> | CANCEL | RESETLOCKOUT | STATUS
 *   <- READY <x> <y> <radius>
 *      FINGER NEEDED | FINGER DOWN | FINGER UP
 *      ACQUIRED <code> <vendor>
 *      PROGRESS <id> <remaining>
 *      ENROLLED <id> | MATCH <id> | NOMATCH | LIST [<id>...] | DELETED <id>
 *      LOCKOUT <ms> | ERROR <code> | OK
 *
 * Also publishes /dev/socket/omamobile-fp-ui/state.json for omamobile-shell's
 * fingerprint target overlay (with the Pixel bridge's lockout_until and
 * last_lockout_uptime, see omamobile-fp-bridge.c; last_lockout_uptime is also
 * kept in last-lockout beside the state file, so omamobile-omarchy's
 * strong-auth-check works here too) and drives S6E3FC3 optical HBM via
 * /sys/class/backlight/ae94000.dsi.0/local_hbm_mode on finger down/up.
 */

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

/* --- AOSP <hardware/fingerprint.h> + Samsung libbauthserver.so ABI --- */

typedef struct __attribute__((__packed__)) {
	uint8_t version;
	uint64_t challenge;
	uint64_t user_id;
	uint64_t authenticator_id;
	uint32_t authenticator_type;
	uint64_t timestamp;
	uint8_t hmac[32];
} hw_auth_token_t;

typedef struct {
	uint32_t gid;
	uint32_t fid;
} fingerprint_finger_id_t;

enum {
	FP_MSG_ERROR = -1,
	FP_MSG_ACQUIRED = 1,
	FP_MSG_ENROLLING = 3,
	FP_MSG_REMOVED = 4,
	FP_MSG_AUTHENTICATED = 5,
	FP_MSG_ENUMERATED = 6,
};

enum {
	FP_ERR_HW_UNAVAILABLE = 1,
	FP_ERR_UNABLE_TO_PROCESS = 2,
	FP_ERR_TIMEOUT = 3,
	FP_ERR_NO_SPACE = 4,
	FP_ERR_CANCELED = 5,
	FP_ERR_UNABLE_TO_REMOVE = 6,
	FP_ERR_LOCKOUT = 7,
	FP_ERR_LOCKOUT_PERMANENT = 9,
};

typedef struct {
	int32_t type;
	union {
		int32_t error;
		struct {
			int32_t acquired_info;
		} acquired;
		struct {
			fingerprint_finger_id_t finger;
			uint32_t samples_remaining;
			uint64_t msg;
		} enroll;
		struct {
			fingerprint_finger_id_t finger;
			uint32_t remaining_templates;
		} enumerated;
		struct {
			fingerprint_finger_id_t finger;
			uint32_t remaining_templates;
		} removed;
		struct {
			fingerprint_finger_id_t finger;
			hw_auth_token_t hat;
		} authenticated;
	} data;
} fingerprint_msg_t;

typedef void (*fp_notify_t)(const fingerprint_msg_t *msg);

/* Samsung SEM_FINGERPRINT_REQUEST_TOUCH_EVENT */
#define SEM_FP_REQ_TOUCH_EVENT	22U
#define SEM_FP_TOUCH_UP		1U
#define SEM_FP_TOUCH_DOWN	2U

/* --- AOSP <hardware/hardware.h> + <hardware/gatekeeper.h> (gatekeeper.mdfpp.so) --- */

struct hw_module_t;
struct hw_device_t;

struct hw_module_methods_t {
	int (*open)(const struct hw_module_t *module, const char *id,
		    struct hw_device_t **device);
};

struct hw_module_t {
	uint32_t tag;
	uint16_t module_api_version;
	uint16_t hal_api_version;
	const char *id;
	const char *name;
	const char *author;
	struct hw_module_methods_t *methods;
	void *dso;
	uint64_t reserved[32 - 7];
};

struct hw_device_t {
	uint32_t tag;
	uint32_t version;
	struct hw_module_t *module;
	uint64_t reserved[12];
	int (*close)(struct hw_device_t *device);
};

struct gatekeeper_device_t {
	struct hw_device_t common;
	int (*enroll)(const struct gatekeeper_device_t *dev, uint32_t uid,
		      const uint8_t *current_password_handle,
		      uint32_t current_password_handle_length,
		      const uint8_t *current_password,
		      uint32_t current_password_length,
		      const uint8_t *desired_password,
		      uint32_t desired_password_length,
		      uint8_t **enrolled_password_handle,
		      uint32_t *enrolled_password_handle_length);
	int (*verify)(const struct gatekeeper_device_t *dev, uint32_t uid,
		      uint64_t challenge,
		      const uint8_t *enrolled_password_handle,
		      uint32_t enrolled_password_handle_length,
		      const uint8_t *provided_password,
		      uint32_t provided_password_length,
		      uint8_t **auth_token, uint32_t *auth_token_length,
		      bool *request_reenroll);
	int (*delete_user)(const struct gatekeeper_device_t *dev, uint32_t uid);
	int (*delete_all_users)(const struct gatekeeper_device_t *dev);
};

static struct {
	void *dl;
	struct gatekeeper_device_t *dev;
} gk;

static bool read_file_all(const char *path, uint8_t *buf, size_t max_len, size_t *out_len)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return false;
	n = read(fd, buf, max_len);
	close(fd);
	if (n <= 0)
		return false;
	*out_len = (size_t)n;
	return true;
}

static bool write_file_all(const char *path, const uint8_t *buf, size_t len)
{
	int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
	ssize_t n;

	if (fd < 0)
		return false;
	n = write(fd, buf, len);
	close(fd);
	return n == (ssize_t)len;
}

static void say(const char *fmt, ...);

static bool gk_init(void)
{
	struct hw_module_t *hmi;
	struct hw_device_t *dev = NULL;
	int rc;

	if (gk.dev)
		return true;
	gk.dl = dlopen("/vendor/lib64/hw/gatekeeper.mdfpp.so", RTLD_NOW);
	if (!gk.dl) {
		say("gk: dlopen(gatekeeper.mdfpp.so) failed: %s", dlerror());
		return false;
	}
	hmi = (struct hw_module_t *)dlsym(gk.dl, "HMI");
	if (!hmi || !hmi->methods || !hmi->methods->open) {
		say("gk: invalid HMI symbol");
		return false;
	}
	rc = hmi->methods->open(hmi, "gatekeeper", &dev);
	if (rc != 0 || !dev) {
		say("gk: open failed: %d", rc);
		return false;
	}
	gk.dev = (struct gatekeeper_device_t *)dev;
	say("gk: gatekeeper.mdfpp.so opened");
	return true;
}

static bool gk_sign_hat(uint64_t challenge, hw_auth_token_t *out_hat)
{
	static const char *sec_path = "/data/vendor/gatekeeper/omamobile-secret.bin";
	static const char *hdl_path = "/data/vendor/gatekeeper/omamobile-handle.bin";
	uint8_t secret[32], handle[512];
	size_t sec_len = 0, hdl_len = 0;
	uint8_t *tok = NULL;
	uint32_t tok_len = 0;
	bool reenroll = false;
	int rc;

	if (!gk_init())
		return false;

	if (!read_file_all(sec_path, secret, sizeof(secret), &sec_len) || sec_len != sizeof(secret)) {
		int ufd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);

		if (ufd < 0 || read(ufd, secret, sizeof(secret)) != (ssize_t)sizeof(secret)) {
			if (ufd >= 0)
				close(ufd);
			say("gk: failed to generate secret");
			return false;
		}
		close(ufd);
		if (!write_file_all(sec_path, secret, sizeof(secret))) {
			say("gk: failed to save secret");
			return false;
		}
		unlink(hdl_path);
	}

	if (!read_file_all(hdl_path, handle, sizeof(handle), &hdl_len)) {
		uint8_t *new_hdl = NULL;
		uint32_t new_len = 0;

		rc = gk.dev->enroll(gk.dev, 0, NULL, 0, NULL, 0,
				    secret, sizeof(secret), &new_hdl, &new_len);
		if (rc != 0 || !new_hdl || new_len == 0 || new_len > sizeof(handle)) {
			say("gk: enroll failed rc=%d len=%u", rc, new_len);
			free(new_hdl);
			return false;
		}
		memcpy(handle, new_hdl, new_len);
		hdl_len = new_len;
		free(new_hdl);
		if (!write_file_all(hdl_path, handle, hdl_len)) {
			say("gk: failed to save handle");
			return false;
		}
		say("gk: enrolled synthetic credential (%zu bytes)", hdl_len);
	}

	rc = gk.dev->verify(gk.dev, 0, challenge, handle, (uint32_t)hdl_len,
			    secret, sizeof(secret), &tok, &tok_len, &reenroll);
	if (rc != 0 || !tok || tok_len < sizeof(*out_hat)) {
		say("gk: verify failed rc=%d tok_len=%u", rc, tok_len);
		free(tok);
		return false;
	}
	memcpy(out_hat, tok, sizeof(*out_hat));
	free(tok);
	say("gk: signed HAT for challenge=0x%llx (%u bytes)",
	    (unsigned long long)challenge, tok_len);
	return true;
}

static struct {
	void *dl;
	int (*open)(void);
	int (*close)(void);
	void (*set_notify)(fp_notify_t cb);
	uint64_t (*pre_enroll)(void);
	int (*enroll)(const hw_auth_token_t *hat, uint32_t gid, uint32_t timeout_sec);
	int (*post_enroll)(void);
	uint64_t (*get_auth_id)(void);
	int (*cancel)(void);
	int (*enumerate)(void);
	int (*remove)(uint32_t gid, uint32_t fid);
	int (*set_active_group)(uint32_t gid, const char *store_path);
	int (*authenticate)(uint64_t operation_id, uint32_t gid);
	int (*request)(uint32_t cmd, uint8_t *in_buf, uint32_t in_len,
		       uint8_t *out_buf, uint32_t out_len, uint32_t param);
} hal;

/* --- configuration (r8q defaults from vendor build.prop) --- */

static const char *socket_path = "/dev/socket/omamobile-fp/bridge.sock";
static const char *store_path = "/data/vendor/biometrics/fp/User_0";
static const char *touch_path = "/dev/input/touchscreen";
static const char *lhbm_path = "/sys/class/backlight/ae94000.dsi.0/local_hbm_mode";
static const char *ui_state_path;
static const char *inhibit_dir;
static int lhbm_settle_ms = 120;
static int32_t sensor_x = 540, sensor_y = 2144, sensor_r = 100;
static int32_t panel_w = 1080, panel_h = 2400;

#define INHIBIT_FRESH_S	15
#define LHBM_REFRESH_MS	2000

static volatile int stop_flag;

static void on_signal(int sig)
{
	(void)sig;
	stop_flag = 1;
}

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

/* --- HAL callback -> main loop pipe --- */

struct hal_event {
	int32_t type;
	int32_t a;
	int32_t b;
	uint32_t fid;
	uint32_t rem;
};

static int ev_pipe[2] = { -1, -1 };

static void hal_notify_cb(const fingerprint_msg_t *msg)
{
	struct hal_event ev;

	if (!msg)
		return;
	memset(&ev, 0, sizeof(ev));
	ev.type = msg->type;
	switch (msg->type) {
	case FP_MSG_ERROR:
		ev.a = msg->data.error;
		break;
	case FP_MSG_ACQUIRED:
		ev.a = msg->data.acquired.acquired_info;
		break;
	case FP_MSG_ENROLLING:
		ev.fid = msg->data.enroll.finger.fid;
		ev.rem = msg->data.enroll.samples_remaining;
		break;
	case FP_MSG_REMOVED:
		ev.fid = msg->data.removed.finger.fid;
		ev.rem = msg->data.removed.remaining_templates;
		break;
	case FP_MSG_AUTHENTICATED:
		ev.fid = msg->data.authenticated.finger.fid;
		break;
	case FP_MSG_ENUMERATED:
		ev.fid = msg->data.enumerated.finger.fid;
		ev.rem = msg->data.enumerated.remaining_templates;
		break;
	default:
		break;
	}
	(void)!write(ev_pipe[1], &ev, sizeof(ev));
}

/* --- HBM & UI state --- */

static bool lhbm_on;
static int64_t lhbm_last_ms;

static void set_lhbm(bool on)
{
	int fd;
	const char *val = on ? "1\n" : "0\n";

	if (on && lhbm_on && now_ms() - lhbm_last_ms < LHBM_REFRESH_MS)
		return;
	if (!on && !lhbm_on)
		return;
	fd = open(lhbm_path, O_WRONLY | O_CLOEXEC);
	if (fd < 0) {
		if (on)
			say("lhbm: cannot open %s (errno=%d)", lhbm_path, errno);
		lhbm_on = false;
		return;
	}
	if (write(fd, val, 2) == 2) {
		lhbm_on = on;
		if (on)
			lhbm_last_ms = now_ms();
	}
	close(fd);
}

enum op_kind { OP_IDLE, OP_ENROLL, OP_AUTH, OP_LIST, OP_DELETE };

static enum op_kind cur_op = OP_IDLE;
static bool finger_down;
static bool touch_contact;
static int32_t ui_seq;
static int32_t ui_acquired;
static int32_t ui_remaining = -1;
static int32_t ui_error;
static const char *ui_last = "none";
static long long ui_lockout_until;	/* sticky: cleared by RESETLOCKOUT */
static long long ui_last_lockout_uptime;	/* never reset */

/* last-lockout beside the state file; "" without --ui-state */
static void latch_path(char *out, size_t size)
{
	const char *p, *slash = NULL;

	out[0] = '\0';
	if (!ui_state_path)
		return;
	for (p = ui_state_path; *p; p++)
		if (*p == '/')
			slash = p;
	if (slash && (size_t)(slash - ui_state_path) + sizeof("/last-lockout") <= size)
		snprintf(out, size, "%.*s/last-lockout", (int)(slash - ui_state_path), ui_state_path);
}

static long long latch_read(void)
{
	char path[PATH_MAX], text[32];
	long long v = 0;
	ssize_t n;
	int fd;

	latch_path(path, sizeof(path));
	if (!path[0] || (fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW)) < 0)
		return 0;
	n = read(fd, text, sizeof(text) - 1);
	close(fd);
	if (n > 0) {
		text[n] = '\0';
		v = strtol(text, NULL, 10);
	}
	return v > 0 ? v : 0;
}

/* Only ever raised, whole file renamed over the old one */
static void latch_write(long long v)
{
	char path[PATH_MAX], tmp[PATH_MAX], text[32];
	int fd, n;
	bool ok;

	if (v <= latch_read())
		return;
	latch_path(path, sizeof(path));
	if (!path[0] || snprintf(tmp, sizeof(tmp), "%s.new", path) >= (int)sizeof(tmp))
		return;
	n = snprintf(text, sizeof(text), "%lld\n", v);
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644);
	if (fd < 0) {
		say("last-lockout: cannot open %s: errno=%d", tmp, errno);
		return;
	}
	ok = write(fd, text, (size_t)n) == (ssize_t)n;
	ok = !close(fd) && ok;
	if (!ok || chmod(tmp, 0644) || rename(tmp, path)) {
		say("last-lockout: not written");
		unlink(tmp);
	}
}

static void ui_lockout(long long ms)
{
	struct timespec now;
	long long until;

	clock_gettime(CLOCK_BOOTTIME, &now);
	/* rounded up, and never 0, which reads as no lockout */
	ui_last_lockout_uptime = (long long)now.tv_sec + 1;
	latch_write(ui_last_lockout_uptime);
	if (ms < 0) {
		ui_lockout_until = -1;
		return;
	}
	clock_gettime(CLOCK_REALTIME, &now);
	until = (long long)now.tv_sec * 1000 + now.tv_nsec / 1000000 + ms;
	/* never 0, which reads as no lockout */
	if (ui_lockout_until != -1)
		ui_lockout_until = until ? until : 1;
}

static void write_ui_state(void)
{
	char tmp[PATH_MAX], buf[512];
	const char *op_s = "idle";
	int fd, n;

	if (!ui_state_path || !*ui_state_path)
		return;
	if (cur_op == OP_ENROLL)
		op_s = "enroll";
	else if (cur_op == OP_AUTH)
		op_s = "auth";

	n = snprintf(buf, sizeof(buf),
		     "{\"op\":\"%s\",\"finger\":%s,\"x\":%d,\"y\":%d,\"r\":%d,"
		     "\"w\":%d,\"h\":%d,\"seq\":%d,\"acquired\":%d,\"remaining\":%d,"
		     "\"error\":%d,\"last\":\"%s\",\"contact\":%s,\"light\":\"#ffffff\","
		     "\"lockout_until\":%lld,\"last_lockout_uptime\":%lld}\n",
		     op_s, finger_down ? "true" : "false",
		     sensor_x, sensor_y, sensor_r, panel_w, panel_h,
		     ui_seq, ui_acquired, ui_remaining, ui_error,
		     ui_last, touch_contact ? "true" : "false",
		     ui_lockout_until, ui_last_lockout_uptime);
	if (n <= 0 || (size_t)n >= sizeof(buf))
		return;
	if (snprintf(tmp, sizeof(tmp), "%s.new", ui_state_path) >= (int)sizeof(tmp))
		return;
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return;
	if (write(fd, buf, (size_t)n) == (ssize_t)n) {
		close(fd);
		chmod(tmp, 0644);
		rename(tmp, ui_state_path);
	} else {
		close(fd);
		unlink(tmp);
	}
}

static bool is_inhibited(void)
{
	DIR *d;
	struct dirent *de;
	struct stat st;
	char p[PATH_MAX];
	time_t now;

	if (!inhibit_dir || !*inhibit_dir)
		return false;
	d = opendir(inhibit_dir);
	if (!d)
		return false;
	now = time(NULL);
	while ((de = readdir(d))) {
		if (de->d_name[0] == '.')
			continue;
		if (snprintf(p, sizeof(p), "%s/%s", inhibit_dir, de->d_name) >= (int)sizeof(p))
			continue;
		if (!stat(p, &st) && now - st.st_mtim.tv_sec <= INHIBIT_FRESH_S) {
			closedir(d);
			return true;
		}
	}
	closedir(d);
	return false;
}

/* --- client socket I/O --- */

static int client_fd = -1;

static void reply(const char *fmt, ...)
{
	char line[512];
	va_list ap;
	int n;

	if (client_fd < 0)
		return;
	va_start(ap, fmt);
	n = vsnprintf(line, sizeof(line) - 1, fmt, ap);
	va_end(ap);
	if (n < 0)
		return;
	if (n > (int)sizeof(line) - 2)
		n = sizeof(line) - 2;
	line[n++] = '\n';
	if (write(client_fd, line, (size_t)n) < 0) {
		close(client_fd);
		client_fd = -1;
	}
}

/* --- finger down/up sequencing --- */

static void notify_finger_down(void)
{
	if (finger_down)
		return;
	finger_down = true;
	write_ui_state();
	set_lhbm(true);
	if (lhbm_settle_ms > 0)
		usleep((useconds_t)lhbm_settle_ms * 1000U);
	if (hal.request)
		hal.request(SEM_FP_REQ_TOUCH_EVENT, NULL, 0, NULL, 0, SEM_FP_TOUCH_DOWN);
	reply("FINGER DOWN");
}

static void notify_finger_up(void)
{
	if (!finger_down)
		return;
	finger_down = false;
	if (hal.request)
		hal.request(SEM_FP_REQ_TOUCH_EVENT, NULL, 0, NULL, 0, SEM_FP_TOUCH_UP);
	set_lhbm(false);
	write_ui_state();
	reply("FINGER UP");
}

/* --- touchscreen monitor (stmfts multi-touch) --- */

static int touch_fd = -1;
static int32_t touch_max_x = 1079, touch_max_y = 2399;
#define MAX_SLOTS 10
static struct {
	int32_t id;
	int32_t x, y;
} slots[MAX_SLOTS];
static int cur_slot;

static void touch_open(void)
{
	struct input_absinfo ai;
	int i;

	touch_fd = open(touch_path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (touch_fd < 0) {
		say("touch: cannot open %s (errno=%d); touch tracking disabled",
		    touch_path, errno);
		return;
	}
	if (ioctl(touch_fd, (int)EVIOCGABS(ABS_MT_POSITION_X), &ai) == 0 && ai.maximum > 0)
		touch_max_x = ai.maximum;
	if (ioctl(touch_fd, (int)EVIOCGABS(ABS_MT_POSITION_Y), &ai) == 0 && ai.maximum > 0)
		touch_max_y = ai.maximum;
	for (i = 0; i < MAX_SLOTS; i++)
		slots[i].id = -1;
	say("touch: %s opened (max=%dx%d)", touch_path, touch_max_x, touch_max_y);
}

static void touch_eval(void)
{
	bool inside = false;
	int i;
	int64_t hr = (int64_t)sensor_r * 3 / 2;
	int64_t r2 = hr * hr;

	for (i = 0; i < MAX_SLOTS; i++) {
		int64_t px, py, dx, dy;

		if (slots[i].id < 0)
			continue;
		px = (int64_t)slots[i].x * panel_w / (touch_max_x + 1);
		py = (int64_t)slots[i].y * panel_h / (touch_max_y + 1);
		dx = px - sensor_x;
		dy = py - sensor_y;
		if (dx * dx + dy * dy <= r2) {
			inside = true;
			break;
		}
	}

	if (inside != touch_contact) {
		touch_contact = inside;
		write_ui_state();
	}

	if (cur_op != OP_ENROLL && cur_op != OP_AUTH)
		return;

	if (inside && !finger_down && !is_inhibited())
		notify_finger_down();
	else if (!inside && finger_down)
		notify_finger_up();
}

static void touch_drain(void)
{
	struct input_event ev[32];
	ssize_t n, i;

	if (touch_fd < 0)
		return;
	while ((n = read(touch_fd, ev, sizeof(ev))) > 0) {
		n /= (ssize_t)sizeof(ev[0]);
		for (i = 0; i < n; i++) {
			if (ev[i].type == EV_ABS) {
				if (ev[i].code == ABS_MT_SLOT) {
					if (ev[i].value >= 0 && ev[i].value < MAX_SLOTS)
						cur_slot = ev[i].value;
				} else if (ev[i].code == ABS_MT_TRACKING_ID) {
					slots[cur_slot].id = ev[i].value;
				} else if (ev[i].code == ABS_MT_POSITION_X) {
					slots[cur_slot].x = ev[i].value;
				} else if (ev[i].code == ABS_MT_POSITION_Y) {
					slots[cur_slot].y = ev[i].value;
				}
			} else if (ev[i].type == EV_SYN && ev[i].code == SYN_REPORT) {
				touch_eval();
			}
		}
	}
}

/* --- HAL loading & operation state machine --- */

static bool load_hal(void)
{
	hal.dl = dlopen("/vendor/lib64/libbauthserver.so", RTLD_NOW);
	if (!hal.dl) {
		say("dlopen(libbauthserver.so) failed: %s", dlerror());
		return false;
	}
#define SYM(field, name) do { \
	hal.field = dlsym(hal.dl, name); \
	if (!hal.field) { \
		say("dlsym(%s) failed: %s", name, dlerror()); \
		return false; \
	} \
} while (0)
	SYM(open, "ss_fingerprint_open");
	SYM(close, "ss_fingerprint_close");
	SYM(set_notify, "ss_set_notify_callback");
	SYM(pre_enroll, "ss_fingerprint_pre_enroll");
	SYM(enroll, "ss_fingerprint_enroll");
	SYM(post_enroll, "ss_fingerprint_post_enroll");
	SYM(get_auth_id, "ss_fingerprint_get_auth_id");
	SYM(cancel, "ss_fingerprint_cancel");
	SYM(enumerate, "ss_fingerprint_enumerate");
	SYM(remove, "ss_fingerprint_remove");
	SYM(set_active_group, "ss_fingerprint_set_active_group");
	SYM(authenticate, "ss_fingerprint_authenticate");
	SYM(request, "ss_fingerprint_request");
#undef SYM
	return true;
}

static uint32_t list_ids[16];
static int list_count;

static void finish_op(const char *last)
{
	notify_finger_up();
	set_lhbm(false);
	cur_op = OP_IDLE;
	ui_last = last;
	ui_seq++;
	write_ui_state();
}

static void handle_hal_event(const struct hal_event *ev)
{
	switch (ev->type) {
	case FP_MSG_ACQUIRED: {
		int code, vendor = 0;

		if (ev->a >= 1000) {
			code = 7;
			vendor = ev->a - 1000;
		} else {
			code = ev->a + 1;
		}
		ui_acquired = code;
		ui_seq++;
		write_ui_state();
		reply("ACQUIRED %d %d", code, vendor);
		break;
	}
	case FP_MSG_ENROLLING:
		ui_remaining = (int32_t)ev->rem;
		ui_seq++;
		write_ui_state();
		if (ev->rem == 0) {
			if (hal.post_enroll)
				hal.post_enroll();
			reply("ENROLLED %u", ev->fid);
			finish_op("enrolled");
		} else {
			reply("PROGRESS %u %u", ev->fid, ev->rem);
		}
		break;

	case FP_MSG_AUTHENTICATED:
		if (ev->fid == 0) {
			reply("NOMATCH");
			ui_last = "nomatch";
			ui_seq++;
			write_ui_state();
		} else {
			reply("MATCH %u", ev->fid);
			finish_op("match");
		}
		break;

	case FP_MSG_ENUMERATED:
		if (ev->fid != 0 && list_count < 16)
			list_ids[list_count++] = ev->fid;
		if (ev->rem == 0) {
			char out[256];
			int pos = snprintf(out, sizeof(out), "LIST");
			int i;

			for (i = 0; i < list_count && pos < (int)sizeof(out) - 16; i++)
				pos += snprintf(out + pos, sizeof(out) - (size_t)pos,
						" %u", list_ids[i]);
			reply("%s", out);
			cur_op = OP_IDLE;
			write_ui_state();
		}
		break;

	case FP_MSG_REMOVED:
		if (ev->rem == 0) {
			reply("DELETED %u", ev->fid);
			cur_op = OP_IDLE;
			write_ui_state();
		}
		break;

	case FP_MSG_ERROR:
		if (ev->a == FP_ERR_LOCKOUT) {
			ui_lockout(30000);
			reply("LOCKOUT 30000");
			finish_op("lockout");
		} else if (ev->a == FP_ERR_LOCKOUT_PERMANENT) {
			ui_lockout(-1);
			reply("LOCKOUT -1");
			finish_op("lockout");
		} else {
			ui_error = ev->a;
			reply("ERROR %d", ev->a);
			finish_op("error");
		}
		break;

	default:
		say("hal event type=%d a=%d fid=%u rem=%u",
		    ev->type, ev->a, ev->fid, ev->rem);
		break;
	}
}

static void handle_command(char *line)
{
	while (*line == ' ' || *line == '\t')
		line++;
	if (!*line)
		return;

	if (!strcmp(line, "STATUS")) {
		reply("OK");
		return;
	}
	if (!strcmp(line, "RESETLOCKOUT")) {
		/* the PIN was given: fingerprint again (last_lockout_uptime stays) */
		ui_lockout_until = 0;
		write_ui_state();
		reply("OK");
		return;
	}
	if (!strcmp(line, "CANCEL")) {
		if (cur_op == OP_IDLE) {
			reply("ERROR %d", FP_ERR_CANCELED);
			return;
		}
		notify_finger_up();
		if (hal.cancel)
			hal.cancel();
		return;
	}
	if (!strcmp(line, "LIST")) {
		list_count = 0;
		cur_op = OP_LIST;
		if (hal.enumerate() != 0) {
			cur_op = OP_IDLE;
			reply("ERROR %d", FP_ERR_HW_UNAVAILABLE);
		}
		return;
	}
	if (!strncmp(line, "DELETE ", 7)) {
		uint32_t fid = (uint32_t)strtol(line + 7, NULL, 10);

		cur_op = OP_DELETE;
		if (hal.remove(0, fid) != 0) {
			cur_op = OP_IDLE;
			reply("ERROR %d", FP_ERR_UNABLE_TO_REMOVE);
		}
		return;
	}
	if (!strcmp(line, "AUTH")) {
		cur_op = OP_AUTH;
		ui_acquired = 0;
		ui_remaining = -1;
		ui_error = 0;
		ui_last = "none";
		ui_seq++;
		write_ui_state();
		if (hal.authenticate(0, 0) != 0) {
			finish_op("error");
			reply("ERROR %d", FP_ERR_HW_UNAVAILABLE);
			return;
		}
		reply("FINGER NEEDED");
		return;
	}
	if (!strcmp(line, "ENROLL")) {
		hw_auth_token_t hat;
		uint64_t challenge;

		memset(&hat, 0, sizeof(hat));
		challenge = hal.pre_enroll();
		if (!gk_sign_hat(challenge, &hat)) {
			hal.post_enroll();
			reply("ERROR %d", FP_ERR_UNABLE_TO_PROCESS);
			return;
		}
		cur_op = OP_ENROLL;
		ui_acquired = 0;
		ui_remaining = -1;
		ui_error = 0;
		ui_last = "none";
		ui_seq++;
		write_ui_state();
		if (hal.enroll(&hat, 0, 180) != 0) {
			finish_op("error");
			reply("ERROR %d", FP_ERR_HW_UNAVAILABLE);
			return;
		}
		reply("FINGER NEEDED");
		return;
	}
	reply("ERROR %d", FP_ERR_UNABLE_TO_PROCESS);
}

static int run_probe(void)
{
	int rc;
	uint64_t aid;
	struct pollfd pfd;
	int64_t deadline;

	say("probe: calling ss_fingerprint_open()...");
	rc = hal.open();
	say("probe: ss_fingerprint_open() = %d", rc);
	if (rc != 0)
		return 1;

	hal.set_notify(hal_notify_cb);

	rc = hal.set_active_group(0, store_path);
	say("probe: ss_fingerprint_set_active_group(0, %s) = %d", store_path, rc);

	aid = hal.get_auth_id();
	say("probe: ss_fingerprint_get_auth_id() = 0x%llx", (unsigned long long)aid);

	rc = hal.enumerate();
	say("probe: ss_fingerprint_enumerate() = %d", rc);

	pfd.fd = ev_pipe[0];
	pfd.events = POLLIN;
	deadline = now_ms() + 3000;
	while (now_ms() < deadline) {
		int left = (int)(deadline - now_ms());

		if (poll(&pfd, 1, left > 0 ? left : 0) > 0 && (pfd.revents & POLLIN)) {
			struct hal_event ev;

			if (read(ev_pipe[0], &ev, sizeof(ev)) == (ssize_t)sizeof(ev)) {
				say("probe: event type=%d a=%d fid=%u rem=%u",
				    ev.type, ev.a, ev.fid, ev.rem);
				if (ev.type == FP_MSG_ENUMERATED && ev.rem == 0)
					break;
				if (ev.type == FP_MSG_ERROR)
					break;
			}
		}
	}

	rc = hal.close();
	say("probe: ss_fingerprint_close() = %d", rc);
	return 0;
}

int main(int argc, char **argv, char **envp)
{
	bool probe_mode = false;
	int srv_fd, i, rc;
	struct sockaddr_un addr;
	char cbuf[512];
	size_t clen = 0;

	(void)envp;
	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--probe")) {
			probe_mode = true;
		} else if (!strcmp(argv[i], "--socket") && i + 1 < argc) {
			socket_path = argv[++i];
		} else if (!strcmp(argv[i], "--store") && i + 1 < argc) {
			store_path = argv[++i];
		} else if (!strcmp(argv[i], "--touch") && i + 1 < argc) {
			touch_path = argv[++i];
		} else if (!strcmp(argv[i], "--lhbm") && i + 1 < argc) {
			lhbm_path = argv[++i];
		} else if (!strcmp(argv[i], "--ui-state") && i + 1 < argc) {
			ui_state_path = argv[++i];
		} else if (!strcmp(argv[i], "--inhibit") && i + 1 < argc) {
			inhibit_dir = argv[++i];
		} else if (!strcmp(argv[i], "--settle-ms") && i + 1 < argc) {
			lhbm_settle_ms = atoi(argv[++i]);
		}
	}

	signal(SIGPIPE, SIG_IGN);
	signal(SIGTERM, on_signal);
	signal(SIGINT, on_signal);

	if (pipe2(ev_pipe, O_CLOEXEC | O_NONBLOCK) < 0) {
		say("pipe2 failed: errno=%d", errno);
		return 1;
	}

	if (!load_hal())
		return 1;

	if (probe_mode)
		return run_probe();

	rc = hal.open();
	if (rc != 0) {
		say("ss_fingerprint_open failed: %d", rc);
		return 1;
	}
	hal.set_notify(hal_notify_cb);
	rc = hal.set_active_group(0, store_path);
	say("r8q bridge: HAL open (set_active_group=%d, sensor=%d,%d r=%d)",
	    rc, sensor_x, sensor_y, sensor_r);

	touch_open();

	srv_fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
	if (srv_fd < 0) {
		say("socket failed: errno=%d", errno);
		return 1;
	}
	unlink(socket_path);
	memset(&addr, 0, sizeof(addr));
	addr.sun_family = AF_UNIX;
	snprintf(addr.sun_path, sizeof(addr.sun_path), "%s", socket_path);
	if (bind(srv_fd, (struct sockaddr *)&addr, sizeof(addr)) < 0 ||
	    listen(srv_fd, 4) < 0) {
		say("bind/listen %s failed: errno=%d", socket_path, errno);
		return 1;
	}
	chmod(socket_path, 0600);
	/* a lockout from before a restart of the bridge still counts */
	ui_last_lockout_uptime = latch_read();
	write_ui_state();
	say("r8q bridge: listening on %s", socket_path);

	while (!stop_flag) {
		struct pollfd pfds[4];
		int nfds = 0, idx_ev, idx_srv, idx_touch = -1, idx_cli = -1;
		int timeout = finger_down ? 500 : 2000;

		idx_ev = nfds++;
		pfds[idx_ev].fd = ev_pipe[0];
		pfds[idx_ev].events = POLLIN;

		idx_srv = nfds++;
		pfds[idx_srv].fd = srv_fd;
		pfds[idx_srv].events = POLLIN;

		if (touch_fd >= 0) {
			idx_touch = nfds++;
			pfds[idx_touch].fd = touch_fd;
			pfds[idx_touch].events = POLLIN;
		}
		if (client_fd >= 0) {
			idx_cli = nfds++;
			pfds[idx_cli].fd = client_fd;
			pfds[idx_cli].events = POLLIN;
		}

		if (poll(pfds, (unsigned long)nfds, timeout) < 0) {
			if (errno == EINTR)
				continue;
			break;
		}

		if (finger_down && now_ms() - lhbm_last_ms >= LHBM_REFRESH_MS)
			set_lhbm(true);

		if (pfds[idx_ev].revents & POLLIN) {
			struct hal_event ev;

			while (read(ev_pipe[0], &ev, sizeof(ev)) == (ssize_t)sizeof(ev))
				handle_hal_event(&ev);
		}

		if (idx_touch >= 0 && (pfds[idx_touch].revents & POLLIN))
			touch_drain();

		if (pfds[idx_srv].revents & POLLIN) {
			int nfd = accept4(srv_fd, NULL, NULL, SOCK_NONBLOCK | SOCK_CLOEXEC);

			if (nfd >= 0) {
				if (client_fd >= 0) {
					close(client_fd);
					if (cur_op != OP_IDLE) {
						notify_finger_up();
						if (hal.cancel)
							hal.cancel();
						cur_op = OP_IDLE;
					}
				}
				client_fd = nfd;
				clen = 0;
				reply("READY %d %d %d", sensor_x, sensor_y, sensor_r);
			}
		}

		if (idx_cli >= 0 && (pfds[idx_cli].revents & (POLLIN | POLLHUP | POLLERR))) {
			ssize_t n = read(client_fd, cbuf + clen, sizeof(cbuf) - 1 - clen);

			if (n <= 0) {
				close(client_fd);
				client_fd = -1;
				clen = 0;
				if (cur_op != OP_IDLE) {
					notify_finger_up();
					if (hal.cancel)
						hal.cancel();
					cur_op = OP_IDLE;
					write_ui_state();
				}
			} else {
				char *nl;

				clen += (size_t)n;
				cbuf[clen] = '\0';
				while ((nl = strchr(cbuf, '\n'))) {
					size_t consumed = (size_t)(nl - cbuf) + 1;

					*nl = '\0';
					if (nl > cbuf && nl[-1] == '\r')
						nl[-1] = '\0';
					handle_command(cbuf);
					clen -= consumed;
					memmove(cbuf, nl + 1, clen + 1);
				}
				if (clen >= sizeof(cbuf) - 1)
					clen = 0;
			}
		}
	}

	notify_finger_up();
	set_lhbm(false);
	if (cur_op != OP_IDLE && hal.cancel)
		hal.cancel();
	hal.close();
	if (client_fd >= 0)
		close(client_fd);
	close(srv_fd);
	unlink(socket_path);
	if (ui_state_path)
		unlink(ui_state_path);
	return 0;
}
