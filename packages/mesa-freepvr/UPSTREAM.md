<!-- SPDX-License-Identifier: MIT -->
# Upstream path (`mesa-freepvr`)

Target upstream project: [`mesa/mesa`](https://gitlab.freedesktop.org/mesa/mesa) `main` (`src/imagination/`).

## Provenance & Base Relationship

- **Fork repository:** `https://github.com/freesilicon/mesa`
- **Pinned snapshot commit:** `5465d18b8a1aefa828963bb98934a9d3122c1b44` (`feat/pvr-volcanic-dxt-48-1536` + PR `#36`)
- **Fork comparison base (`cff2896e3297`):** PowerVR Volcanic work
  built atop upstream Mesa `cff2896e3297`, adding Volcanic `csbgen`, PCO
  compiler (`src/imagination/pco/`), Volcanic `BVNC` hardware device tables
  (`dxt-48-1536.h` for Tensor G5 / Laguna `71.2.2448.1212`), optional Volcanic
  heap negotiation, and userspace firmware-header version detection in
  `src/imagination/vulkan/winsys/powervr/pvr_drm.c` (no custom DRM uAPI
  extension required; runs against unmodified `1.0.0` `drm/imagination`).
  Zero proprietary blobs or non-upstream Gallium (`zink`) patches are carried.
- **How Volcanic support was learned (provenance):** Volcanic hardware interfaces were documented as protocol specifications in [freesilicon/freepvr](https://github.com/freesilicon/freepvr) (`spec/`, Apache-2.0) and implemented from scratch in MIT C/XML on top of upstream Mesa's `src/imagination/` (`cff2896e3297`) and dual-licensed MIT/GPL-2.0 Linux `drivers/gpu/drm/imagination/`. This is single-party interoperability reverse engineering, not a two-team clean room (an earlier revision of this file at `29a041a8` incorrectly stated that no vendor binaries were consulted):
  - `[V-BIN]`: static analysis of stock Pixel 10 retail/factory DDK `25.3@6908880` userspace libraries (`vulkan.powervr.so` including `.rodata` tables, `libusc.so`, `libGLESv2`, `libsrv_um.so`) documenting ISA bitfields, register-bank intervals, SC/`conv_fmt` constants, `BRN73233`/`BRN74247` guards, and `DCE`/`PPP`/`PBE`/`TEXSTATE`/`CDM` packet layouts.
  - `[V-ROUNDTRIP]`: `freepvr-twin` decoding/re-encoding checks over the stock Pixel 10 Transfer-Queue shader bundle `rgx.sh.71.2.2448.1212` (`1,378` shaders), `549` embedded `25.3@6908880` shaders, and captured `VK_KHR_pipeline_binary` / `vkGetPipelineCacheData` blobs.
  - `[V-PROBE]` / `[V-HW]`: public Vulkan API probes (`probes/`) added afterward as confirmation, re-observing `16/17` USC families, `12/16` register banks, `25/128` SC constants, and `18/18` live GPU execution suites on stock silicon (not raw CSB bitfields).
  - `[V-GPL]`: register offsets, reset sequence, and firmware-interface facts from Google's public `pvrsrvkm` kernel source and upstream dual MIT/GPL-2.0 Linux `drm/imagination`. Zero vendor files, disassembled routines, or GPL-only code/comments are included in `freesilicon/mesa`, and `PKGBUILD` passes `-D imagination-srv=false` (excluding `winsys/pvrsrvkm/` from the build).

## Planned Upstream Submission Breakdown

Rather than submitting the entire branch monotonically, split upstream MRs to
`mesa/mesa` into reviewable series aligned with Linux DRM UAPI acceptance:

1. **DRM UAPI & winsys heap/FW query sync:** `include/drm-uapi/pvr_drm.h` and
   optional heap fallback handling in `src/imagination/vulkan/winsys/powervr/pvr_drm.c`
   (already accepts both 6-heap kernels and extended Volcanic heap layouts).
2. **Volcanic csbgen & BVNC device descriptions:** DXT-48-1536 and CXTP-48-1536
   device info headers and feature flags in `src/imagination/common/`.
3. **PCO compiler & Volcanic Vulkan runtime (`src/imagination/{pco,vulkan}`):**
   gated on per-BVNC conformance / dEQP / hardware presentation verification.

## Package Retirement Plan

Once an official upstream Mesa release includes PowerVR Volcanic (`DXT-48-1536`
and `CXTP-48-1536`) support enabled in Arch Linux ARM's `mesa` / `vulkan-powervr`,
add `-D vulkan-drivers=panfrost,imagination` (or the upstream split package)
to `packages/mesa/PKGBUILD` and remove `packages/mesa-freepvr`.
