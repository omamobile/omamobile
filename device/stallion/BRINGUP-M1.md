<!-- SPDX-License-Identifier: MIT -->
# stallion M1: first light on the Pixel 10a

**Status:** M1.1 to M1.5 passed on the phone (2026-11-26, [Results](#2026-11-26-m12-to-m15-on-the-phone)): our kernel from slot B, USB networking and the display at handover; M2 goes on in [BRINGUP-M2.md](BRINGUP-M2.md). Stage 0 came from the factory image ([NOTES.md](NOTES.md)). The port starts from stock Android on both slots; this phone came with another Android build, and its owner put stock on it once before the port began ([Before the port](#before-the-port-the-owners-one-time-return-to-stock)).

- **Kernel:** branch `omamobile-stallion` on `omamobile` `cf22a9090`, worktree `~/omamobile-kernel/wt-stallion`, output `~/omamobile-kernel/out-stallion`. Three commits: the FocalTech binding and driver gain the FT3683U, `google,zumapro-stallion` joins the board binding, and `zumapro-stallion.dts` is added.
- **This repository:** `device/stallion/` (descriptor, empty board overlay, kernel fragment, these notes).

## Goal

1. Our kernel starts from slot B and is **visible**: a USB gadget on the laptop, then `ssh root@172.16.42.1` (CONTRIBUTING §5.4 stage 1).
2. In the same boot, UFS behind the storage guard, and a fresh read-only backup of the radio partitions (`tools/nv-backup`), before any later work.
3. Slot A stays stock throughout. Only `*_b` boot images are written, and only by `bin/omamobile flash`.

## What stallion inherits

The 10a's stock base DTBs are the 9a's byte for byte, and the board overlay differs in the touch controller, panel, haptics actuator, fingerprint option, modem and charging parts ([NOTES](NOTES.md), "The board against the Pixel 9a's"). So the board file starts from `zumapro-tegu.dts`, with everything the 9a runs today: UFS, USB, ACPM and both PMICs, the keys, watchdogs, gs-decon on DECON0, the GPU, Wi-Fi, Bluetooth, NFC, AoC, amplifiers, haptics, torch, the MAX77779 charger and gauge. Then the differences:

| Part | In `zumapro-stallion.dts` |
| --- | --- |
| Touch | `focaltech,ft3683u` on spi20, with the 9a's lines and supplies, 10 MHz to start |
| Panel | not described: no STAEA driver yet. gs-decon waits for a panel driver on the DSIM at its output port (`gs_dsim_get()` defers until one attaches), so DECON0 has no output port and DSIM0 stays off; gs-decon then scans out on ABL's panel setup at 60 Hz (no brightness, no panel sleep) |
| Haptics | the 10a's LRA: 170 Hz, 9 ohms |
| AoC | board id 0x61302, firmware `aoc-stallion.bin` |
| Wi-Fi | board type `google,zumapro-stallion` (the board's own calibration) |
| Fingerprint | not described until the sensor is known |
| Modem | not described; pcie_0 off (S5400, a plan of its own) |

## Before the port: the owner's one-time return to stock

Not a step of the port, and not repeated: a phone that already runs stock Android on both slots starts at M1.1. This phone came with another Android build, a locked bootloader and that build's own verified-boot key, and the port needs stock Android on slot A (the way back) and both slots on one build for `tools/install-phone` (`--bootloader-slots-match`). So on 2026-11-26, before M1.1, its owner put it back to stock once, outside the port: `fastboot flashing unlock` (confirmed on the phone, which wipes it), `fastboot erase avb_custom_key`, `--set-active=a`, then Google's own `flash-all.sh` from the factory image, which writes the bootloader, the radio and slot A and wipes `userdata`; setup with no account and no network; then two `adb sideload`s of Google's full OTA (`adb reboot sideload-auto-reboot` each time), each of which installs to the other slot and boots it. Afterwards both slots ran CP4A.261105.040.A1 with bootloader `stallion-17.0-16433847`, the bootloader unlocked. Stock registered on the mobile network on its own (an eSIM survives a fastboot wipe), so airplane mode went on before anything else. Facts in [NOTES](NOTES.md), "M1 on the phone".

## Path abbreviations

`F/` = stallion's factory image facts, `T/` = the 9a's, `G/` = Google's GPL sources, `L/` = our kernel ([NOTES](NOTES.md), Sources). `R/` = the stock capture of M1.2, private (`~/android/reference/stallion-stock-cp4a.261105.040.a1/`).

## Risks

- **A fallback to slot A.** Each boot of an unmarked slot B spends one of ABL's tries, and the init's USB safety net (no USB host in about 45 s: panic) spends them fast. On the 9a, stock booting from slot A after a fallback overwrote `userdata` ([tegu NOTES](../tegu/NOTES.md)). Here `userdata` holds nothing of ours in M1, so a fallback is the rollback, not a loss.
- **Wrong SoC package.** If the phone is FOPLP and our DTB carries only the IPOP pair, ABL finds no base DTB. M1.2 reads the package before the flash.
- **No AVB footers, or wrong ones.** On the 9a, footer-less images went back to fastboot. Ours carry stock's rollback index and patch level (M1.1 checks them).
- **An early hang.** The watchdog driver takes over ABL's cluster watchdogs; a hang without a panic lasts until the buttons (Power + Volume Up, 15-30 s; Volume Down + Power about 20 s for fastboot).
- **Display.** gs-decon is a module, so in M1 (RAM only, no root) the Google logo stays on the panel. That is expected, not a hang.

## Runbook

Every step that writes, reboots or flashes waits for the human's go. Keep a log of each command's output under `logs/` (gitignored), and check excerpts for identifiers before quoting them.

### M1.1 Build (laptop only, done 2026-11-26)

```sh
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion KERNEL_OUT=~/omamobile-kernel/out-stallion bin/omamobile kernel
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion KERNEL_OUT=~/omamobile-kernel/out-stallion bin/omamobile initramfs
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion KERNEL_OUT=~/omamobile-kernel/out-stallion bin/omamobile images
```

**Pass:** five images in `out-stallion/images`; `avbtool info_image` shows `boot` and `init_boot` footers at the partition sizes with rollback index 1793836800; the packed DTB holds the descriptor's `/soc_compatible` children (`bin/omamobile images` checks), `/chosen/bootargs` and `/ect`; the dtbo is entry 0x61306/0x10000. Results below.

### M1.2 Stock facts, read only (stock Android, adb)

**Risk:** low, read-only queries by exact name. No `getprop` dump and no `fastboot getvar all` in anything shared (both print the serial).

```sh
adb shell ls /proc/device-tree/soc_compatible        # A0_IPOP/A1_IPOP or A0_FOPLP/A1_FOPLP
adb shell getprop ro.boot.dtbo_idx                     # expect 8
adb shell getprop ro.boot.hardware.revision            # expect MP...
adb shell cat /proc/cmdline                            # may be refused; if not, keep private and quote only exynos_drm.panel_name
adb shell ls /dev/block/by-name                        # the partition names
adb shell grep MemTotal /proc/meminfo
fastboot getvar partition-size:boot_b                  # and init_boot_b, vendor_boot_b, vendor_kernel_boot_b, dtbo_b, userdata
fastboot getvar slot-successful:a                      # and :b, slot-unbootable:a/:b, slot-retry-count:b
```

Keep the full output in `R/`. Record in [NOTES](NOTES.md) only the facts.

**Pass:** the package is known. If it is FOPLP, change `SOC_COMPATIBLE` to `a0-foplp:0x9875:0:0:0 a1-foplp:0x9875:0:1:0` and the DTS's `soc_compatible` children to match (stock base DTB 2), and rebuild M1.1. `dtbo_idx` is 8; `boot_b` is 0x4000000 and `init_boot_b` 0x800000; the partition list has every `UFS_RW` and `NV_PARTS` name (add `trusty_persist` and `trusty_userdata` to `NV_BACKUP_EXTRA` if they exist, as on the 8a). **Stop if:** the package is neither, or a partition named in the descriptor is missing.

### M1.3 First boot, slot B (gate a: USB)

**Risk:** medium (unknown hangs); writes only `*_b`. Announce it: the phone reboots and shows the orange-state warning.

Phone in fastboot. Laptop: `journalctl -kf` in a second terminal to see the gadget arrive, and `172.16.42.2/24` ready for the phone's USB interface: a NetworkManager profile with a manual address that matches `enp0s20f0u*` (CONTRIBUTING.md section 2). Without it the gadget arrives and SSH never answers.

```sh
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion KERNEL_OUT=~/omamobile-kernel/out-stallion bin/omamobile flash --from-slot-a
```

It writes the five `*_b` images, sets B active and reboots. `--from-slot-a` because the phone is on stock's slot A ([Before the port](#before-the-port-the-owners-one-time-return-to-stock)).

- **Expect:** the orange-state warning, the Google logo frozen, then a USB network device on the laptop (`cdc_ncm`) within about 30 s.
- **Pass:** `ping 172.16.42.1`, `tools/phone-ssh true`, then over SSH: `uname -r`, `cat /proc/cmdline` (quote only `exynos_drm.panel_name` and our own arguments), `nproc` (8), `grep MemTotal /proc/meminfo`, `ls /sys/firmware/devicetree/base/soc_compatible`, and the guard: `for s in /sys/block/sd*/sd*; do printf '%s %s\n' "$(sed -n 's/PARTNAME=//p' $s/uevent)" "$(cat $s/ro)"; done | grep ' 0$'` must list exactly `UFS_RW`. Stay connected past 90 s (the cluster watchdogs). Save `dmesg` privately.
- **Stop if:** nothing on USB after 2 minutes. Leave the phone: ABL spends B's tries and boots stock A, or use the buttons. Don't send commands to a phone that has stopped answering.
- **Rollback:** `fastboot --set-active=a`; slot A was not written.

### M1.4 The display at handover (same boot, read only)

**Risk:** low: three registers of a block that is powered and scanning out, one per call, read once each, with the logo on the panel.

```sh
tools/phone-ssh /usr/local/bin/devmem 0x19900040   # DPP0 RDMA_BASEADDR_P0: expect 0xfac00000
tools/phone-ssh /usr/local/bin/devmem 0x19470020   # DECON0 GLOBAL_CON
tools/phone-ssh /usr/local/bin/devmem 0x19470030   # DECON0 TRIG_CON
```

`devmem` takes no width: a second argument is a value to write. **Pass:** `RDMA_BASEADDR` inside the DTS's splash carve-out (0xfac00000), and `GLOBAL_CON` with command mode, enable and run set (bits 8, 4, 1, 0): gs-decon refuses to take over otherwise (`gs-decon.c`, "DECON is not running in command mode"). **Stop if:** the logo is gone before the reads (skip them), or a read hangs.

### M1.5 A fresh read-only radio backup (same boot)

**Risk:** low: read-only, refused unless every partition is read-only and unmounted.

```sh
tools/nv-backup -d stallion ~/android/reference/stallion-nv-$(date +%F)
tools/nv-backup -d stallion --check ~/android/reference/stallion-nv-$(date +%F)
```

Copy the folder offline. It holds the IMEI: never commit or share it. **Pass:** every `NV_PARTS` and `NV_BACKUP_EXTRA` partition copied and verified against a second read. **Stop if:** any is writable or mounted.

### Next: M2 and later

- **M2, the Arch root** (as [akita's M2](../akita/BRINGUP-M2.md)): the device package is written and its tests pass ([`packages/omamobile-device-stallion`](../../packages/omamobile-device-stallion/README.md) 0.1.0, from tegu's, without the AoC start, the modem and touch wake); then a root image, `tools/install-phone` with the human's go, and the two `INITRAMFS_ROOT_*` lines dropped. Its hang-safe start loads gs-decon, whose log should read "no DSIM on the output port: 60 Hz only".
- **M3, touch:** the FT3683U at 10 MHz, then stock's 20 MHz. Load the module by hand first (`modprobe focaltech_ft3658`); `dmesg` names the chip and firmware version; `evtest` shows the report format through the positions: format 2 gives 0-17279 across, format 0 multiples of 16.
- **Display:** an STAEA panel driver needs Google's panel source (`google-modules/display/panels/`), not published for stallion yet. Until then gs-decon scans out at ABL's 60 Hz and brightness.
- **Modem:** a plan of its own for the S5400 (its PMIC on a bit-banged SPMI bus); Google's GPL zumapro tree has an S5400 board file (`zumapro-board-cp-s5400-sit.dtsi`), as used by the Pixel 9.
- **Fingerprint:** after the sensor is known.

## Results

### 2026-11-26: M1.2 to M1.5 on the phone

Kernel `7.3.0-rc6-omamobile-push1-gfb2060348976`, the M1.1 images unchanged. Facts in [NOTES](NOTES.md), "M1 on the phone".

- **M1.2 pass.** IPOP, `dtbo_idx` 8, every descriptor partition present, sizes as in M1.1: no rebuild. `trusty_persist` and `trusty_userdata` added to `NV_BACKUP_EXTRA`.
- **M1.3 pass, late.** The gadget arrived, but SSH answered only once the laptop had its address (the step above now says so); `flash` gave up waiting at 90 s, and the phone was reached at 6 minutes of uptime. The guard listed exactly `UFS_RW`. Both watchdogs inactive.
- **M1.4 pass.** 0xfac00000, 0x133, 0x3070.
- **M1.5 pass,** on the second run (the first lost SSH for about a minute and kept nothing).

### 2026-11-26: images built, not flashed (M1.1)

Kernel `7.3.0-rc6-omamobile-push1-gfb2060348976`: branch `omamobile-stallion` at `fb2060348`, four commits on `omamobile` `cf22a9090`, built with the pinned clang-r596125 and this directory's `kernel.config`. Modules: `modules-7.3.0-rc6-omamobile-push1-gfb2060348976.tar.zst`, 1,828 modules.

- **Checks** [V]: `checkpatch --strict` gives no errors, and only the two warnings `zumapro-tegu.dts` also has (the long `bootargs` line; MAINTAINERS for the new file, which the Tensor entry's `arch/arm64/boot/dts/exynos/google/` covers). `W=1` with `CHECK_DTBS=y` builds `zumapro-stallion.dtb` and `zumapro-tegu.dtb` with no warning. `dt_binding_check` passes for `focaltech,ft3658.yaml` and `arm/google.yaml`, and `focaltech_ft3658.o` builds with `W=1` with no warning.
- **Images** [V] (`out-stallion/images`; SHA-256 prefixes `boot` 924a3a8bae7f7246, `init_boot` 47af69aefea39270, `vendor_boot` 6d79c689c9d7d462, `vendor_kernel_boot` 66cd23473aa24d24, `dtbo` 7ce31558e02014d2):
  - `boot` and `init_boot` carry AVB hash footers padded to 0x4000000 and 0x800000, rollback index 1793836800, OS version 17, security patch 2026-11-05, stock's values;
  - `init_boot`'s header: 17.0.0, 2026-11; `vendor_boot`: page size 0x800 and the descriptor's command line; `vendor_kernel_boot`: our DTB and initramfs;
  - the DTB: model "Google Pixel 10a", `/chosen/bootargs`, an empty `/ect`, `/soc_compatible` `A0_IPOP` and `A1_IPOP` (`bin/omamobile images` checks them against the descriptor);
  - `dtbo.img`: one entry, id 0x61306, rev 0x10000;
  - the initramfs packs `UFS_RW` as the allowlist, `ram-rescue` as the root mode, and the USB product "Pixel 10a (M1)" (`bin/omamobile initramfs-config`).
- **The built DTB against the 9a's of the same build** [V] (both flattened and diffed): model and compatible; no fingerprint node or pins; the AoC's firmware name and board id; DECON0 without its output port, and DSIM0 off with no panel; pcie_0 and its PHY off, with no modem node; the Wi-Fi board type; the haptics' f0 and ReDC; the touch node. Nothing else.
- **A correction before any flash.** The first build linked DECON0 to DSIM0 as the 9a's file does, with no panel child. Reading `gs-dsim-cmd.c` showed `gs_dsim_get()` returns `-EPROBE_DEFER` until a panel driver attaches, so gs-decon would never have bound on this phone. gs-decon's own path for a DECON with no output port ("no DSIM on the output port: 60 Hz only") is the one the board file now takes.

## Open questions

The list in [NOTES](NOTES.md), "Still needs a phone".
