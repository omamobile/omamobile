<!-- SPDX-License-Identifier: MIT -->
# Pixel 10 Pro Fold (`rango`) bring-up notes

Stage 0 read-only findings for **Google Pixel 10 Pro Fold (`rango`, SoC `laguna` / Tensor G5)** captured from an unlocked, Magisk-rooted stock Android 17 device (`CP3A.261005.005`, bootloader `deepspace-17.4-16119390`, kernel `6.6.127-android15-8`, active `slot=_b`), tracked in [#1044](https://github.com/omamobile/omamobile/issues/1044) and cross-linked with Pixel 10 Pro XL tracking issue [#18](https://github.com/omamobile/omamobile/issues/18). Nothing was written, flashed, or rebooted.

Conventions match `CONTRIBUTING.md` §5.1 / §5.3 and `device/mustang/NOTES.md`:
- **`[V]`**: Directly observed in live `/sys/firmware/fdt`, `/proc/*`, `/sys/*`, `bootctl`, `dumpsys`, or read-only partition checksums/listings (AI-assisted capture analysis; raw captures and private identifiers kept strictly offline outside git).
- **`[I]`**: Inference or unverified detail needing Stage 1 / kernel-source verification.

---

## 1. Identity, Build, and Silicon State

- **Board & SoC** `[V]`:
  - `ro.product.device = rango`, `ro.boot.hardware.platform = laguna`, `ro.soc.model = Tensor G5`.
  - Root DT `model = "RANGO MP based on LGA"`, `compatible = "google,lga-rango", "google,lga"`, `#address-cells = <2>`, `#size-cells = <2>`.
  - `board_id = 0x70606`, `board_rev = 0x10000`, `ro.boot.hardware.revision = MP1.0`, `ro.boot.dtbo_idx = 10` (`lga-rango-mp.dtbo`).
  - `/chosen/plat`: `platform = 0x7`, `product = 0x6` (`mustang` is `0x5`), `stage = 0x6`, `major = 0x1`, `minor = 0x0`, `variant = 0x0`.
- **Silicon Revision (`B0`)** `[V]`:
  - `/soc_compatible/B0`: `description = "LGA B0"`, `product_id = <0x5>`, `major = <0x1>`, `minor = <0x0>`, `pkg_mode = <0x0>`, `ro.boot.hw.soc.rev = 2`, `/ehld-coreinstr` live.

---

## 2. Shared Laguna SoC Blocks (`rango` vs `mustang`)

- **CPUs & RAM** `[V]`: Identical 8-core `cluster0` layout (`2x 0xd80` + `5x 0xd87` + `1x 0xd82`, `BogoMIPS = 76.80`, `arm64.nomte`) and eight 2 GiB `/memory@*` banks (`0x80000000` and `0x880000000`..`0xb80000000`, **16 GiB total**, live `MemTotal: 15948928 kB`, `CmaTotal: 663552 kB`).
- **`reserved-memory` & `/proc/iomem`** `[V]`: Zero structural differences vs `mustang` across `reserved-memory` nodes (including `gpu_fw@b9f00000` 33 MiB, `abl@be000000` 16 MiB `no-map`, `sec_dram@f7000000`, `bl31_dram@ffe00000`, `pkvm_guest_firmware@8af00000`, `gsa-gme@a2400000`, `gsa_reserved_log@a61b0000`).
- **GPU** `[V]`: **PowerVR D-Series DXT-48-1536**, OpenGL ES 3.2 `build 25.3@6908880` (`pvrsrvkm.ko`, `gpu0@34800000`, `rgx` `0x34f00000`).
- **Clocks, PM, MBA, GIC/GIA, Watchdogs, UART, USB** `[V]`: Identical CPM MBA (`cpm_clk`, `power_controller`, `cpm_rst`, `cpm_irq`), `arm,gic-v3` (`0x5880000`/`0x5900000`, `#interrupt-cells = <4>`) + `google,*-gia`, `watchdog_cl0@200c4000` & `cl1@200c5000`, `serial0` (`/uart@db61000`, `lsion_cli16_uart`, `0xdb62000`, direct `GIC_SPI 688`, AP debug console), `serial2` (`/uart@3a321000`, `lsioe_cli9_uart`, `0x3a322000`, live Modem UART `/dev/ttyS2` behind `lsioe` GIA), `usb3@c450000` + `usb_phy@c410000`, and `gsa-ns@e010000` (`gsa` / `gsa_ap_0_mba@e010000`).

---

## 3. Foldable-Specific Hardware (`rango` vs `mustang`)

- **Dual Displays (`DSI1` Inner + `DSI0` Cover)** `[V]`:
  - Both `dsi2host` controllers are active on `rango` under `/sswrp_dpu@ec00000` (`verisilicon,dc9x00` `0xee00000`):
    - **Inner foldable panel (`panel@0` on `dsi2host@3f8000` / `0xeff8000`)**: `panel-gs-rgea` (`google,gs-rgea`, panel model/revision ID `0x48c09009` from the bootloader DT/cmdline panel descriptor rather than a unit serial, `/chosen` `"2152x2076@60:60"`, live `2076x2152` @ `120 Hz` ARR, `ROTATION_90`).
    - **Outer cover panel (`panel@1` on `dsi2host@3d8000` / `0xefd8000`)**: `panel-gs-rgeb` (`google,gs-rgeb`, panel model/revision ID `0x46a0a00a`, `1080x2364` @ `120/60 Hz`).
  - No `simple-framebuffer` or splash node exists in stock `/chosen` or `/reserved-memory` (`SIMPLEFB_TRIG_CON` stays unset).
- **Dual SPI Touch Controllers** `[V]`:
  - Inner: `/spi@db21000/touchscreen@0` (`0xdb23000`, `st,fst2`, `fst2.ko`, `2076x2152`, `st_fts_c13.ubin`).
  - Cover: `/spi@db31000/touchscreen@0` (`0xdb33000`, `synaptics,tcm-spi`, `syna_touch.ko`, `goog,offload-device-name = "outer"`, `synaptics.img`).
- **Hall / Fold Sensor, Keys & Fingerprint** `[V]`:
  - `/hall_sensor`: `compatible = "hall,drv5032"` on CPM pinctrl (`0x5280000` pin `0x38`, `XCPM_EINT_16`; stock DT carries typo property `staus = "ok"`).
  - `/gpio_keys`: Power (`0x30`), Volume Down (`0x33`), Volume Up (`0x34`) on CPM pinctrl.
  - Fingerprint: `goodixfp` (`goodix,fingerprint`) instead of `mustang`'s ultrasonic `qcom,qbt-handler`.

---

## 4. Storage Layout & Slot A Recovery Gate (`rango` 1 TB Zoned UFS)

- **UFS LUNs (`sda`–`sde`)** `[V]`: Adds LUN 4 (`/dev/block/sde` -> `zoned_device`, `host-managed`, ~903.1 GiB) alongside `sda` (~49.9 GiB main + `userdata` ~32.4 GiB), `sdb`/`sdc` (64 MiB Slot A/B early firmware), and `sdd` (4 MiB `devinfo`, `pinfo`, `blenv`, `mfg_data`, `rdbl`). `device/rango/device.conf` keeps `UFS_RW_LUNS` unset so `sdb`/`sdc`/`sdd`/`sde` remain read-only at the block layer (`UFS_RW="boot_b init_boot_b vendor_boot_b vendor_kernel_boot_b dtbo_b userdata"`).
- **CRITICAL SLOT A WARNING** `[V]`: Captured `bootctl` reports Slot A (`_a`) `is-slot-bootable = 0` (`UNBOOTABLE`) and `abl_a` (`deepspace-17.4-16025385`) is older than `abl_b` (`deepspace-17.4-16119390`), with `_a != _b` across all early bootloader/firmware partitions. On the test device, Stage 2 bring-up ran live on active Slot B as-is without touching Slot A (subsequent stock Android OTAs updated active Slot B to `CP4A.261205.008.B3` / bootloader `deepspace-17.4-16433848` while keeping Slot B active). Per `CONTRIBUTING.md` §3.1 and `docs/RELEASES.md` §3, users doing a clean install must sideload the full OTA twice from stock Android before the first flash so both slots carry matching bootloaders; on a phone whose Slot A stays unbootable/older, never run `fastboot --set-active=a` — returning to stock means flashing matching-or-newer stock factory images to Slot B (`_b`).

### 4.1 Slot flags, devinfo 3.19 (December 2026)

The layout is the one of AOSP's boot control HAL (`device/google/gs-common`, `bootctrl/aidl/DevInfo.h`). `BootControl.cpp` there uses it for every version from 3.3 on. `omamobile-bootctl` is a port of that code; the readings here used a local build of it that accepts 3.19.

**Nothing in this repository marks slot B on this phone, and marking is on hold ([#252](https://github.com/omamobile/omamobile/issues/252)). Please don't set the bit by hand either:** a damaged `devinfo` has no tested way back. The marks below come from a script and later a local service on the phone they were read from; neither is part of this repository.

One phone, bootloader `deepspace-17.4-16433848`. Linux columns: `omamobile-bootctl dump`, decoded. Fastboot columns: `fastboot getvar`. "-" means it was not read.

**Slot B**

| State | Linux: tries / successful / unbootable / active | Fastboot: retry-count / successful / unbootable / current-slot |
|---|---|---|
| Activated with `fastboot set_active b`, RAM boot, never marked (7 Dec) `[V]` | 3 / no / no / yes | 3 / - / - / b |
| Marked in that boot by the first script (8 Dec) `[V]` | 3 / yes / no / yes | - |
| Marked, after a normal reboot (8 Dec) `[V]` | 3 / yes / no / yes | - |
| Marked, bootloader entered from Linux (9 Dec) `[V]` | 3 / yes / no / yes | 3 / yes / no / b |
| Marked with two tries left, bootloader entered from that boot (10 Dec) `[V]` | 2 / yes / no / yes | 2 / yes / no / b |
| Directly after `fastboot set_active b` in that same bootloader session (10 Dec) `[V]` | - | 3 / no / no / b |
| Next: RAM boot marked by the first script, then a normal reboot (10 Dec) `[V]` | 3 / yes / no / yes | - |
| Marked, in the bootloader before a flash (22 Dec twice, 23 Dec) `[V]` | - | 2 / yes / no / b |
| Directly after `fastboot flash boot_b` in that same session, no `set_active` (the same three times) `[V]` | - | 3 / no / no / b |
| Then `fastboot flash vendor_kernel_boot_b`, same session (23 Dec) `[V]` | - | 3 / no / no / b |
| First boot after `fastboot flash boot_b`, before the local service wrote (22 Dec) `[V]` | 2 / no / no / yes | - |
| Same boot, after it wrote (22 Dec) `[V]` | 2 / yes / no / yes | - |
| A later boot, with no write in between (22 Dec) `[V]` | 2 / yes / no / yes | - |

**Slot A**, inactive in every row: Linux read 2 tries, successful, bootable in every reading from 8 to 24 December; `fastboot getvar` on 10, 22 and 23 December read `slot-retry-count:a` 2, `slot-successful:a` yes, `slot-unbootable:a` no `[V]`. The `UNBOOTABLE` reading above is from the older Stage 0 capture (#1462), not from these readings; whether it was the same phone is not recorded here.

- **How slot B was first marked under Linux** `[V]`: by an earlier script, not by hand. Stock Android ran on slot B before that and will have marked it itself `[I]`; `set_active b` cleared the mark on 7 December. On 8 December 2026 the script ran once, supervised, in a boot started from fastboot after `set_active b`. The dry run planned one byte, slot B's flags at `0x35`, `0x0c` to `0x0e` (the successful bit). A backup of the partition was saved first, the write was read back, and both read-only flags were restored. After the next normal reboot all slot bytes were the same; 44 other bytes, all outside the slot bytes, had changed.
- **Later marks** `[V]`: a local service sets the bit in the first boot after a flash. For the one after the flash of 22 December, the flags before the write are read from the backup it saved, those after it from the partition in the same boot. The two differ in exactly one bit of the 8192 bytes, slot B's successful bit.
- **The mark keeps the tries** `[V]`: unmarked, two boots from flash took the count from 3 to 1. Marked, it stayed at 3 across normal reboots, and later at 2.
- **A flash of `boot_b` clears the mark and refills the tries** `[V]`: `fastboot getvar` read 2 and yes before it, 3 and no right after it, each of the three times it was read, with no `set_active`. The first boot then read 2, still unmarked, so that boot had used one. `set_active b` does the same `[V]`. After a flash of `vendor_kernel_boot_b` alone the next boot also read unmarked, twice (10 December) `[V]`; nothing was read between that flash and the boot. RAM boots from fastboot without a flash leave the mark: the next normal boot still read marked, for example three times on 22 and 23 December `[V]`.
- **Bit 3 (`fastboot-ok`)**: set at the first marking, clear in later readings after `set_active b`. Since then it was set and cleared again more than once, last from clear to set between a normal boot and the RAM boot after it (22 December). It is set in the four backups saved after that (22 and 23 December) and in the reading of 24 December. What changes it is not known.

**Way back when slot A doesn't boot.** It never uses slot A:

1. Power off, hold Volume Down and then also Power until Fastboot Mode appears, as `device.conf` documents it. Fastboot was entered by hand on 19 December `[V]`; the record doesn't name the keys. Volume Down alone during a reboot did not work `[V]`.
2. `fastboot set_active b`: back to 3 tries `[V, from 1 and from 2]`.
3. Flash the last working boot images to the `_b` partitions and boot `[V]`.

Never activate slot A. Not measured: what the bootloader does when an unmarked slot B has no tries left, what it does when a marked slot B keeps failing, a return to stock on slot B, and repairing a damaged `devinfo`. For a damaged `devinfo` there is **no tested way back**.
