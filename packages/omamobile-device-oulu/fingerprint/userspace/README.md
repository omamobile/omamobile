<!-- SPDX-License-Identifier: MIT -->
# oulu fingerprint userspace staging tree (offline bring-up artifacts)

**Status (2026-12-31): OFFLINE BRING-UP ARTIFACTS — staged by
`packages/omamobile-device-oulu` (0.2.4-7) as installed but NOT enabled; no
service is started and no opt-in marker is created.** The package conflicts
with `omamobile-sensors` and `omamobile-fingerprint` (mutually exclusive
sensor and lock PAM file, fprintd drop-in and socket owners). The host bridge implements the `hal` backend relay
and fail-closed protocol (still to be driven by an owner-built chroot HAL
helper, see `HAL-PROTOCOL.md` and `../CHROOT-HAL-CLOSURE.md`);
`omamobile-foulu-discover`, `on-device-validate.sh` and `validate.sh` cover
the read-only FF-A/Kinibi/sensor gates offline. The design, comparison with
the Pixel stack, security rules and gates are in
[`../USERSPACE-PLAN.md`](../USERSPACE-PLAN.md) and the runbook is in
[`../VALIDATION-RUNBOOK.md`](../VALIDATION-RUNBOOK.md).

This tree contains no vendor blob, TA, HAL, `mcRegistry`, firmware, template,
calibration or identifier. It follows the layout of
`packages/omamobile-fingerprint` (Pixel/Trusty) and `packages/omamobile-device-oulu/userspace/`.

## Layout (installed by `omamobile-device-oulu` 0.2.4-7)

| Path here | Installed path | Role | Gate |
| --- | --- | --- | --- |
| `bin/omamobile-foulu-chroot` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-chroot` | Runner: consent + once-per-boot guard, private mount/PID namespace chroot, ordered start/stop of `mcDriverDaemon`, vendor HAL/bridge and host bridge | FP1/FP2 |
| `bin/omamobile-foulu-init` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-init` | Inner PID-namespace init: chroots PID 1, mounts namespace procfs (`/proc/sys` read-only, `/proc/sysrq-trigger` masked), enters a user namespace mapping root to host uid/gid 65534, drops all capabilities, supervises the vendor processes | FP1/FP2 |
| `bin/omamobile-foulu-bridge` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-bridge` | Host-side daemon: line protocol for `libfprint`'s `omamobile_udfps` virtual driver; `mock` backend for offline tests only, `hal` relays to the owner-built chroot helper, `spi` is a stub | U0 (mock), FP3/FP4 (hal), FP-fallback (spi) |
| `bin/omamobile-foulu-ctl` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-ctl` | Root-only bring-up/test client for the bridge socket | U0 |
| `bin/omamobile-foulu-pam` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-pam` | Opt-in, reversible PAM stanza helper for `/etc/pam.d/sudo` and `/etc/pam.d/polkit-1` | FP8 |
| `bin/omamobile-foulu-discover` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-discover` | Read-only FF-A/Kinibi/sensor discovery and gate checker (`--gate t0|t1|t2|sensor|prep`, fixtures via `--root`); explicit guarded `--tee-ioctl`/`--open-sensor` probes only (root + identity/T1-gated for T2) | T0/T1/T2, F0 |
| `bin/omamobile-foulu-enable` | `/usr/lib/omamobile-fingerprint-oulu/omamobile-foulu-enable` | Safe opt-in service enablement helper (`status`/`check`/`enable`/`disable`); never creates the marker or starts the stack; `enable` runs `chroot check bridge` with a scrubbed environment and only enables the next boot | FP2 |
| `vendor/udev/rules.d/90-omamobile-fingerprint-oulu.rules` | `/usr/lib/udev/rules.d/` | Root-only modes on `/dev/jiiov_fp`, `/dev/goodix_fp`, `/dev/mobicore`, `/dev/mobicore-user` | FP1 |
| `vendor/systemd/system/omamobile-fp-oulu.service` | `/usr/lib/systemd/system/` | Service unit (installed **not enabled**; requires owner-staged image and consent marker) | FP2 |
| `vendor/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf` | `/usr/lib/systemd/system/fprintd.service.d/` | Points `libfprint`'s virtual device at the oulu bridge socket | FP4 |
| `vendor/systemd/system-sleep/omamobile-oulu-fprintd-resume` | `/usr/lib/systemd/system-sleep/` | Restart `fprintd` after wake; stands aside for Omarchy's own hook | FP6 |
| `vendor/pam.d/omarchy-lock-fingerprint` | `/etc/pam.d/omarchy-lock-fingerprint` | Lock screen fingerprint PAM conversation (`pam_fprintd.so`); owned as `backup` by the package | FP5 |
| `README.md` | `/usr/share/doc/omamobile-device-oulu/fingerprint/userspace/README.md` | This file (the package also stages the parent docs under `/usr/share/doc/omamobile-device-oulu/fingerprint/`) | — |
| `validate.sh`, `install-preview.sh` | not installed | Offline validation and DESTDIR preview (`validate.sh` is run by `packages/omamobile-device-oulu/test/all`) | U0 |
| `HAL-PROTOCOL.md` | `/usr/share/doc/omamobile-device-oulu/fingerprint/userspace/HAL-PROTOCOL.md` | Host bridge ↔ chroot HAL helper line protocol + derived vendor ioctl shim map; helper itself is owner-built outside the repo | FP3 |
| `tests/omamobile-foulu-hal-stub` | not installed | Test-only (`--test`) mock HAL helper for offline `--backend hal` protocol/cancel/fail-closed tests | U0 |

All files are `SPDX-License-Identifier: MIT`. The package installs these
files not enabled; `omamobile-foulu-enable enable` is the only supported way
to create the boot wants link after the safety gates pass. Owner staging
and `chroot_closure_check.py` are described in
[`../CHROOT-HAL-CLOSURE.md`](../CHROOT-HAL-CLOSURE.md) and
[`../VALIDATION-RUNBOOK.md`](../VALIDATION-RUNBOOK.md).
