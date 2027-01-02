<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-x00qd

Device support package for the ASUS Zenfone 5 ZE620KL (`x00qd`, Qualcomm Snapdragon 636 / SDM636, single-slot eMMC).

## What this package installs

- **Storage isolation guard** (`10-omamobile-storage.rules`): defense-in-depth udev rule marking any `mmcblk*` device read-only (`blockdev --setro`), `MODE="0000"`, and `UDISKS_IGNORE=1`. The RAM-only kernel also keeps `CONFIG_MMC=n` and both SDHC DT nodes disabled.
- **USB networking continuity** (`20-usb-gadget.network`, `10-omamobile-usb.conf`): keeps `usb0` (`172.16.42.1/24`) managed by `systemd-networkd` and unmanaged by NetworkManager.
- **Native MIPI DSI + Adreno 509 GPU setup** (`x00qd-display-init`, `x00qd-display-init.service`, `10-x00qd-display.conf`, `70-omamobile-x00qd-gpu.rules`, `hypr/device.lua`, `20-omamobile-x00qd.conf`): loads `panel-asus-x00qd-r63350-tm` and `msm` before SDDM when owner-staged GPU firmware is present (falling back cleanly to `simpledrm` otherwise), writes runtime DRM overrides under `/run/environment.d/` (leaving `/etc` untouched), sets the Adreno 509 devfreq floor (`266–430 MHz`), and configures the mobile Hyprland profile (`scale: 2`, direct scanout, no blur/shadow/animations).
- **WCN3990 Wi-Fi in volatile RAM** (`x00qd-wifi-init`, `x00qd-wifi-init.service`, `rmtfs.service.d/10-omamobile-x00qd.conf`, `20-x00qd-wifi.conf`): depends on the shared `qrtr`, `rmtfs`, `tqftpserv`, and `pd-mapper` packages, gates `rmtfs.service` on staged read-only RAM EFS shadows (`/var/lib/rmtfs/modemst1`) with `-r -v -P -o /var/lib/rmtfs`, and brings up `wlan0` (`ath10k_snoc`) only when owner-staged radio firmware and read-only RAM EFS shadows (`modemst1`, `modemst2`, `fsg`, `fsc`) are present in volatile RAM. Disables Wi-Fi power save while keeping NetworkManager's default scan MAC randomization enabled and leaving the regulatory domain to the system.
- **Firmware-dependent module gating** (`omamobile-x00qd.conf`): keeps `msm` and `ath10k_snoc` out of early udev auto-loading so `x00qd-display-init` and `x00qd-wifi-init` start them in order once staged firmware is ready. Validated drivers (`edt_ft5x06`, `qcom-wled`, `qcom_fg`, `qcom_pmi8998_charger`, `qcom-spmi-rradc`) load normally.
- **Power, memory, and console defaults** (`10-omamobile-power-key.conf`, `10-omamobile.conf`, `10-x00qd-lz4.conf`, `20-x00qd-quiet.conf`): ignores short Power-key shutdown, restricts sleep to `s2idle` without hibernation, enables LZ4 zram swap, and lowers console log noise.
- **Diagnostic helper** (`omamobile-x00qd-diag`): read-only summary of DRM, backlight, input, I2C, power supply, USB network, storage isolation, and loaded modules.
- **Device descriptor and repo mirrorlist** (`/usr/share/omamobile/device.conf`, `/etc/pacman.d/omamobile-mirrorlist`).

## Known issue: `diag-router` (QRTR service 4097) for Wi-Fi stability

On the SDM636, WCN3990 Wi-Fi (`ath10k_snoc`) runs inside the on-SoC MPSS modem (`4080000.remoteproc`). After MPSS boots, its internal `diag` task expects a Qualcomm DIAG router on QRTR service `4097`. Without `/usr/bin/diag-router`, the MPSS watchdog (`dog_hb`) triggers `Task starvation: diag` after ~120 seconds and crashes/restarts the modem, dropping `wlan0` every two minutes.

This package intentionally does **not** ship a `diag-router.service` unit yet because `diag-router` is being packaged separately from upstream [`linux-msm/diag`](https://github.com/linux-msm/diag) (BSD-3-Clause). Until that package lands:

- `x00qd-wifi-init` automatically starts `diag-router.service` if both `/usr/bin/diag-router` and `diag-router.service` are installed, and logs a notice otherwise.
- To work around the 120-second MPSS reset manually today, build `diag-router` from `https://github.com/linux-msm/diag` (`make prefix=/usr diag-router`, linking `libqrtr` and `libudev`), install it to `/usr/bin/diag-router`, and run it (or provide a `diag-router.service` unit) before `x00qd-wifi-init` starts `4080000.remoteproc`.

## Mesa note for X00QD

`packages/mesa` in Omamobile builds only `panfrost` + `llvmpipe` (omitting `freedreno`). When running `tools/build-rootfs` for `x00qd`, pass:

```bash
DEVICE=x00qd tools/build-rootfs --local x00qd \
  --allow-missing "mesa vulkan-panfrost libcamera libcamera-ipa gst-plugin-libcamera"
```

so Arch Linux ARM's standard `mesa` (with `freedreno` for Adreno 509) is installed.
