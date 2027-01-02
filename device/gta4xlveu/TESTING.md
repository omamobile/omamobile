<!-- SPDX-License-Identifier: MIT -->
# gta4xlveu test build and hardware test runbook

Status (2026-12-29): **test-only artifact for an unlocked SM-P613 test tablet.**
Do not flash the owner's daily-driver tablet (it is stock Android, locked). This
build is not hardware-validated and is not an Omamobile release. The project's
install tools still refuse `gta4xlveu` (`device.conf` is `BOOT_METHOD=ram-only`);
the steps below are a manual test runbook for a hardware owner who has agreed
to test and has verified backups and stock firmware.

## Where the build is

Fork pre-release (not upstream):
[gta4xlveu-test-2026.12.29](https://github.com/hashmap0x01/linux-omamobile/releases/tag/gta4xlveu-test-2026.12.29)

| Asset | What it is |
| --- | --- |
| `Image.gz` | arm64 kernel, release string `7.3.0-rc6-omamobile-push1-g592ebb44a410` |
| `sm7125-samsung-gta4xlve.dtb` | board DTB |
| `modules-7.3.0-rc6-omamobile-push1-g592ebb44a410.tar.zst` | matching modules (1,712 files under `<release>/`) |
| `kernel.config.fragment`, `kernel.config.full` | gta4xlveu fragment and resulting config |
| `BUILD-INFO.txt` | source commit, build command, limits |
| `SHA256SUMS` | checksums for the above |
| `RELEASE-NOTES.md` | release warnings |

Hashes at publication:

```
549c5be76fb137ec02557eb0bc51d91bb31451d086a815adddb7d835e8c67d7b  Image.gz
5ec693dc094fc436962a67f9e00c7767747bdff48f560cd57bc340802358d210  sm7125-samsung-gta4xlve.dtb
7965d76619af3ef09fe992bbfcb093cbb4fa7424c7836f3d8d2fbb615c677a76  modules-7.3.0-rc6-omamobile-push1-g592ebb44a410.tar.zst
```

No firmware, calibration, keys, boot image template or initramfs/ramdisk are
shipped. Use the tablet's own firmware and the tester's own known-good
`boot.img` template.

## Before touching the test tablet (do not skip)

- [ ] The maintainer has said test boots / boot-image writes are allowed before
  the §3.1 entry, **or** the §3.1 entry is in place. The standing instruction in
  #1625/#1624 is to hold off writing `boot`/`dtbo` until the entry exists; do
  not bypass that without the maintainer's explicit steer.
- [ ] A full read-only partition backup (all partitions except `userdata` and
  `super`), verified against a second read, exists off the device.
- [ ] Stock firmware matching `P613XXS8CYE1` is downloaded and verified.
- [ ] The way back (Download Mode + Heimdall with the previous `boot.img`) is
  written down and known to work; keep the previous `boot` image and its SHA-256.
- [ ] The boot image template contains the tester's own ramdisk/initramfs and
  cmdline; only the kernel (and DTB if using this build's DTB) is replaced.
  Follow the tester's existing bring-up packing flow (header v2, page size 4096,
  board id `0x22`, DTB built with `-@`); do not use generic Omamobile installer
  commands.
- [ ] Workspace and logs have no serial numbers, MAC/Bluetooth addresses, IMEIs,
  SSIDs, firmware or partition dumps before posting anything publicly.
- [ ] Charging is attended only; never leave the tablet charging unattended
  under this kernel. Suspend is disabled by the device package.

## Steps

1. **Verify the artifact** on the host:
   ```sh
   mkdir -p gta4xlveu-test && cd gta4xlveu-test
   gh release download gta4xlveu-test-2026.12.29 \
     --repo hashmap0x01/linux-omamobile
   sha256sum -c SHA256SUMS
   ```
2. **Install the matching modules** on the running Omamobile test system
   (takes effect at next boot):
   ```sh
   tar --zstd -xf modules-7.3.0-rc6-omamobile-push1-g592ebb44a410.tar.zst -C /usr/lib/modules/
   depmod 7.3.0-rc6-omamobile-push1-g592ebb44a410
   ```
   Confirm the old kernel's modules still exist for rollback; do not remove them.
3. **Repack a test boot image** with the tester's own template, not on the
   tablet:
   ```sh
   # from the bring-up tree that has tools/mkboot.py:
   python3 tools/mkboot.py Image.gz sm7125-samsung-gta4xlve.dtb boot-test.img \
     /path/to/own-known-good-boot.img
   sha256sum boot-test.img
   ```
   Confirm the output's cmdline/ramdisk are unchanged from the template before
   writing anything.
4. **Write `boot` only** through the approved attended route (Download Mode +
   Heimdall on a test device), then read back and compare the SHA-256. Do not
   write `dtbo`, `vbmeta*`, `abl`, `xbl`, `tz`, `efs`, `persist`, `modem*`,
   `fsg`, `fsc`, `param`, `steady`, `persistent`, `devinfo`, or anything on
   `sdb`-`sdf`.
5. **Boot and verify read-only first.** Keep the cable attached and logs
   streamed; stop on any black screen, repeated reset, UFS error, oops or panic.

## Test matrix

Record each as Pass / Fail / Not tested, with evidence (command output, dmesg
lines, photo if relevant, but no identifiers). Do not load the out-of-tree
`gta4xlve_pen_node` or camera node modules for these checks: the point of the
in-tree build is that the board DTS describes them.

| Check | Command / evidence | Expected |
| --- | --- | --- |
| Boot | `uname -r`; uptime | `7.3.0-rc6-omamobile-push1-g592ebb44a410`; boots without computer |
| Kernel health | `dmesg -l err,warn`; no oops/BUG/WARN from gta4xlve drivers | clean or only known unrelated noise |
| Display | panel lit, 1200x2000@60Hz, brightness, DPMS | works as before |
| GPU | Hyprland session, freedreno renderer (`glxinfo`/`eglinfo`) | Adreno 618 / FD618 works |
| Touch | 16-contact touch, no invalid reports | works |
| S Pen | pointer, pressure, hover, side button from board DTS | works without the pen node module |
| Front camera | `cam -c1` / omacam / PipeWire camera | GC5035 streams from board DTS without camera node modules |
| Audio | speakers, main microphone, UCM profiles | works; 16-bit limitation still expected |
| Wi-Fi | association, DHCP, HTTPS test | 5 GHz connects |
| Bluetooth | controller, pairing/A2DP | works |
| Battery | `upower`/power supplies | level, voltage, temperature read |
| USB/SSH | NCM + SSH, replug behavior | works; keepalive expected |
| Suspend | not enabled | stays disabled |
| Charging | telemetry only | no change to charge control; attended only |

Also capture `lsmod | grep gta4xlve` (should show no pen/camera node modules),
`systemctl --failed`, and `dmesg` lines for the new drivers.

## Stop conditions and rollback

Stop immediately and roll back if: the tablet does not boot or reach USB within
a few minutes; display is black or corrupted; repeated resets; UFS error-handler
or ext4 read-only messages; touch/S Pen causes input storms; any oops/panic; or
the tablet gets hot or charging behaves unexpectedly (unplug and power off).

Rollback: force restart, enter Download Mode, flash the backed-up previous
`boot.img` with Heimdall, read back and compare its SHA-256, boot, and verify
the old `uname -r`. Do not write `dtbo` or `vbmeta*` for rollback unless they
were changed (they should not be for this test).

## Reporting

Post results on the relevant PR (#500-#507) or issue #1624 with:
- kernel release, board DTB hash, which modules were loaded,
- Pass/Fail per test-matrix row and dmesg excerpts (no identifiers),
- rollback result if any.
If the test passed and the tester agrees, they can add
`Tested-by: Name <email>` for the tested topic PRs.

## Known limits (do not report as regressions)

- Charging is unmanaged (telemetry only): attended charging only.
- Suspend is disabled.
- Rear camera, headset jack, sensors/rotation, button key events, 24-bit audio,
  S Pen tilt, GNSS, microSD, USB host and palm rejection are not working yet.
- USB network can drop while idle.
