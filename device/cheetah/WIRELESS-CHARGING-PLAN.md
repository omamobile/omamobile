<!-- SPDX-License-Identifier: MIT -->
# WIRELESS-CHARGING-PLAN (cheetah, Pixel 7 Pro)

**Status (2026-12-19):** RX charging works on an EPP pad (results in §8); runbook for the reviewed design in §5. Kernel side:
`p9412_charger`, `gpio-s2mpg12` and the max77759 WCIN change in linux-omamobile. Downstream
reference: Google's GPL `google-modules/bms/` (`p9221_charger.c`, `p9221_chip.c`) and the pantah
device tree (`gs201-cheetah-wcharger.dtsi`, `gs201-pantah-wcharger.dtsi`).

Goal: charge the phone on a Qi pad. The battery, charger (MAX77759) and fuel gauge already
work over USB; wireless is the one unsupported input. This is a from-scratch mainline port —
mainline has no Qi receiver driver at all.

## 1. Hardware topology (from stock GPL DT, authoritative)

Receiver IC: **`idt,p9412`** (IDT/Renesas P9412), I²C **`hsi2c_15` @ `0x3c`**. (Earlier notes said
"P9222" — wrong; corrected.) Next to it on the same bus: an `at,24c08` EEPROM @ `0x50` that may
hold identifiers — **do not dump it.**

Source: `private/devices/google/pantah/dts/gs201-cheetah-wcharger.dtsi` (FOD/alignment tuning)
`#include`s `gs201-pantah-wcharger.dtsi` (the node). Wiring:

| Function | Pin / provider | DT prop | Notes |
|---|---|---|---|
| IRQ | SoC `gpa9-5` (QI_INT_R), EINT, pull-up | `idt,irq_gpio`, pinctrl `wc_irq` | mainline SoC pinctrl — OK |
| Enable (QI_EN_L) | SoC `gpp0-0`, active-low | `idt,gpio_wlc_en`/`idt,gpio_qien`, pinctrl `wc_en` | mainline SoC pinctrl — OK |
| WLC direct-charge (HPP) switch (WLC_RX_SW_EN) | `s2mpg12_gpio 0` | `idt,gpio_dc_switch` | **not on the RX→WCIN path**: hold low (see §8) |
| WCIN input-limit enable | `max77759_gpio 0` | `google,wcin_inlim_en` | mainline `gpio-max77759.c` exists — OK |
| EXT_BST_EN (Granville boost) | `max777x9_gpio 4` | `idt,gpio_ben` | **TX/reverse only** — skip for RX |
| WLC_TX_SW_EN | `s2mpg12_gpio 3` | `idt,gpio_boost` | **TX/reverse only** — skip for RX |
| AP2QI_EXTBST_EN | `s2mpg12_gpio 2` | `idt,gpio_extben` | **TX/reverse only** — skip for RX |
| fuel gauge | `&google_battery` | `idt,fuel-gauge` | downstream battery driver — stub/skip |

Other: `idt,max_vout_mv = 19500`, `idt,has_wlc_dc = 1` (high-power WLC-DC 19.5 V path),
`idt,apbst_en`, `idt,tx_id_phone_type = 3`. FOD/q_value/alignment are device-class calibration
in the GPL DT (public, citable) — not per-unit.

**Input path:** the MAX77759 has a dedicated **WCIN** input for wireless (separate from CHGIN =
USB). The p9412's output reaches WCIN directly. (This plan first assumed it went through the
"DC switch" `WLC_RX_SW_EN`; that switch belongs to the high-power direct-charge path, and closing
it back-fed the receiver: see §8.) So wireless does NOT share the USB CHGIN path.

## 2. Why not drop in Google's driver

`google-modules/bms/p9221_charger.c` (8.5k lines) + `p9221_chip.c` (2.7k) matches `idt,p9412`,
but it is bound to Google's downstream BMS framework: **gvotable (116 calls)**, **logbuffer
(71)**, `google_bms`/`google_psy`/`google_dc_pps` headers, `idt,fuel-gauge = <&google_battery>`.
That whole stack interlocks with Google's charger/battery drivers, which this port does **not**
use — it uses a **mainline-native** MAX77759 charger (`CONFIG_CHARGER_MAX77759`) and the mainline
fuel gauge. Pulling gvotable+BMS in would mean porting half of Google's charging stack.

**Strategy: a small mainline-native P9412 receiver driver**, using `p9221_chip.c` only as the
register-map / bring-up-sequence reference. Target **RX (receive) first**; reverse/TX charging is
out of scope (and needs the max20339 Granville driver mainline lacks).

## 3. What exists vs what to build

Exists in mainline (good news): `gpio-max77759.c` (wcin_inlim_en), `gpio-s2mpg13.c`
(sibling pattern for the s2mpg12 driver), mainline MAX77759 charger with WCIN register knowledge,
SoC pinctrl for gpa9/gpp0.

To build:
1. **`drivers/power/supply/p9412_charger.c`** — new, mainline-native. I²C client on hsi2c_15@0x3c;
   threaded IRQ on gpa9-5; `wc_en` (gpp0-0) out of reset; read chip ID / status / Vout / Iout;
   expose `POWER_SUPPLY_TYPE_WIRELESS` psy (`online`, `voltage_now`, `current_now`); on a valid RX
   handshake, enable WCIN and hold the DC switch open (closing it locked out the pad, §8). Register
   map from `p9221_chip.c` (p9412 variant).
2. **`drivers/gpio/gpio-s2mpg12.c`** — new, mirrors `gpio-s2mpg13.c` (output level + output enable;
   register base from Google's s2mpg12 header). Needed for `WLC_RX_SW_EN` (dc_switch). + DT
   `samsung,s2mpg12-gpio` node under the s2mpg12 pmic in `gs201-cheetah.dts`.
3. **`max77759_charger.c` change** — stop forcing `WCINSEL=0` ("Disable wireless charging input",
   ~line 886); allow WCIN as an input, read WCIN presence/current, and surface it as a charging
   source. Smallest viable change first; keep USB/CHGIN behaviour unchanged.
4. **DT:** the p9412@3c node, with stock's `wc_irq` and `wc_en` pin groups, lives in the kernel's
   `gs201-cheetah.dts`, `status = "disabled"` (Samsung pinctrl takes groups only at its own probe).
   The overlay `device/cheetah/overlays/wireless-charging.dtso` only enables it and adds
   `power-supplies = <&wireless_charger>` to the charger's node (pmic@66), which is what turns the
   charger's WCIN handling on. Config fragment: `CONFIG_CHARGER_P9412=m` (+ gpio-s2mpg12).

## 4. Open questions

The bring-up answered the first four (see §8): WCINSEL selects WCIN alongside CHGIN, which keeps
its priority; the P9412 handshakes the pad by itself once enabled; `WLC_RX_SW_EN` is on the S2MPG12
but belongs to the HPP path, not RX→WCIN; `wcin_inlim_en` is not needed to charge. Still open:

- FOD calibration (`gs201-cheetah-wcharger.dtsi`) and whether EPP at up to 1.1 A should stay on by
  default before it is loaded, given stock pairs 1.1 A with a 9 V VOUT and its calibration.
- The charge guard cannot act while the phone sleeps on a pad.

Until FOD is in (or EPP is held to 700 mA) and W5 has passed, `wireless-charging` stays out of the
default `DTB_OVERLAYS`: a night on the pad is the first thing people would try. To test it, add it
to `DTB_OVERLAYS` in your own build.

## 5. Runbook for the design that works

Attended, on the phone, with the user's go for each step; log to the laptop first. Needs a kernel
with linux-omamobile#442 and `DTB_OVERLAYS` with `suspend-pmic-test`, plus `wireless-charging` added.
USB unplugged unless a step says otherwise. Read registers one at a time with `i2cget` (bus 5,
charger 0x69); never dump the receiver's bus (the EEPROM at 0x50).

**Rollback for every step:** lift the phone off the pad (the receiver loses power, the charger
returns WCIN to 500 mA). If that is not enough, reboot. If a boot misbehaves, rebuild without
`wireless-charging`, or boot slot A.

| Step | Do | Expect | Pass | Stop if | Risk |
|---|---|---|---|---|---|
| W1 Boot off the pad | boot; `dmesg \| grep -E 'p9412\|max77759'`; `cat /sys/class/power_supply/wireless/online`; `i2cget -y 5 0x69 0xc5`, `0xc3`; `grep p9412 /proc/interrupts`, again after 60 s | receiver bound ("no I2C answer yet" is normal off a pad); charger logs "wireless input from wireless"; online 0; CNFG_12 has WCINSEL (bit 6; 0x6a on this phone); CNFG_10 0x0f | the interrupt count does not change in 60 s off the pad, and USB charging still works when plugged | the receiver or charger probe defers; the IRQ count rises off the pad (floating line); USB stops charging | low |
| W2 On the pad | place the phone; after 5 s read `online`, `current_max`, CNFG_10, `/sys/class/power_supply/max170xx_battery/current_now`; IRQ count twice 10 s apart | online 1; EPP: current_max ≤ 1100 mA and CNFG_10 to match (1080 mA = 0x21); BPP: 700 mA (0x15); battery current positive | charging within 10 s; fewer than 10 IRQs in 10 s once settled | an IRQ storm (> 100/s); battery ≥ 45 C; charger fault in `dmesg` | medium (heat) |
| W3 Lift-off | lift the phone; after 6 s read `online`, CNFG_10 | online 0 (the driver polls every 2 s while online and takes two failed reads in a row as lift-off: the receiver cannot interrupt once it loses power); CNFG_10 back to 0x0f; the receiver NAKs again | the pad is seen leaving every time (repeat 3 times) | online stays 1 (the back-feed of §8 again): reboot, check that the DC switch reads low | low |
| W4 USB on the pad | plug USB while on the pad, then unplug | CHGIN takes priority; charging continues throughout | no charger fault, no drop to 0 | a charger fault; USB charging stops | low |
| W5 Sleep on the pad | on the pad, about ten short sleeps (`rtcwake -m no -s 60` to set the alarm, then `systemctl suspend`, so the sleep hooks the modem needs still run; never `rtcwake -m freeze`, which goes round them), then one of up to 10 min; after each wake note `wireless/online` and `wireless/current_max` (and whether it gets back to 1080 mA by itself after a wake at 700 mA), and the battery's status, current and temperature; give `uname -r` for the run | online still 1 and the battery charging after every wake; capacity went up; battery ≤ 42 C | every wake clean, no wakeup storm in `/sys/power/suspend_stats`, charging never lost | online 0 while still on the pad; battery ≥ 45 C at wake; a failed wake | medium: the charge guard cannot act while asleep, so no single sleep longer than 10 min until FOD is in |

## 6. Risks

- The p9412 drives a 19.5 V WLC-DC path; mis-sequencing the boost/switch GPIOs could over-volt the
  input. RX-only + conservative Vout, and keep the TX/boost GPIOs (ben/boost/extben) **unasserted**.
- WCIN enablement must not regress USB/CHGIN charging (the daily-driver lifeline). Gate the change
  so CHGIN stays primary; WCIN only when USB is absent and a valid RX is present.
- max20339 (Granville) has no mainline driver; RX-only avoids needing it. Do not attempt reverse
  (TX) charging in this effort.

## 7. Upstreaming

Scope mirrors USB-OTG (#410 kernel / #1381 package): a kernel PR (new `p9412_charger`,
`gpio-s2mpg12`, max77759 WCIN change, DT) + a device-package/overlay PR. Keep RX and TX separate;
land RX only.

## 8. Results (2026-12-18, `7.3.0-rc6-omamobile-push1-g186551031876`)

Attended, on the daily driver, USB unplugged, a dual Qi pad.

- **R1/R2:** off the pad the P9412 NAKs (it runs from Vrect). On the pad it answers with chip ID
  `0x9412`. The pad negotiated WPC Extended (`SYSTEM_MODE` 0x4c = 0x02): VRECT 10.04 V, VOUT 9.95 V.
  One earlier placement negotiated WPC Basic (0x01, VOUT 4.65 V).
- **gpio-s2mpg12:** gpiochip "s2mpg12-gpio", 8 lines, bound to `pmic-1/gpio`.
- **MAX77759:** `CNFG_12` (0x69:0xc5) = 0x6a with the driver change, WCINSEL=1 and CHGINSEL=1 as
  stock. USB charging unaffected. On the pad: `CHG_INT_OK` 0xb4 bit 5 (WCIN_OK) = 1, `DETAILS_00`
  0xb5 = 0x18 (WCIN valid), `DETAILS_01` 0xb6 = 0xb1 (fast charge CC).
- **Interrupt storm:** writing INT_CLEAR alone left the level IRQ asserted (~900/s). The CLEAR_INT
  command (bit 5 to COM 0x4e, after COM reads 0) releases it: 0 IRQs in 10 s.
- **The DC switch is not on the WCIN path.** The driver first closed `WLC_RX_SW_EN` on Vrect-on.
  That back-fed the receiver from the battery side (VRECT ~3.4 V off the pad, VRECTON stuck), the
  driver never saw the pad leave, and neither pad of the charger would start until the switch was
  opened. With it held low the phone charges through WCIN. Google's driver also
  drives it low at probe and raises it only in HPP mode (`p9221_reset_wlc_dc()`).
- **Charge rate is set by the WCIN input limit** (`CNFG_10` 0x69:0xc3, 125 mA + (code-3) x 31.25 mA):

  | WCIN_ILIM | receiver out | battery |
  |---|---|---|
  | 0x0f (500 mA, power-on default) | 9.95 V x 0.50 A | about 0, screen on |
  | 0x15 (687.5 mA, Google's BPP) | 9.93 V x 0.69 A | +0.3 to +0.5 A |
  | 0x1b (875 mA) | 9.93 V x 0.88 A | +0.8 to +0.97 A, battery 37.1 C |

  Set by hand with `i2cset`: a reboot returns to 0x0f. Google uses 1.1 A on EPP with VOUT capped
  at 9 V; not tried here (VOUT 10 V, no FOD calibration loaded).

- **In-kernel input limit**: the receiver supplies
  the charger and reports CURRENT_MAX (BPP 700 mA; EPP 1.1 A, limited to 90% of the negotiated
  power at the VOUT setpoint); the charger programs WCIN_ILIM from it, back to 500 mA off the pad.
  On the pad above (guaranteed 15 W, negotiated 12 W, VOUT_SET 10.00 V) it chose 1080 mA (ILIM
  0x21): receiver 9.9 V x 1.07 A, battery +1.1 to +1.3 A, receiver die 72-73 C. The battery warmed
  from 41.0 to 42.1 C in 3 minutes and the temperature guard moved to its 42-46 C band as designed.
  The bring-up blacklist of `p9412_charger` is gone: the module autoloads from the overlay node.
- VOUT is left at the pad's 10 V: stock writes VOUT_SET only while renegotiating power, so there
  is no stock behaviour to copy for a plain EPP session.

Next: FOD calibration from `gs201-cheetah-wcharger.dtsi`; a boot on the pad to confirm autoload;
a BPP pad test (700 mA).
