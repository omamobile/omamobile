<!-- SPDX-License-Identifier: MIT -->
# Xiaomi Mi A1 (tissot): RAM-only first light

**RAM only.** The [December 11 probes](NOTES.md#historical-probes)
used a different eMMC guard. The subsequent [slot B experiment](NOTES.md#storage-write-history)
was outside this runbook. The active slot is **B** in the retained record.
A normal reset boots Slot B's installed lk2nd image, its old eMMC guard,
and the Arch root on `userdata`. Further storage writes and slot changes
are on hold. Do not run the RAM probe until the maintainer has accepted
the write and backup record and the recovery path, and separately
approved any slot change needed for the gates below.

## Recovery and safe boot

Each gate below must pass before proceeding. Set `FASTBOOT_SERIAL` to the
intended handset's serial and `BACKUP_CHECKSUMS` to the locally held off-device
stock/reference partition manifest. Do not boot if the backup is missing or
fails, and never write to `boot_a`, `system_a`, `modemst1`, `modemst2`, `fsg`,
or `persist`.

1. **Backup gate** — Expect: read-only captures (`DEVICE=tissot bin/omamobile
   capture tissot-stock` and `/firmware/image/` modem blobs) plus a verified
   read-only backup of critical/NV partitions (`modemst1`, `modemst2`, `fsg`,
   `persist`, `boot_a`, `boot_b` and the partition table) are stored off-device outside the repository with a
   `SHA256SUMS` manifest. Pass: `sha256sum -c "$BACKUP_CHECKSUMS"` reports
   every entry OK from the directory holding the backups. Stop: any missing or mismatched entry. Rollback: do not
   boot; nothing in this runbook writes eMMC. Risk: radio NV and calibration
   data cannot be recreated if lost.
2. **Fastboot gate** — Enter fastboot with **Volume Down + Power** (or an
   approved `adb reboot bootloader`). Run
   `fastboot -s "$FASTBOOT_SERIAL" getvar product`,
   `fastboot -s "$FASTBOOT_SERIAL" getvar current-slot`, and
   `fastboot -s "$FASTBOOT_SERIAL" getvar unlocked` (or `oem device-info`).
   Expect product `tissot`, current slot `a`, and unlocked bootloader. Pass:
   exactly one device is listed, product/slot/unlocked match, and
   `FASTBOOT_SERIAL` pins every fastboot command. Stop: absent or ambiguous
   device, wrong product, any slot other than `a`, or locked bootloader.
   The recorded Slot B state stops here. Rollback: stop issuing fastboot
   commands and leave the active slot alone. Risk: probing the wrong device
   or booting without an accepted recovery path.
3. **Recovery gate** — Fastboot entry uses **Volume Down + Power**; the forced
   restart procedure must be verified separately on the handset before the
   RAM probe. With Slot A active and its Android build accepted for recovery,
   hold **Power** until reset. Expect: the reset boots the active slot and
   Volume Down + Power re-enters fastboot. Pass: observed Power-hold timing,
   recovery to Slot A Android, and fastboot re-entry are recorded in
   [NOTES.md](NOTES.md#recovery-evidence). Stop: any observation is missing or
   the device fails to recover. Rollback: stop before the RAM boot.
   Risk: a hard hang requires an attended button reset.
4. **RAM boot gate (two-stage `lk2nd` + kernel)** — First test `lk2nd-msm8953.img`
   alone with `fastboot -s "$FASTBOOT_SERIAL" boot lk2nd-msm8953.img`, then
   confirm the connected lk2nd target and pin its serial again before
   booting the Omamobile RAM image via `lk2nd` with
   `fastboot -s "$FASTBOOT_SERIAL" boot out/tissot/boot.img`. Expect: neither step writes
   to eMMC; `lk2nd` detects the panel (EBBG or ILITEK) and passes control to the kernel; the kernel brings up USB gadget networking
   (`172.16.42.1`) and SSH. The current kernel has no hardware watchdog
   exposed on tissot. Use the button reset verified in step 3 if it hangs.
   Before booting, decompile the exact packed DTB on the laptop with
   `dtc -I dtb -O dts` and verify all `reserved-memory` regions (`tz`, `mpss`,
   `adsp`, `wcnss`, `venus`, `smem`) match `msm8953.dtsi` and the captured
   `/proc/iomem`. On the phone, before touching the display or probing drivers,
   verify `/proc/iomem` keeps all firmware regions reserved. If not, stop
   immediately and use the verified recovery procedure in step 3.
   Pass only when `uname -r`, the `boot.img` SHA-256, `/proc/iomem` reserved
   ranges, every disk, boot area and partition
   under `/sys/class/block/mmcblk*/ro` (all `1`), absence of RPMB device
   nodes, and USB/SSH reachability are recorded in [NOTES.md](NOTES.md).
   Stop if any eMMC partition or whole-disk node is writable (`ro=0`), if
   reserved memory is exposed as System RAM, if
   USB/SSH fails, or if anything attempts to flash. Rollback: use the verified
   forced-restart procedure from step 3 to boot the active slot.
   Risk: a hang or lost USB connection can require the owner at the handset.

This image is RAM-only; never run `fastboot flash`, `bin/omamobile flash`,
`bin/omamobile push`, or `tools/install-phone` while `BOOT_METHOD=ram-only`.
Keep the phone and USB cable connected during any probe.

## Build the RAM probe offline

Wait for the shared [eMMC guard](https://github.com/omamobile/omamobile/pull/1072).
The builder refuses the older UFS-only init. It uses an empty partition
allowlist, lists `mmcblk0` in `/etc/omamobile-ufs-rw-luns` and selects
`ram-rescue`. No handover to a root on `userdata` or NFS is supported.
`build-bootfs` only constructs the ext2 component of a historical layout
for offline analysis. Do not use its output on a phone.

Set `KERNEL_DIR` to the kernel checkout with the tissot board patches,
`KERNEL_OUT` to a separate absolute output directory and `SSH_PUBKEY`
to an OpenSSH public key. Export all three variables. With the repository
build environment and arm64 Docker support, run from the repository root:

```sh
DEVICE=tissot bin/omamobile kernel
tools/tissot/build
```

The development build merges [kernel.config](kernel.config) after the
shared fragment. Check the resulting `.config` and `out/tissot/BOOT-MANIFEST.json`.
The boot packer checks the arm64 Image header against the lk2nd window.
Stop on a missing driver, a size failure or a failed build. Discard the
incomplete build and retain the previous known-good artifacts. The output
contains an SSH host key and must remain private.

The probe provides NCM networking, a root shell via ACM and SSH using the
supplied key. Do not mount `persist`, bring up Wi-Fi or mount `userdata`.
No vendor firmware or device package is required for first light.
See the [smoke report and outstanding work](NOTES.md#phone-smoke) for the
later development results.
