<!-- SPDX-License-Identifier: MIT -->
# Upstream path (`mesa-freepvr`)

Target upstream project: [`mesa/mesa`](https://gitlab.freedesktop.org/mesa/mesa) `main` (`src/imagination/`).

## Provenance & Base Relationship

- **Fork repository:** `https://github.com/freesilicon/mesa`
- **Pinned verified release:** tag `freepvr-v0.3.0` on `main` (`036c26c8ea9e9bd70cad451387359e367c731cdd`, promoted from `feat/pvr-volcanic-dxt-48-1536` including `#248` GLSL-generated BPTC shaders, `7f6e32b8` MMU fix, `#497` automated provenance firewall & Linux X11/Wayland CI, and `#520` `docs/freepvr/release-manifest.json`)
- **Fork comparison base (`upstream-base` = `cff2896e3297`):** PowerVR Volcanic work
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
    (which `-D imagination-srv=false` omits from `vulkan-freepvr`), and
    `freepvr-v0.3.0` (`036c26c8e`) additionally passes automated CI provenance
    checks (`bin/freepvr-provenance-firewall.py`: `0` findings across `440`
    files, pinning `pvr_volcanic_bptc_spv.h` against checked-in GLSL sources
    `pvr_volcanic_bptc_bc{7,6h}.comp` via SHA-256), Linux `X11 + Wayland`
    `-D imagination-srv=false` CI (`45/45` `meson test --suite imagination`
    pass), and live Pixel 10 (`DXT-48-1536`) Vulkan `1.4.368` compute smoke
    (`1024/1024` exact, `0` faults). Companion Linux `drm/imagination` (`1.0.0`)
    Volcanic 3D kernel support is tracked publicly in
    `omamobile/linux-omamobile#487` (head `6f88c2f4b`, adding Laguna Volcanic
    3D support and the DDK `25.3` / FW ABI `0x21` guard against
    `omamobile/linux-omamobile` `main`).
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
