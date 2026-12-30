<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-oulu

**Status: 0.2.4-8 — userspace package for the Moto Edge 2025 (`oulu`,
XT2519V, MediaTek `MT6878`), with base, camera, modem, fingerprint and NPU
components.** Services are installed **not enabled** except the read-only
first-boot Wi-Fi NVRAM extraction oneshot
(`omamobile-oulu-wifi-nvram.service`): no boot files, storage writer, slot
marker, vendor blob or calibration data is in the package. The bring-up
modprobe blacklists stay a template under `/usr/share/omamobile/device-oulu/`;
the camera module autoload blacklist, camera udev rule, libcamera/WirePlumber
configuration, tuning YAMLs and lens table are active at install, while the
camera systemd service/timer are installed but not enabled. The oneshot reads
the phone's own `nvram` partition read-only (sysfs `ro=1` required), extracts
the allowlisted
`nvdata/APCFG/APRDEB/WIFI` record to
`/usr/lib/firmware/updates/mediatek/mt6878-wifi-nvram.bin` (deriving a
locally-administered MAC when the stock record's MAC is empty), and never
writes nvram/NV/calibration partitions. Device notes, verified results and
gaps are in [`device/oulu/NOTES.md`](../../device/oulu/NOTES.md); the
fresh-clone build/install flow is in
[`device/oulu/INSTALL.md`](../../device/oulu/INSTALL.md).

Camera bring-up requires the companion libcamera package changes at
`libcamera`/`libcamera-ipa` 0.7.2-4.25 or newer: `0059` adds the
`mtk-camsv` simple-pipeline entry, `0060` adds the S5KJNS/S5K3K1 helpers and
updates the oulu IMX896 properties on top of `0058`, `0061` takes frame-start
from the video node and `0062` prefers the system DMA heap. `PKGBUILD`
depends on `libcamera>=0.7.2-4.25` and `libcamera-ipa>=0.7.2-4.25`.
`libcamera-tools` (`cam`) and `v4l-utils` (`v4l2-ctl`, `media-ctl`) are
optional on-device tools in `optdepends`; the helpers degrade cleanly without
them and they are not pulled into the rootfs by default.

## Installed contents

| Source tree in package | Installed paths | Notes |
| --- | --- | --- |
| `device.conf`, `etc/omamobile-mirrorlist`, `LICENSE`, `LICENSE.GPL-2.0-or-later`, `version` | `/usr/share/omamobile/device.conf`, `/etc/pacman.d/omamobile-mirrorlist`, `/usr/share/licenses/omamobile-device-oulu/LICENSE`, `/usr/share/licenses/omamobile-device-oulu/LICENSE.GPL-2.0-or-later`, `/usr/share/omamobile/device-oulu/version` | Descriptor (`mtk-lk`, approved `UFS_RW="boot_b init_boot_b vendor_boot_b userdata"`, `INITRAMFS_ROOT_LABEL=omamobile-root`), `[omamobile]` channel, MIT and GPL-2.0-or-later licence texts, 0.2.4 |
| `userspace/` | `/usr/bin/omamobile-oulu-*`, `/usr/lib/udev/rules.d/*`, `/usr/lib/systemd/{system,user,network,*.conf.d}`, `/usr/lib/NetworkManager/conf.d/*`, `/etc/ssh/sshd_config.d/05-omamobile-oulu.conf`, `/etc/geoclue/conf.d/95-omamobile-oulu.conf`, `/etc/sysconfig/gpsd` (read by `gpsd.service` after the gpsd package's `/etc/default/gpsd`), `/usr/lib/UPower/UPower.conf.d/50-omamobile-critical.conf`, `/usr/share/alsa/ucm2/...`, `/usr/share/wireplumber/wireplumber.conf.d/{50-omamobile-oulu-audio,51-omamobile-oulu-defaults}.conf`, `/usr/share/pipewire/pipewire.conf.d/60-omamobile-oulu-loudness.conf`, `/usr/share/uwsm/env.d/20-omamobile-oulu-graphics`, `/usr/share/omamobile/hypr/device.lua`, `/usr/share/omamobile/device-oulu/{firmware.map,bringup-modprobe.conf}`, `/usr/bin/omamobile-oulu-wifi-nvram`, `/usr/lib/systemd/system/omamobile-oulu-wifi-nvram.service` (enabled oneshot: read-only first-boot Wi-Fi NVRAM extraction), `/usr/share/doc/omamobile-device-oulu/waydroid-NOTES.md` | Boot/display/touch, Wi-Fi/Bluetooth, audio/UCM/WirePlumber/PipeWire, autorotate/SAR, charge policy, storage guard desktop rule, graphics environment, firmware staging map and Waydroid notes. The bring-up modprobe blacklists stay a template under `/usr/share/omamobile/device-oulu/`. |
| `camera/` | `/usr/bin/omamobile-oulu-camera-{start,probe,validate,i2c-probe}`, `/usr/lib/udev/rules.d/70-omamobile-oulu-dma-heap.rules`, `/usr/lib/modprobe.d/omamobile-oulu-camera.conf`, `/usr/lib/systemd/system/omamobile-oulu-camera.{service,timer}`, `/etc/libcamera/configuration.yaml`, `/etc/libcamera/ipa/simple/imx896.yaml`, `/usr/share/libcamera/ipa/simple/{s5kjns,s5kjns-uw,s5kjn1s,s5kjn1s_uw,s5k3k1}.yaml`, `/usr/share/wireplumber/wireplumber.conf.d/50-omamobile-oulu-cameras.conf`, `/usr/share/omamobile/device-oulu/omacam-lenses.toml`, `/etc/skel/.config/omacam/lenses.toml`, `/usr/share/omamobile/device-oulu/camera-tools/*.py`, docs | Camera probe/start/validation helpers, uncalibrated tuning YAMLs, WirePlumber rules and lens table. Camera configs/udev/modprobe are active at install; the camera service/timer are installed not enabled. `imx896.yaml` is an `/etc` override (backup file) for libcamera's `/usr/share/libcamera/ipa/simple/imx896.yaml` so there is no pacman file conflict. Executable camera tools are installed 0755 (`test_tools.py` is 0644 and run with `python3`). The companion libcamera package PR carries patches `0059`–`0062` (requires `libcamera`/`libcamera-ipa` 0.7.2-4.25 or newer); base libcamera `0058` supplies the IMX896 helper/base properties and `0060` adds its oulu unit-cell/test-pattern properties. |
| `modem/` | `/usr/bin/{oulu-modemd,oulu-probe,oulu-rild}`, `/usr/lib/oulu-modem/*.py`, `/usr/share/omamobile-modem/mipc-ids.tsv`, `/usr/lib/systemd/system/omamobile-oulu-modemd.service`, `/etc/omamobile/oulu-modem.conf` (`backup=`), `/usr/lib/tmpfiles.d/omamobile-oulu-modem.conf`, `/usr/lib/udev/rules.d/77-omamobile-oulu-mm-ignore.rules`, docs | Installed not enabled; service gated on `/etc/omamobile/oulu-modem-enable`; RAM-only overlay, no NV/block-device access. The Python tools are GPL-2.0-or-later (GPL mainline/toolkit protocol references); docs and packaging are MIT. `mipc-ids.tsv` lists only the 14 IDs the tools use, described in our own words. |
| `fingerprint/` | `/usr/lib/omamobile-fingerprint-oulu/*` (incl. `omamobile-foulu-enable`, `omamobile-foulu-validate`, `omamobile-foulu-init`), `/usr/share/omamobile/device-oulu/fingerprint-tools/{chroot_closure_check,tee_args_gen,mclf_inspect}.py`, `/usr/lib/udev/rules.d/90-omamobile-fingerprint-oulu.rules`, `/usr/lib/systemd/system/omamobile-fp-oulu.service`, `/usr/lib/systemd/system/fprintd.service.d/omamobile-oulu-fprintd.conf`, `/usr/lib/systemd/system-sleep/omamobile-oulu-fprintd-resume`, `/etc/pam.d/omarchy-lock-fingerprint` (`backup=`), docs | Installed not enabled; service gated on `/etc/omamobile/fp-oulu-enable`, owner-staged `/usr/lib/omamobile-fingerprint-oulu/root`, `$STATE/tee-args`, private mcRegistry copy and `/dev/mobicore*`. `omamobile-foulu-enable` never creates the marker/never starts the stack. The package conflicts with `omamobile-fingerprint` so the Pixel and oulu PAM file/fprintd drop-in/socket owners cannot be co-installed. |
| `npu/` | `/usr/bin/{omamobile-npu-chroot,omamobile-npu-exec,omamobile-npu-stack,apu-mdw-client,mdw-proto-tool,npu-file}`, `/usr/lib/omamobile-npu/{firmware-tools,runtime,user-tools}/...`, `/usr/lib/sysusers.d/omamobile-npu.conf`, `/usr/lib/tmpfiles.d/omamobile-npu.conf`, `/usr/share/doc/omamobile-device-oulu/npu/...` | Clean-room NPU client/proto tools and static `npu-file` helper compiled in `build()`; no opt-in unit installed; scripts require `/etc/omamobile/npu-enable` and `/dev/apusys`; owner-extracted vendor runtime stays outside the repo and is staged at `/var/lib/omamobile-npu/chroot`. `systemd-sysusers` creates the unprivileged `omamobile-npu` account. Native C ABI/builder files are GPL-2.0-or-later (GPL-2.0 kernel headers), with the GPL text installed; Python/docs are MIT. |

## Deliberately absent

- No boot-image hook, `omamobile-boot-update`, slot marker, `devinfo`/GPT
  writer, or `OMAMOBILE_BOOT_FILES` (`mtk-lk` is images-only in `device.conf`).
- No services enabled except the read-only Wi-Fi NVRAM extraction oneshot
  (`omamobile-oulu-wifi-nvram.service`, `RemainAfterExit=yes`: `active` after
  extraction, `inactive` when skipped because a firmware file was already
  staged); every other systemd unit is installed not enabled. Enabling the
  camera service/timer after the camera kernel stage is verified is the
  feature gate; installed camera configs, udev rule, modprobe blacklist and
  WirePlumber rules are not conditioned on it. The gated Bluetooth-address and
  charge-limit udev activation rules (`80-omamobile-oulu-bt-addr.rules`,
  `75-omamobile-charge-limit.rules`) are installed as inert commented
  templates until TG-6/TG-7, so udev does not start their units.
- No vendor firmware, calibration, TA, HAL or tuning blob. Firmware is staged
  by the owner from their own stock image with
  `omamobile-oulu-firmware-stage`/`firmware.map`.
- The Pixel hardware packages (`omamobile-audio`, `omamobile-sensors`,
  `omamobile-gnss`, `omamobile-fingerprint`, `omamobile-modem`,
  `omamobile-telephony-tegu`, `omamobile-speaker-tuning`) are not
  dependencies and are not in `device.conf`'s `ROOTFS_PACKAGES` (empty).
  Device packages that provide `omamobile-device` conflict with this
  package, `omamobile-sensors` is also conflicted because it owns the same
  `omamobile-autorotate.service` user-unit path (oulu ships its own rotator
  under that name for the shell's rotation-lock tile), and
  `omamobile-fingerprint` is conflicted because it owns the Pixel fingerprint
  PAM file, fprintd drop-in and PAM/socket stack. `omamobile-device-cheetah`
  and `omamobile-device-raven` declare only the
  `omamobile-modem-policy`/`omamobile-sitd-policy` provides, so pacman has
  no declared `omamobile-device` conflict with them; install only one device
  package per system (they share the mirrorlist file).

## Tests

`./build BUILDDIR` compiles the clean-room NPU tools (default cache path
`${XDG_CACHE_HOME:-$HOME/.cache}/omamobile-device-oulu/build`) and
`./install DESTDIR BUILDDIR` stages the base, camera, modem, fingerprint and
NPU userspace with the mapping above; `test/all` validates syntax, staging,
modes, the single enabled oneshot symlink, inert gated udev rules, no blobs,
backups, package metadata, synthetic nvram extraction fixtures
(`test/wifi-nvram`), helper safety tests (`test/helpers`), firmware-map
staging (`test/firmware-stage`), Hyprland helper behavior
(`test/hypr-helpers.py`), the camera owner tools
(`camera/tools/test_tools.py`), modem self-tests/offline regression tests
(`modem/src/* --self-test`, `test/modem`), the fingerprint userspace offline
suite (`fingerprint/userspace/validate.sh`, run from `test/all`) and the NPU
tools/installed selftests. Package build:
`tools/build-packages --local oulu packages/omamobile-device-oulu`.

Licence: MIT, except the modem Python tools and the NPU native C ABI/builder
files which are GPL-2.0-or-later. The package ships `LICENSE` and
`LICENSE.GPL-2.0-or-later` under `/usr/share/licenses/omamobile-device-oulu/`.
