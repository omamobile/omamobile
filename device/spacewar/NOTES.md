<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (1) (spacewar) bring-up notes

Stage 0: stock facts from one retail Nothing Phone (1), read over adb without
root, newest first. Nothing has been written to the phone. Captures
(`getprop`, the partition map, `/proc`) stay off the repository, in
`~/android/reference/`; the facts from them are quoted here, without serial
numbers, the IMEI, MAC addresses or the verified-boot digest. Dates are US
Eastern (UTC−5).

## 2026-11-11: stock facts (read-only, adb, no root)

The phone was on stock Android 15 with a locked bootloader, booted from
slot A. `bin/omamobile capture spacewar-stock` ran with the shell user
(uid 2000), so no device tree, `dmesg` or memory map was taken; those need
root or a booted kernel.

- Model: `A063` (`ro.product.model`), device `Spacewar`
  (`ro.product.device`), manufacturer Nothing.
- SoC: `SM7325` (`ro.soc.model`), Snapdragon 778G+ class. The stock platform
  names are `lahaina` (`ro.board.platform`) and `yupik`
  (`ro.boot.product.vendor.sku`); mainline calls the SoC `sm7325`, and the
  board's device tree is upstream, `sm7325-nothing-spacewar.dts` with the
  compatible `nothing,spacewar`, `qcom,sm7325`.
- CPU: 8 cores, four `0xd05` (Cortex-A55) and four `0xd41` (Cortex-A78).
- RAM: 8 GB (`ro.boot.ddr_size` 8192; `MemTotal` about 7.1 GiB).
- GPU: Adreno (`ro.hardware.egl`, `ro.hardware.vulkan`).
- Build: `Nothing/Spacewar/Spacewar:15/AQ3A.240929.001/2606181045`, display
  id `V3.2-260618-1045`, security patch 2026-07-01. This is the last
  update Nothing ships for this phone (end of software support, July 2026).
- Vendor and boot image fingerprints still say Android 11
  (`RKQ1.230824.001`): the vendor side is the launch-era base, so its
  firmware and kernel interface are older than the system.
- Stock kernel: `5.4.289-qgki`.
- Bootloader: `00872-LAHAINA-2.487493.1` (`ro.boot.bootloader`). Baseband
  `MPSS.HI.4.3.3-00781-LC_ALL_PACK-1`.
- Boot state: `ro.boot.flash.locked` 1, `verifiedbootstate` green,
  `vbmeta.device_state` locked, `veritymode` enforcing, AVB 1.1/1.0.
  **The bootloader is locked.** Unlocking it wipes `userdata`; that needs the
  owner's decision and "OEM unlocking" allowed in the developer options.
  Nothing has been unlocked.
- A/B with virtual A/B (`ro.virtual_ab.enabled` true), dynamic partitions
  (`super`), first API level 31. Slot suffix `_a` at capture.
- Devices (from the boot properties): UFS host `1d84000.ufshc`
  (`ro.boot.bootdevice`), USB controller `a600000.dwc3`
  (`ro.boot.usbcontroller`), console `ttyMSM8` (`ro.boot.console`).
- Device-tree selection: `ro.boot.dtb_idx` 19 and `ro.boot.dtbo_idx` 62.
- Encryption: file-based, metadata encryption (`dm-default-key`).

### Partitions

Read from `/dev/block/by-name` (names and the block device behind each; sizes
and slot state come from `fastboot getvar all`, not taken yet). Storage is
UFS, spread over six LUNs:

| LUN | Holds |
| --- | --- |
| `sda` | `userdata` (`sda10`), `super`, `metadata`, `persist`, `misc`, `keystore`, `frp`, `vbmeta_system_a`/`_b`, `ssd` |
| `sdb`, `sdc` | `xbl_a`, `xbl_config_a` and `xbl_b`, `xbl_config_b` (one LUN per slot) |
| `sdd` | `cdt`, `ddr` |
| `sde` | the slotted firmware and boot images: `boot_a`/`boot_b`, `vendor_boot_a`/`_b`, `dtbo_a`/`_b`, `vbmeta_a`/`_b`, `abl_a`/`_b`, `aop`, `tz`, `hyp`, `modem`, `bluetooth`, `dsp`, `keymaster`, `devcfg`, `qupfw`, `imagefv`, `cpucp`, `shrm`, `uefisecapp`, and others; also `devinfo`, `dip`, `splash`, `limits`, `logfs`, `storsec`, `secdata`, `qmcs` and the rest |
| `sdf` | `modemst1`, `modemst2`, `fsg`, `fsc` (the modem's calibration and NV) |

What this means for the port:

- **`boot_*` and `userdata` are on different LUNs** (`sde` and `sda`), the
  same split as the OnePlus 13 and the OnePlus 6: the shared init's
  `sda`-only guard would keep `boot_b` read-only, so the guard's second-LUN
  list (`UFS_RW_LUNS`) applies.
- **There is no `init_boot`**: this is a launch-Android-12 phone with a
  `boot` and a `vendor_boot` partition and a separate `dtbo`. The boot image
  header version isn't known yet (it takes the images, which a locked phone
  doesn't give without root or a fastboot read-back).
- **Slot flags on a Qualcomm A/B phone live in the GPT attributes**, so
  marking slot B bootable would be a narrow, per-device exception:
  CONTRIBUTING.md §3.1 describes it for Qualcomm A/B phones, and no device
  has an entry yet. None is written here, and none will be until this
  device's entry exists.
- `modemst*`, `fsg`, `fsc`, `persist`, `devinfo`, `xbl*`, `abl*` and
  `vbmeta*` are never written (AGENTS.md).

## Kernel: what upstream already has

The published kernel tree (a 2026-10-18 snapshot, v7.3 base) already carries
the board:

- `arch/arm64/boot/dts/qcom/sm7325-nothing-spacewar.dts` (1459 lines;
  authors Eugene Lepshy and Danila Tikhonov) and `sm7325.dtsi`, with
  `nothing,spacewar` in the binding.
- In that file: the display (a Visionox RM692E5 panel on DSI), the GPU and
  its zap shader, UFS, USB with the HS PHY, Wi-Fi, the four remoteprocs
  (ADSP, CDSP, modem, WPSS), the IPA, the PMICs (PM7325, PM8350B, PM8350C,
  PMK7325) with the ADC and RTC, the power and volume keys, the flash LED,
  and the CCI buses for the cameras.
- **The touchscreen is only a comment** (`focaltech,ft3680`, on SPI 13): there
  is no node and no driver in the tree. That is the first piece of kernel work
  this port needs.
- Not looked at yet: audio (the DT has the Q6 AFE/ASM DAI nodes), sensors,
  Bluetooth, NFC, the Glyph LEDs, the fingerprint sensor, the modem's
  firmware names and the camera sensors.

## Plan

Following CONTRIBUTING.md §5 and `device/enchilada/NOTES.md` as the
template for a Qualcomm A/B phone with `boot` and `vendor_boot`:

1. **Stock facts, bootloader side (needs the phone in fastboot).**
   `fastboot getvar all`: partition sizes, slot state, bootloader version.
   Reading it means rebooting the phone into the bootloader, which asks the
   owner first (AGENTS.md).
2. **A decision on the bootloader.** Nothing runs until it is unlocked; that
   wipes `userdata` and the owner decides it. The factory firmware for this
   exact build (Android 15, `V3.2-260618-1045`) has to be kept as the way
   back.
3. **A full read-only backup** of every partition but `userdata` and `super`
   (CONTRIBUTING.md §3.3), checked against checksums taken on the phone,
   stored outside the repository.
4. **RAM-only first light**: this tree's kernel with the upstream DTB, booted
   with `fastboot boot` so nothing is written, to see what lights up (USB,
   the framebuffer, UFS read-only).
5. **A CONTRIBUTING.md §3.1 entry** for this phone, in its own pull request,
   before any slot-B write.
6. The touchscreen driver, then the display, GPU, Wi-Fi and the rest, one
   change per boot (§3.6).
