# Hardware video (the MFC), opt-in

The Pixel 7 (panther) and the Pixel 8 Pro (husky) have a Samsung MFC, the
block that decodes and encodes video so the CPU doesn't have to. The kernel
describes it (linux-omamobile [#250](https://github.com/omamobile/linux-omamobile/pull/250)
for panther, [#289](https://github.com/omamobile/linux-omamobile/pull/289)
for husky) but leaves it **off**. This page is for an owner of a development
phone who wants to turn it on anyway.

## Why it's off

The MFC's System MMU and S2MPU (two of each on panther) aren't described in
the kernel yet, so they stay as the bootloader leaves them (in bypass on
panther; not checked on husky). Treat Google's closed firmware, parsing
whatever video it is handed, as able to reach all memory below 4 GiB, the
kernel's included. Any program that can open the video node can feed it,
so only use it for video you trust, and unload it (`sudo modprobe -r
s5p_mfc`) when you're done. Describing them
(`iommus`) is what would turn it on by default. On husky that is more than a
device-tree change: its System MMU is a v9 block, and the kernel's
exynos-iommu driver only knows layouts up to v7, so it needs a driver
variant first, and pd_mfc and the CMU_MFC clocks need describing too.

## What was tested

husky (MFC v16.6), one phone, 2026-11-23 unless a line says otherwise, with #289's commits and a test
overlay carrying the same 256 MiB pool #297 adds (the file
itself hasn't booted yet; [husky notes](../device/husky/NOTES.md)):

- Decode with FFmpeg, bit-exact against software: H.264, HEVC and VP9
  1080p. VP8 not tried.
- Encode: H.264 720p at 4 Mbit/s, 43.4 dB PSNR, on an earlier 128 MiB pool,
  not repeated with 256 MiB. HEVC and VP8 encode not tried.
- 4K (2160p30) doesn't decode: ENOMEM inside the pool.
- Four 1080p decodes at once: two got ENOMEM, the other two ran until the
  60 C heat stop and weren't seen to finish.
- Not tested: the module loading by itself at boot (it was blacklisted and
  loaded by hand), suspend and resume with it loaded, power draw.

panther (MFC v15): the driver offers H.264, HEVC, VP8 and VP9 decode and
H.264, HEVC and VP8 encode; no results are written down in this repo
([panther notes](../device/panther/NOTES.md)).

Two husky limits:

- It needs both `clk_ignore_unused` and `pd_ignore_unused` on the command
  line (`VENDOR_CMDLINE`, it has both today): the MFC's power domain and
  clocks aren't described, so it runs on what the bootloader leaves on. If
  a later release drops `pd_ignore_unused`, don't use this overlay until
  pd_mfc is described.
- The overlay switches on a 256 MiB reusable pool below 4 GiB that the
  kernel describes but leaves disabled
  ([#297](https://github.com/omamobile/linux-omamobile/pull/297)). The
  display pool fits beside it with no room to spare, so don't combine it
  with other overlays that reserve memory in that range.

## Turning it on

This needs a build host set up as in [CONTRIBUTING.md §4](../CONTRIBUTING.md#4-the-development-loop),
a kernel with #289 and #297 (husky; the MFC is in kernel-2026.11.24, the
pool isn't in a `kernel-*` tag yet, so the overlay won't apply on
2026.11.24 or older) or #250 (panther), and the phone running a
development install from slot B: `bin/omamobile push` refuses a release on
slot A, and there is no supported route for one yet. For a Pixel 7,
use `panther` wherever `husky` appears, `s5p-mfc-v15.fw`, and no `-s`.

1. Stage the firmware from your own factory image (Omamobile can't ship it):

   ```
   tools/extract-vendor-firmware -d husky [-s <SKU>] -o out/vendor-firmware <factory-image.zip>
   tar -C out/vendor-firmware -cf - usr/lib/firmware/updates/s5p-mfc-v16.fw | tools/phone-ssh 'tar -C / -xf -'
   ```

   `-s` (optional) is husky's hardware SKU, which picks the Wi-Fi NVRAM; see the tool's `-h`. The tar line copies
   only the MFC's file; drop the path after `usr` to install every staged
   file.

2. Add `DTB_OVERLAYS="mfc"` to `device/husky/device.conf` on the build host
   (if a `DTB_OVERLAYS` line is already there, add `mfc` to it). Keep it a
   local change. On husky, blacklist `s5p_mfc` on the phone first, since
   it has never loaded by itself at boot (in a shell on the phone):

   ```
   echo 'blacklist s5p_mfc' | sudo tee /etc/modprobe.d/s5p-mfc-test.conf
   ```

   Then build and write (`push` restarts the phone):

   ```
   DEVICE=husky bin/omamobile kernel
   grep S5P_MFC ~/omamobile-kernel/out/.config   # wants =m; your $KERNEL_OUT if set
   DEVICE=husky bin/omamobile modules
   DEVICE=husky bin/omamobile initramfs
   DEVICE=husky bin/omamobile images      # prints "DTB overlays: mfc"
   DEVICE=husky bin/omamobile push
   ```

3. After the restart, load it by hand with `sudo dmesg -w` running in a
   second shell:

   ```
   sudo modprobe s5p_mfc
   ls /dev/video*
   ```

**A phone-side kernel update drops it.** `omamobile-boot-update` builds the
images from the installed `device.conf`, which doesn't list `mfc`. With
`AUTO_WRITE=yes` in `/etc/omamobile/boot-update.conf` (the default is no),
or a manual `omamobile-boot-update write`, the new images come without the
overlay. Repeat step 2 with that kernel on the host.

**Turning it off:** remove `mfc` (or the line) from `device.conf`, run
`DEVICE=husky bin/omamobile images` and `push` again.

## Using it

The driver is a stateful V4L2 memory-to-memory decoder and encoder. FFmpeg's
v4l2m2m codecs are the ones tested (example commands):

```
ffmpeg -c:v h264_v4l2m2m -i clip.mp4 -f null -        # decode (also hevc_v4l2m2m, vp9_v4l2m2m)
ffmpeg -i in.mp4 -c:v h264_v4l2m2m -b:v 4M out.mp4    # encode
```

`mpv --hwdec=v4l2m2m-copy` and GStreamer's `v4l2h264dec` go through the same
interface; both were tried on the 128 MiB pool (the mpv runs on screen
were let run to 75 C) ([#289](https://github.com/omamobile/linux-omamobile/pull/289)), not yet with 256 MiB.

Keep an eye on the heat: the four-at-once run was stopped at 60 C, and power
draw isn't measured.
