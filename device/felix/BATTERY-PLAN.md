<!-- SPDX-License-Identifier: MIT -->
# Pixel Fold (felix) battery: the base gauge, then the charger

Status (2027-01-01): B0-D1 and S1-S2 passed (device-felix 0.1.11): the charger runs at boot with stock felix's temperature bands over both cells' gauges. Kernel branch
`omamobile-felix-reboot-mode` (worktree `~/omamobile-kernel/wt-felix-reboot`,
output `~/omamobile-kernel/out-felix-reboot`), on top of linux-omamobile#545.

The Fold has two cells in parallel: a base cell of 1460 mAh behind the
MAX77759's own gauge (0x36 on USI13) and a secondary cell of 3267 mAh behind
a MAX1720x on USI15. Stock adds them up in `google,dual_batt_gauge`
(4727 mAh). The one charger is the MAX77759's (0x69). This plan follows the
Pixel 7 (device/panther/BATTERY-PLAN.md): the gauge, then upstream's
`max77759_charger` at a 500 mA input with stock's temperature bands, then
the secondary gauge. The Type-C port stays out of it.

[V] is verified on this phone or in the source; [I] is inferred.

## What is known

| Fact | Evidence |
| --- | --- |
| Without a charger driver the MAX77759 keeps ABL's settings and charges with no temperature guard: mode 0x5, 500 mA input, 1.93 A fast charge, 4.35 V float | B0 below [V] |
| The pack is the ATL one (1 kOhm ID): the gauge's DesignCap 0x02e9, VEmpty 0xa55a, IChgTerm 0x01d3, RelaxCfg 0x0838 and Config2 0x0090 are `atl-pack-b-1k`'s | B0; `gs201-felix-battery-data.dtsi` [V] |
| The gauge's POR bit is clear, so the driver writes no model at probe | B0; `max17042_probe()` [V] |
| Stock charges both cells to 4.48 V, in Google's bands 0/10/20/42/46/48/55 C and tiers 4.1/4.2/4.25/4.3/4.48 V, in percent of 4727 mAh | `gs201-felix-battery.dtsi`, `gs201-felix-charging.dtsi` (`kernel/devices/google/felix`, branch `android-gs-felix-6.1-android16` at 6bd09fab072c) [V] |
| The secondary gauge is a MAX1720x at 0x36 on USI15 (interrupt gpa7-3, 3 mOhm sense) | same source, `gs201-felix-battery.dtsi` [V] |
| At a 500 mA input the charge current stays near 0.1 C, far under every non-zero entry of the table: what the guard adds is the cold and hot cut-offs and the float voltage | [I] |

## Kernel

On `omamobile-felix-reboot-mode`:
- `gs201-felix.dts`: `pmic@66` (the reboot reason, already tested), the
  `battery` node (4727 mAh, 4.48 V, 1.40 A: 0.3 C rounded down to a charger
  step) as the charger's `monitored-battery`, and `fuel-gauge@36` with the
  ATL model (written only after a gauge POR).
- `max77759_charger.c`: `guard_table_felix`, Google's table as it is, and
  room for five tiers; `guard_psy2` for a second cell's gauge. KUnit cases
  next to husky's.
- `gs201-felix.dts`: USI15 and the secondary cell's `fuel-gauge@36`;
  `kernel/configs/omamobile.config`: `CONFIG_BATTERY_MAX1720X=m`.
- `max1720x_battery.c`: clear the alert bits instead of setting them (the
  bug is in mainline since 4ad5c726706f).

## Gates

### B0. Read-only (done, 2027-01-01)

NV checksums matched the 2026-12-31 backup first. Then `i2cget` on bus 0:
charger 0x69 (claimed by the MFD, read with `-f`) and the unclaimed gauge
0x36. Results below.

### B1. The gauge, the charger still held back (low risk)

One boot: kernel B1 (this branch) through `bin/omamobile flash` with
`DTB_OVERLAYS="cover-touch"` as before, the bring-up blacklist
(`/etc/modprobe.d/omamobile-felix-max77759-bringup.conf`) unchanged.

**Pass:**
- `max17042_battery` binds `0-0036`, no "battery model loaded" line (POR was clear);
- `/sys/class/power_supply/max170xx_battery`: `capacity`, `temp`,
  `voltage_now` near B0's raw values;
- `gpa9 3` in `/proc/interrupts` does not climb (twice, 10 s apart);
- `max77759_charger` not loaded; CHG_CNFG_00/02/04/09 as in B0.

**Stop if:** I2C errors, an interrupt storm, a model load, or USB drops.
**Rollback:** `images-installed-2026-12-31` or the previous `out-felix-spmic` set.

### B3. The charger at a 500 mA input (medium risk: it rewrites charger settings)

`tools/usbc-deadman b3-charger --ilim 500000` saves the charger registers,
then loads the charger under the dead-man; then
`echo 1 > /sys/module/max77759_charger/parameters/temp_guard`.

**Pass:**
- "probed: mode 0x5, float voltage 4480 mV, fast charge 1400060 uA, input limit 500000 uA";
- the guard's first reading lands in the 20-42 C band;
- `max77759-charger` `online` 1; the gauge's current positive, at most
  about 550 mA; over 10 minutes the battery warms by less than 5 C;
- the link stays up.

**Stop if:** charging stops with the guard in a charging band, the link
drops, or the battery warms fast.
**Rollback:** `tools/usbc-deadman undo b3-charger`; a reboot also gives the
charger back to ABL's settings.

### B3g. The guard's failure path

With the guard on, `modprobe -r max17042_battery` for a minute: charging
must stop ("no reading"), and come back when the gauge is loaded again.

### D1. By default

device-felix ships `omamobile-charger.conf` (`default_ilim_ua=500000
temp_guard=1`, the gauge first) and `omamobile-max77759.conf` (`tcpci_maxim`
and `gpio_max77759` held back); the bring-up file goes, and a reboot brings
it all back on its own.

### S1. The secondary cell's gauge (low risk)

Kernel: USI15 in I2C mode with `fuel-gauge@36` (`maxim,max17201`, its
non-volatile page at 0x0b, interrupt gpa7-3), `CONFIG_BATTERY_MAX1720X=m`.
Upstream's `max1720x_battery` registers the non-volatile memory read-only
and reads the sense resistor from it; its one write is to Status.

**Pass:** `1-0036` bound, `max1720x` reads near the base cell's voltage,
`health` Good, upower's DisplayDevice the sum of both cells.

### S2. The guard on both cells (medium risk)

`guard_psy2=max1720x`: the guard needs both readings, follows the more
restrictive temperature band (out of range first, then the band that
charges least, then the warmer) and the higher voltage.
`modprobe -r max77759_charger`, then `tools/usbc-deadman b3-charger`, then
B3g with `max1720x_battery` instead of the base gauge; then a reboot with
device-felix 0.1.11.

## Results

### 2027-01-01: B0

`7.3.0-rc6-omamobile-push1-g13987f0365af-dirty`, on the charger (USB to the
laptop), battery full under ABL's settings.

| Register | Value | Reads as |
| --- | --- | --- |
| CHG_DETAILS_00 (0xb5) | 0x60 | CHGIN valid |
| CHG_DETAILS_01 (0xb6) | 0xb4 | TREG set, battery OK, charge done |
| CHG_CNFG_00 (0xb9) | 0x05 | charge and buck on |
| CHG_CNFG_02 (0xbb) | 0x1d | fast charge 1.93 A |
| CHG_CNFG_04 (0xbd) | 0x23 | float 4.35 V |
| CHG_CNFG_09 (0xc2) | 0x13 | input limit 500 mA |
| gauge Status (0x00) | 0x2080 | POR clear |
| gauge RepSOC (0x06) | 0x5d8e | 93.6 % |
| gauge Temp (0x08) | 0x1ef6 | 31.0 C |
| gauge VCell (0x09) | 0xdae4 | 4.378 V |
| gauge DesignCap (0x18) | 0x02e9 | the ATL model's |

### 2027-01-01: B1

Same release, kernel B1 (gauge and battery nodes, charger blacklisted),
through `bin/omamobile flash` after `systemctl reboot
--reboot-argument=bootloader` (no buttons).
- `max17042_battery` bound `0-0036`, no model load: Discharging, 93 %,
  31.0 C, 4.338 V, -274 mA (charge done, the 500 mA input below the load),
  `charge_full` 1380000 of 1490000 uAh (the base cell).
- gpa9-3 and gpa9-4: one interrupt each, unchanged 10 s later.
- Charger registers as in B0; no UFS or I2C errors.

### 2027-01-01: B3 and B3g

`tools/usbc-deadman b3-charger --ilim 500000`, confirmed after 9 s:

```
max77759-charger: found: mode 0x5, float voltage 4350 mV, fast charge 1933420 uA, input limit 500000 uA
max77759-charger: probed: mode 0x5, float voltage 4480 mV, fast charge 1400060 uA, input limit 500000 uA
max77759-charger: temperature guard on (max170xx_battery)
max77759-charger: battery 31.1 C, 4411 mV: band 20-42 C, float 4480 mV, charge 1400060 uA
```

CNFG_02 0x15 and CNFG_04 0x30, as asked. Over 10 minutes on the laptop's
port: 31.2 to 31.8 C, +114 to +252 mA, 94 to 97 %, Charging throughout,
the link up.

`online` reads 0 while it charges: CHG_INT_OK went from 0xcf to 0x1f and
CHGIN_DTLS from 3 to 1 ("VCHGIN < VBATT + VCHGIN2SYS" in Google's driver)
once the charger drew from the port. The laptop port's VBUS sags under
the load; it was valid while ABL's charge was done. To check on a wall
adapter.

B3g: `modprobe -r max17042_battery` for 60 s: "no reading from
max170xx_battery: charging inhibited", mode 0x4, Not charging; the gauge
back: band 20-42 C again, mode 0x5, Charging, +217 mA.

### 2027-01-01: D1 (device-felix 0.1.10)

Installed with `tools/phone-install-package`, the bring-up file removed,
`systemctl reboot`. At boot, with nothing loaded by hand:

```
max77759-charger: found: mode 0x5, float voltage 4350 mV, fast charge 1933420 uA, input limit 500000 uA
max77759-charger: temperature guard on (max170xx_battery)
max77759-charger: probed: mode 0x5, float voltage 4480 mV, fast charge 1400060 uA, input limit 500000 uA
max77759-charger: battery 32.0 C, 4387 mV: band 20-42 C, float 4480 mV, charge 1400060 uA
```

`tcpci_maxim` and `gpio_max77759` not loaded. Charging, 100 %, 31.0 C,
4.454 V, +129 mA; upower lists `max170xx_battery` and `max77759-charger`,
both charging. No UFS errors.

### 2027-01-01: S1, S2, and the online flag

**Online flag.** Not a driver fault. The TCPC (0x25, read-only, no
driver) shows the laptop advertising Rp 3.0 A and VBUS (VBUS_VOLTAGE,
25 mV) at 4.78 V idle and 4.58-4.60 V with the CPUs loaded; with the cell
at 4.45 V that is under VBATT + VCHGIN2SYS, so CHGIN_DTLS reads 1, the
input can't carry the load (the battery went to -5 to -100 mA) and
`online` says so. Lower in the charge the margin comes back. After each
boot, with the float raised to 4.48 V on a near-full battery, CHGIN
flapped 192-254 times in the first minute and then stayed quiet. A
better source (a wall adapter, a shorter cable) is the fix.

**S1.** `1-0036` (and its `1-000b` page) bound; `max1720x`: MAX17201,
99 %, 27.7 C, 4.46 V, +205 mA, 3112088 of 3330334 uAh. `health` read
Dead: Status 0x3380 with the voltage and temperature alerts disabled
(0xff00, 0x7f80). The driver "cleared" VMN/VMX/TMN/TMX with
`regmap_set_bits()`, which sets them; Status bit 7 (DSOCI) is nearly
always set, so that write ran on nearly every health read. With
`regmap_clear_bits()` (as `max17042_battery` clears the same bits):
Good, Status 0x0080. upower: 4.63 Wh plus 13.77 Wh, DisplayDevice
18.40 Wh.

**S2.** "temperature guard on (max170xx_battery, max1720x)", band
20-42 C at 29.9 C. `max1720x_battery` out for 60 s: "no reading from
max170xx_battery or max1720x: charging inhibited", mode 0x4; back: band
20-42 C, mode 0x5, Charging. After the reboot with 0.1.11, the same guard
line at boot, both gauges Good, `tcpci_maxim` and `gpio_max77759` not
loaded, no UFS errors.
