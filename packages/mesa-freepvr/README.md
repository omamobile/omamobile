<!-- SPDX-License-Identifier: MIT -->
# mesa-freepvr (`vulkan-freepvr`)

Additive, opt-in build of the PowerVR Volcanic (`pvr` + `pco` + Volcanic
csbgen) Vulkan ICD from [`freesilicon/mesa`](https://github.com/freesilicon/mesa),
packaged without modifying or conflicting with Arch Linux ARM's or Omamobile's
existing `mesa`, `vulkan-panfrost`, or `vulkan-mesa-implicit-layers` packages.

## Design

- **Package base / output:** `pkgbase=mesa-freepvr`, `pkgname=(vulkan-freepvr)`
  for `aarch64`, providing `vulkan-driver`.
- **Opt-in rollout:** Listed in `NAMED_ONLY` in `tools/build-packages`, so
  nightly and un-targeted builds skip it and default root images (`rootfs/packages.omamobile`,
  Mali Pixel 6/7/9a devices) are untouched.
- **Minimal payload allowlist:** Staging installs only:
  - `/usr/lib/libvulkan_powervr_mesa.so`
  - `/usr/share/vulkan/icd.d/powervr_mesa_icd.json` (`-D vulkan-manifest-per-architecture=false`)
  - `/usr/share/licenses/vulkan-freepvr/license.rst`
- **No Gallium / GL duplication:** Built Vulkan-only (`-D gallium-drivers=`,
  OpenGL/GLES1/GLES2/EGL/GLX/GBM disabled). Desktop OpenGL/GLES via Zink uses
  the already-installed `mesa` package (`zink_dri.so` +
  `vulkan-mesa-implicit-layers`).
- **Build-time LLVM / CLC closure:** Enabling `-D vulkan-drivers=imagination`
  selects `mesa_clc` for precompiled shader generation, which requires LLVM,
  Clang, `spirv-llvm-translator`, and `spirv-tools` as `makedepends` while
  keeping LLVM out of `libvulkan_powervr_mesa.so`'s runtime `DT_NEEDED`
  dependencies (verified empirically against the clean `aarch64` build).

## Pinned Source & Archive Verification

- **Repository:** `https://github.com/freesilicon/mesa`
- **Verified release tag / branch:** `freepvr-v0.3.0` on `main` (upstream Mesa base tag `upstream-base` = `cff2896e3297`)
- **Pinned commit:** `036c26c8ea9e9bd70cad451387359e367c731cdd`
- **Archive URL:** `https://github.com/freesilicon/mesa/archive/036c26c8ea9e9bd70cad451387359e367c731cdd.tar.gz`
- **Verified size:** `48947396` bytes (captured `2026-12-28`)
- **SHA-256:** `b6f34ca39b8d43b43db7d007d622f6260e8a272d470f603d457cadd07b592356`
- **BLAKE2 (`b2sums`):** `91a005e7019cc736afecd43a411f45c648305dae998c90414698dd51c0783fab8e738ff1786cf0a60d6618fcd4d450f8955c9bf20c5ea5770d97b74280192172`

If GitHub regenerates tarball metadata across time, re-verify by cloning
tag `freepvr-v0.3.0` (`036c26c8ea9e9bd70cad451387359e367c731cdd`) from `freesilicon/mesa`
and confirming `git rev-parse '036c26c8ea9e9bd70cad451387359e367c731cdd^{tree}'`
and all source diff contents before updating sums.

## Hardware Scope & Coexistence

- **Kernel UAPI compatibility:** `pvr_drm.c` inspects the standard 4 KiB
  firmware trailer from `/lib/firmware/powervr/` when present and defaults
  Volcanic devices to firmware capability `1.1`, so `vulkan-freepvr` works on
  unmodified Linux `drm/imagination` `1.0.0` UAPI without requiring a custom
  `DRM_PVR_DEV_QUERY_FW_INFO_GET` ioctl.
- **Pixel 10 (`mustang`, `rango`):** `DXT-48-1536` (`BVNC 71.2.2448.1212`)
  table entries live in Mesa; requires the kernel `drm/imagination` Volcanic
  DRM + platform stack (submitted separately in `omamobile/linux-omamobile`,
  tracking `omamobile/linux-omamobile#487`) and locally extracted
  `rgx.fw.signed` from the user's own factory image.
- **Unenabled targets:** While `freesilicon/mesa` also carries `CXTP-48-1536`
  table entries, Pixel 11 kernel support is not part of this series; this
  package targets Pixel 10 (`mustang`, `rango`) only. Installing `vulkan-freepvr`
  does not enable Zink or hardware Qt Quick rendering automatically — pair it
  with process-scoped diagnostics first:
  ```sh
  VK_DRIVER_FILES=/usr/share/vulkan/icd.d/powervr_mesa_icd.json vulkaninfo --summary
  VK_DRIVER_FILES=/usr/share/vulkan/icd.d/powervr_mesa_icd.json MESA_LOADER_DRIVER_OVERRIDE=zink glxinfo -B
  ```
- **Rollback:** Remove `vulkan-freepvr` with `pacman -R vulkan-freepvr`; stock
  `mesa`, `vulkan-panfrost`, and `vulkan-mesa-implicit-layers` remain intact.

## License

- `PKGBUILD`: `0BSD` (derived from Arch Linux's `mesa` packaging structure).
- Documentation (`README.md`, `UPSTREAM.md`) and test suite (`test/all`): `MIT`.
- Built ICD (`vulkan-freepvr`): Mesa upstream licenses (`MIT AND BSD-3-Clause AND SGI-B-2.0`),
  installing `docs/license.rst`.
