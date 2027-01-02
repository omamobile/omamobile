<!-- SPDX-License-Identifier: MIT -->
# stallion M2: the Arch root on `userdata`

Status: M2.6 passed (2026-11-26); M2.7 installed and passed (2026-11-27): Omarchy's session on the panel, touch, Wi-Fi. The STAEA panel driver, 6 GHz and 120 Hz ran on a local test kernel. `userdata` was lost to a slot A fallback on 2026-11-27 and reinstalled the same evening. **The three cameras stream (M2.8, 2026-11-27)**: 30 fps from each through libcamera, with a camera pool in the `cameras` overlay; rotation and the main camera's focus are in overlays, and the camera start loads the drivers at boot (device package 0.1.4). **Fingerprint (M2.9, 2026-11-27): enrolled, the enrolled finger matches and another doesn't, through the bridge and through fprintd's enrolment; `omamobile-fp` starts at boot. The lock screen's unlock is the owner's to confirm.** **The AoC, sensors and sound (M2.10, 2026-11-27): the AoC starts at boot with 94 services, five sensors answer through the sensor proxy, and both speakers (stereo) and both microphones work through PipeWire, on a local test kernel with linux-omamobile#193 and one driver fix (device package 0.1.6, `omamobile-audio` 0.5.20).** **Charging (M2.11, 2026-11-27): the charger runs under stock's float voltage and temperature table and takes 3 A from a USB-C charger, from the boot (two local kernel commits, device package 0.1.7); a charge to 100 % is still to be seen.** **Sleep (M2.12, 2026-11-27): seven attended s2idle sleeps on the cable woke, six on the RTC alarm and one on the Power key, with storage, Wi-Fi, the AoC, the sensors and fingerprint back each time; the owner unlocks the lock screen with the enrolled finger.** Fastboot from the full system: `reboot-to bootloader` with Volume Down held. Kernel branch `omamobile-stallion` (local, `~/omamobile-kernel/wt-stallion`), output `~/omamobile-kernel/out-stallion`. Follows [akita's M2](../akita/BRINGUP-M2.md); this file records only what differs on the 10a.

## Goal

Arch Linux ARM from `userdata`, behind the storage guard, then Omarchy's image (M2.7), then gs-decon taking the display over from ABL.

## What M1 already covers

akita's M2.3 and M2.4 (the first UFS boot, read-only, and a fresh backup from our kernel) were needed there because akita's M1 had no UFS. The 10a's M1 kernel has the 9a's UFS nodes: in [M1](BRINGUP-M1.md) the guard handled every partition (exactly `UFS_RW` writable, 56 read-only, nothing mounted), and `tools/nv-backup -d stallion` read 1.2 GB through it and verified it. So M2 starts at akita's M2.6.

## Runbook

Each step that writes or reboots is announced to the owner first.

**Slot B's retries.** Nothing marks slot B successful, so ABL counts every boot of B. `bin/omamobile flash` and `tools/install-phone` end with `--set-active=b`, which starts again at three. `reboot-to bootloader` is ignored here (M2.6), so fastboot is by the buttons only. **Never leave the phone running on slot B's last try:** with the count at 0, the reset that the buttons start boots stock on slot A unless Volume Down is caught in time, and stock replaces `userdata` without asking (2026-11-27, below). Go to fastboot by the buttons while a try is left, so a missed press boots slot B again, and flash from there.

**If stock boots from slot A** once Arch is on `userdata`, the install is most likely gone before recovery offers anything (2026-11-27); if recovery does ask, decline its factory reset. Volume Down + Power reaches fastboot, and from slot A the flash is `bin/omamobile flash --from-slot-a`. Then take a fresh read-only backup before any radio, PMIC, AoC or Trusty work.

### M2.6 Arch root on `userdata`, test image (gate d)

The M1.1 kernel, with the descriptor's two M1-only `INITRAMFS_ROOT_*` lines dropped so the init hands over to Arch (only `vendor_kernel_boot` changes). The M1 images are kept as `~/omamobile-kernel/known-good/stallion-m1-gfb2060348976`.

```sh
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion KERNEL_OUT=~/omamobile-kernel/out-stallion bin/omamobile initramfs
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion KERNEL_OUT=~/omamobile-kernel/out-stallion bin/omamobile images
device/stallion/build-u3-root ~/omamobile-kernel/out-stallion
KERNEL_OUT=~/omamobile-kernel/out-stallion tools/install-phone --device stallion \
  --rootfs out/stallion/u3-root/omamobile-rootfs-u3-stallion-aarch64.img.zst --reinstall --dry-run
```

`--reinstall` because the phone runs our M1 images from slot B. Then the same without `--dry-run`. `userdata` holds only stock's empty data from the wipe before the port ([Before the port](BRINGUP-M1.md#before-the-port-the-owners-one-time-return-to-stock)).

`build-u3-root` masks `omamobile-stallion-graphics.service` in the test image. That unit loads the GPU, display, haptics, torch, gauge, Bluetooth, NFC and Wi-Fi drivers, none of which has run on this phone, so the first Arch boot tests the root alone.

- **Expect:** the install writes slot B's five images and `userdata`, sets B active and reboots; the init grows `omamobile-root` to the partition (`partition-size:userdata` 0x1b51a15000, about 109 GiB) and switches to Arch.
- **Pass:** SSH as root with the installed key; `systemctl --failed` empty apart from the known `systemd-firstboot` (no console under `console=null`); the guard holds (only `UFS_RW` writable, no `/dev/sda`); `reboot-to bootloader` reaches fastboot; a second boot comes up the same.
- **Then, the same boot or the next:** with `dmesg -w` streamed to the laptop, `systemctl unmask omamobile-stallion-graphics` and `systemctl start omamobile-stallion-graphics`. gs-decon should log "no DSIM on the output port: 60 Hz only" and the logo should stay on the panel; the GPU, Wi-Fi and haptics skip without Google's files (M2.7's `tools/phone-provision` brings them).
- **Stop if:** no SSH after 2 minutes; any partition outside `UFS_RW` writable (`reboot-to bootloader` at once).
- **Rollback:** `bin/omamobile flash` with the M1 images (RAM only), or `fastboot --set-active=a` (stock then needs a factory reset).
- **Risk:** low for the hardware (the M1 kernel); `userdata` is erased by design.

### M2.7 Omarchy's image (gate e)

A contributor's build (RELEASES §10, review lesson L-7): `omamobile-device-stallion` isn't in the signed repository, so it is signed with a local key that only this laptop and, after the owner adds it, this phone trust.

```sh
tools/local-key-init stallion
tools/fetch-published out/stallion/published
tools/build-packages --local stallion --import out/stallion/published packages/omamobile-device-stallion
DEVICE=stallion KERNEL_OUT=~/omamobile-kernel/out-stallion tools/build-rootfs --local stallion
tools/install-phone --device stallion --rootfs out/stallion/<image> --reinstall --dry-run
```

The install asks the owner's user name, password and SSH key, so the owner answers it. Watch for the clock (no RTC driver: set it from the laptop before `pacman-key --populate`) and the lock screen (no touch yet: wake it with `omarchy-shell lock wake` as the user).

### M2.8 Cameras (one install, then by hand)

Test kernel `7.3.0-rc6-omamobile-push1-g8abd0aa90892` (`omamobile-stallion-6g-test`, `~/omamobile-kernel/wt-stallion-6g`, output `out-stallion-6g`): the panel kernel plus the fingerprint node, kernel #164's 26 camera commits and "stallion: Add the cameras, disabled". The board file keeps every camera node disabled. Each image set is the same kernel with a different overlay list, in `~/omamobile-kernel/test-images/`:

| Set | Overlays | Turns on |
| --- | --- | --- |
| `stallion-base` | none | nothing new |
| `stallion-cam-power` | `camera-power` | the two PMIC GPIO blocks, PP1350, the main camera's digital supply, the RT6160 and the SLG51002 |
| `stallion-cam` | `camera-power cameras` | also the receivers, the DC-PHY, the ISP front end's sysreg and the sensors' buses |
| `stallion-cam-fp` | `camera-power cameras fingerprint` | also the fingerprint sensor's node (M2.9) |

To flash a set (fastboot by the buttons; from slot A add `--from-slot-a`):

```sh
O=~/omamobile-kernel/out-stallion-6g; rm -rf $O/images && cp -a ~/omamobile-kernel/test-images/<set> $O/images
DEVICE=stallion KERNEL_DIR=~/omamobile-kernel/wt-stallion-6g KERNEL_OUT=$O bin/omamobile flash
```

**Rollback for every step:** fastboot by the buttons, then the same two lines with `~/omamobile-kernel/known-good/stallion-m2-panel-ga1f348eb5bfe` (the panel kernel's slot B, read back from the phone and checked by sha256). After the 2026-11-27 reinstall its modules are no longer on the phone: push `modules-…-ga1f348eb5bfe.tar.zst` first, or it boots without its drivers.

**a. The power chips: passed by hand on 2026-11-27** (results below), from the initramfs with `stallion-cam-power`.

**b. The cameras, after the reinstall.** `userdata` was lost on 2026-11-27, so this step starts with an install. From `omamobile-device-stallion` 0.1.2 no camera driver autoloads (`omamobile-stallion-camera.conf`), so the install's first boot with `stallion-cam` only adds the sensors' buses and the ISP front end's sysreg to what has booted before, and each driver is then loaded by hand.

1. **Install** (risk: as M2.7's; `userdata` holds nothing). Fastboot by the buttons, then `tools/install-phone --device stallion --reinstall` with `KERNEL_OUT=~/omamobile-kernel/out-stallion-6g` holding the `stallion-cam` set and the root image built for this kernel (`tools/build-rootfs --local stallion` with the same `KERNEL_OUT`), a dry run first. **Expect:** SSH within a minute, `running`, the session on the panel at 120 Hz. **Stop if:** no SSH after 2 minutes (flash `stallion-cam-power` with the same root, which has booted); a `ufshcd_err_handler` line.
2. **Put back by hand** (no reboot): Google's firmware files (`tools/extract-vendor-firmware -d stallion`'s `usr/` tree), the three camera data files into `/usr/lib/firmware/omamobile/camera/`, the local key into pacman's keyring, `libcamera-tools` if the image lacks it.
3. **The power chips again, under the full system** (risk: low; passed by hand): `modprobe gpio_s2mpg13`, `rt6160_regulator`, `slg51002_regulator`, one at a time, the kernel log streamed. **Pass:** as step a's results.
4. **The receiver** (risk: medium; the first use of the DC-PHY and the CSIS links): `modprobe phy_gs201_mipi_dcphy_rx`, then `modprobe gs201_csis`. **Pass:** the PHY loads `zumapro-dcphy.bin`, three CSIS links probe and wait for their sensors, no camera rail in use.
5. **The sensors** (risk: medium; the first power-up of the three modules on this phone, at stock's voltages): `modprobe imx386` (the two IMX712s: each is powered once to read its model ID, 0x0712, and powered down), then `modprobe s5kgn1` (the GN8, 0x08e8). **Pass:** three sensors probed with their data files loaded, every camera rail back at use count 0 ten seconds later.
6. **Capture:** `cam -l` lists three cameras (`camera@56` main, `camera@1a` twice); as the session user, `cam -c 2 --capture=3` (the ultrawide, D-PHY), then camera 3 (front), then camera 1 (main, C-PHY); then omacam on the screen, which the owner judges.

- **Stop if, at any step:** an abort or oops, SSH gone, a UFS error line, or a camera rail still in use ten seconds after a probe or capture ended.
- A sensor that doesn't answer, or a stream with no frames, is a finding, not a stop. The 9a's open point applies: the first capture after a camera switch is often empty.
- Slot B is at two tries after the install's boot. Nothing here needs a reboot; if one is needed, it is one, and the next goes through fastboot by the buttons (the retries paragraph above).
- **The camera pool.** The receivers write to 32-bit addresses only, and this phone's RAM below 4 GiB is too fragmented for the kernel's default CMA area, so the `cameras` overlay also adds a 128 MiB reusable pool and gives it to the three receivers. Without it a capture fails at the first buffer (results below). It belongs in the board file with the next kernel build.
- **A new image set without fastboot:** `bin/omamobile push` writes slot B from the running system and reboots it (same kernel release, so the modules stay). It costs one try and gives none back, so count the tries first.

### M2.9 Fingerprint

Ready on the laptop: the sensor's node and `fingerprint.dtso` (in `stallion-cam-fp`), `goodix-fp` in the test kernel, `omamobile-fingerprint` 0.1.20 built and signed with the local key (not installed; its two bionic programs are the published 0.1.19's, as no NDK is on this laptop), and Google's 147 files staged by `tools/extract-fingerprint-vendor -d stallion`. The steps are the 9a's ([tegu FINGERPRINT-PLAN](../tegu/FINGERPRINT-PLAN.md) F3 to F10) with the 10a's values: TA `g7b.app`, panel `google-staea`, LHBM first.

Its F4 is the first `storageproxyd` start, which writes Trusty's superblocks to the RPMB and can't be undone. That step is the owner's, at the time, with the read-only copies of `persist` and `trusty_persist` checked first. Installing the package turns `omamobile-fp` on at boot once Google's files are on the phone, so install neither until then.

### M2.10 The AoC, sensors and sound

The 9a's path with the 10a's names; stock describes the two phones' AoC, amplifiers and sound card the same way (the `sound-aoc` nodes of the two MP board overlays in factory build CP4A.261105.040.A1 are the same, property for property; the AoC nodes differ only in the board configuration, `STA5`, and its id).

- **Kernel** (local branch `omamobile-stallion-audio-test`): linux-omamobile#193's seven commits (the card that takes its links from the AoC's DAIs), the 9a's card node in the 10a's board file, disabled, under the model `google,stallion-aoc-snd-card`, and "soc: google: aoc: alsa: Queue again what the AoC drops at a stream's start" (results below). `overlays/aoc-sound.dtso` turns the card on.
- **Device package** (0.1.5, 0.1.6): `omamobile-stallion-aoc-start` and its unit, also `omamobile-aoc.service`; the sensor proxy in the setup step; the amplifiers' two profile names linked to linux-firmware's pair (`linux-firmware-ti`).
- **`omamobile-audio` 0.5.20:** the card's long-name UCM file on the 9a's verb, and the 9a's WirePlumber rules and -10 dB speaker ceiling under the 10a's card name.
- **Order on the phone:** the AoC by hand first (Trusty is up for fingerprint already; `gsa`, `gs201_aoc_sysmmu`, `mailbox_wc`, `aoc_core`, `aoc_channel_dev`, `aoc_alsa_dev`, `aoc_char_dev`, the firmware request, then `snd_soc_tas2781_i2c`), with the kernel log streamed and the watchdog fed; then the same through the unit; then at boot. The AoC starts once per boot and its modules are never unloaded: reboot instead.
- **Stop:** an oops, a UFS error-handler line, the AoC offline, anything louder than a quiet tone. Rollback: `systemctl mask omamobile-stallion-aoc` and reboot; image set `stallion-cam-lens-fp` is the last one without the card.

### M2.11 Charging to full

The charger is found with a 4.35 V float voltage and a 500 mA input limit, and `max77779_charger` wrote only the mode, so the battery stopped at 84 % and a wall charger was no faster than a computer's port. Stock (the `google,battery` node of the 10a's device tree) charges in steps to 4.5 V between 10 and 46 °C, to less in the cold and the heat, and not at all below 0 or from 55 °C.

- **Kernel** (local branch `omamobile-stallion-charge-test`): two options in `max77779_charger`, both off by default. `temp_guard` sets the float voltage (`CHG_CNFG_04`) and the charge current (`CHG_CNFG_02`) from the gauge's temperature and voltage every 30 s by the 10a's stock table, and stops charging with no reading or outside 0-55 °C; the current is capped at 2 A, about what the charger is found with. `follow_source` sets the input limit (`CHG_CNFG_09`) to what the `tcpm-source` supply advertises, at most 3 A; the connector's sink capability is 5 V 3 A. None of the three registers is behind the charger's protection key. Turning an option off, unbinding and shutdown write back what was found.
- **Device package** (0.1.7): `omamobile-stallion-charger.conf` turns both on. Only after the steps below.
- **Order on the phone,** with the kernel log streamed and a line of charger and gauge readings every 30 s:
  1. Read-only: the charger's registers 0xb6-0xc6 and 0x20 (the over-current protection, off), the gauge, the port's `power_operation_mode`.
  2. The rebuilt module in place of the running one (it holds no other driver), options off. Expect: the supply as before, `constant_charge_voltage` 4350000.
  3. `temp_guard=1`. Expect: one log line with the band, float 4500 mV; `CHG_CNFG_04` 0x32; the charger back in fast charge.
  4. Unload and load again with both options. Expect: 0x23 back in `CHG_CNFG_04` in between; on a computer's port (no advertised current) `CHG_CNFG_09` untouched.
  5. The owner moves the cable to a USB-C charger for 15 minutes. Expect: the input limit at the advertised current, the battery's current up to 2 A, falling as the voltage nears 4.5 V; then back on the laptop the limit as found.
  6. On to full. Expect: `Full` at 100 % with the charger's own end of charge.
- **Stop:** the battery's temperature from 45 °C, a voltage above 4.52 V, the charger's status anything but charging, full or not charging, an input that drops out and returns in a loop. Rollback: `echo 0 > /sys/module/max77779_charger/parameters/temp_guard`, or unload the module; both write 0x23 back. A reset with the guard on leaves 4.5 V in the charger until a driver with the guard runs again or the bootloader rewrites it (not known), with the charger's own thermistor cut-off (`THM1_JEITA_EN`, set) as the only limit meanwhile.
- **Risk:** medium. A float voltage above the cell's would damage it; the driver refuses any above 4.5 V, stock's top step.

### M2.12 Sleep

The first seven ran on 2026-11-27 (results below). The 9a's rules ([tegu SLEEP-PLAN](../tegu/SLEEP-PLAN.md) S1, AGENTS.md "Suspend and modem") with nothing of the 9a's counts taken over: every sleep attended, on the cable, through `systemctl suspend` only (the three sleep hooks run that way), never `rtcwake -m` or a write to `/sys/power/state`.

- **Ready, read on the phone (2026-11-27, `7.3.0-rc6-omamobile-push1-g44991b059d58`):** `mem_sleep` `[s2idle] deep` with systemd held to s2idle by `sleep.conf.d`; UFS `spm_lvl` 5; `/sys/class/rtc/rtc0/wakealarm` there; the keys, the RTC and the port controller are wake sources; no CPU idle states in the board file, so the cpuidle hook has nothing to turn off; no service watchdogs (the package's drop-in); `kernel.panic` 10. The kernel has the 9a's three wake fixes (the UFS pin state at resume, the HSI0 USI clocks kept on, the RTC's interrupt). New against the 9a: the FocalTech touch controller, the STAEA panel, the BCM4383.
- **Before the first one:** a fresh `bin/omamobile flash`, so slot B has three tries: a sleep that doesn't wake ends in the buttons, and each restart spends a try. The owner at the phone, the kernel log streamed.
- **Order:** one 45 s sleep with an RTC alarm (`rtcwake -m no -s 45`, then `systemctl suspend`); then five; then a key wake; then the shell's auto-sleep, by hand.
- **After every wake:** `dmesg | grep -E "link startup failed|Host init failed|I/O error"` first; the sleep's length from the RTC, not from dmesg; Wi-Fi back; the AoC's services still 94; the sound card and the fingerprint bridge still answering.
- **Stop:** no wake on the alarm (ask for one press of Power before calling it hung), a UFS line, an oops, the AoC offline. A wake with dead storage gets `echo b > /proc/sysrq-trigger`; a silent phone gets Volume Down + Power for fastboot.

## Results

### 2026-11-26: Arch on `userdata`, test image (M2.6, gate d)

Kernel `7.3.0-rc6-omamobile-push1-gfb2060348976` (M1.1's), initramfs without the RAM-only lines. Test root from `device/stallion/build-u3-root` (Arch Linux ARM base `42a4eeaa…`, `omamobile-device-stallion` 0.1.0, the graphics start masked).

- **Reaching fastboot.** `reboot-to bootloader` from the M1 initramfs was ignored: ABL booted slot B again. Volume Down + Power reached fastboot with slot B at `slot-retry-count` 0 and slot A current, so the install ran as a first install (`--bootloader-slots-match stallion-17.0-16433847`, both slots read on stock before the port), not `--reinstall`. Stock didn't boot in between: `nv-backup --check` afterwards reads every NV partition SAME (`devinfo` differs, as after any flash).
- **Install.** The dry run printed the five `*_b` flashes, `userdata`, `--set-active=b` and `reboot`; the install did the same (`userdata` 62 s).
- **First boot.** SSH 8 s after the reboot. `systemctl is-system-running` `running`, no failed units. `/` is `sda34`, ext4, 107.5 G. The guard: exactly `UFS_RW` writable, 56 read-only, `sdb`-`sdd` `ro`, no `/dev/sda`. `usb0` 172.16.42.1/24. `/sys/power/mem_sleep` `[s2idle] deep`. The journal's error lines are the 9a's: six `samsung-pinctrl … irq number not available`, `cma: Failed to reserve 384 MiB`, the initial console, `systemd-gpt-auto-generator`, three `EM: invalid perf. state`, `maxtcpc … Failed to get vbus regulator handle`.
- **The graphics start, by hand** (`systemctl unmask` and `start`, the kernel log streamed): "up: GPU, display, haptics, torch, gauge 81 %, Bluetooth, NFC"; Wi-Fi skipped (no BCM4383 firmware yet).
  - gs-decon: "no DSIM on the output port: 60 Hz only", then "flip-only KMS on DECON0, 1080x2424, up to 60 Hz". The connector is `DSI-1`, status unknown; ABL's logo stays on the panel.
  - panthor: Mali-G715 (id 0xb8a2, r1p3), its CSF firmware from Arch's `linux-firmware`, render node present.
  - CS40L26 at 0x43 answers (ID 0x40a260, rev 0xa1), then stops at the missing `cs40l26.wmfw` (Google's file). The start script counts haptics as up when its module loads; it should check the bind.
  - BCM4383A1 Bluetooth controller answers; no patch file yet (Google's). lm3644 torch: 25 steps. MAX77779 gauge: firmware 3.26.
- **Touch** (BRINGUP-M1's M3 question). The FT3683U probes (firmware 0x16) and registers its input device, but a minute of touches gave no interrupt. The line is fine (gpn0-0 `CON 0xf`, idle high) and the firmware runs (its work counter at 0x91 moves), but register 0xeb, Google's `FTS_REG_IRQ_ONOFF`, reads 0. With 0xeb written to 1 (a debug build of the module), a minute of touches gave 210 interrupts and **format 2**: x 219-16826 of 17280, y 2254-37254 of 38784, 50 of 53 x values not whole pixels. The driver now writes it at probe (`e9d5af39c` on `omamobile-stallion`); this boot runs that module loaded by hand, the next kernel build carries it.
- `tools/phone-smoke`: boot, storage guard, root, kernel health (no oops or BUG, 0 WARN), systemd units, USB gadget, GPU, touch, buttons, battery (81 %, charging), thermal ok; display not ok (no connected connector: `DSI-1` reads unknown with no panel driver); session and lock not ok (the test root has no Omarchy); Wi-Fi, sound, sensors, cameras skip.

### 2026-11-26: M2.7's image is blocked by Hyprland (laptop only)

`tools/local-key-init stallion`, `tools/fetch-published` (53 packages, each signed by a trusted key) and `tools/build-packages --local stallion --import …` passed, with `omamobile-device-stallion` 0.1.0 signed by the local key. `tools/build-rootfs --local stallion` then stopped at its dependency check:

```
unable to satisfy dependency 'libhyprgraphics.so=5-64' required by hyprland
unable to satisfy dependency 'hyprland' required by omarchy
```

Arch Linux ARM's `[extra]` has moved to `hyprgraphics` 0.7.0 and `hyprland` 0.57.2-2. The published `[omamobile]` `hyprland` 0.57.0-3.3 needs `libhyprgraphics.so=5`, and `[omarchy]`'s aarch64 `hyprland`, which a rebuild of ours installs for `hyprpm`'s self-dependency, needs `libhyprgraphics.so=4` and `libaquamarine.so=14`. So any image build fails here today, not only this one; the fix is a rebuild of `packages/hyprland` against the current libraries, published to `[omamobile]`. M2.7 waits for it.

### 2026-11-27: M2.7's image (laptop only)

`packages/hyprland` (0.57.0-3.3, its PKGBUILD with only `hyprland` kept, `hyprpm` not rebuilt) built in the Arch Linux ARM container with `[omarchy]` removed from its `pacman.conf`, against `hyprgraphics` 0.7.0 and `aquamarine` 0.16.0: it needs `libhyprgraphics.so=6` and `libaquamarine.so=15`. Signed with the local key and added to `out/stallion/repo` in place of the published one (kept in `out/stallion/hyprland-published/`). makepkg's `PKGDEST` must not be `$startdir/pkg`, its own staging directory: two builds failed at packaging there.

`DEVICE=stallion KERNEL_OUT=~/omamobile-kernel/out-stallion tools/build-rootfs --local stallion` then passed in 22 minutes, all of its image checks ok: `omamobile-rootfs-stallion-2026.11.27-aarch64.img.zst`, modules for `7.3.0-rc6-omamobile-push1-g75a1acaa6d49` (the touch interrupt fix). The install is the owner's (fastboot by the buttons, then the user name, password and SSH key).

### 2026-11-27: M2.7 installed (gate e)

Kernel `7.3.0-rc6-omamobile-push1-g75a1acaa6d49`, root image `omamobile-rootfs-stallion-2026.11.27-aarch64.img.zst`.

- **Install.** The phone came to fastboot by the buttons on slot B (`slot-retry-count:b` 2, `slot-successful:b` no), so `--reinstall`. The dry run and the install printed and ran the five `*_b` flashes, `userdata` (233 s), `--set-active=b` and `reboot`.
- **Installer, piped answers.** With every answer piped in one write and a Wi-Fi network given, the codename answer went unread and the run stopped at "not confirmed; nothing was written" (the dry run, piped the same way without Wi-Fi, read it). Fed through a FIFO with the codename written only once its prompt was printed, the same answers worked. What reads standard input on that path is not found yet.
- **First boot.** SSH after 55 s; `systemctl is-system-running` `running`, no failed units, the first-boot user created. `tools/phone-smoke`: boot, storage guard (only `userdata` and slot B's boot images writable), root, kernel health (no oops or BUG, 0 WARN), units, USB, display (`card1-DSI-1` connected, 1080x2424), GPU (panthor), session (Hyprland and the Omarchy shell), lock, touch (FT3683U), buttons, Bluetooth, battery and thermal ok; Wi-Fi, sound, sensors and cameras skip. The owner saw the session on the panel.
- **Wi-Fi.** `tools/phone-provision` knows only cheetah and raven, so `tools/extract-vendor-firmware -d stallion` from the owner's factory image and its `usr/` tree copied to the phone (Wi-Fi, Bluetooth, haptics and AoC firmware, the sensor registry). Then the graphics start's Wi-Fi steps by hand (`phy_zuma_pcie`, `pcie_gs201`, `brcmfmac`): firmware 20.25.929.120, `wlp1s0`, and NetworkManager joined the installer's network on 5 GHz (WPA2) with internet. Later boots get it from `omamobile-stallion-graphics`, now that the firmware is there. 6 GHz needs the `omamobile-brcmfmac-6g` commits in the kernel.
- **pacman** on the phone doesn't trust the local key that signed `omamobile-device-stallion` and `hyprland` yet (`key … is unknown`), as RELEASES §10 expects: the owner adds it.

### 2026-11-27: 6 GHz with WPA3 from the boot

Test kernel `7.3.0-rc6-omamobile-push1-gebc1733ff1eb`: `omamobile-stallion` (`75a1acaa6`) with the three `omamobile-brcmfmac-6g` commits on top (local branch `omamobile-stallion-6g-test`, `~/omamobile-kernel/wt-stallion-6g`, output `out-stallion-6g`; the initramfs needs the pinned clang's `bin/` on `PATH` for `ld.lld`). Written with `bin/omamobile push` on the owner's yes.

- SSH 25 s after the reboot, `running`, no failed units; the graphics start reports "up: GPU, display, haptics, torch, gauge 84 %, Bluetooth, NFC, Wi-Fi (wlp1s0)".
- With nothing changed on the phone, NetworkManager's profile from the installer (`wpa-psk`, which NetworkManager hands to wpa_supplicant as `WPA-PSK WPA-PSK-SHA256 FT-PSK SAE FT-SAE`) joined on 6 GHz: `wpa_cli status` reads `freq=6375`, `key_mgmt=SAE`, `pmf=2`, `sae_group=19`, `wifi_generation=6`; 21 of the 50 6 GHz channels enabled; ping out ok. No brcmfmac errors, no WARN, BUG or oops in dmesg.
- Slot B's tries: the install's `--set-active=b` gave three, the first Omarchy boot and this one took two. Before the next reboot after this one, `fastboot --set-active=b` from fastboot (the buttons: `reboot-to bootloader` was ignored in M2.6).

### 2026-11-27: torch, haptics, the local key, Trusty; what fingerprint and the cameras need

Same boot as above (`gebc1733ff1eb`), on the owner's go for the remaining hardware.

- **Torch.** `white:torch`, `max_brightness` 25; 5 written for 3 s, read back 5, then 0. Whether the LED lit is the owner's to confirm.
- **Haptics.** With Google's `cs40l26.wmfw` and wavetable on the phone the CS40L26 boots its DSP at boot ("Firmware 0x1800d4 rev 7.2.91 running") and registers `cs40l26_vibra`; `tools/ff-rumble --ms 150 --strength 30` played its effect without an error. The buzz is the owner's to confirm.
- **Packages.** The local key (`tools/local-key-init stallion`) added and locally signed in the phone's pacman keyring; `pacman -Sy` syncs, `pacman -Qu` lists ten updates (none installed).
- **Trusty.** `trusty_core`, `trusty_log`, `trusty_ipc`, `trusty_virtio` loaded by hand in the 9a's order: "trusty version: Project: ripcurrentpro", API 5, `/dev/trusty-ipc-dev0` and `/dev/trusty-log0`, the IPC virtio device online. Nothing else started (no storageproxyd, no apploader).
- **Fingerprint, read-only facts.** The vendor `build.prop` names TA `g7b.app` (the 9a: `g7a.app`) and the same udfps properties as the 9a, LHBM in the HAL among them. Stock `dtbo` fragment@106 has `goodix,fingerprint` under `odm` with the interrupt on `gpa7-6` and the reset on `gpp1-0` (active low): the 9a's lines. So the 9a's node and runner carry over; the blocker is the panel: the optical sensor needs LHBM, and the 10a has no panel driver.
- **The panel.** Stock drives `staea` with `panel-gs-staea.ko` (in `vendor_kernel_boot`, `MODULE_LICENSE` "Dual MIT/GPL", on `gs-panel`), which has the LHBM, 120 Hz and TE2 code. Its source isn't published (2026-11-27: `kernel/google-modules/display/panels/` has `tegu` and no `stallion`). Without a panel driver there is no brightness control (no backlight device), no panel power-off and no 120 Hz either.
- **Cameras.** `vendor_dlkm` carries `lwis.ko`; nothing for the 10a's CSIS or sensors is in our tree. The cheetah's path (CAMERA-PLAN: raw capture per sensor, then libcamera) is the model, from the start.

### 2026-11-27: the STAEA panel driver

Test kernel `7.3.0-rc6-omamobile-push1-ga1f348eb5bfe`: the 6 GHz test branch plus three local commits on `omamobile-stallion` (`ef29019fd` the binding, `e016c719c` the driver, `028ffb7c2` the board file), and `omamobile-device-stallion` 0.1.1 (signed with the local key) installed before the push. The driver sends the STAEA the commands of the TG4C's published driver (Google's MIT-licensed `panel-gs-tg4c.c`): 120 and 60 Hz, brightness, sleep and the LHBM circle, with the TG4C's modes. (This test's brightness range, default and LHBM thresholds were read from Google's `panel-gs-staea.ko`, whose source isn't published. At the maintainer's request in linux-omamobile#326, 2026-12-25, the driver uses the TG4C's published values instead, until the STAEA's own have been measured.) DSIM0's bootloader timers read `0x18c8` and `0x2a82306d` (one `/dev/mem` read each, the link powered), the 9a's 60 Hz pair, so `gs-dsim-cmd`'s 9a entry gives the 10a its 120 Hz.

- SSH 25 s after the reboot, `running`, no failed units. The graphics start: "panel google-staea.3500a040: DSI commands allowed", then the same "up:" line as before.
- `gs-dsim-cmd`: "link timers for 60 Hz", the panel attached (4 lanes); `gs-decon`: "flip-only KMS on DECON0, 1080x2424, up to 120 Hz (at 60 Hz)"; `panel-google-tg4c`: "panel ID 40 a0 00 35" (ID1 0x40, ID3 0x00: accepted).
- Hyprland: `DSI-1` at `1080x2424@120`, modes 120 and 60 Hz; gs-decon logged its switches to 120 and 60 Hz.
- Backlight `19440000.dsi.0`, at the driver's default level at boot; 400 and 3000 written and accepted, the default restored.
- DPMS: with the screen off after idle (`dpmsStatus` 0, `screen_off=2`: the panel asleep), `hl.dsp.dpms({ action = "enable" })` woke it at 120 Hz with no DSI error.
- LHBM: `allow_lhbm=1`, `local_hbm_mode` 1 for a second, then 0, `allow_lhbm` back to 0; no error. Whether the circle lit is the owner's to confirm.
- Slot B: this was the third boot on the install's three tries. The next reboot goes through fastboot (`fastboot --set-active=b`) by the buttons.

### 2026-11-27: the cameras, laptop only

No boot: the owner was away, and slot B has no tries left.

- **The hardware is the 9a's.** Stock's nine board overlays describe the same three sensors on the same buses, resets, clocks and power chips as the 9a's (the kernel commit lists them), so the 9a's drivers apply unchanged: kernel #164's 26 commits rebased onto the test branch, and a board commit that adds the 9a's camera nodes to `zumapro-stallion.dts`, all disabled. `W=1` with `CHECK_DTBS=y` is clean for the 10a's and the 9a's board files; checkpatch reports only the missing sign-off, which is the human's.
- **The data files.** The 10a's camera HAL (CP4A.261105.040.A1) is a newer build than the 9a's and `tools/extract-camera-data` refused it at every step. Six things moved: part of the code sits in a `.text_pinned` section right before `.text` (the finders search both as one range); the sensor mode records grew from 1264 to 1432 bytes (the stride is chosen from the records); the GN8's settings provider is built away from operator new (the built-object search always runs); the zumapro PHY context's fields moved by 0x58 (the layout is picked by which one the function's loads match); the caller's CTLE defaults test the C-PHY flag with `tbz`, not `cbz`; and each PHY write is added by a helper that fills the transaction's entry vector in place (the entries are read from the transaction when it is submitted). With them fixed it writes `s5kgn8-main.bin` (36908 bytes), `imx712-uw.bin` (1044 bytes) and `zumapro-dcphy.bin` (1740 bytes); the PHY's lane blocks per link are the 9a's. They are on the phone, checked by sha256.
- **Staged for the test:** the four image sets and the rollback set of M2.8, the new kernel's modules on the phone, `libcamera-tools` installed (`cam -l` lists no camera on the running kernel, as it should).
- **Not known until it runs:** whether the power chips answer, whether the sensors' model IDs read, and whether the link settings (lane counts, CSIS links) carry over. The 9a's data files weren't at hand to compare against the 10a's.

### 2026-11-27: a fallback to slot A cost `userdata`; the camera power chips, by hand

Kernel `7.3.0-rc6-omamobile-push1-g8abd0aa90892` with the `camera-power` overlay (`stallion-cam-power`), running from the initramfs.

- **The fallback.** Slot B was at `slot-retry-count` 0 after the panel kernel's boot. The owner held Volume Down + Power for 30 to 40 s; the phone left the bus for 3 min 41 s and then came to fastboot with `current-slot` a (`slot-successful:a` yes, `slot-retry-count:a` 2; B: not successful, not unbootable, count 0). `bin/omamobile flash --from-slot-a` wrote `stallion-cam-power` and the kernel booted, SSH 5 s after the reboot, but from the initramfs: "arch: cannot mount /dev/sda34".
- **`userdata` is gone.** No ext4 magic in the primary superblock or in the backup copies of groups 1, 3, 5, 7, 9, 25, 27 and 49 (`dumpe2fs`: bad magic), no f2fs magic either, and 1 MiB samples at 0, 1, 2, 4, 8, 16, 32, 64 and 100 GiB are all high-entropy data. `tools/nv-backup -d stallion --check` against the 2026-11-26 backup: `persist` DIFFERENT; `efs`, `efs_backup`, `modem_userdata`, `modem_a`, `modem_b`, `trusty_persist` and `trusty_userdata` SAME. So stock started on slot A, mounted `persist` and replaced `userdata` on its own, as on the 9a; its modem stack wrote nothing. A fresh read-only backup was taken into a new directory from the initramfs (10 partitions, each verified against the phone).
- **What it cost:** the M2.7 install and everything put on it by hand that day (Google's firmware files, the local key in pacman's keyring, the camera data files, the test kernel's modules). All of it is on the laptop. The runbook's retries paragraph now says what would have prevented it.
- **M2.8a by hand.** With no root there was nothing to autoload, so the three drivers were copied into the initramfs's RAM (sha256 checked) and loaded one at a time, the kernel log streamed to the laptop and the cluster watchdog armed (30 s, fed every 5 s), with a fresh SSH login after each:
  - `gpio-s2mpg13`: `s2mpg15-gpio` (10 lines) and `s2mpg14-gpio` (6 lines) registered; `pp1350-cam` (sub-PMIC GPIO 2) and `cam-main-vdig` (main PMIC GPIO 0) probed, both lines driven low, both rails off.
  - `rt6160-regulator`: bound at 0x77, "pp3200-cam-bb: Bringing 3450000uV into 3200000-3200000uV"; its enable line (sub-PMIC GPIO 1) high.
  - `slg51002-regulator`: bound at 0x75, "pattern ID 0xb13103 (revision AB)", `cam-ldo1` to `cam-ldo7` registered and set to the board file's voltages (2.25, 2.8, 2.8, 2.9, 2.9, 1.2 and 1.2 V); its chip select (sub-PMIC GPIO 0) high.
  - Every camera rail reads use count 0 and `disabled`, except `pp3200-cam-bb`, which reads `enabled` with no user: the RT6160's output is on by the chip's default, and this late load came after the regulator core's cleanup of unused rails. No error, WARN or oops; no UFS error line. The torch wasn't lit (its driver wasn't loaded); both camera chips answering on its bus shows the bus is intact.
- **Pass** for M2.8a's chips and rails. Not covered: the same drivers loading at boot under a full system.
- **The root image for the reinstall.** `DEVICE=stallion KERNEL_OUT=~/omamobile-kernel/out-stallion-6g tools/build-rootfs --local stallion` passed in 18 minutes, all of its image checks ok: modules for `g8abd0aa90892`, `omamobile-device-stallion` 0.1.2, `libcamera` and omacam in it (`libcamera-tools` is not). The morning's image (modules for `g75a1acaa6d49`) is kept beside it; the installer refuses an image whose modules don't match the boot images' kernel.

### 2026-11-27: the reinstall, and the three cameras stream (M2.8 b)

Kernel `7.3.0-rc6-omamobile-push1-g8abd0aa90892`, first with the `stallion-cam` set as staged, then with the same set rebuilt with the camera pool in the `cameras` overlay. `omamobile-device-stallion` 0.1.2, `libcamera` 0.7.2-4.23.

- **The install (step 1).** Fastboot by the buttons from the initramfs (`current-slot` b, `slot-retry-count:b` 2), the dry run, then `tools/install-phone --device stallion --reinstall` with the rebuilt root image: exit 0, `userdata` in 233 s. SSH and `running` 55 s after the reboot, no failed unit, the session on the panel, the gauge at 84 % and charging. No camera driver loaded by itself with the `cameras` overlay on: the blacklist holds.
- **Put back (step 2):** Google's 18 firmware files (checksums match on the phone), the three camera data files (match), the local key, `libcamera-tools`. Wi-Fi came up on the next boot, once its firmware was there.
- **The power chips (step 3):** as M2.8a under the full system; the chips are on `2-0075` and `2-0077` here.
- **The receiver (step 4):** `phy_gs201_mipi_dcphy_rx` bound `1c100000.phy`; `gs201_csis` bound the three links ("link 0 -> WDMA context 0, 3 C-PHY trios, LRTE packet delimiters", links 1 and 6 "4 D-PHY data lanes"), three media devices. No rail in use.
- **The sensors (step 5):** `imx386 0-001a: model 0x0712`, `imx386 1-001a: model 0x0712`, `s5kgn1 3-0056: S5KGN8, model 0x08e8`. Twelve seconds later every camera rail read use count 0 and disabled, `pp3200-cam-bb` included (its first consumer turned it off). `cam -l` lists `camera@56` (back), `camera@1a` on `i2c@10890000` (back) and `camera@1a` on `i2c@108a0000` (front).
- **The first capture failed for memory, twice.** At full size: "gs201-csis 1c050000.csis: dma alloc of size 16318464 failed". At 2104x1536 the buffers were allocated and every queue was refused with EINVAL: the driver takes only buffers below 4 GiB, and they came from above. The cause is in the boot log: "cma: Failed to reserve 384 MiB". The free runs of RAM below 4 GiB are 288 and 336 MiB at most between the firmware's reservations, so the default area never exists and only the display's 64 MiB pool does. The receiver's driver takes a `memory-region`; the 7 Pro's board file gives it a camera pool, and this board had none.
- **The pool.** `cameras.dtso` now adds `camera-pool` (128 MiB, reusable, anywhere in 0xc4000000 to 0xd7ffffff, which no stock reservation and no bootloader range touches) and names it as the three receivers' `memory-region`. Written with `bin/omamobile push` (five images written and read back; the release is unchanged, so no modules), since the buttons didn't reach fastboot from the full system. After the reboot: "created CMA memory pool at 0x00000000d0000000, size 128 MiB", `CmaTotal` 196608 kB, and each receiver logs "assigned reserved memory node camera-pool".
- **Captures (step 6), as the session user, `cam -c N --capture=40 --stream pixelformat=RGB888,…`:**

  | Camera | Link | Size | Result |
  | --- | --- | --- | --- |
  | 2, ultrawide (IMX712) | 1, D-PHY 4 lanes at 1105.92 Mbps | 2104x1536 | 30.0 fps, WDMA done 48 of 50, errors 0 |
  | 3, front (IMX712) | 6, D-PHY 4 lanes | 2104x1536 | 30.0 fps, WDMA done 47 of 49, errors 0 |
  | 1, main (GN8) | 0, C-PHY 3 trios at 2740.224 Msps | 2000x1500 | 30.0 fps, WDMA done 47 of 47, 1 error at stop |
  | 2, ultrawide | 1 | 4208x3072 | 30.0 fps over 6 frames, 1 error at stop |
  | 1, main | 0 | 4000x3000 | 30.0 fps over 6 frames, 1 error at stop |

  The pictures are real: the owner held the phone up and each camera showed the room. Every camera rail was off again ten seconds after each capture. No WARN, oops or UFS error line in either boot.
- **Findings, none a stop:**
  - Pictures come out turned a quarter: no sensor node has a `rotation` ("Rotation control not available, default to 0 degrees").
  - The main camera is out of focus up close: nothing drives its lens ("No focus lens control available"); the board has no actuator node.
  - Every frame raises INT0 bit 3 on the D-PHY links (one a frame), and the C-PHY link raises it about 370 times a frame (17579 in 47 frames); frames arrive whole all the same.
  - A stream that ends on the C-PHY link, or at full size on either, logs one WDMA error 0x0404 at stop.
  - The first one or two frames of a D-PHY stream are dropped.
- **Pass** for M2.8 b's steps 1 to 6 short of omacam, which the owner judges. Not covered: a camera start (the drivers were loaded by hand and are gone at the next boot), the pool in the board file, rotation, focus, stills through omacam, a long stream.
- **Slot B's tries:** three after the install's `--set-active`, two after its boot, one after the push's reboot. The next reboot goes through fastboot by the buttons, and the buttons need working out under the full system first: the owner's Volume Down + Power did nothing there, where it had worked twice from the initramfs.

### 2026-11-27, evening: rotation, focus, fastboot without the long press, and fingerprint up to the HAL

Kernel `7.3.0-rc6-omamobile-push1-g8abd0aa90892`, image set `stallion-cam-lens-fp` (overlays `camera-power cameras camera-lens fingerprint`), `omamobile-fingerprint` 0.1.20, Google's 147 files from the owner's factory image.

- **The owner's eyes, on the reinstalled system:** omacam smooth on all three cameras, the torch lit, Wi-Fi, Bluetooth, brightness and notifications work. The rounded glass clips the corners of a full-rectangle picture: the shell needs a corner margin for this phone (not done).
- **Rotation.** Found with omacam's lens table (`~/.config/omacam/lenses.toml`, which also gives the app the ultrawide): 90 came out upside down on the back, 270 is upright on all three. `cameras.dtso` now carries `rotation = <270>`; libcamera no longer warns, and `omacam --list` reads 270 from it.
- **Focus.** While the main camera streamed, 0x24 on its bus answered as the 9a's LC898129 does (0xf010 = 7, 0xf01a = 0x00000bff; a bus timeout once the sensor is off). With `camera-lens.dtso` and `lc898129` loaded after the sensors, the lens is in the main camera's media graph, `focus_absolute` 0 to 4095 moves it (Hall readback follows), and a sweep changes the picture's sharpness, the owner's monitor sharp near 3000 to 3600. Autofocus is on for the main lens in the lens table; the owner's verdict on it is open.
- **Fastboot from the full system.** The owner's Volume Down + Power did nothing under the full system. `reboot-to bootloader` with Volume Down held from before the command reached fastboot in 13 s, `slot-retry-count:b` unchanged at 1. The same command with no key held booted slot B and spent a try: ABL ignores the reason and reads the key. So: the owner holds Volume Down, the laptop reboots, `bin/omamobile flash` gives three tries back.
- **Fingerprint, the 9a's steps:**
  - F0: `tools/nv-backup -d stallion --check` against the after-stock backup, all SAME (`devinfo` differs as expected). `mfg_data` copied read-only to the laptop: 3358720 bytes, **all zeros**, as on the 9a.
  - F2: Trusty's four modules by hand, API 5; `apploader`, `keymint` and `gatekeeper` ports open.
  - F3, F4b: `/var/lib/omamobile-fp` with `tdp.img` (the read-only copy of `trusty_persist`, sha256 as the backup), an empty 128 MiB `td.img`, `mfg_data.img`. No `persist-ss/nsp` (`persist` is f2fs and wasn't mounted).
  - **F4, the first RPMB write, on the owner's go (2026-11-27, "you have permission for the fingerprint absolutely go yes"; decision D1 = A, the stores on `userdata`):** `omamobile-fp-chroot start storage` as a transient unit, the package's unit masked. "Using 0x8000000 as max file size", both backing files found through their links, `fs_ready` and `fs_ready_rw`, "secure storage ready". No RPMB, MAC or storage error; no UFS error line.
  - F5, F6, next boot, `start bridge`: "g7b.app loaded", KeyMint (Rust) and Gatekeeper registered, `goodix-fp` bound ("irq 79, supply none"), the HAL connected to `com.goodix.fingerprint.test`, "getSensorLocation sensor0 centerX=540, centerY=1756", "radius=101", `vendor.gf.cali.state` 1, the bridge "ready" with "touchscreen range 17280 x 38784 for a 1080 x 2424 panel".
  - The HAL also logs "No SA calibration present: /dev/block/by-name/mfg_data" (`injectMtCali`, GF_ERROR_INVALID_DATA): the factory calibration is not on the phone, as on the 9a, where it came from Google's bucket by an id that `fastboot oem udfps get-cal-url` names. Whether this HAL enrols without it isn't known yet.
  - F8: one `omamobile-fp-ctl enroll` reached "FINGER NEEDED" and timed out with the screen off and no touch. Open.
- **Slot B's tries:** one. The fingerprint stack starts once a boot; the next start needs a reboot, through fastboot.

### 2026-11-27, night: a finger enrolled and matched; cameras and fingerprint start at boot

Same kernel and image set (`stallion-cam-lens-fp`), `omamobile-fingerprint` 0.1.20, `omamobile-device-stallion` 0.1.4.

- **F8, enrolment through the bridge** (`omamobile-fp-ctl enroll`, the owner's finger): FINGER DOWN, ACQUIRED 8 and 1, PROGRESS from 26 to 0 in fourteen touches and 16 s, ENROLLED. The HAL: `onPointerDownWithContext` at the touched point with `refreshRate: 120`, `onUiReady`, `readImage` GF_SUCCESS with a dwell of 93 to 96, `onAfterEnrollAlgo` GF_SUCCESS every time. **No calibration file was needed**: `mfg_data` is zeros and the HAL says so, and it enrols and matches all the same, so nothing was fetched from Google's bucket (on the 9a the TA refused enrolment without it).
- **F7, by eye:** the owner saw the circle under the finger, "in the perfect location".
- **F9:** `auth` with the enrolled finger: MATCH on the first touch (`image_quality` 50). With another finger: NOMATCH (`image_quality` 33, then 28).
- **F10, fprintd:** the bridge's test enrolment deleted, then `fprintd-enroll -f right-index-finger`: 20 stages passed with four `enroll-retry-scan`, `enroll-completed`; `fprintd-list` shows it. The lock screen opened a PAM session with `omarchy-lock-fingerprint` once and the bridge waited 30 s for a finger that didn't come: **unlock at the lock screen is not yet seen**.
- **The starts (device package 0.1.4), on the next boot with nothing sent from the laptop:** `omamobile-stallion-trusty` "Trusty's IPC device is up", then `omamobile-fp` on its own: "secure storage ready", "g7b.app loaded", the HAL and "[bridge] ready", `fprintd-list` still showing the finger; at 41 s `omamobile-stallion-camera`: "camera drivers loaded; 3 media devices", the three model IDs, `cam -l` three cameras, every camera rail off afterwards. No failed unit, no WARN, oops or UFS error line, no marker left.
- **Fastboot by one key, a second time:** Volume Down held, `reboot-to bootloader`, fastboot 13 s later with the count unchanged, `bin/omamobile flash`, three tries.
- **The owner's remarks, not acted on yet:** the buzz is cruder than stock's (one generic effect; stock plays tuned waveforms per action); on the lock screen the fingerprint target sits over the PIN pad once the pad is swiped up; the rounded glass clips the corners.
- **Open:** the lock screen's unlock; the owner's verdict on the main camera's autofocus; the lens table for omacam lives only in the owner's `~/.config/omacam/lenses.toml`; the camera pool, rotation and lens node are in overlays and belong in the board file; `persist-ss/nsp` was not copied.

### 2026-11-27, late: the AoC, the sensors, speakers and microphones (M2.10)

Kernels `7.3.0-rc6-omamobile-push1-g8abd0aa90892` (the AoC by hand), `…-gac0a6cf30a1b` (#193 and the card) and `…-g44991b059d58` (the stream-start fix); image sets `stallion-audio` and `stallion-audio2` (overlays `camera-power cameras camera-lens fingerprint aoc-sound`), flashed from fastboot by the one-key way, slot B at 2 tries before each.

- **The AoC by hand** (kernel log streamed, watchdog fed): `gsa` binds ("mailbox ready, irq 80"), `mailbox_wc` three mailboxes, `aoc_core` finds its carve-out; `echo aoc-stallion.bin > …/154b0000.aoc/firmware` gives "successfully loaded firmware version 16099865-polygon type release" and "did become online with 94 services" in under a second, `/dev/acd-com.google.usf` appears, and `snd_soc_tas2781_i2c` binds both amplifiers. Two lines to look at later: "unsupported dmic power list, err = -22" and "failed to register acpm aoc reset callback". No oops, no UFS line; fingerprint stayed up.
- **Sensors:** `omamobile-sensors` 0.2.2 with the registry from the owner's factory image (`stallion_common.reg` and three board files) finds the accelerometer, light, proximity, compass and gyroscope ("sensors: accel (handle 29), light (handle 41), proximity (handle 23), compass (handle 50), gyro (handle 30, 12-400 Hz)"). Claimed over D-Bus with the phone flat on a desk: tilt `face-up`, 1.2 to 1.4 lux, proximity far, heading about 151°. Rotation in the shell is the owner's to try.
- **The card:** no card on the first kernel: the published tree has no card node for zumapro (the 9a's is in the open #193). With #193 and the 10a's node, `systemctl restart omamobile-stallion-aoc` brings up `google,stallion-aoc-snd-card` with the EP PCMs in stock's order, and PipeWire shows "Built-in Audio Speaker" and "Built-in Audio Microphone".
- **Nothing played, and why.** PipeWire's first plays were silent, and `aplay` of 24000 frames blocked and ended with EIO. With `ring_debug`: "prepared: written 4018143232 read 4018143232", then "started: written 4018239232 read 4018239232": the 96000 bytes written before the start are counted as read at the start. The AoC's log (`/dev/acd-logging`) accepts every command (0x00ce, 0x012a, 0x00c9 with rc 0), then "DeepBuffer, ZeroEP 480 frames" and all-zero `spkr_pre` levels; the F1 mailbox counted the three command replies and no period interrupt; `hw_ptr` stayed 0. So this firmware empties an entry point's ring when its source turns on, the driver waits for a period interrupt, and the AoC has nothing to play. `ep_setup2=0` changed nothing. With the stream started after its first small write (`aplay -R 1 --period-size=960 --buffer-size=3840`) the tone played, the owner heard it, and the phone's microphones recorded it at -26 dBFS. The 7 Pro's firmware (14022723) keeps the ring over the start ([AOC-PLAN](../cheetah/AOC-PLAN.md) C7d-4), so the driver's order is not the cause.
- **The fix** (kernel `44991b059`): at the start, when none of what was queued is left, the driver copies those bytes back out of the ring, writes them again and counts the position from there. Through PipeWire on the next boot: "prepared: written 8388608 read 8388608", "started: written 8404992 read 8404992", "requeued: written 8421376 read 8404992", then period interrupts with the read counter following. A ring whose bytes are still queued is left alone, so the 7 Pro's and the 9a's behaviour should not change; that is not tested on either.
- **Stereo.** With linux-firmware's first TAS2572 profile on both amplifiers, the left channel came out of both speakers and the right out of neither (-89 dBFS at the microphones against -26). TI's files are a pair: register 0x09 is 0x1e in `tas2572-1-1amp-reg.bin` (mono, left) and 0x2e in `tas2572-2-1amp-reg.bin` (mono, right). Stock's mixer paths call the amplifier at 0x48 left. With the second profile on the bottom amplifier (device package 0.1.6), through PipeWire at 60 %: a left-only tone reads 10 dB stronger at microphone 1 and a right-only tone 9 dB stronger at microphone 0, the same two patterns the top and the bottom amplifier gave when each played alone. The 9a's notes use the first profile for both; it may have the same fault.
- **Microphones:** both record (EP1 capture, microphones 0 and 1, 22 dB); a quiet room reads -62 dBFS.
- **At boot** (device package 0.1.6, kernel `…-g44991b059d58`, nothing sent from the laptop): the Trusty start, the AoC start ("up: Services : 94"), the sensor proxy with five sensors, `omamobile-fp` and the card were all up 30 s after the boot. `tools/phone-smoke`: every row ok (sound card `googlestalliona`, sensors Accelerometer AmbientLight Proximity); the one first-boot failure it lists, `systemd-backlight@backlight:19440000.dsi.0`, is from the install's first boot.
- **Not covered:** loudness (the sink is capped at -10 dB as on the 9a, and no protection path runs), the earpiece mode, call audio, Bluetooth audio, a headset on USB-C, and the two `aoc_core` lines above. The battery reads 84 % with the charger at "Full" (4.32 V): not looked at yet.

### 2026-11-27, night: the charger stops at 84 %, and why (M2.11)

Kernel `7.3.0-rc6-omamobile-push1-g44991b059d58` for steps 1 to 5, with the charger driver rebuilt as a module against that build and loaded over the running one (the kernel then reads tainted by an out-of-tree module, until the next boot); `7.3.0-rc6-omamobile-push1-g5ed053b67bd6` (image set `stallion-charge`, the same device tree, two commits on `omamobile-stallion-charge-test`) and `omamobile-device-stallion` 0.1.7 for the boot at the end.

- **Found.** The gauge at 84 % (4442 of 5250 mAh), 4.327 V, the charger "Full" (`CHG_DETAILS_01` 0xb4, done). `CHG_CNFG_04` 0x23: a 4.35 V float voltage. `CHG_CNFG_02` 0x1d (1.93 A), `CHG_CNFG_09` 0x13 (500 mA, the charger's own choice of the input limit on), `CHG_CNFG_08` 0x05 (the thermistor's JEITA on), the over-current protection's control (0x20) 0. 0x13 and 0x05 are the reset values in Google's register file; the float voltage and the current are not (0x14, 4.2 V, and 0x07 there), so the bootloader or the chip's OTP sets them. Stock's table is in the runbook above.
- **Step 2, the module with the options off:** as before, `constant_charge_voltage` 4350000.
- **Step 3, `temp_guard=1`:** "found float 4350 mV, charge 1933090 uA", "battery 30.8 C, 4323 mV: band 20-44 C, float 4500 mV, charge 2000000 uA"; `CHG_CNFG_04` 0x32, `CHG_DETAILS_01` 0xb1 (fast charge), the gauge "Charging". On the laptop's port 0.10 to 0.16 A reached the battery (500 mA in, the screen on).
- **Step 4, unloaded and loaded with both options:** 0x23 in between; with the load, "no reading from max77779-battery: charging inhibited" for 2 s, then the band line: the gauge answers a moment after the charger registers, and the guard holds charging off until it does. The laptop's port advertises nothing (`power_operation_mode` default, `current_max` 0) and `CHG_CNFG_09` stayed 0x13.
- **Step 5, 14 minutes on the owner's USB-C charger (a 65 W one):** PD at 5 V 3 A, "the source advertises 3000000 uA: input limit 3000000 uA". The gauge read 1.92 A into the battery, the guard's cap, falling from 4.45 V at the gauge (constant voltage, `CHG_DTLS` 2) to 0.93 A at 4.465 V; 85 to 91 %; the battery between 30.2 and 30.9 C, the SoC zone at 40. Back on the laptop: "the source advertises no current: input limit as found", 0x13, and USB networking returned by itself after the replug.
- **At boot, flashed with the owner's Volume Down:** `temp_guard` and `follow_source` Y from the package's options, "found float 4350 mV" at 3.5 s (so the shutdown's write-back or the bootloader had put it back; which isn't told apart), the 2 s without a reading, then "battery 31.1 C, 4394 mV: band 20-44 C, float 4500 mV". The system `running`, no failed unit, the AoC at 94 services, `omamobile-fp` and the sensor proxy active, no UFS error line.
- **Not covered:** a charge to 100 % and the charger's own end of charge; the bands other than 20-44 C (nothing was cooled or heated); a source at Type-C 1.5 A or 3 A without PD; a reset with the guard on (whether the bootloader rewrites the float voltage); charging through a sleep, when nothing reads the temperature; the 9a, which has no table in the driver.

### 2026-11-27, night: the first sleeps (M2.12)

Kernel `7.3.0-rc6-omamobile-push1-g5ed053b67bd6`, device package 0.1.7, on the laptop's cable, the owner at the phone, the kernel log streamed. Each sleep through `systemctl suspend` with an RTC alarm set first (`rtcwake -m no`), one at a time from a transient unit that writes its record to `/var/log/omamobile/sleep-first.log`.

- **Six sleeps with a 45 s alarm** (one, then five in a row with 20 s awake between): all woke on the alarm. `PM: suspend entry` to `exit` 44.0, 43.7, 43.2, 43.1, 43.1 and 43.0 s; `pm_wakeup_irq` 56, the main PMIC's interrupt, each time. Each sleep began about 3 s after its alarm was set.
- **One sleep ended with the Power key** (a 120 s alarm as the net; the owner pressed Power about 10 s after the screen went dark): awake after 24.8 s, `pm_wakeup_irq` 59, the Power key. The owner: the lock screen lit at once.
- **After every wake:** no "link startup failed", "Host init failed", I/O error or UFS error-handler line, no oops; `suspend_stats` 7 successes, 0 failures; the AoC at 94 services; `omamobile-fp` and the sensor proxy active; no failed unit; Wi-Fi connected again within 15 s (the hook unloads brcmfmac for the sleep and loads it afterwards, as no keep flag is set), a ping through it answered after the first. The charger's guard carried on (the same float voltage and band after each wake).
- **One line at every resume,** `exynos-ufshc 13200000.ufs: dme-set: attr-id 0x4021 val 0x1 failed 0 retries`, followed by "Power mode changed to : FAST series_B G_4 L_2" and no error: seven of seven. The 8 Pro's and the 9a's sleep plans record the same line ([husky SUSPEND-PLAN](../husky/SUSPEND-PLAN.md), [tegu SLEEP-PLAN](../tegu/SLEEP-PLAN.md)); not looked into here.
- **The fingerprint on the lock screen** (the owner, the same evening, before these sleeps): the enrolled finger unlocks it.
- **Rotation** (the owner, later that night): with the rotation lock tile off the screen turns with the phone, at once.
- **Pass** for the runbook's first three steps. **Not covered:** a sleep longer than two minutes, the cable out, the shell's auto-sleep, Wi-Fi kept across the sleep, sound and the cameras after a wake, a finger on the sensor after a wake, a tap to wake.

### 2026-11-27, night: the speakers stop getting louder (still open, below)

Kernel `7.3.0-rc6-omamobile-push1-g5ed053b67bd6`, `omamobile-audio` 0.5.20. The owner: below about a quarter of the volume slider the speakers get quieter, above it nothing changes.

- **Measured.** 440 Hz tones straight to EP6 (`aplay -D hw:0,5`, PipeWire's sink idle) at -60 to -10 dBFS in 10 dB steps, recorded on the phone's microphones: the tone reads -58 to -54 dBFS at the bottom microphone and -56 dBFS at the top one from -50 dBFS up, and lower only at -60 dBFS.
- **The AoC's log names the place.** Its `F1: spkr_pre:` lines follow the input (sample values near 12M, 123M and 390M for -40, -20 and -10 dBFS), and `F1: spkr_post:` shows the same sine at about 5.1M, about -52 dBFS of full scale, every time. So the AoC's speaker stage limits the sink at about -52 dBFS; the amplifiers and PipeWire's -10 dB ceiling are not what the owner hears.
- **Tried:** `AoC Speaker Mixer ASP Mode` from `ASP_ON` to `ASP_BYPASS` (put back): `spkr_post` unchanged. `Audio Sink 0 Processing State` reads Active and has no write in the driver. The AoC's log has no error line at a playback start.
- **Against the 9a:** its notes have a -20 dBFS tone at -24 dBFS at its microphone with the same amplifiers, drivers and profile ([tegu NOTES](../tegu/NOTES.md), the 2026-10-26 audio entry), so the 9a's AoC does not limit this way. The firmware and its board configuration differ (`STA5` here).
- **Open:** what stock sends the AoC that lifts or sets this limit (its amplifier driver's tuning, the audio HAL, an AoC plugin's preset). Until then the speakers play, quietly.

### 2026-11-28: the amplifiers' sense slots (not the cause of the limit: see the evening entry below)

Kernel `7.3.0-rc6-omamobile-push1-g445ca66d2019`. The limit is the AoC's speaker protection, fed the amplifiers' sense data from the wrong places.

- **What runs in the AoC's speaker sink** (from the strings in the owner's `aoc.bin`, CP4A.261105.040.A1): one processing stage, TI's speaker protection (`asp_prot.cc`, block 16 `ABLOCK_SPEAKER`, component 29 `ASP_ID_PROT`). `AoC Speaker Mixer ASP Mode` is component 2 (Waves), which is why its bypass changed nothing. At every stream start the AoC's log reads "Prot init", "ti default static parameters size (L: 2412 R: 2412)" and "internalinit done": it protects on TI's default parameters, with no calibration (stock's HAL sends its tuning and calibration to this component; we send nothing).
- **Where the sense data goes.** The protection reads each amplifier's voltage, current and battery voltage from the TDM 0 return in fixed places. Stock's tuning for the TAS2572s (`24_TDM_02_16_1`, per amplifier) sets page 0 registers 0x0d, 0x0e and 0x0f (bit 6 on, bits 5-0 the slot in 8-bit units) to 0x40, 0x48 and 0x4a on the top amplifier and 0x44, 0x4c and 0x4e on the bottom one. linux-firmware's profiles leave 0x42, 0x40 and 0x04 (battery off) on the top and 0x46, 0x44 and 0x04 on the bottom: read back from both amplifiers. So the AoC read a current where it expects a voltage, nothing where it expects the current and the battery, and held the output down. Before device package 0.1.6 both amplifiers ran the first profile, and the output was not capped (the bottom one's data then lay on the top one's).
- **The test** (an 8 s -30 dBFS tone straight to EP6; 3.5 s in, stock's six values written to the two amplifiers over I2C, `i2cset -f`, book and page read as 0 first; the profile's values written back after the tone): with the same input (`spkr_pre` peak 27.59M), `spkr_post` went from 5.38M (-14.2 dB) to 23.93M (-1.2 dB) at the first log line after the write, and stayed there to the end of the tone. No AoC error line.
- **The fix**: the kernel's tas2781 driver now takes `ti,vmon-slot-no`, `ti,imon-slot-no` and `ti,vbat-slot-no` on a node with one TAS2572 (single values: the first two names already have that type in the TAS2770 and TAS27xx bindings), and sets them after the profile at every power-up (the driver re-applies the profile at each stream start, so register writes from userspace don't last; TI's licence allows their files to be shipped only unchanged, so the profiles stay linux-firmware's). The 10a's board file gives stock's slots. Local branch `omamobile-stallion-amp`, on top of `omamobile-stallion-modem`: `12ea8a514` (the binding), `c23092af9` (the driver), `f4390efbb` (the board); built; `tools/kernel-pr-check --build` passes in the `omamobile-build-dt` container (checkpatch, W=1, dtbs_check, dt_binding_check) but for the human sign-off. Not booted yet.
- **What this does not give**: stock's protection. The AoC still runs TI's defaults with no calibration of these speakers, so treat them as unprotected, as on the 9a, and keep the speaker sink's -10 dB ceiling. Stock's tuning and calibration commands (component 29: tuning keys 18 and 19, calibration 20, driver mode 25, library mode 17) are the next step, then a level check against stock's.
- Next: boot the branch (a flash, the owner's go), the tone series at -60 to -10 dBFS again, and the owner's ears through the volume slider.

### 2026-11-28, evening: the sense-slot kernel booted; the limit stays

Kernel `7.3.0-rc6-omamobile-push1-gf4390efbbee1` (branch `omamobile-stallion-amp`), images with `camera-power cameras camera-lens fingerprint aoc-sound modem-cpif modem-spmi`, flashed from fastboot; the modem off for the boot.

- **The fix does what it says.** Both nodes carry the three properties, the driver logs no warning, and during playback the amplifiers read stock's values (top 0x40, 0x48, 0x4a; bottom 0x44, 0x4c, 0x4e), so the driver's write after the profile holds across stream starts.
- **The loudness doesn't change.** Tones straight to EP6 at -60 to -10 dBFS in 5 dB steps, recorded on the phone's microphones in raw mode: the 440 Hz tone reads -64.5 dBFS at -60, -57.6 at -55 and -54.2 at -50, then -53 to -55 dBFS at every step up to -10 (the room alone: -85 and -74 dBFS). That is the 11-27 measurement above again. With the slots changed back to linux-firmware's mid-tone (a 9 s -20 dBFS tone, written over I2C at 4.5 s), the microphones read the same -54 to -55 dBFS in both halves.
- **The earlier test was wrong.** A 440 Hz tone at 48 kHz puts exactly 440 cycles in each second, and the AoC logs one 8-sample `spkr_pre`/`spkr_post` snippet about once a second, so every snippet of a tone falls at the same point of the wave and a single tone's snippets are all identical. The jump in `spkr_post` after the I2C write (5.38M to 23.93M) was most likely the snippet landing at another point of the wave, not a level. With 440.4 Hz the snippets walk across the wave: `spkr_pre` peaks at 2.1M, 21.4M, 67.6M, 214.6M and 679.0M for -60, -40, -30, -20 and -10 dBFS (the input exactly), and `spkr_post` peaks at 7.7M at -60 dBFS and 9-11M from -55 dBFS up. So the speaker stage's output stays within about 3 dB over 50 dB of input, louder than its input at the bottom: it behaves like an automatic gain control or a leveller rather than a ceiling, and no line in the AoC's log at a stream start names it (the protection's "Prot init" appears once, at the first stream).
- **Kept:** the three commits are still right for the TAS2572s (they put the sense data where stock's tuning puts it, which the protection will need once it gets stock's tuning), but they don't explain or lift the limit. Not for the release kernel until the protection path is understood.
- **Open:** which stage evens the output out, and what stock sends to turn it into its normal behaviour. The candidates are the protection's tuning and calibration (component 29: keys 18 and 19 from the tuning file, 20, 25 and 17) and the speaker sink's own settings. The 9a reads about 30 dB more at its microphone for a -20 dBFS tone with the same amplifiers.

### 2026-11-28, night: the cause, the amplifiers' TDM transmit setting

Kernel `7.3.0-rc6-omamobile-push1-gf4390efbbee1`, tones straight to EP6 as above, the microphones in raw mode; everything below written over I2C or to the AoC at run time, undone by the next stream start (the amplifiers) or the next boot (the AoC).

- **The protection's own readings.** Stock's HAL reads the protection's state with `CMD_AUDIO_OUTPUT_GET_PARAMETER` (211) on `/dev/acd-audio_output_tuning`, keys 21 and 23 (each speaker's resistance, Q19) and 22 and 24 (temperature, Q19); key 17 is the library mode. At rest: 6.01 and 7.11 ohm, about 20 C, library mode 0 (stock sets 2 for the speaker, 0 for the earpiece). Three seconds into a -30 dBFS tone: 7.9 and 8.0 ohm, and the temperatures climb to 90-115 C top and 50-67 C bottom within seconds, falling back to about 21 C within 20 s of rest. A quiet tone can't do that to a coil: the protection misreads the resistance, takes the speakers for hot and holds them down, from the first second.
- **Stock's sequence alone doesn't help.** The tuning (keys 18 and 19, the two 2412-byte channels of the 10a's own `ti_sp_tuning.bin` from offset 88; `CMD_AUDIO_OUTPUT_SET_PARAMETER_BULK` (210) after the payload `{key, size, data}` is written to `/dev/acd-audio_bulk_tx` in a 16 KiB buffer), the calibration (key 20, stock's defaults 5.815 and 6.88 ohm at 25 C, each channel `{re, temp, done}`), the op mode (key 25, `{0x20010f0e, 3}`) and the library mode (key 17 = 2): all taken, the AoC's log reads "update left tuning: 2412", "apply calibration data", "op mode value: 3", "set library_mode_: 2". Still -54 dBFS at the microphones, now 115 and 67 C.
- **The amplifiers' TDM_CFG4** (page 0, 0x0c; the TAS2770's field names, the same layout): linux-firmware's profiles leave 0xf3 on the top amplifier and 0x13 on the bottom one, a TX offset of one bit clock, and on the top one the bus keeper on; stock's tuning sets 0x91 on both (no offset, the last bit driven for half a cycle, no keeper) for two amplifiers sharing the line. With 0x91 written during a tone the readings fell to 5.98 and 7.18 ohm, and the -30 dBFS tone went from -54.4 to -31.9 dBFS at the microphones within two seconds, 22 dB more, with the protection at 34 and 37 C. 0x11 (no offset, no keeper, bit 7 off) gave 6.8 and 7.5 ohm. The receive side's offset (0x08, 0x82) is right: stock's 0x80 made the tone 6 dB quieter. Raising the analog gain (0x07, 0x05 to stock's 0x08) changed nothing at the microphones, as a protection that holds the speaker's voltage would.
- **The fix.** Kernel, on `omamobile-stallion-amp` after the slot commits: `9bfa8b948` (binding: `ti,tx-offset`, `ti,sdout-shared` for a node with one TAS2572), `ea6401f64` (driver: TDM_CFG4 set after the profile at every power-up, with the slots), `a0c2d0c1f` (the 10a's board: offset 0, line shared). `tools/kernel-pr-check --build` in the `omamobile-build-dt` container passes but for the human sign-off; built as `7.3.0-rc6-omamobile-push1-ga0c2d0c1fd5b`, not booted yet. Userspace: `omamobile-device-stallion` 0.1.12's `stallion-speaker-tuning` sends stock's sequence after the AoC start, with the owner's tuning file (`tools/extract-vendor-firmware -d stallion` now stages it); run on the phone by hand, the AoC took all five commands.
- **Not covered:** the factory calibration (stock's `speaker.cal` in `persist`; the defaults stand in), the analog gain stock's tuning expects (17 dB, `music_17dB_stereo`; ours is the profile's), stock's other profile registers (0x03, 0x04), the earpiece mode, and the owner's ears.
- Next: flash `ga0c2d0c1fd5b`, then at boot without the tuning and after it: the tone series, the protection's readings, the owner on the volume slider.

### 2026-11-28, night: the fix booted; the speakers follow the volume

Kernel `7.3.0-rc6-omamobile-push1-ga0c2d0c1fd5b` (images with `camera-power cameras camera-lens fingerprint aoc-sound modem-cpif modem-spmi`), `omamobile-device-stallion` 0.1.12, the modem off for the boot. The tone series straight to EP6, 440.4 Hz, 3 s per step, the microphones in raw mode (top and bottom microphone, dBFS of the tone):

| Input | Before (11-28 evening) | The kernel fix, TI's defaults | And stock's tuning (0.1.12) |
| --- | --- | --- | --- |
| -60 | -64.5 / -64.7 | -62.8 / -61.8 | -61.1 / -61.0 |
| -50 | -54.2 / -53.6 | -52.8 / -52.0 | -53.1 / -52.3 |
| -40 | -54.4 / -53.7 | -44.6 / -43.9 | -43.8 / -43.4 |
| -30 | -54.5 / -53.9 | -36.5 / -36.1 | -35.8 / -35.2 |
| -20 | -52.8 / -49.5 | -24.4 / -24.0 | -24.0 / -23.8 |
| -10 | -53.8 / -52.3 | -17.3 / -18.2 | -10.1 (the microphone clipped) / -23.4 |

- **The amplifiers** held TDM_CFG4 0x91 and stock's slots during playback, set by the driver after the profile; no warning in the log.
- **Without the tuning** (the unit skipped, no file) the protection stays in library mode 0 on TI's defaults, and its readings (6.01 and 7.11 ohm, about 20 C) don't change during playback.
- **With it** (the file installed where `tools/extract-vendor-firmware` puts it, then `systemctl start omamobile-stallion-speaker-tuning`: all five commands taken): library mode 2; 6.04 and 6.87 ohm at rest against stock's calibration of 5.815 and 6.88; about 24 and 21 C after the steps up to -20 dBFS; 7.25 and 8.10 ohm, 75 and 67 C, after the -15 and -10 dBFS steps. So the protection now tracks the coils and works at the top of the range, where the bottom microphone reads 5 dB under the run without it. The top microphone clipped at -10 dBFS (peak 0 dBFS), so that step says nothing.
- **Pass** for the cap. **The owner's ears** (music through PipeWire, the volume slider from the bottom to 100 %): quieter towards the bottom, loud at the top but not too loud, no clipping at 100 %; keep `omamobile-audio`'s levels as they are. **Not covered:** a long loud play under the protection, the factory calibration, and a boot that runs the unit by itself.

### 2026-11-28, night: sound, cameras and fingerprint in the board file

Laptop only. The five overlays that turned them on (`camera-power`, `cameras`, `camera-lens`, `fingerprint`, `aoc-sound`) are now in `zumapro-stallion.dts` itself: kernel `05bf2856a` on `omamobile-stallion-amp`, the camera pool, the receivers, the cameras' buses, USIs and sysreg, the rotation and the main lens included. The board's DTB with only `modem-cpif` and `modem-spmi` applied has the same nodes and properties as the one the phone ran with all seven, phandle numbers aside (both decompiled and compared with every number masked: no difference). `tools/kernel-pr-check --build` passes but for the sign-off. So a build from this branch needs only the two modem overlays (`DTB_OVERLAYS="modem-cpif modem-spmi"`), and one built without any still has sound, cameras and fingerprint. The overlay files stay for older branches; on this one they change nothing. Not booted yet: it goes with the next flash.


### 2026-11-28, night: the board file booted; the lock and the dock on the 10a's screen

The shell and Omarchy packages ran as local builds numbered 0.2.159 and 0.1.52 (the lock's change as patch 0034); after the rebase onto the project's 0.2.163 and 0.1.56 they are 0.2.164 and 0.1.57, the patch is 0038, and the corner setting moved to the shell's own environment (`/usr/lib/omamobile/shell-env.d`, the project's patch 0034).

Kernel `7.3.0-rc6-omamobile-push1-g05bf2856a6a6` (linux-omamobile `omamobile-stallion-amp` at `05bf2856a`, sound, cameras and fingerprint in `zumapro-stallion.dts`; image set with only `modem-cpif modem-spmi`), flashed through fastboot by one key (Volume Down held, `reboot-to bootloader`, `bin/omamobile flash`): three tries on slot B again. `omamobile-device-stallion` 0.1.13, `omamobile-shell` 0.2.159, `omamobile-omarchy` 0.1.52.

- **The first boot with nothing sent from the laptop:** `running`, no failed unit; the sound card `googlestalliona` up; `omamobile-stallion-speaker-tuning` at 21:13:01 with all five commands taken (tuning channels 18 and 19, calibration 20, op mode 25, library mode 17), so stock's tuning now reaches the protection at every boot; the camera start at 41 s, three media devices and `cam -l` three cameras; `omamobile-fp` active. No oops, WARN or UFS error line.
- **The owner's photos of the shell on this screen** (before the fixes): the lock's PIN field, 381 px, was wider than the 360 px screen; the line above it ran into the small clock, which sat under the camera cutout; "Emergency call" and the glance's hint lay on the fingerprint mark (the lock took the sensor to start at 66 % of the height, the 10a's starts at 68 %); the dock's search pill lost its lower corners to the rounded glass. `omamobile-omarchy` 0.1.52 (patch 0034) lays the PIN view out around the sensor the fingerprint bridge reports and fits the field to the width; `omamobile-shell` 0.2.159 and this package's `OMAMOBILE_SCREEN_CORNER_RADIUS` keep the pill on the glass ([NOTES](NOTES.md), the screen's shape). The owner, after a shell restart: the lock "looks better now". The dock's change is read at login, so it shows from this boot.
- **omacam:** the 10a's lens table is built into omacam (`data/stallion.toml`, chosen by the device tree's compatible; on the owner's Forgejo until it goes upstream). A test build's `--list`, with the owner's own table set aside, found main, ultrawide and front with rotation 270 from the device tree.

### 2026-11-28, late: a charge to full (M2.11)

The same boot (`g05bf2856a6a6`, `omamobile-device-stallion` 0.1.13 with `temp_guard=1 follow_source=1`), on the laptop's cable through the evening's sleep tests, read-only between two of the overnight sleeps.

- **The charger's own end of charge** [V]: `max77779-charger` status Full at a float voltage of 4500000 µV (the guard's, 20-44 C band); the gauge Full, 99 %, 4.463 V, -6 mA. UPower: `fully-charged`, 22.57 of 22.64 Wh, 28.3 C. The bootloader's float voltage stopped this pack at 84 % (4.33 V) the night before; with the guard it fills.
- **Not covered:** the time it takes from low on the USB-C PD charger, and the bands other than 20-44 C.

### 2026-11-29: the torch, by the owner

- **The torch lights** [V, the owner]: on the 2026-11-28 boot (`g05bf2856a6a6`, `omamobile-device-stallion` 0.1.13), turned on and off from the phone. This settles the open question of 2026-11-27 ("whether the LED lit is the owner's to confirm").

### 2026-11-29: the rebased kernel, and a power off

- **The rebased kernel booted** [V] (`7.3.0-rc6-omamobile-push1-gd40999182c02`, `bin/omamobile flash`): no failed unit; Wi-Fi, Bluetooth, the sound card and all three cameras (after the camera timer) came up as before. Then from the branch: `omamobile-shell` 0.2.164, `omamobile-omarchy` 0.1.57 (36 patches applied; it refuses a shell older than 0.2.162, so the shell went first), `omamobile-audio` 0.5.21, `omamobile-modem-sit` 0.3.52, `omamobile-sensors` 0.2.3, and `omamobile-device-stallion` 0.1.13 reinstalled.
- **`systemctl poweroff`** [V]: from a transient timer (`systemd-run --on-active=40`; with the timer's default one-minute accuracy it fired 66 s later, the second the owner plugged the cable back in). The journal reached `Reached target System Power Off` and `Shutting down`. Nothing in pstore.
- **Off with the cable in** [V, the owner]: the screen stayed black and took no taps, and the phone did not come onto USB. No charging screen, no boot. In fastboot afterwards (Volume Down + Power), `slot-retry-count:b` still read 2, so the power off and the time off spent no try. Whether the 10a charges while off is not known: the battery was at 100 %.
- **What follows:** an off 10a waits for its Power key, so upower's critical action can be a power off as on the 7 Pro (`omamobile-device-stallion` 0.1.14). Slot B was flashed again from fastboot to put its tries back to three.

### 2026-11-29, evening: the owner's checks

The boot after the power off (`gd40999182c02`, `omamobile-device-stallion` 0.1.14), on the charger.

- **Haptics** [V, the owner]: three feedbackd events (`fbcli -E button-pressed`, `message-new-instant`, `phone-incoming-call`) all played. The owner: they feel like buzzing, not the sharp tap stock gives, and the last two (the double pulse and the one-second buzz) made the film on the screen audible; the short one didn't. This is the driver as designed, not a 10a fault: `cs40l26-vibra` plays every effect through the firmware's buzz generator at the LRA's f0 ([HAPTICS-TORCH-PLAN](../cheetah/HAPTICS-TORCH-PLAN.md) 1.3, on the 7 Pro too); stock's clicks are the wavetable's RAM and ROM effects, which it doesn't play yet. The 10a's f0 is stock's default (170 Hz, from the board overlay), not this phone's calibration. What would help, in order: clicks from the wavetable (a driver change for every CS40L26 phone), the phone's own f0 at boot, and shorter vibration patterns in a feedbackd theme.
- **Cameras** [V, the owner]: in omacam the main camera's autofocus and tap to focus both end sharp, near (about 10 cm) and across a room; slower than stock.
- **NFC** [V, the owner]: with neard's poll loop started (`StartPollLoop Initiator` on `nfc0`), a tag held to the back was found as soon as the owner held it there, NFC Forum type 2 (MIFARE), and neard read its one NDEF record: a UTF-8 text record. Polling stopped by itself after the read; no NCI or I2C error in the kernel log.
- **S5 started**: the shell's auto-sleep turned on (`omarchy-toggle omamobile-sleep on`) for the owner's daily use. `omamobile-sleepd`: "sleep 30 s after the screen goes off behind a secure lock".

### 2026-12-01: changes from the review before filing

Laptop only. A review of the branches before they were filed found changes that would have touched other phones, and a few faults. What changed after the runs above, and what still needs the 10a:

- **The lock's layout around the sensor is opt-in** (omamobile-omarchy patch 0038): only with `OMAMOBILE_LOCK_AROUND_SENSOR=1` in the shell's environment, which `omamobile-device-stallion` sets. Without it no phone's lock moves; `test/lock-glance` checks that on the 7 Pro's and the 10a's screens. **Re-check on the 10a**: the lock as on 2026-11-28 once the device package with the setting is installed and the shell restarted.
- **The modem's roaming byte has a setting of its own** (omamobile-modem-sit `[data] modem_roaming`, off by default); the 10a's device defaults turn it on, so its eSIM gets the same byte as in M6.1 and no other phone changes.
- **GNSS:** the namespace PID fix in `omamobile-vendor-chroot` is left to open #864, which carries it; the 10a's GNSS start doesn't use it.
- **The descriptor applies `modem-cpif`** (`DTB_OVERLAYS`), as the image that carried mobile data did. `modem-spmi` and the SPMI bus's kernel commits are not filed: the modem reached ONLINE with their drivers blacklisted. **Re-check on the 10a**: the modem to ONLINE with `modem-cpif` alone.
- **Kernel, for the other phones:** brcmfmac's 6 GHz band and external SAE only on the BCM4383; the AoC's requeue only where the AoC node is zumapro's; the charger's `charge_behaviour` writes touch the mode only on a change, as before (the 9a's OTG rule).
- **Kernel, for the 10a:** after a missing gauge reading the temperature guard takes the next reading as it is, instead of keeping 2 C of hysteresis from "no reading". The gauge loads after the charger at every boot, so the old rule could hold charging off at boot between 18 and 22 C. **Re-check on the 10a**: the guard's first band at boot (`dmesg | grep max77779`), on the charger.

The package versions in this record are those of local builds as the phone ran them; the filed pull requests carry their own numbers.

### 2026-12-01, evening: the re-checks on the filed tree

Kernel `7.3.0-rc6-omamobile-push1-gde3d936a744d-dirty`: the eight filed kernel pull requests merged onto `omamobile` (linux-omamobile #322 to #329; the one conflict, in the TAS2781 binding, taken from the sound branch), plus one line the build showed missing (below). The image set from `bin/omamobile images` with the descriptor's `modem-cpif` alone. The phone had been found off (MODEM-PLAN, 2026-11-30) and came to fastboot by Volume Down + Power at `slot-retry-count:b` 1; `bin/omamobile flash` gave three again, `modules-push`, the device package, `omamobile-omarchy` and `omamobile-modem-sit` reinstalled from this branch, then `systemctl reboot`.

- **The build** [V]: modpost refused `brcmfmac-wcc.ko`: the wcc vendor module calls `brcmf_feat_is_enabled()`, which the review's 4383-only gate added and brcmfmac didn't export. Exported with `BRCMF_EXPORT_SYMBOL_GPL`, folded into the commit that needs it (#323). The pull request checks build the touched files with `W=1` but don't link modules, so they missed it.
- **The boot** [V]: `running`, no failed unit, on the cable.
- **The charger guard's first band at boot** [V]: "found float 4350 mV" at 3.3 s, then "battery 30.1 C, 3729 mV: band 20-44 C, float 4500 mV, charge 2000000 uA" at 9.3 s, the gauge's first reading: the band was taken as it was, no hysteresis from the time without a reading. Before the gauge loaded the guard held charging off and logged "battery 0.0 C: charging inhibited" three times, a reading it didn't have; the log now says nothing until a reading comes (folded into #325's guard commit). Run after the refill below: "temperature guard on" at 3.5 s, then nothing until "battery 32.2 C, 3724 mV: band 20-44 C" at 9.6 s.
- **Wi-Fi** [V]: connected on 6 GHz (channel 85, 80 MHz) with WPA3.
- **Sound** [V]: the AoC card's PCMs listed.
- **The lock around the sensor** [V, the owner]: the shell has `OMAMOBILE_LOCK_AROUND_SENSOR=1` from the device package; the PIN view ends above the sensor with "Emergency call" below it, as on 2026-11-28.
- **The modem with `modem-cpif` alone** [V]: the start refused at first (two unclean ends, the second the hang of 2026-11-30); with the owner's yes the latch was cleared and the boot unit started: ONLINE at 159 s (the start about 25 s before), registered (roaming, LTE), the bearer up, and over `rmnet0` alone 3 of 3 pings and an HTTPS request answered 200. Then `systemctl stop omamobile-stallion-modem`: OFFLINE, the markers removed, no UFS error handler pass, no failed unit.
- **NV partitions** [V]: `tools/nv-backup -d stallion --check` against the 2026-11-27 backup before the modem start: all SAME (`devinfo` differs, as after any flash).
- **Slot B's tries:** three after the flash, one spent by each of the two boots: one left. Then the owner held Volume Down, `reboot-to bootloader` reached fastboot in 12 s with the count still 1, and `bin/omamobile flash` wrote the same tree with the guard's log fix (`modules-push` first, the same release): three, and its boot left two. That boot: `running`, no failed unit.

### 2026-12-03, night: the maintainer's review, on the phone

Kernel `7.3.0-rc6-omamobile-push1-g5b6673e9ccd9`: the pull requests' heads after the maintainer's review of 2026-12-02, merged onto `omamobile` (#328's stack, which carries #326, #193, #322 and #324; #327's, which carries #164; #329, #323 and #325). The one conflict, the board file between #327 and #328, resolved as before. Before it, the 2026-12-01 boot had run 26 h.

- **Before the reboot** [V]: `tools/phone-smoke` on the old boot (the report is in derekross/omamobile#1184's description). libcamera listed no cameras: the sensors' and lens's subdevice nodes had 5 udev properties where the receivers' had 11, and libcamera waited for them. `udevadm trigger --subsystem-match=video4linux --action=add` brought all three back. On the new boot all seven nodes have 11 and the cameras list at once. Why the long boot lost them isn't known.
- **The flash** [V]: `modules-push` while the old kernel ran, then the owner held Volume Down, `reboot-to bootloader` reached fastboot, and `bin/omamobile flash` wrote the five images and booted B. The modem was off for the boot.
- **The boot** [V]: `running`, no failed unit. `systemd-backlight@` failed early and finished when the graphics start ran it again (the TG4C brightness commit is out of #326); the saved level was the driver's default, so this boot doesn't show a level coming back.
- **The charger guard** [V]: "temperature guard on" at 3.3 s, then nothing until "battery 32.4 C, 3830 mV: band 20-44 C" at 9.4 s. The kept band across a miss after a reading has run only in a userspace copy of the band code.
- **The AoC requeue by the board's property** [V]: `google,start-drops-playback-ring` on the AoC node. With `ring_debug`, a direct `aplay -D hw:0,5` and a PipeWire stream each logged "started" with read equal to written, then "requeued"; PipeWire's then ran period interrupts every 10 ms. Both exited 0.
- **Wi-Fi** [V]: WPA3 through the external SAE path (`key_mgmt=SAE`) with the 4383-only event map, 3 of 3 pings; the 6 GHz band registered with 21 channels. The join was on 5 GHz: no 6 GHz network was seen in the scan that night.
- **Touch** [V, the owner]: the FT3683U probed; taps, swipes and one to three fingers on the lock screen worked, with no driver error. An evdev reader on the laptop's side saw nothing, since the compositor holds the device.
- **Fingerprint** [V]: `goodix-fp` binds without the node's `status` line; `omamobile-fp` active.
- **Not run:** the lock's retry for a late sensor file (#1179's new head isn't installed), a 6 GHz join on these heads, a miss after a reading, the amplifiers' path with no firmware.
- **Slot B's tries:** three after the flash, one spent by this boot: two left.

### 2026-12-03, afternoon: the speaker's quiet-then-loud start, recorded, and the GPU's top level

Same boot as the night's entry above (`7.3.0-rc6-omamobile-push1-g5b6673e9ccd9`), about 15 h up, the owner away; the lead over USB SSH with a sleep inhibitor held.

- **The speaker's start, on the microphones** [V]: `arecord -D hw:0,8` (EP1 capture, both microphones) during `aplay -D hw:0,5` (EP6) of -20 dBFS tones, PipeWire idle, 50 ms RMS windows.
  - **Two 2 s 660 Hz tones 3 s apart** (the night's case the owner heard as "quiet, then louder"): about -47 dBFS for 1.3 to 1.85 s, then one step of about 32 dB to -15 dBFS (mic 0) or -18 dBFS (mic 1) for the rest of the tone. The step falls within one 50 ms window, at the same time on both microphones. The room reads about -60.
  - **1 s 1 kHz tones:** level at -42 dBFS for the whole second after idle or a 3 s gap. A tone 1 s after the previous one opened loud (-19 dBFS for 100 ms, -11 dBFS for 450 ms in another run) and then dropped to -42.
- **Not the amplifiers' settings** [V]: page 0 registers 0x0c to 0x0f on both TAS2572s held stock's values at rest, in the quiet part and in the loud part (top 0x91, 0x40, 0x48, 0x4a; bottom 0x91, 0x44, 0x4c, 0x4e). The speaker tuning service had run this boot with all four commands taken. The AoC's log at the stream's start showed one "DeepBuffer, ZeroEP 480 frames" (the ring start linux-omamobile#324 queues again) and nothing after it.
- **Open:** which stage makes the step. The AoC's speaker protection is the likeliest [I]: the 11-28 entries show it holding the output down while its coil readings are off. Its resistance and temperature (keys 21-24) weren't read during these tones. That's the next reading.
- **The GPU at 890 MHz** [V]: devfreq `1f000000.gpu` offers 150 to 890 MHz in 13 levels. `trans_stat` has 1236 ms at 890 MHz this boot over 55 transitions, from ordinary use. The `gpu` and `g3d` clocks report devfreq's rate. No GPU fault, timeout or reset line in the kernel log. Not yet under a sustained load.

### 2026-12-03, evening: a reflash, and the boot straight to the lock

The image set of the night's entry (`7.3.0-rc6-omamobile-push1-g5b6673e9ccd9`), flashed again with `bin/omamobile flash` from fastboot (the owner held Volume Down for `reboot-to bootloader`): slot B read 2 tries before and got three back. `omamobile-omarchy` 0.1.59 (derekross/omamobile#1179 as merged, with the lock's 2 s retry for a sensor file that comes late) built from main and installed first. The modem had been stopped cleanly the same afternoon.

- **The boot** [V]: `running`, no failed unit; `omamobile-fp` active 2 s after SSH came up.
- **The lock** [V; the owner]: the Omarchy shell started at 16:50:39 and the fingerprint bridge wrote `/run/omamobile-fp-ui/state.json` at 16:50:44.86, so the lock was up before the sensor's position existed. The lock came up by itself with the keypad above the fingerprint mark and "Emergency call" below it, and the enrolled finger unlocked it.
- **Slot B's tries:** three after the flash, one spent by this boot: two left.

### 2026-12-05: the ring lock of linux-omamobile#324

The boot of the 12-03 evening entry ran until the battery was flat. After charging, the next power-on booted B and spent a try. Kernel `7.3.0-rc6-omamobile-push1-g5c6df961a271`: the evening entry's tree with only linux-omamobile#324's lock added (`ring_lock` around the ring writes of the copy path and the start's requeue, 2 files). Its device tree and dtbo are byte-identical to that entry's. The owner was at the phone.

- **The flash** [V]: `modules-push` while the old kernel ran, then the owner held Volume Down, `reboot-to bootloader` reached fastboot, and `bin/omamobile flash` wrote the five images and booted B. Slot B read 1 try before the flash. The modem was off for the boot.
- **The boot** [V]: `running`, no failed unit.
- **A direct `aplay -D hw:0,5`** [V] (a 1 s, -20 dBFS tone, with PipeWire's sink suspended), with `ring_debug`: "prepared: written 0 read 0", "started: written 96000 read 96000", "requeued: written 192000 read 96000". It exited 0. This one writes through the copy path, which takes the lock.
- **A PipeWire stream** [V] (`pw-play`, the same tone): "started" with read equal to written, "requeued", then period interrupts every 10 ms with the read counter following. It exited 0. The first `pw-play`, a second after `aplay` closed the PCM, also exited 0 but logged nothing at the PCM; the next one, above, ran normally. Why the first did nothing isn't known. The PCM never logged its "prepared" line, so the most likely reading is that PipeWire hadn't opened the device yet: the requeue never ran, so this says nothing against the lock. If it shows up again, check whether the PCM was opened at all (a "prepared" line, `/proc/asound/card0/pcm5p/sub0/status`) before suspecting the ring.
- **The log** [V]: no hung-task, `BUG:` or `WARNING:` line this boot. This kernel doesn't have `CONFIG_PROVE_LOCKING`, so the lock order hasn't been checked by lockdep.
- **Slot B's tries:** three after the flash, one spent by this boot: two left.

### 2026-12-06: 6 GHz on linux-omamobile#323's head, and the requeue by the card's compatible

- **6 GHz with WPA3** [V]: on kernel `7.3.0-rc6-omamobile-push1-g5c6df961a271` (the 12-05 entry's), whose four Wi-Fi commits are #323's head unchanged, on a home access point offering 2.4, 5 and 6 GHz under one name and an ordinary NetworkManager profile (`wpa-psk`, no band set). After a wake NetworkManager reconnected by itself on 6 GHz: `freq=6375` (channel 85, 80 MHz), `key_mgmt=SAE`, `sae_group=19`, `pairwise_cipher=CCMP`, through the external SAE path ("SAE with AUTHENTICATE command"); signal -64 dBm, rx 432 and tx 408 Mbit/s, 3 of 3 pings. No `WARNING:`, `BUG:` or oops. The brcmfmac errors of that boot (`chanspec failed (-5)`, `bus is down`, `Scan abort failed`) came a second into the sleep hook's unload of Wi-Fi earlier in the boot, not from the join. Not run: a WPA3-only profile, a roam between bands.
- **The requeue by the card's own compatible** [V]: kernel `7.3.0-rc6-omamobile-push1-g1a1874e7ec0a`, the 12-05 kernel with only #324's rework: the requeue now comes from the match data of `google,stallion-aoc-sound`, listed in front of `google,zumapro-aoc-sound` on the card node, and the AoC node has no `google,start-drops-playback-ring` (the 12-03 night entry's property). `modules-push` while the old kernel ran, then the owner held Volume Down, `reboot-to bootloader` reached fastboot, and `bin/omamobile flash` wrote the five images and booted B. `/sys/firmware/devicetree/base/sound-aoc/compatible` reads both compatibles. With `ring_debug`, a direct `aplay -D hw:0,5` (1 s at -20 dBFS, PipeWire's sink suspended) logged "prepared: written 0 read 0", "started: written 96000 read 96000", "requeued: written 192000 read 96000", and exited 0. The boot reached `running` with no failed unit, and the log has no `WARNING:`, `BUG:` or oops. Only the direct path ran on this kernel; PipeWire's stream ran on the 12-05 one.
- **Slot B's tries:** three after the flash, one spent by this boot: two left.

### 2026-12-09: the main camera's colours, and the ultrawide's rotation

- **The main camera reads out GRBG** [V]: its pictures had a fine checkerboard and dead colours. In raw frames of a flat scene the strong rows' phase is that of GRBG in all of the GN8's modes, not the RGGB the 9a's colour bars gave (colour bars can't show the phase). `tools/extract-camera-data` now writes GRBG for the 10a's GN8 data (the stride-1432 layout); the file rebuilt on the phone gave clean colours and no checkerboard.
- **Colour matrix:** measured from raw frames of a 24-patch chart shown on a laptop screen, in [omamobile#1336](https://github.com/omamobile/omamobile/pull/1336). The owner: better, but not yet on a par with stock.
- **The ultrawide's rotation** [V]: upside down at 270 in omacam, upright at 90 (the owner, with 90 set in omacam's lens table). It is the same part as the front camera (an IMX712), mounted the other way round: `cameras.dtso` and linux-omamobile#327's board file now give the ultrawide 90; main and front stay at 270.
- **Tearing while panning:** 60 raw frames at 30 fps while the owner panned had no torn or corrupt rows (a row-by-row check against the same-colour rows around each one), so what the owner sees comes after the sensor and the receiver: in the image processor or the app's preview, not in the kernel.
- **Black level** [V]: the darkest 0.01 % of raw samples read 63 to 64 in every colour, so 64 is right; the lifted blacks in the owner's photos come from the processing (the tuning's shadow lift), not from the sensor's offset.

### 2026-12-25: the panel on the TG4C's published values

`panel-google-tg4c.c` as in linux-omamobile#326's last head (9bea28664, merged 2026-12-27), built as a module for the kernel on the phone (`7.3.0-rc6-omamobile-push1-g91fafdd6922a-dirty`, a local test kernel with the 10a's series) and loaded at a fresh boot. So this checks the driver, not a full build of the merged tree.

- **The boot** [V]: `running`, no failed unit; panel ID `40 a0 00 35`, `max_brightness` 3628.
- **Brightness** [V]: 22 levels from 1 to 3628 and back down to 1, among them both sides of the 2186 and 2774 LHBM thresholds, with the display confirmed on at each level: every write accepted, no kernel message, 3629 refused. A second run after the unlock, 28 to 3628 and back in steps of 200, also without an error.
- **Fingerprint** [V]: the owner unlocked the lock screen with one touch, matched on the first try at the default level, 1829. That is the lowest LHBM set (`87 04`); the other three weren't tried with a finger.
- **Not measured:** the light output, so nothing here compares the levels with stock's.
