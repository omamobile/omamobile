<!-- SPDX-License-Identifier: MIT -->
# gta4xlveu charging policy plan

Status (2026-12-28): **not implemented and not safe for unattended charging.**
The device package README and `NOTES.md` say charging is unmanaged; this file
is the checklist for making it safe.

## What exists today

- `drivers/power/supply/sm5714-charger.c` is **telemetry only** (map220v's
  driver plus the Gate-1 read-only profile): it reads `STATUS1`/`STATUS2` and
  exposes PRESENT, ONLINE, STATUS and HEALTH. It deliberately does not write
  `VBUSCNTL` (input current limit), `CHGCNTL2` (charging current), `CHGCNTL5`
  (top-off current), watchdog or charge-enable registers.
- Whatever the Samsung bootloader/firmware configured before Linux started
  remains in force. That is not a policy of ours and has no temperature,
  current, voltage or watchdog guarantees.
- `sm5714-fg.c` reads the battery gauge; the board thermistor channel goes
  through `qcom-spmi-adc5` with the gta4xlve 22-point temperature table.

## Required before claiming charging is fixed

- [ ] Obtain the SM5714 charger register description from a properly licensed
      source (Samsung vendor driver, datasheet or public mainline work) and
      confirm every bitfield, unit, step size and range against the board's
      schematic/vendor DTS. The removed inherited code's 8-bit/16-bit access
      bug means earlier values cannot be trusted blindly.
- [ ] Confirm register access on a **test device** with read-only reads first,
      then one write per boot, with logging streamed to the laptop and a
      dead-man switch.
- [ ] Define the policy explicitly:
  - input current limit for a standard USB port and for a charger;
  - charging current and top-off limits conservative for the 7,040 mAh pack;
  - battery temperature window from the board thermistor (0-45 C charge,
    suspend/halt outside it, with hysteresis);
  - battery voltage ceiling (<= 4.40 V design max) and JEITA-style derating;
  - charge watchdog kick or a documented reason why it is not enabled;
  - what happens on over-voltage, under-voltage, over-current and thermal
    faults (stop charging, report HEALTH, never power-cycle calibration rails).
- [ ] Implement it in the kernel driver (or a small policy service) with no
      writes in the default build until the board opts in.
- [ ] Add sysfs/debugfs status for the chosen limits and the raw fault bits.
- [ ] Test matrix on a **test device** (attended, charger on a protected
      bench/tablet stand, never left alone):
  - [ ] boot on battery, then plug: input current and charge current read back
        match the policy;
  - [ ] thermistor disconnected / forced high / forced low: charging stops and
        recovers only after the temperature is back in range;
  - [ ] battery reaches the voltage ceiling and charging terminates cleanly;
  - [ ] suspend/resume with the charger connected (after suspend works);
  - [ ] shutdown with the charger connected (charging-boot behaviour);
  - [ ] 24 h unattended soak only after the attended gates pass.
- [ ] Rollback: a boot image built without the policy restores the diagnostic
      driver; keep the charger's firmware state unchanged so nothing needs
      writing to `efs`/`persist`/`fsg`/`fsc`.

## Out of scope

Writing `efs`, `persist`, `modemst*`, `fsg`, `fsc`, `param`, `steady`,
`persistent`, `devinfo` or any fuel-gauge calibration data from Linux. The NV
partitions stay read-only.
