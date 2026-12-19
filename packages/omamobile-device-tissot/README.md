<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-tissot

Device package for the Xiaomi Mi A1 (`tissot`, Qualcomm MSM8953 / Snapdragon 625).

- `10-omamobile-storage.rules`: hides eMMC raw block, boot, GP, RPMB, and non-`userdata` partitions from UDisks and sets `MODE="0000"`.
- `20-omamobile-tissot-hardware.rules`: grants the `video` group write access to backlight and `aw2013` notification LED `brightness`, and tags the FocalTech touchscreen.
- `omamobile-rmtfs-links` + `rmtfs.service.d/10-omamobile-tissot-ro.conf`: links `modemst1`, `modemst2`, `fsg`, and `fsc` into `/var/lib/rmtfs` only when sysfs `ro == 1`, keeping `rmtfs` in read-only shadow mode (`-r`).
- `omamobile-tissot-wifi-nv` + `omamobile-tissot-wifi-nv.service`: mounts `persist` (`ro == 1`) with `-o ro,nosuid,nodev,noexec` at boot, copies `WCNSS_qcom_wlan_nv.bin` into runtime tmpfs (`/run/omamobile/WCNSS_qcom_wlan_nv.bin`, symlinked from `/usr/lib/firmware/wlan/prima/WCNSS_qcom_wlan_nv.bin`), and unmounts `persist` immediately so no device-specific calibration file sits in the package.
- `omamobile-charge-feedback`: plays a short connect/disconnect sound (and pulses a vibrator LED when a haptics driver exposes one) on USB charge state changes, like stock Android. Watches `qcom-smbchg-usb/online` via a polling system service; sound goes through the session user's PipeWire session. The tones are synthesized by `src/charge-tone.py` at packaging time into `/usr/share/sounds/omamobile/`, so no binary audio is committed.
- `omamobile-usb-mode` + `omamobile-usb-mode.service` (+ the `omamobile-usb-mode@<mode>.service` template the polkit rule `52-omamobile-usb-mode.rules` guards, same pattern as the Settings app's ssh-wifi unit): Android-style "Use USB for" switching of the initramfs configfs gadget `g1`. Modes: `charging` (gadget unbound from the UDC, charge only), `ncm-acm` (the default NCM + ACM wiring), `ncm` (NCM only), and `tether` (NCM only, plus a networkd drop-in `/etc/systemd/network/15-usb-tether.network` with `DHCPServer=`/`IPMasquerade=`/`IPForward=` on the same 172.16.42.1/24 address; `15-` sorts before the packaged static `20-usb-gadget.network` and networkd applies only the first matching `.network` file, so tether replaces the static config while the drop-in exists and removing it restores it — no packaged file is overwritten). The choice is saved to `/etc/omamobile/usb-mode`; `omamobile-usb-mode.service` (oneshot, after `network-pre.target`/`systemd-udev-trigger.service`, before `systemd-networkd.service`) applies it at boot, and is a no-op when the gadget already matches the initramfs default. Reconfiguration unbinds the UDC, adjusts the `configs/c.1` function links, and rebinds, rolling back to the old wiring if the bind fails.
  - No `mtp` mode, deliberately not faked: checked on the phone with `pacman -Ss mtp`, no FunctionFS MTP responder exists in the Arch repos there — `umtprd` is not found at all, and the installed `libmtp`/`gvfs-mtp` are MTP *clients* (they talk to a phone, they do not serve files as one). Future steps, in order: (1) add an `umtprd`-style responder to the omamobile repos (upstream umtprd, FFS-based, needs `CONFIG_USB_FUNCTIONFS` — see below — plus a small config sharing the session user's home, mounted at e.g. `/dev/usb-ffs/mtp`), (2) create its FunctionFS function dir under `g1/functions` in the helper, (3) add the `mtp` token to the helper, the polkit regex, the Settings backend and page. Until then there is no token, and any tooling must not pretend otherwise.
  - No USB-debugging/ADB mode either, same rule: `pacman -Fl android-tools` (37.0.1-1) lists `/usr/bin/adb` — the *client* — and no `adbd` anywhere; `android-tools-fsutils` is unrelated filesystem tools, and `pacman -F adbd` finds only a waydroid apparmor config. A TCP `adbd` on usb0:5555 (Android's Wi-Fi-debugging transport carried over the existing NCM gadget, no kernel change) would need a daemon built from AOSP source, or a packaged upstream minimal adbd, plus key provisioning (`adbkey`/`adbkey.pub` under a service StateDirectory) and a ufw rule limited to usb0. The Settings USB page shows the row disabled with this reason instead of pretending to toggle it.
  - Deferred to a kernel cycle, not this userspace change: the OTG host role. Ours is userspace-only so `dr_mode` stays `peripheral`; the Android build on slot A runs `dwc3` as `dr_mode="otg"`, `maximum-speed="high-speed"`, with `extcon=<&qpnp_smbcharger>` (vbus from the smbcharger OTG regulator). A host role needs that DT/extcon restoration first; `CONFIG_USB_FUNCTIONFS` is also unset on the current kernel, which an FFS-native `adbd` (over USB rather than over NCM/TCP) would need. TCP-over-NCM, if an `adbd` ever lands, is the cheaper of the two: no kernel change, works over the gadget that already enumerates, host side is `adb connect 172.16.42.1:5555` — at the cost of the auth/key provisioning above.
- `ucm2/`: ALSA UCM2 profile for the internal speaker (external MAX98927 PA on `QUIN_MI2S_RX`, MultiMedia1/3), with routing/mixer values from the vendor's `mixer_paths_mtp.xml` on slot A translated to mainline codec control names (`Digital Volume`, `Boost Output Voltage` 8.5V, `Speaker Volume` 5). The companion kernel's `msm8953` sound card and `Xiaomi Mi A1` model use `conf.d/msm8953/Xiaomi Mi A1.conf` or `conf.d/msm8953/msm8953.conf` (driver fallback). The earlier `sdm660`, `sm8250` and `qcom-apq8016-sbc` aliases load the same profile. Speaker output was silent on the earlier development kernel and remains to be checked with the revised kernel.

A saved `charging` mode disables the USB gadget at every boot, including NCM
networking and ACM serial. Select `ncm-acm` locally on the phone to restore them.

The package masks `pd-mapper.service` for the kernel in
[linux-omamobile#408](https://github.com/omamobile/linux-omamobile/pull/408).
That kernel enables ADSP and WCNSS, while the tissot device tree leaves the
MSS modem remoteproc disabled. Microphone routing is in UCM2. Capture also
requires the companion kernel's TERT MI2S pin setup.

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
