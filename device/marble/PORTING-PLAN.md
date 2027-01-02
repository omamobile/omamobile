<!-- SPDX-License-Identifier: MIT -->
# Porting Plan — Xiaomi POCO F5 (`marble`, SM7475)

Status (2026-12-27): **G0–G5 complete** on retail POCO F5 Global (`23049PCD8G`, Visionox `36_0d_0b` panel, `7.3.7+ #25`, autonomous cold boot from `boot_a` with `tools/phone-smoke` passing `exit=0`).

Core constraint: **hard brick = device lost, Fastboot-only recovery, zero modifications to the Qualcomm boot chain or calibration/EFS partitions, bootloader always unlocked, never run `fastboot --set-active=b` when A/B slots differ.**

## Gate G0 — Verified Fastboot rollback (completed)
- [x] Official EEA Fastboot package (`OS3.0.4.0.VMREUXM`) verified (`flash_all.sh` checked: `anti_version=1`, `product: *marble`, keeps bootloader unlocked; never use `flash_all_lock.sh`).
- [x] Extracted vendor panel node `qcom,mdss_dsi_m16t_36_0d_0b_dsc_vid` from `dtbo.img` (confirmed Visionox variant differs from `36_02_0a` in power rail 1.25 V VDDD, reset sequence, and DCS init).

## Gate G1 — Offline kernel & DTB toolchain (completed)
- [x] Built `marble-7.3` (`Linux 7.3.7`) with `ARCH=arm64 LLVM=1`, `CONFIG_ARM64_FDT_HANDOFF=y`, and `CONFIG_BUILTIN_DTB_NAME="qcom/sm8475-xiaomi-marble"`.
- [x] Validated single-stage header-v4 kernel-only boot image packaging via `mkbootimg`.

## Gate G2 — RAM-only `fastboot boot` first light (completed)
- [x] Verified ABL header-v4 RAM boot via `fastboot boot` (zero flash, zero slot change).
- [x] Reached `/init` with `simpledrmfb` 1080×2400, 8 CPU cores, 11.17 GiB RAM, UFS disabled.
- [x] Fixed DWC3 USB SMMU fault by removing `iommu.passthrough=1` and enabling `CONFIG_USB_DWC3_DUAL_ROLE=y`; CDC NCM + SSH verified at `172.16.42.1`.

## Gate G3 — Read-only UFS backup & A/B parity audit (completed)
- [x] RAM-booted read-only UFS guard: Samsung UFS 3.1 detected, all 6 LUNs + 128 partitions locked `ro=1`, `writable=0`, `mounts=0`.
- [x] Double-SHA-256 verified off-phone backups of all calibration/EFS (`modemst1`, `modemst2`, `fsg`, `fsc`, `persist`, `devinfo`) and boot/firmware partitions stored outside git.
- [x] **Critical A/B parity audit:** 25 of 32 paired `*_a`/`*_b` partitions differ (including the entire Qualcomm boot chain). Never execute `fastboot --set-active=b`; keep Slot A active and keep `device.conf` at `BOOT_METHOD=ram-only`.

## Gate G4 — Full hardware bring-up in RAM (completed)
- [x] **G4a — Display (120 Hz DSC):** wrote `panel-xiaomi-m16t-36-0d-0b.c` + DT binding `xiaomi,marble-m16t-36-0d-0b.yaml`; verified sharp 1080×2400 @ 120 Hz output, brightness slider, and DPMS sleep/wake recovery.
- [x] **G4b — GPU & Touch:** verified Adreno 725 (`3d00000.gpu`, `extra/mesa` Freedreno + `vulkan-freedreno`, `min_freq=324 MHz`) and Goodix GT9916 SPI multitouch.
- [x] **G4c — Wi-Fi & Bluetooth:** verified QCA6490/WCN6855 (`ath11k_pci` + `hci_qca`) with persistent locally-administered MAC/BDADDR services.
- [x] **G4d — Audio, Battery, Haptics, Torch, SLPI Sensors, Cameras, USB Replug:**
  - [x] Stereo AW88263S speakers clean to 100% (`HiFi.conf` gain `3072` + PipeWire HPF `60-marble-speaker-dsp.conf`) + WCD9385 mic.
  - [x] Battery & charging telemetry (`qcom-battmgr-bat`).
  - [x] Haptics (`qcom-spmi-haptics.c` `FF_RUMBLE` + `FF_SINE` fix + `72-omamobile-feedbackd.rules` + `xiaomi,marble.json`).
  - [x] Rear torch (`pm8350c_flash` `white:torch` + `20-marble-torch.rules`).
  - [x] SLPI sensors (`remoteproc_slpi` + `hexagonrpc` + `iio-sensor-proxy` + `omamobile-sensors` async `HasAccelerometer` fix): auto-rotation and rotation-lock verified.
  - [x] Rear cameras (`OV64B40` 1x + `IMX355` 0.6x) via `/dev/dma_heap/system` + `libcamera 0.7.2-4.26` (`0063` sensor helpers & tuning YAMLs, separate PR) + `omacam-lenses.toml`.
  - [x] USB-C replug recovery (`80-marble-usb-replug.rules` + `marble-usb-replug`).
- [x] **G4e — Full Omamobile OS session:** verified non-destructively over USB NFS-root first, then deployed to `userdata` (`sda33`, auto-expanded to `221 GiB`).

## Gate G5 — Permanent autonomous boot (completed)
- [x] RAM-tested final image (`boot-marble-g5-final.img`, `7.3.7+ #25`) and confirmed all subsystems with owner before flashing.
- [x] Flashed `boot_a` only (Slot A active, unlocked bootloader verified); verified cold autonomous boot in 5 s, `0` failed systemd units, and `tools/phone-smoke` passing (`exit=0`).
- [x] Documented remaining open work (modem/GNSS/NFC, `s2idle` suspend, front camera & autofocus/CCM, fingerprint) in [NOTES.md](NOTES.md).
