<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-gta7litewifi

Omamobile system support for the Samsung Galaxy Tab A7 Lite Wi-Fi (codename `gta7litewifi`, `SM-T220`, MediaTek Helio P22T / `MT8768T` = `MT6765` + `MT6357` + `MT6370`).

| Path | Installs to | What it does |
| --- | --- | --- |
| `src/reboot-to.c` | `/usr/bin/reboot-to` | Reboot with a bootloader reason (`download`, `recovery`, etc.) |
| `bin/omamobile-setup-system` | `/usr/bin` | System setup: UTF-8 locale, timezone, NTP (Omarchy lifecycle `setup-system`) |
| `bin/omamobile-bt-addr` + `vendor/udev/rules.d/80-omamobile-bt-addr.rules` + `vendor/systemd/system/omamobile-bt-addr@.service` | `/usr/bin`, `/usr/lib/udev/rules.d`, `/usr/lib/systemd/system` | Derives a stable locally-administered Bluetooth `BD_ADDR` via `systemd-id128 machine-id --app-specific=<UUID>` and programs it onto `hciN` via `btmgmt` |
| `bin/omamobile-wifi-start` + `vendor/systemd/system/omamobile-gta7litewifi-wifi.service` | `/usr/bin`, `/usr/lib/systemd/system` (enabled by vendor wants link) | Brings up MediaTek CONSYS `gen4m` Wi-Fi (`wlan0`) at boot behind a synced hang marker (`/var/lib/omamobile/wifi-bringup-started`, retry with `--retry`) |
| `vendor/systemd/system/omamobile-gta7litewifi-cpus.service` | `/usr/lib/systemd/system` (enabled by vendor wants link) | Onlines the secondary CPU cores after early boot, sets the `schedutil` rate limit to 4 ms and enables core power-down in idle (`mt6765_mcdi`) |
| `vendor/udev/rules.d/10-omamobile-storage.rules` | `/usr/lib/udev/rules.d` | Continues the initramfs storage guard: makes `mmcblk*` whole disks, `boot0`/`boot1`, `gp0-3`, and `mmc_rpmb` mode `0000`, and hides non-`userdata` partitions from desktop automounters |
| `vendor/systemd/network/20-usb-gadget.network` | `/usr/lib/systemd/network` | Configures USB NCM gadget networking (`172.16.42.1/24`, `IgnoreCarrierLoss=yes`, `KeepConfiguration=yes`, no default route/DNS so Wi-Fi stays default) |
| `vendor/NetworkManager/conf.d/10-omamobile-usb.conf` | `/usr/lib/NetworkManager/conf.d` | Keeps NetworkManager off the `usb0` gadget link |
| `vendor/NetworkManager/conf.d/15-omamobile-gta7litewifi-wifi.conf` | `/etc/NetworkManager/conf.d` | Marks MediaTek virtual `ap*`/`p2p*` interfaces unmanaged so NetworkManager uses `wlan0` |
| `vendor/NetworkManager/conf.d/zz-omamobile-wifi-powersave.conf` | `/etc/NetworkManager/conf.d` | Keeps Wi-Fi power save disabled for `gen4m` stability |
| `vendor/systemd/logind.conf.d/10-omamobile-power-key.conf` | `/usr/lib/systemd/logind.conf.d` | Short power press opens the shell menu instead of powering off |
| `vendor/systemd/sleep.conf.d/10-omamobile.conf` | `/usr/lib/systemd/sleep.conf.d` | Keeps suspend on `s2idle` (`freeze`) while deep SPM sleep is unverified |
| `vendor/systemd/system.conf.d/10-omamobile-watchdog.conf` | `/usr/lib/systemd/system.conf.d` | Configures systemd hardware watchdog feeding |
| `uwsm/env.d/20-omamobile-gta7litewifi-graphics` | `/usr/share/uwsm/env.d` | Forces software rendering (llvmpipe, four threads) until PowerVR userspace support is available |
| `ucm2/conf.d/mt6765-mt6357/samsung-gta7litewifi.conf` + `ucm2/Samsung/gta7litewifi/HiFi.conf` | `/usr/share/alsa/ucm2` | ALSA UCM2 profile routing stereo speaker playback through `MT6357` `int_hp_buf` |
| `vendor/systemd/system-sleep/10-gta7litewifi-wifi` | `/usr/lib/systemd/system-sleep` | Wi-Fi across `s2idle`: with `/etc/omamobile/wifi-sleep-keep` present it stays associated in power-save mode; otherwise (or after one suspend that the driver refused) it powers `/dev/wmtWifi` down before suspend and reconnects on resume; also repairs a Wi-Fi function that comes back stuck |
| `vendor/systemd/system-sleep/20-gta7litewifi-usb` | `/usr/lib/systemd/system-sleep` | After resume, checks real NCM traffic to the host and soft-reconnects the UDC if the link is configured but dead |
| `wifi-watchdog/omamobile-gta7litewifi-wifi-watchdog` + `.service` + `.timer` | `/usr/bin`, `/usr/lib/systemd/system` (timer enabled by vendor wants link) | Every 30 s: when the gateway has stopped answering three checks in a row, power-cycles the WMT Wi-Fi function and reconnects (`gen4m` sometimes stays "connected" and passes nothing) |
| `bin/omamobile-gta7litewifi-sensor-proxy` + `vendor/systemd/system/omamobile-sensor-proxy.service.d/10-gta7litewifi.conf` | `/usr/bin`, `/usr/lib/systemd/system` | Serves `net.hadess.SensorProxy` from the tablet's IIO sensors (MC3419 accelerometer, TSL2540 light) through `omamobile-sensors`' D-Bus code, as a drop-in that removes the unit's AoC requirement and condition. `/etc/omamobile/accel-rotation` (0, 90, 180, 270) turns the axes |
| `bin/omamobile-gta7litewifi-autorotate` + `vendor/systemd/user/omamobile-autorotate.service.d/10-gta7litewifi.conf` | `/usr/bin`, `/usr/lib/systemd/user` | `omamobile-sensors`' rotator, except that the screen never turns while the lock screen is up or in the first 20 s of a session (the lock surface keeps its landscape height on the software renderer) |
| `bin/omamobile-gta7litewifi-autobrightness` | `/usr/bin` | Optional auto-brightness loop (TSL2540 to the MT6370 backlight). Not enabled by any unit; run it by hand |
| `bin/omamobile-gta7litewifi-charge` + `vendor/systemd/system/omamobile-gta7litewifi-charge.service` | `/usr/bin`, `/usr/lib/systemd/system` (enabled by vendor wants link) | Charging policy for the MT6370: charge only between 0 and 45 C, input limit from the Type-C source (at most 1.5 A, 500 mA when unknown), charge current 1.5 A between 15 and 45 C on a 1.5 A source and 0.9 A otherwise; leaves charging inhibited if the policy stops |
| `vendor/udev/rules.d/99-omamobile-emmc-scheduler.rules`, `vendor/tmpfiles.d/60-gta7litewifi-thp.conf`, `vendor/sysctl.d/60-omamobile-gta7litewifi.conf`, `vendor/zram-generator.conf.d/92-omamobile-gta7litewifi.conf`, `vendor/systemd/journald.conf.d/10-omamobile-gta7litewifi.conf` | `/usr/lib/udev/rules.d`, `/usr/lib/tmpfiles.d`, `/usr/lib/sysctl.d`, `/usr/lib/systemd` | Efficiency on 3 GB of RAM and eMMC: no I/O scheduler, transparent huge pages only on request, zram with lz4, a small journal, real-time tasks no longer clamping the CPU speed |
| `hypr/device.lua` | `/usr/share/omamobile/hypr/device.lua` | Loaded last by omamobile-shell's `hypr/phone.lua`: no blur, shadows or animations, direct scanout, for the software renderer |
| `vendor/ssh/05-omamobile-gta7litewifi.conf` | `/etc/ssh/sshd_config.d` | Keys only; root only from the USB cable's subnet (`172.16.42.0/24`) |
| `vendor/geoclue/95-omamobile-gta7litewifi.conf` | `/etc/geoclue/conf.d` | Disables Pixel `network-nmea` and keeps Wi-Fi location off by default (only an IP-address lookup, which sends the public address but no nearby access points); to turn Wi-Fi location on persistently across updates, add a drop-in such as `/etc/geoclue/conf.d/99-wifi-location.conf` with `[wifi]` and `enable=true` |
| `etc/omamobile-mirrorlist` | `/etc/pacman.d/omamobile-mirrorlist` | Where pacman finds the `[omamobile]` repository. Same file as the Pixel 7 Pro package |

The package also masks units that cannot work on this Wi-Fi tablet (the Pixel modem bridge, the NFC daemon and its opener, the A/B boot-success marker, the Pixel GNSS receiver units, `voxtype` and the double-tap-to-wake service) and hides the Phone and Messages launchers. `bin/omamobile-setup-system` also sets `/etc/machine-info` and a firewall that admits only SSH on the USB cable.

Note: proprietary device firmware (`WMT_SOC.cfg`, `soc1_0_*.bin`, `WIFI_RAM_CODE_soc1_0_1_1.bin`, `wifi.cfg`, `txpowerctrl.cfg`, `rgx.fw`, `aw87390_acf.bin` for the amplifiers, `Himax_mdt_firmware.bin` for the touch controller) comes from the owner's own stock `vendor` partition and is never shipped in this package.

`./build [DIR]` compiles `reboot-to`, `./install DESTDIR [DIR]` stages everything, and `test/all` runs the package staging tests.

Licence: MIT.
