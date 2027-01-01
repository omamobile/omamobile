<!-- SPDX-License-Identifier: MIT -->
# Pixel Fold inner touch: ST FST2 on SPI0

Status (2027-01-01): **T1, T2 and T3 passed**: the inner touch loads at boot from the board file and `omamobile-device-felix` 0.1.15, with no overlay and no bring-up file. Kernel branch `omamobile-felix-display` (local), commits `b0ffcd392`..`a4ae4f87d` on `767c2f638`, without the human sign-off yet; worktree `~/omamobile-kernel/wt-felix-display`, output `~/omamobile-kernel/out-felix-display`.
- **Checks passed:** `W=1` and checkpatch `--strict` are clean on the driver; `dt_binding_check` passes, style check included; `kernel-pr-check` fails only on the missing human `Signed-off-by`.
- **Next:** the owner's sign-off, then publishing; `overlays/inner-touch.dtso` goes once the kernel change is published.

## Sources

- `G/`: Google's GPL FST2 driver, `kernel/google-modules/touch/fts_touch`, `fst2/`, branch `android-gs-felix-5.10-android15-qpr1` (Copyright STMicroelectronics). Its `fts_fw.h` embeds a firmware image: nothing of it goes into our tree.
- `GD/`: Google's felix DT, `kernel/devices/google/felix`, `dts/gs201-felix-touch.dtsi` and `dts/gs201-felix-pmic.dtsi`, same branch.
- [NOTES](NOTES.md) 2026-10-20: the stock dtbo's wiring.

## Facts

- **Wiring:** `st,fst2` on `spi_0` at 10 MHz, the Pixel 7 Pro touchscreen's bus. Clock and data are `gpp20-0`–`gpp20-2`, chip select `gpp20-3` as a GPIO, interrupt `gpa7-0` (level low), reset `gpp23-2`. `GD/`, NOTES 2026-10-20.
- **Rails:**
  - `vdd` is S2MPG13 LDO22S (`L22S_INNER_TS_DVDD`, 1.8 V) and `avdd` is LDO6S (`L6S_INNER_TS_AVDD`, 3.3 V). `GD/` deletes their `regulator-always-on`, so the touch driver owns them.
  - Our regulator driver already knows both LDOs.
  - The board file kept the sub-PMIC with no rails until now.
- **Coordinates:** `st,max-coords` 2207 × 1839, with `st,tx_rx_dir_swap`. Raw X runs down the panel's 2208-pixel height, and raw Y across its width from right to left (T2). So the DT inverts Y and swaps the axes; the kernel's touchscreen helper inverts before it swaps.
- **Chip id:** `GD/` sets `st,dchip_id` 36 50 and `G/`'s flash code expects 0x3652, so the driver checks 0x36 and logs the second byte.
- **Protocol** (`G/` `fts_io.c`, `fts_io.h`, `fts_flash.c`):
  - The controller comes out of reset in three-wire SPI. `configure_spi4()` writes hardware registers `0x20000034` = `0x02`, `0x2000003e` = `0x07` and `0x2000002d` = `0x02` (opcode `0xfa`, a 32-bit address, the value). These are volatile settings, not flash.
  - Hardware-register read: opcode `0xfb`, a 32-bit address, then a dummy byte before the reply. The chip id is at `0x20000000`.
  - Firmware registers: read with `0xb1` and write with `0xb2`, each with a 16-bit address (reads have a dummy byte). Scan mode is register `0x10` (`0` hibernate, `1` active). Register `0x1c` = `1` follows every reset in `G/`. The event FIFO is at `0x60`, 8 bytes an event.
  - Reset: `G/` holds the reset GPIO low for 20 ms, then polls the FIFO until "controller ready" (`0x03`).
  - Events are grouped by the high nibble: `1` enter, `2` motion, `3` leave, `0` controller ready, `f` error.
  - Pointer events: slot `ev[1] >> 4`, type `ev[1] & 0xf` (0 hover, 1 finger, 2 glove, 3 large), `x = (ev[3] & 0xf) << 8 | ev[2]`, `y = ev[4] << 4 | ev[3] >> 4`, pressure `ev[5]`, major `ev[6]`, minor `ev[7]`.
  - `G/` requests the interrupt level-low and reads the FIFO until it is empty.
- **Firmware update:** `G/` flashes its embedded image when the version differs. We never do: stock has already flashed the controller.
- **The AoC:** stock also hands the bus to the AoC (`goog,tbn-enabled`, `goog,offload-enabled`). We don't run the AoC on felix, so the AP keeps the bus.

## Design

- **`drivers/input/touchscreen/st-fst2.c`** (`st,fst2`, module `st-fst2`).
  - At probe it holds reset, turns on `vdd`, then `avdd` 1 ms later, releases reset after 20 ms, switches the controller to four-wire SPI, and checks the chip id.
  - With `stage=0` it stops there and returns `-ENODEV`, so devm holds reset and turns the rails off.
  - With `stage=1`, the default, it registers the input device and requests the level-low interrupt (threaded, oneshot), left off. Then the start: a reset by the GPIO, up to 1 s for "controller ready", `0x1c` = 1, scan mode active, and the interrupt on.
  - With `panel` in the DT it follows the panel (a DRM panel follower) and starts once, 1 s after the panel is enabled (at probe, the takeover counts). It never resets at a later wake: see T3. Without `panel` it starts at probe.
  - The interrupt thread reads up to 32 events a call. A "controller ready" outside probe releases every slot and turns sensing on again. System sleep sets hibernate, and resume sets active.
  - It never writes flash, a panel init or a production test.
- **DT:**
  - `gs201-felix.dts` gets `ldo6s` and `ldo22s` under the sub-PMIC, and USI0 in SPI mode.
  - SPI0 gets cheetah's pin groups and chip select, and `inner_touch: touchscreen@0` follows `inner_panel`, with `touchscreen-size-x` 2208, `touchscreen-size-y` 1840, `touchscreen-swapped-x-y` and `touchscreen-inverted-y`.
  - A describe commit leaves the node disabled, and an enable commit turns on USI0, SPI0, both PMICs and the controller. During T1 and T2, `overlays/inner-touch.dtso` did that.
- **`CONFIG_TOUCHSCREEN_ST_FST2=m`** in `kernel/configs/omamobile.config`.
- **`omamobile-device-felix`:** 0.1.14 blacklisted `st_fst2` during T1 and T2 (never committed); 0.1.15 ships no blacklist, and its test checks that none comes back.

## Risks

- **The PMICs:** enabling both brings up the main PMIC's interrupt. The sub-PMIC's mask (linux-omamobile#545, in the branch's base) is what stopped its storm on 2026-12-31. If `/proc/interrupts` climbs on that line, it's the same storm again.
- **The regulator core's cleanup:** about 30 s after late init, the regulator core turns off an unclaimed LDO6S or LDO22S that ABL left on. That's harmless: their only consumer is this controller.
- **An interrupt storm:** the cover's attention line stayed low after reset (COVER-TOUCH-PLAN), so a level interrupt could storm here too. T2 counts the interrupts first.

## Runbook

Before the boot: `tools/nv-backup -d felix --check ~/android/reference/felix-nv-2027-01-01`, a kmsg stream to `logs/`, and `fastboot getvar slot-retry-count:b` (or the tries noted after the last boot).

### T1: identify, one boot (risk low)

1. Install `omamobile-device-felix` 0.1.14 with `tools/phone-install-package` (the blacklist).
2. Build images with `DTB_OVERLAYS=inner-touch` and `bin/omamobile push` them (the human's go).

After the boot:

```sh
modprobe -c | grep st_fst2              # blacklist st_fst2
cat /sys/kernel/debug/regulator/regulator_summary | grep -E 'inner-ts|ldo6s|ldo22s'
modprobe st_fst2 stage=0; dmesg | grep -i fst2
```

**Expect:**
- the sub-PMIC and main PMIC bind, with no interrupt storm on the PMIC line;
- `avdd-inner-ts` and `vdd-inner-ts` are registered;
- `st-fst2 spi0.0: chip id 36 5x`, then "stage 0: identified only";
- no SPI error and no abort.

**Stop** on an abort, a SPI timeout, a chip id read of `00 00` or `ff ff` after 500 ms, or a PMIC interrupt storm.

**Rollback:** push or flash the previous image set (`images-good-…`).

### T2: report touches, same boot (risk medium)

Announce it first: the inner panel takes touches.

```sh
rmmod st_fst2 2>/dev/null; modprobe st_fst2
grep st-fst2 /proc/interrupts; sleep 5; grep st-fst2 /proc/interrupts
```

**Expect:**
- "controller ready" within 1 s, then an input device named "FST2 Touchscreen";
- with no finger on the panel, the interrupt count grows by at most a handful in 5 s;
- `evtest` shows slots for taps, and Hyprland takes them on DSI-1.

Then tap the four corners and record whether the axes need inverting.

**Stop** on more than about 100 interrupts a second with nothing touching: `rmmod st_fst2`. Also stop on "no controller ready".

**Rollback:** `rmmod st_fst2`, which holds reset and turns the rails off.

### T3: default on

After T2: any inversion in the DT, the node enabled in the board file, the blacklist removed from device-felix, and the overlay deleted once the kernel change is published.

- **Expect:** touch at boot, before any power press; touch after every wake, also while a finger is on the panel during quick power presses; a reload while the panel sleeps starts at the next wake.
- **Stop:** the inner panel stays dark after a wake. It comes back only with a reboot.
- **Rollback:** the previous image set with `bin/omamobile flash`.

## Results

### T1 and T2, 2027-01-01: passed

Release `7.3.0-rc6-omamobile-push1-g767c2f638f14-dirty` with the `inner-touch` overlay, booted with `bin/omamobile flash` after `systemctl reboot --reboot-argument=bootloader`. `omamobile-device-felix` 0.1.14 was installed first.

- **The boot:**
  - Both PMICs bound, and the PMIC line took 0 interrupts in 5 s, so there was no storm.
  - `avdd-inner-ts` and `vdd-inner-ts` registered. LDO6S came up from ABL at 2.7 V ("Bringing 2700000uV into 3300000-3300000uV").
  - `spi0.0` was present.
- **T1:** `modprobe st_fst2 stage=0` logged `chip id 36 52`, `G/`'s `CHIP_ID`, with no SPI error.
- **T2:**
  - `modprobe st_fst2` got "controller ready" within about 90 ms. The firmware's own register writes came first, echoed as `43 01 18 00`, `43 01 1c 01` and `43 01 10 00`.
  - "FST2 Touchscreen" registered, and Hyprland listed it as `fst2-touchscreen`.
  - With nothing touching the panel: 0 interrupts in 5 s. Drawing for 15 s took 855.
  - In a GTK multitouch test, 11 touches and 1090 moves reached the client.
- **Orientation:**
  - The owner saw touches mirrored left to right. A finger at the bottom left read raw `x=1818 y=1956` after the swap, so the axis across the width is reversed.
  - Hyprland's `input:touchdevice:transform = 4` (flipped) fixed it for the session. The kernel fix is `touchscreen-inverted-y`.
- **Also seen:**
  - Hyprland's config-error banner, "Invalid scale passed to monitor Unknown-1". The catch-all scale 3 doesn't divide the cover's 1080×2092.
  - The touch device was on Hyprland's automatic output mapping, and was pinned to DSI-1 for the session. Whether the pin is needed is checked on the next boot.

### T3, 2027-01-01: passed, after one design change

- **First boot without the overlay** (`7.3.0-rc6-omamobile-push1-ge0576c60f70a`, start at probe): `st_fst2` probed at 3.58 s, just before the panel takeover (3.62 s) and the first brightness write (3.66 s), and the controller reported nothing (2 interrupts). A reload in the same boot also reported nothing. It happened with the panel asleep, before its first wake of the boot. Later reloads worked, with the panel on or asleep, face down or under a palm.
- **A reset at every panel enable, as `G/` does** (`g76cd48a715b0`): touch came back at the first wake. But after touching while pressing power quickly, the inner panel stayed dark at every wake until a reboot, twice in two rounds. The driver had it awake the whole time, with frames flowing, no flip timeout and no DSI error. It also stayed dark with `st_fst2` unloaded, and with brightness and `bl_power` writes.
- **The same test without that reset** (`ge0576c60f70a`, driver loaded by hand): 16 wakes, all lit. With touch unloaded, about 20 quick cycles were all lit. So the reset at a wake, not the display's sleep and wake, is what leaves the panel dark.
- **The change:** one start, 1 s after the panel is enabled, and no reset at a later wake (`ga4ae4f87d254`).
  - The boot: probe at 3.78 s, start at 4.85 s, and 447 interrupts of touching before the first power press.
  - Two rounds of touching while pressing power: 20 wakes, all lit, with touch working throughout.
  - A reload while the panel slept started 0.9 s after the next wake.
- **Not found:** why a reset near the panel's DSI traffic breaks either side. The controller and the panel may share a sync signal, which nothing here describes.

