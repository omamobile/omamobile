<!-- SPDX-License-Identifier: MIT -->
# Xiaomi Poco C3 (`angelicain`): bring-up notes

Hardware: MediaTek MT6765G (Helio G35, 8x Cortex-A53) with an `MT6357` PMIC, 3 GB of RAM, 32 GB eMMC. Display: 720x1600 panel with a FocalTech FT8006S, which also does touch (SPI3; no flash, the host downloads its firmware). The backlight is set through the panel, with an enable line on GPIO 154. Sensors: Silan SC7A20 accelerometer on SPI4 and a Sensortek light and proximity chip on I2C1 (`0x47`, ID `0x5f`). Connectivity: MT6765 CONSYS Wi-Fi (`gen4m`) and Bluetooth (`btmtk`). Charger: TI BQ25601 on I2C5 (`0x6b`). Torch: Silergy SY7803 on GPIO 150 and 151. Vibrator on the MT6357's VIBR rail. No gyroscope, NFC or fingerprint reader. Xiaomi's board files also list an MT6370 sub-PMIC; none answers on this phone.

All results are from one phone. It ran crDroid 17 (Android) with the bootloader unlocked before this port, so "the phone's own" `boot`, `dtbo` and `vbmeta` below are crDroid's. The Poco C31 shares the codename and has not been tried.

Kernel: Linux 7.3.5 from [`TMartinPPC/android-kernel-mt6765-rabbitr1`, `achilles6`](https://github.com/TMartinPPC/android-kernel-mt6765-rabbitr1/tree/achilles6) (`a4376ad5c`) plus the angelicain patches ([branch](https://github.com/archisman-panigrahi/angelicain-kernel/tree/angelicain)): the board DTS, the FT8006S touch driver, an SC7A20 entry in `st_accel_spi`, and small fixes to the watchdog, the battery gauge, `gen4m` and `btmtk`. The build commands are at the top of `kernel.config`.

## What was written to the phone (CONTRIBUTING.md §3.1)

The phone has a single set of boot partitions, and there is no §3.1 entry for it. **These writes were made before one, which §3.1 doesn't allow.** All were plain `fastboot flash` commands, some run by an AI assistant at the owner's request, never by a tool from this repository:

- `recovery`, from 2026-12-11: first a copy of the phone's own recovery with root adb, then test images.
- `boot`, from 2026-12-19: test images. The phone boots from it now, in place of Android.
- `dtbo`, once on 2026-12-19: an empty overlay. The panel stayed dark, so the phone's own `dtbo` went back the same day.

This port has not written `vbmeta*`, `userdata`, the bootloader or any other partition. The phone's `vbmeta` already had verification turned off (flags 3), as crDroid installs it. `device.conf` stays `ram-only`, so no tool here can write to this phone.

**Backup:** every partition except `userdata` and `super`, 43 images with the two eMMC boot areas, each checked against a checksum taken on the phone and kept outside the repository. It was read through the recovery with root adb, so that one write to `recovery` came before it. `boot`, `dtbo` and `vbmeta*` were read again on 2026-12-19, before `boot` was replaced, because Android had been updated in between.

**Way back to Android:** hold Volume Down + Power until FASTBOOT appears, check the backed-up `boot` image against its checksum, `fastboot -s <serial> flash boot <boot.img>`, `fastboot -s <serial> reboot`. This has not been done since `boot` was replaced.

**Buttons:** Volume Down + Power reaches FASTBOOT, also from a restart loop. Volume Up + Power reaches the recovery.

## Boot chain

- LK (Xiaomi's, single slot) boots a header v2 image: page size 2048, kernel at `0x40080000`, ramdisk at `0x51b00000`, tags and DTB at `0x47880000`, command line `bootopt=64S3,32N2,64N2`.
- **`fastboot boot` is not usable.** Two images stopped at the logo, one of them the phone's own unmodified recovery, so tests ran from `recovery` and later `boot`. Android itself also stopped there now and then on this phone.
- **LK needs `dtbo`.** It takes the GPIO defaults for its own display start from that partition. With an empty overlay there it reads the wrong panel ID and logs `no lcm found`. An installer must never write `dtbo`, nor the preloader or LK: we know no way back from a damaged one.
- LK also applies that overlay to our device tree. The DTB is built without symbols, so nothing changes, and LK logs no failure.
- LK stops on an assertion when the DTB has no `mediatek,scp` node.
- **Restarts:** after a plain watchdog reset with a charger connected, LK starts its off-mode charging. The watchdog patch sets the flag that LK reads as a normal restart, behind a new DT property.
- **Only four CPUs are used** (`maxcpus=4`). CPUs 4 to 7 did not come online under the phone's own kernel, so this one has not tried them.

## 2026-12-28: what works

Kernel `7.3.5-angelicain-m7c+`, with the Arch root on the laptop, by NFS over USB. Apart from the release name it differs from `kernel.config` in one way: the eMMC was on, with #1072 applied to the initramfs.

| Area | Result |
| --- | --- |
| USB | NCM and ACM, SSH. The link stalls now and then under heavy writes, for up to minutes, and recovers by itself |
| Display | `simpledrm` on LK's framebuffer, console from 0.2 s; Omarchy's session on `llvmpipe`. No brightness control |
| Buttons | Power, Volume Up, Volume Down |
| Touch | multi-touch over the whole screen |
| eMMC | read-only with #1072: 43 partitions with the expected names, all `mmcblk*` nodes read-only, the RPMB node removed, 0 writes in the card's counters |
| Wi-Fi | WPA2, 2.4 GHz, 4.5 MB/s; connects by itself after a start; turns off and on from Omarchy. Only 2.4 GHz networks were seen in a place with many 5 GHz ones |
| Bluetooth | LE mouse, with a `btmtk` fix for the LE commands the chip reports; turns off and on from Omarchy |
| Battery | `mt6357-battery`: capacity, voltage, current, temperature. Checked only near full |
| Haptics | short pulses (100 and 300 ms) through `regulator-haptic`, felt on 2026-12-27 with an earlier build of this port |
| Torch | on and off through `gpio-leds`, with Omarchy's torch button |
| Sensors | the screen turns with the phone in all four directions; light and proximity respond |

Touch, Wi-Fi and Bluetooth need firmware from the phone's own Android images. None of it is in this repository, and neither is the calibration, which stays on the phone.

## Not working or not tried

- An Arch root on `userdata`: waits for the §3.1 entry and #1072.
- Brightness and a native display driver; the GPU (PowerVR GE8320).
- A charger driver. The BQ25601 charges with the limits LK sets.
- Speakers, microphones, Bluetooth audio, modem, GNSS, cameras.
- Suspend. The microSD slot is off on purpose.
- The initramfs's no-USB-host crash restarts the same image on this phone, so without a cable it loops. `device.conf` asks for that crash to be off during bring-up (`INITRAMFS_USB_RECOVERY=no`). `bin/omamobile` builds no initramfs for a RAM-only phone, so a hand-made one needs `/etc/omamobile-usb-recovery` holding `no`; this phone has not run that yet. A release initramfs refuses the setting, so §3.1 still asks for a decision before an install path.
