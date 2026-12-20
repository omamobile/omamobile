<!-- SPDX-License-Identifier: MIT -->
# akita: haptics (CS40L26A)

**Status:** H0 done (laptop). Nothing has run on a phone yet.
- **Kernel branch:** `akita-haptics` on `omamobile` (`03014b76e`).
- **Test kernel:** that commit on top of the 8a's display test (linux-omamobile#330), in the shared worktree `~/omamobile-kernel/wt-lynx-battery` with output `out-lynx-battery`.
- **Repository branch:** `akita-haptics`, which holds the firmware extraction, the bring-up overlay and this plan.

## Goal

The Pixel 8a's vibration motor through the mainline `cs40l26-vibra` driver, as on the Pixel 8 Pro (husky, linux-omamobile#200), then at boot with feedbackd.

## Facts

R/ is stock's live tree and trace on an 8a (CP4A.261105.040.A1, Magisk root, private capture). H/ is `zuma-husky.dts` on `omamobile`.

| What | 8a | Source |
| --- | --- | --- |
| Chip, bus, address | CS40L26A, `hsi2c_0` (`0x10c80000`, PERIC1 USI0), 0x43 | R/ `cs40l26a@43` under `hsi2c@10C80000`; R/ I2C trace (`i2c-0 a=043` during a vibration) |
| INTb | gpa6-3, EINT | R/ `hapt-amp1-irq` (`gpa6-3`, function 0xf, no pull) |
| RESET, trigger | gph2-3, gph2-0, outputs, no pull, keep their state in power-down | R/ `hapt-amp1-rst`, `hapt-amp-trig` |
| Boost | 10 V, 2.5 A peak, explosion mode off, DCM off | R/ `bst-ctl-microvolt` 0x989680, `bst-ipk-microamp` 0x2625a0 |
| Actuator | f0 170 Hz, ReDC 13 ohms | R/ `f0-default` 0x2a8000 (Q10.14), `redc-default` 0x68000 (the driver writes `redc_uohm << 15 / 10^6`) |
| Brownout (VPBR) | 3.008 V | R/ `vpbr-thld-uv` 0x2de600 |
| Firmware | `cs40l26.wmfw`, `cs40l26.bin`, `-svc.bin`, `-dvl.bin`, `-calib.wmfw`, `-calib.bin` in the vendor image | the factory image's vendor partition |

**The pins and the bus are husky's** (H/: the same pin groups in `zuma-pinctrl.dtsi`). Only the boost voltage (husky's is 11 V) and f0 (husky's is 145 Hz) differ.

## Design

1. **Board file:** `zuma-akita.dts` gets the haptics node on `hsi2c_0` with the 8a's values, and the bus stays off, as the battery EEPROM's `hsi2c_9` does.
2. **Bring-up overlay:** `overlays/haptics-test.dtso` switches on `pinctrl_hsi1`, which holds the reset and trigger pins, plus `usi0` and `hsi2c_0`. It is never a default.
3. **Firmware:** `tools/extract-vendor-firmware -d akita` stages husky's five files. Stock's `cs40l26-calib.bin` has no user in `cs40l26-vibra`.
4. **Package (after H4):**
   - feedbackd's udev rule for `cs40l26_vibra`, as lynx's and tegu's `72-omamobile-feedbackd.rules`;
   - a later kernel commit moves the overlay's three nodes into the board file.

## Runbook

Each step needs the owner's go, and each boot changes one thing. A second terminal runs `tools/phone-ssh dmesg -w`. Use `DEVICE=akita KERNEL_DIR=~/omamobile-kernel/wt-lynx-battery KERNEL_OUT=~/omamobile-kernel/out-lynx-battery`.

### H0 Laptop (done 2026-12-19)

- The node, the overlay and the firmware map are written.
- `tests/extract-vendor-firmware` passes.
- `tools/kernel-pr-check --build` passes: 10 device trees with W=1 and `dtbs_check`, no new warnings, and checkpatch `--strict` is clean. The sign-off is the owner's to add.
- The overlay applies to the built `zuma-akita.dtb`. `dt-validate` gives no new warning with it (12 lines with and without, all the base's own).
- The extraction stages the five files from CP4A.261105.040.A1, and its checks pass: Halo core WMFW with BUZZGEN, WMDR coefficients.

### H1 Firmware and blacklist, no reboot (risk: none)

```sh
tar -C out/akita/vendor-firmware --owner=0 --group=0 --numeric-owner -cf - usr |
  tools/phone-ssh 'tar -C / -xf - --no-same-owner --no-overwrite-dir'
tools/phone-ssh 'cd /usr/lib/firmware/updates && sha256sum -c --quiet' < out/akita/vendor-firmware/vendor-firmware.sha256
tools/phone-ssh 'echo "blacklist cs40l26_vibra" > /etc/modprobe.d/omamobile-akita-haptics-bringup.conf'
```

- **Pass:** the checksums match, and the blacklist file exists.
- **Rollback:** remove the blacklist file. The firmware files are inert without the driver.

### H2 The bus on, the driver held back (one push and boot; risk: low)

- **Change:** the test kernel with `DTB_OVERLAYS="haptics-test"` in a local, uncommitted `device.conf`, then `bin/omamobile images` and `bin/omamobile push`.
- **Then, read-only:**

  ```sh
  tools/phone-ssh 'dmesg | grep -iE "12040000|10c80000|hsi1|i2c" | tail; ls /sys/bus/platform/devices/10c80000.i2c/ | grep i2c-'
  tools/phone-ssh 'B=$(ls /sys/bus/platform/devices/10c80000.i2c | sed -n "s/^i2c-//p");
    i2ctransfer -y $B w4@0x43 0x00 0x00 0x00 0x00 r4; i2ctransfer -y $B w4@0x43 0x00 0x00 0x00 0x04 r4'
  ```

- **Pass:**
  - the HSI1 pin controller and `10c80000.i2c` probe;
  - Wi-Fi (PCIe on HSI1's neighbour) and everything else are as before;
  - DEVID/REVID read `0x00 0x40 0xa2 0x60` and a revision, or a NAK if ABL leaves the chip in reset (fine: H3 releases it).

  The two transfers only set an address and read.
- **Stop:** a bus timeout, an abort or a hang. Report, then push the previous images.
- **Rollback:** push the previous images (`KERNEL_OUT=~/omamobile-kernel/rollback-…`).

### H3 Driver probe (no reboot; risk: low)

```sh
tools/phone-ssh 'modprobe cs40l26_vibra; sleep 2; dmesg | grep -iE "cs40l26|cs_dsp|0043"; grep -A4 cs40l26_vibra /proc/bus/input/devices'
tools/phone-ssh 'grep -i cs40l26 /proc/interrupts; sleep 10; grep -i cs40l26 /proc/interrupts'
```

- **Pass:**
  - the chip's ID and revision are logged;
  - cs_dsp loads `cs40l26.wmfw` and the wavetable;
  - the firmware reports running;
  - `input: cs40l26_vibra` appears;
  - the interrupt count doesn't climb on its own.
- **Stop:** "Boost converter shorted at startup" (**do not retry**), "ROM firmware not running", or an interrupt storm.
- **Rollback:** `rmmod cs40l26_vibra`, which puts the chip back in reset, or a reboot.

### H4 One short buzz (no reboot; the owner holds the phone; risk: low)

```sh
tools/phone-ssh 'python3 - --ms 100 --strength 25' < tools/ff-rumble
tools/phone-ssh 'python3 - --ms 300 --strength 60' < tools/ff-rumble
```

- **Pass:** a light buzz, then a stronger one, with no new dmesg errors.
- **Stop:** no buzz with a running firmware, a mailbox timeout, or anything that sounds wrong.

### H5 At boot (one push and boot, then the package)

- **Change:** remove the blacklist file. Add the feedbackd rule to `omamobile-device-akita`. Move the overlay's nodes into the board file in a second kernel commit.
- **Pass:**
  - the driver binds at boot, with no new error lines in `tools/phone-smoke`;
  - `fbcli -E phone-incoming-call` vibrates;
  - the shell's haptic feedback works.

## Results

None yet.
