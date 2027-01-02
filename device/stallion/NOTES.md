<!-- SPDX-License-Identifier: MIT -->
# Pixel 10a (stallion) bring-up notes

Findings for the Pixel 10a port (SoC zumapro, Tensor G4), newest first. Stage 0 was read from Google's factory image, without the phone; M1 (our kernel from slot B, in RAM) ran on the phone on 2026-11-26. A fact a tool printed is marked [V] with its source; an inference is [I].

The Pixel 10a is the closest phone to one we already run: its stock base device trees are the Pixel 9a's byte for byte, and its board overlay differs from the 9a's in a handful of parts. So the port starts from [tegu](../tegu/NOTES.md), not from a new SoC, and this file records mostly the differences.

## Sources

- `F/`: Google's factory image `stallion-cp4a.261105.040.a1-factory-45cdadb1.zip` (CP4A.261105.040.A1, Android 17, November 2026), SHA-256 `45cdadb1e34b4dd4462069a36c131ebe3a05d9d4be5f567f9cd61b7c69d5dbe8`, checked against Google's page. Read on the laptop; kept outside the repository.
- `T/`: the Pixel 9a's factory image of the same build, `tegu-cp4a.261105.040.a1-factory-c2c4d4f6.zip`, SHA-256 `c2c4d4f64f0c33a1a1737af17517a4eacb9910e42c579327bcc484707fcf7bb9`, for the comparison.
- `G/`: Google's GPL FocalTech driver, `kernel/google-modules/touch/focaltech_touch` on android.googlesource.com, branch `android-gs-tegu-6.1-android16` (`ft3683u/`), and Google's GPL tegu board tree, `kernel/devices/google/tegu`, same branch. Google hasn't published a stallion kernel tree.
- `L/`: our kernel, [linux-omamobile](https://github.com/omamobile/linux-omamobile) `omamobile` at `cf22a9090`.

## How this was produced

**AI assistance.** This file, the descriptor and the kernel changes were written with AI assistance (Claude, through Claude Code), working offline before the phone arrived. Every [V] line can be re-checked with the commands below.

```
unzip image-stallion-cp4a.261105.040.a1.zip boot.img init_boot.img vendor_boot.img vendor_kernel_boot.img dtbo.img vbmeta.img vendor.img vendor_dlkm.img
unpack_bootimg --boot_img vendor_kernel_boot.img --out vkb   # header v4; vkb/dtb is four DTBs back to back
avbtool info_image --image vbmeta.img                         # chains, rollback index
avbtool info_image --image boot.img                           # footer, security patch
mkdtboimg dump dtbo.img -b entry                              # board_id/board_rev per entry
fdtoverlay -i base03.dtb -o merged.dtb entry.8                # the IPOP base with the MP overlay
dtc -I dtb -O dts merged.dtb > merged.dts
debugfs -R "rdump / out" vendor.img                           # firmware names; vendor_dlkm the same
```

The comparison with the 9a flattened both merged trees (`entry.8` on stallion's base, `entry.9` on the 9a's) to one `path: property = value` line each, with phandles replaced by the name of the node they point to, and diffed the two lists.

## 2026-11-28, night: the kernel on today's `omamobile`, and USB host mode

Laptop only. The published kernel had moved on since the 10a's branch started (the camera series merged, the MAX77779 charger's VBUS regulator for host mode, the 9a's eUSB2 repeater).

- **The rebase** [V]. `omamobile-stallion-amp` (`5edf1d050`) onto `omamobile` as `omamobile-stallion-r`: 18 commits were already there (the cameras' series, merged as they were) and dropped by git; one conflict, in `max77779_charger.c`, where upstream's OTG regulator and our temperature guard both write the charger's mode. Both kept, with one rule for the mode: charging unless charge inhibit or the guard holds it off, and nothing written while an OTG session runs, or while one a reset cut short is still being ended; each of those puts the same mode back when it ends. Charge inhibit is refused during OTG, as upstream has it. The rest applied as it was. Built with `modem-cpif` and `modem-spmi`: `7.3.0-rc6-omamobile-push1-gd40999182c02`.
- **Host mode is not the 9a's on the 10a** [V] (`F/` against `T/`, the flattened trees). The eUSB2 repeater is the same: `eusb-repeater@3E` on hsi2c 10C90000, supplied by LDO19M, with the same eight tuning values as the 9a (`hs_tune_eusb` doesn't differ), so the 9a's `ti,tusb2e11` node would fit as it is. The boost that supplies VBUS doesn't: the 9a's RT9471 at 0x5b on hsi2c 10CA0000 is absent from the 10a, and the 10a's charger node has `max77779,ext-rx-otg`, which the 9a's lacks. Upstream's `chgin-otg` regulator needs an external boost (`otg-boost-supply`) and refuses without one, so it can't give the 10a VBUS. Host mode on the 10a is a new piece of work (which part boosts, and how stock switches it), not a port; the 7 Pro has no host mode either, so it isn't on the list for parity.
- **The gauge's battery model is not the 9a's** [V] (the same comparison). `max77779_battery` loads a model after a power-on reset when the device tree gives one (`cf22a9090`, published), and the 9a has two opt-in overlays for it, generated from Google's GPL `zuma-tegu-battery-data.dtsi`. The 10a's stock tree has other tables under the same names (`atl-1k`, `lwn-4k`: `fg-model`, `fg-params`, `model-version` all differ) and two more packs (`atl-1k-4530mV`, `lwn-4k-4530mV`), and Google has published no 10a tree to take them from. So on the 10a, as on the 9a without its overlay, a pack run flat restarts the gauge on its defaults until a model is loaded: no charge or time estimates in UPower after it. Only the owner's own image has the data; an overlay made from it would stay off the repository, like Google's other files.
- **The modem stays a by-hand start, as on the 9a** [I]. The one hang with the modem up (MODEM-PLAN, 2026-11-28) came during the idle link's power cycle, which is where the 9a hangs on the published link driver (tegu MODEM-PLAN, 2026-11-16: twice in a day, with no oops and no UFS line), while the 9a's own out-of-tree link driver ran for days without one. The rebase brought nothing new for CPIF or the link. Until that path is understood on zumapro, the 10a's boot unit stays off, as the 9a's is opt-in.
- **The repeater stays out of the board for now** [I]. Gadget mode works without it (as on the 9a before it), and the USB cable is the only link: a repeater that came up wrong would cost boots on a slot B that isn't marked. It goes in with host mode, under a dead-man switch.

## 2026-11-28: the screen's shape, from stock's overlays

The owner saw the rounded glass clip the corners of a full-screen picture (BRINGUP-M2, 2026-11-27 evening). What stock knows about the shape, read from `F/`'s `vendor.img` (`/overlay/framework-res__stallion__auto_generated_rro_vendor.apk` and `SystemUIGoogle__stallion__auto_generated_rro_vendor.apk`, decoded on the laptop):

- **Corners** [V]. `res/drawable/rounded_corner_top.xml` and `rounded_corner_bottom.xml` are the same 196.2 x 196.2 px vector: a continuous curve, not a circle's quarter. On our 1080x2424 output at scale 3 the glass covers 49.5 logical px of the top edge at the corner, 18.8 at 10 lp down, 9.2 at 20, 4.0 at 30 and nothing below 60 lp. On the diagonal the curve is 60 px (20 lp) from the corner.
- **Camera hole** [V]. `config_mainBuiltInDisplayCutout` is a circle of radius 41.5 px centred at x 540, y 86; its rectangle approximation is x 484-596, y 0-152 (51 lp tall). SystemUI's protection ring around it has radius 54.5 px.
- **The bar against it** [I]. The status bar is 44 lp tall and its first and last items sit 18 lp (`Style.spacing.huge`) from the edges, so a text line from about 15 to 29 lp down is clear of the curve (13.3 lp at 15 lp down). What the owner saw clipped is still to be named; the numbers above are what a margin would use.

## 2026-11-27: Wi-Fi on 6 GHz with WPA3, and Hyprland on the panel

The M1 kernel (`gfb2060348976`) with the touch fix and the Wi-Fi modules loaded by hand, on the test root from M2.6.

- **Wi-Fi** [V]. BCM4383 firmware 20.25.929.120 from the owner's factory image (`tools/extract-vendor-firmware -d stallion`), host `phy_zuma_pcie` and `pcie_gs201`. WPA2 on 5 GHz worked with the published driver. The firmware's band list is `2 1 4`: it has a 6 GHz band (WLC_BAND_6G is 4), which brcmfmac skipped.
- **6 GHz** [V]. `omamobile-brcmfmac-6g` (local, three commits on `omamobile` `cf22a9090`): the 6 GHz band and its chanspecs, and external SAE for the wcc vendor. The firmware advertises `extsae` and refuses the key for its own SAE, so the host runs SAE: the firmware reports event 194 (`WLC_E_AUTH_START`), takes the host's auth frames through the `assoc_mgr_cmd` iovar, and passes the AP's up as `WLC_E_AUTH` events (the flow of Google's GPL bcmdhd for the BCM4383). With `iw reg set DE` and wireless-regdb, wpa_supplicant 2.12 joined a WPA3 network on 6375 MHz (SAE with hash-to-element, then the 4-way handshake): link 576/720 Mbit/s, signal -63 dBm, DHCPv4 and IPv6 working, 76 Mbit/s down, which is what the laptop gets on the same line.
- **Display** [V]. Hyprland 0.57.2 (Arch Linux ARM's) with Omamobile's Mesa 26.2.4 (the G715 backport) runs on gs-decon through seatd: DSI-1 1080x2424@60, rendering on panthor, plane 0 scanning out Hyprland's framebuffer, DECON's frame-start and frame-done interrupts at 60 per second. A foot terminal opens at start, and Hyprland lists the FT3683U as a touch device. What the panel shows is not confirmed by eye yet.

## 2026-11-26: Arch on `userdata`, and what answers

[BRINGUP-M2](BRINGUP-M2.md) M2.6, the M1 kernel. Arch Linux ARM runs from `userdata` behind the guard [V]. Started by hand: gs-decon takes the display over from ABL at 60 Hz with no DSIM, panthor runs the Mali-G715, and the torch, gauge, Bluetooth controller and NFC core answer [V]; haptics, Bluetooth and Wi-Fi wait for Google's files.

- **The FT3683U's firmware starts with its interrupt off** [V]: register 0xeb reads 0 after reset, so the chip scans (its counter at 0x91 moves) but never pulls gpn0-0 low. Writing 1 there brings the interrupts, and the reports are format 2, in sixteenths of a pixel. The driver writes it at probe.
- **ABL ignores `reboot-to bootloader` on this phone** [V] (once, from the M1 initramfs: it booted slot B again). The buttons, Volume Down + Power, reach fastboot.

## 2026-11-26: M1 on the phone, our kernel from slot B

[BRINGUP-M1](BRINGUP-M1.md) M1.2 to M1.5, after the owner's one-time return to stock ([Before the port](BRINGUP-M1.md#before-the-port-the-owners-one-time-return-to-stock)), kernel `7.3.0-rc6-omamobile-push1-gfb2060348976`. Full captures are kept outside the repository; only the facts are here.

- **Stock on both slots** [V]: the phone came with another Android build and a locked bootloader. After `fastboot flashing unlock`, `fastboot erase avb_custom_key`, `flash-all.sh` on slot A and two sideloads of the full OTA, both slots run CP4A.261105.040.A1 with bootloader `stallion-17.0-16433847`, and both read `slot-successful` yes and `slot-retry-count` 2.
- **The SoC package is IPOP** [V] (`ls /proc/device-tree/soc_compatible` on stock: `A0_IPOP`, `A1_IPOP`), as on the 9a: the descriptor's pair stands. `ro.boot.dtbo_idx` is 8 and `ro.boot.hardware.revision` MP1.0, as the factory image predicted.
- **The partition list has every name the descriptor uses, plus `trusty_persist` and `trusty_userdata`** [V], now in `NV_BACKUP_EXTRA` as on the 8a. `fastboot getvar partition-size`: `boot_b` and `vendor_boot_b` and `vendor_kernel_boot_b` 0x4000000, `init_boot_b` 0x800000, `dtbo_b` 0x1000000.
- **ABL boots our footer-carrying images from slot B** [V]: `bin/omamobile flash --from-slot-a` wrote the five `*_b` images, and the gadget ("Pixel 10a (M1)") came up on the laptop's bus. The laptop needed `172.16.42.2/24` on the link before SSH answered: `tools/phone-ssh` reached the phone at 6 minutes of uptime, past the 90 s the flash waits. 8 CPUs, 7.6 GB, `/soc_compatible` A0_IPOP and A1_IPOP, nothing writable but `UFS_RW` (6 read-write, 56 read-only, nothing mounted), no oops.
- **ABL leaves both cluster watchdogs off** [V] (`s3c2410-wdt 10060000.watchdog: watchdog inactive, reset disabled`, the same for 10070000), unlike the 9a's, which runs them.
- **ABL's panel name is `google-staea.3500a040`** [V] (`exynos_drm.panel_name` in `/proc/cmdline`, the same on stock).
- **DECON0 at handover** [V] (`devmem`, one read each, with the boot logo on the panel): DPP0 `RDMA_BASEADDR` 0xfac00000 (the DTS's splash carve-out, 1080 x 2424 x 4 bytes), `GLOBAL_CON` 0x133 (command mode, enabled, running: gs-decon's takeover check passes), `TRIG_CON` 0x3070 (hardware trigger masked, as on husky).
- **The radio backup** [V]: `tools/nv-backup -d stallion` copied the ten `NV_PARTS` and `NV_BACKUP_EXTRA` partitions, all read-only and unmounted, each verified against a second read, and `--check` reads them all SAME. The first run lost SSH for a minute partway (connect timeouts, with no USB reset on either side and NetworkManager idle) and kept nothing; the second ran through with a few chunks read again.

## 2026-11-26: stage 0 from the factory image

### Identity and firmware

- **Board `stallion`, bootloader `stallion-17.0-16433847`, baseband `g5400i-260818-261007-B-16536938`** [V] (F/ `android-info.txt`). The 9a's build of the same month needs bootloader `tegu-17.0-16433847`, the same build number, and a `g5300t` baseband (T/).
- **The modem is the Exynos 5400**, not the 9a's 5300 [V] (F/ baseband name, the `cpif` node's `mif,name = "s5400"`); Google says the same publicly.
- **The panel is the STAEA** [V]: stock's vendor modules include `panel-gs-staea.ko` and no TG4x panel module (F/ vendor ramdisk), and the board overlay's DSI connector names `google,gs-staea`. Its resolution is the 9a's, 1080x2424 (F/ the touch node's `goog,display-resolution = <0x4380978>`).
- **The touch controller is a FocalTech FT3683U** [V]: `focal_touch.ko` is built from Google's `focaltech/ft3683u/` sources (its file paths, F/), the overlay's touch node is `focaltech,ts`, and G/ sets `FTS_CHIP_TYPE` to `_FT3683U` (chip ID 0x56, 0x72). The 9a has a Synaptics S3908.
- **Wi-Fi and Bluetooth: the BCM4383, rev A3, as on the 9a** [V] (F/ `bcmdhd4383.ko`, `fw_bcmdhd.bin_4383_a3`, `bcmdhd.cal_4383_a3`). The calibration is the board's own file.
- **Unchanged from the 9a** [V] (no difference in the diff): the keys (Power gpa4-0, Volume Down gpa4-1, Volume Up gpa6-2), UFS and its VCC, the TAS2572 speaker amplifiers on hsi2c19, the ST54L NFC controller, the MAX77779 PMIC, charger, fuel gauge and USB-C port controller on hsi2c6, the CS40L26 haptics driver on hsi2c9, the cameras' I2C devices, and the GNSS lines.

### Boot images and verified boot

- **The five slotted boot images, header v4, as on the 9a** [V] (F/): `boot` (kernel only), `init_boot` (Android 17.0.0, patch level 2026-11, the generic ramdisk), `vendor_boot` (page size 0x800, no DTB, two ramdisks), `vendor_kernel_boot` (page size 0x800, the four base DTBs and a ramdisk), `dtbo`.
- **`vbmeta` chains `boot`, `init_boot`, `vbmeta_system` and `vbmeta_vendor`** and holds hash descriptors for `vendor_boot`, `vendor_kernel_boot`, `dtbo` and the bootloader images [V] (F/). So slot B's `boot` and `init_boot` carry AVB hash footers: partition sizes 0x4000000 and 0x800000 (F/ footers' image sizes), rollback index 1793836800, security patch 2026-11-05 (F/). On the 9a, images without footers sent B back to fastboot ([tegu NOTES](../tegu/NOTES.md), "Public base, oldest headers").
- **Stock's vendor command line names the UART at `0x10870000`** [V] (F/ `vendor_boot`: `earlycon=exynos4210,0x10870000 console=ttySAC0,115200 ... bootconfig`).

### How ABL picks the DTB and the dtbo entry

- **The four base DTBs are the 9a's, byte for byte** [V] (F/ against T/ `vendor_kernel_boot`): A0 FOPLP, A0 IPOP, A0 + A1 FOPLP and A0 + A1 IPOP, `/soc_compatible` children with `product_id` 0x9875. FOPLP and IPOP differ only in thermal and energy tables. So everything in our `zumapro.dtsi` and `zumapro-reserved-memory.dtsi` applies unchanged.
- **Which package this phone has** was open at stage 0; it is IPOP (M1, above).
- **Board dtbo: entry 8 of 10, `board_id 0x61306`, `board_rev 0x10000`, "ZUMA PRO STALLION MP"** [V] (F/ `dtbo.img`). The others are dev (0x61301), proto (0x61302, three revisions), EVT (0x61303, two), DVT (0x61304), PVT (0x61305) and a charging daughtercard, 0x60d01 rev 0x10005. Stock's root compatible is `"google,ZUMA PRO STALLION", "google,ZUMA PRO"`; ours follows the 9a's style, `google,zumapro-stallion`.

### The board against the Pixel 9a's

From the diff of the two merged MP trees (F/, T/) [V]:

| Part | Pixel 9a (tegu) | Pixel 10a (stallion) |
| --- | --- | --- |
| Touch (spi20, irq gpn0-0, reset gpp1-1, LDO25M vdd, LDO4M avdd) | Synaptics S3908 | FocalTech FT3683U, same bus, lines and supplies; stock 20 MHz, falling edge, 16 TX x 36 RX |
| Panel (DSIM0) | TG4C (`panel-gs-tg4c`) | STAEA (`panel-gs-staea`, source not public) |
| Haptics LRA (CS40L26 at 0x43) | f0 0x288000 (162 Hz), ReDC 0x70ccd (14.1 ohm) | f0 0x2a8000 (170 Hz), ReDC 0x48000 (9.0 ohm), and a `recovery` pin state |
| Fingerprint (gpa7-6) | Goodix | the Goodix node and a Qualcomm ultrasonic (`qcom,qbt-handler`) one, both on gpa7-6; L15S_UDFPS (3.3 V) and L22S_UDFPS (1.85 V) always on |
| AoC | board id 0x60b02, cfg TG4 | board id 0x61302, cfg STA5, rev 0x10000, GNSS type 2 |
| Modem (pcie_0) | S5300 | S5400: the same control lines plus a partial reset (gpp21-6), a PMIC on a bit-banged SPMI bus (gpa3), `use-dynamic-link-spd`, outbound window at 0x40000000 |
| Charging | RT9471 buck, P9222 wireless | HL7132 charge pump, CPS4041 wireless; MAX77779 charger options for them; batteries ATL (ID 17) and LWN (ID 20) |
| Gone | laser AF (VL53L1), UWB, GNSS LDOs | |

### Modules and firmware worth knowing

[V] (F/ vendor, vendor_dlkm and vendor ramdisks): `focal_touch.ko`, `panel-gs-staea.ko`, `cs40l26-*.ko`, `snd-soc-tas25xx.ko`, `st21nfc.ko`/`st54spi.ko`, `bcmdhd4383.ko`, `cpif.ko`, `s5910.ko`, `spmi_bit_bang.ko`, `hl7132.ko`, `goodixfp.ko` (no Qualcomm fingerprint module in the vendor modules); firmware `aoc.bin`, `cs40l26*.bin/.wmfw`, `fw_bcmdhd.bin_4383_a3`, `st54l_fw.bin`, `focaltech_ts_fw_b.bin`.

### What `device.conf` rests on

| Key | Value | Mark | Source |
| --- | --- | --- | --- |
| `CODENAME`, `NAME`, `SOC` | stallion, Pixel 10a, zumapro | [V] | F/ `android-info.txt`; base DTBs |
| `COMPATIBLE`, `DTB` | `google,zumapro-stallion`, `exynos/google/zumapro-stallion.dtb` | | the board DTS on branch `omamobile-stallion` of linux-omamobile, not yet published |
| `PACKAGE` | `omamobile-device-stallion` | | 0.1.0, not installed yet (M2); the M1 initramfs builds the freestanding helpers without it |
| `SOC_COMPATIBLE` | `a0-ipop:0x9875:0:0:1 a1-ipop:0x9875:0:1:1` | [V] | F/ base DTB 3; stock's `/proc/device-tree/soc_compatible` (M1.2) |
| `AVB_FOOTERS`, `AVB_ROLLBACK_INDEX`, `AVB_SECURITY_PATCH` | `boot:0x4000000 init_boot:0x800000`, 1793836800, 2026-11-05 | [V] | F/ `vbmeta` chains and the stock footers |
| `DTBO_SOURCE`, `DTBO_BOARD_ID`, `DTBO_BOARD_REV` | the empty overlay, 0x61306, 0x10000 | [V] | F/ `dtbo.img` entry 8; `ro.boot.dtbo_idx` 8 (M1.2) |
| `VENDOR_CMDLINE`, `VENDOR_PAGESIZE` | the 9a's line, 0x800 | [V] | T/; F/ headers |
| `OS_VERSION`, `OS_PATCH_LEVEL` | 17.0.0, 2026-11 | [V] | F/ `init_boot` header; both slots must run this build ([Before the port](BRINGUP-M1.md#before-the-port-the-owners-one-time-return-to-stock)) |
| `BOOT_IMAGES`, `UFS_RW` | the five boot images; their `_b` names and `userdata` | [V] | F/; stock's `/dev/block/by-name` and `fastboot getvar partition-size` (M1.2) |
| `INITRAMFS_ROOT_LABEL`, `INITRAMFS_ROOT_MODE` | `omamobile-root`, `ram-rescue` | | M1 only: the init never mounts `userdata` |
| `PANEL_SIZE` | 1080x2424 | [V] | F/ touch node |
| `NV_PARTS`, `NV_BACKUP_EXTRA` | the 9a's, plus `trusty_persist` and `trusty_userdata` | [V] | stock's `/dev/block/by-name` (M1.2); backed up in M1.5 |

### Still needs a phone

1. M2.7: Omarchy's image, once `[omamobile]` has a Hyprland built against Arch Linux ARM's current libraries.
2. Google's files on the phone (`tools/phone-provision`): Wi-Fi, the Bluetooth patch, haptics, the AoC.
3. Which fingerprint sensor this phone has.
