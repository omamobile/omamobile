<!-- SPDX-License-Identifier: MIT -->
# joyeuse (Redmi Note 9 Pro): RAM-only first light

**Status (2026-12-28):** RAM-only (`fastboot boot`) first light passed on
7.3.0-rc6-omamobile-push1 with the mainline `sm7125-xiaomi-joyeuse.dtb` and the
Alpine initramfs: framebuffer console, USB NCM + ACM, SSH, fed `qcom_wdt`, all
85 UFS partitions `ro=1`; display and touch also pass (panel huaxing ft8756,
touch focaltech ft8756). Between 2026-12-25 12:53 and 2026-12-26 03:52 the
phone was written to (`boot` and `userdata` flashed, `dtbo` erased) during a
desktop attempt: stock `boot` and `dtbo` were put back on 2026-12-26 03:52,
`userdata` still holds the last flashed image, and every write's date and
checksum is in [NOTES.md](NOTES.md), "Writes to the phone". On 2026-12-27/28
the owner ran further single-slot experiments on `boot` (`dtbo` erased,
`userdata` holding the Arch root) and reached Omamobile Desktop with Adreno
618 acceleration; see [NOTES.md](NOTES.md) for the exact writes, checksums
and kernel fixes.

joyeuse has one OS `boot` partition and the bootloader reports `slot-count:0`.
The descriptor is `BOOT_METHOD=ram-only`; the builder makes one `fastboot boot`
image and the initramfs keeps every UFS partition read-only.

## One non-obvious step

**`fastboot erase dtbo` is required before `fastboot boot` of a mainline DTB.**
With the stock `dtbo` partition present, ABL applies the JOYEUSE `dtbo` overlay
to the DTB we send; its fragments target stock-DTB symbols (`&mdss_mdp`,
`&ufshc_mem`, …) that the mainline DTB does not have, and the boot fails (black
screen, then the charger animation). Save the partition first and restore it
before booting Android again:

**Do not run `fastboot erase dtbo` yet:** the erase is a write to the phone,
so it waits like any other for a CONTRIBUTING §3.1 entry; #1599 (boot the
bootloader's device tree first, then ours with kexec) may avoid it here too.

```sh
adb shell 'su -c "dd if=/dev/block/by-name/dtbo"' > dtbo-stock.img   # read-only
sha256sum dtbo-stock.img
adb reboot bootloader
fastboot erase dtbo
SSH_PUBKEY=~/.ssh/id_ed25519.pub tools/joyeuse/build
fastboot boot out/joyeuse/boot.img
# ... test ...
fastboot flash dtbo dtbo-stock.img   # restore
fastboot reboot
```

## Build and probe

Set `DEVICE=joyeuse` and build the kernel first (`bin/omamobile kernel`, needs
the `omamobile-build:24.04` image and the pinned toolchain). The builder needs
the panel and touch drivers that are not in linux-omamobile yet: they are on
the branch
[`omamobile-sm7125-panel`](https://github.com/caturpamunqkas/linux-omamobile/tree/omamobile-sm7125-panel)
of `caturpamunqkas/linux-omamobile` (commit `627635be`, on top of `omamobile`),
selected by `device/joyeuse/kernel.config` (`=m`):

- `drivers/gpu/drm/panel/panel-huaxing-ft8756.c` — GPL-2.0-only, generated with
  `linux-mdss-dsi-panel-driver-generator` from the vendor device tree; the
  on-command sequence is the vendor's, taken from the stock DT.
- `drivers/input/touchscreen/ft8756.c` — GPL-2.0-only, from FocalTech and Xiaomi
  sources (Nikroks); it loads `focaltech_ts_fw_huaxing.bin`.
- `sm7125-xiaomi-common.dtsi` gets the panel and touch nodes and drops the
  `simple-framebuffer` node.

Then set `SSH_PUBKEY` and run `tools/joyeuse/build`; it writes
`out/joyeuse/boot.img`,
`initramfs.cpio.gz` and `SHA256SUMS`. The initramfs provides USB networking at
`172.16.42.1`, SSH on it (not on 0.0.0.0) and a getty on `ttyGS0`. Give the
laptop `172.16.42.2/24` on the phone's USB interface (a NetworkManager profile
or `ip addr add 172.16.42.2/24 dev <if>`). Do not commit the key or the images.

The image geometry is the phone's own stock boot header (v2, page 4096,
base 0, kernel `0x8000`, ramdisk `0x1000000`, tags `0x100`, dtb `0x1f00000`)
and is packed with the pinned `mkbootimg.py`. Without a USB host the image
shows its dmesg on screen and powers off after about a minute: it cannot fall
back to a second slot (there is none), and a panic would restart the same
flashed image again and again.

## What remains

- Stay RAM-only: a lasting install and any write (`boot`, `userdata`, erasing
  `dtbo`) need a CONTRIBUTING §3.1 entry for this single-slot phone first. The
  2026-12-25/26 writes and their restore are in [NOTES.md](NOTES.md), "Writes
  to the phone".
- The read-only copy of every partition except `userdata` and `super` (SHA-256
  taken on the phone, compared here) is kept off the repository at
  `../captures/joyeuse-partitions-2026-12-26/`.
- Kernel log warnings to fix: `arm-smmu 5040000.iommu` deferred probe timeout
  (needs the interconnect/icc providers as built-in), `qcom-cpufreq-hw` ICC
  paths, `qcnoc-sc7180`/`gcc-sc7180` `sync_state()` pending.
- Next stages: GPU (Adreno 618, a618 freedreno), Wi-Fi (WCN3990), audio,
  suspend. Display and touch passed on the RAM boot.
