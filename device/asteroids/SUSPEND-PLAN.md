<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (`asteroids` / SM7635): Suspend (`s2idle`) & Standby Power Plan

**Status (2026-12-29): Gates P0–P5 PASSED (`[V]`) — `s2idle` (`freeze`) works end-to-end with Power-key (`pmic_pwrkey`) and RTC (`pm8xxx_rtc_alarm`) wake, Wi-Fi 6 + 5G + VoLTE auto-recovery, UFS `spm_lvl=5`, ST54J NFC/IMS/Wi-Fi sleep hooks, `clk_ignore_unused`/`pd_ignore_unused`/`regulator_ignore_unused` dropped, `12/12` interconnects `state_synced=1`, `MC0` sleep floor, ADSP Island sleep (`92.2%`), and measured unplugged standby drain of **`63.5 mA` (`246 mW` @ `3.876 V` OCV, ~79 h / 3.3 days on 5,000 mAh)** with live 5G + VoLTE (`95.2%` APSS, `92.2%` ADSP/Island, `100%` WPSS off, `59.1%` MPSS).**

## Verified Results (`2026-12-28`, `[V]`)

| Gate | Scope | Result |
| --- | --- | --- |
| **P1 (`pm_test`)** | `freezer`, `devices`, `platform` (`freeze`) | **PASS** — `spm_lvl=3` logged `ufshcd_uic_hibern8_exit: ret = 5` (`213 ms` recovery); switching to **`spm_lvl=5`** (Device PowerDown + Link OFF) eliminated the error completely and sped up UFS resume 7× (`31.7 ms`, zero errors). |
| **P2 (First real `s2idle`)** | Detached 12 s `echo freeze > /sys/power/state`, `pm8xxx_rtc_alarm` wake | **PASS** — woke cleanly (`rc=0`, `pm_wakeup_irq=244`), `11.88 s / 12 s` (`99.0%`) APSS sleep residency, zero errors, USB/5G/display/touch/audio intact. |
| **P3 (Power wake + multi-cycle `systemctl suspend` soak)** | Power button (`pmic_pwrkey` IRQ `145`) + 10+ consecutive `systemctl suspend` cycles with Wi-Fi 6 (`ath11k_ahb`), 5G (`qmapmux0.0`), VoLTE (`qmapmux0.1` + `imsd` + 4 ESP SAs), BT, ST54J NFC | **PASS** — Power key woke immediately and `omamobile-sleepd` (patched to match `pmic_pwrkey`) lit the lock screen; Wi-Fi 6 (`23.1 ms`), 5G (`22.2 ms`), and VoLTE (`90-asteroids-imsd` NM dispatcher) all recovered cleanly; `0` failed units; `4/4` UFS NV hashes unchanged. *(Upstream `modemmanager 1.24.2-2` note: `mm_iface_modem_count_bearers` aborts when 2 multiplexed bearers are active during suspend, and systemd auto-restarts MM cleanly; `omamobile-asteroids-ims-sleep` stops `imsd` cleanly preserving SA state and `90-asteroids-imsd` restores VoLTE on `qmapmux0.0:up`.)* |
| **P3f (Unplugged power benchmark)** | Unplugged 30 s screen-off awake vs 60 s real `s2idle` (`qcom-battmgr-bat` `charge_counter` & `current_now`, `qcom_stats`) | **PASS** — Screen-off awake: **`230.9 mA` (`958 mW`)**; Unplugged `s2idle` (63 s, `rc=0`, `irq=244`, `d_cc=1,421 μAh`): **`81.2 mA` (`336 mW`)** (**~65% power reduction**, ~60 h / 2.5 days standby on 5,000 mAh), with **`59.71 s / 60 s` (`99.5%`) APSS** and **`61.93 s / 63 s` (`98.3%`) MPSS** sleep residency. (`aosd`/`cxsd`/`ddr` remain `0` while `clk_ignore_unused`/`pd_ignore_unused` stay on cmdline — future deep-sleep optimization.) |
| **P4 (Packaging & `omamobile-sleep`)** | Packaged `10-omamobile-sleep.conf`, `80-asteroids-ufs-pm.rules`, `omamobile-asteroids-nfc`, `omamobile-asteroids-ims-sleep`, `90-asteroids-imsd`; enabled `omamobile-sleep` auto-sleep toggle. | **PASS** |
| **P5 (Deep sleep & standby optimization, `2026-12-29`)** | Dropped `clk_ignore_unused pd_ignore_unused regulator_ignore_unused`; built in `SM_CAMCC_MILOS` & `SM_VIDEOCC_MILOS`; disabled unbound `&crypto` (`12/12` interconnects `state_synced=1`); wired `qcom,qmp = <&aoss_qmp>` for live `ddr_stats`; added `bcm_mc0.sleep_floor = true` (`y=1` prevents unplugged `PS_HOLD` reset, matching SM8750 `dodge`); added `SYSTEM_SLEEP_PM_OPS` to 7 SoundWire/LPASS/pinctrl drivers; added `omamobile-asteroids-wifi` (`WPSS` unbind/bind, ~380 ms resume); enabled `890000.serial` runtime PM (`auto`). | **PASS** — Unplugged 275.3 s (`4 min 35 s`) real `s2idle` with **5G + VoLTE active** (`d_cc=4,855 μAh`): **`63.5 mA` (`246 mW` @ `3.876 V` OCV, ~79 h / 3.3 days on 5,000 mAh)** (**-26.8% power** vs P3f's `336 mW`), with **`95.2%` APSS**, **`92.2%` ADSP & Island** (up from `0%`), **`100%` WPSS powered off**, **`59.1%` MPSS**, and **`75.2%` DDR at `547 MHz` floor** (`cxsd`/`aosd` stay `0` due to `MC0` sleep floor). Cold Slot B boot `11.5 s` (`5.9 s` to `graphical.target`), `0` failed units, `4/4` NV `ro=1`. |

Goal: Enable reliable, low-power `s2idle` (`freeze`) suspend/resume with instant
Power-key wake to the Omarchy lock screen, preserving 120 Hz display, touch,
UFS storage, Wi-Fi 6 (`ath11k_ahb`), Bluetooth (`hci_qca`), 5G/VoLTE (`mpss` +
`ipa` + `imsd`), NFC (`st54j`), audio, and `4/4` UFS NV integrity (`ro=1`).

`[V]` = verified live on hardware or from source. `[I]` = hypothesis to verify.

## Gate P0 — Read-Only Inventory (`2026-12-28`, `[V]`)

Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #10` (Slot B):

- **Kernel PM support:** `CONFIG_SUSPEND=y`, `CONFIG_PM_SLEEP=y`,
  `CONFIG_PM_DEBUG=y`, `CONFIG_PM_SLEEP_DEBUG=y`, `CONFIG_CPU_IDLE=y`,
  `CONFIG_ARM_PSCI_CPUIDLE=y`, `CONFIG_QCOM_STATS=m`, `CONFIG_QCOM_PDC=y`.
- **CRITICAL safety finding — `/sys/power/mem_sleep` defaults to `s2idle [deep]`:**
  PSCI advertises `deep` (`SYSTEM_SUSPEND`), which is untested and may not wake.
  `/usr/lib/systemd/sleep.conf.d/10-omamobile.conf` MUST force
  `SuspendState=freeze`, `MemorySleepMode=s2idle`, and disable hibernation.
  Manual tests write `freeze` (never `mem`) to `/sys/power/state`.
- **Wakeup sources already registered & enabled (`[V]`):**
  - `pmic_pwrkey` (`IRQ 145`, `c400000.spmi:pmic@0:pon@1300:pwrkey`, `power/wakeup=enabled`)
  - `pm8xxx_rtc_alarm` (`IRQ 244`, `c400000.spmi:pmic@0:rtc@6100`, `power/wakeup=enabled`, `wakealarm` present)
  - `3f40000.ipa` (`IRQ 239`, `ipa`, `wakeup9`)
- **Shell wake gap spotted (`[V]`):** `omamobile-sleepd` currently matches wake
  IRQs `KEY_POWER|Power|mtk-pmic-keys`; on `asteroids` the Power button IRQ is
  `pmic_pwrkey`, so `omamobile-sleepd` (or a device wake helper) must recognize
  `pmic_pwrkey` to light the lock screen on wake.
- **CPU idle & `qcom_stats` baseline (`[V]`):**
  - `cpuidle`: `state0` (`WFI`), `state1` (`cpu-sleep-0-0`, `pc`), `state2`
    (`cpu-sleep-0-1`, `silver-rail-power-collapse`, actively used `35,445+` times).
  - `/sys/kernel/debug/qcom_stats`: `apss` (`15,160`), `modem` (`4,398`),
    `adsp` (`153`), `adsp_island` (`113`), `wpss` (`4`); `aosd=0`, `cxsd=0`,
    `ddr=0` while awake.
- **Watchdog:** `gunyah-wdt` (`/dev/watchdog0`), `RuntimeWatchdogUSec=0`
  (not armed during sleep).
- **NFC safety note:** `st54j` (`neard.service`) is active and polling on
  `/org/neard/nfc0`; stop poll loop before sleep (same precaution as `tegu` /
  `husky` ST54L).

## Gated Bring-Up Runbook

- **Gate P1 (`pm_test` dry-runs — zero hardware power-down, low risk):**
  1. Install `/usr/lib/systemd/sleep.conf.d/10-omamobile.conf` (`SuspendState=freeze`).
  2. Run `pm_test=freezer` -> `devices` -> `platform` -> `processors` -> `core`
     via `echo freeze > /sys/power/state`, streaming `/dev/kmsg` to host first.
  3. Always restore `pm_test=none` in a `trap`.
  - **Pass:** Every stage returns cleanly in ~5 s with `0` driver `.suspend`/`.resume`
    errors, display/touch/USB/Wi-Fi/5G intact.
  - **Stop:** Any driver error (`PM: dpm_run_callback ... failed`) or hang; fix
    or add a sleep hook before proceeding to Gate P2.
- **Gate P2 (First real `s2idle` via `rtcwake -d /dev/rtc0 -m freeze -s 10`, attended, medium risk):**
  1. Stop `neard` polling cleanly, blank display (`DPMS Off`), verify
     `rtc0/wakealarm` + `pm8xxx_rtc_alarm` IRQ.
  2. Run detached `s2idle` (`echo freeze > /sys/power/state`) with a `12 s` RTC
     alarm while logging to RAM/disk (`sync` first, USB drops during sleep and
     re-enumerates on wake).
  3. Verify `suspend_stats/success` increments, `pm_wakeup_irq` is `244`
     (`pm8xxx_rtc_alarm`), USB + SSH + display + touch + Wi-Fi + 5G + VoLTE
     recover cleanly, `4/4` UFS NV hashes unchanged.
  - **Recovery / Rollback:** If the phone fails to wake after 30 s, hold Power
    for ~12 s (or Volume Down + Power) to reboot Slot B cleanly (zero disk/boot
    changes made; `ramoops` captures logs if reset).
- **Gate P3 (Power-key wake, `systemctl suspend`, multi-cycle soak & standby drain, medium risk):**
  1. Verify short Power press wakes `s2idle` (`pm_wakeup_irq=145 pmic_pwrkey`)
     and lights the lock screen (`omamobile-sleepd` / `omamobile-keys`).
  2. Run `5/5` consecutive `systemctl suspend` cycles (verifying `qcom_stats`
     `aosd`/`cxsd`/`apss`/`adsp`/`modem`/`wpss`, Wi-Fi, 5G, VoLTE, touch, display).
  3. Measure **unplugged battery drain** (screen-off awake vs `s2idle` over
     3–5 minutes via `qcom-battmgr-bat` `charge_counter` / `current_now`).
- **Gate P4 (Packaging, `omamobile-sleep` integration & PR #1722):**
  Package `10-omamobile.conf`, any required `system-sleep` hooks (e.g., NFC poll
  pause, `pmic_pwrkey` wake handling), verify `tools/phone-smoke` + `4/4` NV
  hashes, and push to PR #1722.
