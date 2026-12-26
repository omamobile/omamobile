<!-- SPDX-License-Identifier: MIT -->
# Lenovo Tab M8 4th Gen Wi-Fi (`TB300FU`) — Bring-up Notes

Hardware: MediaTek MT8166B (`MT6761` / Helio A22 family, quad-core Cortex-A53 up to 1.962 GHz) with an `MT6357` PMIC, 3 GB RAM, 32 GB eMMC, and a microSD slot. Display: 800×1280 four-lane DSI video-mode IPS panel powered by a TI `TPS65132` bias IC (`i2c-6 0x3e`) and an `SGM37604A` backlight driver (`i2c-6 0x36`). Touch: FocalTech `EDT-FT5406` (`i2c-0 0x38`). Audio: `MT6357` codec feeding dual Awinic `AW87390` smart stereo speaker amplifiers (`i2c-3 0x58` and `0x59`), internal microphone (`AIN0`), and a 3.5 mm TRRS audio jack (`AIN1` headset mic, `GPIO9` jack detection). Power: `BQ25601` / `SGM41513` battery charger (`i2c-6 0x1a`, with 5 V OTG VBUS boost) and `MT6357` fuel gauge. USB Type-C: Richtek `RT1711H` TCPC (`i2c-5 0x4e`) wired to `MUSB` dual-role. Sensors: mCube `MC3416` 16-bit 3-axis accelerometer (`i2c-1 0x4c`) and Sensortek `STK3311A` ambient light sensor (`i2c-6 0x48`, `PDT_ID 0x15`; no IR proximity emitter populated on this Wi-Fi-only SKU). Cameras: GalaxyCore `GC02M1` 2 MP front (`i2c-4 0x37`, `CSI0`, 1-lane) and SmartSens `SC501CS` 5 MP rear (`i2c-2 0x36`, `CSI2`, 2-lane) with Dongwoon `DW9714` autofocus VCM (`i2c-2 0x0c`). Connectivity: MediaTek `MT6631` CONSYS Wi-Fi (`gen4m`), Bluetooth (`btmtk_wmt`), and GNSS (`/dev/stpgps`). No cellular modem, NFC, or fingerprint reader.

Kernel tree and patch series (external repository): [`layolayo/omarchy-lenovo-tb300fu`](https://github.com/layolayo/omarchy-lenovo-tb300fu) built on top of [`TMartinPPC/android-kernel-mt6765-rabbitr1`](https://github.com/TMartinPPC/android-kernel-mt6765-rabbitr1) (Linux `7.3.5-android17-0-r1`). Built out-of-tree by merging `device/tb300fu/kernel.config` onto `rabbit_r1_defconfig` with the `patches/0001`..`0007` series and `dts/mt6761-lenovo-tb300fu.dts`.

## MT6761 vs MT6765 Silicon Deltas

Although `MT8166B` / `MT6761` shares most IP blocks with `MT6765` (used by `achilles6` and `gta7litewifi`), several physical register bases, IRQ mappings, and clock gates differ:

- **GICv3 Redistributor (`GICR`) base & SPI IRQ map:** `MT6761` places `GICR` at `0x0c080000` (4 CPUs, stride `0x20000`) rather than `MT6765`'s `0x0c100000` (8 CPUs), and shifts peripheral `GIC_SPI` IRQ numbers by `-56` across `systimer`, `pio`, `pwrap`, `keypad`, `iommu`, `gce`, `auxadc`, `uart0`, `i2c0..6`, `usb2`, `mmc0/1`, `afe`, `btif`, `consys`, `wifi`, `mmsys`, `disp_mutex`, `ovl`, `rdma`, and `dsi`.
- **`apmixedsys` & `mcucfg` clock/PLL offsets:** `MT6761` omits the second CPU cluster; `apmixedsys` uses distinct PLL register offsets (`armpll=0x030C`, `mainpll=0x0228`, `mmpll=0x0330`, `msdcpll=0x0350`) and `mcucfg` uses a single-cluster CPU clock mux at `0x7c0` (`CKDIV1_LL_CFG`) with `cluster0_opp` capped at `1.962 GHz @ 1.025 V`.
- **SPI controller offsets & pinmux:** `spi4` is unused for the accelerometer on `TB300FU`; the physical accelerometer (`MC3416`) sits on `i2c-1 @ 0x4c`, not SPI.
- **MIPI CSI-2 shared clock gate (`phy-mtk-mipi-csi-0-5`):** On `MT6761`, `CSI0A WRAPPER80 CSR_CSI_EN` (`0x11c10080` bit 1) acts as a shared parent clock gate for `CSI2` (`0x11c14000`) as well. Clearing bit 1 when powering off `CSI0` (front camera) kills `CSI2` (rear camera) until reboot; the PHY driver must leave bit 1 set on power-off.
- **CAMSYS `CAMSV1` address, IRQ, M4U & SENINF routing:** `CAMSV0` is at `0x15050000` (IRQ `186`, M4U `(2,5)`, `SENINF_TOP_CAM_MUX_CTRL` nibble `2`), and `CAMSV1` is at `0x15051000` (IRQ `184`, M4U `(2,6)`, `TOP_CAM_MUX` nibble `4`, bits `[19:16]`). Clean 2-route swapping in `seninf_set_fmt()` allows `libcamera`'s `SimplePipeline` to switch seamlessly between front (`CSI0`) and rear (`CSI2`) on `/dev/video0`.
- **Rear camera `SC501CS` PDN polarity & gain registers:** `GPIO97` shutdown is `GPIO_ACTIVE_HIGH`; analogue/digital gain uses `0x3e09` (coarse), `0x3e07` (fine), and `0x3e06` (digital), giving `1×–32×` analogue plus `2×` digital gain (`16..1024`) without vertical FPN banding.
- **On-board I2C chip differences vs stock DTS placeholders:**
  - `i2c-1 @ 0x4c`: mCube `MC3416` accelerometer (stock DTS also listed unused `spi4` `bma253`).
  - `i2c-5 @ 0x4e`: Richtek `RT1711H` Type-C controller (`PID 0x1711`; `wusb3801@60` is absent).
  - `i2c-6 @ 0x48`: Sensortek `STK3311A` ALS (`PDT_ID 0x15`; `ltr308@53` is absent). Increasing `in_illuminance_integration_time` to `0.378880 s` compensates for the tinted front bezel glass.

## Boot Chain & A/B Partition Layout (`CONTRIBUTING.md §3.1` & `§3.3`)

- **A/B slots (MediaTek LK):** The tablet has full A/B boot partitions:
  - `boot_a` (`mmcblk0p23`, 32 MiB) / `boot_b` (`mmcblk0p36`, 32 MiB)
  - `vbmeta_a` (`mmcblk0p27`, 8 MiB) / `vbmeta_b` (`mmcblk0p41`, 8 MiB)
  - `dtbo_a` (`mmcblk0p25`, 8 MiB) / `dtbo_b` (`mmcblk0p38`, 8 MiB)
  - `vendor_boot_a` (`mmcblk0p24`, 64 MiB) / `vendor_boot_b` (`mmcblk0p37`, 64 MiB)
  - `para` (`mmcblk0p2`, 512 KiB): holds standard Android A/B `bootloader_control` (`BCAB` magic at offset `0x800`, IEEE CRC-32 at `0x81c`).
  - `userdata` (`mmcblk0p47`, 23.2 GiB): shared ext4 root filesystem for Arch Linux ARM + Omarchy + Omamobile.
- **Image format:** Android boot image header v2 (`pagesize=2048`, `base=0x40078000`, `kernel_offset=0x00008000`, `ramdisk_offset=0x11a88000`, `tags_offset=0x07808000`, `dtb_offset=0x07808000`, `second_offset=0x0`) with the DTB wrapped in a MediaTek `mkdtboimg` (`d7b7ab1e`) table.
- **Command line:** `bootopt=64S3,32S1,64S1 clk_ignore_unused rdinit=/init console=tty0 loglevel=7`.
- **Current slot state (verified 2026-12-15):**
  - **`slot_a`:** Restored to stock Android `boot_a` (`buildvariant=user`) and stock `vbmeta_a` (`flags=0x00000000`) from the original `2026-12-13` BROM read-only backup (see write ledger below).
  - **`slot_b`:** Omamobile Linux `7.3.5` `boot_b` and AVB-disabled `vbmeta_b` (`flags=0x00000003`); active slot set to `_b` (`androidboot.slot_suffix=_b`, `androidboot.slot=b`).
  - No tool or package in this repository writes `boot_a` from Linux.
- **Read-only eMMC guard (active now):** Until the shared eMMC storage guard (`#1072`) lands, a udev rule (`ACTION=="add|change", SUBSYSTEM=="block", KERNEL=="mmcblk0p*", ENV{ID_PART_ENTRY_NAME}!="userdata", RUN+="/usr/bin/blockdev --setro $devnode"`) is active on the running tablet, keeping all 48 non-`userdata` GPT partitions (`nvram`, `nvdata`, `nvcfg`, `protect1`, `protect2`, `proinfo`, `persist`, `seccfg`, `boot_a/b`, `vbmeta_a/b`, `para`, etc.) plus `mmcblk0boot0`/`boot1` read-only (`ro=1`). Calibration partitions are listed in `NV_PARTS` in `device.conf`.
- **Read-only backups (`§3.3`, kept outside git):**
  - `2026-12-13`: Initial BROM read-only backup (`mtkclient`) of untouched stock `boot_a`, `boot_b`, `vbmeta_a`, `dtbo_a`, `lk_a`, `nvram`, `seccfg`, `vendor_boot_a`, `expdb`, and `tee_a` prior to any partition writes.
  - `2026-12-15`: Full read-only backup of all 47 non-`userdata` / non-`super` partitions (`dd if=/dev/disk/by-partlabel/<name> bs=4M | gzip -1`) with SHA-256 checksums (`SHA256SUMS.raw` & `SHA256SUMS.gz`).
  - `2026-12-16` (`22:18 UTC`): Post-stock-boot read-only backup (`emmc-2026-12-16-post-stock/`, kept alongside `2026-12-15`) of the 5 `NV_PARTS` ext4 partitions updated when stock Android 13 booted on `slot_a` (`nvdata`, `nvcfg`, `protect1`, `protect2`, `persist`), with verified `SHA256SUMS.raw` & `SHA256SUMS.gz`. Current reference for `NV_PARTS` is `2026-12-15` for `nvram`, `proinfo`, `seccfg` (unchanged) and `2026-12-16` (`22:18 UTC`) for `nvdata`, `nvcfg`, `protect1`, `protect2`, `persist`.

### Partition Write Ledger (Author's Bring-up Device)

All writes below were performed by hand on the author's own tablet (`<serial>`) during bring-up, the `slot_b` migration requested on `#1436`, and the `2026-12-16` stock-recovery round-trip verification. No further partition writes (`userdata` and slot switches included) will be made while this PR is under review.

| Date | Partition(s) | Tool & Command | Relation to Read-Only Backup |
| :--- | :--- | :--- | :--- |
| `2026-12-13` | *(read-only)* `boot_a`, `boot_b`, `vbmeta_a`, `dtbo_a`, `lk_a`, `nvram`, `seccfg`, `vendor_boot_a`, `expdb`, `tee_a` | MediaTek BROM: `mtk r <part> backup/<part>.img` | Initial stock backup (taken **before** any writes) |
| `2026-12-13` | `vbmeta_a`, `boot_a`, `userdata` | MediaTek BROM (`mtk w vbmeta_a`, `mtk w boot_a`) + `mkfs.ext4` on `userdata` (`mmcblk0p47`) | **After** `2026-12-13` stock backup; **before** `2026-12-15` full 47-partition backup |
| `2026-12-13` – `2026-12-14` | `boot_a` | Bring-up kernel iterations via `dd if=/tmp/boot.img of=/dev/disk/by-partlabel/boot_a bs=4M conv=fsync` and BROM `mtk w boot_a` | **After** `2026-12-13` stock backup; **before** `2026-12-15` full 47-partition backup |
| `2026-12-15` | *(read-only)* all 47 non-`userdata` / non-`super` partitions | SSH: `dd if=/dev/disk/by-partlabel/<name> bs=4M \| gzip -1` + `sha256sum` | Full `§3.3` read-only backup |
| `2026-12-15` | `vbmeta_b`, `boot_b` | `dd if=/dev/disk/by-partlabel/vbmeta_a of=/dev/disk/by-partlabel/vbmeta_b bs=4M conv=fsync`; `dd if=/tmp/linux-7.3-boot.img of=/dev/disk/by-partlabel/boot_b bs=4M conv=fsync` | **After** `2026-12-15` full backup (migrating Linux to `slot_b`) |
| `2026-12-15` | `boot_a`, `vbmeta_a` | `dd if=/tmp/boot_a.img of=/dev/disk/by-partlabel/boot_a bs=4M conv=fsync`; `dd if=/tmp/vbmeta_a.img of=/dev/disk/by-partlabel/vbmeta_a bs=4M conv=fsync` | **After** both backups (restoring untouched `2026-12-13` stock backup to `slot_a`) |
| `2026-12-15` | `para` (`0x800`, 32 bytes) | Python update of Android A/B `BCAB` `bootloader_control` (`_a` → `_b`, IEEE CRC-32 verified) | **After** `2026-12-15` full backup (switching active slot to `_b`) |
| `2026-12-15` | `boot_b` | `dd if=/tmp/boot-b-quiet.img of=/dev/disk/by-partlabel/boot_b bs=4M conv=fsync` | **After** `2026-12-15` full backup (adding `quiet loglevel=1` to cmdline, prior to review freeze) |
| `2026-12-16 09:22 UTC` | `para` (slot switch), `userdata` (Android FBE factory reset) | `reboot bootloader`; `fastboot set_active a && fastboot reboot`; Stock Android Recovery → Factory data reset | **After** `2026-12-15` full backup + verified `rootfs-backup-2026-12-16.tar.zst` (end-to-end proof that stock Android 13 on `slot_a` boots cleanly via Fastboot without BROM) |
| `2026-12-16 09:36 UTC` | `para` (slot switch), `userdata` (clean `ext4` from-scratch install) | `adb reboot bootloader`; `fastboot set_active b && fastboot reboot`; `mkfs.ext4 -L omamobile-root` on `userdata` (`mmcblk0p47`) + fresh `ArchLinuxARM-aarch64-latest.tar.gz` + `[omamobile]` / `[omarchy]` + `omamobile-device-tb300fu/install.sh` | **After** stock Android verification (verified clean from-scratch `slot_b` install: `14.9 s` cold boot, `22/22 PASS`, `48/49` `mmcblk0p*` `ro=1`) |
| `2026-12-16 15:23 UTC` | `para` (slot restore to `_b`) | `mtk w para para_slot_b.img && mtk reset` (MediaTek BROM) | **After** `15:07 UTC` `fastboot boot` RAM-boot test caused LK to fall back to `slot_a` Recovery (Android did not boot; `boot_b` and `userdata` untouched; occurred prior to the `21:48 UTC` review and prior to the `22:18 UTC` post-stock `NV_PARTS` backup) |

- **Way back by the physical buttons:**
  1. **MediaTek BROM (actually run and verified on this tablet during bring-up):** Power off, hold **Volume Up** while plugging in USB, and restore any backed-up partition (`boot_a`, `boot_b`, `vbmeta_a`, `vbmeta_b`, `para`) using `mtkclient` (`mtk w boot_a backup/boot_a.img`). This was actively used on `2026-12-13` and `2026-12-14` to recover from unbootable bring-up kernels.
  2. **Fastboot (actually run and verified end-to-end on `2026-12-16`):** Enter Fastboot (`reboot bootloader` or power off and hold **Volume Down + Power**; enumerates as `0e8d:201c`), switch active slot back to `a`, and reboot:
     ```sh
     fastboot -s <serial> set_active a
     fastboot -s <serial> reboot
     ```
     Because `userdata` holds Linux `ext4` rather than Android FBE, stock Android Recovery appears automatically; confirming **Factory data reset** formats `userdata` and boots stock Android 13 cleanly to the setup wizard (verified via ADB on `2026-12-16`: `ro.boot.slot_suffix=_a`, `Lenovo/TB300FU_S_EEA/TB300FU:13/TP1A.220624.014/S101116_251224_ROW:user/release-keys`, `Linux 4.19.191`). Switching back (`fastboot -s <serial> set_active b && fastboot -s <serial> reboot`) boots `slot_b` straight into the Linux `7.3.5` USB RNDIS rescue shell without touching `slot_a`. If `boot_a` or `vbmeta_a` ever needed re-flashing as well, `fastboot -s <serial> flash boot_a boot_a.img` and `flash vbmeta_a vbmeta_a.img` apply before `set_active a`.
- **Firmware & blobs:** WMT/CONSYS Wi-Fi/BT/GNSS firmware comes from each owner's own `vendor` partition and is never committed. PowerVR blobs are not committed.

## Live Verification (`2026-12-16`, `slot_b` Clean From-Scratch Install, Linux `7.3.5 #35`)

Verified on one `TB300FU` after a full `slot_a` stock Android 13 round-trip and clean from-scratch `userdata` reinstall (`androidboot.slot_suffix=_b`, fresh `ArchLinuxARM-aarch64-latest.tar.gz` + `[omamobile]` `development` + `[omarchy]` `4.5.0-3` with all 38 Omamobile patches applied + `omamobile-device-tb300fu/install.sh`; cold boot `14.94 s` to `graphical.target`; `48 / 49` non-`userdata` `mmcblk0p*` partitions locked `ro=1`; `tb300fu-selftest --all`: **22 passed, 0 failed**):

- **Display & backlight:** `mediatek-drm` 800×1280 @ 60 Hz, `SGM37604A` backlight (`0..4095`), DPMS off/on (`bl_power=4` powerdown verified).
- **Touch & buttons:** FocalTech `edt-ft5406` multi-touch on `i2c-0`, Power (`mtk-pmic-keys`) and Vol+/Vol- (`mt6779-keypad`).
- **Audio & 3.5 mm jack:** Dual `AW87390` stereo speakers, internal microphone (`AIN0`), 3.5 mm headphone output (`MT6357 Headphone Switch`), 3.5 mm TRRS headset mic (`AIN1`), and `GPIO9` ALSA `Headphone Jack` input device (`/dev/input/event2`).
- **Cameras & autofocus:** Front 2 MP `gc02m1` (`30.29 fps`, `1600×1200`), rear 5 MP `sc501cs` (`30.05 fps`, `2592×1944`), rear `dw9714` autofocus VCM (`focus_absolute 0..1023` verified live), `libcamera` CPU SoftISP + tuned IPA profiles.
- **Sensors:** `MC3416` accelerometer (`iio:device0`, live X/Y/Z + `net.hadess.SensorProxy` auto-rotation) and `STK3311A` ambient light sensor (`iio:device3`, `0.378880 s` integration time for tinted bezel, auto-brightness + light-cover screen-off).
- **USB Type-C & OTG:** Richtek `RT1711H` (`/sys/class/typec/port0`), `BQ25601` 5 V OTG VBUS boost regulator, and `11200000.usb-role-switch` (`device` / `host` / `none`).
- **Battery & charger:** `MT6357` fuel gauge (`%`, voltage, current, temperature) and `BQ25601` writable charge voltage (`80%` / `90%` / `100%`) and current (`500`–`2000 mA`) limits.
- **Wi-Fi, Bluetooth & GNSS:** `wlan0` (`gen4m`, deterministic MAC via NetworkManager `wifi.cloned-mac-address=stable` since `MT6631` lacks mounted Android NVRAM), `hci0` (`btmtk_wmt` + BlueZ), and `/dev/stpgps` → `gpsd` (kept off at boot so `gpswakelock` does not block sleep).
- **Suspend:** `mem_sleep` configured to `[s2idle] deep`, zero active kernel wakelocks with GNSS off.

## Known Issues / TODO

- **No open-source GPU acceleration:** Runs CPU software rendering (`llvmpipe` / `pixman`); no mainline open-source Mesa driver exists for Imagination PowerVR Rogue `GE8300`.
- **Hardware video codec:** `mt6765-vcodec` is currently disabled in DTS (software decode/encode).
- **3.5 mm jack polarity in DTS:** `GPIO9` is active-high when plugged on `TB300FU`; currently inverted in userspace (`tb300fu-jackd`) and slated to switch to `GPIO_ACTIVE_HIGH` in DTS on the next kernel build.
- **No IR proximity emitter:** The Wi-Fi-only SKU populates the `STK3311A` ALS but omits the IR proximity LED (`in_proximity_raw` stays `0`); cover/pocket blanking uses covered ambient light (`lux ≤ 2`).
- **Storage guard & `§3.1` entry:** `device.conf` remains `BOOT_METHOD=ram-only` until `#1072` (shared eMMC storage guard) and the `TB300FU` `CONTRIBUTING.md §3.1` table entry land.
