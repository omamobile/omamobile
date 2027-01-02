<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-gta4xlveu

Omamobile support for the Samsung Galaxy Tab S6 Lite 2022 Wi-Fi (SM-P613 /
`gta4xlveu`, Qualcomm SM7125).

This package holds settings and scripts only; it ships no firmware, keys or
calibration. The board device tree and drivers are in `linux-omamobile`; the
S Pen and front camera nodes still need to move from bring-up modules into the
device tree, and are not loaded by this package yet.

| Path | Installs to | What it does |
| --- | --- | --- |
| `bin/omamobile-gta4xlveu-storage-guard` + `vendor/systemd/system/omamobile-gta4xlveu-storage-guard.service` | `/usr/lib/omamobile`, `/usr/lib/systemd/system` (enabled in `sysinit.target.wants`) | Keeps every internal partition except `userdata` read-only, removes the whole-disk node of the userdata LUN and exits non-zero (rebooting to recovery) if the layout or permissions change |
| `bin/omamobile-gta4xlveu-usb` + `vendor/systemd/system/omamobile-gta4xlveu-usb.service` | `/usr/lib/omamobile`, `/usr/lib/systemd/system` (enabled) | Configures the USB NCM gadget for SSH from a computer (`172.16.42.1/24`) |
| `bin/omamobile-gta4xlveu-usb-keepalive` + `vendor/systemd/system/omamobile-gta4xlveu-usb-keepalive.service` | `/usr/lib/omamobile`, `/usr/lib/systemd/system` (enabled) | Sends small packets only while a computer is attached to slow the idle USB link drop |
| `bin/omamobile-gta4xlveu-boot-ok` + `vendor/systemd/system/omamobile-gta4xlveu-boot-ok.service` | `/usr/lib/omamobile`, `/usr/lib/systemd/system` (enabled) | Removes the boot-pending marker once login, SSH, USB and the storage guard are up |
| `bin/omamobile-gta4xlveu-bt-address` + `vendor/udev/rules.d/60-gta4xlveu-bluetooth.rules` + `vendor/systemd/system/omamobile-gta4xlveu-bt-address.service` | `/usr/lib/omamobile`, `/usr/lib/udev/rules.d`, `/usr/lib/systemd/system` | Reads the tablet own Bluetooth address from EFS read-only, keeps it in a root-only file and programs `hci0` with it |
| `bin/omamobile-gta4xlveu-radio-check` + `vendor/systemd/system/rmtfs.service.d/10-gta4xlveu.conf` | `/usr/lib/omamobile`, `/usr/lib/systemd/system` | Preflight for Wi-Fi/modem firmware and read-only modem partitions; the rmtfs drop-in starts the SoC MPSS remoteproc and keeps modem writes in RAM (`-r`) |
| `vendor/udev/rules.d/10-omamobile-storage.rules` | `/usr/lib/udev/rules.d` | Continues the initramfs storage guard in userspace: adds partition labels, hides non-`userdata` internal partitions from automounters |
| `vendor/systemd/network/10-gta4xlveu-usb.network`, `vendor/NetworkManager/conf.d/10-omamobile-usb.conf` | `/usr/lib/systemd/network`, `/usr/lib/NetworkManager/conf.d` | Keeps the USB link configured and NetworkManager off it |
| `vendor/systemd/logind.conf.d/10-gta4xlveu-power.conf`, `vendor/systemd/sleep.conf.d/10-gta4xlveu-no-suspend.conf` | `/usr/lib/systemd` | Power-key behaviour and suspends kept off until suspend is verified on this tablet |
| `ucm2/conf.d/sm8250/Galaxy Tab S6 Lite.conf`, `ucm2/Samsung/gta4xlve/HiFi.conf` | `/usr/share/alsa/ucm2` | ALSA UCM2 profile for the tablet speakers and main microphone |
| `vendor/wireplumber/50-gta4xlveu-speaker.conf`, `vendor/wireplumber/51-gta4xlveu-bluetooth.conf` | `/usr/share/wireplumber/wireplumber.conf.d` | Forces 16-bit speaker samples and keeps the tablet from acting as a Bluetooth speaker or headset |
| `hypr/device.lua` | `/usr/share/omamobile/hypr/device.lua` | Loaded last by the shell phone profile: no blur or shadows on the Adreno 618 |
| `device.conf` | `/usr/share/omamobile/device.conf` | The same RAM-only descriptor as `device/gta4xlveu/device.conf` |

Services are enabled with vendor `*.wants` links on install. `./install DESTDIR`
stages everything and `test/all` runs the offline staging tests.

Proprietary firmware (Wi-Fi/Bluetooth WCN3990, audio and battery calibration,
GPU firmware) comes from the owner own stock firmware/partition and is never
shipped in this package. Design, trial order and open questions:
`device/gta4xlveu/PORT-PLAN.md` and `device/gta4xlveu/NOTES.md`.

Licence: MIT.
