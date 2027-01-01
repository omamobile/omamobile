<!-- SPDX-License-Identifier: MIT -->
# HAL helper ↔ host bridge line protocol (oulu)

Status (2026-12-19): **offline design + tested host side and test stub.**
`omamobile-foulu-bridge --backend hal` implements the host side and
`userspace/tests/omamobile-foulu-hal-stub --test` exercises it offline in
`validate.sh`. The production helper (owner-built bionic binary inside the
chroot) is still to be written from the owner's vendor files; no vendor blob
or code is committed here.

## Transport and trust

- Root-only Unix stream socket. The runner keeps its root-owned socket
  directory (`$RUN/sock`, 0700) for the host bridge, and bind-mounts a
  separate sandbox-owned helper directory (`$RUN/sock/hal`, 0700) into the
  chroot at `/dev/socket/omamobile-fp-oulu`; host path
  `$RUN/sock/hal/hal.sock`, helper path
  `/dev/socket/omamobile-fp-oulu/hal.sock`.
- The helper runs confined inside the runner's private mount/PID/user
  namespace as namespace uid 0 mapped to host uid/gid 65534, with no
  capabilities; it must create the socket with mode 0600. The root host
  bridge refuses a non-socket, or a socket not owned by root or the sandbox
  uid passed via `--hal-owner-uid`.
- One persistent connection from the host bridge. The bridge connects with
  retries (`--hal-connect-timeout`, default 10 s) before creating its own
  fprintd-facing socket. If the helper dies or sends anything outside this
  protocol, the bridge closes its socket and exits non-zero (fail closed);
  it never fabricates `MATCH`/`ENROLLED`.

## Handshake

On accept the helper sends exactly:

```
READY 1
```

`1` is this protocol version. The host bridge rejects any other handshake
and fails closed if any extra bytes follow the READY line before the first
command.

## Commands (host → helper)

One ASCII line per command, identical to the bridge's client protocol:

```
ENROLL
AUTH
LIST
DELETE <id>
CANCEL
RESETLOCKOUT
STATUS
```

`<id>` is a non-negative decimal integer; numeric fields are bounded to fit
a C int/gint32 (0..2147483647), and only `LOCKOUT -1` may be negative. Only
one operation is in flight;
`CANCEL` may be sent while `ENROLL` or `AUTH` is running. A new client on the
host-facing socket causes the bridge to close the old client, send `CANCEL` if
an operation was in flight, and discard helper lines until that operation's
terminal line (and any trailing CANCEL reply, see below) arrives before
forwarding queued commands from the new client.

## Responses (helper → host)

Only lines from this vocabulary are accepted (anything else is a protocol
violation and fails the bridge closed):

```
FINGER NEEDED | FINGER DOWN | FINGER UP
ACQUIRED <code> <vendor>
PROGRESS <id> <remaining>
ENROLLED <id>      (terminal for ENROLL)
MATCH <id>         (terminal for AUTH)
NOMATCH            (terminal for AUTH)
LIST [<id>...]     (terminal for LIST)
DELETED <id>       (terminal for DELETE)
LOCKOUT <ms>       (terminal for ENROLL/AUTH, -1 = permanent)
ERROR <code>       (terminal for any op; CANCEL ends with ERROR 5)
OK                 (terminal for STATUS / RESETLOCKOUT)
```

Rules:

- Exactly one terminal line per operation, in order, and the terminal line
  must belong to the operation in flight (e.g. `MATCH`/`NOMATCH` for `AUTH`,
  `LIST` for `LIST`, `OK` for `STATUS`/`RESETLOCKOUT`, `ERROR` for any op);
  no unsolicited lines between operations. The one documented extra terminal
  is the trailing `ERROR 5` CANCEL reply after an operation that had already
  emitted its own terminal (see the CANCEL rule below). The bridge treats an
  extra/unknown/oversized line, a wrong-operation terminal, or an out-of-range
  integer as a protocol violation and fails closed.
- Never put raw template bytes, images, auth tokens, scores, TEE session
  data, calibration contents or secrets on this socket or in logs; IDs and
  status codes only (same security contract as the host bridge).
- `CANCEL` is answered with exactly one terminal line, `ERROR 5`. If the
  helper aborts an in-flight operation because of CANCEL before that
  operation emitted its terminal, that single `ERROR 5` ends both the
  operation and the CANCEL (send no second terminal). If the helper already
  emitted the operation's own terminal (e.g. `MATCH`/`NOMATCH`/`ENROLLED`/
  `ERROR <code>`) before reading CANCEL, it must still answer CANCEL with
  exactly one additional `ERROR 5` line. Never send two `ERROR 5` lines for
  one CANCEL. The host bridge accepts either the single `ERROR 5` or an
  operation terminal followed by the trailing `ERROR 5`, consumes the
  trailing reply without treating it as unsolicited, and starts the next
  queued command only after the CANCEL reply has arrived.
- `CANCEL` with no operation in flight is answered with `ERROR 5` as usual.
- The helper should open a vendor HAL session lazily on the first command so
  the host bridge can start before a touch, and must hold the one vendor
  session across commands (matching fprintd's one-client model).

## Still required inside the chroot (offline gaps)

1. **Owner-built helper** (`/omamobile/omamobile-foulu-hal`): bionic C/C++
   program modeled on `fingerprint/bridge` that drives the vendor HAL
   (`fingerprint-service-jv` AIDL v3 + `IMotoFingerPrint` v2, or
   `anc.hal.so` exports directly) and serves this protocol over
   `/dev/socket/omamobile-fp-oulu/hal.sock`. Not derivable offline without
   the vendor AIDL/TA protocol work; it is not in the repository.
2. **Property shim**: `anc.hal.so` imports `property_get`/`property_set`
   (`vendor.hw.fingerprint.status`, `vendor.fingerprint.cali`,
   `vendor.anc.fingerprint.learning`, `ro.serialno`) and the service sets
   `vendor.hw.fingerprint.status`; the runner creates
   `/dev/__omamobile_props__` but no shim library is built yet. Also
   `anc.hal.so` references `/data/vendor/.fps`, `/data/vendor/jiiov`,
   `/mnt/vendor/persist/jiiov` and `/proc/touchpanel/fp_enable`; the chroot
   currently binds only `$STATE/data` to `/data` and
   `$STATE/persist/mcRegistry` to `/mnt/vendor/persist/mcRegistry` (no
   `persist/jiiov`, no `.fps`, no touchpanel proc node). Decide per path
   whether to create private dirs or stub the open.
3. **Vendor HAL ↔ mainline sensor driver shim**: the stock `anc.hal.so`
   issues vendor `anc_fps_mmi.ko` ioctls (`0x6100..0x6113`, magic `'a'`)
   and expects the vendor sysfs attributes (`pinctl_set`, `device_power`,
   `hw_reset`, `irq_set`, `netlink_event`, `resource_set`). **Updated
   2026-12-31:** the oulu mainline `jiiov-fp` kernel driver accepts the
   stock `0x61xx` ioctl ABI directly (including `0x40106112`/`0x80016113`
   and stock `-EINVAL` behaviour for unimplemented commands), so an
   owner-side ioctl shim is no longer needed for the normal `/dev/jiiov_fp`
   board-control path. Stock sysfs attributes remain unimplemented in
   mainline; the observed vendor `anc.hal.so` references no sysfs paths and
   uses only ioctls, so keep the derived mapping below only as a fallback
   for older kernels or factory tools that touch sysfs.
   Mainline `jiiov-fp` exposes `/dev/jiiov_fp` `JIIOV_FP_IOC_*` with ioctl
   magic `'J'` (`0x4a00` POWER_ON, `0x4a01` POWER_OFF, `0x4a02` RESET,
   `0x80104a03` GET_STATUS), `read`/`poll` IRQ wait and netlink protocol 30.
   There is **no normal-world SPI transfer ioctl** (`JIIOV_FP_IOC_SPI_XFER`
   was removed): DrSpi owns SPI1 in the secure world, and normal-world SPI
   transfers are intentionally not exposed until the tee-only SPI1 path is
   validated on hardware. Derived offline mapping for reference (stock
   `0x61xx` aliases are accepted directly by the driver):
   - `0x6100` reset → `JIIOV_FP_IOC_RESET` (`0x4a02`);
   - `0x610b` power on → `JIIOV_FP_IOC_POWER_ON` (`0x4a00`);
   - `0x610c` power off → `JIIOV_FP_IOC_POWER_OFF` (`0x4a01`);
   - `0x6101`/`0x6102` request/release resource → 0 (open already
     powers/pinctrls; close powers off);
   - `0x6103`/`0x6104` enable/disable IRQ, `0x6105`/`0x6106` IRQ init/deinit,
     `0x6107`/`0x6108` mask/unmask → 0 (mainline IRQ is requested at probe
     and enabled while open; no per-IRQ ioctl — verify the HAL does not
     depend on masking);
   - `0x6109`/`0x610a` open/close SPI clock → refcounted runtime-PM clock
     hold/release on the SPI1 controller (no register write or SPI
     transfer; released on last close/teardown);
   - `0x610d` set SPI speed and `0x6111` report key event → `-EINVAL`
     (unimplemented in stock `anc_fps_mmi.ko` too);
   - `0x610e` clear TP flag and `0x610f`/`0x6110` wake lock/unlock → 0
     (stubs in stock driver);
   - `0x6112` set product id (`_IOW('a',0x12,16)`) → 0 (no mainline
     storage; check whether HAL needs it for config selection);
   - `0x6113` get IRQ pin level (`_IOR('a',0x13,1)`) → 0 (no GPIO level
     read through mainline `jiiov_fp`; factory-test only [U]).
   The shim itself is not committed/tested here because it needs bionic
   headers and the vendor HAL to verify against; it belongs in the
   owner-side chroot staging tree.
