<!-- SPDX-License-Identifier: MIT -->
# omamobile-device-guacamole

The OnePlus 7 Pro's (`guacamole`, SM8150) device package for Omamobile.
It enables nothing by itself: units start from vendor wants links, and
each part is described in the plan it came from under
[`device/guacamole/`](../../device/guacamole/).

| Part | Installed as | What it does |
| --- | --- | --- |
| `vendor/udev/rules.d/10-omamobile-storage.rules` | `/usr/lib/udev/rules.d/` | Keeps every partition but `userdata` read-only, by the kernel's `PARTNAME` (the initramfs removes `/dev/sda`, so udev reads no partition table), and names the radio's `oem_stanvbk`/`oem_dycnvbk` for rmtfs |
| `omamobile-rmtfs.service`, `omamobile-tqftpserv.service` | system units | The modem's file services, from the shared `rmtfs` and `tqftpserv` (`>=1.3`) packages with the 7 Pro's own units and flags (`rmtfs -r -P -s`, sandboxed `tqftpserv`); each conflicts with the shared package's unit of the same service. rmtfs runs read-only (`-r`): the modem's NV writes stay in RAM, and its stop never stops the modem |
| `ModemManager.service.d/omamobile-guacamole.conf`, wants link | system | ModemManager (qcom-soc over QRTR) after rmtfs and tqftpserv |
| `libexec/omamobile-guacamole-sim-select`, `omamobile-guacamole-sim-select.service` | system | Activates the first USIM's provisioning session, which this dual-SIM modem leaves "detected" (device/hotdog/MODEM-PLAN.md (measured on the 7T Pro) R4) |
| `libexec/omamobile-guacamole-call-audio`, `omamobile-guacamole-call-audio.service` | user | Call audio on the ADSP's voice path, behind callaudiod's D-Bus interface, which omatel uses (device/hotdog/MODEM-PLAN.md (measured on the 7T Pro) V1-V4) |
| `libexec/omamobile-guacamole-modem-recovery` | | Turns the modem's remoteproc recovery off for a stop and on again at start (device/hotdog/MODEM-PLAN.md (measured on the 7T Pro) R9) |
| `gnss/qmi-loc.conf`, `geoclue/92-omamobile-guacamole.conf` | `/usr/share/omamobile/gnss/`, `/etc/geoclue/conf.d/` | omamobile-gnss's opt-in to the modem's QMI LOC engine, and GeoClue's ModemManager GPS source off (it only sees `$PQ` sentences; device/hotdog/GNSS-PLAN.md (measured on the 7T Pro)) |
| `mobile-network-modemmanager`, `call-proximity` | `/usr/share/omamobile/` | omamobile-shell's opt-ins (0.2.136): the Mobile network page and data tile through ModemManager, and the screen off at the ear in calls |
| `libexec/omamobile-guacamole-sleep`, `system-sleep/omamobile-guacamole`, `sleep.conf.d/10-omamobile.conf` | | s2idle; before a sleep, waits out modem restarts, arms the modem's IPC router wakeup and takes Wi-Fi down (device/hotdog/SUSPEND-PLAN.md (measured on the 7T Pro)) |
| `libexec/omamobile-guacamole-alert-slider`, its user unit, `72-omamobile-guacamole-keys.rules` | user | The alert slider sets feedbackd's profile (Silent, Vibrate, Ring) with an OSD (device/hotdog/KEYS-PLAN.md (measured on the 7T Pro)) |
| `libexec/omamobile-guacamole-popup`, `omamobile-guacamole-popup.service` | system | The pop-up front camera's motor: raised while the front camera streams, lowered after, on a push and on a fall (accelerometer through `ssccli`) (device/hotdog/CAMERA-PLAN.md (measured on the 7T Pro) P0-P5) |
| `libcamera/configuration.yaml`, `guacamole.toml`, `70-omamobile-dma-heap.rules` | `/usr/share/libcamera/`, `/usr/share/omacam/`, udev | GPU software ISP config, `omacam` 4-lens table (`0.6x` IMX481, `1x` IMX586, `3x` S5K3M5, front IMX471), and `/dev/dma_heap/system`-only udev rule (keeps `reserved` CMA root-only so multi-frame 12–16 MP buffers never fail with `-EBUSY`) |
| `libexec/omamobile-guacamole-sensors-*`, `omamobile-guacamole-sensors.service`, `81-omamobile-guacamole-sensors.rules` | system | hexagonrpcd for the SLPI's Sensor Core, on a read-only root built directly from the phone's dedicated `vendor_a` partition via `debugfs -c` (no `super` partition), started when the SLPI's FastRPC node appears |
| `libexec/omamobile-guacamole-sar`, `omamobile-guacamole-sar.service` | system | The SAR sensor (Semtech SX9324 through the Sensor Core, data type `sars`) as `near`/`far` in `/run/omamobile/sar/`: one QMI subscription with non-wakeup delivery, kept across SLPI restarts. Report-only by default; with `OMAMOBILE_SAR_BACKOFF=yes` in `/etc/omamobile/sar.conf`, near sets QMI SAR RF state 8 on the modem and a 14 dBm nl80211 SAR limit on Wi-Fi |
| `lib/omamobile-fp-guacamole-chroot`, `omamobile-fp-guacamole.service`, `fprintd.service.d`, `modprobe.d/omamobile-fp-guacamole.conf`, `etc/pam.d/omarchy-lock-fingerprint` | system | The optical fingerprint sensor through the stock trusted app (device/hotdog/FINGERPRINT-PLAN.md (measured on the 7T Pro)); the bionic programs come from `device/hotdog/fingerprint/` (`prebuilt/`, gitignored), and the owner's own files are never packaged. RPMB is off as packaged: the owner's `omamobile-fp-guacamole-chroot rpmb allow` turns the module option and the consent file on together, from the next boot (device/hotdog/FINGERPRINT-PLAN.md (measured on the 7T Pro) F7) |
| `bin/omamobile-guacamole-bt-addr`, its unit | system | A stable, locally administered Bluetooth address derived from the SoC serial, which it never exposes |
| `ucm2/`, `wireplumber/51-omamobile-guacamole-audio.conf` | ALSA, WirePlumber | The speakers' and microphones' UCM profile, and the sound card's sample format (S16LE: the ADSP misreads 24-bit samples) |
| `NetworkManager/conf.d/10-omamobile-usb.conf`, `network/20-usb-gadget.network` | | USB networking to the laptop (172.16.42.1) |
| `logind.conf.d`, `system.conf.d/10-omamobile-reboot-watchdog.conf` | | The power key, and the reboot watchdog |
| `vendor/omamobile/shell-env.d/50-guacamole-gpu.conf`, `vendor/systemd/user/wayland-wm@hyprland.desktop.service.d/50-guacamole-gpu.conf` | `/usr/lib/omamobile/shell-env.d/`, `/usr/lib/systemd/user/wayland-wm@hyprland.desktop.service.d/` | `FD_MESA_DEBUG=sysmem` for the Omarchy shell and Hyprland compositor: through GMEM the Adreno 640 faulted (`source=CCU`), causing Qt to lose the shell's GL context and `msm` hangcheck recovery to abort Hyprland into `--safe-mode` (`CHyprOpenGLImpl::begin()`). Shell file read by `omamobile-omarchy` 0.1.50's launcher patch 0034 |
| `vendor/environment.d/40-omamobile-fp-guacamole.conf` | `/usr/lib/environment.d/` | Where the shell and onboarding find this phone's fingerprint runner and image (`OMAMOBILE_FP_RUNNER`, `OMAMOBILE_FP_IMAGE`). Without them the shell looks for the Pixels' runner, and when the bridge starts after the shell it never reads the bridge's state: no glyph and no white disc, so the optical sensor sees an unlit finger |
| `etc/omamobile-mirrorlist` | `/etc/pacman.d/` | Where pacman gets `[omamobile]`: the phone's own repository (`local`) until this port's packages are published; the published Mesa has no Adreno driver |
| `/etc/systemd/system/systemd-firstboot.service` → `/dev/null` | | systemd-firstboot would prompt on the panel console, which has no keyboard; omamobile-firstboot sets the same things |

## What needs a kernel that isn't merged yet

This package configures drivers from linux-omamobile pull requests that are
still in review, and from the SM8150 OnePlus 7-series kernel branches
([paulofilip3/linux-omamobile `omamobile-guacamole`](https://github.com/paulofilip3/linux-omamobile/tree/omamobile-guacamole),
built on [johannSo/linux-omarchy-mobile](https://github.com/johannSo/linux-omarchy-mobile)
`omamobile-hotdog-pr/01-board` through `19-voice`) that are not merged into
`linux-omamobile` yet. On a kernel without them the part below does nothing:
its unit's condition or device node is missing, or the module it names doesn't
exist. Nothing in the package fails the boot for want of one.

| Kernel part | Where it is (2026-11-25) | What in this package is inert without it |
| --- | --- | --- |
| The board, UFS, USB, the remote processors (ADSP, CDSP, modem), the RPMh read fix | [linux-omamobile#282](https://github.com/omamobile/linux-omamobile/pull/282), in review | everything: the descriptor's DTB is in no published kernel, so nothing here boots before it merges |
| QRTR's local-service announcement | [#284](https://github.com/omamobile/linux-omamobile/pull/284), approved | the modem's services after a remote processor restart (device/hotdog/MODEM-PLAN.md (measured on the 7T Pro)) |
| Wakeup on glink channel data | [#285](https://github.com/omamobile/linux-omamobile/pull/285), in review | waking from sleep for a call or SMS: the sleep hook arms the modem's IPC router channel, whose wakeup file only this patch creates |
| `qcom_qseecom_compat` | [#283](https://github.com/omamobile/linux-omamobile/pull/283), in review; to come back built only for this phone, off by default | the fingerprint: `omamobile-fp-guacamole.service`, its modprobe options, the lock screen's PAM file |
| The Samsung DSC panel driver, display and GPU | fork `03-display` | the panel's own driver and brightness; the GPU, and with it `shell-env.d/50-guacamole-gpu.conf` (the phone runs on the bootloader's framebuffer) |
| `goodix-fp` for this phone (also used by the Pixel 7 Pro and 9a; its paths stay unchanged) | fork `04-fingerprint` | the fingerprint, as above |
| The volume keys and the alert slider | fork `05-keys` | `omamobile-guacamole-alert-slider` and `72-omamobile-guacamole-keys.rules` |
| AW8695/AW8697 haptics | fork `06-haptics` | vibration (feedbackd) |
| s6sy761's ear detection | fork `07-touch` | the shell's screen off at the ear (`call-proximity`) |
| WCN399x board ID, ath10k fixes | fork `08-bluetooth`, `09-wifi` | Bluetooth (`omamobile-guacamole-bt-addr`) and Wi-Fi |
| OnePlus project info (the RF test cable state the modem reads from SMEM) | fork `12-modem` | nothing is inert, but without it the modem assumes cables in its RF test connectors (device/hotdog/MODEM-PLAN.md (measured on the 7T Pro)) |
| The SLPI and a fastrpc fix | fork `13-sensors` | `omamobile-guacamole-sensors` and its udev rule, and `omamobile-guacamole-sar` |
| SM8150 CAMSS, the sensor and lens drivers (`sony-fwtable` for the IMX481 and IMX586) | fork `14-camss`, `15-camera` | the cameras (`libcamera/configuration.yaml`, the DMA heap rule) and the pop-up camera's motor (`omamobile-guacamole-popup`) |
| The PM8150B charger | fork `16-power` | charging |
| The SM8150 sound card, TFA9872, WCD9340 | fork `17-audio` | the speakers' and microphones' UCM profile and WirePlumber file |
| IPA v4.1 | fork `18-ipa` | mobile data through ModemManager |
| The q6voice series (marked "hack!") | fork `19-voice` | call audio (`omamobile-guacamole-call-audio`) |

The kernel pull requests open one at a time, each once the one before has
landed ([linux-omamobile#282](https://github.com/omamobile/linux-omamobile/pull/282)
lists the order).

Nothing is compiled here: rmtfs and tqftpserv come from their shared
packages. `test/all` checks that the scripts parse, every wants link has
its unit, the modem services never run read-write, and the staged install.
