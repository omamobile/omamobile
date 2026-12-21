<!-- SPDX-License-Identifier: MIT -->
# Installing Omamobile on the Moto Edge 2025 (`oulu`, XT2519V)

This is the fresh-clone source-build install for the Moto Edge 2025
(`oulu`, MediaTek MT6878). It builds the kernel from the companion
`linux-omamobile` PR branch, builds the Omamobile packages and root image on
the laptop, flashes slot B's three boot images, and streams the root image to
`userdata` over the initramfs USB SSH link. It needs a bootloader-unlocked
phone and a Linux build host with Docker (`qemu-user-static-binfmt` for the
aarch64 package/root image builds), `adb`, `fastboot` **34.0.5**, `e2fsprogs`,
`zstd`, `lz4`, `cpio`, `openssl`, `gnupg`, `python3`, `unzip`, `binutils`,
`erofs-utils`, an SSH key (`~/.ssh/id_ed25519.pub`; create one with
`ssh-keygen -t ed25519` if you have none) and about 40 GB free.

**Safety:** only slot B's `boot_b`, `init_boot_b`, `vendor_boot_b` and
`userdata` are written. Never flash `preloader`, `lk*`, `vbmeta*`, `dtbo*`,
`super`, `misc`, `metadata`, `modem*`, `persist`, `nv*` or any calibration
partition, never relock the bootloader, and never run Motorola's flashfile /
LMSA rescue flow past connect (it flashes preloader). Stock Android boots slot
B on this phone: installing replaces it; keep your own stock slot B boot
images and be prepared to restore them + factory-reset `userdata` to go back.
Use fastboot 34.0.5 only.

## 1. Clone the two PR branches

```sh
git clone https://github.com/robertzas/omarchy-mobile.git omarchy-mobile
cd omarchy-mobile
git checkout oulu-pr

# companion kernel PR branch (public fork; replace the ref with the final
# kernel PR branch/tag once it is pushed)
export KERNEL_BASE=$HOME/omamobile-kernel
export KERNEL_OUT=$KERNEL_BASE/out-int
mkdir -p "$KERNEL_BASE" "$HOME/android"
git clone --branch omamobile-oulu-int16 \
  https://github.com/robertzas/linux-omamobile.git "$KERNEL_BASE/linux"
```

The kernel tree is intentionally outside this repository (docs/RELEASES.md
§4); `KERNEL_OUT` defaults to `$KERNEL_BASE/out-int` and `DEVICE=oulu` selects
`device/oulu/device.conf` and `device/oulu/kernel.config`.

Build the build container and fetch the pinned toolchain (public AOSP
prebuilts, checksum-locked in `tools/toolchain.lock`):

```sh
docker build --build-arg UID="$(id -u)" --build-arg GID="$(id -g)" \
  -t omamobile-build:24.04 docker
tools/fetch-toolchain
```

Download/fetch Android platform-tools **34.0.5** from Google's public
platform-tools archive and record the fastboot path:

```sh
export FASTBOOT=/path/to/platform-tools-34.0.5/fastboot
"$FASTBOOT" --version   # must name 34.0.5
```

## 2. Build the kernel, modules, initramfs and boot images

```sh
export DEVICE=oulu
bin/omamobile kernel
bin/omamobile modules
bin/omamobile initramfs
bin/omamobile images
```

`kernel` merges `kernel/configs/omamobile.config` and `device/oulu/kernel.config`
into arm64 defconfig and builds `$KERNEL_OUT/arch/arm64/boot/Image.gz` and
`mediatek/mt6878-motorola-oulu.dtb`. `modules` writes
`$KERNEL_OUT/modules-<release>.tar.zst`. `initramfs` packs the shared init,
the oulu `UFS_RW` allowlist, `omamobile-root` label and your `$HOME/.ssh/*.pub`
keys. `images` writes `$KERNEL_OUT/images/{boot,init_boot,vendor_boot}.img`,
`DEVICE`, and MTK LK v4 header evidence (no dtbo/vbmeta/preloader).

## 3. Build the packages and root image

Use a fresh local signing key (never commit `keys/`; the maintainer release
key is not needed). Import the signed published packages (including the
pinned Omarchy release and Hyprland) from pkgs.omamobile.org with
`tools/fetch-published`, then build the two changed slow packages on top
(libcamera 0.7.2-4.24, Mesa 26.2.4-1.5), then the rest of the local packages
(including `omamobile-device-oulu` 0.2.4-3):

```sh
tools/local-key-init oulu
tools/fetch-published out/oulu/published
tools/build-packages --local oulu --import out/oulu/published \
  packages/libcamera packages/mesa
tools/build-packages --local oulu
KERNEL_OUT="$KERNEL_OUT" DEVICE=oulu \
  tools/build-rootfs --local oulu --version 2026.12.21-oulu
```

This builds the Arch Linux ARM + Omarchy root image
`out/oulu/omamobile-rootfs-oulu-2026.12.21-oulu-aarch64.img.zst` (the root
image build runs `tests/rootfs-smoke`). The `--import` run replaces the
published Mesa/libcamera with the patched builds from this branch; the next
run keeps them because slow packages are skipped unless named.

## 4. Stage the phone's own firmware (proprietary, never committed)

Omamobile never ships Motorola/MediaTek firmware. Use your own stock
firmware for the matching build (`A171VDH.45-24`, e.g. the local flashfile
zip) and extract only the allowlisted files on this laptop:

```sh
FW=$HOME/oulu-firmware   # outside the repository: the extractor refuses out/
tools/extract-oulu-firmware --stage --from-zip STOCK.zip \
  --out "$FW" --tiers required,optional
# also pull the stock apusys.img for the overlay builder
unzip -j STOCK.zip apusys.img -d "$FW-stock"
tools/build-oulu-firmware-overlay \
  --from-dir "$FW" \
  --apusys-stock "$FW-stock/apusys.img" \
  --out out/oulu-firmware-overlay

V=2026.12.21-oulu
zstd -q -d --sparse -o out/oulu/rootfs-firmware.img \
  out/oulu/omamobile-rootfs-oulu-$V-aarch64.img.zst
out/oulu-firmware-overlay/install-overlay.sh \
  --image out/oulu/rootfs-firmware.img --apply
zstd -q -T0 -12 -f out/oulu/rootfs-firmware.img \
  -o out/oulu/omamobile-rootfs-oulu-$V-firmware.img.zst
(cd out/oulu && sha256sum omamobile-rootfs-oulu-$V-firmware.img.zst \
  > omamobile-rootfs-oulu-$V-firmware.img.zst.sha256)
cp out/oulu/omamobile-rootfs-oulu-$V-aarch64.MANIFEST \
  out/oulu/omamobile-rootfs-oulu-$V-firmware.MANIFEST
rm -f out/oulu/rootfs-firmware.img
```

The overlay adds the AW88261 ACF, DW9784 tele program and diagnostic APU
firmware under `/usr/lib/firmware/updates/`, plus the owner-only archive
under `/usr/share/omamobile/device-oulu/owner-firmware/`. It is not loaded
automatically from the archive. **Known gap:** Wi-Fi's phone-specific NVRAM
(`mediatek/mt6878-wifi-nvram.bin`, the 256-byte settings + TLV blob from the
phone's `nvram` partition entry `nvdata/APCFG/APRDEB/WIFI`) is not in the
stock flashfile zip; without it the Wi-Fi driver probes but cannot bring up
the radio. If you extract your own, place it at
`/usr/lib/firmware/updates/mediatek/mt6878-wifi-nvram.bin` in the raw image
before recompressing; keep it on your own machine and do not share it.

## 5. Prepare the root image with your answers and key

```sh
W=$HOME/.cache/omamobile-oulu
mkdir -p "$W"
# create a private password file (never commit it) and generate answers:
( umask 077; printf '%s\n' 'choose-a-password' > "$W/password" )
device/oulu/firstboot/firstboot-answers.sh \
  --user alex --password-file "$W/password" \
  --hostname oulu-phone --timezone UTC \
  --ssh-key "$HOME/.ssh/id_ed25519.pub" --out "$W/firstboot.conf"
rm -f "$W/password"

device/oulu/oulu-install prepare-rootfs \
  --rootfs out/oulu/omamobile-rootfs-oulu-$V-firmware.img.zst \
  --answers "$W/firstboot.conf" --work "$W" \
  --descriptor device/oulu/device.conf --install-proposed-descriptor \
  --boot-update-auto-write no
```

`prepare-rootfs` validates the answers with the real `omamobile-firstboot`
parser, injects `/etc/omamobile/firstboot.conf`, `/root/.ssh/authorized_keys`
and `/etc/omamobile/boot-update.conf`, checks the ext4 label with
`e2fsck -fn`, and writes `$W/rootfs-install.img` + `.sha256`.

## 6. Flash slot B boot images (fastboot 34.0.5)

With the phone bootloader-unlocked, reporting slot B (stock oulu boots slot
B; the tool refuses slot A and never calls `set-active`) and in Fastboot Mode
(phone off, hold Volume Down + Power until Fastboot Mode appears):

```sh
ENV=$W/device.env
FASTBOOT="$FASTBOOT" device/oulu/verify-device.sh --no-adb --env "$ENV"
# exit 0 = selected unique product=oulu; never prints the serial

device/oulu/oulu-install flash-boot \
  --images "$KERNEL_OUT/images" \
  --descriptor device/oulu/device.conf \
  --fastboot "$FASTBOOT" --device-env "$ENV" \
  --execute --confirm XT2519V \
  --approve-slot-b-write --approve-ufs-guard --reboot
```

This flashes only `boot_b`, `init_boot_b`, `vendor_boot_b` with the pinned
serial and restarts into the install-mode initramfs. It never calls
`set-active`, `erase`, `-w` or writes `userdata`/dtbo/vbmeta/preloader.

## 7. Boot the initramfs, connect USB networking, stream the root

After ~20 s the initramfs boots with USB NCM (`1d6b:0104`) and SSH; with
stock/encrypted `userdata` it stays in the initramfs rescue shell. Configure
the laptop side once:

```sh
sudo device/oulu/firstboot/host-usb-net.sh setup --wait 120
# (or use the nmcli profile: device/oulu/firstboot/host-usb-net.sh nmcli-command)

for i in $(seq 1 60); do timeout 5 tools/phone-ssh true && break; sleep 2; done
timeout 10 tools/phone-ssh 'cat /etc/omamobile-ufs-rw; cat /etc/omamobile-root-label'
# expect: boot_b init_boot_b vendor_boot_b userdata / omamobile-root
```

Stream the prepared image to the unique `PARTNAME=userdata` partition:

```sh
device/oulu/oulu-install-stream \
  --image "$W/rootfs-install.img" \
  --descriptor device/oulu/device.conf \
  --state "$W/stream.state" \
  --execute --confirm XT2519V --approve-userdata-write --reboot
```

The streamer rechecks board compatible (`motorola,oulu`), slot `_b`, the
allowlist, every partition's `ro` state and the whole-disk node, writes
`userdata` last-superblock-first in resumable chunks, verifies the remote
SHA-256 + ext4 label, and reboots. If the link drops, rerun the same command
with the same `--state` file to resume. On the next boot the initramfs grows
`omamobile-root` to fill `userdata`, repairs/checks it, mounts it
`rw,noatime,errors=remount-ro`, and switches to systemd; `omamobile-firstboot`
creates the user from `firstboot.conf` and deletes it.

## 8. First boot check

```sh
for i in $(seq 1 60); do timeout 5 tools/phone-ssh 'true' && break; sleep 5; done
timeout 10 tools/phone-ssh 'uname -r; findmnt -no SOURCE,FSTYPE,OPTIONS /; test -e /etc/omamobile/firstboot.conf && echo pending || echo done'
```

Expect the kernel release built in step 2, ext4 root on the discovered
`/dev/sdX96` (`userdata`), and `done`. See [NOTES.md](NOTES.md) for what
works and the explicit gaps. To roll back to Android: restore your stock slot
B `boot`/`init_boot`/`vendor_boot` images, then factory-reset `userdata` from
stock recovery; never hand-flash calibration/NV partitions.

## Known gaps of this fresh-clone flow

- The release bundle/guided installer (`tools/install-phone`, `make-bundle`)
  refuses `BOOT_METHOD=mtk-lk`; this source-build flow is what works today.
- `omamobile-boot-update` has no `mtk-lk` hook; kernel updates are reflashed
  with `oulu-install flash-boot` after rebuilding kernel + images.
- An initramfs built without `--release` contains the builder's
  `$HOME/.ssh/*.pub`; keep that image (and derived boot images) private or
  build with a separate release/initramfs key setup once supported.
- Wi-Fi NVRAM and per-phone calibration are not in the stock zip (see §4);
  the vendor firmware overlay is owner-local and must not be committed.
- Modem telephony, fingerprint auth, sensors, NFC, suspend and video codecs
  are not working yet; see [NOTES.md](NOTES.md).
