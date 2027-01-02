<!-- SPDX-License-Identifier: MIT -->
# Solana Saga (ingot) bring-up notes

Findings from real hardware (`osom,ingot`, Qualcomm SM8475 / Snapdragon 8+
Gen 1), newest first. Each dated entry names the kernel build its results
ran on. Kernel work is on linux-omamobile topic branches (see the pull
requests linked from [docs/DEVICES.md](../../docs/DEVICES.md#wanted)).

## Status

From `tools/phone-smoke` on `7.3.0-rc6-ingot-g75abb79f872a`, 2026-12-25:
the storage guard (103 partitions, only `userdata` and slot B's boot images
writable), the Arch root on `userdata`, the USB
gadget, display (DSI, 1080x2400), GPU (Adreno 730v3 render node), the
Hyprland session and the shell's lock, touch (FT3519 as ft5x06), buttons,
Wi-Fi (ath11k), Bluetooth, battery, the sound card, sensors
(accelerometer, light, proximity through the SLPI) and three cameras
listed by libcamera all pass.

Which slot: the test phone runs the chain image from **slot A**, its
owner's choice on a phone whose stock build was to be replaced, with stage 1
forwarding `_b` to stage 2, so stage 2, the guard and `push` all act as they
will on slot B. Its slot B is not active: an earlier
`fastboot --set-active=b` on this phone hung part way and left the GPT half
switched (the slot attribute bits changed, the per-slot partition type GUIDs
not), and the bootloader then refused every image until the table was
repaired by hand.
An install on slot B with stock kept on slot A waits for this device's
CONTRIBUTING §3.1 entry. The kernel: branch
[`ingot`](https://github.com/injinj/linux-omamobile/tree/ingot) of the
contributor's linux-omamobile fork, `CONFIG` fragment in `kernel.config`.

## 2026-12-27: suspend, and waking over Wi-Fi

Kernel `7.3.0-rc6-ingot-gd6286c9023e2`, NetworkManager 1.58.1, the files of
omamobile-device-ingot 0.5.1 installed by hand.

- [V] **PSCI deep suspend doesn't sleep.** It is the kernel's default here
  (`/sys/power/mem_sleep` reads `s2idle [deep]`), but it returns about
  50 ms after the CPUs go down, with no wake IRQ recorded.
- [V] **Suspend-to-idle does**, and wakes on the RTC and the power key. The
  package makes it systemd's sleep.
- [V] **Wi-Fi can wake the phone from s2idle.** With a WoWLAN trigger set,
  ath11k keeps the WCN6855 powered and associated and matches packets in
  its firmware. The wake arrives as a PCIe PME on the root port, not on the
  WAKE# GPIO. The PCI function and its root port both need
  `power/wakeup` set to `enabled`; the default is `disabled`.
- [V] Without a trigger, ath11k powers the chip off for suspend and loads
  its firmware again on resume, and only the power key woke the phone.
- [V] **The trigger must be set before logind announces the sleep.**
  NetworkManager otherwise deauthenticates first. system-sleep hooks run
  after that, so a udev rule arms it when the phy appears.
- [V] End to end: a line sent over an open TCP connection 35 s into the
  sleep woke the phone, and the process had it about 1 s later. Its reply
  reached the server.
- [V] NetworkManager takes the device down and up again after a WoWLAN
  resume, about 9 s here. The connection survived it.
- Off by default. To turn it on, list the servers that may wake the phone
  in `/etc/omamobile/wowlan-tcp-sources`, for example `192.0.2.10 443` for
  an ntfy server (`omamobile-ingot-wowlan` has the format).
- Open: the battery cost of staying associated, which needs one night with
  it on and one with it off, both off the charger.

## 2026-12-25: USB 3, plug orientation and moisture detection

Kernel `7.3.0-rc6-ingot-g75abb79f872a`, omamobile-device-ingot 0.4.7.

- [V] **SuperSpeed lanes**: QMP USB3/DP combo PHY at `0x88e8000` ->
  ON Semi NB7VPQ904M redriver (stock `onnn,redriver` at `0x1c` on the
  FSA4480's I2C bus, i2c5) -> connector. The stock redriver node has no
  supply; the mainline driver needed `vcc-supply` made truly optional.
- [V] **The PHY needs the SM8475 compatible**
  (`qcom,sm8475-qmp-usb3-dp-phy`, mainline since 7.3). With the SM8450
  init table the PHY times out in init (-110) and takes the whole DWC3
  core down, USB 2 included.
- [V] **Build the PHY and redriver in** (`device/ingot/kernel.config`).
  As modules they came up at about 46 s; the initramfs binds the gadget
  only while it waits for a UDC (30 s), so the phone had no USB link.
- [V] **Orientation comes from TLMM GPIO 91**, not from pmic_glink
  altmode: the battery firmware sent no `USBC_NOTIFY_IND` at all, even on
  a plug event (a debug build of `pmic_glink_altmode` saw only the
  `ALTMODE_PAN_EN` acknowledgement). GPIO 91 is stock's
  `usb3phy_portselect`; high means reversed, as on the SM8450 HDK. Without
  it USB 3 trained with the plug one way up only.
- [V] Result: SuperSpeed Plus Gen 2x1 (10 Gbit/s) both ways up on an AMD
  600-series xHCI port and an Intel Thunderbolt 4 (Maple Ridge) port.
  Phone-to-host transfers over NCM ran at 1.2-1.5 Gbit/s through SSH,
  10 runs of 1 GB with no stalls.
- [V] **NCM transmit stalls of 40-90 s** at USB 2 speed (about 1 run in
  4) were the f_ncm timer-flush bug fixed upstream by commit
  78585f90feb3 ("usb: gadget: f_ncm: restart the TX timer if the TX
  freelist is empty"); backported.
- [V] **USB moisture detection**: the battery firmware's check
  (`BC_USB_STATUS_SET` 0x33, property `USB_MOISTURE_DET_EN`) flags moisture
  on a dry phone on Thunderbolt ports within 15-30 s, under this kernel
  and under an Android build on a second Saga, on the same ports and
  cables (the phones swapped). The firmware
  only reports it: with detection on and `moisture_detected` at 1, the
  link stayed at 10 Gbit/s and VBUS stayed on. qcom_battmgr now exposes
  `moisture_detection` and `moisture_detected`; omamobile-device-ingot
  0.4.7 boots with detection off (`usb_moisture_detection=0`).
- [I] The Thunderbolt hosts drive SBU for their sideband, which is what
  the moisture check senses; the AMD port did not trip it in the same
  test.
- Host note: on the test host one USB-C port routes SuperSpeed to the
  Thunderbolt controller and USB 2 to a chipset header, so a USB 2 link
  shows up on a different bus; the Saga's bootloader fastboot did not
  enumerate on that port.

## 2026-12-25: cameras

- [V] IMX766 (rear main, with DW9784 focus), IMX563 (rear wide) and IMX481
  (front) probe and stream through CAMSS and libcamera's software ISP.
- [V] DW9784 focus target is register `0xd013` (16-bit, 0-2047, rest
  1023, 0 = far), from the stock CamX actuator parameters.
- [V] The GPU debayer path gives black frames on this GPU; the device
  package selects the CPU software ISP (`LIBCAMERA_SOFTISP_MODE=cpu`).
- Open: the IMX563 4032x3024 mode shows banding and column offsets;
  1080p is clean.
