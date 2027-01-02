<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-marble

Device support package for the **Xiaomi POCO F5 / Redmi Note 12 Turbo (`marble`, SM7475)** running Omamobile (Arch Linux ARM + Hyprland + Omarchy).

## What this package ships

| Files | Target | Purpose |
| --- | --- | --- |
| `reboot-to.c` | `/usr/bin/reboot-to` | Static syscall helper for ABL reboot reasons (`bootloader`, `recovery`) |
| `omamobile-setup-system` | `/usr/bin/omamobile-setup-system` | First-boot locale, timezone, and NTP setup hook |
| `10-omamobile-storage.rules` | `/usr/lib/udev/rules.d/` | Locks UFS whole-disk nodes (`sd[a-f]`) `MODE="0000"` and hides all non-`userdata` partitions from udisks2 |
| `20-usb-gadget.network`, `10-omamobile-usb.conf`, `80-marble-usb-replug.rules`, `marble-usb-replug*` | systemd-networkd, NetworkManager, udev, systemd | USB CDC NCM networking (`172.16.42.1/24`) and automatic UDC rebind after cable replug |
| `20-marble-wifi-mac.conf`, `80-omamobile-wlan-mac.rules`, `omamobile-wlan-mac*`, `zz-omamobile-wifi-powersave.conf` | NetworkManager, udev, systemd | Persistent locally-administered MAC for WCN6855 (`ath11k_pci`) and Wi-Fi powersave policy |
| `80-omamobile-bt-addr.rules`, `omamobile-bt-addr*` | udev, systemd | Persistent locally-administered public BDADDR for WCN6855 (`hci_qca`) |
| `marble-panel-on.sh`, `marble-panel-on.service`, `hypr/device.lua`, `61-marble-gpu.rules`, `90-xiaomi-marble.conf` | systemd, Hyprland, udev, environment.d | Visionox `36_0d_0b` 1080×2400 @ 120 Hz panel bring-up, Adreno 725 min OPP (`324 MHz`) and GTK4 full-redraw workaround |
| `ucm2/...`, `60-marble-speaker-dsp.conf` | ALSA UCM2, PipeWire | Stereo AW88263S speaker routing + digital headroom (`3072`) + 2nd-order excursion HPF (`220/130 Hz`), plus WCD9385 bottom microphone |
| `72-omamobile-feedbackd.rules`, `xiaomi,marble.json` | udev, feedbackd | User ACL (`uaccess`) + `FEEDBACKD_TYPE="vibra"` for `qcom-spmi-haptics` and tactile theme for PM8350B HAP520 |
| `20-marble-torch.rules` | udev | `video` group write access to `white:torch` (`pm8350c_flash`) for the Quick Settings torch tile |
| `10-marble-hexagonrpcd.conf`, `60-marble-sensors.conf`, `79-marble-iio-sensor-proxy.rules` | systemd, udev | SLPI sensor stack (`hexagonrpcd-sdsp` + `iio-sensor-proxy` accelerometer, ambient light, proximity) |
| `70-omamobile-dma-heap.rules`, `omacam-lenses.toml` | udev, `/usr/share/omamobile/device/marble/`, `/etc/skel/` | System DMA-BUF heap access (avoids 32 MiB CMA exhaustion) and rear `OV64B40` (1x) + `IMX355` (0.6x) `omacam` lens table |
| `91-marble-zram.conf`, `99-marble-vm.conf`, `zz-marble-relogin.conf`, `10-marble-no-suspend.conf`, `10-marble-no-idle.conf`, `sshd-omamobile.conf`, `omamobile-mirrorlist` | zram, sysctl, SDDM, systemd, sshd, pacman | Memory/zram tuning, single-autologin SDDM guard, suspend disabled pending SM7475 s2idle wake verification |

## Notes

- **Existing users (`omacam` lenses):** new users receive `~/.config/omacam/lenses.toml` automatically from `/etc/skel/.config/omacam/lenses.toml`. Existing users can copy it manually without touching `/home/*` as root:
  ```sh
  install -Dm644 /usr/share/omamobile/device/marble/omacam-lenses.toml ~/.config/omacam/lenses.toml
  ```
- **Speaker protection:** active closed-loop Awinic SmartK IV-sense protection on the Hexagon ADSP is not running on mainline Linux (only basic hardware OCP/OTP/UVLO and boost limits from vendor `aw88261_acf.bin` are active). `HiFi.conf` and `60-marble-speaker-dsp.conf` therefore enforce `-17.0 dB` (top) / `-15.0 dB` (bottom) static headroom plus a 2nd-order Butterworth HPF (`220 Hz` / `130 Hz`).
- **Haptics theme (`xiaomi,marble.json`):** uses upstream `feedbackd` event names (`default.json`); magnitudes (`0.6–1.0`) and durations (`15–25 ms` taps, `70/150/70 ms` notification, `180 ms` message, `1000 ms` call) were tuned empirically on the phone's 170 Hz PM8350B HAP520 LRA (`qcom,vmax-microvolt = <1450000>`, `qcom,lra-period-us = <5882>` from stock `marble_entry_17.dts`).
- **Graphics acceleration** on Adreno 725 uses Arch Linux ARM's `extra/mesa` and `extra/vulkan-freedreno` (Freedreno/Turnip).
- **Vendor firmware** (ADSP, SLPI, GPU zap shader, WCN6855 Wi-Fi/BT, AW88261 ACF, SLPI hexagonfs sensor registry) is extracted from the owner's factory image and is never shipped in this package.

## Credits

- **`omamobile-device-r8q` (Samsung Galaxy S20 FE):** package layout, `PKGBUILD` structure, and shared systemd/udev/NetworkManager/SDDM/zram/omacam-lenses templates.
- **`omamobile-device-cheetah` (Pixel 7 Pro):** synchronous `RUN+="$name"` Wi-Fi MAC udev rule pattern (`80-omamobile-wlan-mac.rules`).
- **`omamobile-device-dodge`:** `reboot-to.c` (copied verbatim).
- **`iLtanaka/marble-device-support`:** Adreno 725 GPU rule (`61-marble-gpu.rules`), GTK4 workaround (`90-xiaomi-marble.conf`), VM sysctl (`99-marble-vm.conf`), `marble-panel-on` helper/unit, SLPI sensor drop-in/rule base (`60-marble-sensors.conf`, `79-marble-iio-sensor-proxy.rules`), and base UCM2 routing and WCD9385 microphone controls (`ucm2/.../HiFi.conf`).
