<!-- SPDX-License-Identifier: MIT -->
# Pixel 10a sleep (s2idle)

Status (2026-11-29): S0 done (read-only); S1-S4 and S6 passed: 364 sleeps on one boot, all clean (one woken by the power key, the rest by the alarm), with no storage, filesystem or kernel error; the power key wakes it and the fingerprint unlocks after the wake. One `rtkit-daemon` death at a wake (S6), brought back by D-Bus. S5 (auto-sleep in use) running since 2026-11-29 evening. Before S1 the 10a had never been suspended (`suspend_stats` 0 and 0).

The Pixel 9a's sleep work ([tegu SLEEP-PLAN](../tegu/SLEEP-PLAN.md)) is the base: the same SoC, the same storage and the same PMIC. Its three known causes of failure are fixed in the 10a's kernel (`omamobile-stallion-amp`), and the 10a's package carries the 9a's sleep hooks. This plan runs the 9a's test sequence on the 10a, starting attended, and records what differs.

## What the 10a starts with

- **Kernel** [V] (`git log` on `omamobile-stallion-amp` at `05bf2856a`):
  - `825c54b76` re-applies the UFS pin state at resume (the 9a's dead storage after a wake, linux-omamobile#224);
  - `55b1c4bfb` keeps the HSI0 USI2 and USI3 clocks on (the 9a's silent no-wake, #247);
  - `e00529b1e` and `d49d68c76` make the modem's link refuse a sleep while it is up, on for zumapro (#258).
- **Package** [V] (`omamobile-device-stallion` 0.1.13):
  - suspend is `freeze` only (`sleep.conf.d/10-omamobile.conf`);
  - no service watchdogs (`service.d/10-omamobile-stallion-sleep-watchdog.conf`; the clock runs through s2idle here, the 9a's #765);
  - three sleep hooks: Wi-Fi (unloaded for the sleep unless `/etc/omamobile/wifi-keep-across-sleep` exists), NFC (polling stopped), cpuidle (WFI for the sleep);
  - the modem's start at boot is off.
- **On the phone** (S0, 2026-11-28, read-only) [V]:
  - `/sys/class/rtc/rtc0/wakealarm` exists;
  - UFS `spm_lvl` 5, `rpm_lvl` 3;
  - no cpuidle states (as on the 9a's published device tree);
  - `mem_sleep` `[s2idle] deep`;
  - the hooks in `/usr/lib/systemd/system-sleep`: `omamobile-stallion-{cpuidle,nfc,wifi}`, `omamobile-fprintd-resume`, `omamobile-modem-sit`;
  - no Wi-Fi keep flag;
  - only delay-mode sleep inhibitors (NetworkManager, rtkit, UPower, Omarchy's lock);
  - `kernel.panic` 10.

## The risk, and why every hang costs a reflash

Slot B is not marked successful (on hold for zumapro), so every boot spends one of slot B's three tries, and at zero ABL boots stock on slot A, which erased `userdata` on 2026-11-27. A sleep that never wakes needs a forced restart, which is a boot. So:

- before S1 the phone has two tries left (three from the flash, one spent on its boot);
- after any forced restart, the next step is a reflash through fastboot (Volume Down held, `reboot-to bootloader`, `bin/omamobile flash`), which gives three again, before any further test;
- two hangs without a reflash between them would leave one try.

The forced restart's keys on the 10a under our kernel are not known yet: on the 9a it is Power + Volume Up held. A hang is the time to find out, with the owner holding the phone.

## The tool

`bringup/sleep-series.sh` runs N sleeps of S seconds, each woken by the RTC, with the phone on the charger and the modem off for the boot. It refuses otherwise, keeps the console through the sleep (a hang leaves its last lines in pstore), and turns the screen off before each sleep and on after it. Per sleep it logs the length by the RTC (the monotonic clock runs through a sleep here), the wake IRQ and counts of UFS errors, oopses and ext4 errors since a marker in the kernel log. It stops at the first of these, and never reboots. Log: `/var/log/omamobile/stallion-sleep-<time>.log` on the phone. Run from the laptop:

```
tools/phone-ssh 'cat > /run/sleep-series.sh' < device/stallion/bringup/sleep-series.sh
tools/phone-ssh 'systemd-run --unit=sleep-series -E N=10 -E S=60 bash /run/sleep-series.sh'
tools/phone-ssh 'cat $(ls -t /var/log/omamobile/stallion-sleep-*.log | head -1)'   # progress
tools/phone-ssh 'touch /run/sleep-series.stop'                                    # stop after this sleep
```

Detached, not inside the SSH session: `tools/phone-ssh` gives up within seconds of the phone going quiet, and the first S2 try, run inside the session, was taken down during its first 60 s sleep before its cleanup ran (2026-11-28; the sleep itself was clean).

## Runbook

Each step: the owner says yes first, the phone on the charger with the cable in, the modem not started this boot, and the step's stop condition checked before the next.

| Step | What | Expect / Pass | Stop | Rollback | Risk |
| --- | --- | --- | --- | --- | --- |
| S1 | One sleep of 30 s, the owner watching (`N=1 S=30`) | The screen goes off, the phone wakes by itself about 30 s later and the screen comes on; the log: `asleep to woken` 30-40 s, wake IRQ the PMIC's, `ufs 0, oops 0, ext4 0`, `suspend ok 1`; SSH answers (`tools/phone-ssh --fresh`) | No wake within 2 min: the owner tries Power held 30 s, then Power + Volume Up; nothing more is sent to the phone | Reflash for three tries; read `/sys/fs/pstore` on the next boot first | Medium: a hang spends a try |
| S2 | Ten sleeps of 60 s, attended (`N=10 S=60`) | 10 of 10 woken by the RTC, no errors; Wi-Fi back after each (the hook reloads it); `journalctl -b \| grep 'Watchdog timeout'` empty | As S1; and any `ufs`/`ext4` count above 0: storage may be dead, so `tools/phone-ssh` only reads, and the owner reboots | As S1 | Medium |
| S3 | Wake by the power key: the owner presses it in the middle of one 120 s sleep (`N=1 S=120`) | The phone wakes on the key, not the alarm; the lock screen comes up lit; the fingerprint unlocks it (the `omamobile-fprintd-resume` hook) | As S1 | As S1 | Low |
| S4 | Fifty sleeps of 60 s, the owner nearby (`N=50 S=60`) | 50 of 50; a few may wake early on the touchscreen's interrupt (counted, as on the 9a) | As S2 | As S1 | Medium |
| S5 | The shell's auto-sleep for an evening of use (the `omamobile-sleep` toggle, logind's path, no script) | The phone sleeps when the screen goes off and wakes on the power key and on calls to its alarms; sound, cameras, Wi-Fi, Bluetooth and the fingerprint after each wake | A wake the power key doesn't light: one short press, then the journal, before calling it hung | Toggle off | Medium |
| S6 | Three hundred sleeps of 60 s overnight, unattended, only after S1-S4 passed, the screen kept dark (`N=300 S=60 DARK=1`) | 300 of 300 | The script's own stops; a hang waits for the owner in the morning | As S1 | Medium: a hang costs the night |

Then sleep with the modem up, in the [MODEM-PLAN](MODEM-PLAN.md) once the modem starts at boot.

## Results

### S1, 2026-11-28, the owner watching

Kernel `7.3.0-rc6-omamobile-push1-g05bf2856a6a6`, `omamobile-device-stallion` 0.1.13, on the charger, the modem not started this boot, no Wi-Fi keep flag.

- **One sleep of 30 s** [V]: `asleep to woken 31 s by the RTC, wake irq 56, ufs 0, oops 0, ext4 0, suspend ok 1 fail 0`. The owner saw the screen go off and come back by itself.
- **After the wake** [V]: the Wi-Fi hook reloaded brcmfmac (firmware 20.25.929.120 again) and NetworkManager reconnected; no `Watchdog timeout` in the journal; no failed unit.
- **Two lines, both known from the 9a** [V]: `dme-set: attr-id 0x4021 val 0x1 failed 0 retries` at the UFS link's first startup after the wake (on the 9a every good wake logged it, and the core's retry worked: [tegu SLEEP-PLAN](../tegu/SLEEP-PLAN.md), S1-W); `brcmf_p2p_create_p2pdev: timeout occurred` when brcmfmac came back, as at every boot.
- **Slot B's tries:** unchanged (no boot).

### S2, 2026-11-28, the owner nearby

Same boot and packages as S1.

- **A first try inside the SSH session** (`N=10 S=60 bash -s` through `tools/phone-ssh`): the laptop's SSH gave up during the first 60 s sleep (its keepalive allows about 6 s of silence) and took the script with it before its cleanup: the sleep itself was clean (`PM: suspend entry` to `exit` 58 s, the known `0x4021` line), but the screen stayed off and the script's inhibitor stayed until its shell ended. Screen and alarm put back by hand. The script now runs detached under `systemd-run` (the commands above).
- **Ten sleeps of 60 s, detached** [V]: 10 of 10 `asleep to woken 61 s by the RTC, wake irq 56`, every one `ufs 0, oops 0, ext4 0`; `suspend ok` 2 to 12, `fail` 0. Afterwards Wi-Fi connected, no `Watchdog timeout`, no failed unit, no UFS, ext4 or oops line in the whole boot's log. IRQ 56 is the `s2mpg14-pmic` (the RTC's alarm through the main PMIC): 106 counts.

### S3, 2026-11-28, the owner holding the phone

- **A first try the owner couldn't time:** one 120 s sleep started without telling the owner when it began; it woke on its alarm after 121 s, clean (`suspend ok 13`). Started again with the owner told first.
- **A 180 s sleep woken by the power key** [V]: `asleep to woken 77 s, wake irq 59, ufs 0, oops 0, ext4 0, suspend ok 14`; IRQ 59 is `Power` (gpio-keys). The owner: the power key lit the lock screen, the fingerprint unlocked it (the shell logged `omarchy lock … unlocked` 13 s after the wake, fprintd restarted by the `omamobile-fprintd-resume` hook).
- **A double tap on the screen during the sleep did nothing**, as expected: the touchscreen is not a wake source in s2idle. Double tap to wake works on a dark screen that is awake (the screen off with auto-sleep off, as the owner found before this test), as on the 9a.

### S4, 2026-11-28, the owner nearby

Same boot (`g05bf2856a6a6`), detached.

- **Fifty sleeps of 60 s** [V] (21:44 to 22:53): 50 of 50 `asleep to woken 61 s by the RTC, wake irq 56, ufs 0, oops 0, ext4 0`; `suspend ok` 14 to 64, `fail` 0. No early wake on the touchscreen's interrupt (the 9a had 4 in 300).
- **After the boot's 64 sleeps** [V]: Wi-Fi connected, Bluetooth powered, the sound card and three cameras listed; no `Watchdog timeout`, no failed unit, and no UFS error handler, I/O error, ext4 error or oops in the boot's kernel log.

### S6, 2026-11-28 to 11-29, overnight, unattended

Same boot (`g05bf2856a6a6`), detached (`N=300 S=60 W=20 DARK=1`), on the charger, the modem not started this boot.

- **Three hundred sleeps of 60 s** [V] (23:03 to 05:50): 300 of 300 `asleep to woken` 61 s (284) or 62 s (16) by the RTC, wake IRQ 56 every time, every one `ufs 0, oops 0, ext4 0`; `suspend ok` 65 to 364, `fail` 0. No early wake. The script put the console, the alarm and the screen back at the end.
- **After the boot's 364 sleeps** [V]: Wi-Fi connected, Bluetooth powered, the sound card and three cameras listed; no `Watchdog timeout`, and no UFS error handler, I/O error, ext4 error or oops in the boot's kernel log. The charger read online with the battery Full.
- **One service lost: `rtkit-daemon`, at the wake of 02:45:12** [V]. systemd logged `Main process exited, code=killed, status=9/KILL` a moment after rtkit had given the audio server's two threads their real-time priority back ("Resuming known real-time threads"). The kernel logged nothing at that second: no OOM kill, no watchdog. It was not a service watchdog either, since the device package sets `WatchdogSec=0` for every service. rtkit puts the same 200 ms `RLIMIT_RTTIME` on itself that it demands of its clients, and runs its own threads at real-time priority. A silent SIGKILL is what the kernel sends at the hard limit of that rlimit, so this is the likely cause, though not proven. It cost nothing lasting. rtkit is started through D-Bus, so the next request brought it back (checked the next morning: one `MaxRealtimePriority` read, the unit active again, no failed unit). Threads it had made real-time stay so without it. Once in 300 wakes. It is not seen on the 9a. S5 shows whether it recurs in daily use.
- **Slot B's tries:** unchanged (no boot).
