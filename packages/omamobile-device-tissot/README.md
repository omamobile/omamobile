<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-tissot

Device package for the Xiaomi Mi A1 (`tissot`, Qualcomm MSM8953 / Snapdragon 625).

- `10-omamobile-storage.rules`: hides eMMC raw block, boot, GP, RPMB, and non-`userdata` partitions from UDisks and sets `MODE="0000"`.
- `20-omamobile-tissot-hardware.rules`: grants the `video` group write access to backlight and `aw2013` notification LED `brightness`, and tags the FocalTech touchscreen.
- `omamobile-rmtfs-links` + `rmtfs.service.d/10-omamobile-tissot-ro.conf`: links `modemst1`, `modemst2`, `fsg`, and `fsc` into `/var/lib/rmtfs` only when sysfs `ro == 1`, keeping `rmtfs` in read-only shadow mode (`-r`).
- `omamobile-tissot-wifi-nv` extracts only `WCNSS_qcom_wlan_nv.bin` from the read-only `persist` partition with `debugfs`. It stages the calibration file in runtime tmpfs at `/run/omamobile/WCNSS_qcom_wlan_nv.bin`, symlinked from `/usr/lib/firmware/wlan/prima/WCNSS_qcom_wlan_nv.bin`.
- `omamobile-tissot-boot-ready` clears the persistent development boot marker after `usb0` has `172.16.42.1/24` and `sshd.service` is active. If either check fails, the marker keeps the next boot in RAM rescue.
- `omamobile-charge-feedback`: plays a short connect/disconnect sound (and pulses a vibrator LED when a haptics driver exposes one) on USB charge state changes, like stock Android. Watches `qcom-smbchg-usb/online` via a polling system service; sound goes through the session user's PipeWire session. The tones are synthesized by `src/charge-tone.py` at packaging time into `/usr/share/sounds/omamobile/`, so no binary audio is committed.
- `omamobile-usb-mode` switches the initramfs USB gadget between `charging` (charge only), `ncm-acm` (the default USB networking and serial console), `ncm` (USB networking only) and `tether` (USB networking with DHCP and masquerading). Tethering adds `/etc/systemd/network/15-usb-tether.network`, which takes priority over the packaged static config and keeps `172.16.42.1/24` on `usb0`. The boot service applies networking modes saved in `/etc/omamobile/usb-mode` before systemd-networkd configures `usb0`. The helper restores the previous wiring if USB fails to bind. Run `sudo omamobile-usb-mode set <mode>` locally. The service template also permits local active sessions to start one of the four mode units through polkit.
  - MTP needs a FunctionFS responder. The development phone's Arch repositories provided the `libmtp` and `gvfs-mtp` clients. Adding a responder would also require `CONFIG_USB_FUNCTIONFS` and a FunctionFS directory in the gadget.
  - ADB needs a phone-side `adbd` daemon. The `android-tools` package provides the host client. An `adbd` over USB networking would also need key provisioning and a firewall rule limited to `usb0`.
  - OTG host mode needs the controller's DT role and VBUS control restored. The gadget currently runs with `dr_mode="peripheral"`.
- `ucm2/` contains the ALSA profile for the internal speaker (external MAX98927 on `QUIN_MI2S_RX`, MultiMedia1/3) and internal and headset microphones. The speaker routing and mixer values come from the vendor’s `mixer_paths_mtp.xml` on slot A, translated to the kernel codec controls. The revised audio kernel sets the card driver to `msm8953` and the model to `Xiaomi Mi A1`. Capture requires its TERT MI2S pin setup.
- `omamobile-gpu-pm.service` sets a 400 MHz Adreno 506 clock floor because it stopped hangchecks during Chromium use on the development kernel. The 10-second autosuspend delay reduces runtime PM cycling.

`charging` disables USB networking and serial for the rest of the current
boot, unless you choose another mode locally. On the next boot, the gadget
returns to the previously saved networking mode or the `ncm-acm` default.
A saved `charging` value from an earlier package also falls back to
`ncm-acm`.

[linux-omamobile#408](https://github.com/omamobile/linux-omamobile/pull/408)
enables WCNSS, and
[linux-omamobile#445](https://github.com/omamobile/linux-omamobile/pull/445)
adds ADSP and the MSM8953 sound card. The tissot device tree leaves MSS
disabled, so the package masks `pd-mapper.service`. On the earlier
development kernel, speaker playback was silent and mic capture involved
an interim userspace workaround. Audio with the revised kernel
and `pd-mapper.service` masked has yet to be checked on hardware.

## Owner firmware

Build this package by name with `tools/build-packages omamobile-device-tissot`.
Firmware is staged separately from the owner's local image copies and stays
outside the package database. Keep the firmware and the staging directory
outside the checkout.

Use a local directory with these files from tissot images:

- `modem/` contains the `image/` directory contents from the owner's
  `modem_a` image. The extractor uses `mba.mbn`, and the `adsp`, `modem`,
  `venus` and `wcnss` MDT headers and segments.
- `firmware/` contains the `/firmware` directory contents from the owner's
  vendor image. The extractor uses `a506_zap.mdt` and its segments, and
  copies `a530_pfp.fw`, `a530_pm4.fw` and the `wlan/prima/WCNSS_qcom_cfg.ini`
  and `WCNSS_cfg.dat` files if present. The per-handset Wi-Fi NV still comes
  from the package's read-only `persist` service at boot.

An existing local capture with this layout can be reused. To prepare the
same layout from a FAT modem image and a raw ext4 vendor image, use
`mcopy` (mtools) and `debugfs` (e2fsprogs) on the host. If the vendor image
is sparse, convert a copy with `simg2img` first.

```sh
modem_image=/absolute/path/to/modem_a.img
vendor_image=/absolute/path/to/vendor.raw.img
owner_files=$(mktemp -d)
mkdir "$owner_files/modem"
mcopy -n -i "$modem_image" '::/image/adsp.*' '::/image/modem.*' \
  '::/image/venus.*' '::/image/wcnss.*' '::/image/mba.mbn' "$owner_files/modem/"
(cd "$owner_files" && debugfs -R 'rdump /firmware .' "$vendor_image")

firmware_stage=$(mktemp -d)
tools/extract-vendor-firmware -d tissot -o "$firmware_stage" "$owner_files"
(cd "$firmware_stage/usr/lib/firmware/updates" && \
  sha256sum -c "$firmware_stage/vendor-firmware.sha256")
```

Add the verified `usr/` tree to an offline Omamobile root filesystem for
the phone before boot, retaining `usr/lib/firmware/updates` so the kernel
finds these files ahead of the distribution's firmware. The destination
should be the staged root on the host.

```sh
offline_root=/absolute/path/to/staged-omamobile-root
tar -C "$firmware_stage" --owner=0 --group=0 --numeric-owner -cf - usr |
  sudo tar -C "$offline_root" --no-overwrite-dir -xf -
(cd "$offline_root/usr/lib/firmware/updates" && \
  sha256sum -c "$firmware_stage/vendor-firmware.sha256")
```

Keep persistent phone writes on hold pending the maintainer's review.
When migrating a development build whose package owned the old firmware
paths, stage the new firmware update tree before replacing that package.

## Manual GPU hang capture

From a checkout on the phone, run
`sudo device/tissot/bringup/omamobile-hangwatch`. It writes a private
one-shot capture under `/tmp` for the next GPU hangcheck. `--suspend` also
attempts suspend after arming a 60-second RTC wake alarm with `rtcwake`.
