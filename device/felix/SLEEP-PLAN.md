<!-- SPDX-License-Identifier: MIT -->
# Sleep plan: s2idle on the Pixel Fold (felix / gs201)

Status (2027-01-01): **s2idle works on RTC wakes (S0); auto-sleep is not on by default.** `omamobile-device-felix` 0.1.17 makes every suspend s2idle and stops NFC polling across it. The package declares sleep verified (`/usr/share/omamobile/auto-sleep-default`) only once S1-S4 pass.

Kernel: `linux-omamobile` branch `omamobile-felix-nfc` (the stack of #556, #558 and #559), worktree `~/omamobile-kernel/wt-felix-display`, output `~/omamobile-kernel/out-felix-display`.

The Fold is a gs201 like the Pixel 7 Pro, so [cheetah's SUSPEND-PLAN](../cheetah/SUSPEND-PLAN.md) holds for the SoC: only s2idle, never `deep` (section 1), UFS at `spm_lvl` 5 (S3), and the kernel's clock stops in the sleep, so no service-watchdog drop-in is needed (unlike zuma).

## Facts

| Item | Value | Evidence |
|---|---|---|
| Sleep states | `s2idle [deep]`: `deep` is the kernel's default | `/sys/power/mem_sleep`, 2027-01-01 |
| UFS | `spm_lvl` 5 | sysfs, 2027-01-01 |
| RTC | `s2mpg12-rtc`, alarm on the main PMIC's interrupt (GIC SPI 104) | S0 |
| Wake sources armed | Power (gpa10-0), Volume Down (gpa10-1), Volume Up (gpa8-5), the hinge `SW_LID` (gpa2-3), the fuel gauge's alert (gpa9-3, level) | "wake enabled for irq" at suspend; `/proc/interrupts` |
| Not wake sources | both touchscreens (`SALIXP`, `FST2`: no `power/wakeup`), NFC | sysfs |
| Clock in the sleep | stopped: `PM: suspend entry` and `exit` 0.3 s apart in dmesg, 29 s apart by the wall clock | S0 |
| Not loaded | Wi-Fi, the modem | `lsmod` |

## Stages

| Stage | What | Risk | Result |
|---|---|---|---|
| **S0** | Three RTC-woken 30 s sleeps through `systemctl suspend`, on the cable: NFC idle; neard polling; polling with the hook and the s2idle drop-in | low | passed, with one fix: [NOTES](NOTES.md) 2027-01-01 "NFC, and the first sleeps" |
| **S1** | The keys and the hinge wake it: a sleep with a 120 s alarm, woken by Power; again by unfolding; again by folding | low | passed: Power, unfolding and folding each wake it. After the unfold wake Hyprland died once (below) |
| **S2** | The shell's auto-sleep end to end: toggle on, a secure lock, the screen off; it sleeps after 30 s, Power wakes to the PIN pad, and a dark wake (the alarm) sleeps again after 5 s | low | **failed, folded:** every Power wake went back to sleep 5 s later (below). Auto-sleep stays off on felix |
| **S3** | A loop: 20 RTC cycles of 20 s, detached, logged to UFS, stopping at the first UFS error, oops or missed wake | low-medium | |
| **S4** | The cable out: one sleep unplugged, woken by Power; USB must come back on replug (the MAX77759 opens its data switch on unplug: `omamobile-usb-rescue`) | medium | |
| **S5** | Standby draw: a sleep of at least 30 min unplugged, the battery's charge before and after | low | |
| Later | A touch wakes it: `power/wakeup` for the touchscreens (kernel), then the double tap from sleep | — | |

Every stage: the modem and Wi-Fi off, the NV partitions unchanged (`tools/nv-backup -d felix --check`), and after each wake `dmesg | grep -E "link startup failed|Host init failed|I/O error"`. On a match: `echo b > /proc/sysrq-trigger`, then check the ext4 recovery on the next boot.

**If a sleep doesn't wake:** the long press of Power (about 30 s) is the PMIC reset; it costs one of slot B's tries. Volume Down + Power held 20 s did not reboot this phone.

## Timing a sleep

The journal stamps a kernel line when journald reads it. The kernel's clock stops in the sleep, so a `PM: suspend entry` line read only after the wake carries the wake's time, and a 7 s sleep looked like 13 ms. Time a sleep from systemd-sleep's `Performing sleep operation` to the wake's first line (`Lid opened`, `omamobile-sleepd: resumed`).

## S1 results (2027-01-01, `7.3.0-rc6-omamobile-push1-g99fe0835f93c`, on the cable)

- **Power:** an 8 s sleep, woken by `KEY_POWER` (gpa10-0, `/sys/power/pm_wakeup_irq` 104). The screen lit. No UFS error.
- **Unfolding:** a 7.2 s sleep, woken by `SW_LID` (gpa2-3, irq 105). No UFS error.
- **Then Hyprland died**, at 18:29:04.86, a second after that wake, with no core dump, no crash report and its log already stopped. Every restart then failed to allocate its display buffers (`DRM_IOCTL_MODE_CREATE_DUMB failed: Cannot allocate memory`) and fell to safe mode: the inherited render-node descriptors of [NOTES](NOTES.md) 2027-01-01 "both touchscreens". Power lit nothing; a reboot brought the session back. An unfold switches the inner panel on in Hyprland, as in the earlier abort in `onTouchMove`, so the unfold more than the sleep is the suspect. Hyprland is left to #1459.
- **Folding, awake, a few times after the reboot:** Hyprland survived every one. Each time the screen that had just switched on showed Hyprland's "lock screen missing" picture (`lockdead.png`) for a moment, then the lock screen: the shell makes that screen's lock surface about 0.5 s after the switch, its first frame comes later, and Hyprland shows the picture after `misc:lockdead_screen_delay` (1000 ms). A larger delay would likely hide it (Hyprland's and the shell's side, #1459).
- **Folding:** an 11.2 s sleep, woken by `SW_LID` (irq 106 this boot). No UFS error; Hyprland kept running (same PID, no core dump).

## S2 results (2027-01-01, same kernel, folded, on the cable)

- **It slept by itself:** with the toggle on, the phone locked and folded, `omamobile-sleepd` slept 30 s after my last SSH session closed ("screen off and locked for 30 s").
- **Every Power wake went back to sleep.** Four presses, each logged "a power-key wake: lighting the lock screen", then "sleeping (dark resume, 5 s grace)" 5 s later. `screen_off()` in `omamobile-sleepd` (and `omamobile-keys`, whose check it copies) takes a backlight whose `bl_power` isn't 0 as a dark screen before it asks Hyprland. The only backlight is the inner panel's, at `bl_power` 4 while folded, and the lit cover is on simpledrm with none. #1475's multi-panel check keeps that backlight test first, so it doesn't change this. The fix: a backlight that reads off counts as dark only when Hyprland has no other enabled monitor with DPMS on.
- **Fixed in [#1817](https://github.com/omamobile/omamobile/pull/1817)** (omamobile-shell 0.2.218, not merged yet). By hand the same day, with the two scripts bind-mounted over 0.2.209's, folded and locked: a Power press turned the cover off and the phone slept 2 s later, a Power wake stayed lit until the next press (8.7 s), the next press slept again, and an unfold woke it with Hyprland alive. S2 passes again once a package with the fix is installed.
- **The cover's lock screen showed no keyboard** for the PIN once the owner did get it lit: not looked at yet.
- **Hyprland died again 1.4 s after the next unfold** (18:43:31.8), after those sleeps: no core dump, no crash report, its log stopping at 18:43:20, then the restart loop of S1; a reboot brought it back. Twice now, each time an unfold following sleeps; awake with no sleep before it, folding was fine several times.

