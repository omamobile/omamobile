<!-- SPDX-License-Identifier: MIT -->
# gta4xlveu rollback and reinstall runbook (unverified)

Status (2026-12-28): **not yet rehearsed; do not flash from this file alone.**
This records what the way back needs for the Samsung Galaxy Tab S6 Lite 2022
(SM-P613, `gta4xlveu`). The device is single-slot: there is no stock slot A to
fall back to, and a failed `boot` image leaves only Download Mode/Heimdall or a
working recovery.

## Current state

- The daily-driver tablet is stock Samsung Android 14 with a **locked**
  bootloader; nothing here has been run on it.
- The earlier bring-up installed Omamobile on `userdata` and wrote `boot` and
  `dtbo` by Heimdall, but stock Android was not on the tablet and the first
  partition copy missed `sdc1`, `sdc2`, `sdd3`, `sde36`; the `boot` in that copy
  is an experiment, not stock. Check `NOTES.md` for the current backup and
  firmware status before relying on any copy.
- `device.conf` is `BOOT_METHOD=ram-only`, so every project tool refuses to
  write, build or install for this board until a `CONTRIBUTING.md` §3.1 entry is
  agreed.

## Before any flash (all required)

- [ ] Back up the owner's Android data (unlocking or replacing `userdata`
      erases it).
- [ ] Download the stock firmware matching the installed bootloader
      `P613XXS8CYE1` and verify it; keep it off the repository.
- [ ] Take a complete read-only partition backup **except** `userdata` and
      `super`, including `sdc1`, `sdc2`, `sdd3`, `sde36`, with a second read and
      matching SHA-256 on both sides. Store it outside the repository; it
      contains device-specific identifiers.
- [ ] Record the current `boot`, `dtbo`, `recovery`, `vbmeta`, `vbmeta_system`
      hashes and confirm the partition names/sizes from the running system.
- [ ] Write and rehearse the restore on a **test device**; do not rehearse on
      the only working tablet.
- [ ] Agree the `CONTRIBUTING.md` §3.1 entry with the maintainer (writable
      partitions: `boot`; whether `dtbo` is needed; Download Mode/Heimdall vs
      bootloader fastboot; button sequences; forced restart; initramfs policy
      without a USB host).

## Way back to stock Android (once firmware is verified)

1. Boot the tablet to Download Mode by buttons (Volume Up + Volume Down while
   connecting USB from an off state, then Volume Up at the warning).
2. Flash the verified stock firmware with Odin/Heimdall (or restore the
   `boot`/`dtbo` backups if only those changed).
3. Never flash `abl`, `xbl`, `tz`, `modem`, `efs`, `persist`, `param`, `steady`,
   `persistent`, `devinfo`, `vbmeta*` or anything on `sdb`-`sdf` from this
   project's tools.
4. Reboot and confirm stock Android boots; then take a fresh read-only backup
   if the calibration/radio partitions changed.

## Rollback from an Omamobile test image

- Keep the last known-good `boot` + `dtbo` images and their hashes on the host
  and on the tablet's `userdata` (not on any calibration partition).
- If the new boot image does not start: force restart (Power + Volume Down to
  black, then release), enter Download Mode and reflash the backed-up `boot`
  (and `dtbo` if changed) with Heimdall, then read back and compare SHA-256.
- Do not write `vbmeta*` or relock the bootloader.
- Record every flash and result in `NOTES.md` with the date, `uname -r` and
  hashes.

## References

- [pliskin-industrie/gta4xlve-pmos install notes](https://github.com/pliskin-industrie/gta4xlve-pmos/blob/main/docs/install.md)
  (external reference, not our install path)
- [NOTES.md](NOTES.md), [PORT-PLAN.md](PORT-PLAN.md),
  [PR-TRACKING.md](PR-TRACKING.md)
