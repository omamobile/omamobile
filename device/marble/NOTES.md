<!-- SPDX-License-Identifier: MIT -->
# Xiaomi POCO F5 (`marble`, SM7475) — Hardware Bring-Up Notes

> **Slot A warning — read before touching this phone:**
> - On the reference phone's permanent install (2026-12-27), **Omamobile ran from slot A (`boot_a`)**, not slot B.
> - **There is no stock Android system left on the phone to fall back to** once `boot_a` is overwritten: on retail units whose inactive slot B carries mismatched OTA firmware (25 of 32 paired A/B partitions differed initially on this unit), switching active slots (`fastboot --set-active=b`) is forbidden.
> - **This phone is not in the Omamobile installer:** `device.conf` stays `BOOT_METHOD=ram-only` and `omamobile-device-marble` is listed in `NAMED_ONLY` until the slot strategy is resolved with the maintainers.
> - **Way back to stock:** either re-flash the owner's verified off-device backup of stock `boot_a` (and reformat `userdata`), or run Xiaomi's official EEA fastboot package `OS3.0.4.0.VMREUXM` `flash_all.sh` (never `flash_all_lock.sh`). The owner ran `flash_all.sh` on 2027-01-02 and confirmed it recovers cleanly to stock slot A; note that `flash_all.sh` **rewrites the bootloader and firmware partitions (`*_ab`) and erases `userdata`**.
> - **2027-01-02 test status:** following maintainer guidance not to rewrite `boot_a` or change slots yet, the packaged `omamobile-device-marble 0.1.0-1` verification below ran RAM-only (`fastboot boot`) on top of `userdata`, leaving `boot_a`, `boot_b`, and the active slot untouched.

Kernel tree: [kratos2077/linux-marble `marble-omamobile`](https://github.com/kratos2077/linux-marble/tree/marble-omamobile) (branched from `iLtanaka/linux-marble` `marble-7.3`).

Newest entries first. `[V]` = verified directly on the retail POCO F5 Global (`23049PCD8G`, 12 GB RAM / 256 GB UFS 3.1, Visionox M16T `36_0d_0b` panel); `[I]` = inferred, still to check.

---

## 2027-01-02 — Clean `omamobile-device-marble 0.1.0-1` package install, Wi-Fi udev fix, and post-`flash_all.sh` slot audit (`7.3.7+ #25`, RAM-boot)

- [V] **Fastboot `slot-` state & A/B parity after owner ran Xiaomi's `flash_all.sh` (`OS3.0.4.0.VMREUXM`, followed by a recovery/GSI test):**
  - Read-only `fastboot getvar all` slot lines (no `boot_a` write, no `--set-active`):
    ```text
    current-slot:a
    slot-count:2
    slot-successful:a:yes
    slot-unbootable:a:no
    slot-retry-count:a:6
    slot-successful:b:no
    slot-unbootable:b:no
    slot-retry-count:b:7
    ```
  - Read-only SHA-256 comparison of all 32 paired `*_a`/`*_b` partitions from inside the storage-guarded RAM boot showed **28/32 identical** (the entire Qualcomm boot chain `xbl`, `xbl_config`, `abl`, `uefi`, `tz`, `hyp`, `aop`, `keymaster`, `devcfg`, `shrm`, `featenabler`, `uefisecapp`, `bluetooth`, `dsp`, `qupfw`, `cpucp`, `vendor_boot`, `boot` now matches across A and B because `flash_all.sh` flashes `*_ab`); only `dtbo`, `modem`, `recovery`, and `vbmeta` differed.
- [V] **Built and installed `omamobile-device-marble 0.1.0-1` natively on-device (RAM-booted, zero hand-copied files):**
  - Removed all pre-existing unowned hand-copied files (including `/usr/bin/omamobile-bt-addr`, `/usr/bin/omamobile-setup-system`, `/usr/bin/reboot-to`, `/usr/local/bin/reboot`, and manual unit symlinks).
  - Built and installed `qrtr 1.2-1`, `pd-mapper 1.1-2`, `hexagonrpc 0.5.0.r20260824.g598b591-1`, `iio-sensor-proxy 3.9-1` (`libssc 0.4.4-1`), `libcamera-tools 0.7.2-4.23`, and `omamobile-device-marble 0.1.0-1` via `makepkg` + `pacman -U` (zero file conflicts, no `--overwrite`), and copied `omacam-lenses.toml` as the regular user per `README.md`.
  - **Caught and fixed a fresh-install Wi-Fi MAC race:** `80-omamobile-wlan-mac.rules` with `ACTION=="add"` + `ENV{SYSTEMD_WANTS}` lost `SYSTEMD_WANTS` when `80-net-setup-link.rules` renamed `wlan0` → `wlp1s0` (which emits an `ACTION=="move"` uevent), leaving `wlp1s0` at `00:00:00:00:00:00`. Switched to synchronous `RUN+="/usr/lib/omamobile/omamobile-wlan-mac $name"` (matching `omamobile-device-cheetah`), dropped the unused `omamobile-wlan-mac@.service`, and replaced `python3` MAC generation in `omamobile-wlan-mac` with `od -An -tx1 -N6 /dev/urandom`.
  - Rebooted cleanly via packaged `/usr/bin/reboot-to bootloader` + `fastboot boot boot-marble-g5-final.img`:
    - `pacman -Q omamobile-device-marble` → `omamobile-device-marble 0.1.0-1`
    - `systemctl --failed` → `0 loaded units listed.` (`systemctl is-system-running` = `running`)
    - Verified `wlp1s0` received a valid locally-administered MAC before NetworkManager started with zero `wpa_supplicant` `EADDRNOTAVAIL` errors, `omamobile-bt-addr@hci0.service` ran from `/usr/lib/omamobile/omamobile-bt-addr` (`hci0` powered), and `pd-mapper`, `hexagonrpcd-sdsp`, `iio-sensor-proxy`, `marble-panel-on` are all `active`.
  - Fresh `tools/phone-smoke` (`exit=0`) with `omamobile-device-marble 0.1.0-1` installed:

```markdown
### phone-smoke: marble

Kernel `7.3.7+`, tools at `5bf1e01`, 2027-01-02T03:11Z.

| Check | Result | Detail |
| --- | --- | --- |
| boot (required) | skip | kernel 7.3.7+, no slot in bootconfig or on the command line |
| storage guard (required) | ok | 128 partitions; only userdata writable |
| root (required) | ok | ext4 on userdata, 208G free |
| kernel health (required) | ok | no oops or BUG; 3 WARN, 22 error lines in dmesg (2 known, 20 new) |
| new dmesg errors | not ok | qcom,apr N:N: GPR: Port(N) is not registered x10; Bluetooth: N: QCA Failed to request file: qca/N (N) x4; va_macro N: qcom,dmic-sample-rate dt entry missing x1 |
| systemd units | ok | none failed |
| first boot units | not ok | failed on the first boot: man-db.service |
| USB gadget (required) | ok | bound to a600000.usb |
| display | ok | card1-DSI-1 connected, 1080x2400 |
| GPU | ok | render node on msm_dpu |
| session (required) | ok | Hyprland and the Omarchy shell running |
| lock | ok | PAM file present, the shell can lock (passwordPam true, locked false) |
| touch | ok | Goodix Berlin Capacitive TouchScreen |
| buttons | ok | gpio-keys |
| Wi-Fi | ok | wlp1s0 on ath11k_pci, link down |
| Bluetooth | ok | hci0, powered true |
| battery | ok | 43% Charging, 29 °C |
| sound cards | ok | SM8475XiaomiMar |
| sensors | ok | Accelerometer AmbientLight Proximity |
| cameras | ok | 2 listed by libcamera |
| thermal | ok | hottest zone 40 °C |

Packages: hyprland 0.57.2-5, libcamera 0.7.2-4.23, mesa 1:26.3.3-1, omacam 0.3.3-1, omamessages 0.2.2-1, omamobile-apps 0.2.4-1, omamobile-device-marble 0.1.0-1, omamobile-firstboot 0.1.9-1, omamobile-keyring 20261026-1, omamobile-mirror 0.1.2-1, omamobile-omarchy 0.1.66-1, omamobile-owl-widgets 0.1.3-1, omamobile-settings 0.1.5-1, omamobile-shell 0.2.181-1, omamobile-voice 0.1.1-1, omaphone 0.2.3-1, omarchy 4.5.0-3, omatel-agent 0.2.4-2, quickshell 0.3.2.r7.g2b4501a-15
```

---

## 2026-12-27 — Permanent `boot_a` cold boot, cameras (`libcamera 0.7.2-4.26`), haptics, torch, SLPI sensors, and USB replug (`7.3.7+ #25`)

- [V] **Flashed `boot_a` (Slot A, bootloader kept unlocked) and verified cold autonomous boot (`7.3.7+ #25`):**
  - `fastboot flash boot_a` of the RAM-verified image (`boot-marble-g5-final.img`, `73 MiB`, SHA-256 `a1368d85c4f3f979ee1d831a0b350e893e46862287e1132118839fc1182b2dbe`), followed by autonomous `fastboot reboot`.
  - Cold boot reaches SSH over USB NCM in 5 s, `systemctl is-system-running` = `running`, `0` failed units.
  - Note: the 2026-12-27 smoke report below was captured before packaging `omamobile-device-marble` (see the 2027-01-02 entry above for the packaged `omamobile-device-marble 0.1.0-1` report).
  - `tools/phone-smoke` passed (`exit=0`) on the flashed autonomous boot:

```markdown
### phone-smoke: marble

Kernel `7.3.7+`, tools at `4baaa7a`, 2026-12-27T12:03Z.

| Check | Result | Detail |
| --- | --- | --- |
| boot (required) | skip | kernel 7.3.7+, no slot in bootconfig or on the command line |
| storage guard (required) | ok | 128 partitions; only userdata writable |
| root (required) | ok | ext4 on userdata, 213G free |
| kernel health (required) | ok | no oops or BUG; 3 WARN, 22 error lines in dmesg (2 known, 20 new) |
| new dmesg errors | not ok | qcom,apr N:N: GPR: Port(N) is not registered x10; Bluetooth: N: QCA Failed to request file: qca/N (N) x4; va_macro N: qcom,dmic-sample-rate dt entry missing x1 |
| systemd units | ok | none failed |
| first boot units | not ok | failed on the first boot: man-db.service |
| USB gadget (required) | ok | bound to a600000.usb |
| display | ok | card1-DSI-1 connected, 1080x2400 |
| GPU | ok | render node on msm_dpu |
| session (required) | ok | Hyprland and the Omarchy shell running |
| lock | ok | PAM file present, the shell can lock (passwordPam true, locked true) |
| touch | ok | Goodix Berlin Capacitive TouchScreen |
| buttons | ok | gpio-keys |
| Wi-Fi | ok | wlp1s0 on ath11k_pci, link up |
| Bluetooth | ok | hci0, powered true |
| battery | ok | 98% Charging, 32 °C |
| sound cards | ok | SM8475XiaomiMar |
| sensors | ok | Accelerometer AmbientLight Proximity |
| cameras | ok | 2 listed by libcamera |
| thermal | ok | hottest zone 44 °C |
```

- [V] **Rear cameras (`OV64B40` 1x + `IMX355` 0.6x ultrawide via `qcom-camss` + Adreno 725 GPU eGL SoftISP):**
  - Default kernel CMA (`/dev/dma_heap/reserved`) is only 32 MiB, failing full-frame allocations (`64 MiB` / `32 MiB`). Exposing only `/dev/dma_heap/system` in `70-omamobile-dma-heap.rules` makes `libcamera` allocate scatter-gather buffers cleanly at 30 fps on Freedreno (`FD730`).
  - Hardware Color Bars verification (`V4L2_CID_TEST_PATTERN`) confirmed `OV64B40` outputs `SBGGR10` and `IMX355` outputs `SRGGB10`.
  - Measured 10-bit dark RAW black levels on the phone: `64.2` (`OV64B40`) and `64.0` (`IMX355`) across all four Bayer channels → `blackLevel_ = 4096` at 16 bits.
  - Added `0063-libcamera-Add-the-OV64B40-and-IMX355-sensors.patch` (`libcamera 0.7.2-4.26`, submitted in a separate PR on top of #1760): `CameraSensorHelperOv64b40` (`AnalogueGainLinear{ 1, 0, 0, 128 }` from `drivers/media/i2c/ov64b40.c`, matching `0x80..0xff0`), `CameraSensorHelperImx355` (`AnalogueGainLinear{ 0, 1024, -1, 1024 }` from `drivers/media/i2c/imx355.c`, matching `0..960`), static properties (`unitCellSize` `700`/`1120 nm` from public sensor specs, driver test patterns, standard 2-frame CSI-2 delays), and uncalibrated simple-IPA YAML stubs (`ov64b40.yaml`, `imx355.yaml`, `Adjust`/`Detail` defaults from `s5kgn8.yaml`).
  - Disabled unused `pm8008_i` in DTS, eliminating `pm8008-regulator.0.auto: failed to read step rate: -6`.
  - Configured `omacam-lenses.toml` with live `cam -l` IDs, POCO F5 published optical specs (`f/1.79 24mm eq` / `4.74 mm` and `f/2.2 15mm eq` / `1.66 mm`; `base_iso = 50` is a nominal placeholder), and verified 30 fps modes from `ov64b40.c` / `imx355.c`: `main` (`OV64B40`, `preview = [1920, 1440]`, `still = [4616, 3472]`) and `ultrawide` (`IMX355`, `preview = [3256, 2448]`, `still = [3256, 2448]`). Owner confirmed live viewfinder and 1x ↔ 0.6x switching in `omacam` (uncalibrated SoftISP, fixed focus until VCM/OIS driver is added).

- [V] **Haptics (`pm8350b_haptics` / `qcom-spmi-haptics` + `feedbackd`):**
  - Stock `marble_entry_17.dts` uses PM8350B HAP520 (`qcom,vmax-mv = 1450`, `qcom,lra-period-us = 5882`, 170 Hz LRA); no external Awinic haptic IC is present.
  - Two kernel issues in `qcom-spmi-haptics.c` were fixed: (1) advertising `FF_SINE` via `input_set_capability()` (previously `FF_PERIODIC/FF_SINE` returned `-EINVAL` in `ff-core.c`, breaking `feedbackd` `VibraPeriodic` calls), and (2) handling `FF_RUMBLE` directly in `DIRECT_PLAY` mode (`max(strong, weak)` scaled `0..255` instead of `ff-core.c`'s `compat_effect()` dividing `strong_magnitude` by 3).
  - Verified live via PM8350B regmap (`0xf00c=00` no fault, `0xf04c=81`, `0xf126=ff`, `0xf20b=01` hboost active).
  - `72-omamobile-feedbackd.rules` runs ahead of `73-seat-late.rules` so `/dev/input/event0` receives `uaccess` ACL + `FEEDBACKD_TYPE="vibra"`; paired with `/usr/share/feedbackd/themes/xiaomi,marble.json` (event names from upstream `feedbackd` `default.json`; magnitudes `0.6–1.0` and durations `15–25 ms` / `70 ms` / `180 ms` / `1000 ms` tuned empirically on the 170 Hz LRA). Owner confirmed tactile vibration works.

- [V] **Rear torch (`pm8350c_flash` → `white:torch`):**
  - Enabled `&pm8350c_flash` (`led-sources = <1>, <4>`, matching stock `led-mask = 0x09`; `400 mA` torch, `1500 mA` flash, `1280 ms` timeout) with `20-marble-torch.rules` (`video` group write permission). Owner confirmed Quick Settings torch tile works.

- [V] **SLPI sensors & auto-rotation (`remoteproc_slpi` + `hexagonrpc` + `iio-sensor-proxy`):**
  - Enabled `&remoteproc_slpi` (`slpi_mem` `0x88000000` size `0x1900000` verified against stock `ukee.dts`) with vendor `slpi2.*`/`slpir.jsn`/`slpius.jsn` and hexagonfs sensor registry at `/usr/share/qcom/sm8475/xiaomi/marble/`.
  - `iio-sensor-proxy` exposes `Accelerometer`, `AmbientLight`, and `Proximity` via `libssc`.
  - Fixed a cold-boot race in `omamobile-sensors` (`autorotate.py`, submitted separately as `0.2.13`): SLPI loads its sensor registry ~6 s after `omamobile-autorotate` starts, so `_changed()` now reacts to `HasAccelerometer=True` and claims the accelerometer asynchronously. Owner confirmed auto-rotation and rotation-lock Quick Settings tile work.

- [V] **USB-C replug recovery (`80-marble-usb-replug.rules` + `marble-usb-replug`):**
  - Tracks `qcom-battmgr-usb` `ONLINE=0` → `ONLINE=1` and rebinds `a600000.usb` UDC to recover CDC NCM + SSH cleanly after unplug/replug. Owner confirmed replug works.

---

## 2026-12-27 — Audio distortion root cause & clean stereo speaker tuning

- [V] **Speakers (`AW88263S` dual amps on I2C15 + QDSP6 `ADSP`) and amplifier protection status:**
  - **Protection status at 100% UI volume:** closed-loop speaker excursion/thermal protection (Awinic's proprietary SmartK IV-sense algorithm running on the Hexagon ADSP under Android) is **not active** on mainline Linux. Although `aw88261.c` enables I2S TX feedback (`aw88261_dev_i2s_tx_enable`), mainline QDSP6 does not run the SmartK ADSP module; only the AW88263S hardware fault protections and boost-voltage limits loaded from vendor `aw88261_acf.bin` (`"Music"` profile, OCP/OTP/UVLO) are active.
  - **Static headroom & provenance:** Base UCM2 routing (`TERTIARY_TDM_RX_0`, `"Music"` profile, and WCD9385 `AMIC1` → `ADC1` → `TX_CODEC_DMA_TX_3` bottom mic) comes from [`iLtanaka/marble-device-support`](https://github.com/iLtanaka/marble-device-support). Because active SmartK protection is absent, the amps are never driven at full scale: listening sweeps on the phone showed Q6APM `MultiMedia1` default gain (`8192`) clipped above ~75% and `6144` above ~80%. Setting `MultiMedia1`/`MultiMedia2` to `3072` (`-8.5 dB` vs `8192`), `Speaker Top` to `336` (`-6.0 dB` below `AW88261_CTL_MAX_VOL = 360`, `0.25 dB/step`), and `Speaker Bottom` to `344` (`-4.0 dB`) in UCM2 `HiFi.conf`, plus a PipeWire 2nd-order Butterworth HPF (`220 Hz` top / `130 Hz` bottom, `Q = 0.7071`, `Mult = 0.75` = `-2.5 dB`) in `60-marble-speaker-dsp.conf` keeps total output **`-17.0 dB` (top) / `-15.0 dB` (bottom)** below full scale and yields clean stereo audio up to 100% UI volume (owner verified).

---

## 2026-12-27 — Autonomous UFS rootfs, Wi-Fi/BT persistent addresses, and Adreno 725 GPU

- [V] **Autonomous `userdata` (`sda33`) boot & storage guard:**
  - Initramfs locks all 6 UFS LUNs (`sda`–`sdf`) and all 128 partitions `ro=1`, unlinks `/dev/sda`, leaves only `sda33` (`userdata`, auto-expanded to `221 GiB`) writable, and switches root into Arch Linux ARM + Hyprland + Omarchy 4.5 + `omamobile-shell`.
- [V] **GPU (Adreno 725 / `FD730`):**
  - Renders smoothly at 120 Hz using Arch Linux ARM's `extra/mesa` (`1:26.3.3-1`) and `extra/vulkan-freedreno` (Freedreno/Turnip), `min_freq = 324 MHz`, `autosuspend_delay_ms = 500`, and `GSK_DEBUG=full-redraw`.
- [V] **Wi-Fi (`QCA6490` / `WCN6855`, `ath11k_pci`) & Bluetooth (`hci_qca`):**
  - Both come up with all-zero hardware addresses without board DT MACs; `80-omamobile-wlan-mac.rules` (`omamobile-wlan-mac`) and `omamobile-bt-addr@.service` assign persistent locally-administered unicast addresses stored under `/var/lib/omamobile/`, and `20-marble-wifi-mac.conf` keeps NetworkManager from randomizing `wlp1s0`.
- [V] **Firewall (UFW):**
  - Enabled `CONFIG_NFT_COMPAT=y` + `CONFIG_IP_NF_IPTABLES=y` so `ufw` initializes cleanly at boot.

---

## 2026-12-26 — Native Visionox `36_0d_0b` 120 Hz DSC panel driver & Gate G0–G4 bring-up

- [V] **Second-source AMOLED panel (`xiaomi,marble-m16t-36-0d-0b`):**
  - Retail unit carries panel `qcom,mdss_dsi_m16t_36_0d_0b_dsc_vid` (Visionox VTDR61xx family, 1.25 V VDDD via `pm8350b_l1` `1248..1256 mV`, 1080×2400 @ 120 Hz DSC 1.1 video mode, 12-bit big-endian DCS brightness `0..4095`), distinct from the `36_02_0a` Novatek panel in base `linux-marble`.
  - Implemented `drivers/gpu/drm/panel/panel-xiaomi-m16t-36-0d-0b.c` + DT binding `xiaomi,marble-m16t-36-0d-0b.yaml` (`0` errors in `scripts/checkpatch.pl --strict`, `0` `W=1` warnings). Verified sharp 120 Hz output, brightness slider, and DPMS off/on recovery.
- [V] **Slots and A/B parity safety audit (`CONTRIBUTING.md` §3.1):**
  - Read-only UFS backup (double SHA-256 verified, stored off-device outside git) covered all calibration/EFS partitions (`modemst1`, `modemst2`, `fsg`, `fsc`, `persist`, `devinfo`) and all boot/firmware partitions.
  - Byte-level parity comparison of all 32 paired `*_a`/`*_b` partitions revealed **25/32 differ**, including the entire Qualcomm boot chain (`xbl*`, `abl`, `uefi`, `tz`, `hyp`, `aop*`, `keymaster`, `devcfg`, `modem`, `vbmeta*`).
  - Therefore **Slot B must NEVER be activated (`fastboot --set-active=b` is forbidden)** on units with mismatched slots; `device.conf` stays `BOOT_METHOD=ram-only`, and this handset initially booted Omamobile from `boot_a` (Slot A, unlocked bootloader) with no stock fallback on the device. Returning to stock requires restoring the verified off-device backup of `boot_a` or running Xiaomi's official EEA `OS3.0.4.0.VMREUXM` `flash_all.sh` (rewrites bootloader/firmware to `*_ab` and erases `userdata`; never run `flash_all_lock.sh`; later verified on 2027-01-02).
- [V] **Single-stage boot & USB DWC3 SMMU fix:**
  - `CONFIG_ARM64_FDT_HANDOFF=y` with `CONFIG_BUILTIN_DTB_NAME="qcom/sm8475-xiaomi-marble"` boots in one stage from ABL header-v4 without two-stage `kexec`.
  - Keeping `iommus = <&apps_smmu 0x0 0x0>` without `iommu.passthrough=1` and enabling `CONFIG_USB_DWC3_DUAL_ROLE=y` makes USB CDC NCM + ACM enumerate cleanly in 3 s.

## Boot image build (reproducible single-stage header-v4 recipe)

Because `marble` uses a single-stage kernel with an embedded initramfs and built-in DTB (`CONFIG_ARM64_FDT_HANDOFF=y`), the `boot.img` is built outside `tools/install-phone` as follows:

1. **Build the initramfs CPIO (`initrd.cpio`):**
   - Start from Alpine Linux `aarch64` minirootfs (`busybox.static`, `dropbear`, `e2fsprogs`/`util-linux` `blockdev`, `iproute2`).
   - Install `/init`, which:
     1. Enforces the strict UFS read-only storage guard across `/sys/block/sd*` and `/sys/block/sd*/sd*`: identifies the single partition with `PARTNAME=userdata` (`sda33`), sets `blockdev --setro` and verifies `ro=1` on all other 5 whole-disk LUNs (`sdb..sdf`) and all 127 non-`userdata` partitions, and unlinks `/dev/sda` (parent whole-disk of `userdata`, since Linux `bdev_read_only()` inherits `disk->ro` onto child partitions; `10-omamobile-storage.rules` then keeps `sd[a-f]` `MODE="0000"`).
     2. Brings up USB CDC NCM (`usb0` = `172.16.42.1/24`) + ACM (`ttyGS0`) via configfs non-blocking.
     3. Refuses to mount `userdata` and drops to a Dropbear SSH rescue shell (`172.16.42.1`) if any non-`userdata` block device is writable (`ro != 1`) or if `userdata` is not uniquely found.
     4. Mounts `userdata` (`ext4`, `rw,relatime`) on `/newroot`, re-audits the UFS guard, moves `/dev`, `/proc`, `/sys`, `/run`, and runs `exec switch_root /newroot /sbin/init`.
   - Pack uncompressed (`find . | sort | cpio -o -H newc > initrd.cpio`) — kernel ZSTD compression compresses it into `Image`.
2. **Compile the kernel (`kratos2077/linux-marble` `marble-omamobile`):**
   - Configure with `device/marble/kernel.config`, plus:
     - `CONFIG_ARM64_FDT_HANDOFF=y`
     - `CONFIG_BUILTIN_DTB_NAME="qcom/sm8475-xiaomi-marble"`
     - `CONFIG_INITRAMFS_SOURCE="/path/to/initrd.cpio"` and `CONFIG_INITRAMFS_COMPRESSION_ZSTD=y`
     - `CONFIG_CMDLINE_FORCE=y` with `CONFIG_CMDLINE="rdinit=/init clk_ignore_unused pd_ignore_unused regulator_ignore_unused fw_devlink.sync_state=strict deferred_probe_timeout=600 initcall_blacklist=clk_disable_unused,genpd_power_off_unused,regulator_init_complete,of_platform_sync_state_init pcie_aspm=off msm_geni_serial.con_enabled=0 arm-smmu.disable_bypass=0 consoleblank=0 panic=10 console=tty0 fbcon=font:TER16x32 loglevel=7 omamobile.initramfs"`
   - Build `Image` with `make ARCH=arm64 LLVM=1 -j$(nproc) Image`.
3. **Pack Android boot image header v4 (`ramdisk_size=0`, empty header cmdline):**
   - `mkbootimg --header_version 4 --kernel out/arch/arm64/boot/Image --os_version 15.0.0 --os_patch_level 2026-05 -o boot-marble.img`
   - Test in RAM first (`fastboot boot boot-marble.img`) before ever considering flashing.

## Known gaps / open work

- **Modem / GNSS / NFC / Iris video codec:** `remoteproc_mpss`, `ipa`, and `iris` remain disabled until modem/VPU provisioning is brought up.
- **Suspend (`s2idle`):** disabled (`AllowSuspend=no`) until SM7475 wake sources are tested and verified.
- **Front camera & camera autofocus/CCM:** `OV64B40` and `IMX355` run uncalibrated SoftISP at fixed focus; front camera (`ov16a1q`) and main VCM/OIS driver are not yet enabled.
- **Fingerprint (`goodix` side-mounted):** not yet brought up.
