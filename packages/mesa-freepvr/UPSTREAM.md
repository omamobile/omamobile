<!-- SPDX-License-Identifier: MIT -->
# Upstream path (`mesa-freepvr`)

Target upstream project: [`mesa/mesa`](https://gitlab.freedesktop.org/mesa/mesa) `main` (`src/imagination/`).

## Provenance & Base Relationship

- **Fork repository:** `https://github.com/freesilicon/mesa`
- **Pinned snapshot commit:** `5465d18b8a1aefa828963bb98934a9d3122c1b44` (`feat/pvr-volcanic-dxt-48-1536` + PR `#36`)
- **Fork comparison base (`cff2896e3297`):** Clean-room PowerVR Volcanic work
  built atop upstream Mesa `cff2896e3297`, adding Volcanic `csbgen`, PCO
  compiler (`src/imagination/pco/`), Volcanic `BVNC` hardware device tables
  (`dxt-48-1536.h` for Tensor G5 / Laguna `71.2.2448.1212`), optional Volcanic
  heap negotiation, and userspace firmware-header version detection in
  `src/imagination/vulkan/winsys/powervr/pvr_drm.c` (no custom DRM uAPI
  extension required; runs against unmodified `1.0.0` `drm/imagination`).
  Zero proprietary blobs or non-upstream Gallium (`zink`) patches are carried.
- **How Volcanic support was learned (clean-room provenance):** All Volcanic
  hardware details in `freesilicon/mesa` (`DXT-48-1536` `BVNC` feature tables,
  the `FreeUSC` 17-family variable-length USC shader instruction encoding, and
  the `FreeCS` QWORD GCE/VDM/PPP/TDM/CDM command-stream descriptors) were
  determined strictly through clean-room black-box hardware probing: compiling
  single-instruction paired-twin SPIR-V test shaders and capturing pipeline
  outputs via `VK_KHR_pipeline_binary` and `vkGetPipelineCacheData` on stock
  silicon, combined with Imagination's publicly released Rogue documentation
  and upstream Mesa's `src/imagination/` Rogue codebase (`cff2896e3297`). No
  proprietary DDK binaries or disassembled vendor binaries were consulted or
  copied ([`freesilicon/freepvr`](https://github.com/freesilicon/freepvr)
  publishes `CLEANROOM.md`, the standalone clean-room hardware specs, and the
  reproducible black-box `VK_KHR_pipeline_binary` / `vkGetPipelineCacheData`
  Volcanic verification suite merged at commit
  [`df1155ea`](https://github.com/freesilicon/freepvr/pull/26), alongside
  offline `freepvr-twin` validators and `scripts/clean-room-audit.sh`).
- **License & Clean-Room Status:** Authored cleanly under Mesa's MIT license; no
  closed-source PowerVR DDK binaries or non-public sources are included.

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
