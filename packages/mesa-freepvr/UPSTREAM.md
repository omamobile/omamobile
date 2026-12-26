<!-- SPDX-License-Identifier: MIT -->
# Upstream path (`mesa-freepvr`)

Target upstream project: [`mesa/mesa`](https://gitlab.freedesktop.org/mesa/mesa) `main` (`src/imagination/`).

## Provenance & Base Relationship

- **Fork repository:** `https://github.com/freesilicon/mesa`
- **Pinned snapshot commit:** `3a58c1afc9a1974b3634efdef5a8ff1f571d0f02` (`feat/pvr-volcanic-dxt-48-1536`, including `#80`, `#81`, `#82`)
- **Fork comparison base (`cff2896e3297`):** PowerVR Volcanic work
  built atop upstream Mesa `cff2896e3297`, adding Volcanic `csbgen`, PCO
  compiler (`src/imagination/pco/`), Volcanic `BVNC` hardware device tables
  (`dxt-48-1536.h` for Tensor G5 / Laguna `71.2.2448.1212`), optional Volcanic
  heap negotiation, and userspace firmware-header version detection in
  `src/imagination/vulkan/winsys/powervr/pvr_drm.c` (no custom DRM uAPI
  extension required; runs against unmodified `1.0.0` `drm/imagination`).
  Zero proprietary blobs or non-upstream Gallium (`zink`) patches are carried.
- **Provenance & re-derivation (`0` `[V-BIN]` / `0` `[V-ROUNDTRIP]` entries left):**
  Following `freesilicon/freepvr` PR `#30` (`83a4ec8b08bd0b99d6c98021a6d26137ddaff80f`,
  verbatim `Apache-2.0` `LICENSE`) and `freesilicon/mesa` PR `#57` (`bf64e9dd4041a1690873e6e3b2c20436651caafe`),
  all shipped Volcanic compiler tables, format tables, ISA bit/bank maps,
  errata guards, and CSB XML definitions in `freesilicon/mesa` are
  re-derived and tagged per-entry strictly from clean-room black-box public
  Vulkan observations, upstream Mesa Rogue, and upstream dual-licensed
  Linux DRM — with unused unprobed `.rodata` entries pruned (`BIT_LUT32`,
  unused `RSTORE`/`RLOAD` classify cases, unused `vmap_pck_conv_fmt` cases,
  and unused non-upstream CSB XML entries removed) and zero `[V-BIN]` or
  `[V-ROUNDTRIP]` tags anywhere in `src/imagination/`:
  - `[V-PROBE:*]` (black-box compiler observation): `195` Vulkan shader probes
    (`184` standalone GLSL files under `probes/provenance/`) compiled via public
    Khronos `VK_KHR_pipeline_binary` / `vkGetPipelineCacheData` (`470` captured
    payloads across `14` ISA families and `9` canonical banks), tagging
    every entry of `pco_volcanic_sc_table[128]`, `fop_tst_swap[8]`,
    `vmap_pck_conv_fmt[44]` (`14` `[V-PROBE]` + `[V-HW]`, `30` `[V-HW]`-only),
    ISA bit/bank maps, and the `af32`/`smp`/`bit_lut16` guards cleanly in
    `proof/volcanic-provenance/provenance_manifest.json`.
  - `[V-HW:*]` (live Vulkan `vkQueueSubmit` functional proof): live GPU
    compute/storage-image/3D execution checks (`vk_provenance_verify`,
    confirming `128/128` SC, `8/8` `fop_tst`, `6/6` `af32` trig, `7/7`
    `bit_lut16`, `25/25` `hw_pck_conv_fmt` checks [`16` compute PCK/UNPCK
    shaders + `9` live storage-image `imageStore` conversion shaders], `5/5`
    `smp_int_lod` on FreePVR Mesa, and `hw_pvr_formats`: `28/43` live pass on
    FreePVR Mesa, `30/43` on stock, `0` fail). Those `25` checks do not map
    1:1 to every individual `conv_fmt` ID: `vmap_pck_conv_fmt` holds `44`
    total entries (`14` tagged `[V-PROBE]` + `[V-HW:hw_pck_conv_fmt]` and
    `30` tagged `[V-HW:hw_pck_conv_fmt]` only). The `[V-HW]` runs executed
    through the `pvrsrvkm` path on stock Android on retail Pixel 10 silicon
    (which `-D imagination-srv=false` omits from `vulkan-freepvr`).
    `vkCreateDevice` and live Vulkan compute dispatch have also been verified
    on Linux `drm/imagination` (`1.0.0`) on Pixel 10 (`mustang`) running
    `7.3.0-rc6-omamobile-g41b84d22276b` (built from
    `omamobile/linux-omamobile` `4155155aa` stacked with `#417` → `#419` →
    `#418` → `#421` → `#420` (`b63d5fbaa`) → `#423` (`bc76798d7..fce82f93f`)
    → `#416` (`34845c335..11d24678f`) → `#422` (`0d3a1a95f..26999085f`),
    plus local Slot B enablement commit `41b84d222` enabling the Laguna
    Slot B peripherals, `brcmfmac` `runtime_resume` guard, and
    `android,trusty-smc-v1` in the `vendor_kernel_boot_b` DTB).
  - `[UPSTREAM-ROGUE]` / `[UPSTREAM-DRM]`: upstream Mesa Rogue `src/imagination/`
    (`cff2896e3297`) and dual-licensed `MIT OR GPL-2.0` Linux
    `drivers/gpu/drm/imagination/`.
  - `winsys/pvrsrvkm/` / `[V-GPL]`: non-copyrightable hardware register
    offsets/ABI structs only; zero GPL-only code or comments in MIT Mesa
    files, and `PKGBUILD` passes `-D imagination-srv=false` so
    `winsys/pvrsrvkm/` is not built into `vulkan-freepvr`.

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
