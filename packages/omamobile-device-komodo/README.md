<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-komodo

Experimental first-light support for the Google Pixel 9 Pro XL (`komodo`,
Tensor G4 / `zumapro`). This package and descriptor are for development only;
Komodo is not a supported installer or release target.

The descriptor follows the first-light metadata recorded in
[#567](https://github.com/omamobile/omamobile/pull/567). Its selected
development overlays only enable touchscreen and GPU nodes described by the
matching kernel board DTS. They are for attended experimental images, not a
supported release. The GPU overlay is usable only with this package's guarded
GPU start service: it writes a persistent attempt marker before loading
Panthor, while a modprobe blacklist prevents an earlier modalias load, and
leaves the GPU disabled on the next boot if the probe does not complete.
Internal Wi-Fi is not in the selected overlays: it comes from the
kernel's board device tree (BCM4390 on pcie_1 through brcmfmac).

The package installs the device descriptor, USB networking configuration,
and the guarded GPU/root-ready services used by the one-device bring-up. It
contains no firmware, raw captures, phone identifiers, or per-device data.
The descriptor's NV partitions are for read-only backup/check tooling; they
are never placed on Linux's write allow-list.

## Not in this package yet

- Calls, SMS and IMS (data-only modem bring-up; the modem start is opt-in).
- Suspend with the modem up; suspend stays on s2idle
  (`/usr/lib/systemd/sleep.conf.d/10-omamobile-komodo.conf`).
- Cameras: the kernel camera support and libcamera's komodo tuning are
  separate pull requests.
- Fingerprint: `omamobile-fingerprint`, separately.
- Sensors beyond what the AoC's USF serves; GNSS fix unverified.
- The fuel gauge's model, so the battery percentage is an estimate after the
  gauge's power-on reset.
- Wi-Fi ASPM L1 is opt-in (see Idle power).

## Idle power

Needs `clk_acpm`'s `mif_khz` (omamobile/linux-omamobile#466) for the memory
rate; without it only the frame and Wi-Fi parts run.

The idle power service sets `gs_decon.screen_off=1` when the built-in
display driver exposes the parameter and its current value is zero.
On the next DPMS off the controller stops sending black frames. DPMS on
restarts them. This leaves the panel initialized, the modem online and
Wi-Fi connected. It does not enable system suspend.

Wi-Fi's PCIe link to L1 is opt-in: set `OMAMOBILE_KOMODO_WIFI_L1=1` in
`/etc/omamobile/komodo-idle-power.conf` (about 25 mA less, two runs each way).

To opt out of the frame stop, set `OMAMOBILE_KOMODO_STOP_FRAMES=0` in
`/etc/omamobile/komodo-idle-power.conf` and restart
`omamobile-komodo-idle-power.service`. Stopping the service restores the
default if the service changed it. The setting applies on the next blank.

## Haptics

The udev rule marks the `cs40l26_vibra` input event device for feedbackd
and gives the active seat access. It only takes effect when the kernel
registers that device. The board description and the `cs40l26.wmfw` DSP
firmware are separate prerequisites.

`omamobile-komodo-haptics.service` loads the driver behind a hang marker,
as on the other Pixels (the driver is blacklisted otherwise): a boot that
hangs in the probe leaves `/var/lib/omamobile/komodo-haptics-started`, and
later boots keep haptics off until `omamobile-komodo-haptics-start --retry`.
The motor was checked through feedbackd on the phone (2026-12-21, with the
driver loading straight at boot; the marker path has not run on the phone
yet). The module option caps each hardware effect at 100 ms in case the
stop event is lost.

## NFC

The ST54L at 0x08 on HSI2C9 comes up as `nfc0` through nxp-nci once the
device tree describes it with its chip enable (gpa0-1) held high and the
PMU's clock pad as its clock, and nxp-nci carries the ST54L's boot wait
and runs the clock only while the adapter is on (kernel patches outside
this package). Checked on the phone 2026-12-21: the adapter powered up and
read a contactless card.

`/usr/lib/systemd/system-sleep/omamobile-komodo-nfc` is the 9a's sleep
hook: it stops neard's poll loop before a sleep and starts it again after,
because on the 9a polling through s2idle reset the phone. It does nothing
without neard or with the adapter off. Powering the adapter off across the
sleep runs only while `/etc/omamobile/nfc-power-off-across-sleep` exists.
Log: `/var/log/omamobile/nfc-sleep.log`. A sleep with NFC on has not been
tried on this phone yet.

## Modem

`omamobile-komodo-modem-up` brings up mobile data only (no calls or SMS).
It is opt-in: enable `omamobile-komodo-modem-boot.service`. It needs a
kernel with the gs201-cp Zumapro reset after PHY power-on
(omamobile/linux-omamobile#425): without it the link's power reset hung
this phone. The kernel exposes nothing the script can check, so the
person who built a kernel with #425 adds its release, as `uname -r`
prints it, to `/etc/omamobile/komodo-kernel-has-425` (one per line). The
script refuses, before anything loads, when the running release is not
listed; a new kernel needs its own line. The generic
`omamobile-modem.service` stays off on komodo while this script is
installed.

## Offline package checks

```sh
./test/all
```

The test does not access a phone or load a driver.

## Speakers

The HiFi profile (0.0.10) runs both CS35L41 amplifiers through Cirrus'
protection firmware from the owner's own vendor image (not shipped:
`cirrus/cs35l41-dsp1-spk-prot-komodo{.wmfw,-top.bin,-bottom.bin}`) at the
media stage, digital 737 and analog 10 bottom / 8 top. Since 0.0.12
`omamobile-komodo-speaker-cal` (the Pixel 8 Pro's script, with the same
guards) hands the DSPs this phone's factory calibration from
`persist:/audio/speaker.cal`, read with `dump.f2fs` only while the storage
guard holds `persist` read-only; the user's WirePlumber waits for it. The
unit is installed but not enabled: enable it only after an attended run has
passed `omamobile-komodo-speaker-cal check` (CAL_SET_STATUS 2 on both).
