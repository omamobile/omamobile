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
| `conf/zz-omamobile-wifi-powersave.conf` | `/etc/NetworkManager/conf.d/` | Wi-Fi power save on, after Omarchy's laptop default turned it off (`backup=`): 50 mA less with the screen off |
| `conf/20-usb-gadget.network`, `conf/10-omamobile-usb.conf` | `/usr/lib/systemd/network/`, `/usr/lib/NetworkManager/conf.d/` | The USB network, 172.16.42.1 |
| `conf/sshd-omamobile.conf`, `conf/sshd.sysusers` | `/etc/ssh/sshd_config.d/`, `/usr/lib/sysusers.d/` | SSH by key only |
| `bin/omamobile-instantnoodle-sensor-proxy`, `systemd/omamobile-instantnoodle-sensor-proxy.service` | `/usr/bin/`, `/usr/lib/systemd/system/`, enabled | `net.hadess.SensorProxy` from the kernel's IIO sensors (BMI260 accelerometer, STK3310 light) through `omamobile-sensors`' D-Bus code, for `omamobile-autorotate`. A unit of its own: `omamobile-sensor-proxy.service` requires the Pixel's `omamobile-aoc.service`, which a drop-in can't take away, so it never starts here. It is still loaded, so this one names no `BusName=` (systemd refuses a second unit with the same one). Reads only while something asks and the screen is on |
| `conf/10-instantnoodle-power-key.conf` | `/usr/lib/systemd/logind.conf.d/` | The power button is Omarchy's |
| `conf/10-instantnoodle-no-suspend.conf` | `/usr/lib/systemd/sleep.conf.d/` | No suspend: with the modem up it needs a patched ModemManager and NetworkManager (the notes' "Modem") |
| `ucm2/`, `wireplumber/` | `/usr/share/alsa/ucm2/`, `/usr/share/wireplumber/` | Speakers and microphones |
| `bin/omamobile-instantnoodle-modem`, `systemd/omamobile-instantnoodle-modem*.service`, `modem/` | `/usr/bin/`, `/usr/lib/systemd/system/`, `/usr/lib/omamobile/instantnoodle/` | The external modem, **off until its owner turns it on**: `omamobile-instantnoodle-modem setup`, `on`, `off`, `retry`, `status` ([the notes' "Modem"](../../device/instantnoodle/NOTES.md#modem)). `modem/` is the Galaxy S20 FE's firmware loader, crash reader and data-format helper under this phone's paths (`test/modem` compares them), and `sdx55-sim`, which selects the SIM's application before ModemManager starts |
| `conf/instantnoodle-modem-modprobe.conf`, `udev/77-instantnoodle-modem.rules`, `conf/10-instantnoodle-modem-*.conf` | `/usr/lib/modprobe.d/`, `/usr/lib/udev/rules.d/`, drop-ins of `tqftpserv` and `ModemManager` | The modem's driver doesn't load by itself; ModemManager leaves the firmware ports alone and uses the multiplexed data path |
| `pipewire/` | `/usr/share/pipewire/pipewire.conf.d/` | The speakers' filter: music in mono on the main speaker, without the bass it can't play, limited 2 dB under the amplifier's clipping; the earpiece distorts at every level and stays silent. Only in front of the speaker sink; needs `swh-plugins` |
| `shell/bar-cutout.json` | `/usr/share/omamobile/shell/` | The status bar clear of the camera hole |
| `reboot`, `reboot-to.c` | `/usr/local/bin/` | `reboot bootloader` lands in fastboot |

No service here writes to the phone's Android partitions, and only the
modem's, which are off, start hardware beyond what the kernel does. The phone's own firmware is not in
the package (the notes' "Firmware").

`test/all` and `test/modem`, which it runs, need no phone.
