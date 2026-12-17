# caiman (Google Pixel 9 Pro): stock facts

Read from a retail unit (hardware revision MP1.0) and from the matching
factory image. No identifiers here; raw captures stay outside git.

## Stock build

| Fact | Value | Source |
|---|---|---|
| Build | `CP4A.261205.008.B2`, Android 17, SPL 2026-12-05 | `ro.build.id`, factory zip |
| Bootloader | `ripcurrentpro-17.0-16433847` | `ro.bootloader`, factory zip |
| Radio | `g5400c-260818-261007-b-16536938` | factory zip |
| init_boot header | v4, `os_version 17.0.0`, `os_patch_level 2026-12` | `unpack_bootimg` |
| AVB | `SHA256_RSA4096` | `avbtool info_image init_boot.img` |

## SoC and board

| Fact | Value | Source |
|---|---|---|
| Platform | `zumapro` (`ro.boot.hardware.platform`), `product_id 0x9875` | getprop, base DTB `/soc_compatible` |
| CPUs | 4 × 0xd80, 3 × 0xd81, 1 × 0xd82 | `/proc/cpuinfo` |
| RAM | 16 GB (`MemTotal` 15957120 kB) | `/proc/meminfo` |
| Boot device | `13200000.ufs` | `ro.boot.bootdevice` |
| `ro.boot.dtbo_idx` | 49 | getprop |
| dtbo entry 49 | `board_id 0x60906`, `board_rev 0x10000` | `mkdtboimg dump dtbo.img` |
| dtbo entries | 60; caiman's family is `0x609xx` (tegu uses `0x60b06`) | same |
| vendor_kernel_boot DTBs | 8 concatenated: 0–3 `google,zuma`, 4–7 `google,zumapro` | `unpack_bootimg` |

So `DTBO_BOARD_ID=0x60906`, `DTBO_BOARD_REV=0x10000`.

## Partitions

A/B, dynamic partitions. Boot set per slot: `boot init_boot vendor_boot
vendor_kernel_boot dtbo`, plus `vbmeta vbmeta_system vbmeta_vendor`. Same
names as tegu, so tegu's `BOOT_IMAGES` and `UFS_RW` apply unchanged.

## Still open

- Framebuffer carve-out address and size: not in the factory DTBs under a
  `framebuffer`/`splash` name; needs the live DT and `/proc/iomem` (root).
- `reserved-memory` diff against tegu: from the live DT.
- Touch IC, bus and GPIOs: live DT and Google's `zumapro-caimito-common.dtsi`.
