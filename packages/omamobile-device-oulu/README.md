<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-oulu

**Status: 0.2.4-4 — base userspace package for the Moto Edge 2025 (`oulu`,
XT2519V, MediaTek `MT6878`).** Everything here is installed **not enabled**
except the read-only first-boot Wi-Fi NVRAM extraction oneshot
(`omamobile-oulu-wifi-nvram.service`): no boot files, storage writer, slot
marker, active bring-up modprobe blacklist, vendor blob or calibration data
is in the package. The oneshot reads the phone's own `nvram` partition
read-only (sysfs `ro=1` required), extracts the allowlisted
`nvdata/APCFG/APRDEB/WIFI` record to
`/usr/lib/firmware/updates/mediatek/mt6878-wifi-nvram.bin` (deriving a
locally-administered MAC when the stock record's MAC is empty), and never
writes nvram/NV/calibration partitions. Device notes, verified results and
gaps are in [`device/oulu/NOTES.md`](../../device/oulu/NOTES.md); the
fresh-clone build/install flow is in
[`device/oulu/INSTALL.md`](../../device/oulu/INSTALL.md).

## Installed contents

| Source tree in package | Installed paths | Notes |
| --- | --- | --- |
| `device.conf`, `etc/omamobile-mirrorlist`, `LICENSE`, `version` | `/usr/share/omamobile/device.conf`, `/etc/pacman.d/omamobile-mirrorlist`, `/usr/share/licenses/omamobile-device-oulu/LICENSE`, `/usr/share/omamobile/device-oulu/version` | Descriptor (`mtk-lk`, approved `UFS_RW="boot_b init_boot_b vendor_boot_b userdata"`, `INITRAMFS_ROOT_LABEL=omamobile-root`), `[omamobile]` channel, MIT licence, 0.2.4 |
| `userspace/` | `/usr/bin/omamobile-oulu-*`, `/usr/lib/udev/rules.d/*`, `/usr/lib/systemd/{system,user,network,*.conf.d}`, `/usr/lib/NetworkManager/conf.d/*`, `/etc/ssh/sshd_config.d/05-omamobile-oulu.conf`, `/etc/geoclue/conf.d/95-omamobile-oulu.conf`, `/etc/sysconfig/gpsd` (read by `gpsd.service` after the gpsd package's `/etc/default/gpsd`), `/usr/lib/UPower/UPower.conf.d/50-omamobile-critical.conf`, `/usr/share/alsa/ucm2/...`, `/usr/share/wireplumber/wireplumber.conf.d/{50-omamobile-oulu-audio,51-omamobile-oulu-defaults}.conf`, `/usr/share/pipewire/pipewire.conf.d/60-omamobile-oulu-loudness.conf`, `/usr/share/uwsm/env.d/20-omamobile-oulu-graphics`, `/usr/share/omamobile/hypr/device.lua`, `/usr/share/omamobile/device-oulu/{firmware.map,bringup-modprobe.conf}`, `/usr/bin/omamobile-oulu-wifi-nvram`, `/usr/lib/systemd/system/omamobile-oulu-wifi-nvram.service` (enabled oneshot: read-only first-boot Wi-Fi NVRAM extraction), `/usr/share/doc/omamobile-device-oulu/waydroid-NOTES.md` | Boot/display/touch, Wi-Fi/Bluetooth, audio/UCM/WirePlumber/PipeWire, autorotate/SAR, charge policy, storage guard desktop rule, graphics environment, firmware staging map and Waydroid notes. The bring-up modprobe blacklists stay a template under `/usr/share/omamobile/device-oulu/`. |

Camera, modem, fingerprint and NPU userspace (helpers, tuning files,
protocol tools and docs) are split into separate follow-up pull requests and
are not installed by this base package.

## Deliberately absent

- No boot-image hook, `omamobile-boot-update`, slot marker, `devinfo`/GPT
  writer, or `OMAMOBILE_BOOT_FILES` (`mtk-lk` is images-only in `device.conf`).
- No services enabled except the read-only Wi-Fi NVRAM extraction oneshot
  (`omamobile-oulu-wifi-nvram.service`, `RemainAfterExit=yes`: `active` after
  extraction, `inactive` when skipped because a firmware file was already
  staged); every other systemd unit is installed not enabled and gated on
  the feature being verified on the phone. The gated Bluetooth-address and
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
  package, and `omamobile-sensors` is also conflicted because it owns the
  same `omamobile-autorotate.service` user-unit path (oulu ships its own
  rotator under that name for the shell's rotation-lock tile).
  `omamobile-device-cheetah` and `omamobile-device-raven` declare only the
  `omamobile-modem-policy`/`omamobile-sitd-policy` provides, so pacman has
  no declared `omamobile-device` conflict with them; install only one
  device package per system (they share the mirrorlist file).

## Tests

`./install DESTDIR` stages the base userspace with the mapping above and
`test/all` validates syntax, staging, modes, the single enabled oneshot
symlink, inert gated udev rules, no blobs, backups, package metadata,
synthetic nvram extraction fixtures (`test/wifi-nvram`), helper safety tests
(`test/helpers`), firmware-map staging (`test/firmware-stage`) and Hyprland
helper behavior (`test/hypr-helpers.py`). Package build:
`tools/build-packages --local oulu packages/omamobile-device-oulu`.

Licence: MIT.
