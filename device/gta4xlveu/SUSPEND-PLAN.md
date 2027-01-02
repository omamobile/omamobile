<!-- SPDX-License-Identifier: MIT -->
# gta4xlveu suspend / power management plan

Status (2026-12-28): **suspend is disabled.** The device package installs
`/usr/lib/systemd/sleep.conf.d/10-gta4xlveu-no-suspend.conf` because wake from
suspend has never been validated on mainline 7.3.3 for this board.

## What exists today

- Kernel is `linux-omamobile` on v7.3-rc6 plus the gta4xlveu topic series.
  SM7125 is an SC7180-family SoC; the SC7180/SM8250 s2idle and PSCI cpuidle
  infrastructure is already in the tree, but this board's wake sources, power
  rails and USB/charger/Wi-Fi behaviour have not been tested.
- The device package disables suspend to keep the tablet usable while charging
  policy and suspend are open.
- No suspend callbacks or wake-source declarations are known to be verified
  for gta4xlveu.

## Gates (read-only first, one variable per boot)

All steps need a **test device** and the human's go-ahead. Never run unattended
until the attended series passes.

- [ ] Read-only inventory: `/sys/power/state`, `/sys/power/mem_sleep`,
      `/sys/class/rtc/rtc0/wakealarm`, `/proc/interrupts` wake parents, GPIO
      wake sources (power key, volume keys, hall cover), charger IRQ and the
      Wi-Fi/BT wake capability.
- [ ] Check `/sys/kernel/debug/wakeup_sources` (or
      `/sys/devices/.../power/wakeup`) for the power key and touchscreen
      interrupt controllers; record which are enabled.
- [ ] Attended first `echo s2idle > /sys/power/mem_sleep` and
      `systemctl suspend` with a cable in, a dead-man switch armed and a
      fresh SSH check. Pass: RTC alarm and power key wake; USB SSH returns;
      no UFS error-handler pass; no failed units.
- [ ] Repeat with cable out, then with Wi-Fi connected, then with Wi-Fi
      unloaded (driver sleep hook), then with charger connected.
- [ ] Check that the display panel and touch resume without a black screen or
      stale touch state; S Pen resumes.
- [ ] Check for UFS/HSI/PHY warnings in `dmesg` after each wake and for ext4
      errors/read-only remount.
- [ ] Only after all attended gates pass: enable s2idle by default via the
      device package, add a sleep hook (if needed), and run a bounded series
      with a stop condition on any UFS error, oops or hang.
- [ ] Measure standby current (`tools/power-ab` style, cable out only if USB
      returns reliably, otherwise with a detachable host) and record it in
      `docs/POWER-BASELINES.md`.

## Rollback

The no-suspend drop-in and sleep hook in
`packages/omamobile-device-gta4xlveu` keep suspend off; removing an
experimental opt-in restores the current state without touching the boot
partitions or any calibration partition.

## Out of scope until suspend works

Deep SoC sleep (SYS_SLEEP), wake-on-Wi-Fi, wake-on-USB and long unattended
sleep tests. Do not claim standby figures until measured.
