<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-instantnoodle

What the OnePlus 8 (instantnoodle) needs on top of the shared packages.
The port's notes: [device/instantnoodle/NOTES.md](../../device/instantnoodle/NOTES.md).

| File | Installed as | What it does |
| --- | --- | --- |
| `udev/10-omamobile-storage.rules` | `/usr/lib/udev/rules.d/` | The storage guard after the initramfs: no `/dev/sda`, desktop tools see only `userdata`, the radio's partitions read-only |
| `bin/omamobile-bt-addr`, `systemd/omamobile-bt-addr@.service`, `udev/80-omamobile-bt-addr.rules` | `/usr/bin/`, `/usr/lib/systemd/system/`, `/usr/lib/udev/rules.d/` | A Bluetooth address of its own, made once from the machine id (`/etc/bluetooth/instantnoodle-bdaddr`): the controller comes up without one |
| `udev/20-instantnoodle-torch.rules` | `/usr/lib/udev/rules.d/` | The torch tile may switch the flash LED (`white:torch`, the name the port's kernel gives it) |
| `udev/72-instantnoodle-feedbackd.rules` | `/usr/lib/udev/rules.d/` | feedbackd drives the AW8697 vibration motor |
| `conf/20-instantnoodle-wifi-address.conf` | `/usr/lib/NetworkManager/conf.d/` | A stable Wi-Fi address per network: the chip's own has the maker's test prefix |
| `conf/20-usb-gadget.network`, `conf/10-omamobile-usb.conf` | `/usr/lib/systemd/network/`, `/usr/lib/NetworkManager/conf.d/` | The USB network, 172.16.42.1 |
| `conf/sshd-omamobile.conf`, `conf/sshd.sysusers` | `/etc/ssh/sshd_config.d/`, `/usr/lib/sysusers.d/` | SSH by key only |
| `bin/omamobile-instantnoodle-sensor-proxy`, `systemd/omamobile-instantnoodle-sensor-proxy.service` | `/usr/bin/`, `/usr/lib/systemd/system/`, enabled | `net.hadess.SensorProxy` from the kernel's IIO sensors (BMI260 accelerometer, STK3310 light) through `omamobile-sensors`' D-Bus code, for `omamobile-autorotate`. A unit of its own: `omamobile-sensor-proxy.service` requires the Pixel's `omamobile-aoc.service`, which a drop-in can't take away, so it never starts here. It is still loaded, so this one names no `BusName=` (systemd refuses a second unit with the same one). Reads only while something asks and the screen is on |
| `conf/10-instantnoodle-power-key.conf` | `/usr/lib/systemd/logind.conf.d/` | The power button is Omarchy's |
| `conf/10-instantnoodle-no-suspend.conf` | `/usr/lib/systemd/sleep.conf.d/` | No suspend until a wake has been tested |
| `ucm2/`, `wireplumber/` | `/usr/share/alsa/ucm2/`, `/usr/share/wireplumber/` | Speakers and microphones |
| `shell/bar-cutout.json` | `/usr/share/omamobile/shell/` | The status bar clear of the camera hole |
| `reboot`, `reboot-to.c` | `/usr/local/bin/` | `reboot bootloader` lands in fastboot |

No service here writes to the phone's Android partitions, and none starts
hardware beyond what the kernel does. The phone's own firmware is not in
the package (the notes' "Firmware").

`test/all` needs no phone.
