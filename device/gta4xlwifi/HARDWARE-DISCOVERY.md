<!-- SPDX-License-Identifier: MIT -->
# `gta4xlwifi` Hardware Discovery & Subsystem Map (`2026-12-23`)

Hardware facts collected from Stage 0 read-only adb captures on a retail
Samsung Galaxy Tab S6 Lite (2020 Wi-Fi, `SM-P610`, Android 13 `P610XXS7FYD1`,
stock kernel `4.14.113-27209537`) stored privately in
`~/android/reference/gta4xlwifi-stock/` (`[V]`), plus open-source mainline
bring-up references (`[I]`, to be verified on device once unlocked and rooted).

---

## 1. Platform & Boot Chain
- **SoC `[V]`:** Samsung Exynos 9611 (`ro.arch=exynos9610`,
  `ro.board.platform=universal9611`, 4x Cortex-A73 + 4x Cortex-A53, Mali-G72 MP3).
- **RAM `[V]`:** 4 GB (`MemTotal: 3797336 kB`).
- **Storage `[V]`:** 64 GB UFS across 5 LUNs (`sda`..`sde`). Single-slot
  non-A/B partition layout (`boot` = `sda12` 59 MiB, `recovery` = `sda13`
  67.8 MiB, `dtbo` = `sda10` 8 MiB, `super` = `sda25` 6.1 GiB, `userdata` =
  `sda32` 52.2 GiB).
- **Bootloader `[V]`:** Samsung S-BOOT `P610XXS7FYD1` (Bit 7), Download Mode
  (Heimdall/Odin), no fastboot. `sys.oem_unlock_allowed=1`.
- **Mainline chain-loading `[I]`:** `S-BOOT -> uniLoader -> mainline Linux
  Image + DTB` (proven to reach `simple-framebuffer` debug shell on `SM-P610`
  in `bmk-keyeast/pmos-gta4xlwifi`).

## 2. Display, Backlight & GPU
- **Panel `[V]`:** `1200x2000`, `240 dpi`, backlight exposed at
  `/sys/class/backlight/panel`. Exact panel IC and DSI timings require stock
  `/sys/firmware/fdt` (`live.dts`) or stock GPL kernel DTS verification.
- **GPU `[I]`:** ARM Mali-G72 MP3 (Bifrost); target mainline driver is
  `panfrost` + Mesa once clocks, regulators and Mali opp tables are wired.

## 3. Input (Touchscreen, S-Pen & Keys)
- **Touchscreen `[V]`:** `sec_touchscreen` (`KEYBOARD | TOUCH | TOUCH_MT`) on
  `spi6.0` (`13900000.spi`). Exact controller IC/firmware name to be verified
  from stock `live.dts` / `dmesg`.
- **S-Pen digitizer `[V]`:** `sec_e-pen` (`KEYBOARD | TOUCH | SWITCH`) on
  `i2c-8` at address `0x56` (`11d40000.hsi2c`), paired with `wacom_hall`
  switch (`input10`).
- **Hardware keys & switches `[V]`:** `gpio_keys` (`input8`), `hall` cover
  sensor (`input9`), `Exynos9610-Audio Headset Jack` (`input7`).

## 4. Sensors
- **IMU `[V]`:** TDK InvenSense `ICM42605M` (accelerometer + gyroscope,
  6.25–200 Hz).
- **Ambient light `[V]`:** Capella `VEML3328A` (light + CCT, 5 Hz).
- **Sensor hub `[V]`:** `Scontext` / `sensorhubs` reported by Android
  `sensorservice`; SPI9 (`13940000.spi`, `spi9.0`) is present on the bus and
  needs verification in `live.dts`.

## 5. I2C / HSI2C / SPEEDY Bus Inventory (`[V]` from `/sys/bus/i2c/devices`)
| Bus | Controller | Addresses observed | Notes |
| --- | --- | --- | --- |
| `i2c-0` | `13830000.i2c` | `0x33` | TBD in `live.dts` |
| `i2c-1` | `13840000.i2c` | `0x25`, `0x49`, `0x71` | `[I]` SM5713 MUIC / charger / fuel-gauge |
| `i2c-3` | `13860000.i2c` | `0x56` | TBD in `live.dts` |
| `i2c-5` | `13880000.i2c` | `0x20` | TBD in `live.dts` |
| `i2c-6` | `13890000.i2c` | `0x1b` | TBD in `live.dts` |
| `i2c-7` | `11d10000.hsi2c` | `0x4c` | TBD in `live.dts` |
| `i2c-8` | `11d40000.hsi2c` | `0x09`, `0x56` | `[V]` `0x56` = `sec_e-pen` (Wacom) |
| `i2c-9` | `138a0000.hsi2c` | `0x2d` | TBD in `live.dts` |
| `i2c-10` | `138b0000.hsi2c` | `0x2d` | TBD in `live.dts` |
| `i2c-11` | `13920000.hsi2c` | `0x0c`, `0x58` | TBD in `live.dts` (likely speaker amps / codec) |
| `i2c-12` | `11a10000.speedy` | `0x00`, `0x01`, `0x02` | `[I]` Main Samsung PMIC over SPEEDY |
| `i2c-13` | `i2c@20` | `0x20` | GPIO/virtual I2C bus, TBD in `live.dts` |

## 6. Power, USB & Unverified Subsystems
- **Battery `[V]`:** Li-ion, `power_supply/ac` + battery service active on
  stock. No mainline `SM5713` charger/PMIC driver yet — **do not leave charging
  unattended under mainline**.
- **USB `[I]`:** Exynos `dwc3` + USB PHY probe in community mainline builds,
  but host enumeration is currently blocked (suspected PMU `0x704` bit 16
  `TCXO_USB` and/or `SM5713` MUIC switching).
- **Wi-Fi, Bluetooth, Audio, Cameras `[I]`:** Wi-Fi-only tablet (no cellular
  modem, no NFC, no fingerprint reader). Exact Wi-Fi/BT chip, speaker amp ICs
  (dual stereo speakers + 3.5 mm jack) and camera sensors will be verified once
  `live.dts` and `/vendor/firmware` are captured after root/recovery bring-up.
