<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3) (`metroid`) bring-up notes

Findings for the Nothing Phone (3) community port, newest first, verified on one
retail unit (model `A024`, 12 GB RAM, 256 GB UFS, stock Nothing OS 4.1
`B4.1-260814-1733`). Every claim marked `[V]` was run on that phone or verified
against Nothing's GPL kernel sources (`NothingOSS/android_kernel_msm-6.6_nothing_sm8735`)
and the device's stock device tree; `[I]` marks an inference still to check.
Captures and partition backups stay off the repository, and nothing here names
the phone: no serial number, IMEI, MAC/Bluetooth addresses or Wi-Fi names.

**Where the port stands:** Linux `7.2.0+` starts from RAM via `fastboot boot`
(`boot-metroid-omarchy-v19.img`), runs the shared `initramfs/init` read-only
storage guard (leaving only `userdata` writable), and hands over to an Arch
Linux ARM + Omarchy 4.5.0 root on `userdata` (`sda14`). The 120 Hz BOE `RM692J0`
AMOLED panel, Adreno 825 GPU (`freedreno` + Turnip), FocalTech `FT3683G` SPI
touchscreen, hardware buttons, USB CDC NCM networking + SSH, hands-free
`reboot-to bootloader`, and ADSP battery/charging/USB-C PD telemetry
(`qcom_battmgr`, `ucsi_glink`) all run in the Hyprland session while stock
Nothing OS 4.1 remains untouched on slot A. `device.conf` is `BOOT_METHOD=ram-only`,
so `bin/omamobile` and `tools/install-phone` write nothing to the phone.

Tracking issue: [#1834](https://github.com/omamobile/omamobile/issues/1834).

## Hardware

| Part | What it is |
| --- | --- |
| Device / Model | Nothing Phone (3), codename `metroid`, model `A024` `[V]` |
| SoC | Qualcomm SM8735 (`tuna`, Snapdragon 8s Gen 4): 1× Cortex-X4 (`0xd82`) + 7× Cortex-A720 (`0xd81`) `[V]` |
| RAM | 12 GB (`MemTotal` 11,468,860 kB on stock) `[V]` |
| GPU | Adreno 825 (`gen8_6_0`, chip ID `0x44030000` / `0xffff44030020`, 2 slices, 4 CCUs, GMU v5.4.1) `[V]` |
| Display | BOE `RM692J0` `1260x2800` @ 120 Hz AMOLED, single 4-lane DSI0 (`ae94000.dsi`), command mode, 10-bpc / 8-bpp DSC 1.1 `[V]` |
| Touchscreen | FocalTech `FT3683G` (`chip_id=0x5672`, `fw=0x38`) on SPI4 (`a90000.spi`, QUP1 SE4 + GPI DMA), IRQ TLMM 176, reset TLMM 189 `[V]` |
| Buttons | Power (`pmic_pwrkey`), Volume Down (`pmic_resin`), Volume Up (`gpio-keys` on `pmxr2230_gpios` 6) `[V]` |
| PMICs | `PMXR2230` (`b`), `PM8550VS` (`d`, `f`, `g`), `PMR735d` (`k`), `PMIH010x` (`eUSB2` repeater at SPMI USID 7) `[V]` |
| Wi-Fi / Bluetooth | Qualcomm `WCN7750` (Orchid): integrated WPSS AHB/SNOC Wi-Fi 7 (`17110040.wifi`) + UART14 Bluetooth (`898000.serial`) `[V]` |
| Audio (stock DT) | ADSP AudioReach + `wcd939x` + dual `tfa98xx` (`0x34`, `0x35`) `[V]` |
| Haptics / Glyph (stock DT) | `aw8693xs` (`0x5a`) / `qcom,hv-haptics@f000`; `Nothing,matrix_leds_spi` on SPI10 (`888000.spi`) `[V]` |
| Storage | UFS (`1d84000.ufshc`, `qcom,tuna-ufshc`), 6 LUNs (`sda`–`sdf`), `userdata` on `sda14` (220.5 GiB) `[V]` |

## Kernel and Mesa

- **Kernel (outside `linux-omamobile`):**
  [`alanwcurry-dev/linux`, branch `metroid-v19`](https://github.com/alanwcurry-dev/linux/tree/metroid-v19)
  at `3d8fbfe9b1cc`, 6 commits on top of
  [`MEIZU-22-SM8735-Development/linux`](https://github.com/MEIZU-22-SM8735-Development/linux)
  (`6d5bcf4962dc`, Linux `7.2.0+` with the SM8735 / `tuna` clock, pinctrl,
  interconnect, DPU 12.3, Adreno 825 and FDT import base):
  1. `scsi: ufs: qcom`: forbid runtime PM and aggressive power-collapse levels on
     `qcom,tuna-ufshc` (prevents UFS transfer hangs during boot);
  2. `drm/msm/dsi`: support multi-slice command packets (`qcom,mdss-dsc-slice-per-pkt`),
     `DRM_DSC_1_1_PRE_SCR` selection for DSC 1.1 panels, and `qcom,mdss-dsc-rc-override_v1`;
  3. `drm/panel`: `panel-boe-rm692j0.c` 120 Hz DSC 1.1 AMOLED driver;
  4. `Input: focaltech_ft3681_spi`: FocalTech `FT3681`/`FT3683G` CRC-Kermit SPI v2
     Touch Protocol v2 driver;
  5. `arm64: meizu-m2582`: `CONFIG_ARM64_NOTHING_METROID_BUILTIN_DTB` and `/reserved-memory`
     phandle preservation across live firmware FDT import;
  6. `arm64: dts: qcom`: `sm8735-nothing-metroid.dts`, `sm8735-nothing-metroid-memory.dtsi`,
     and `nothing_metroid_defconfig`.

  What keeps the kernel outside `linux-omamobile` for now: `linux-omamobile`
  does not carry the SM8735 (`tuna`) SoC series, and the upstream SM8735 base
  tree is built on Linux 7.2 rather than `linux-omamobile`'s 7.3-rc6 base.
  Build instructions and the config fragment are in [`kernel.config`](kernel.config).

- **Mesa (Adreno 825 userspace):** built for `aarch64` (`mesa` + `vulkan-freedreno`
  `1:26.2.6-1.1`) from
  [`MEIZU-22-SM8735-Development/mesa`, branch `meizu22-26.2.6`](https://github.com/MEIZU-22-SM8735-Development/mesa/tree/meizu22-26.2.6)
  at `724652601a5c` (Mesa 26.2.6 plus 3 Adreno 825 Freedreno/Turnip commits
  forcing `DRM_FORMAT_MOD_LINEAR` on shared buffers).

## Boot chain

- **Fastboot by buttons:** power off, then hold Volume Down + Power until
  Fastboot Mode appears; if a kernel crashes into Android Recovery,
  `adb reboot bootloader` returns to fastboot in ~5 s `[V]`.
- **Hands-free fastboot from Linux:** writing `0x04` to `spmi_sdam1/nvmem` at
  offset `72` (`0x48`) and triggering an immediate reboot drops directly into
  Fastboot Mode in ~2 s without button presses `[V]`.
- **RAM boot (`fastboot boot`):** ABL (`00265-PAKALA-1`, `FASTBOOT_PRODUCT=sun`)
  boots a header-v4 `boot.img` containing only the uncompressed arm64 `Image`.
  The board DTB (`qcom/sm8735-nothing-metroid`), the guarded initramfs
  (`CONFIG_INITRAMFS_FORCE=y`), and the kernel command line (`CONFIG_CMDLINE_FORCE=y`)
  are linked into `Image`, while `meizu-m2582-fdt.c` imports ABL's live DDR banks
  and firmware `/reserved-memory` carve-outs at early boot `[V]`. Stock `dtbo`
  and `vendor_boot` remain untouched.

## Slots and what is on them (`CONTRIBUTING.md` §3.1)

| Where | What is there now | How it got there |
| --- | --- | --- |
| Slot A (`_a`) | Stock Nothing OS 4.1 (`B4.1-260814-1733`, Android 16); remains the active boot slot (`current-slot: a`) and boots cleanly whenever `fastboot boot` is not used | Factory stock; never written `[V]` |
| `boot_b`, `init_boot_b`, `vendor_boot_b`, `dtbo_b`, `vbmeta_a`/`_b` | Stock Nothing OS 4.1 | Never written; every Linux trial (`m1`–`m14`, `v1`–`v19`) ran from RAM via `fastboot boot` `[V]` |
| Bootloader firmware (`xbl*`, `abl*`, `tz*`, `hyp*`, `aop*`, `cpucp*`, `shrm*`, `devcfg*`, `qupfw*`), `modem*`, `bluetooth*`, `dsp*`, `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `devinfo`, all 6 LUN GPTs | Stock | Never written `[V]` |
| `userdata` (`sda14`, 220.5 GiB) | Ext4 Arch Linux ARM + Omarchy 4.5.0 root (`LABEL=omamobile-root`) plus firmware extracted read-only from this phone's own partitions | Bootloader unlock (`fastboot flashing unlock`) wiped `userdata`; sparse root image written by hand with `fastboot flash userdata` on 2027-01-01 (before any §3.1 entry or `tools/install-phone` support; `device.conf` stays `ram-only`) `[V]` |

- **Pre-write read-only backup (2027-01-01):** taken from a guarded RAM-only
  Linux boot before `userdata` was written, covering critical non-`userdata`/non-`super`
  partitions (including `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `devinfo`,
  and slotted boot/firmware partitions), verified against on-device SHA-256
  checksums and stored off-device and off GitHub `[V]`.
- **Storage guard:** every `v1`–`v19` image embeds the repository's shared
  `initramfs/init` verbatim with `/etc/omamobile-ufs-rw` containing `userdata`
  alone, `/etc/omamobile-root-label` set to `omamobile-root`, and
  `/etc/omamobile-usb-recovery` set to `no`. `/dev/sda`'s whole-disk node is
  removed, `sdb`–`sdf` stay read-only at the disk level, and every partition
  except `userdata` (`sda14`) is set read-only (`ro=1`) before switch_root `[V]`.
- **Firmware provenance (zero blobs committed):** GPU/GMU firmware
  (`qcom/gen80000_sqe.fw`, `gen80000_aqe.fw`, `gen80000_zap.mbn`, `gen80600_gmu.bin`)
  was extracted read-only from `vendor_a` EROFS inside `super` (`sda7`); ADSP
  firmware (`qcom/tuna/adsp.mdt`, `adsp_dtb.mdt`, `battmgr.jsn`, `adspr.jsn`,
  `adsps.jsn`, `adspua.jsn`) and WCN7750 firmware (`qcom/tuna/wcn7750/*`) from
  `modem_a`; and Bluetooth firmware (`qca/ornbtfw10.tlv`, `ornnv10.bin`) from
  `bluetooth_a`, all onto the phone's own `userdata` root `[V]`.

## Hardware landmines discovered during bring-up

- **`vreg_ldod3` (`ldod3`):** `[V]` Any RPMh vote on `ldod3` stalls the SM8735
  APPS RSC and hangs/resets the phone (`v11`). Keep `vreg_ldod3` disabled and
  delete `vdd-supply` on `&panel`.
- **`PMR735d` `"k"` rails (`ldok1`–`ldok7`):** `[V]` Present in `cmd-db`, but
  voting `ldok*` from APPS RSC stalls the RSC and resets into recovery.
- **`vreg_s1g` (`pm_v6g_s1`):** `[V]` Low-voltage FTSMPS525 rail; voting 2.15–2.4 V
  resets the PMIC.
- **Narrow `min_uV == max_uV` on shared SMPS rails (`s1b`/`s2b`/`s3b`):** `[V]`
  Triggers an immediate boot-time RPMh vote in `regulator_register()`; use the
  wide voltage windows from stock's DT without `regulator-always-on`.
- **ARC regulators (`lcx.lvl`, `lmx.lvl`, `cx.lvl`, `mxc.lvl`) must live under
  `&apps_rsc`:** `[V]` `__rpmh_write()` dereferences `dev->parent` drvdata;
  placing ARC regulator nodes at `/` causes a NULL pointer dereference (`v18`).
- **`pcie_noc` (`interconnect@16c0000`):** `[V]` Enabling `pcie_noc` with active
  `xm_pcie3` QoS writes before its power domain/clocks are active stalls AXI at
  early boot (same class as `aggre2_noc` in `tuna.dtsi`).

## 2027-01-01: `v19` RAM-boot Omarchy milestone (`boot-metroid-omarchy-v19.img`)

Booted via `fastboot boot` (header v4, 30,310,400 bytes, SHA-256
`20dbc7ff8af9ae2d5b340f288b780f56631cf01da9005074414f0cdf9b8ad419`, kernel
`7.2.0+`), handing over through `initramfs/init` to Arch Linux ARM + Omarchy
4.5.0 on `userdata` (`sda14`).

| Subsystem | Result on `v19` |
| --- | --- |
| Boot & storage guard | `[V]` Boots cleanly from RAM via `fastboot boot`; `initramfs/init` removes `/dev/sda`, keeps `sdb`–`sdf` and all non-`userdata` partitions `ro=1`, verifies `LABEL=omamobile-root`, and switches root to `sda14` |
| USB networking & SSH | `[V]` `a600000.usb` DWC3 peripheral (`eUSB2` repeater + QMP USB3 PHY) brings up `1d6b:0104` CDC NCM (`usb0`, `172.16.42.1/24`) + ACM and `sshd` |
| Display (120 Hz KMS) | `[V]` `drm/msm` DPU 12.3 + DSI0 + `panel-boe-rm692j0` drives `1260x2800` @ 120 Hz (`2 LM / 2 DSC / 1 INTF`, widebus, `slice_height=70`, `slice_width=630`, `slice_per_pkt=2`, DSC 1.1 `DRM_DSC_1_1_PRE_SCR` + `rc_override_v1` `rc[11]=-10`, HS PPS). Panel rails: `vddio` (`ldob8` 1.8 V), `vddic` (TLMM GPIO 148 fixed 1.8 V), `vci` (`ldob19` 3.0–3.544 V) with warm-boot power-cycle. Live telemetry: `DCS 0x0a=0x9c`, `rc0=0/4/02 rc11=9/16/36 rc14=17/19/34`, `underrun: 0`. Crisp Omarchy 4.5.0 UI confirmed on screen |
| GPU (Adreno 825) | `[V]` `drm/msm` `gen8_6_0` + GMU v5.4.1 (`264`–`1150 MHz` OPPs) + Mesa `1:26.2.6-1.1` (`freedreno` + `vulkan-freedreno`) renders Hyprland and Quickshell (`llvmpipe` hit `SIGILL` on armv9, motivating hardware bring-up first) |
| Touchscreen | `[V]` `focaltech_ft3681_spi` on SPI4 (`spi0.0`) probes `chip_id=0x5672 fw=0x38` in FocalTech Protocol v2 (`84`-byte report, 8 B/pt at offset 4). Idle phantom-event noise dropped from 4,896 B/s (`v15`, Protocol v1 layout) to `0 B/s` (`v16`); tap and swipe verified live in Hyprland |
| Hardware buttons | `[V]` `pmic_pwrkey` (Power), `pmic_resin` (Volume Down) and `gpio-keys` (`pmxr2230_gpios` 6, Volume Up) register as `/dev/input/event*` |
| ADSP, battery, charging & USB-C PD | `[V]` Preserving `/reserved-memory` phandles (`adsp_mem` at `0x99e00000`, `adsp_dtb_mem` at `0x99d80000`) in `meizu-m2582-fdt.c` lets `qcom_q6v5_pas` (`remoteproc0`) boot `qcom/tuna/adsp.mdt` + `adsp_dtb.mdt`. In-kernel `qcom_pd_mapper` (`qcom,tuna`), `pmic_glink`, `qcom_battmgr` and `ucsi_glink` report live telemetry: `qcom-battmgr-bat` (`Charging`, `100%`, `4.334 V`, `-214 mA`, `32.0 °C`), `qcom-battmgr-usb` (`4.832 V`, `991 mA`), and `ucsi` (`3000 mA`) |

### Subsequent wireless WIP (`v23`–`v24`, not yet in `metroid-v19`)

- `[V]` **WPSS remoteproc (`remoteproc1`):** Nothing Phone (3) uses integrated
  WPSS `WCN7750` (AHB/SNOC hybrid-bus; `pcie@1c00000` is disabled in stock DT).
  On local modular test builds `v23`–`v24`, `qcom_q6v5_pas` (`remoteproc-wpss@97000000`)
  boots `qcom/tuna/wcn7750/wpss.mdt` cleanly to `running` in `0.28 s`.
- `[V]` **Wi-Fi 7 (`ath12k` AHB):** `ath12k_wifi7_ahb` (`17110040.wifi`) probes
  `wcn7750 hw1.0`, then WPSS stops at `ccpm_mhi.c:1213:mhi_transfer_image failed!`
  pending the fifth rail (`vdd-1.2-io` / `vreg_l2g` 1.2 V) and stock's
  `host-sol-gpio` (`132` vs `33`). Bluetooth (`uart14`, `qca/ornbtfw10.tlv`) is
  extracted and queued behind safe rail bring-up.

## 2027-01-01: stage 0 stock facts (read-only, prior to unlock)

Captured over `adb` without root on stock Nothing OS 4.1 (slot A, bootloader
locked), plus offline inspection of matching `Metroid_B4.1-260814-1733` stock
boot/vendor_boot/dtbo images:

- `[V]` Build `Nothing/Metroid/Metroid:16/BQ2A.250721.001-BP2A.250605.031.A3/2608141733:user/release-keys`,
  display ID `B4.1-260814-1733`, security patch `2026-08-01`, stock kernel
  `6.6.127-android15-8-g1a9b880d342b-ab15218529-4k`, bootloader `00265-PAKALA-1`,
  baseband `MPSS.DE.7.0-02698-PAKALA_GEN_PACK-1.152387.2.170946.5`.
- `[V]` Virtual A/B with dynamic partitions (`super`), first API level 35,
  `ro.boot.dtb_idx=16`, `ro.boot.dtbo_idx=123` (19 base DTBs, 127 DTBO overlays
  in stock `vendor_boot` v4 / `dtbo`).
- `[V]` Six UFS LUNs (`sda`–`sdf`):

| LUN | Partitions |
| --- | --- |
| `sda` | `userdata` (`sda14`), `super` (`sda7`), `metadata` (`sda12`), `persist` (`sda2`), `misc`, `keystore`, `frp`, `oem`, `ssd`, `rawdump`, `vbmeta_system_a`/`_b`, `vbmeta_vendor_a`/`_b` |
| `sdb`, `sdc` | `xbl_a`/`xbl_config_a`/`multiimg*_a`/`apdp` and `_b` |
| `sdd` | `cdt`, `ddr`, `ALIGN_TO_128K_1` |
| `sde` | `boot_a` (`sde12`)/`boot_b` (`sde44`), `init_boot_a` (`sde28`)/`init_boot_b` (`sde59`), `vendor_boot_a` (`sde23`)/`vendor_boot_b` (`sde55`), `dtbo_a` (`sde16`)/`dtbo_b` (`sde48`), `recovery_a`/`_b`, `vbmeta_a`/`_b`, `uefi_a`/`_b`, `abl_a`/`_b`, `aop*`, `tz`, `hyp`, `modem_a`/`_b`, `bluetooth_a`/`_b`, `dsp_a`/`_b`, `keymaster`, `devcfg`, `qupfw`, `imagefv`, `cpucp*`, `shrm`, `uefisecapp`, `pvmfw`, `vm-bootsys`, `devinfo` (`sde64`), `dpm` |
| `sdf` | `modemst1` (`sdf2`), `modemst2` (`sdf3`), `fsg` (`sdf4`), `fsc` (`sdf5`) |

## Not working or not tested yet

- **Wi-Fi 7 & Bluetooth (`WCN7750`):** WIP (`wpss.mdt` boots and `ath12k` probes
  on `v24`; MHI image transfer and UART14 `hci_qca` bring-up in progress).
- **Backlight service & DPMS cycle:** `systemd-backlight@backlight:ae94000.dsi.0`
  and repeated `unprepare`/`prepare` DPMS blank/wake cycles across panel + touch.
- **Audio, haptics, Glyph Matrix, sensors, cameras, NFC, GNSS, cellular modem,
  `s2idle` suspend, fingerprint:** not started.
- **Slot-B persistent boot:** not started; requires a `CONTRIBUTING.md` §3.1
  Qualcomm GPT slot-attribute entry, AVB footer verification, and `UFS_RW_LUNS="sde"`.
