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

## Live device tree (stock, root)

| Fact | Value | Source |
|---|---|---|
| Model | `ZUMA PRO CAIMAN MP board based on ZUMA PRO` | live DT |
| Panel | `google,gs-cm4` (`panel-gs-cm4.ko`), DSI `19440000.drmdsim` | live DT, dmesg |
| Panel modes | 1280x2856 and 960x2142 at 120 Hz; DECON starts at 1280x2856, Android then switches to 960x2142 | dmesg |
| Touch | Synaptics S3908 (`synaptics,tcm-spi`) on `spi20` CS0, 10 MHz, mode 0 | live DT |
| Touch IRQ / reset | gpn0 pin 0 level-low / gpp1 pin 1 active-low | live DT |
| Touch supplies | avdd S2MPG14 LDO4M, vdd LDO25M | live DT |
| `abl@f8800000` | size `0x1000000` (tegu carries `0x2000000`) | live DT |
| Splash | no `splash`/`framebuffer` node; `0xfac00000` is plain System RAM under Android | live DT, `/proc/iomem` |

Touch wiring matches tegu's `touchscreen@0` (same bus, pins and rails), and
mainline's `syna,s3908` driver covers it. No mainline driver for the cm4
panel, so first light is ABL's simple-framebuffer.

`pkvm_guest_firmware`, `sec_pt` and `sec_dram` are in the live DT but not in
`zumapro-reserved-memory.dtsi`: ABL adds them at boot.

## First boot (M1, slot B), 2026-12-17

Our kernel (7.3.0-rc6, `zumapro-caiman.dts`) boots from slot B: USB NCM
gadget and SSH from the initramfs, UFS at HS-G4 behind the storage guard,
`gpio-keys` registered. The panel keeps ABL's Google logo.

Three display registers, read once each from the SSH shell with the logo up:

| Register | Value |
| --- | --- |
| DPP0 `RDMA_BASEADDR_P0` (0x19900040) | `0xfac00000` |
| DECON0 `GLOBAL_CON` (0x19470020) | `0x00000133` |
| DECON0 `TRIG_CON` (0x19470030) | `0x00003070` |

Husky's and akita's values. ABL's splash is at 0xfac00000, and the trigger
is masked (`HW_TRIG_MASK_DECON` set, `HW_TRIG_EN` clear), so the cm4 panel
runs in command mode: a console needs `SIMPLEFB_TRIG_CON="0x19470030 0x3061"`
and a `simple-framebuffer` node, as on akita. No `/dev/fb0` yet: the board
DTS has no such node, and `exynos-drm` is a module the initramfs doesn't load.

## Second boot (M1, slot B): console and touch

With a `simple-framebuffer` node (1280x2856, stride 5120, `a8r8g8b8`) over
`framebuffer@fac00000` and `SIMPLEFB_TRIG_CON="0x19470030 0x3061"`, the init
draws on the panel: `/dev/fb0` is `simpledrmdrmfb`, virtual size 1280,2856.
The full-screen console confirms the splash size `0xdf2000`.

Touch: `synaptics-tcm spi0.0: S3908GA1B0-15.0, TouchComm v1`, 12800x28560,
10 objects; input device "Synaptics TouchComm Touchscreen".

`arch: cannot mount /dev/sda34` is expected: userdata still holds stock's
f2fs, no Omamobile root is installed yet.

Observed on the host and the phone:

- `reboot-to bootloader` over SSH hung the phone (SSH gone, gadget still
  enumerated, no fastboot); after a long black screen ABL fell back to stock
  on slot A. Reflash from there with `omamobile flash --from-slot-a`.
- The gadget's link-local IPv6 address changed between boots. IPv4 to
  172.16.42.1 from macOS still gets no ARP reply; SSH works over link-local.
