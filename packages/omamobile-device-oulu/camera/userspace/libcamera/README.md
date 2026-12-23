<!-- SPDX-License-Identifier: MIT -->
# libcamera changes for oulu (MT6878)

Four patches for `packages/libcamera` (the shared Omamobile libcamera 0.7.2
package, currently pkgrel 4.23, built for cheetah and reused for oulu).  They
are staged here, not applied to `packages/libcamera` by this task; the shared
package is owned by integration.  All are plain unified diffs (no
`Signed-off-by:`): apply from the libcamera source root with
`patch -Np1 -i <file>` or copy the hunks into the PKGBUILD `prepare()`.  The
first two are required for bring-up; 0003/0004 are recommended follow-ups
that apply cleanly in sequence.

| Patch | What | Source / licence |
| --- | --- | --- |
| `../patches/0001-pipeline-simple-Add-MediaTek-CAMSV.patch` | Adds `{ "mtk-camsv", {}, true }` to `supportedDevices[]` in `src/libcamera/pipeline/simple/simple.cpp`, so the simple pipeline matches the MediaTek CAMSV media device with the software ISP enabled. | libcamera v0.7.2; same one-line change as `Serlk/titan2-camera` patch 0001 (libcamera licences) and the postmarketOS libcamera patch `0003-pipeline-simple-Add-support-for-MediaTek-CAMSV.patch` (LGPL-2.1-or-later). |
| `../patches/0002-libcamera-Add-oulu-sensor-helpers.patch` | Adds `CameraSensorHelper` classes for `imx896` (black level 4096, `AnalogueGainLinear{ 0, 16384, -1, 16384 }`), `s5kjns` and `s5k3k1` (black level 4096, `AnalogueGainLinear{ 1, 0, 0, 32 }`), aliases `s5kjns-uw`, `s5kjn1s`, `s5kjn1s_uw`, and sensor properties for all six names (unit cell 1000×1000 for IMX896, two-entry `Disabled`/`Solid Black` test pattern map from the kernel driver menus, two-frame delays).  S5KJNS/S5K3K1 unit cell is left empty until a citable source / on-phone check. | Register formulas and pedestal values (0x40 at 10 bits) from Motorola's GPL-2.0 kernel sensor drivers (`mot_imx896mipiraw_Sensor.c`, `mot_oulu_s5kjnsmipiraw_Sensor.c`, `mot_s5k3k1mipiraw_Sensor.c`); the IMX896 gain model and unit cell match the `nixos-fp6` libcamera patches 0005/0006 (LYT-700C), the S5KJNS helper matches `tb323fu-linux` libcamera patch 0002; libcamera code LGPL-2.1-or-later. |
| `../patches/0003-software-isp-Prefer-system-dma-heap-for-output.patch` | Prefer `/dev/dma_heap/system` for software ISP output buffers (binned 12 MP output is tight in CMA=384 MiB), falling back to CMA/udmabuf. | Based on `Serlk/titan2-camera` patch 0011; libcamera code LGPL-2.1-or-later. |
| `../patches/0004-pipeline-simple-Take-frame-start-from-video-node.patch` | Let the simple pipeline use `V4L2_EVENT_FRAME_SYNC` from the capture video node if no subdevice emits it (inert until CAMSV queues frame-start events). | Based on `Serlk/titan2-camera` patch 0002; libcamera code LGPL-2.1-or-later. |

## Applying in `packages/libcamera/PKGBUILD`

1. Copy the four patch files to `packages/libcamera/`, e.g.
   `0058-pipeline-simple-Add-MediaTek-CAMSV.patch`,
   `0059-libcamera-Add-oulu-sensor-helpers.patch`,
   `0060-software-isp-Prefer-system-dma-heap-for-output.patch` and
   `0061-pipeline-simple-Take-frame-start-from-video-node.patch`.
2. Add all to `source=()` and their `sha512sum` to `sha512sums=()`.
3. Add four `patch -Np1 < ../…patch` lines in `prepare()` (0001, 0002 then
   0003, 0004; all apply cleanly in sequence).
4. Bump `pkgrel` and rebuild with `tools/build-packages packages/libcamera`
   (or the phone's native package flow after review); test on cheetah that
   its cameras still enumerate.
5. Tuning YAMLs are **not** in this patch: the oulu YAMLs live beside this
   README in `libcamera/ipa/simple/` and are installed by the oulu device
   package into `/usr/share/libcamera/ipa/simple/` (device-specific tuning,
   updated without rebuilding libcamera).  The same names in
   `/etc/libcamera/ipa/simple/` override them (libcamera searches
   `/etc/libcamera/ipa` before `/usr/share/libcamera/ipa`), which is where
   owner-measured per-phone tuning goes; `LIBCAMERA_IPA_CONFIG_PATH` and
   `LIBCAMERA_SIMPLE_TUNING_FILE` override for a single run.

## What the kernel must provide

From libcamera 0.7.2 `CameraSensorRaw::init()` and the simple pipeline
(`src/libcamera/sensor/camera_sensor_raw.cpp`, `.../pipeline/simple/simple.cpp`):

- media device driver name `mtk-camsv` (`mtk_cam-sv.c` sets `vdev`/platform
  driver name `mtk-camsv`, `media_device_info.driver` comes from the platform
  driver name);
- each sensor entity `MEDIA_ENT_F_CAM_SENSOR` with a source pad and the
  mandatory V4L2 controls `ANALOGUE_GAIN`, `EXPOSURE`, `HBLANK`, `VBLANK`,
  `PIXEL_RATE` and `CAMERA_ORIENTATION` (from DT `orientation`/`rotation`
  via `v4l2_fwnode_device_parse`), plus `get_selection` returning
  `CROP_BOUNDS`, `CROP_DEFAULT` and `CROP` on the sink pad;
- sensor -> SENINF port subdev -> CAMSV video node, formats passed through
  unchanged, CAMSV video node `V4L2_CAP_IO_MC` with `ENUM_FMT` by mbus code
  and single-planar MMAP/DMABUF buffers (`mtk-camsv` already matches this
  shape; formats are unpacked 16-bit `RG10` = libcamera `SRGGB10` etc., which
  the CPU and EGL debayer both accept);
- a sensor model name (`V4L2Subdevice::model()`) matching the helper/property
  key (`imx896`, `s5kjns`, `s5k3k1`); tuning `<model>.yaml` loaded from
  `/etc/libcamera/ipa/simple/` then `/usr/share/libcamera/ipa/simple/`;
- enough CMA for the CAMSV `vb2_dma_contig` buffers and the software ISP
  output (`kernel/configs/omamobile.config` sets `CONFIG_CMA_SIZE_MBYTES=384`;
  patch 0003 moves software ISP output to `/dev/dma_heap/system` to leave CMA
  for input; see `../USERSPACE-RE.md` section 6).

Kernel2 (read-only snapshot 2026-12-19) supplies the mandatory controls,
crop selections and built-in mode tables for all four sensors, and names the
subdevs `imx896`, `s5kjns`, `s5k3k1`.  Still open kernel-side: no sensor DT
node has `orientation`/`rotation`, and `s5kjn1s.c`/`s5k3k1.c` do not call
`v4l2_fwnode_device_parse()`, so `V4L2_CID_CAMERA_ORIENTATION` is missing
and libcamera rejects those three instances until fixed.  CAMSV does not
emit frame-start events yet, so patch 0004 is inert; IMX896's DT endpoint is
3-lane C-PHY at 1,200,000,000 Hz (`sensor@10`).

The helper key is the sensor subdev name before the first space
(`V4L2Subdevice::model()`): the current kernel2 drivers set `imx896`,
`s5kjns` (both front and ultra-wide; `s5kjn1s.c` hard-codes the subdev name)
and `s5k3k1`.  Patch 0002 registers `s5kjns` plus the `s5kjns-uw` variant key
and the older `s5kjn1s`/`s5kjn1s_uw` aliases, so a kernel rename still gets
the helper/properties.  The installed tuning YAMLs cover the same names:
`s5kjns.yaml` serves both JNSS instances today; `s5kjns-uw.yaml` is ready if
the driver names the UW variant `s5kjns-uw`.

## Useful follow-up patches from the public MT6878 work (not all staged here)

`device/oulu/camera/OSINT-SOURCES.md` ranks the public sources.  Patches 0003
(system dma-heap output, Titan 2 0011) and 0004 (frame-start from video node,
Titan 2 0002) are staged above.  The further continuations are:

`Serlk/titan2-camera` patches 0006-0026 also carry manual focus through
`LensPosition`, linear-metering AF/AE/AGC/AWB improvements, lens-shading
maps, tone curve and GPU detail; `nixos-fp6` contributes quad-Bayer CFA
support (needed only if the 8192×6144 full-res mode is attempted);
`tb323fu-linux` contributes an alternative SoftISP patchset.  Reconcile
against `packages/libcamera` 0.7.2's existing 57 patches rather than
stacking duplicates; none is required for the first raw preview + still +
torch path.
