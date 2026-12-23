<!-- SPDX-License-Identifier: MIT -->
# OnePlus 7 Pro (guacamole): first boot of Omamobile

**Status (2026-12-07): running natively from `boot_a` on a OnePlus 7 Pro
(`GM1913`, EU/EEA, SM8150, 8 GB RAM, 256 GB UFS), with stock `dtbo_a`
untouched.** Display (`1440x3120@90Hz`), Adreno 640 GPU (Mesa Freedreno,
`FD_MESA_DEBUG=sysmem`), S6SY761 touchscreen, power/volume keys, alert slider,
AW8697 haptics, Wi-Fi (`WCN3990`, `ath10k_snoc`), Bluetooth (`WCN3998`,
`omamobile-guacamole-bt-addr`), battery/charging (`bq27411` + `pm8150b-charger`),
stereo speakers + microphones + ADSP `VoiceMMode1`, rear dual-LED torch, all
four cameras (IMX586 48 MP main, S5K3M5 8 MP telephoto, IMX481 16 MP ultrawide,
IMX471 16 MP pop-up front + stepper motor daemon), ModemManager + IPA
(`qrtr0`, `rmnet_ipa0`, `rmtfs -r -P -s`, `tqftpserv`), and SLPI sensors +
Semtech SX9324 SAR (`hexagonrpcd` from dedicated `vendor_a`, no `super`
partition) are verified on hardware. Results are recorded under
[Results](#results).

This port builds directly on the OnePlus 7T Pro (`hotdog`, SM8150) port
([#931](https://github.com/omamobile/omamobile/pull/931),
[linux-omamobile#282](https://github.com/omamobile/linux-omamobile/pull/282),
merged, `johannSo/linux-omarchy-mobile` `omamobile-hotdog-pr/01-board` through
`19-voice` + `10-qrtr` + `11-glink`) and the shared Qualcomm packages
([#1215](https://github.com/omamobile/omamobile/pull/1215), merged). The
companion kernel branch with the `guacamole` bindings and board DTS
(`d4ed3ead8`, `00dbf4ae4`) is published at
[paulofilip3/linux-omamobile `omamobile-guacamole`](https://github.com/paulofilip3/linux-omamobile/tree/omamobile-guacamole),
and the base board DTS PR is open at
[linux-omamobile#453](https://github.com/omamobile/linux-omamobile/pull/453)
on top of `linux-omamobile#282` (`sm8150-oneplus-common.dtsi`).

## 1. How guacamole differs from hotdog (and Pixel)

| | OnePlus 7T Pro (`hotdog`) | OnePlus 7 Pro (`guacamole`) |
| --- | --- | --- |
| SoC | SM8150+ (Snapdragon 855+, 2.96 GHz prime) | SM8150 (Snapdragon 855, 2.84 GHz prime), Adreno 640 |
| Bootloader base | OxygenOS 10 | OxygenOS 11 (`GM1913_21_211210` rollback required to unlock bootloader — OxygenOS 12 blocks `fastboot oem unlock`) |
| `dtbo_a` | Erased (`fastboot erase dtbo_a`) | **Untouched**: [`overlays/abl-exact-dtb.dtso`](overlays/abl-exact-dtb.dtso) satisfies OOS 11 ABL's exact-DTB match mask (`0xd0540006`: foundry `qcom,msm-id`, `qcom,board-id`, `oem,project-id`, `oem,hw-id`, `qcom,pmic-id`), so ABL skips applying stock's Android `dtbo_a` (`androidboot.dtb_idx=0`, no `dtbo_idx`) |
| Dynamic partitions | `super` partition holding `vendor_a` | **Classic A/B — no `super` partition**: dedicated `vendor_a` (`sde16`), `modem_a` (`sde4`), `bluetooth_a` (`sde5`), `dsp_a` (`sde9`), `boot_a` (`sde11`), `dtbo_a` (`sde18`), `userdata` (`sda19`) |
| SLPI sensors root | Reads `vendor_a` via read-only `losetup` into `super` | `omamobile-guacamole-sensors-root` reads `vendor_a` directly via `debugfs -c` (read-only, no `losetup`) |
| Battery capacity | 4085 mAh | 4000 mAh (`3900000` uAh nominal / `3940000` uAh design) |
| Slots | Slot B only for project tools (`#931` decision) | Slot B only for project tools (`#1316` decision; nothing flashes `boot_a`; initial hand flash of `boot_a` accepted as recorded) |

**OOS 11 ABL exact-DTB match (`abl-exact-dtb.dtso`).**
Stock OxygenOS 11 `boot.img` carries generic SoC DTBs (`qcom,board-id = <0 0>`)
and relies on `dtbo_a` (58 overlays, e.g. `MTP 18821 18831 21 22` with
`oem,project-id = <0x4985 0x498f>`, `oem,hw-id = <0x15 0x16>`). When a mainline
DTB lacks exact-match properties, ABL tries to overlay stock's downstream Android
`dtbo_a` onto it, fails in `ufdt_apply_overlay`, and returns to fastboot without
resetting TrustZone (causing subsequent `fastboot boot` commands in the same
fastboot session to fail with `Load Error` until `fastboot reboot bootloader`).
Supplying the exact-match root properties via `overlays/abl-exact-dtb.dtso`
triggers ABL's `Exact DTB match found. DTBO search is not required` path, so
stock `dtbo_a` never needs to be erased and the upstream kernel DTS remains
schema-clean.

**Slots and storage guard.**
- On `main`, [`device.conf`](device.conf) stays gated at `BOOT_METHOD=ram-only`
  (`BOOT_IMAGES=""`, `UFS_RW=""`) until `qcom-abl-v2`
  ([#1102](https://github.com/omamobile/omamobile/pull/1102)) merges. The live
  images tested below were packed on top of `#1102` with
  `BOOT_METHOD=qcom-abl-v2`, `BOOT_IMAGES=boot`, and `UFS_RW=userdata`.
- `UFS_RW=userdata`: the initramfs removes `/dev/sda` and marks all 115 other
  partitions across `sda`-`sdf` read-only (`ro=1`). Linux writes no boot
  partition (`bin/omamobile flash`, `push`, and `fastboot` refuse
  `BOOT_METHOD=qcom-abl-v2`).
- `NV_PARTS` in [`device.conf`](device.conf) lists all 13 calibration/EFS
  partitions (`modemst1`, `modemst2`, `fsg`, `fsc`, `oem_stanvbk`,
  `oem_dycnvbk`, `mdm_oem_stanvbk`, `mdm_oem_dycnvbk`, `mdm1m9kefs1..3`,
  `mdm1m9kefsc`, `persist`) plus `NV_BACKUP_EXTRA="param devinfo"` for
  `tools/nv-backup -d guacamole`.
- `rmtfs` runs read-only (`-r -P -s`), `tqftpserv>=1.3` runs sandboxed to
  `/var/lib/tqftpserv`, and `omamobile-guacamole-sar` defaults to report-only
  (`OMAMOBILE_SAR_BACKOFF=yes` in `/etc/omamobile/sar.conf` to opt in).
- **Project slot rule (`#1316` decision):** project tools write slot B only,
  and nothing flashes `boot_a`. Never switch slots (`--set-active`, `qbootctl`)
  or write `sde` GPT attributes from Linux. The one-time hand flash of `boot_a`
  recorded under H4 below was accepted as recorded. Live `fastboot getvar all`
  on 2026-12-21 (after multiple native `boot_a` boots since H4) reported:
  - **Slot A:** `current-slot: a`, `slot-retry-count:a: 7`,
    `slot-unbootable:a: no`, `slot-successful:a: no`. Holds the H4 Omamobile
    `boot_a` image; stock OxygenOS 11 (`GM1913_21_211210`) `dtbo_a`,
    `system_a`, `vendor_a`, `modem_a`, and all other slot-A partitions remain
    untouched.
  - **Slot B:** `slot-retry-count:b: 6`, `slot-unbootable:b: no`,
    `slot-successful:b: yes`. Untouched throughout this port; retains the
    marked-successful stock OxygenOS build present before the OOS 11 rollback.
  - **When tries run out:** on Qualcomm A/B ABL, once an unmarked slot's retry
    count reaches `0` without `slot-successful: yes`, ABL marks that slot
    unbootable and falls back to the other bootable slot (slot B). (On this
    unit's OOS 11 ABL, `slot-retry-count:a` was still `7` on 2026-12-21, not
    decremented across the boots recorded so far.)
  - **Returning to a marked stock slot A:** flash the off-repo verified stock
    OxygenOS 11 boot image (`fastboot flash boot_a stock-oos11-boot.img`, no
    `dtbo_a` restore needed) and boot stock OxygenOS 11 once (with a `userdata`
    wipe/factory reset if Android refuses the Arch ext4 `userdata`) so
    Android's `bootctrl` HAL sets `slot-successful:a: yes` again.

## 2. Recovery by the buttons

- **Forced hardware reset / Fastboot:** unplug the USB cable, hold **Power +
  Volume Up** (~10–15 s, Qualcomm PM8150 `KPDPWR + RESIN` reset) until the
  screen goes black, then hold **Volume Up + Volume Down + Power** until
  **Fastboot Mode** appears, then reconnect USB.
- **Rollback to stock OxygenOS 11:** from fastboot, flash the verified stock
  `boot_a` copy saved off-repo (`fastboot flash boot_a stock-oos11-boot.img`).
  Because `dtbo_a` was never erased, no `dtbo_a` restore is needed.

## 3. Build and install runbook

Build (host, no phone):

```sh
export DEVICE=guacamole KERNEL_DIR=/path/to/linux KERNEL_OUT=/path/to/out-guacamole
bin/omamobile kernel && bin/omamobile modules && bin/omamobile initramfs
CMDLINE_APPEND=omamobile.initramfs bin/omamobile images   # H1 RAM-only test image
tools/fetch-published out/guacamole/published
rm -f out/guacamole/published/{mesa,vulkan-panfrost,vulkan-mesa-implicit-layers}-*
tools/build-packages --local guacamole --import out/guacamole/published \
  packages/qrtr packages/pd-mapper packages/rmtfs packages/tqftpserv \
  packages/hexagonrpc packages/modemmanager packages/omamobile-device-guacamole
tools/build-rootfs --local guacamole --allow-missing "mesa vulkan-panfrost vulkan-mesa-implicit-layers"
```

Firmware is extracted off-repo from the owner's own OxygenOS 11 partitions
(`modem_a`, `bluetooth_a`, `dsp_a`, `vendor_a`) — PIL-squashed `*.mbn` + `*.jsn`
+ `modem_pr/` under `qcom/sm8150/oneplus/guacamole/`, Adreno `a630_sqe.fw` /
`a630_gmu.bin` / `a640_gmu.bin` under `qcom/`, `crbtfw21.tlv` + `crnv21.*` under
`qca/`, and `ath10k/WCN3990/hw1.0/{board-2.bin,firmware-5.bin}` (packing the
unit's `bdwlan.b*` entries with `variant=oneplus_guacamole`). Camera tables
(`imx586-main.bin`, `imx481-wide.bin`) are extracted from `vendor_a` with
`tools/hotdog-camera-tables` (from [#931](https://github.com/omamobile/omamobile/pull/931)).

- **H0:** `fastboot getvar all` (`product:msmnile`, `unlocked:yes`, `current-slot:a`, `slot-successful:a:yes`).
- **H1:** `fastboot boot` the `omamobile.initramfs` image; verify `ufs-ro`
  (115/116 partitions read-only, only `sda19` `userdata` writable, `/dev/sda`
  removed) and take SHA-256-verified read-only backups of `persist`, `param`,
  `devinfo`, `modemst1`, `modemst2`, `fsg`, `fsc`, `mdm1m9kefs*`,
  `oem_stanvbk`, `oem_dycnvbk`, `mdm_oem_*`, and `sde` GPT off-repo.
- **H2:** `device/guacamole/prepare-userdata`, convert to sparse (`img2simg`),
  `fastboot flash userdata`, delete the temporary userdata image.
- **H3:** `fastboot boot` the Arch image (without `omamobile.initramfs`);
  verify root resize, `omamobile-firstboot`, Hyprland/Omarchy lock screen, and
  `tools/phone-smoke`.
- **H4:** `fastboot flash boot_a` only an image that passed H3; verify native
  boot (`androidboot.mode=normal`), SHA-256 readback of `/dev/sde11`, and
  `tools/phone-smoke`.

## Results

**2026-12-07, H0 (OxygenOS 11 rollback + unlock):**
OxygenOS 12 (`GM1913_11_H.40`) refused `fastboot oem unlock` ("Device cannot be
unlocked for technical reason"). Rolled back to official EU OxygenOS 11
(`GM1913_21_211210`), unlocked cleanly; fastboot reported `product: msmnile`,
`unlocked: yes`, `current-slot: a`, `slot-successful:a: yes`,
`slot-retry-count:a: 7`. Pass.

**2026-12-07, H1 (RAM boot, initramfs, `7.3.0-rc6-omamobile-push1-g24c711dab870-dirty`):**
- First try without `abl-exact-dtb`: ABL accepted the header-v2 image
  (`Booting OKAY`) and bounced back to fastboot after `ufdt_apply_overlay`
  failed against stock `dtbo_a`; TrustZone's milestone call prevented a second
  `fastboot boot` until `fastboot reboot bootloader`.
- Second try with `overlays/abl-exact-dtb.dtso`: **pass** with `dtbo_a`
  untouched. `androidboot.dtb_idx=0` (no `dtbo_idx`), Linux console on the
  1440x3120 AMOLED panel (`backlight 1023/1023`), USB CDC-NCM gadget
  (`1d6b:0104`) + SSH up in seconds, `rpmh 18200000.rsc: RSC v1.7: reads disabled`,
  `ufshcd-qcom`: ICE v3.1.79. Guard: 116 partitions, only `sda19` (`userdata`)
  writable (`ro=0`), all 115 others `ro=1`, `/dev/sda` removed. All 15 unique
  EFS/calibration partitions and `sde` GPT backed up off-repo and SHA-256
  verified against the live phone.

**2026-12-07, H2 + H3 (base `abl-exact-dtb` image, `7.3.0-rc6-omamobile-push1-g24c711dab870-dirty`):**
`fastboot flash userdata` (12 sparse chunks, 287.9 s, temporary image deleted).
RAM-booted into Arch Linux ARM: root grown to 224 GB (213 GB free),
`omamobile-firstboot` finished cleanly, **0 failed system units and 0 failed
user units**, Hyprland + Omarchy lock screen up at `1440x3120@90.00Hz` with
`FD_MESA_DEBUG=sysmem`. All 4 remoteprocs (`slpi`, `modem`, `cdsp`, `adsp`)
running. Wi-Fi scanned 24 APs (`ath10k_snoc`), Bluetooth `hci0` powered on with
locally administered address, ModemManager saw `qrtr0` + `rmnet_ipa0`
(`sim-missing`, no SIM installed), stereo speakers UCM loaded, SLPI sensors live
(`ssccli` accelerometer, ambient light, magnetometer/compass, and Semtech
SX9324 SAR reading `far`). All 14 EFS/persist partitions verified bit-for-bit
unchanged against the H1 backup (only `param` changed for ABL's boot counter).

**2026-12-07, H3 + H4 (full camera/mic/torch/popup/voice build, `7.3.0-rc6-omamobile-push1-g24c711dab870-dirty`):**
Rebuilt kernel/modules with `kernel-camera.config` + `kernel-voice.config`
(1,805 modules) and packed `abl-exact-dtb` + `mic`, `torch`, `popup`, `voice`,
`camera`, `camera-main`, `camera-af` overlays.
- First RAM boot after a warm `systemctl reboot --reboot-argument=bootloader`
  hit a UFS PHY calibration timeout (`qcom-qmp-ufs-phy 1d87000.phy: phy
  initialization timed-out`) inside `ufshcd_async_scan`, staying safely in
  initramfs; recovered via cold button-fastboot.
- Second RAM boot from cold fastboot: **pass**. `white:torch`, `pwmchip0`,
  `omamobile-guacamole-popup.service`, `Built-in Audio Voice microphone`,
  `VoiceMMode1`, 16 video / 4 media nodes, and all 4 cameras in `cam -l`
  (IMX586, S5K3M5, IMX481, IMX471) active with 0 failed units.
- **H4 (`fastboot flash boot_a`):** flashed the exact H3-verified image
  (`1.52 s`, `slot-successful:a: yes -> no`, `slot-retry-count:a: 7`). Native
  standalone boot succeeded (`androidboot.mode=normal`, `slot_suffix=_a`,
  `dtb_idx=0`, `dtbo_a` untouched), `/dev/sde11` readback SHA-256 matched
  bit-for-bit, 0 failed units, all 4 remoteprocs running.

**2026-12-07, live camera verification (`libcamera 0.7.2-4.24` from #934 + `system` DMA-BUF heap + `guacamole.toml`):**
- With published `libcamera 0.7.2-4.23` (lacking #934's `0058` sensor helpers),
  `IPASoft` failed to create sensor helpers for all four sensors and pinned
  auto-exposure to minimum (`14-35 us`, `AnalogueGain 0.0`), yielding flat dark
  grey frames. Installing `libcamera 0.7.2-4.24` (with #934 patch `0058`)
  restored AE, AWB, 10-bit black-level subtraction (`4096`), and contrast AF
  across all four cameras.
- With `70-omamobile-dma-heap.rules` exposing `reserved` (384 MiB contiguous
  CMA), `libcamera` selected `/dev/dma_heap/reserved` first and failed with
  `-EBUSY` (`EINVAL` in `omacam`) on multi-frame 12-16 MP allocations once CMA
  fragmented. Restricting user access to `/dev/dma_heap/system` only and
  staging `guacamole.toml` fixed all three rear cameras as an unprivileged
  user: IMX586 `1x` (`1992x1500` preview @ 60+ fps, `3992x3000` still @ 30 fps),
  IMX481 `0.6x` (`4648x3496` @ 30 fps), S5K3M5 `3x` (`4200x3120` @ 30 fps), and
  IMX471 front pop-up (`1920x1088` @ 58 fps, mainline driver's single cropped
  mode).

### `tools/phone-smoke` (2026-12-07, native `boot_a` boot, `omamobile-device-guacamole 0.1.30-1`)

Verbatim output of `tools/phone-smoke` from the pre-split `0.1.30-1` package
build (before the `0.1.0`/`0.1.1`/`0.1.2` packaging delta: report-only SAR
default, `tqftpserv>=1.3` sandbox, `system`-only DMA-BUF heap rule,
`guacamole.toml`, and `mdm1m9kefs1..3` udev NV rule):

```markdown
### phone-smoke: guacamole

Kernel `7.3.0-rc6-omamobile-push1-g24c711dab870-dirty`, tools at `719efa15`, 2026-12-07T16:05Z.

| Check | Result | Detail |
| --- | --- | --- |
| boot (required) | not ok | kernel 7.3.0-rc6-omamobile-push1-g24c711dab870-dirty on slot a: our builds boot from slot b |
| storage guard (required) | ok | 116 partitions; only userdata and slot a's boot images writable |
| root (required) | ok | ext4 on userdata, 213G free |
| kernel health (required) | ok | no oops or BUG; 0 WARN, 56 error lines in dmesg (1 known, 55 new) |
| new dmesg errors | not ok | arm-smmu N: Unhandled context fault: fsr=N, iova=N, fsynr=N, cbfrsynra=N, cb=N x10; arm-smmu N: N = N [N=N PNU PLVL=N] x10; arm-smmu N: FSR = N [Format=N TF], SID=N x10 |
| systemd units | ok | none failed |
| first boot units | not ok | failed on the first boot: omamobile-rmtfs.service |
| USB gadget (required) | ok | bound to a600000.usb |
| display | ok | card1-DSI-1 connected, 1440x3120 |
| GPU | ok | render node on msm_dpu |
| session (required) | ok | Hyprland and the Omarchy shell running |
| lock | ok | PAM file present, the shell can lock (passwordPam true, locked false) |
| touch | ok | s6sy761 |
| buttons | ok | Volume keys |
| Wi-Fi | ok | wlan0 on ath10k_snoc, link down |
| Bluetooth | ok | hci0, powered true |
| battery | ok | 62% Charging, 28 °C |
| sound cards | ok | Pro |
| sensors | ok | AmbientLight Proximity |
| cameras | ok | 4 listed by libcamera |
| thermal | ok | hottest zone 42 °C |

Packages: hyprland 0.57.0-3.5, libcamera 0.7.2-4.23, mesa 1:26.3.1-3, omacam 0.3.3-1, omamessages 0.2.2-1, omamobile-apps 0.2.4-1, omamobile-device-guacamole 0.1.30-1, omamobile-firstboot 0.1.9-1, omamobile-install-link 0.1.1-1, omamobile-keyring 20261026-1, omamobile-mirror 0.1.2-1, omamobile-omarchy 0.1.60-1, omamobile-owl-widgets 0.1.3-1, omamobile-settings 0.1.4-1, omamobile-shell 0.2.171-1, omamobile-voice 0.1.1-1, omaphone 0.2.3-1, omarchy 4.5.0-3, omatel-agent 0.2.4-2, quickshell 0.3.2.r7.g2b4501a-15
```

Note: `systemd units` on this boot had 0 failed units. Checking the first-boot
journal (`journalctl -b -4 -u omamobile-rmtfs.service`) confirmed that
`omamobile-rmtfs.service` ran cleanly for 1h 07m 51s and only entered `failed`
at shutdown (`Dec 07 13:47:57`, `Main process exited, code=killed,
status=9/KILL`, `Failed with result 'signal'`) because the unit intentionally
uses `KillSignal=SIGKILL` so `rmtfs -s` leaves the modem running across
shutdown without triggering a crash dump.

## Open items

- SIM/cellular call, SMS, and mobile data testing with a physical SIM card
  inserted (ModemManager + `qrtr0` + `rmnet_ipa0` + `VoiceMMode1` already
  probe cleanly).
- Optical fingerprint chroot (`omamobile-fp-guacamole-chroot`) testing with
  NDK-built bridge binaries (`device/hotdog/fingerprint/`).
- Investigating the warm-reboot UFS PHY calibration timeout seen once after a
  software reboot to bootloader, and the `arm-smmu` context faults logged during
  the full-overlay boot.
- Rebasing onto the shared OnePlus SM8150 device package once `#1102` and `#931`
  merge (per the `#1316` one-package decision).
