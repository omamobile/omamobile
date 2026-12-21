<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-oulu

**Status: 0.2.4-4 (2026-12-21) — offline bring-up/userspace package (oulu9 plus read-only first-boot Wi-Fi NVRAM extraction; live-verified camera tuning/start/conf + all4-v7 omacam lens table: main preview 2048x1152, UW rotation 90).** Omamobile
support for the Moto Edge 2025 (`oulu`, XT2519V, MediaTek `MT6878`).
Everything here is installed **not enabled** except the read-only first-boot
Wi-Fi NVRAM extraction oneshot (`omamobile-oulu-wifi-nvram.service`): no boot
files, storage writer, slot marker, active bring-up modprobe blacklist,
vendor blob or calibration data is in the package. The oneshot reads the
phone's own `nvram` partition read-only (sysfs `ro=1` required), extracts the
allowlisted `nvdata/APCFG/APRDEB/WIFI` record to
`/usr/lib/firmware/updates/mediatek/mt6878-wifi-nvram.bin` (deriving a
locally-administered MAC when the stock record's MAC is empty), and never
writes nvram/NV/calibration partitions. Device notes, verified results and gaps are in
[`device/oulu/NOTES.md`](../../device/oulu/NOTES.md); the fresh-clone
build/install flow is in [`device/oulu/INSTALL.md`](../../device/oulu/INSTALL.md).

## Installed contents

| Source tree in package | Installed paths | Notes |
| --- | --- | --- |
| `device.conf`, `etc/omamobile-mirrorlist`, `LICENSE`, `version` | `/usr/share/omamobile/device.conf`, `/etc/pacman.d/omamobile-mirrorlist`, `/usr/share/licenses/omamobile-device-oulu/LICENSE`, `/usr/share/omamobile/device-oulu/version` | Descriptor (`mtk-lk`, approved `UFS_RW="boot_b init_boot_b vendor_boot_b userdata"`, `INITRAMFS_ROOT_LABEL=omamobile-root`), `[omamobile]` channel, MIT licence, 0.2.4-4 |
| `userspace/` (44 files: staged oulu userspace configs/tools plus the first-boot Wi-Fi NVRAM extractor) | `/usr/bin/omamobile-oulu-*`, `/usr/lib/udev/rules.d/*`, `/usr/lib/systemd/{system,user,network,*.conf.d}`, `/usr/lib/NetworkManager/conf.d/*`, `/etc/ssh/sshd_config.d/05-omamobile-oulu.conf`, `/etc/geoclue/conf.d/95-omamobile-oulu.conf`, `/etc/sysconfig/gpsd` (read by `gpsd.service` after the gpsd package's `/etc/default/gpsd`), `/usr/lib/UPower/UPower.conf.d/50-omamobile-critical.conf`, `/usr/share/alsa/ucm2/...`, `/usr/share/wireplumber/wireplumber.conf.d/{50-omamobile-oulu-{audio,cameras},51-omamobile-oulu-defaults}.conf`, `/usr/share/pipewire/pipewire.conf.d/60-omamobile-oulu-loudness.conf`, `/usr/share/uwsm/env.d/20-omamobile-oulu-graphics`, `/usr/share/omamobile/hypr/device.lua`, `/usr/share/omamobile/device-oulu/{firmware.map,bringup-modprobe.conf}`, `/usr/bin/omamobile-oulu-wifi-nvram`, `/usr/lib/systemd/system/omamobile-oulu-wifi-nvram.service` (enabled oneshot: read-only first-boot Wi-Fi NVRAM extraction), `/usr/share/doc/omamobile-device-oulu/waydroid-NOTES.md` | Audio/UCM/WirePlumber/PipeWire, autorotate/SAR, BT address helper+udev, Wi-Fi NetworkManager, charge policy, storage guard, graphics env, firmware staging map, Waydroid notes. The bring-up modprobe blacklists stay a template under `/usr/share/omamobile/device-oulu/`. |
| `camera/` (`device/oulu/camera/userspace/` + `camera/tools/`) | `/usr/bin/omamobile-oulu-camera-{start,probe,validate,i2c-probe}`, `/usr/lib/udev/rules.d/70-omamobile-oulu-dma-heap.rules`, `/usr/lib/modprobe.d/omamobile-oulu-camera.conf`, `/usr/lib/systemd/system/omamobile-oulu-camera.{service,timer}`, `/etc/libcamera/configuration.yaml`, `/usr/share/libcamera/ipa/simple/*.yaml`, `/etc/skel/.config/omacam/lenses.toml`, `/usr/share/omamobile/device-oulu/camera-tools/*.py`, docs | TG-8; uncalibrated tuning YAMLs; the libcamera source patches live in `packages/libcamera/0058-0061-*.patch`. `50-omamobile-oulu-cameras.conf` is owned once via `userspace/camera/wireplumber/`. |
| `fingerprint/` (`device/oulu/fingerprint/userspace/` + `tools/` + docs) | `/usr/lib/omamobile-fingerprint-oulu/*` (incl. `omamobile-foulu-enable`, `omamobile-foulu-validate`), `/usr/share/omamobile/device-oulu/fingerprint-tools/{chroot_closure_check,tee_args_gen,mclf_inspect}.py`, `/usr/lib/udev/rules.d/90-omamobile-fingerprint-oulu.rules`, `/usr/lib/systemd/system/omamobile-fp-oulu.service`, `/usr/lib/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf`, `/usr/lib/systemd/system-sleep/omamobile-oulu-fprintd-resume`, `/etc/pam.d/omarchy-lock-fingerprint` (`backup=`), docs incl. closure checklist | Installed not enabled; service gated on `/etc/omamobile/fp-oulu-enable`, owner-staged `/usr/lib/omamobile-fingerprint-oulu/root`, `$STATE/tee-args`, private mcRegistry copy and `/dev/mobicore*`. `omamobile-foulu-enable` never creates the marker/never starts the stack; `omamobile-foulu-validate` + discover cover read-only T0/T1/T2/F0 gates over SSH. |
| `modem/` (`device/oulu/modem/user-tools/`) | `/usr/bin/{oulu-modemd,oulu-probe,oulu-rild}`, `/usr/lib/oulu-modem/*.py`, `/usr/share/omamobile-modem/mipc-ids.tsv`, `/usr/lib/systemd/system/omamobile-oulu-modemd.service`, `/etc/omamobile/oulu-modem.conf` (`backup=`), `/usr/lib/tmpfiles.d/omamobile-oulu-modem.conf`, `/usr/lib/udev/rules.d/77-omamobile-oulu-mm-ignore.rules`, docs | TG-9; unit gated on `/etc/omamobile/oulu-modem-enable`; RAM-only overlay, no NV/block-device access. |
| `npu/` (`device/oulu/npu/`) | `/usr/bin/{omamobile-npu-chroot,omamobile-npu-exec,omamobile-npu-stack,apu-mdw-client,mdw-proto-tool}`, `/usr/lib/omamobile-npu/{firmware-tools,runtime,user-tools}/...` (incl. `runtime/{build.sh,bionic/,native/npu-file.c,tests/npu-{stream-validate,model-tiny}.sh,tests/test-stream-validate.sh}`, `user-tools/elf-inventory.py`), docs incl. `npu-HARDWARE-BRINGUP.md` | Clean-room NPU client/proto tools compiled in `build()`; no opt-in unit installed; scripts require `/etc/omamobile/npu-enable` and `/dev/apusys`; owner-extracted vendor runtime and the static stage `npu-file` binary stay outside the repo. |

## Deliberately absent

- No boot-image hook, `omamobile-boot-update`, slot marker, `devinfo`/GPT
  writer, or `OMAMOBILE_BOOT_FILES` (`mtk-lk` is images-only in `device.conf`).
- No services enabled except the read-only Wi-Fi NVRAM extraction oneshot
  (`omamobile-oulu-wifi-nvram.service`); every other systemd unit is installed
  not enabled and gated on its own TEST-MATRIX gate.
- No vendor firmware, calibration, TA, HAL or tuning blob. Firmware is staged
  by the owner from their own stock image with
  `omamobile-oulu-firmware-stage`/`firmware.map`.
- The Pixel hardware packages (`omamobile-audio`, `omamobile-sensors`,
  `omamobile-gnss`, `omamobile-fingerprint`, `omamobile-modem`,
  `omamobile-telephony-tegu`, `omamobile-tpu`, `omamobile-speaker-tuning`)
  are not dependencies; `omamobile-device` conflicts keep them out.

## Tests

`./build` compiles the NPU tools, `./install DESTDIR [DIR]` stages everything
with the mappings from the staged trees,
and `test/all` validates syntax, staging, modes, source-tree sync, the single
enabled oneshot symlink, no blobs, backups, package metadata and synthetic
nvram extraction fixtures (`test/wifi-nvram`). Package build:
`tools/build-packages --local oulu packages/omamobile-device-oulu`.

Fingerprint docs/tools (`USERSPACE-PLAN.md`, `VALIDATION-RUNBOOK.md`, `CHROOT-HAL-CLOSURE.md`, `on-device-validate.sh`, `tools/*.py`) are installed as above.

Licence: MIT.
