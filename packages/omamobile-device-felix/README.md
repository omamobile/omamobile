# omamobile-device-felix

Omamobile's first userspace package for the Google Pixel Fold (codename felix, Tensor G2 / gs201). It hides the Android partitions from desktop tools, holds the USB address, and gives pacman the same `[omamobile]` repository as the Pixel 7 Pro. It sets the charger's policy. It does not drive the radio or a camera, and it does not mark a boot slot successful.

| Path | Installs to | What it does |
| --- | --- | --- |
| `vendor/udev/rules.d/10-omamobile-storage.rules` | `/usr/lib/udev/rules.d` | Hides `sda` and every Android partition except `userdata` from desktop tools. Same rule as the Pixel 7 Pro. The initramfs stops its guard loop before `switch_root`; the kernel's read-only flags are what remain |
| `vendor/systemd/network/20-usb-gadget.network` | `/usr/lib/systemd/network` | Sets usb0 to 172.16.42.1/24 after handover. A replug may need a reboot: this package does not close the USB2 switch again |
| `vendor/systemd/logind.conf.d/10-omamobile-lid.conf` | `/usr/lib/systemd/logind.conf.d` | A closed fold does not suspend. The hall switch stays shut, and logind's default would suspend and retry 30s after every resume, which drops the USB gadget |
| `vendor/systemd/logind.conf.d/10-omamobile-power-key.conf` | `/usr/lib/systemd/logind.conf.d` | A short power press does not power the phone off. Same drop-in as the Pixel 7 Pro. The long press stays the PMIC reset |
| `vendor/systemd/sleep.conf.d/10-omamobile.conf` | `/usr/lib/systemd/sleep.conf.d` | Every suspend is suspend-to-idle: the kernel's default, `deep`, doesn't wake on gs201. Same file as the Pixel 7 Pro package |
| `vendor/systemd/system-sleep/omamobile-felix-nfc` | `/usr/lib/systemd/system-sleep` | Stops neard's poll loop before a sleep and starts it after the wake; polling through a sleep left the NFC interrupt firing about 10,000 times a second |
| `vendor/NetworkManager/conf.d/10-omamobile-usb.conf` | `/usr/lib/NetworkManager/conf.d` | Keeps NetworkManager off that link |
| `vendor/modprobe.d/omamobile-max77759.conf` | `/usr/lib/modprobe.d` | Keeps `tcpci_maxim` (it would take over the USB-C port used for SSH) and `gpio_max77759` from loading; both cells' gauges, the MFD core, the charger and `nvmem_max77759` (the reboot reason) load at boot. Without the board file's `pmic@66` node nothing of the PMIC binds |
| `vendor/modprobe.d/omamobile-charger.conf` | `/usr/lib/modprobe.d` | The charger's policy: a 500 mA input without a Type-C source (`default_ilim_ua`; without it the upstream driver turns charging off at probe) and stock felix's temperature bands from both cells' gauges (`temp_guard`, `guard_psy2`); the gauges load first ([BATTERY-PLAN](../../device/felix/BATTERY-PLAN.md)) |
| `vendor/modprobe.d/omamobile-display.conf` | `/usr/lib/modprobe.d` | The inner panel under `gs-decon`: brightness over DSI (`gs_dsim_cmd allow_tx`) and a screen off that masks DECON0's trigger and puts the panel to sleep (`gs_decon screen_off=2`; a kernel without the link's timers only masks the trigger). It takes effect with a kernel whose felix DTB enables the inner display ([DISPLAY-PLAN](../../device/felix/DISPLAY-PLAN.md)); the cover stays on simpledrm |
| `etc/omamobile-mirrorlist` | `/etc/pacman.d/omamobile-mirrorlist` | Where pacman finds the `[omamobile]` repository. Same file as the Pixel 7 Pro package |
| `omamobile-device-felix.install` | pacman hook | Adds `[omamobile]` to `pacman.conf` before `[omarchy]`, once. Same script as the Pixel 7 Pro package |
| `src/reboot-to.c` | `/usr/bin/reboot-to` | Reboot with a reason the bootloader understands. Same bytes as the Pixel 7 Pro package; the test checks |
| `device.conf` | `/usr/share/omamobile/device.conf` | The descriptor, the same bytes as `device/felix/device.conf` |

`./build [DIR]` compiles `reboot-to` from this directory, `./install DESTDIR [DIR]` stages the files, and `test/all` checks the two copies when it is run from the repository.

Not in this package: the boot-success marker, Wi-Fi, cameras, and the slot-B image hook. Those stay out until each one has its own runbook.
