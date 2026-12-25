<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-stallion

Omamobile's system support for the Google Pixel 10a (codename stallion,
Tensor G4 / zumapro). The 10a has the Pixel 9a's SoC and almost its board
(the same stock base device trees, and the same UFS, USB, keys, MAX77779
charger, gauge and port controller, BCM4383 Wi-Fi and Bluetooth, ST54L NFC,
CS40L26 haptics, LM3644 torch and TAS2572 amplifiers at the same
device-tree paths; [NOTES](../../device/stallion/NOTES.md)), so this
package is [omamobile-device-tegu](../omamobile-device-tegu/README.md)
with the 10a's names and without what the 10a can't run yet.

**It runs on the owner's 10a** (2026-11-26 on;
[BRINGUP-M2](../../device/stallion/BRINGUP-M2.md),
[SLEEP-PLAN](../../device/stallion/SLEEP-PLAN.md),
[MODEM-PLAN](../../device/stallion/MODEM-PLAN.md)). Each start, hook and
setting below has been through at least one boot or sleep there. A few
values were measured on the Pixel 9a and kept because the part is the same:
the GPU floor and ceiling, Wi-Fi power save, and the replug rescue's
register write. Their comments say so.

| Path | Installs to | What it does |
| --- | --- | --- |
| `bin/omamobile-stallion-graphics-start` + `vendor/systemd/system/omamobile-stallion-graphics.service` + `display-manager.service.d/10-omamobile-stallion.conf` | `/usr/bin`, `/usr/lib/systemd/system` (enabled by a vendor wants link) | The 9a's hang-safe start: loads the GPU (panthor), the display controller (gs_decon), haptics (cs40l26_vibra), the torch (leds_lm3644), the battery gauge (max77779_battery), Bluetooth (hci_uart), NFC (nxp_nci_i2c) and Wi-Fi (the PCIe host, then brcmfmac, only with the board's own firmware, `updates/brcm/brcmfmac4383-pcie.google,zumapro-stallion.bin`) at boot, in that order, after writing and syncing a marker (`/var/lib/omamobile/stallion-graphics-started`). A load that returns and fails is logged and skipped; only a hang leaves the marker, and the next boot then keeps everything off until `omamobile-stallion-graphics-start --retry`. Before `gs_decon`, and only when the command line says `exynos_drm.panel_name=google-staea`, it turns `gs_dsim_cmd.allow_tx` on, so the panel's DSI commands (brightness, sleep, 120 Hz) reach the panel the kernel's `panel-google-tg4c` (`google,staea`) drives; on another panel the display stays read-only at 60 Hz. A brightness restore refused before that is run again at the end, as on the 9a. It writes `/run/omamobile-stallion-display-card` and, with the GPU up, `/run/omamobile-stallion-gpu-ready.json` |
| `uwsm/env.d/omamobile-stallion-graphics` | `/usr/share/uwsm/env.d` | The session's side: the KMS device from the card file, hardware GL when the GPU came up, llvmpipe otherwise |
| `vendor/modprobe.d/omamobile-stallion-guards.conf` | `/usr/lib/modprobe.d` | Keeps those drivers from autoloading ahead of the guard, and the modem's drivers (CPIF, its link, its SPMI bus) and GNSS drivers off: bring-up loads them by hand |
| `vendor/modprobe.d/omamobile-stallion-display.conf` | `/usr/lib/modprobe.d` | `gs_decon max_refresh=120 screen_off=2`: up to 120 Hz, and the panel asleep at screen off, as on the 9a |
| `vendor/modprobe.d/omamobile-stallion-clk-acpm.conf` | `/usr/lib/modprobe.d` | The GPU DVFS ceiling at 890 MHz, the 9a's on the same GPU |
| `vendor/modprobe.d/omamobile-stallion-aoc.conf` | `/usr/lib/modprobe.d` | Keeps Trusty, the GSA, the AoC drivers and the TAS2572 amplifiers from autoloading: only the AoC start loads them, in order |
| `bin/omamobile-stallion-aoc-start` + `vendor/systemd/system/omamobile-stallion-aoc.service` (also `omamobile-aoc.service`) | `/usr/bin`, `/usr/lib/systemd/system` (enabled by a vendor wants link) | The 9a's hang-safe AoC start: Trusty, the GSA, the AoC's drivers, the firmware (`aoc-stallion.bin`), then the amplifiers, after writing and syncing a marker (`/var/lib/omamobile/stallion-aoc-started`) that names the step. Once per boot: a second firmware load would take the running AoC down. A boot that hung there leaves the AoC off until `omamobile-stallion-aoc-start --retry`. The sensor proxy, the audio units and fingerprint order themselves after `omamobile-aoc.service` |
| `vendor/omamobile/shell-env.d/40-stallion-screen.conf` | `/usr/lib/omamobile/shell-env.d` (the shell's own environment, omamobile-omarchy patch 0034) | `OMAMOBILE_SCREEN_CORNER_RADIUS=145` and `OMAMOBILE_SCREEN_PANEL_WIDTH=1080`: how round the glass's corners are (the circle that matches stock's 196 px corner curve, in panel pixels), so the shell's dock and drawer keep the search pill's lower corners on the glass; and `OMAMOBILE_LOCK_AROUND_SENSOR=1`, so the lock lays its PIN view out around the fingerprint sensor and fits its field to the screen (omamobile-omarchy's patch 0038). Read when the shell starts, for the shell process alone |
| `src/stallion-speaker-tuning.c` + `vendor/systemd/system/omamobile-stallion-speaker-tuning.service` | `/usr/bin/stallion-speaker-tuning`, `/usr/lib/systemd/system` (a vendor wants link; the switch below) | After the AoC start, gives the AoC's speaker protection (TI's, block 16, component 29) what stock's audio HAL gives it: the owner's tuning file (`ti_sp_tuning-stallion.bin` from `tools/extract-vendor-firmware -d stallion`, never shipped), split into its two channels, stock's default calibration (5.815 and 6.88 ohm at 25 C; the factory values live in `persist`, which Linux never reads), the driver's speaker op mode and the protection's library mode. Without the file the unit is skipped and the protection runs on TI's defaults. It needs a kernel whose amplifiers send their sense data the way the AoC reads it (`ti,tx-offset`, `ti,sdout-shared`): otherwise the protection takes the speakers for hot and holds them about 22 dB down. **Opt-in, off by default:** it runs only once the owner has created `/etc/omamobile/speaker-tuning-enable`, since the calibration is stock's default coil, not the phone's own, and protection with the phone's own calibration isn't verified yet (as on the 7 Pro) |
| `bin/omamobile-stallion-trusty-start` + `vendor/systemd/system/omamobile-stallion-trusty.service` | `/usr/bin`, `/usr/lib/systemd/system` (enabled by a vendor wants link) | Trusty's four drivers for the fingerprint stack, before `omamobile-fp.service` and the AoC start, under a marker of their own (`stallion-trusty-started`), so fingerprint still comes up on a boot whose AoC start is latched off. Nothing without `omamobile-fingerprint`'s files from Google |
| `bin/omamobile-stallion-camera-start` + `omamobile-stallion-camera.service` + `.timer` | `/usr/bin`, `/usr/lib/systemd/system` (the timer enabled by a vendor wants link) | The camera drivers 40 s into the boot, hang-safe (`stallion-camera-started`): the PMIC GPIOs and the two power chips, the DC-PHY and the receivers, the sensors, then the main camera's lens controller where the device tree has its node. Nothing without the receiver's node |
| `vendor/modprobe.d/omamobile-stallion-camera.conf`, `omamobile-stallion-fingerprint.conf` | `/usr/lib/modprobe.d` | Keep the camera drivers, `goodix_fp` and `sg` from autoloading: the camera start and the fingerprint runner load them |
| `bin/omamobile-stallion-usb-rescue` + `src/stallion-tcpc-switch.c` + `vendor/systemd/system/omamobile-stallion-usb-rescue.service` | `/usr/bin`, `/usr/lib/systemd/system` (enabled by a vendor wants link) | The 9a's MAX77779 replug rescue: closes the USB data switch after a cable replug while no Type-C driver owns the chip. The helper checks the 10a's machine compatible, the chip's identity and VBUS before its one write |
| `vendor/modprobe.d/omamobile-stallion-charger.conf` | `/usr/lib/modprobe.d` | `max77779_charger temp_guard=1 follow_source=1`: stock's float voltage and temperature limits, so the battery fills to 100 %, and the input current a USB-C charger advertises instead of 500 mA |
| `bin/omamobile-stallion-charge-limit` + `vendor/udev/rules.d/75-omamobile-stallion-charger.rules` | `/usr/bin`, `/usr/lib/udev/rules.d` | `/etc/omamobile/charge-limit` as on the 9a: charging stops at the percentage and starts again 5 below |
| `bin/omamobile-bt-addr` + `omamobile-bt-addr@.service` + `80-omamobile-bt-addr.rules` | `/usr/bin`, `/usr/lib/systemd/system`, `/usr/lib/udev/rules.d` | The BCM4383's address from the bootloader's device tree; the 9a's files, byte for byte. Since 0.1.16, as on the 9a from 0.2.28, the unit starts for the controller only, not for every connection, and a controller blocked by rfkill at boot is left alone and the unit succeeds |
| `bin/omamobile-setup-system` | `/usr/bin` | Omarchy's system-setup step: locale, timezone, NTP, the sensor proxy and the NFC link opener. Not speaker protection or GNSS |
| `vendor/systemd/system-sleep/omamobile-stallion-{wifi,nfc,cpuidle}` | `/usr/lib/systemd/system-sleep` | The 9a's three sleep hooks: Wi-Fi kept or reloaded around s2idle, NFC polling stopped for the sleep, the deeper CPU idle states off for the sleep |
| `vendor/systemd/system/service.d/10-omamobile-stallion-sleep-watchdog.conf` | `/usr/lib/systemd/system` | No service watchdogs: the clock runs through a sleep on this SoC (the 9a's #765) |
| `vendor/systemd/system/omamobile-modem.service.d/10-stallion-no-start.conf` | `/usr/lib/systemd/system` | The generic modem profile never starts here |
| `bin/omamobile-stallion-modem-up`, `vendor/systemd/system/omamobile-stallion-modem-boot.service` | `/usr/bin`, `/usr/lib/systemd/system` | The modem's start, once per boot (the 9a's script: the latch, the NV checks, the sleep inhibitor, the profile as the transient unit `omamobile-stallion-modem`), and its opt-in boot unit, **not enabled** |
| `vendor/systemd/system/omamobile-stallion-modem-svc.service`, `vendor/omamobile-vendor/profiles/modem-svc.conf` | `/usr/lib/systemd/system`, `/usr/lib/omamobile-vendor/profiles` | Google's modem service platform (`shared_modem_platform`, from the owner's image: `tools/extract-vendor-chroot -p modem-svc -d stallion`) in its own vendor chroot with a private binder; the modem's start starts it before the CP boots, as stock does. It answers the CP's UE capability, property and temperature requests over `oem_ipc`, and never sees an NV partition. **Opt-in, off by default,** as on the 7 Pro (derekross/omamobile#1189): it starts only once the owner has created `/etc/omamobile/modem-svc-enable`. Without it the modem still starts, but its capability requests go unanswered and the eSIM didn't register (device/stallion/MODEM-PLAN.md, 2026-12-03): for mobile data, create the switch along with enabling the modem |
| `vendor/systemd/system/omamobile-sitd.service.d/10-device-modem.conf`, `vendor/omamobile/modem-sit.conf.d/50-stallion.conf` | `/usr/lib/systemd/system`, `/usr/lib/omamobile` | sitd needs that unit and a CP that reads ONLINE; it maps the SIM that is present onto its stack, the eSIM included (`sim_slot = auto`), and routes no call audio |
| `vendor/systemd/system/linux-modules-cleanup.service.d/10-omamobile-stallion.conf` | `/usr/lib/systemd/system` | Holds off Arch's old-module cleanup, as on the 9a |
| `vendor/systemd/system.conf.d/10-omamobile-reboot-watchdog.conf`, `sleep.conf.d/10-omamobile.conf` | `/usr/lib/systemd` | A hung shutdown resets the phone after a minute; suspend is s2idle, one state |
| `vendor/udev/rules.d/10-omamobile-storage.rules`, `20-omamobile-torch.rules`, `70-omamobile-dma-heap.rules`, `70-omamobile-stallion-gpu-floor.rules`, `72-omamobile-feedbackd.rules` | `/usr/lib/udev/rules.d` | The storage guard continued, the torch tile, the DMA-BUF heaps for libcamera, the GPU's 419 MHz floor (the 9a's), feedbackd's haptics |
| `vendor/systemd/network/20-usb-gadget.network`, `vendor/NetworkManager/conf.d/10-omamobile-usb.conf`, `etc/NetworkManager/conf.d/zz-omamobile-wifi-powersave.conf` | `/usr/lib/systemd/network`, `/usr/lib/NetworkManager/conf.d`, `/etc/NetworkManager/conf.d` | USB networking to a host, NetworkManager off that link, Wi-Fi power save on |
| `src/reboot-to.c` | `/usr/bin/reboot-to` | Reboot with a reason the bootloader understands. One source with the cheetah package |
| `device.conf`, `etc/omamobile-mirrorlist` | `/usr/share/omamobile`, `/etc/pacman.d` | The descriptor (`device/stallion/device.conf` without M1's RAM-only root lines, so the phone's boot update builds images for the Arch root) and the `[omamobile]` repository |
| `etc/upower-critical.conf` | `/etc/UPower/UPower.conf.d/50-omamobile-critical.conf` | At 3 % a clean power off, not upower's default suspend, as on the 7 Pro. Kept on upgrade if changed (`backup=`). An off 10a stays off with the cable in, so this spends none of slot B's tries ([BRINGUP-M2](../../device/stallion/BRINGUP-M2.md), 2026-11-29) |

`./build [DIR]` compiles the C tools, `./install DESTDIR [DIR]` stages
everything and enables nothing beyond its vendor wants links, and `test/all`
runs the package tests in a scratch root (`OMAMOBILE_STALLION_ROOT`), with
no phone and no hardware.

## Not in this package

- **A modem start at boot by default.** The 10a's modem is an S5400, in
  bring-up ([MODEM-PLAN](../../device/stallion/MODEM-PLAN.md)): it boots to
  ONLINE on a kernel with the modem branch and the `modem-cpif` overlay, and
  the eSIM registers and carries data (M6.1), but sleeps, calls and SMS
  are untested. The boot unit is opt-in
  (`systemctl enable omamobile-stallion-modem-boot`), there is no sleep
  declaration (so the modem's sleep inhibitor stays) and no telephony
  companion, and the generic unit never starts.
- **Fingerprint's own service**: `omamobile-fingerprint` ships and enables
  `omamobile-fp.service`; this package only loads Trusty's drivers for it
  and keeps the sensor's driver from autoloading.
- **Touch wake**: the 9a's rule is for synaptics-tcm; the FocalTech
  FT3683U's driver (`focaltech_ft3658`, autoloaded, not blacklisted) has no
  wakeup support.
- Marking the boot slot successful.

## Firmware the phone needs

Nothing here is in the package; `tools/extract-vendor-firmware -d stallion`
takes it from the owner's own factory image: the Wi-Fi set under
`brcm/brcmfmac4383-pcie.google,zumapro-stallion.*` (the board's own
calibration, so a 9a's never reaches a 10a), `brcm/BCM.google,zumapro-stallion.hcd`
(Bluetooth), the CS40L26 files (haptics), the AoC's `aoc-stallion.bin`, and
the GPU's `arm/mali/arch11.8/mali_csffw.bin`.

The speaker amplifiers' register profiles are not Google's: tas2781 asks
for `Top-tas2572RCA1.bin` and `Bottom-tas2572RCA1.bin`, and the package
links the two names (the install step, in `/usr/lib/firmware`) to
linux-firmware's pair, `ti/audio/tas257x/tas2572-1-1amp-reg.bin` for the top
amplifier and `tas2572-2-1amp-reg.bin` for the bottom one, which
`linux-firmware-ti`, a dependency, installs. The first profile takes the
left channel and the second the right (their TDM receive setting differs:
mono left, mono right), and stock has the top speaker as left. A file of
either name in `/usr/lib/firmware/updates` still wins.

Licence: MIT.
