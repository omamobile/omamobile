<!-- SPDX-License-Identifier: MIT -->
# Oulu fingerprint chroot / HAL helper closure checklist (owner-side)

Status (2026-12-19): **offline checklist — no vendor content is staged in this
repository and no phone/TEE/persist/RPMB operation is performed by this
checklist.** The chroot runner is `userspace/bin/omamobile-foulu-chroot`; the
host bridge protocol is `userspace/HAL-PROTOCOL.md`; gate order is in
`VALIDATION-RUNBOOK.md`.

This file defines what the **owner** must stage under
`/usr/lib/omamobile-fingerprint-oulu/root` (outside the repo, created from
the owner's own firmware extraction) and under `/var/lib/omamobile-fp-oulu`,
and what the owner-built bionic helper must provide. Nothing here is copied
into `omamobile-device-oulu` or committed.

Run the read-only metadata checker before every FP2+ attempt:

```sh
# Run the read-only metadata checker before every FP2+ attempt (repo checkout
# on the host, or the installed copy on the phone):
#   /usr/share/omamobile/device-oulu/fingerprint-tools/chroot_closure_check.py
python3 packages/omamobile-device-oulu/fingerprint/tools/chroot_closure_check.py \
  --root /usr/lib/omamobile-fingerprint-oulu/root \
  --vendor jiiov \
  --state /var/lib/omamobile-fp-oulu \
  --marker /etc/omamobile/fp-oulu-enable
# add --json for a machine-readable summary; exit 0 only when no errors.
```

It reads only file names, modes and ELF `PT_INTERP`/`DT_NEEDED` metadata;
it never prints blobs, hashes, serials, IMEI/MEID, templates or TEE data.

## 1. Hard safety gates (must remain true)

- **No vendor blob, TA, HAL, `mcRegistry`, firmware or template in git or in
  the package.** Owner staging lives outside the repo; `packages/` only ships
  the scripts/docs listed in `packages/omamobile-device-oulu/install`.
- **Never write `persist`, `mcRegistry`, RPMB, `proinfo`, `frp`, `nv*`,
  `modem*` or any block device from Linux.** The runner never binds a block
  device and never binds the phone's real `/mnt/vendor/persist` or `/data`.
  The private `$STATE/persist/mcRegistry` copy is made from a **read-only,
  checksummed off-repo backup**, never from the live partition.
- **Runner confinement:** the inner PID-namespace init chroots PID 1 into
  the private root, mounts a procfs tied to that PID namespace with
  `/proc/sys` read-only and `/proc/sysrq-trigger` masked with `/dev/null`,
  enters a user namespace mapping namespace root to host uid/gid 65534
  (falling back to a direct non-root uid/gid drop if user namespaces are
  unavailable), and drops all capabilities (and sets
  no_new_privs/root-securebits) before starting vendor processes. Inside the
  chroot `/proc/1/root` is the private root, never the host root; vendor
  processes have no global-root credentials, cannot write host sysctls or
  sysrq, cannot mknod/mount/chroot out, and `/dev/kmsg` is `/dev/null`.
- **TEE/TA risk starts at FP2/T3, not before.** T0 (FF-A bus), T1 (Kinibi
  probe, no daemon), T2 (admin/version ioctl, no TA session) and F0 (sensor
  board control, no TEE/TA) do not load TAs; FP2 starts `mcDriverDaemon` and
  may cause Trustonic SFS/STH2/RPMB traffic through `DrRpmb` even with
  `--P1` pointed at a private directory. Do not start it without explicit
  human go-ahead, verified backups, log stream and watchdog; never retry in
  the same boot; never format/reinitialize Trustonic storage.
- **Opt-in marker** `/etc/omamobile/fp-oulu-enable` is created only by a
  human after backups, and only after T0/T1/T2/F0 pass.
  `omamobile-foulu-enable` never creates/removes it and never starts the
  service. `enable` only enables the unit for the next boot; `Restart=no`
  and the runner's once-per-boot token stay in force.
- **One sensor node only:** never enable both `jiiov_tee` and
  `fingerprint_goodix` DT nodes; `/etc/omamobile/fp-oulu-vendor` selects
  `jiiov` or `goodix`.
- **No adb/fastboot in this flow.** On-device gates use SSH (or serial) only,
  on the verified XT2519V (`/proc/device-tree/model` contains `XT2519V`).

## 2. Image tree layout expected by the runner

The runner bind-mounts `$IMAGE/system` at `/system` and `$IMAGE/vendor` at
`/vendor` read-only, and binds only the single file
`$IMAGE/omamobile/omamobile-foulu-hal` into `/omamobile/omamobile-foulu-hal`.
Any helper side files must therefore live under `$IMAGE/system` or
`$IMAGE/vendor` (or be statically linked into the helper); putting extra
files in `$IMAGE/omamobile/` will **not** make them visible in the chroot.

Required common files (metadata checker errors if missing):

- [ ] `system/bin/linker64` (bionic ELF interpreter for the 64-bit vendor
      binaries; the 32-bit `anc.hal.so` variant is optional unless a 32-bit
      service is chosen — runner currently starts 64-bit paths).
- [ ] All transitive `DT_NEEDED` bionic/Android libraries resolvable under
      `system/lib64` or `vendor/lib64` (plus `*/hw` and
      `apex/com.android.runtime/lib64/bionic`). Typical base names observed:
      `libc.so`, `libm.so`, `libdl.so`, `liblog.so`, `libbase.so`,
      `libcutils.so`, `libutils.so`, `libbinder*.so`, `libhidlbase.so`,
      `libhardware.so`, `libvndksupport.so`, `libprocessgroup.so` — let
      `chroot_closure_check.py` report what is actually needed; do not guess
      or symlink host libraries.
- [ ] `vendor/bin/mcDriverDaemon` (Trustonic daemon, expects driver API 10.0;
      version 10.0 confirmed in stock strings).
- [ ] `vendor/lib64/libMcClient.so` and `vendor/lib64/libMcRegistry.so`.
- [ ] `vendor/app/mcRegistry/` with the TA/driver containers for the chosen
      vendor (see §3). Missing `-r` entries in `trustonic.rc` are logged and
      ignored by `mcDriverDaemon`, but a TA's required driver (e.g. `031c`
      DrSpi for JiiOV) must be present.
- [ ] `vendor/etc/init/trustonic.rc` staged (not executed; used by
      `tools/tee_args_gen.py --stock-rc` to generate `$STATE/tee-args`), or
      generate `tee-args` from the staged `mcRegistry` `.drbin` files.

JiiOV path (`--vendor jiiov`, shipping candidate per VINTF [I high]):

- [ ] `vendor/bin/hw/fingerprint-service-jv` (runner expects this exact path
      from `$IMAGE/vendor/bin/hw/$HAL_SERVICE`; stock file is
      `android.hardware.biometrics.fingerprint-service-jv` — stage under the
      expected name).
- [ ] `vendor/lib64/hw/anc.hal.so` and its `DT_NEEDED` libraries (in stock
      also `lib64/android.hardware.biometrics.fingerprint-V3-ndk.so`,
      `lib64/com.motorola.hardware.biometric.fingerprint-V2-ndk.so`,
      `libMcClient.so`, `libTEECommon.so` if referenced).
- [ ] `vendor/app/mcRegistry/03020000000000000000000000000000.tabin` (ANC
      TA 0302) and `.../031c0000000000000000000000000000.drbin` (DrSpi 031c).
- [ ] Check for the missing `03030000...drbin` (anc_dr) and other `-r`
      drivers in `/system/app/mcRegistry` if not in `vendor/app/mcRegistry`;
      decide from the daemon log whether 0302 needs anc_dr in addition to
      031c. `tee_args_gen.py --stock-rc` mirrors the 33 stock `-r` paths.

Goodix alternate (`--vendor goodix`, only on a confirmed GF9578-fitted unit):

- [ ] `vendor/bin/hw/fingerprint-service.goodix` (stage under expected
      runner name; stock file is
      `android.hardware.biometrics.fingerprint-service.goodix`).
- [ ] `vendor/lib64/libgf_hal.so` and `vendor/lib64/hw/fingerprint.goodix.default.so`
      (thin wrapper optional; service/libgf_hal closure required), plus their
      `DT_NEEDED` libraries.
- [ ] `vendor/app/mcRegistry/05060000000000000000000000000000.tabin` (GF_TA
      0506) and `.../05070000000000000000000000000000.drbin` (DrGoodixUtils
      0507).
- [ ] `vendor/firmware/gdx_firmware.bin` and `gdx_cfg_group.bin` for GF9578
      (note: `goodix_firmware.bin`/`goodix_cfg_group.bin` are touch-named
      lookalikes; verify against the fitted Goodix unit before using).

Owner-built HAL helper:

- [ ] `$IMAGE/omamobile/omamobile-foulu-hal` executable, bionic-linked ELF
      (64-bit), implementing `HAL-PROTOCOL.md` (`READY 1` handshake; strict
      command vocabulary; fail closed; no raw images/templates/secrets on
      the socket or in logs).
- [ ] It drives the vendor HAL either by loading the exported
      `anc.hal.so` functions directly in-process (preferred: no Android
      binder needed) or by the AIDL service path. **Open integration gap:**
      the runner currently spawns `/vendor/bin/hw/$HAL_SERVICE` as well as
      the helper, and the chroot does not bind `/dev/binder`,
      `/dev/vndbinder`, `servicemanager` or `vndservicemanager`. Decide
      before FP3: helper-in-process (and adjust runner to skip the service
      spawn) or extend the runner with binder/servicemanager. Do not silently
      add binder or block devices to the chroot.
- [ ] Property shim: `anc.hal.so` imports `property_get`/`property_set`
      (`vendor.hw.fingerprint.status`, `vendor.fingerprint.cali`,
      `vendor.anc.fingerprint.learning`, `ro.serialno`) and the service sets
      the status property. The runner creates `/dev/__omamobile_props__` but
      has no shim library; the helper must provide a stub/shim (compile into
      the helper or stage under `$IMAGE/system|vendor`) with safe dummy
      values — never expose real serials/tokens.
- [ ] Filesystem/proc paths: `/data/vendor/.fps`, `/data/vendor/jiiov`
      (under the private `$STATE/data` bind — safe owner-local writes only),
      `/proc/touchpanel/fp_enable` (absent in chroot; helper must tolerate
      open failure or stub it), `/mnt/vendor/persist/jiiov` (not bound by the
      runner; do not bind real persist — if the TA needs a path, the owner
      must decide on a private `$STATE/persist/jiiov` bind; Goodix also names
      `/mnt/vendor/persist/goodix/gf_cali_uid.so` and
      `/data/vendor/gf_data/fpdump`).
- [ ] Sensor-node compatibility: on the `omamobile-oulu-fpfix` kernel the
      mainline `jiiov-fp` accepts the stock `0x61xx` ioctl ABI directly
      (`af83ba81d` fixes Goodix `GF_IOC_INIT`; `93e0a95f2` adds JIIOV stock
      aliases), so no ioctl LD_PRELOAD shim is needed for `/dev/jiiov_fp`
      board-control calls; the property/touchpanel shims above are still
      needed. Stock sysfs attributes and netlink echo are not implemented
      in mainline; `anc.hal.so` does not reference them.

## 3. Private image and state (`/usr/lib/omamobile-fingerprint-oulu/root`, `/var/lib/omamobile-fp-oulu`)

The owner-staged image lives at `/usr/lib/omamobile-fingerprint-oulu/root`
(outside `/var/lib/omamobile-fp-oulu`); the private state live under
`/var/lib/omamobile-fp-oulu`. The runner copies/stages the TEE and sensor
device nodes inside the chroot as private sandbox-owned nodes and chowns the
private `data/` and `persist/mcRegistry/` copies to sandbox uid/gid 65534 so
the confined vendor stack can use them without host root credentials.

- [ ] `/usr/lib/omamobile-fingerprint-oulu/root/` = owner-staged image
      described in §2 (never in repo); `chroot check` requires
      `root/system` and `root/vendor`, executable `root/vendor/bin/mcDriverDaemon`,
      and `root/vendor/bin/hw/$HAL_SERVICE`;
      `chroot check hal|bridge` (and `start hal|bridge`, `enable`) also
      require the executable helper `root/omamobile/omamobile-foulu-hal`.
      Image files must be readable/executable by the sandbox id (normal
      Android 0644/0755 modes).
- [ ] `persist/mcRegistry/` — private copy from the read-only backup;
      non-empty, mode 0700 (runner chmods it), never the live partition.
- [ ] `data/` — private data dir, mode 0700; bound to `/data` in the
      chroot. Never bind the phone's real `/data`.
- [ ] `tee-args` — non-empty, mode 0600, generated by
      `tools/tee_args_gen.py` (`--stock-rc` or `--registry-dir`); contains
      `--P1 /mnt/vendor/persist/mcRegistry` (chroot path bound to the
      private copy) and `-r` driver paths under `/vendor/app/mcRegistry/...`.
- [ ] `/etc/omamobile/fp-oulu-enable` — human-created opt-in marker (root
      owned, not a symlink); absent by default.
- [ ] `/etc/omamobile/fp-oulu-vendor` — optional `jiiov` (default) or
      `goodix`; invalid values are refused by the runner.
- [ ] `/run/omamobile-fp-oulu/started` — created by the runner preflight
      (token, 0600) to enforce once-per-boot; do not create by hand or copy
      across reboots.
- [ ] `/run/omamobile-fp-oulu/sock` (root 0700, host bridge socket) and
      `/run/omamobile-fp-oulu/sock/hal` (sandbox uid 65534 0700, bind-mounted
      for the helper `hal.sock`); the host bridge verifies the helper socket
      owner (`--hal-owner-uid`).
- [ ] No block-device nodes, no `/dev/binder*`, no real persist paths are
      mounted by the runner; the private `$STATE` tree is the only writable
      persistent data visible inside the chroot.

## 4. Backups / rollback checklist before FP2 (human)

- [ ] Checksummed off-repo copies of `persist`, `modem_a/b`, `mcf_ota_a/b`,
      `nvram`, `nvcfg`, `md_sec`, `protect1/2`, `tzapp_a/b`, `frp`,
      `proinfo`, `seccfg` and stock slot-A state; verify checksums and store
      outside the repository (never print serials/IMEI/MEItokens).
- [ ] Stock slot A untouched; rollback path (reboot to stock slot A or
      stock images per restore docs) verified before starting FP2.
- [ ] Log stream (`journalctl -f`/serial) and watchdog armed; one change per
      boot; stop conditions from `VALIDATION-RUNBOOK.md` understood.
- [ ] No other host/phone process may open the device; SSH only for gates,
      no adb/fastboot.

## 5. Verification commands (offline/read-only)

```sh
# metadata closure only, no device/TEE access
python3 packages/omamobile-device-oulu/fingerprint/tools/chroot_closure_check.py \
  --root /usr/lib/omamobile-fingerprint-oulu/root --vendor jiiov \
  --state /var/lib/omamobile-fp-oulu --marker /etc/omamobile/fp-oulu-enable

# runner preconditions (read-only; must be root, check does not start anything)
sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot check

# enablement helper (status/check are read-only; enable only enables the
# next boot and refuses until check passes; disable is reversible)
sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable status
sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable check
sudo /usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable enable
```

Do not run `omamobile-foulu-enable enable` or `systemctl start
omamobile-fp-oulu` until the T0/T1/T2/F0 gates in `VALIDATION-RUNBOOK.md`
have passed and backups are verified.
