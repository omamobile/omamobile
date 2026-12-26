<!-- SPDX-License-Identifier: MIT -->
# Xiaomi Mi 8 (`dipper`) single-slot install plan

Status (2026-12-04): **a guarded development install has booted from
`userdata`; the production path is still under review.** After the USB
connection recovered, the installer finished writing the single `boot`
partition. RAM rescue verified the complete padded 64 MiB boot readback hash
and checked the ext4 `userdata` filesystem read-only. Normal boots reached
the installed root, Hyprland, touch, display and Freedreno; later local
tests associated Wi-Fi and played audio through the HiFi sink. The installed
kernel and package contain local experiments not yet merged upstream. The
published descriptor remains `BOOT_METHOD=ram-only`; this plan does not
authorize another phone operation. The phone owner authorized the development
work and later the reboot tests, but L3 also required maintainer approval for
the install writes. The maintainer had not given that approval for the
December 2–3 writes and has requested no further writes while he reviews
their retrospective [record](https://github.com/quatrixone/omarchy-mobile/blob/dipper-device-package/device/dipper/NOTES.md#2026-12-01--read-only-rescue-and-single-slot-install-stop).

## 1. Goal and constraints

Install Omarchy Mobile on `userdata` and boot it from the phone's single
`boot` partition. Keep a guarded rescue image on the laptop as the first
return path.
The install must never write `dtbo`, bootloader, `vbmeta`, radio/modem,
`persist`, `modemst*`, or any other calibration or identity partition.

Unlike the A/B phones, Dipper has no alternate slot. A torn or bad `boot`
write cannot fall back to another OS image. The installer must therefore
require the §3.1 backup, use an explicitly serial-pinned fastboot session,
check the product and unlocked state, display a dry run, and require the
operator to type `dipper` before writing. A recovery from a failed boot uses
Volume Down + Power to reach fastboot, then `fastboot boot` of the verified
guarded rescue image without another partition write. A working installed
system needs a verified install image or a separately reviewed restore of
`userdata` and `boot`; the 11-09 `boot` image alone cannot supply one after
`userdata` is replaced. There is no automatic reboot into stock and no
unsuffixed write through a generic command-line partition argument.

## 2. Facts and evidence

- `CONTRIBUTING.md` §3.1 names `boot` as the only boot partition a Dipper
  install may write. The stock `dtbo` stays untouched. Volume Down + Power
  enters fastboot; holding Power alone for 10 seconds restarted the phone
  under the Omarchy Mobile kernel.
- The bootloader reports product `dipper`, unlocked, a 64 MiB `boot`, and no
  `has-slot:boot` or `current-slot` variable. The current device descriptor is
  RAM-only and has an empty UFS writable allowlist. Read-only `fastboot getvar`
  calls reconfirmed all five facts on 2026-12-01, including the parser used by
  the draft installer; no boot or write was issued.
- The 2026-11-09 backup contains all 84 GPT partitions except `userdata`
  (there is no `super`). A guarded read-only comparison on 2026-11-19 matched
  83 of 84; only `logfs` differed. The mismatch's cause is unknown, so that
  set alone was not the required pre-install backup. A new complete backup
  was verified before the first install. Keep hashes and images off-repository.
- The 11-09 `boot` backup came from the phone's pre-existing installation,
  which fell back to an older writable ext4 `userdata` system. Its kernel
  string is unknown. Once `userdata` is replaced, restoring only that image
  is not expected to start a usable system.
- The earlier guarded rescue in `boot` was hand-flashed without a retained
  command or immediate readback hash. The maintainer accepted that historical
  write. The later development writes used the Dipper-specific writer
  introduced at `6ae7e5c2` on `codex/dipper-root-identity`, which has not
  been proposed upstream; the exact execution commit and post-interruption
  `boot` command are not retained in the [write ledger](https://github.com/quatrixone/omarchy-mobile/blob/dipper-device-package/device/dipper/NOTES.md#2026-12-01--read-only-rescue-and-single-slot-install-stop). The verified rescue image
  remains on the laptop for RAM boot recovery.
- The earlier NFS/overlay smoke did not prove a persistent install. The
  2026-12-02 installed-system smoke reached ext4 `userdata`, Hyprland, touch,
  display and Freedreno after the matching panel regulator module was added
  to the test root. A clean reboot repeated those results. A later offline
  root image includes that module and passes smoke checks, but has not been
  booted on the phone; a clean install test remains open.

## 3. Proposed implementation

### 3.1 Separate image format from install target

The existing `BOOT_METHOD` describes how a boot image is built. Dipper's
builder emits Android boot header v1 with its DTB appended to the kernel;
`android-v0` and `qcom-abl` describe different layouts. Add an `android-v1`
image method for that format and an independent `INSTALL_SLOT=single` target
for installation. Neither value exists in the descriptor yet. `INSTALL_SLOT`
already has `active` for manifest format 2; do not overload that contract for
Dipper. The maintainer chose a development install through `bin/omamobile`
and `tools/install-phone` first, without a new release format. A later
single-target bundle is format 3, with `install.slot` set
to `single`, direct install writes for `boot` and `userdata`, no
accepted/current-slot list, no `set-active`, and a runtime storage-guard
allowlist containing only `userdata`. The external `omamobile-installer`
consumer must implement this format before any format-3 bundle is published,
and must refuse it until then.
Keep the published Dipper descriptor `BOOT_METHOD=ram-only` until the shared
path is implemented and reviewed.
Two policy prerequisites are the maintainer's promised wording changes to
`AGENTS.md` and `CONTRIBUTING.md`: a device-scoped exception for an unsuffixed
`boot` flash and the single-slot rule that replaces `push`. The maintainer
decided that the laptop writes every kernel on single-slot phones.

For a persistent Dipper descriptor, allow exactly `BOOT_IMAGES="boot"` and
`UFS_RW="userdata"`; reject every other unsuffixed partition. The installed
initramfs must leave `boot` read-only: only the host-side fastboot installer
and manual updater write it. `boot` is an explicit, device-scoped install
target, never a partition name accepted from a command line. Shared
descriptor readers must permit this boot image outside the runtime guard only
for `BOOT_METHOD=android-v1` with `INSTALL_SLOT=single`; the on-device
`omamobile-boot-update` hook must refuse it. A manifest must identify the
device, `INSTALL_SLOT=single`, the exact `boot` image and the `userdata` root
image. Its install write set is `boot` plus `userdata`, while its runtime
storage-guard allowlist is only `userdata`. There is no slot query, slot
switch, or `set-active` operation.

The development path must reach `bin/omamobile` image, flash and push checks;
`tools/install-phone`; `packages/omamobile-boot-update` refusal; and the
initramfs storage and root selection. `tools/install-guided`,
`tools/bundle-manifest`, `tools/make-bundle`, release documentation and the
external `omamobile-installer` need changes before a release bundle is
offered. Add fixtures for every changed reader; do not add Dipper to only one
parser and call the device installable.

The initramfs allowlist for an installed system may open only `userdata`.
`boot`, every other UFS partition and all whole disks remain read-only;
`persist`, modem and calibration partitions are never mounted. RAM rescue
images continue to use an empty allowlist. NFS-root remains a bring-up tool,
not the persistent install path. Tests must prove the Dipper runtime
allowlist, the host-side `boot`/`userdata` write set and that existing A/B
descriptor decisions and fixtures do not change.

### 3.2 Install and update writers

Use `tools/install-phone` with a Dipper-only, serial-pinned fastboot
writer for first install. It must check exactly one attached serial,
`getvar product=dipper`, `unlocked=yes`, the `boot` partition's actual size,
and every image checksum before its dry run. It must then show the exact
`boot` and `userdata` writes, the userdata erase consequence, and the
guarded-rescue recovery command before requiring the typed codename. Write
`userdata` first, using the `omamobile-dipper` label from `tools/build-rootfs`,
then write `boot`. The dry run must show the old label recorded at L2.
Stop before writing if that record is missing or inconclusive. The observed
existing `omamobile-root` is acceptable only when the new image and initramfs
both require `omamobile-dipper`.
A cut-off between the writes leaves new `userdata` with the previous rescue
in `boot`. The new initramfs must independently refuse any root without
the expected label. An interruption during either write leaves no assumed bootable
system; enter fastboot by buttons and RAM-boot the guarded rescue. Fastboot
on this bootloader cannot read `boot` back. After fastboot confirms the write,
RAM-boot the rescue, keep `boot` read-only there, hash the entire 64 MiB
partition over SSH, and compare it with the padded image. A failed RAM boot,
missing SSH, or hash mismatch stops before a normal reboot. No tool accepts a
partition name from the caller.

Do not add an automatic pacman hook that writes the single boot partition in
this implementation. For a development install, take the modules from the
matching kernel build's tarball, as `tools/build-rootfs` does for device
packages without `OMAMOBILE_BOOT_FILES`. This path does not install
`linux-omamobile` or `omamobile-boot-update`. Before adopting a kernel package
for Dipper, define a package hold so `omarchy update` cannot replace
the running kernel's modules ahead of the host flash. A kernel update stages
the new image and modules on the laptop; it keeps the old modules installed
until the new `boot` image has been written, verified through rescue, and
started successfully. Only then may the old modules be removed. A reboot
alone does not install the new kernel. Preserve `userdata` on kernel updates;
only first install may replace it. Keep this manual update as a documented
limitation until its recovery policy and failure tests are reviewed.

### 3.3 First boot and loss of USB

Build a production initramfs that mounts the installed ext4 root from
`userdata`, verifies its expected label, and has the exact Dipper boot image's
modules. For development, L1 checks that the image packs
`/etc/omamobile-root-label` as `omamobile-dipper` and
`/etc/omamobile-root-mode` as `persistent-development`.
The no-USB-host behavior must not reboot into the same unverified
single-slot image. On a missing USB host, failed root mount, or failed
firstboot, stay in the initramfs rescue state with the console and USB SSH
available where possible; do not fall through to an older root or request
NFS. Review the watchdog and timeout behavior against the phone's measured
`qcom_wdt` limit before the first persistent boot.
The development initramfs records a pending boot before switching roots;
the installed SSH-ready service clears it. The persistent device package
must keep that service across upgrades and retain its `android-v1`,
`INSTALL_SLOT=single`, and `UFS_RW=userdata` descriptor. A RAM-only package
must not replace those files on an installed development root.

## 4. Gated runbook

No step below approves a phone write. Commands, images, serial and checksums
must be reviewed for the exact image before a future attended run.

### L1. Offline validation (no phone; risk none)

Build the exact kernel, initramfs, rootfs and `boot.img` from reviewed
commits. Check the Android v1 header, appended Dipper DTB, 64 MiB size limit,
module release, root label, descriptor parity and the storage allowlist.
Run descriptor-parity tests for `bin/omamobile`, boot-update and installer
readers; dry-run fixtures for missing, duplicate and wrong-device partitions,
for a cut-off after `userdata` but before `boot` (the previous rescue remains
in `boot`), and for refusal to mount an old root with a different label;
bundle manifest and release-bundle checks; storage-guard tests for Dipper and
existing A/B devices; and the full PR gate. Check the downstream desktop
installer against the new manifest before publishing a release. Stop on any
mismatch; no generated image or private key goes in Git.

### L2. Backup gate (future read-only device step; risk none)

From guarded RAM rescue, confirm all UFS disks and partitions report
read-only. Re-capture every non-`userdata`, non-`super` GPT partition and
compare each complete phone-side SHA-256 with the off-device copy. Include
the current guarded-rescue `boot` image and retain the older 11-09 image as
separate historical evidence. Stop on any mismatch, missing partition, size change,
or `ro=0`. Store the complete backup and checksum manifest off-repository.

While still in guarded rescue, identify `userdata` by its GPT name, verify
it is read-only, and run `dumpe2fs -h` against it. Record the filesystem
label (including a confirmed absence of a label) with the backup on the
laptop. If the read fails, stop. The installer uses this record because
Dipper fastboot cannot read `userdata`. The old label may be `omamobile-root`
only when the new image and initramfs both require `omamobile-dipper`.

### L3. Attended install (persistent write; high risk; maintainer approval
required)

Confirm the backup gate, one pinned fastboot serial, product, unlocked state,
and recovery-button procedure. Review the dry run and exact recovery command.
With a reviewed persistent descriptor and exact L1 artifacts, run the project
installer with `--device dipper --images <images> --rootfs <rootfs.img.zst>
--backup <fresh-backup> --rescue <verified-rescue/boot.img> --serial <serial>
--ssh-key <private-key> --known-hosts <pinned-rescue-host-keys>
--firstboot-conf <mode-600-file> --dry-run`. The firstboot file follows
`omamobile-firstboot --check`; its `SSH_KEY` must match the private key.
Expect a listing of exactly `flash userdata`, `flash boot`, and RAM boot of
the rescue image, with no phone write in this dry run. Stop if any file,
descriptor, fastboot variable, old root label or recovery key differs. The
dry run saves a receipt binding the inputs and serial; the write run refuses
without the matching receipt. The rollback at this stage is simply to leave
fastboot without writing.

For the attended write, use the same command without `--dry-run`, type
`dipper`, and do not interrupt it. It pads `boot.img` to the measured 64 MiB
partition, flashes userdata first, then boot, RAM-boots the verified rescue
and hashes the entire read-only boot partition. It also checks the
read-only userdata ext4 label and filesystem. Expect the full boot hash and
the `omamobile-dipper` root label to match before leaving rescue. A mismatch,
lost SSH or failed flash stops
before normal boot. Use Volume Down + Power to return to fastboot and RAM-boot
the rescue image; do not assume the incomplete installation can start.
No other partition is in scope. A fastboot OKAY alone is not a readback
check.

### L4. First persistent boot (high risk; separate approval required)

After the installer succeeds, boot once with the USB host attached and the
watchdog/log stream ready. Verify `/` is the expected `userdata` ext4 root,
all other UFS remains read-only, firstboot reaches the session, SSH stays up,
and the display, FD630 renderer, touch events and buttons work. Run the
sanitized `tools/phone-smoke` report and record `uname -r`, boot-image hash,
root source, panel/backlight behavior and kernel errors. Verify
`reboot-to bootloader` returns to fastboot. Stop on a watchdog reset, failed
USB link, black panel, unexpected writable partition, or any new kernel
error. With a dark screen and no SSH, hold Volume Down + Power to reach
fastboot and RAM-boot the verified rescue image. Do not call the device supported until this clean installed-system
run passes; a rescue/NFS overlay is not a substitute.

## 5. Risks and rollback

- `boot` is the only OS boot partition. An interrupted write may require the
  physical fastboot buttons and a laptop restore; there is no A/B fallback.
- Writing `userdata` replaces Android's data and the prior Linux root. The
  owner must decide what user data needs preserving before installation.
- The historical non-userdata backup had one unexplained `logfs` mismatch.
  A fresh full read-only backup exists (L2 result below); the historical set
  alone must not be used as the current restore set.
- The 11-09 `boot` image belongs to the old installation; restoring it alone
  after replacing `userdata` does not restore a working system.
- The boot update remains manual from fastboot until a safe single-slot
  updater has its own reviewed recovery protocol and failure tests.

The first recovery step is `fastboot boot` of the guarded rescue image, which
does not write a partition. Restoring a working system requires a separately
reviewed complete restore or a verified reinstall. Neither has run, and this
plan authorizes no phone operation.

## 6. Results

### 2026-12-05 — matched-module root image built offline

`tools/build-rootfs --local dipper --version 2026.12.05-bt` completed from
the dirty local development tree with package 0.1.17, Mesa with Freedreno,
private Dipper firmware and a kernel module archive containing
`qcom-labibb-regulator.ko`. The resulting ext4 image has the
`omamobile-dipper` label. The builder's `tests/rootfs-smoke` and the
compressed image's SHA-256 check passed. The image was not flashed or booted,
and the package still publishes a RAM-only descriptor, so this is not a
release or a clean-install result. The exact build evidence is in
[PR #714](https://github.com/derekross/omamobile/pull/714#issuecomment-7437439019).

### 2026-12-05 — package upgrade exposed the SSH guard dependency

Upgrading the persistent development root to the RAM-only device package
0.1.16 removed its local `omamobile-dipper-ssh-ready.service`; 0.1.17 did
not restore it. The next reboot stayed in RAM rescue because the previous
pending marker remained. From
rescue, the verified `userdata` root was mounted, the SSH-ready unit restored
under `/etc/systemd/system`, and the pending marker cleared. The following
boot reached the installed root and the service cleared the new marker.
With 0.1.17, `rmtfs` and `tqftpserv` then started at boot, Wi-Fi associated,
and the Bluetooth controller registered. The recovery did not test a
release-ready package or updater; it establishes the service and descriptor
parity gate above.

### 2026-12-02–04 — guarded development install and recovery

The local fd6 image passed rootfs and installer offline checks and an
attended fastboot dry run. Fastboot reported all 12 sparse `userdata` chunks
written, then the post-write product query timed out and the installer
stopped before `boot`. After attended re-entry into fastboot, the product,
unlock state and boot capacity were checked again. The matching image was
written after the guarded recheck. RAM rescue checked the ext4 root
read-only and matched the full padded 64 MiB `boot` hash. Normal reboots
reached the installed root, including the display, touch and Freedreno.

A later local GPIO I2C audio image also matched full `boot` readback and
registered TAS2557 after a normal reboot. With the local HiFi profile,
PipeWire played a WAV and captured microphone frames. Wi-Fi reconnected
after reboot, passed 60 of 60 gateway pings and completed an HTTPS request
bound to `wlan0`. See the
[hardware report](https://github.com/derekross/omamobile/pull/714#issuecomment-7391275657).
The interrupted write recovery still needs an end-to-end rerun before a
release. These development images use privately supplied firmware and local
kernel changes.
The per-write ledger and its unretained fields are in
[NOTES.md](https://github.com/quatrixone/omarchy-mobile/blob/dipper-device-package/device/dipper/NOTES.md#2026-12-01--read-only-rescue-and-single-slot-install-stop).

### 2026-12-01 — L2 stopped at the root-label gate

The verified `06a8cc36…` rescue image RAM-booted on
`7.3.0-rc6-omamobile-push1`. Six disks and 85 partitions read `ro=1`, and
`/proc/iomem` reserved `0x85fc0000–0x8a8fffff`. All 84 non-`userdata`
partitions were captured into a new private off-repository backup; byte
counts and raw SHA-256 values matched a second read on the phone, gzip
integrity checks passed, and the compressed manifest was verified. The
current whole `boot` hash still matches the 2026-11-21 audit. See
[NOTES.md](https://github.com/quatrixone/omarchy-mobile/blob/dipper-device-package/device/dipper/NOTES.md#2026-12-01--read-only-rescue-and-single-slot-install-stop).

Read-only `dumpe2fs -h` found the existing `userdata` label is already
`omamobile-root`, recorded in the private backup's mode-600
`userdata-label.txt`. L2 therefore stopped before any install write. The proposed
initramfs label cannot distinguish this old root from a new root after a
cut-off between writing `userdata` and `boot`. The offline implementation on
`codex/dipper-root-identity` introduces `omamobile-dipper` and checks builder,
installer and initramfs agreement, including rejection of the old root before
fsck or mount. Commit `7c546dda` also adds the Dipper Android v1 image path
behind an exact single-slot descriptor check; its offline fixture verifies
the header and confirms that generic `flash`, `push` and `fastboot` refuse it.
The published descriptor remains RAM-only. Commit `6ae7e5c2` adds a draft
Dipper-only writer in
`tools/dipper/install-phone` is reached through `tools/install-phone` only
after a persistent descriptor is selected. Its offline fastboot fixture covers
one pinned phone, write order, RAM rescue, full-partition readback, and
refusal on several failures. It has not been run against the phone. A full
production image build and an attended dry run remain required before L3.
No flash or `userdata` write was attempted; the phone
returned to fastboot through the rescue helper.

The local signed development repository contains the Dipper runtime package
and four Qualcomm packages built from upstream PR #502. A rootfs build with
the RAM-only package 0.1.6 completed: ext4 label `omamobile-dipper`, matching
kernel modules, image hash, and all rootfs smoke checks passed. It is a build
check, not the install image. A second build with the persistent development
package 0.1.7 was also built and passed rootfs smoke checks. Its real
`tools/install-phone --verify-only` run checked the backup, rescue image,
firstboot answers, rootfs, boot image and sparse conversion without contacting
the phone. It still carries Mesa 1.4 without Freedreno. Upstream [PR #1140](https://github.com/derekross/omamobile/pull/1140)
adds Freedreno and Turnip, so a separate Dipper 0.1.8 package requests
`vulkan-freedreno`, and a rootfs with Mesa 1.5 must be built and verified
before an attended L3 write. An installed-system boot check follows that
write.
An offline persistent initramfs with `qcom-wdt` and a 22.3 MB Android v1 boot
image were built. A separate RAM test variant enabled USB rescue and booted
on the phone without flashing: SSH reported the expected kernel release,
the watchdog feeder ran, `boot` stayed read-only, only `userdata` was writable,
and the old root label was rejected. The phone returned to fastboot. This
does not validate the final `INITRAMFS_USB_RECOVERY=no` image or a freshly
flashed root.
The new RAM test image's `reboot-to bootloader` restarted into the existing
guarded rescue rather than fastboot. That rescue image's own helper reached
fastboot. The rescue image was separately booted from its verified local
SHA-256, its USB SSH host key was pinned for installer readback, and its
`boot` and `userdata` partitions were read-only.
