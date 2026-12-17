<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-caiman

Omamobile's system support for the Google Pixel 9 Pro (codename caiman,
Tensor G4 / zumapro). It does for the 9 Pro what `omamobile-device-tegu`
does for the 9a: the same storage guard, USB gadget and hang-safe starters,
renamed, with caiman's own radios, panel and battery chip. Several files are
tegu's or cheetah's byte for byte, and `test/all` fails when they drift.
The kernel side (board device tree, drivers) is in linux-omamobile; the
bring-up overlays in `device/caiman/overlays` are applied by the descriptor's
`DTB_OVERLAYS` and their nodes stay disabled until a guard unit enables them.

| Path | Installs to | What it does |
| --- | --- | --- |
| `bin/omamobile-caiman-graphics-start`, `omamobile-caiman-graphics-confirm` + units, `uwsm/env.d/omamobile-caiman-graphics` | `/usr/bin`, `/usr/lib/systemd/system`, `/usr/share/uwsm/env.d` | Opt-in gs_decon display start in stages 0/1/2 with a hang marker, a session confirm that falls back to simpledrm, and the GPU (panthor) or llvmpipe session |
| `bin/omamobile-caiman-wifi-start`, `omamobile-caiman-bt-start` + units, `omamobile-bt-addr` | `/usr/bin`, `/usr/lib/systemd/system` | Wi-Fi (BCM4390 B1) and Bluetooth at boot behind hang markers, and the controller's real address from the bootloader's device tree |
| `bin/omamobile-caiman-modem-step` and the sitd drop-ins | `/usr/bin`, `/usr/lib/systemd/system/omamobile-sitd.service.d` | The modem bring-up steps the runbook runs on the phone, and the modem and sitd policy `omamobile-modem-sit` needs from a device package; sitd is retried until the CP is ONLINE |
| `bin/omamobile-caiman-charge-guard`, `charge-limit.conf` + units and udev rule | `/usr/bin`, `/usr/lib/systemd/system` | Stops charging by battery temperature, and declares the charge limit on the max77779 charger |
| `bin/omamobile-caiman-usb-rescue` + `src/caiman-tcpc-switch.c` | `/usr/bin` | Tegu's data-switch rescue for the same MAX77779 |
| `bin/omamobile-caiman-aoc-start` + unit, `vendor/modprobe.d/omamobile-caiman-aoc.conf` | `/usr/bin`, `/usr/lib/systemd/system` | Starts the AoC at boot, hang-safe, so the sensor proxy finds the sensors |
| `vendor/systemd/system-sleep/omamobile-caiman-{cpuidle,wifi,mif}`, `sleep.conf.d` | `/usr/lib/systemd/system-sleep` | Sleeps in s2idle with the deeper idle states off, unloads brcmfmac across the sleep and holds MIF low for it |
| `bin/omamobile-boot-success`, `src/omamobile-bootctl.c`, `src/reboot-to.c` | `/usr/bin` | Cheetah's: marks the booted slot successful (staged, not enabled: device/caiman/NOTES.md), and `reboot-to` |

Nothing here writes outside slot B and `userdata`, and nothing hang-prone is
enabled at boot without its marker.
