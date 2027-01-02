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
repaired by hand. On a second Saga with stock kept on slot A, slot B, its
mark (`SLOT_B_MARK`, CONTRIBUTING §3.1) and the way back to stock were
measured on 2026-12-26 (below). The kernel: branch
[`ingot`](https://github.com/injinj/linux-omamobile/tree/ingot) of the
contributor's linux-omamobile fork, `CONFIG` fragment in `kernel.config`.

## 2026-12-26: slot B on a stock Saga, and the slot mark

The measurements for this device's [CONTRIBUTING](../../CONTRIBUTING.md)
§3.1 entry, asked for on #1667, on a second Saga: stock Android 14
(`UKQ1.240227.165`) on slot A, bootloader `c32r.y45r.aa33378840`, unlocked,
`snapshot-update-status` none. The boot image was the chain image from this
branch's commit `1ab7a381` with kernel `7.3.0-rc6-ingot-gd6286c9023e2`,
packed for this phone (its live FDT's memory node is the same as on the two
other Sagas; stage 1 compared it at boot). Only `boot_b` was flashed;
`vendor_boot_b`, `dtbo_b` and Android's `userdata` were left as they were,
so stage 2 held in the initramfs with SSH (`userdata` is not an ext4 root).
`tools/mark-slot-b` ran with `SLOT_B_MARK` set in a local copy of this
descriptor, before this entry was in the tree: the slot flags after a mark
can only be measured by making one. Its owner typed the go-ahead.

**`sde`'s GPT**, read from Linux through a private node (`dd`, read-only):
4096-byte sectors, 1572864 of them (last LBA 1572863), 96 entries of 128
bytes. The primary header is at LBA 1 with entries from LBA 2, the backup
entries from LBA 1572859 with their header at 1572863; each header's
`PartitionEntryLBA` reads 2 and 1572859, so the two entry arrays are
separate. `boot_b` is `sde41`, entry 40, at byte 1024 of LBA 3 and of LBA
1572860. Setting its bit 54 therefore changes LBA 1, 3, 1572860 and
1572863. The bit layout is Qualcomm's (priority bits 48-49, active 50,
retries 51-53, successful 54, unbootable 55), and `fastboot getvar
slot-successful:b` read `yes` after the write, so this bootloader reads bit
54 the same way.

**Slot flags at each step** (`fastboot getvar all`, plus the GPT read from
Linux where fastboot could not be reached; successful / unbootable / retries):

| Step | Current | Slot A | Slot B |
| --- | --- | --- | --- |
| Stock, before anything | a | yes / no / 6 | yes / yes / 6 |
| After `fastboot boot` of the chain image (RAM only) | a | yes / no / 6 | yes / yes / 6 |
| After `fastboot flash boot_b` | a | yes / no / 6 | no / no / 7 |
| After `fastboot --set-active=b` (0.02 s) | b | yes / no / 6 | no / no / 7 |
| After the first boot of B (GPT) | b | priority 3 to 2 | no / no / 6 |
| After `tools/mark-slot-b --write` (GPT) | b | | yes / no / 6 |
| After a restart of B (GPT; no retry spent) | b | | yes / no / 6 |
| In fastboot by the buttons | b | yes / no / 6 | yes / no / 6 |
| After `fastboot --set-active=a` | a | no / no / 7 | yes / no / 6 |
| After stock booted on A | a | yes / no / 6 | yes / no / 6 |

`--set-active=b` rewrote LBA 1, 2, 3, 1572859, 1572860 and 1572863: it
swapped the partition type GUIDs of all 27 `_a`/`_b` pairs and moved the
active bit, and both copies stayed valid and equal. This is the step that
hung part way on the first Saga. The mark then changed exactly its four
sectors and only `boot_b`'s bit 54. CRCs: entries `0xc070fe77` (stock),
`0x975368b2` (after `--set-active=b`), `0x7909b0b4` (after the mark);
primary header `0x122039a5`, `0xe18b50e5`, `0x409c1110`; backup header
`0xd0ef4947`, `0x23442007`, `0x825361f2`. `set-active` rewrites all three,
so the tool checks the live values, not these.

**The way back** is from fastboot, by the buttons (hold Volume Down +
Power): `fastboot --set-active=a`, then `fastboot reboot`. Stock booted and
marked slot A successful itself on its first boot. From the running system,
`reboot-to bootloader` does not reach fastboot on this phone (see below), so
the buttons are the reliable way in.

**If the table is damaged.** Both slots' `abl` are on `sde` (`sde10`,
`sde38`). While one copy is valid the bootloader still starts:
`tools/mark-slot-b` writes one pair and reads it back before it touches the
other, and keeps the four old sectors on the laptop
(`~/android/reference/ingot/mark-slot-b-sde/`), so a cut cable leaves one copy
valid and the next run offers to finish the write or put the old sectors
back. A table the bootloader refuses but still loads `abl` from (the first
Saga after its half-done `--set-active`) came back with `fastboot flash
partition:4` of both copies saved read-only from a stock Saga, on
2026-12-24. With neither copy valid there is no fastboot: only Qualcomm's
emergency download mode (EDL, `05c6:9008`), with a programmer for this
phone. Copies of `sde`'s LBA 0-5 and 1572858-1572863 at each step, with
SHA-256 sums, are kept off the repository because they hold the disk's GUIDs.

**Seen on the way** (initramfs on slot B, not yet fixed):

- `reboot-to bootloader` restarted into the active slot (stock Android on A,
  then this image on B), never into fastboot.
- BusyBox `reboot` does nothing in the initramfs (PID 1 is not BusyBox
  init); `reboot -f` restarts at once.
- After one boot of B the USB network link sent nothing (the host's receive
  count stayed at 0) until `usb0` was taken down and up from the USB serial
  shell (`ttyACM`); the RAM boot and the next restart of B were fine.
- Stage 1 always passes `androidboot.slot_suffix=_b` (`slot_src=packed`),
  even from slot A or a RAM boot, so `tools/mark-slot-b`'s slot-suffix check
  passes on any Saga boot; its check that B is active and not unbootable in
  the table is the one that holds here.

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
