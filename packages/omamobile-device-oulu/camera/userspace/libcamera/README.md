<!-- SPDX-License-Identifier: MIT -->
# libcamera changes for oulu (MT6878)

The four oulu libcamera patches are in the companion libcamera package PR as
`0059-pipeline-simple-Add-MediaTek-CAMSV.patch`,
`0060-libcamera-Add-oulu-sensor-helpers.patch`,
`0061-pipeline-simple-Take-frame-start-from-video-node.patch` and
`0062-software-isp-Prefer-system-dma-heap-for-output.patch`. This branch's
`packages/libcamera/` carries only the base package through
`0058-libcamera-Add-the-sensors-of-the-Motorola-Edge-50-Fu.patch`; the four
patches above are applied by the companion PR's `packages/libcamera/PKGBUILD`
(package version 0.7.2-4.25 or newer). The first two are required for
bring-up; 0061 is inert until CAMSV queues
frame-start events, and 0062 is enabled only for the MediaTek CAMSV simple
pipeline by default (other pipelines keep the CMA-first allocator and can opt
in with `LIBCAMERA_SOFTISP_SYSTEM_HEAP`).

| Patch | What |
| --- | --- |
| `0059-pipeline-simple-Add-MediaTek-CAMSV.patch` | Adds `{ "mtk-camsv", {}, true }` to `supportedDevices[]` in `src/libcamera/pipeline/simple/simple.cpp`, so the simple pipeline matches the MediaTek CAMSV media device with the software ISP enabled. |
| `0060-libcamera-Add-oulu-sensor-helpers.patch` | Adds `CameraSensorHelper` classes and properties for `s5kjns`, `s5kjns-uw` and `s5k3k1` (black level 4096, `AnalogueGainLinear{ 1, 0, 0, 32 }`), aliases `s5kjn1s`, `s5kjn1s_uw`, and two-entry `Disabled`/`Solid Black` test pattern maps and two-frame delays; also updates the oulu IMX896 properties entry on top of `0058` (unit cell 1000x1000 and solid-black test-pattern map). The IMX896 main camera helper, base properties and baseline `imx896.yaml` come from `0058-libcamera-Add-the-sensors-of-the-Motorola-Edge-50-Fu.patch` in the base libcamera package. Register formulas and pedestal values (0x40 at 10 bits) come from Motorola's GPL-2.0 kernel sensor drivers; the S5KJNS helper matches the tb323fu-linux libcamera patch. |
| `0061-pipeline-simple-Take-frame-start-from-video-node.patch` | Lets the simple pipeline take `V4L2_EVENT_FRAME_SYNC` from the capture video node when no subdevice emits it (inert until CAMSV queues frame-start events). |
| `0062-software-isp-Prefer-system-dma-heap-for-output.patch` | Prefers `/dev/dma_heap/system` for software ISP output buffers when the pipeline opts in (MediaTek CAMSV does; other pipelines keep CMA-first allocation), falling back to CMA/udmabuf, because binned 12 MP RGB output is tight in a small CMA region. |

## Tuning files and configuration

`camera/userspace/libcamera/configuration.yaml` is installed by this device
package as `/etc/libcamera/configuration.yaml` (a backup file). The oulu
tuning YAMLs are installed as follows:

- `imx896.yaml` goes to `/etc/libcamera/ipa/simple/imx896.yaml` (also a backup
  file) so this device's tuning overrides the baseline
  `/usr/share/libcamera/ipa/simple/imx896.yaml` shipped by libcamera's 0058
  patch without a pacman file conflict;
- `s5kjns.yaml`, `s5kjns-uw.yaml` and `s5k3k1.yaml`, plus the older
  `s5kjn1s.yaml`/`s5kjn1s_uw.yaml` aliases, go to
  `/usr/share/libcamera/ipa/simple/` (the libcamera package owns none of
  those names).

libcamera searches `/etc/libcamera/ipa/simple/` before
`/usr/share/libcamera/ipa/simple/`, so owner-measured per-phone tuning belongs
in `/etc/libcamera/ipa/simple/<model>.yaml`. For a single run,
`LIBCAMERA_SIMPLE_TUNING_FILE=/path/to/<model>.yaml` overrides the tuning file
directly, while `LIBCAMERA_IPA_CONFIG_PATH=/path/to/dir` replaces the config
directory search list and looks for `<dir>/simple/<model>.yaml` (the pointed
directory must contain a `simple/` subdirectory).

## What the kernel must provide

From libcamera 0.7.2 `CameraSensorRaw::init()` and the simple pipeline:

- media device driver name `mtk-camsv`, so the simple pipeline matches and
  enables the software ISP;
- each sensor entity `MEDIA_ENT_F_CAM_SENSOR` with a source pad and the
  mandatory V4L2 controls `ANALOGUE_GAIN`, `EXPOSURE`, `HBLANK`, `VBLANK`,
  `PIXEL_RATE` and `CAMERA_ORIENTATION` (from DT `orientation`/`rotation`
  via `v4l2_fwnode_device_parse`), plus `get_selection` returning
  `CROP_BOUNDS`, `CROP_DEFAULT` and `CROP` on the sink pad;
- sensor -> SENINF port subdev -> CAMSV video node, formats passed through
  unchanged, CAMSV video node `V4L2_CAP_IO_MC` with `ENUM_FMT` by mbus code
  and single-planar MMAP/DMABUF buffers;
- a sensor model name (`V4L2Subdevice::model()`) matching the helper/property
  key (`imx896`, `s5kjns`, `s5kjns-uw`, `s5k3k1`); tuning `<model>.yaml`
  loaded from `/etc/libcamera/ipa/simple/` then
  `/usr/share/libcamera/ipa/simple/`;
- enough CMA for the CAMSV `vb2_dma_contig` buffers and the software ISP
  output (`CONFIG_CMA_SIZE_MBYTES=384`; patch 0062 moves software ISP output
  to `/dev/dma_heap/system` on the CAMSV pipeline to leave CMA for input).

The kernel camera drivers supply the mandatory controls (including
`CAMERA_ORIENTATION` via `v4l2_fwnode_device_parse()` and DT
`orientation`/`rotation`), crop selections and built-in mode tables for the
four sensors. The subdevs are named `imx896` (main), `s5kjns` (front),
`s5kjns-uw` (ultra-wide) and `s5k3k1` (tele); patch 0060 registers the
`s5kjns`, `s5kjns-uw` and `s5k3k1` helper/property keys plus the older
`s5kjn1s`/`s5kjn1s_uw` aliases; the IMX896 helper and base properties come
from base patch 0058, and 0060 adds the oulu unit-cell/test-pattern
properties on top of it. The
installed tuning YAMLs cover the same names: `s5kjns.yaml` for the front
camera, `s5kjns-uw.yaml` for the ultra-wide, `s5k3k1.yaml` for telephoto and
`imx896.yaml` (in `/etc`) for the main camera.
