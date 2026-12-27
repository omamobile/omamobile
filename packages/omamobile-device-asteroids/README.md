<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-asteroids

Device support package for the **Nothing Phone (3a)** (`asteroids`, Model
`A059`, Qualcomm Snapdragon 7s Gen 3 / `SM7635` / `milos`).

## What this package provides

- `reboot-to` and `reboot` wrapper: invokes `LINUX_REBOOT_CMD_RESTART2` so
  `reboot bootloader` enters Qualcomm ABL fastboot via `pmk8550` SDAM.
- USB CDC NCM networking (`172.16.42.1/24` at metric `900`, unmanaged by
  NetworkManager) and key-only `sshd`.
- UFS storage guard continuation (`10-omamobile-storage.rules`): keeps
  `/dev/sda` inaccessible (`0000`) and hides all non-`userdata` partitions on
  `sda..sdf` from `udisks`.
- Hardware rules and autoloading (`50-asteroids-modules.conf`,
  `80-asteroids-gpu.rules`, `90-asteroids-wlan-mac.rules`,
  `90-asteroids-bt-addr.rules`, `omamobile-bt-addr@.service`): Adreno 810
  devfreq capped at `1050 MHz` (avoiding the `1150 MHz` GMU/ACD throttling
  cliff), rear `white:torch` `video`-group permissions, ADSP `qcom-battmgr`
  battery/charging, WCN6750 Wi-Fi 6 (`ath11k_ahb` with deterministic
  locally-administered MAC fallback), and WCN6750 Bluetooth 5.4 (`hci_uart` /
  `btqca` with async static BD_ADDR setup).
- Qualcomm ADSP SSC sensors (`79-asteroids-iio-sensor-proxy.rules`,
  `10-asteroids-hexagonrpcd.conf`, `10-asteroids-sensors.conf`): attaches
  `hexagonrpcd` with a copy-up overlay (`-O /var/lib/hexagonrpc/asteroids`)
  against the device-local sensor tree at
  `/usr/share/qcom/milos/nothing/asteroids`, exposing accelerometer, gyroscope,
  ambient light, proximity, magnetometer, and compass through `iio-sensor-proxy`.
- Hyprland display configuration (`/usr/share/omamobile/hypr/device.lua`):
  `DSI-1` at `1080x2392@120`, scale `2.5`, `vrr = 0`.
- Adreno 810 Freedreno GMEM session environment
  (`/usr/lib/omamobile/shell-env.d/70-asteroids.conf` and
  `/usr/share/uwsm/env.d/20-omamobile-asteroids-graphics`): sets
  `FD_MESA_DEBUG=gmem` so Mesa 26.3 Freedreno a8xx does not fall back to
  broken sysmem depth-buffer clears on single-draw or low-cost GL/GLES frames
  (keeping full hardware Adreno 810 acceleration with UBWC/tiling intact).
- Guarded Qualcomm SM7635 cellular modem runtime (`asteroids-modem`,
  `omamobile-asteroids-{rmtfs,tqftpserv,modem}.service`,
  `10-asteroids-modemmanager.conf`): strictly gated on owner-staged read-only
  EFS copies under `/var/lib/omamobile/modem-efs/`, verifies live UFS NV
  partitions are `ro=1`, probes IPA v5.2 before starting MPSS with
  `recovery=disabled` (no `ExecStop`), and runs `rmtfs -r` so every modem write
  stays in RAM.
