<!-- SPDX-License-Identifier: MIT -->
# joyeuse (Redmi Note 9 Pro) — bring-up notes

Stage 0: stock facts from one Redmi Note 9 Pro (global), read over adb with
root and `fastboot getvar all`, newest first. Bring-up also wrote to the phone:
"Writes to the phone" at the end lists every dtbo erase and every `boot` and
`userdata` flash of 2026-12-25/26 with checksums, and says how stock `boot` and
`dtbo` were put back on 2026-12-26. Captures stay off the repository (serial,
IMEI, MAC); this file quotes only the facts needed for review. Dates are WIB
(UTC+7).

## 2026-12-28 — Local radio and battery tests on one phone

The owner continued single-slot experiments after the desktop run, using
local changes on top of `7.3.0-rc6-omamobile-push1`. The RAM-only builder
in this PR does not include the radio services, firmware or battery driver.
The single-slot write policy in CONTRIBUTING §3.1 remains open.

- **Wi-Fi:** MPSS started with `rmtfs -r` using a RAM shadow. The
  `ath10k_snoc` driver exposed `wlan0`. An active scan after reboot found
  nine BSS entries. Association and data transfer still need testing.
  Starting MPSS does not establish cellular service.
- **Bluetooth:** the UART controller exposed `hci0` and discovery returned
  13 events on a boot with the radio enabled. On the latest boot, the
  startup helper verified the configured address and respected the saved
  software block. Pairing and audio remain untested.
- **Battery:** the first PM6150 driver kept reporting 18% while charging.
  Without a valid sleep sample it kept looking up the same power-on
  voltage. The revised driver uses an initial open-circuit voltage estimate,
  then integrates signed current samples every five seconds against a
  nominal 5,020 mAh capacity. It skips gaps over 15 seconds and reports
  live ADC5 voltage and thermistor temperature. It reads charger status
  without changing charger settings.
- **After the last reboot:** the kernel and UPower both went from 54% to
  55% over 45 seconds while charging. Temperature rose from 36.0 to 36.4 °C.
  This tests updates only. Initial accuracy under load, discharge and
  suspend still need checking. UPower still showed 0 Wh and 0 W.

## 2026-12-27/28 — Omamobile Desktop on Adreno 618 freedreno (single-slot local runs)

After the 2026-12-26 full read-only partition backup (`83/83` SHA-256 verified),
the owner authorized local single-slot `boot` flashes on `joyeuse` (`dtbo`
erased, `userdata` holding the Arch root; no other partition written). Four
fixes brought `7.3.0-rc6-omamobile-push1` from headless `multi-user.target` to
autonomous `graphical.target` (`sddm` + `Hyprland` + `omamobile-shell`) in
6.4 s with zero GPU errors:

1. **`gcc_disp_hf_axi_clk` marked `CLK_IS_CRITICAL`** (`drivers/clk/qcom/gcc-sc7180.c`):
   the bootloader's continuous splash leaves it on; `clk_disable_unused` turning
   it off wedges the DPU AXI port and dragged `dd iflag=direct` throughput on
   `userdata` down to ~31 MB/s. With `CLK_IS_CRITICAL` it stays at ~198–264 MB/s.
2. **Removed `console=ttyGS0,115200` from `/proc/cmdline`** (`tools/joyeuse/build`):
   `drivers/usb/gadget/function/u_serial.c` sets `GS_CLOSE_TIMEOUT` to 15 s.
   When USB is plugged in with no host reader on `/dev/ttyACM0`, every
   `close(/dev/console)` stalls PID 1 for 15 s and trips the 30 s hardware
   watchdog. Removing it dropped boot time to 5.6–6.4 s (including 3/3 cold
   boots without a cable on the headless build `cc4005d2…`).
3. **Added `"qcom,sm7125"` to `qcom_tzmem_blacklist[]`**
   (`drivers/firmware/qcom/qcom_tzmem.c`): with
   `CONFIG_QCOM_TZMEM_MODE_SHMBRIDGE=y`, `qcom_scm_shm_bridge_enable()` ran on
   SM7125 (absent from the blacklist alongside `sc7180`, `sdm670`, `sm7150`),
   and both `a615_zap.mbn` and `venus.mbn` failed `error -22 initializing
   firmware` in `qcom_pas_init_image`. Blacklisting `qcom,sm7125` prints
   `SHM Bridge not supported` and lets TrustZone authenticate `a615_zap.mbn`
   (`gpu-initialized: 1`, `rptr/wptr = 17/17`).
4. **Reserved five missing `no-map` regions and capped GPU OPP at 650 MHz**
   (`arch/arm64/boot/dts/qcom/sm7125-xiaomi-common.dtsi`):
   - Missing vs stock `live.dts` / `iomem.txt`: `camera_mem@8e400000` (5 MiB),
     `npu_mem@8e900000` (5 MiB), `ipa_gsi_mem@93b10000` (20 KiB),
     `qseecom_mem@9e000000` (20 MiB) and `cdsp_sec_mem@9f400000` (30 MiB).
     Without the 50 MiB TZ/XPU exclusion (`0x9e000000–0xa11fffff`), `/proc/iomem`
     exposed it as System RAM.
   - Stock `qcom,gpu-pwrlevels-5` (`speed-bin = 0x9f` / `159`) tops out at
     750 MHz, while `a6xx_catalog.c` lacks bin `159` and `sc7180.dtsi` enables
     `opp-800000000`. Running at 800 MHz produced cold-probe `0/C` timeouts and
     repeated `hangcheck` / `SPTPRAC: 0xa8` / `GMU firmware fault` under
     Hyprland. Deleting `opp-825000000` and `opp-800000000` (cap 650 MHz)
     eliminated both the cold-probe `0/C` and every GPU fault.

Userspace on `userdata`: Arch Linux ARM `mesa 1:26.3.3-1`,
`vulkan-mesa-implicit-layers 1:26.3.3-1`, `vulkan-freedreno 1:26.3.3-1`
(`IgnorePkg = mesa` to keep the Mali-only project build from overwriting
`msm_dri.so`), `linux-firmware-atheros 20261224-1` and
`linux-firmware-qcom 20261224-1` (`a630_sqe.fw`, `a630_gmu.bin`), plus the
phone's own `a615_zap.{mbn,b00,b01,b02}` and `focaltech_ts_fw_huaxing.bin`
extracted read-only off-repo into `/usr/lib/firmware/updates/`.

Verified with `tools/phone-smoke` on flashed `boot` `6090c3c8…`
(`7.3.0-rc6-omamobile-push1`, 2026-12-28): storage guard ok (85 partitions,
only `userdata` writable), root ok (ext4 on `userdata`, 35G free), systemd and
first-boot units ok (0 failed), USB gadget ok (`a600000.usb`), display ok
(`card0-DSI-1` `1080x2400`), GPU ok (render node on `msm_dpu`), session ok
(Hyprland + Omarchy shell), lock ok (`passwordPam true`), touch ok (`Focaltech
FT8756 Touchscreen`), buttons ok (`gpio-keys`), thermal ok (hottest 39 °C).
Non-blocking remaining errors: `ft8756` probe `0xC3` / crc lines, `qcom-venus`
`-22` (no Xiaomi-signed venus firmware), `speed-bin: 159` warning (capped at
650 MHz), `qcom_wled` IRQ unbalanced warning. The later radio and battery
tests are recorded above. Remaining gaps include a cable-free cold boot on
`6090c3c8…`, the 750 MHz OPP, haptics, torch, GNSS, speakers/mics, sensors,
cellular service, NFC, cameras, suspend and fingerprint. AoC does not apply
to SM7125.

## 2026-12-25 — bisect: OSM L3 interconnect alone is fine; the hang is elsewhere

`INTERCONNECT_QCOM_OSM_L3=y` alone (boot.img `cc6296d8…`): boots, SSH works,
`qcom-cpufreq-hw: Failed to find icc paths` gone; only `arm-smmu 5040000.iommu`
deferred probe timeout remains, plus the `sync_state()` pending lines.
A build with INTERCONNECT_QCOM_OSM_L3, QCOM_LLCC, QCOM_OCMEM, QCOM_RMTFS_MEM,
QCOM_SOCINFO and QCOM_APR all built in hung the same way (black screen, no
USB); which of those five causes it is not yet bisected. Also fixed
`tools/joyeuse/patch-init.py`: its awk kept the `/24` on usb_addr and dropbear
listened on a bogus address (SSH refused); the first boot's SSH had come from
a hand-started dropbear.

## 2026-12-25 — second RAM boot hung with interconnect/clocks built in

Tried making the SoC plumbing built in (INTERCONNECT_QCOM_OSM_L3,
INTERCONNECT_QCOM_SC7180, QCOM_LLCC, QCOM_OCMEM, QCOM_RMTFS_MEM, QCOM_SOCINFO,
QCOM_APR, PINCTRL_LPASS_LPI, SC_DISPCC/GPUCC/CAMCC/VIDEOCC_7180 = y) to clear
the deferred-probe warnings. Result: black screen, no USB gadget, no fastboot;
power-hold recovered to fastboot. `dtbo` was re-flashed from the backup and
LineageOS booted again (dtbo hash matches). The change was reverted; the
known-good first-light config and its boot.img (`d5db22fb…a048e1`) are back.
Cause not yet bisected — likely one of the clock/interconnect drivers hanging
at probe.

## 2026-12-25 — first light, RAM boot (`fastboot boot`)

Booted `tools/joyeuse/build`'s `boot.img` (sha256 `d5db22fb…a048e1`) with
`fastboot boot` on the 7.3.0-rc6-omamobile-push1 kernel, DTB
`sm7125-xiaomi-joyeuse.dtb`, and the Alpine initramfs; nothing was flashed.
**`fastboot erase dtbo` was required first:** with the stock `dtbo` partition
present ABL applied its JOYEUSE overlay onto the mainline DTB and the boot
failed (black screen, then the charger animation). The partition was restored
from backup afterwards. `fastboot boot` of the stock `boot` image (LineageOS)
worked without the erase.

- Passed: `simple-framebuffer` console (`/dev/fb0`, kernel log on screen),
  `omamobile: ready`, USB NCM (`usb0`, 172.16.42.1) + ACM (`ttyGS0` getty),
  `ssh root@172.16.42.1` with the authorized key, `qcom_wdt` watchdog fed
  (`watchdog -t 5 -T 30 /dev/watchdog0`), storage guard: all 85 partitions
  `ro=1` (disks `sdb`–`sdf` `ro=1`, `sda` whole-disk node removed), 5.7 GB RAM,
  machine model `Xiaomi Redmi Note 9 Pro (Global)`.
- Kernel log warnings (not blocking): `arm-smmu 5040000.iommu` deferred probe
  timeout (`-110`), `qcom-cpufreq-hw` missing ICC paths, `qcnoc-sc7180` /
  `gcc-sc7180` `sync_state()` pending; `psci: failed to set PC mode: -3`.
- `fastboot` cmdline gained `androidboot.dtb_idx=-1347440721` because the
  `dtbo` partition was empty.
- Not tested: touch, display beyond simplefb, GPU, Wi-Fi, audio, suspend,
  storage beyond the guard (no write). The phone went back to LineageOS after
  `fastboot flash dtbo` from the dump.

## 2026-12-25 — stage 0 facts (read-only, adb, root)

The phone was on LineageOS 21 (Android 14, userdebug, `miatoll`) with a
Magisk-rooted kernel `4.14.336-NetHunter`, bootloader unlocked.

- Model: `Redmi_Note_9_Pro` (`ro.product.model`), device `joyeuse`
  (`ro.product.device`), board `miatoll` (`ro.product.board`), platform `atoll`
  (`ro.board.platform`, Qualcomm's name for SM7125 / Snapdragon 720G class).
- Live device tree (`/sys/firmware/fdt`, decompiled with dtc 1.8.1):
  `compatible = "qcom,cust-atoll"`, `qcom,msm-id = <0x1bb 0x00>`,
  `qcom,board-id = <0x50022 0x01>`. That is the same `board-id` as mainline
  `sm7125-xiaomi-joyeuse.dts` (`<0x50022 1>`, compatible `xiaomi,joyeuse`,
  `qcom,sm7125`), which is already in our kernel.
- Hardware gate: `ro.boot.hwc = VDF_TWO`, `hwversion = 4.90.0`,
  `hwlevel = MP`, `dtbo_idx = 3`.
- CPU: 8 cores, Qualcomm implementer `0x51`, parts `0x805` (2) and `0x804` (6)
  (Kryo 465). RAM: `MemTotal` 5.7 GiB.
- Bootloader (`fastboot getvar all`): `unlocked:yes`, `secure:no`,
  `slot-count:0`, `current-slot:` empty, every `has-slot:…:no`,
  `dynamic-partition:true`, `product:joyeuse`, `version-os:99.87.36`,
  `first-api-level:30`, `version-bootloader:unknown`, `version-baseband:`
  empty. `vendor-fingerprint` and `system-fingerprint` are a Fox recovery-era
  miatoll build (test-keys), not the original MIUI build.
- Boot state: the running Android's command line carries
  `androidboot.verifiedbootstate=orange` (unlocked). `ro.boot.verifiedbootstate`
  read `green` in the same capture, overwritten by the ROM's init.

### Partitions — single slot

91 entries in `/dev/block/by-name`, none with an `_a`/`_b` suffix; the
bootloader itself reports `slot-count:0`, so there is no slot B and no
`fastboot --set-active`. Storage is UFS (`1d84000.ufshc`; LUN0 `sda`, LUN4
`sde`). Sizes from `fastboot getvar all`:

| Partition | Block device | Size |
| --- | --- | --- |
| `boot` | `sde51` | 128 MiB (`0x8000000`) |
| `dtbo` | `sde52` | 24 MiB (`0x1800000`) |
| `recovery` | `sda8` | 128 MiB (`0x8000000`) |
| `super` | `sda17` | 8 GiB (dynamic; no `system`/`vendor` by name) |
| `userdata` | `sda18` | ~45 GiB (`0xB475D3000`) |
| `persist` | `sda2` | 32 MiB |
| `modem` | `sde4` | 256 MiB |
| `modemst1`, `modemst2` | `sdf2`, `sdf3` | 2 MiB each |
| `fsg` | `sdf4` | 10 MiB |
| `devinfo` | `sde33` | 4 KiB |
| `frp` | `sda5` | 512 KiB |
| `keystore` | `sda4` | 512 KiB |

No `efs` partition by name (Xiaomi stores it as `modemst1`/`modemst2`, `fsg`
and `persist`). Backup copies exist: `bootbak`, `dtbobak`, `recoverybak`.
At that time (2026-12-25) no read-only backup of the NV partitions had been
taken yet; the one taken on 2026-12-26 is in "Open" below.

### Display

- 1080×2400, density 440. `ro.boot.lcmtype = dsi_nt36672c_huaxing_fhd_video_display`
  (Novatek NT36672C, Huaxing, video mode). The command line also carries
  `msm_drm.dsi_display0=dsi_ft8756_huaxing_vid_display`, and the live DT holds
  both `qcom,mdss_dsi_nt36672c_video` and `qcom,mdss_dsi_ft8756_huaxing_video`
  configurations. Which panel is physically fitted is not yet confirmed.
- Backlight: `panel0-backlight`, max brightness 4095, `bl_power` present.
- Mainline's `sm7125-xiaomi-common.dtsi` keeps `dispcc` disabled so
  simple-framebuffer holds the bootloader's framebuffer.

### Touch

FocalTech FTS on SPI1 (`spi1.0`, modalias `spi:fts`), input name `fts_ts`.
Live DT touchscreen node: reset GPIO tlmm 8, IRQ GPIO tlmm 9, interrupt tlmm
13 (flag 2), coords 1080×2400 (`0x438 × 0x960`), compatible
`focaltech,fts`, `novatek,NVT-ts-spi`, reg 0. Firmware
`/vendor/firmware/focaltech_ts_fw_huaxing.bin` (also `novatek_ts_tianma_fw.bin`).
No mainline driver for this FTS controller is in our kernel yet.

### Other hardware (from the live DT and sysfs)

- GPU: Adreno 618 (`kgsl-3d0` @ `0x05000000`; fw `a615_zap.*`, `a618_gmu.bin`).
- Wi-Fi/BT: WCN3990 via `qcom,icnss@18800000`, BT `qca,wcn3990`, wlan fw
  directory `/vendor/firmware/wlan/qca_cld`.
- Audio: WCD937x codec, `atoll-wcd937x-snd-card`, `q6core-audio` APR.
- Charger: PM6150 SMB5 (`qcom,qpnp-smb5`), smb1396/smb1398 charge pump on i2c
  `a8c000`; battery design 5020 mAh, `bms` node present.
- Haptics: AW8624 (`awinic,aw8624_haptic`, fw `aw8624_haptic.bin`), input
  `aw8624_haptic`.
- Sensors: QMI/SSC stack, 30 sensors — lsm6ds3c accel+gyro, ak0991x mag,
  stk3x3x light/prox.
- Fingerprint: FPC (`androidboot.fpsensor=fpc`).
- Buttons: `qpnp_pon` (power) + `gpio-keys` (volume); PM6150 RTC.
- Console: `earlycon=msm_geni_serial,0xa88000`, `console=ttyMSM0,115200n8`.
- Boot args: `boot_devices=soc/1d84000.ufshc`, `usbcontroller=a600000.dwc3`,
  `multisim_config=dsds`, `hwversion=4.90.0`.

### Open

- The device is single-slot: a slot-B install is not physically possible, so
  `boot`/`dtbo`/`userdata` writes need a CONTRIBUTING §3.1 entry and a
  maintainer decision. Until then this port is RAM-only (`fastboot boot`).
- Calibration backup: a read-only copy of every partition except `userdata`
  and `super` (83 partitions; `product`, `system`, `system_ext` and `vendor`
  live inside `super`) was taken on 2026-12-26 over adb (recovery, root),
  SHA-256 taken on the phone and compared here; it stays off the repository at
  `../captures/joyeuse-partitions-2026-12-26/` (`SHA256SUMS.tsv`).
- Which panel (NT36672C or FT8756) is fitted: resolved on hardware — the
  Huaxing FT8756 panel (`panel-huaxing-ft8756` + `ft8756` touch) is fitted and
  drives `card0-DSI-1` (`1080x2400@60`) and `input3` cleanly.
- The phone is not on stock MIUI: returning to stock needs a matching Xiaomi
  factory image (anti-rollback: never flash an older one).

### Stage 3: display and touch on the RAM boot

- Panel driver `panel-huaxing-ft8756` on `ae94000.dsi.0` with the vendor
  on-command sequence from the stock DT: the minimal sequence leaves the panel
  black even though DRM reports DSI-1 connected/enabled.
- `sm7125-xiaomi-common.dtsi` carries no `simple-framebuffer` node: with it the
  DPU scans the bootloader buffer at 0x9c000000 through the SMMU and faults.
- The first commit after boot still times out (`dpu vblank timeout: 80020840`)
  and stops the pipeline; one blank/unblank cycle re-prepares the panel and
  starts vsync. `tools/joyeuse/patch-init.py` retries that kick (up to 8 times)
  until the encoder vsync counter moves.
- Touch: `focaltech,ft8756-spi` on `spi11.0` loads `focaltech_ts_fw_huaxing.bin`
  and reports one `crc error` line and one `Failed to read data status: 0xC3`
  at probe; ABS_MT events are delivered on `/dev/input/event3`.
- RAM-only at that point (`fastboot boot`, `dtbo` erased); the flashes came
  after, see "Writes to the phone".

### Writes to the phone

Every write made for this bring-up, 2026-12-25 to 2026-12-26 (WIB). There was
no read-only backup of the phone's partitions when the first write was made —
only `boot-stock.img` and `dtbo-stock.img` (dumped over adb at stage 0), and
nothing of the calibration partitions (`modemst1`, `modemst2`, `fsg`, `persist`,
`devinfo`, `modem`); the full read-only copy came only on 2026-12-26, after the
restore below.

What was there before the first write: `boot` sha256 `4df069a1…` (LineageOS),
`dtbo` sha256 `6c7c691f…`, `userdata` = LineageOS 21 data (never backed up,
overwritten from 2026-12-25 14:15).

- `dtbo`: `fastboot erase dtbo` on 2026-12-25 at 02:13, 02:29, 02:53, 04:03,
  12:11 and 12:31, before each mainline `fastboot boot`; restored with
  `fastboot flash dtbo dtbo-stock.img` (`6c7c691f…`) at 02:22, 02:35, 02:55,
  03:02 and 12:10. After the 12:31 erase it stayed erased until 2026-12-26.
- `boot`, `fastboot flash boot` (each replaced what the previous one had put
  there): 2026-12-25 12:53 `boot.img` (`321daa69…`, as noted when flashed;
  rebuilt in place since) and 13:17 `boot.img` again; 14:41 `boot-stay.img`
  (`10ad0016…`); 15:17 `boot-serif.img` (`9c3ac15e…`); 15:25 and 22:43
  `boot-serif2.img` (`f4be2d6f…`); 22:57 `boot-arch.img` (`d3ee0e14…`); 23:12
  `boot-nodisp.img` (`ad080361…`); 23:26 `boot-nodisp-fast.img` (`ad5f678d…`);
  23:36 `boot-nodisp-WD120.img` (`0d1eb725…`); 23:46–2026-12-26 00:23
  `boot-quiet.img` (`397bd623…`); 2026-12-26 00:40 and 00:51 `boot-serif3.img`
  (`0d1eb725…`); 01:36 `boot-noser.img` (`ad5f678d…`). With `boot.img` flashed
  the phone boots omamobile on its own and the display comes up without a host.
  Both duplicate hashes are byte-identical files saved under two names
  (verified with `sha256sum`): `boot-nodisp-WD120.img` == `boot-serif3.img`
  (`0d1eb72568b528c2cd6e6fa0acd03d03c44c718aa61f18c1d6d57b813e7c75e2`) and
  `boot-nodisp-fast.img` == `boot-noser.img`
  (`ad5f678d77ec93c5bda7dea3a6b156aff20b2256682d81922a1582bc28b38d19`).
  Every surviving image on disk from those runs (all 13: `boot.img`,
  `boot-stay.img`, `boot-serif.img`, `boot-serif2.img`, `boot-arch.img`,
  `boot-nodisp.img`, `boot-nodisp-fast.img`, `boot-nodisp-WD120.img`,
  `boot-quiet.img`, `boot-serif3.img`, `boot-noser.img`, `boot-logfile.img` and
  `boot-idleoff.img`) was unpacked and carries the shared `initramfs/init`
  storage guard (`ufs-ro`, `blockdev --setro`, whole-disk `/dev/sda` removed)
  with `etc/omamobile-ufs-rw` containing `userdata` alone; all other partitions
  (including `persist`, `modemst1`, `modemst2`, `fsg`, `modem` and `devinfo`)
  stayed read-only. Only the 2026-12-25 12:53 `boot.img` (`321daa69…`) could
  not be re-checked because it was overwritten in place by later rebuilds.
- `userdata`, `fastboot flash userdata`: 2026-12-25 14:15 `archfs.simg`
  (`98a14f63…`); 23:46–2026-12-26 00:23 `archfs-fix.simg` (`4dc9e3ca…`);
  2026-12-26 00:47 `archfs-fix2.simg` (`9520fcf1…`); 01:08 `archfs-fix3.simg`
  (`2290e367…`); 01:36 `archfs-fix4.simg` (`8229c895…`); 03:09–03:28
  `rootfs-joyeuse.simg` (`ce42f57b…`).
- Restore, 2026-12-26 03:52: `fastboot flash boot ../captures/joyeuse-stock/boot-stock.img`
  and `fastboot flash dtbo ../captures/joyeuse-stock/dtbo-stock.img`; read back
  over adb, `boot` is `4df069a1…` and `dtbo` `6c7c691f…` again (both match the
  stage-0 dumps). What the phone boots now: stock `boot` and `dtbo`, but
  `userdata` holds the last flashed image, so LineageOS does not start and the
  phone falls into recovery; `userdata` was not restored (no backup of its
  LineageOS contents existed).

### Writes to the phone (2026-12-27/28, local single-slot desktop runs)

After the 2026-12-26 83/83 read-only partition backup, `dtbo` was already
erased/all zeros (`25165824 B`) and `boot` held `boot-idleoff.img`
(`69acb080…`). Only `boot` (`sde51`) was flashed in these runs; `dtbo` and
every calibration/modem partition stayed untouched:

- 2026-12-27 14:33: `fastboot flash boot` `f2e48a79…` (`21209088 B`,
  `CLK_IS_CRITICAL`, still had `console=ttyGS0,115200`); readback matched.
  Stalled 15 s per console close without an ACM reader (`GS_CLOSE_TIMEOUT`).
- 2026-12-27 23:18: `fastboot flash boot` `cc4005d2…` (`21209088 B`,
  `console=ttyGS0,115200` removed); readback matched. Passed flash boot
  (5.9 s), soft reboot (5.7 s) and 3/3 cold boots without a cable
  (5.6–5.8 s).
- 2026-12-28 00:18: `fastboot flash boot`
  `6090c3c89a7ade225065e1545c5e51adac64b036f8cea3cae6fdf745a68eb362`
  (`21209088 B`, adds `qcom,sm7125` TZMem blacklist, five `no-map`
  `reserved-memory` regions, 650 MHz GPU OPP cap, `graphical.target`, `msm`
  enabled); readback matched, `dtbo` still all zeros. Boots directly into
  Omamobile Desktop (6.4 s).

### Writes to the phone (2026-12-28, local radio and battery runs)

The owner authorized three more writes to the single `boot` partition.
Each image was tested in RAM first. The SHA-256 of the image-length
readback matched in each case.

| Local build | Bytes | SHA-256 |
| --- | ---: | --- |
| Wi-Fi and Bluetooth | 21209088 | `a7a8b38463de1403e4fbceaa5356f500c0d084eb8645a2b501b44162ebc81886` |
| PM6150 battery and voltage-based capacity | 21479424 | `079109da1b49166740c2e5294a715beca7f6541d1639545c93df431d82264b2b` |
| Battery with current integration | 21483520 | `0518c924de4923f5a4964ba82dbdf0a232fc6ad53a68c588be6559995736676e` |

The owner also changed the running root filesystem on `userdata` (radio
packages, firmware, startup configuration and the local package keyring).
There was no new `userdata` flash or `dtbo` erase in these runs. On the last
boot, `dtbo` still matched 25,165,824 zero bytes. The kernel reported
`persist`, `modem`, `modemst1`, `modemst2`, `fsg`, `super`, `devinfo` and
`vbmeta` read-only. The local radio helper checked the read-only flags on
both modem state partitions and `fsg` before starting the shadow service.
