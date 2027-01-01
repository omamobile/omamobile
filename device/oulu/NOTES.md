<!-- SPDX-License-Identifier: MIT -->
# Moto Edge 2025 (oulu) bring-up notes

Device: Motorola Moto Edge 2025 XT2519V, codename `oulu`, MediaTek MT6878
(MT6878 SoC, 8 GB RAM, 256 GB UFS, 1220x2712 CSOT/Tianma NT37706 120 Hz).
Kernel source and DTS live in the companion `linux-omamobile` PR (complete
fresh-install branch `oulu-fresh-install` / tag
`oulu-fresh-install-20261221`, tag object
`cc47e1323d33429ae8cd1987600effcd10bcafc6`, commit
`b2cdada4beab906362c11a3bff7d2ae41dd6b5d2`, tree
`aa8d58e3b973a34b76b4d261bd3f56ae1fe20765`, 302 commits on base
`228a3870510e...`, release `7.3.0-rc6-omamobile-push1-gb2cdada4beab`); this repository carries the device
descriptor, kernel config fragment, device package, boot-image/initramfs
support, install helpers and firmware tools.

## Install

The fresh-clone source-build install is in [INSTALL.md](INSTALL.md). The
base device package is `packages/omamobile-device-oulu` 0.2.4-4, carrying the
boot, display, touch, Wi-Fi, Bluetooth, audio and other base userspace
configs/helpers; camera, modem, fingerprint and NPU userspace are split into
separate pull requests.

## Verified on the phone

These results were observed on the reference XT2519V during bring-up with
the dependency PRs merged (storage guard, Mesa G615 row, libcamera patches);
they are not claims about untested hardware:

- **Boot / storage:** slot B `boot`/`init_boot`/`vendor_boot` + ext4
  `userdata` root (label `omamobile-root`), initramfs storage guard discovers
  the main UFS LUN by `PARTNAME`, leaves only `boot_b`, `init_boot_b`,
  `vendor_boot_b`, `userdata` writable and every other UFS disk/partition
  read-only; root grows to fill `userdata` on first boot.
- **USB / first boot:** USB NCM + ACM gadget, root SSH at `172.16.42.1`
  during both initramfs rescue/install and the Arch root; `omamobile-firstboot`
  creates the owner account and deletes its answers file.
- **Display + touch:** mainline DRM/DSI panel at 1220x2712@120 Hz, Hyprland
  responsive, Goodix GT9916S multitouch (user-confirmed).
- **GPU:** Panthor loads and renders at the 485 MHz thermal-safe devfreq cap
  with the Mesa G615 model row; no GPU thermal zone yet.
- **Audio:** MT6369 codec + MT6878 AFE machine card `mt6878mt6369`; both
  AW88261 amplifiers probe and load their ACF; speaker playback/capture and
  PipeWire work (UCM routing included); speaker protection and the DMIC/NFC
  GPIO conflict remain open.
- **Wi-Fi / Bluetooth / GNSS:** MT7921/MT6637 Wi-Fi, BT and GNSS connsys
  bring-up verified with the owner-extracted firmware/config on the phone;
  connfem/FEM and RF calibration quality remain open. On a fresh install the
  device package's enabled first-boot `omamobile-oulu-wifi-nvram.service`
  reads the phone's own `nvram` partition read-only (sysfs `ro=1`), extracts
  `nvdata/APCFG/APRDEB/WIFI` to
  `/usr/lib/firmware/updates/mediatek/mt6878-wifi-nvram.bin` (deriving a
  stable locally-administered MAC when the stock MAC bytes are zero), and
  rebinds `mt7921_soc` if it failed to probe; no owner-pre-extracted file is
  needed. This path is validated offline with synthetic nvram fixtures; the
  first-boot on-device run is still an owner step.
- **Cameras:** all four sensors (IMX896 main, S5KJNS front/UW, S5K3K1
  telephoto) and their VCMs enumerate and capture through libcamera's
  simple pipeline with the software ISP; focus ACK was observed on all
  four. Preview fps/quality, LSC/CCM calibration and hardware-ISP parity
  remain open (main ~30 fps at 2048x1152, tele/UW/front ~7.5-10 fps at
  full resolution).
- **Charging / thermal:** battery/charger telemetry, 50 % charge cap,
  thermal zones and a 11/0 thermal-soak passed; full PD/PPS/wireless
  charging validation is not claimed.
- **APU / TEE / modem diagnostics:** the early APU T0-T5 command-path probe
  passed with a handcrafted model path. Userspace NPU tools and compiled-model
  inference evidence are recorded only in the separate NPU pull request; no
  inference claim is made here. TEE T2 and JIIOV sensor probe pass (owner
  fingerprint closure/enrollment missing); CCCI probe T2 passes with radio
  off (calls/SMS/data unsupported).

## Explicitly not working / not claimed

- Modem telephony (calls, SMS, mobile data; T3/IMS not attempted),
  fingerprint unlock/auth (owner-side TA/mcRegistry closure missing),
  SCP sensors, NFC, video codecs/VCP, suspend/auto-sleep, USB host/OTG/dock.
- Keys, haptics and torch have drivers/DTS but lack full physical
  validation.
- Wi-Fi NVRAM is phone-specific and not in the factory firmware zip; the
  first-boot read-only extractor handles it on the phone (offline-tested;
  on-device first-boot confirmation pending). Other per-phone calibration and
  vendor firmware still come from the owner's own stock firmware.
- Release bundle/guided install (`tools/install-phone`, `tools/make-bundle`)
  does not yet accept `BOOT_METHOD=mtk-lk`; fresh installs use the
  source-build flow in [INSTALL.md](INSTALL.md).
- Kernel package boot hook (`omamobile-boot-update`) is not wired for
  `mtk-lk`; kernel updates are reflashed with `oulu-install flash-boot`.

## Files in this repository

- `device.conf` — descriptor (MTK LK v4 layout, storage guard allowlist,
  root label, install text).
- `kernel.config` — kernel config fragment merged by `bin/omamobile kernel`.
- `INSTALL.md` — exact fresh-clone build and install commands.
- `oulu-install`, `oulu-install-stream`, `verify-device.sh` — host install
  and identity-gate helpers.
- `firstboot/` — answers-file generator and laptop USB-network helper.
- `packages/omamobile-device-oulu/` — base device userspace package
  (0.2.4-4, including `omamobile-oulu-wifi-nvram` and its enabled first-boot
  oneshot).
- `tools/extract-oulu-firmware`, `tools/build-oulu-firmware-overlay`,
  `tools/install-oulu-firmware-overlay` — owner-side firmware staging from
  the user's own stock firmware (never committed/distributed).
- Companion pull requests carry `bin/omamobile` (`mtk-lk` images), the
  multi-LUN storage guard, the Mesa G615 row, libcamera patches, and the
  camera/modem/fingerprint/NPU userspace packages.

## Safety rules

- Only write slot B's `boot_b`, `init_boot_b`, `vendor_boot_b` and
  `userdata`. Never write `preloader`, `lk*`, `vbmeta*`, `dtbo*`, `super`,
  `misc`, `metadata`, `modem*`, `persist`, `nv*`, calibration partitions,
  GPT, or slot A. Never relock the bootloader.
- Unlocked bootloader only; use fastboot 34.0.5 (newer versions hang probing
  `super` on this phone). One host process on the USB device at a time.
- Stock Android boots slot B on this phone: installing replaces it; the way
  back is restoring stock slot B boot images + a factory data reset.
- Never commit vendor blobs/firmware/calibration, serials, IMEI, MAC/BT
  addresses, SSIDs or tokens. The firmware overlay lives under gitignored
  `out/`.
