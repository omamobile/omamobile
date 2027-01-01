<!-- SPDX-License-Identifier: MIT -->
# Oulu fingerprint/FF-A on-device validation runbook

Status (2026-12-19): **runbook only — no hardware validation has been run by
this task.** Everything in `packages/omamobile-device-oulu/fingerprint/` was developed and
tested offline. Run these gates **on the Moto Edge 2025 XT2519V (`oulu`)
itself** over SSH (USB NCM gadget or configured host alias) or the serial
console only once Omarchy boots, one gate per attended session, with a log
stream and dead-man/watchdog available.

## Hard rules / safety gates for every gate

- **Identity first.** On the phone:
  `cat /proc/device-tree/model` must contain `Motorola Edge 2025 (XT2519V)`.
  `omamobile-foulu-discover` reads this and fails its gates on a mismatch.
  If any host-side ADB/fastboot path is ever used, run
  `device/oulu/verify-device.sh` first (XT2519V only; abort on extra or
  ambiguous devices); never run bare `adb`/`fastboot`. This runbook itself
  needs no USB/ADB/fastboot; all gates below run over SSH.
- **Never write** `persist`, `mcRegistry`, RPMB, `proinfo`, `frp`, `nv*`,
  `modem*` or any block device from Linux. Do not flash
  `preloader`/`tee`/`gz`/`vbmeta`. The chroot binds only a private RAM/state
  copy (`$STATE/persist/mcRegistry`, `$STATE/data`) and never a block device.
- **Owner staging closure:** no vendor blob/TA/HAL/`mcRegistry`/firmware in
  the repo or package. Owner staging lives under
  `/usr/lib/omamobile-fingerprint-oulu/root` outside the repo and is checked
  read-only with `tools/chroot_closure_check.py --root ... --vendor ... --state ...
  --marker ...`; see `CHROOT-HAL-CLOSURE.md`.
- **TEE/mcRegistry gate:** T0/T1/T2/F0 below do **not** load TAs or start
  `mcDriverDaemon`. Starting `mcDriverDaemon` (FP2/T3) may cause Trustonic
  SFS/STH2/RPMB traffic through `DrRpmb` even when `--P1` points at a private
  copy. Never start it without explicit human go-ahead, verified backups, a
  log stream and watchdog; never point it at real `/mnt/vendor/persist`;
  never format/reset/reinitialize Trustonic storage; never retry in the same
  boot.
- **Opt-in marker only:** `/etc/omamobile/fp-oulu-enable` is created by a
  human only after backups and T0/T1/T2/F0 pass. `omamobile-foulu-enable`
  never creates/removes it and never starts the stack; `enable` only enables
  the unit for the **next** boot after `omamobile-foulu-chroot check` passes.
- **Never run official Software Fix/LMSA**, never disable both fingerprint DT
  nodes, never enable both sensor nodes at once, never enable both the JiiOV
  and Goodix HAL paths.
- **Backups before FP2:** checksummed off-repo copies of `persist`,
  `modem_a/b`, `mcf_ota_a/b`, `nvram`, `nvcfg`, `md_sec`, `protect1/2`,
  `tzapp_a/b`, `frp`, `proinfo`, `seccfg` and the stock slot-A state, with
  checksums verified and stored outside the repository.
- **No identifiers/templates in logs:** never paste serial/IMEI/MAC/tokens
  or raw template/image data; `discover --json` is safe to archive.

## SSH workflow (host ↔ phone) and installed paths

Over the USB NCM gadget the phone is `172.16.42.1` (root key auth) —
substitute your configured SSH host alias if different. The phone rootfs
package installs the tools under `/usr/lib/omamobile-fingerprint-oulu/`:

| Installed path | Role |
| --- | --- |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover` | Read-only FF-A/Kinibi/sensor discovery + gates (`--gate t0|t1|t2|sensor|prep`, `--json`); `--tee-ioctl`/`--open-sensor` are the only side-effecting probes |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate` | On-device gate driver (`--stage t0|t1|t2|sensor|prep|all-readonly`); wraps discover + chroot check (copy of `on-device-validate.sh`) |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot` | Private mount/PID namespace chroot runner (`check [stage]`, `paths`, `preflight`, `start [tee|hal|bridge]`, `run`, `ns`) |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-init` | Inner PID-namespace init: chroots PID 1, mounts namespace procfs (`/proc/sys` read-only, `/proc/sysrq-trigger` masked), enters a user namespace mapping root to host uid/gid 65534, drops capabilities, supervises vendor processes |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable` | Safe systemd enablement helper (`status`, `check`, `enable`, `disable`; never starts the stack or creates the marker) |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-bridge` | Host daemon: `--backend hal` relays to the chroot HAL helper; `--backend mock` only with `--test` |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-ctl` | Root-only bridge test client |
| `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-pam` | Reversible opt-in sudo/polkit PAM helper (FP8) |
| `/usr/lib/systemd/system/omamobile-fp-oulu.service` | Installed **not enabled**; requires `$STATE` closure, marker and `/dev/mobicore*` conditions; `Restart=no` |
| `/usr/lib/udev/rules.d/90-omamobile-fingerprint-oulu.rules` | Root-only modes on `/dev/mobicore*`, `/dev/jiiov_fp`, `/dev/goodix_fp` |
| `/etc/pam.d/omarchy-lock-fingerprint` | Lock-screen `auth required pam_fprintd.so` + account include (shipped backup file) |
| `/etc/omamobile/fp-oulu-enable` | Human opt-in marker (absent by default) |
| `/etc/omamobile/fp-oulu-vendor` | Optional `jiiov` (default) or `goodix` |
| `/usr/share/omamobile/device-oulu/fingerprint-tools/{chroot_closure_check,tee_args_gen,mclf_inspect}.py` | Installed read-only metadata tools (same as repo `tools/`) |
| `/usr/share/doc/omamobile-device-oulu/fingerprint/CHROOT-HAL-CLOSURE.md` | Installed owner closure checklist (other fingerprint docs are under `/usr/share/doc/omamobile-device-oulu/fingerprint/`) |
| `/usr/lib/omamobile-fingerprint-oulu/root` | Owner-staged chroot image (see `CHROOT-HAL-CLOSURE.md`) |
| `/var/lib/omamobile-fp-oulu/{data,persist/mcRegistry,tee-args}` | Owner-staged private state (see `CHROOT-HAL-CLOSURE.md`) |

From the host checkout, run the identity gate and each gate over SSH. Never
copy serials/IMEI/MEItokens into logs or the repo:

```sh
PHONE=root@172.16.42.1   # or your configured alias
ssh "$PHONE" 'cat /proc/device-tree/model | tr -d "\0"; echo'   # must contain XT2519V
```

The rootfs package installs `omamobile-foulu-validate` (the same driver as
the repo's `on-device-validate.sh`); use it directly over SSH with
`--stage ...`, or call `omamobile-foulu-discover` as shown below. `--root
FIXTURE` is offline host testing only and can never run ioctl probes.

Host-side offline test suite (no phone/TEE/sensor touched; also invoked by
`packages/omamobile-device-oulu/test/all`):

```sh
cd packages/omamobile-device-oulu/fingerprint/userspace && ./validate.sh
```

## Tooling (offline-validated)

| Path | Role |
| --- | --- |
| `on-device-validate.sh` | Gate driver wrapper: `--stage t0|t1|t2|sensor|prep|all-readonly`; refuses T2 without `--allow-tee-ioctl`, runs the T1 gate first, and refuses ioctl probes under `--root` fixtures (copy to phone via scp if used) |
| `userspace/bin/omamobile-foulu-discover` | Read-only FF-A/Kinibi/sensor discovery + gates; `--root` fixtures for offline tests; `--tee-ioctl`/`--open-sensor` are the only side-effecting probes (root and identity/T1 checked before T2 open) |
| `userspace/bin/omamobile-foulu-enable` | `status`/`check`/`enable`/`disable`; `enable` runs `chroot check bridge` with a scrubbed environment, refuses masked/missing staging/missing marker/missing helper, never passes `--now` or starts the stack |
| `tools/chroot_closure_check.py` | Read-only owner image/state metadata + ELF `DT_NEEDED`/interpreter closure checker (`CHROOT-HAL-CLOSURE.md`) |
| `tools/mclf_inspect.py` | MCLF metadata inspection (`--summary`); metadata only, never commits blobs |
| `tools/tee_args_gen.py` | Generates `$STATE/tee-args` (one arg per line) from a staged `mcRegistry` or stock `trustonic.rc` |
| `userspace/bin/omamobile-foulu-chroot` | Private mount/PID namespace chroot runner; `check [stage]`, `preflight` (once-per-boot token), `start [tee|hal|bridge]` |
| `userspace/bin/omamobile-foulu-init` | Inner PID-namespace init for the runner (chroot + namespace procfs with `/proc/sys` read-only/sysrq masked + user namespace uid 65534 mapping + capability drop + vendor supervision) |
| `userspace/bin/omamobile-foulu-bridge` | Host daemon: `--backend hal` relays to the chroot HAL helper (`userspace/HAL-PROTOCOL.md`); `--backend mock` only with `--test` |
| `userspace/validate.sh` | Offline test suite (run on host before/after any change) |

## Kernel prerequisites (gate T0/T1/F0)

The mainline `mt6878-motorola-oulu.dts` keeps `mobicore`, `spi1`,
`jiiov_tee` (`fingerprint@1`) and `fingerprint_goodix` disabled by default.
The kernel changes for this task are on branch `omamobile-oulu-fpfix`
(`af83ba81d` Goodix `GF_IOC_INIT`/`GET_FW_INFO` stock ABI,
`93e0a95f2` JIIOV stock `0x61xx` ioctl aliases). Merge/cherry-pick them into
the integration kernel and build images before running F0/FP3; T0/T1 do not
need those fingerprint commits. Enable one DT overlay/change per boot:
`&mobicore { status = "okay"; };` for T1/T2, and `&spi1` + one sensor node
for F0. Never enable both sensor nodes.

## Sequence

### T0 — read-only FF-A bus (no `/mobicore`, no daemon)

Boot Omarchy with the `mobicore` DT node still `disabled` and
`kinibi-mobicore` not loaded. Over SSH:

```sh
ssh "$PHONE" 'python3 /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover --gate t0 --json'
ssh "$PHONE" 'dmesg | grep -iE "arm-ffa|ffa|kinibi|mobicore"'
ssh "$PHONE" 'ls -l /sys/bus/arm_ffa/devices/'
# (older kernels may expose /sys/bus/ffa instead; discover checks both)
# or the installed wrapper:
# ssh "$PHONE" 'bash /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate --stage t0'
```

Pass: `/sys/bus/arm_ffa` (or `/sys/bus/ffa`) present with at least one
partition; no secure fault, hang or reset. Likely the Kinibi partition is
`partition_id=0xc000` (`0x8001` window is also possible); on FF-A 1.0 the
`uuid` may read all-zero until a driver matches, which `discover` reports as
a warning, not a failure. Record `discover --gate t0 --json`.

Stop: secure fault, FF-A error storm, hang, unexpected reboot. Roll back:
power off/reboot to stock slot A; keep `/mobicore` disabled/blacklisted.

### T1 — Kinibi probe only (no daemon, no TA)

Enable the `mobicore` overlay (`trustonic,mobicore`, `trustonic,real-drv=<1>`,
GIC_SPI 112; DT node `okay`) and load the module under a log stream/watchdog
over SSH:

```sh
ssh "$PHONE" 'dmesg -w' &        # log stream in another terminal
ssh "$PHONE" 'modprobe kinibi-mobicore && \
  python3 /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover --gate t1 --json'
# or: ssh "$PHONE" 'bash /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate --stage t1'
```

Expected log evidence (from the kernel `kinibi-mobicore` driver):

- `MobiCore Kinibi-FFA-A-600a-V...` and
  `MobiCore mcDrvModuleApi version is 10.0`;
- `init FFA protocol` / `bound FFA partition 0xc000 (SMC32 direct messages)`;
- TEE version block (`product_id` Kinibi-FFA..., `version_mci = 0x00020000`,
  `version_nwd = 0x000a0000`);
- `ready: /dev/mobicore, /dev/mobicore-user`; nodes exist root-only;
- IRQ 144 requested (`/proc/interrupts` should show the mobicore line).

Clean-unload check (no daemon open): `ssh "$PHONE" 'rmmod kinibi-mobicore'`
removes nodes/debugfs and frees IRQ. Do **not** start `mcDriverDaemon` yet.

Stop: any FF-A timeout/secure fault, 30 s TEE-init timeout, hang. Rollback:
power off, remove overlay/blacklist module, reboot stock slot A.

### T2 — admin GET_INFO + TEE version (explicit guarded probe)

Only after T1 passed, with **no** `mcDriverDaemon` running and root over SSH.
Both `omamobile-foulu-discover --gate t2` and `--stage t2` re-check root,
identity and all T1 prerequisites before opening `/dev/mobicore`; the wrapper
runs the T1 gate explicitly first:

```sh
ssh "$PHONE" 'python3 /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover \
  --gate t2 --tee-ioctl --json'
# or: ssh "$PHONE" 'bash /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate --stage t2 --allow-tee-ioctl'
```

This opens `/dev/mobicore` once (exclusive admin fd; triggers
`mobicore_start()` and attaches the TEE) for `MC_ADMIN_IO_GET_INFO` and
opens `/dev/mobicore-user` for `MC_IO_VERSION` only. It creates no TA
session and writes no storage. Pass: admin `drv_version=10.0` and TEE
`version_mci=2.0`, `version_nwd=10.0`, non-empty product id; no crash/hang.

Stop: `EFAULT`/`EPIPE`/wrong version/secure fault. Close fd/reboot; do not
proceed to FP2 in the same boot if any anomaly appeared. Prefer a fresh boot
before FP2 so the TEE start is clean.

### F0 — sensor board control, no TEE/TA (one sensor node only)

Enable `&spi1` + `jiiov_tee` only (or `fingerprint_goodix` only, never
both). Load `jiiov-fp` (or `goodix-fp`) under log stream/watchdog. Over SSH
with the `omamobile-oulu-fpfix` kernel (stock 0x61xx aliases for JIIOV, fixed
Goodix ABI):

```sh
ssh "$PHONE" 'modprobe jiiov-fp && \
  python3 /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover --gate sensor --json'
# or: ssh "$PHONE" 'bash /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate --stage sensor'
# optional guarded diagnostic (opens /dev/jiiov_fp => powers sensor, then
# GET_STATUS, then close => powers off; announce and arm watchdog):
ssh "$PHONE" 'python3 /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover --open-sensor --json'
```

Pass: exactly one of `/dev/jiiov_fp` or `/dev/goodix_fp`, bound driver
(JIIOV `/sys/bus/spi/drivers/jiiov-fp/`, Goodix
`/sys/bus/platform/drivers/goodix-fp/`), VFP regulator present
(`mt6369_vfp`); probe log shows `irq 8, supply switched, netlink 30, spi
8000000 Hz` (Goodix: `netlink 30`); open/status/close shows powered toggles
and no SPI/IRQ storm. Do not issue raw SPI writes to guess commands.
Experimental Goodix `GF_IOC_INIT` is not used by the readonly probe; its
1-byte ABI mismatch is fixed on `omamobile-oulu-fpfix` (`af83ba81d`), but
Goodix remains the hardware-gated alternate (FP9/G0).

Stop: regulator fault, IRQ storm, SPI timeout/hang, no VFP. Rollback:
unbind/blacklist, disable overlay, reboot.

### FP2 — private chroot, mcDriverDaemon (high risk; attended only)

Preconditions: backups/checksums verified; `discover --gate t0/t1` pass and
F0 completed; owner-staged vendor closure at
`/usr/lib/omamobile-fingerprint-oulu/root` outside the repo verified with
`tools/chroot_closure_check.py` (see `CHROOT-HAL-CLOSURE.md`); private
`/var/lib/omamobile-fp-oulu/persist/mcRegistry` copy from the **read-only
backup** (never live partition); `$STATE/data` created; `$STATE/tee-args`
generated; opt-in marker `/etc/omamobile/fp-oulu-enable` created by a human;
no block devices exposed. Do not start the stack in the same boot as T2 if
any anomaly appeared.

```sh
# metadata-only checks (never commit blobs/results); installed copies live
# under /usr/share/omamobile/device-oulu/fingerprint-tools/ on the phone.
python3 packages/omamobile-device-oulu/fingerprint/tools/mclf_inspect.py --summary \
  /path/to/owner-staged/mcRegistry
python3 packages/omamobile-device-oulu/fingerprint/tools/chroot_closure_check.py \
  --root /usr/lib/omamobile-fingerprint-oulu/root --vendor jiiov \
  --state /var/lib/omamobile-fp-oulu --marker /etc/omamobile/fp-oulu-enable
python3 packages/omamobile-device-oulu/fingerprint/tools/tee_args_gen.py \
  --stock-rc /path/to/owner-staged/trustonic.rc \
  > /var/lib/omamobile-fp-oulu/tee-args
# or (13 .drbin present in vendor_a):
#   tee_args_gen.py --registry-dir .../mcRegistry \
#     --chroot-dir /mnt/vendor/persist/mcRegistry > .../tee-args
sudo install -d -m 0700 /var/lib/omamobile-fp-oulu
sudo chmod 0600 /var/lib/omamobile-fp-oulu/tee-args
sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot check
sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable check
# or over SSH: ssh "$PHONE" 'bash /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-validate --stage prep'
```

Notes from offline evidence: stock `trustonic.rc` lists 33 `-r` paths, but
only 9 of those basenames exist in the 36-file `/vendor/app/mcRegistry`
extract (13 `.drbin` files total; 4 are not named in the stock rc; e.g.
`031c` DrSpi and `0507` DrGoodixUtils are present and named). Missing `-r`
paths are logged and ignored by the daemon; `--stock-rc` mirrors stock
exactly, `--registry-dir` lists present `.drbin`s. Verify whether the
JiiOV TA needs any missing driver from `/system/app/mcRegistry` (e.g.
`03030000...drbin` anc_dr) before claiming TA bring-up.

Start only with a human, log stream and watchdog:

```sh
sudo systemctl start omamobile-fp-oulu   # only after install + check; not enabled/started by default
# or: sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot start bridge
# to enable for the NEXT boot only (never starts now, refuses unless check passes):
# sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable enable
```

The runner refuses a second start in the same boot, binds only the vendor
image (ro), private `mcRegistry`/data dirs and the required `/dev` nodes,
and stops bridge → HAL helper → daemon in order. Expect `mcDriverDaemon`
version 10.0, period version, driver load/ignore lines, `TEE is ready`,
`ro.vendor.trustonic.ready` (property shim [U]) and no RPMB/storage error.
A clean `check bridge`, `omamobile-foulu-enable check`, or
`--stage hal|bridge` is **expected to fail today** until the owner-built
helper/property shim exists (`HAL-PROTOCOL.md`, `CHROOT-HAL-CLOSURE.md`).
The default `check`/`preflight` (and `start tee`) still work without the
helper for FP2. `omamobile-foulu-enable disable` is reversible and never
stops a running stack for you; the unit has no automatic restart.

Stop on ANY RPMB/storage error, format prompt, secure fault, daemon crash
or hang: stop service/unit (or SIGTERM runner), power off, reboot, verify
backups and stock slot A. Do not retry the same boot, never format/recreate
TEE storage, never remove/clear `persist`. Discard the RAM copy on reboot;
keep the unit masked until root cause is fixed.

### FP3+ — HAL helper, bridge, enroll/verify/unlock

Blocked until the owner-built bionic HAL helper (plus property shim and
chroot filesystem/stub decisions in `CHROOT-HAL-CLOSURE.md`) exists;
protocol is frozen in `userspace/HAL-PROTOCOL.md` and host relay is
offline-tested against the test-only stub. With the `omamobile-oulu-fpfix`
kernel the vendor `/dev/jiiov_fp` stock `0x61xx` ioctl calls are handled by
mainline `jiiov-fp` directly, so no ioctl LD_PRELOAD shim is needed for the
normal board-control path; the property/touchpanel shims and the
service-vs-helper binder decision remain owner-side. Once staged,
`systemctl start omamobile-fp-oulu` starts HAL + bridge; verify with
`sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-ctl STATUS` /
`LIST` (root-only socket), one test finger enroll, wrong finger, PIN
fallback, no raw images/templates in logs/files. Then follow FP4–FP8 in
`USERSPACE-PLAN.md` (fprintd enrollment, lock/unlock, suspend/resume,
failure recovery, sudo/polkit PAM helper) and FP9 only on a confirmed
Goodix-fitted SKU.

## Evidence to record per gate

Date, kernel release (`uname -r`), gate ID, command, `--json` output of
`omamobile-foulu-discover`, filtered dmesg lines (no serial/IMEI/tokens),
and pass/fail/stop outcome. Keep raw evidence outside the repository.
