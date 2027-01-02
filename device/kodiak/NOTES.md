<!-- SPDX-License-Identifier: MIT -->
# Pixel 11 Pro XL (kodiak)

Tracking issue: https://github.com/omamobile/omamobile/issues/199

## 2026-12-26 persistent development build and matrix evidence

These results are from one Pixel 11 Pro XL on the unreleased persistent Slot B
development image `#14d`: `7.3.0-rc6-omamobile-kodiak-slotb #14`, built
2026-12-25 18:18:28 UTC. The root was `/dev/sda42` (`ext4`, read-write).
The kernel and device support are a development integration of open
`linux-omamobile` work, not a released Omamobile kernel or device package.
Where an individual public branch is relevant, it is linked below; the tested
image is not represented by any one of those branches. Earlier Stock-D1 and
RAM-root findings remain separately labelled below and in the subsystem plans.

### Boot, storage and retained state

- `[V]` The native system booted repeatedly from Slot B into the persistent
  Hyprland and Quickshell session. A paired warm rollback and restore of
  `boot_b` plus `vendor_kernel_boot_b` passed all three boots: user state was
  retained in `12/12` domains, the AoC sound card enumerated in `3/3`, and a
  quiet playback check passed in `3/3`. The restored image used `boot_b`
  SHA-256 prefix `5147530b` and `vendor_kernel_boot_b` prefix `60d9f54a`.
- `[V]` A later attended power-off/on retained `12/12` observed user-state
  domains, and the low-write power sampler returned enabled and running with
  its three installed files unchanged. This does not yet prove the bootloader
  retry count or pre-arm reboot-mode state: the sampler saw the reboot-mode
  service only after it had armed, so a pre-arm capture is still required.
- `[V]` The paired storage checks around the qualifying runs kept 38 Slot-A
  partitions, 13 calibration/NV partitions and `super` at zero writes. This is
  a development install on `userdata`, not released install support, and it
  ran **before Gate U4 in [`UFS-PLAN.md`](UFS-PLAN.md) was cleared**:
  - **Tool and allowlist:** Staged and dry-run locally with our persistent
    Slot-B staging/install helper (verify-only and dry-run both exited `0`),
    then flashed via Fastboot (`18d1:4ee0`, verified `product=kodiak`,
    `unlocked=yes`, `current-slot=b`, `userdata=0x52e815000` / `22,255,063,040`
    bytes) using the 6-partition allowlist `{boot_b, init_boot_b,
    vendor_boot_b, vendor_kernel_boot_b, dtbo_b, userdata}`.
  - **Backups taken first:** Existing read-only backups on disk preceded the
    write (`kodiak-d1`, 22 files; `kodiak-slotb-ro-c239-20261213`, 15 files;
    both include `SHA256SUMS`).
  - **Who approved it:** The phone owner (`davidsilvasmith`) gave owner
    authorization on 2026-12-13 (initial persistent `userdata` + Slot-B
    install) and 2026-12-16 (rebuilt persistent install with `ufw` and USB
    fixes). That was owner authorization, not Gate U4 maintainer clearance.
  - **Return to stock on Slot A:** All 38 Slot-A partitions (`boot_a` through
    `dtbo_a`, `super`, etc.) were never written. Returning to stock requires
    `fastboot --set-active=a` (or ABL slot-retry fallback to Slot A) and
    declining any stock-recovery factory-reset prompt. Slot-B rollback does
    not restore Android's previous `userdata` contents.
  - **Was Slot B marked successful?** No as of the 2026-12-26 `#14d` snapshot
    in this section (`devinfo` v3.19 had only been read read-only). Note for
    the record as of 2026-12-30: a later owner-authorized local dev step on
    2026-12-28 (re-applied 2026-12-30 after a Slot-B/`userdata` reinstall) set
    bit 1 (`slot-successful:b=yes`) via a single-byte write to `/dev/sdd1`
    (`devinfo` v3.19 offset `0x35`, `0x04 -> 0x06`, with an on-device 128-byte
    backup and `sdd`/`sdd1` restored `ro=1`). Test kernels are
    still being written to Slot B on the owner's decision (`boot_b` six times
    and `vendor_kernel_boot_b` once between 2026-12-30 20:22 UTC and
    2026-12-31 01:27 UTC), and the running system writes to `userdata`. Gate
    U4 has not been cleared.
  The upstream UFS support and read-only guards remain under review in
  [linux-omamobile#398](https://github.com/omamobile/linux-omamobile/pull/398).

### Display, GPU, input and sessions

- `[V]` The native `1344x2992` OLED, Hyprland and Quickshell session rendered
  on the physical panel. Natural idle lock followed by DRM DPMS off produced a
  fully dark panel, and wake returned to a clean lock UI. The display series is
  still open as
  [linux-omamobile#402](https://github.com/omamobile/linux-omamobile/pull/402)
  and [#403](https://github.com/omamobile/linux-omamobile/pull/403); the separate
  Sway documentation PR [omamobile#1318](https://github.com/omamobile/omamobile/pull/1318)
  remains open and was not changed here.
- `[V]` The development PowerVR stack rendered the native session and survived
  the checked suspend/wake paths without a recorded PVR/DRM fault. The stack
  consisted of a development out-of-tree `powervr.ko` kernel module
  (Imagination Volcanic/DXT-48-1536, derived from `linux-omamobile` PowerVR
  work such as [linux-omamobile#416](https://github.com/omamobile/linux-omamobile/pull/416)
  plus local development patches) and development Mesa FreePVR userspace
  (`freesilicon/mesa` `feat/pvr-volcanic-dxt-48-1536`, `libvulkan_powervr_mesa.so`
  via Zink/EGL). This is local test-image evidence, not released GPU support or
  broad application compatibility.
- `[V]` Basic physical touch and the hardware buttons have been used in the
  native session. Touch survives the checked sleep path, but broad gesture,
  edge and application coverage is incomplete; the SPI sleep fix merged in
  [linux-omamobile#391](https://github.com/omamobile/linux-omamobile/pull/391).

### USB, connectivity and power hardware

- `[V]` USB NCM networking and SSH work on the development image. USB data
  correctly inhibited automatic sleep while attached. The DWC3/USB work is
  still open in [linux-omamobile#395](https://github.com/omamobile/linux-omamobile/pull/395)
  and [#399](https://github.com/omamobile/linux-omamobile/pull/399).
- `[V]` Wi-Fi associated and carried traffic; it was up in every sample of the
  3.06-hour unplugged observation, and reconnected with HTTP and HTTPS checks
  after the checked 114.56-second deep suspend. BCM4390 IDs merged in
  [linux-omamobile#481](https://github.com/omamobile/linux-omamobile/pull/481),
  while the remaining power-management work is open in
  [#390](https://github.com/omamobile/linux-omamobile/pull/390).
- `[V]` Bluetooth powered up, paired-headset A2DP playback and HFP microphone
  capture have worked manually, and the controller was powered after the
  checked suspend. Automatic headset reconnect and broad coexistence remain
  unqualified; the BCM4390 work is open in
  [linux-omamobile#386](https://github.com/omamobile/linux-omamobile/pull/386).
- `[V]` The MAX77779 gauge reported percentage, voltage, current and
  temperature, and the development image exposed a charging supply. Safe
  charging policy, charge limits and a full charge are not qualified. The SPMI
  power work remains open in
  [linux-omamobile#357](https://github.com/omamobile/linux-omamobile/pull/357)
  and [#401](https://github.com/omamobile/linux-omamobile/pull/401).

### Audio, peripherals and Android-container scope

- `[V]` AoC audio enumerated on all three paired rollback/restore boots, and
  quiet speaker playback passed on each. Microphone capture and manual
  Bluetooth audio have also been exercised. These are manual development-image
  results; the AoC series remains open in
  [linux-omamobile#394](https://github.com/omamobile/linux-omamobile/pull/394).
- `[V]` The CS40L26 haptic and LM3644 torch have each worked by hand. The
  haptic change remains open in
  [linux-omamobile#384](https://github.com/omamobile/linux-omamobile/pull/384);
  camera capture has not been demonstrated, so the torch result is not a
  camera result.
- `[V]` NFC polling worked manually on the development image. GNSS exposed a
  device node in an earlier manual probe but returned no fix, so GNSS remains
  work in progress rather than working. AoC sensor sessions reached only a
  partial sensor result without auto-rotate; sensors remain work in progress.
- `[V]` A RAM-staged Waydroid session displayed Android Settings and Calculator
  on the physical OLED and passed the bounded two-app network soak. That is not
  broad Android-app compatibility, camera coverage, or evidence that Waydroid
  is enabled by default.

### Suspend and measured power limits

- `[V]` Five `deep`-suspend probes were recorded on the earlier `#13`
  development kernel built from local commit `2733c2f5e4b6` with upstream
  commit `beeec0404622` (alongside one 35-second `s2idle` probe; raw
  `/sys/power/mem_sleep` output from `#13` was not re-read for this update). On
  `#14d`, natural idle blanking worked and one detached 114.56-second sleep
  (2026-12-27 03:47–03:49 UTC) genuinely ran in **`deep` mode**:
  `/sys/power/mem_sleep` read `s2idle [deep]` (via systemd `SuspendState=mem`
  and `MemorySleepMode=deep`), and `dmesg` logged `PM: suspend entry (deep)`
  through `PM: suspend exit` (DA9188 RTC wake IRQ 56,
  `suspend_stats/success=1`, `fail=0`, Wi-Fi reconnected, Bluetooth powered).
  That ran `deep` before `SUSPEND-PLAN.md` cleared a `deep` step; the owner
  is continuing `deep` runs on this phone without that step having been
  agreed. There were at least 15 between 2026-12-30 19:09 UTC and 2026-12-31
  12:00 UTC, and the phone came back from each. They do not show that `deep`
  saves power: in the three runs measured against the boot clock, the
  phone slept for 0.02 s or less. The contemporaneous read-only provenance for that
  one `#14d` suspend run was incomplete, so it is functional suspend evidence,
  not a complete storage-qualification run. The relevant watchdog and RTC changes
  remain open in [linux-omamobile#392](https://github.com/omamobile/linux-omamobile/pull/392)
  and [#363](https://github.com/omamobile/linux-omamobile/pull/363).
- `[V]` A low-write sampler recorded 576 consecutive one-minute samples over
  9.625 hours with no gaps. Its longest unplugged span was 3.06 hours, all with
  the screen on and Wi-Fi up: battery `85 -> 65%`, mean `355.39 mA` discharge,
  approximately `6.532%/h`. This is a partial, non-comparable screen-on
  observation. No screen-off floor, multi-hour standby run or full discharge
  has been measured.

### Still unresolved

- `[V]` Restricted RF-off probes detected the eSIM path without enabling the
  radio. Each probe loaded a runtime modem kernel module with a minimal modem
  overlay, started a local RFS responder, and sent only RF-off MIPC requests:
  the 2026-12-25/26 probe sent `0x0549` (`SIM_SET_SIM_POWER`) plus
  `0x053B`/`0x0585` status reads (zero AT/`0x0003`, zero `CFUN=1`, zero
  `0x0403`); the 2026-12-27 04:09 UTC three-arm discriminator tested `CFUN=4`
  on `sim_ps_id=0x02`, `0x0549` on `0x01`, and per-slot `0x0307` plus `CFUN=4`
  on `0x01` (zero APDUs, zero `CFUN=1`, zero `0x0403`).
  - **NV read-only check first:** Yes — paired `T0 -> T1` storage-guard checks
    verified all 38 Slot-A and 13 NV/calibration partitions `ro=1` with zero
    writes (and `super` `ro=1`, `write_ios=0`) for the 2026-12-25/26 probe and
    all three 2026-12-27 arms.
  - **Backup checksum check first:** No explicit `sha256sum -c` verification
    of the host backup manifests appears in those probe logs; only a pre/post
    host file-hash equality check confirmed the backup directories
    (`kodiak-d1`, `kodiak-slotb-ro-c239-20261213`, including their
    `SHA256SUMS` files) stayed unchanged during the run.
  Cellular registration, calls, texts, mobile data and emergency calls do not
  work and were not claimed by these probes.
- `[U]` Camera capture and fingerprint enrollment/unlock have not been
  demonstrated on this development build. They remain `no` in the device
  matrix. No result above is a claim of released or default-on support.

## Verified Stock-D1 + M1/G7/G8 bringup findings (2026-12-03 / 2026-12-04)

- `[V]` **2026-12-03 — Stock D1 (`CP4A.261105.040.D1`) DTB & DTBO:** `vendor_kernel_boot.img` carries two separate base DTBs with `/soc_compatible` `A0` (`0x06:0:0:0`) and `B0` (`0x06:1:0:0`); a second retail unit (originally `CD1A.260905.001.A1`, updated to `CP4A.261105.040.D1`) reports `B0`. `dtbo.img` carries two `kodiak` (`board_id=0x80406`) overlays: entry `37` (`board_rev=0x10000`, `google,malibu-kodiak`) and entry `48` (`board_rev=0x10001`, `google,malibu-kodiak_2`).
- `[V]` **2026-12-03 — Dual-slot D1 sync & fresh read-only NV backup (G3):** Both slots were synced to `CP4A.261105.040.D1` (`spacecraft-17.4-16729013` on both slots A and B), then Slot B booted a Stock-D1 read-only NV-rescue RAM image (all 108 UFS disk/partition nodes kernel-locked `ro=1`) to pull a fresh read-only `dd` backup of all 13 calibration/recovery partitions (`persist`, `nvdata`, `nvram`, `protect_f`, `protect_s`, `modemdp`, `modem_a`, `modem_b`, `devinfo`, `trusty_persist`, `trusty_userdata`, `metadata`, `mfg_data`) with SHA-256 verification on the phone and across two independent host disks.
- `[V]` **2026-12-03 — Mainline `v73` (`7.3.0-rc6-omamobile-push1-ge69bee18cf7c`) on Slot B (M1/G7/G8):** Written to Slot B via `fastboot flash` of the five Slot-B images (`boot_b`, `dtbo_b`, `init_boot_b`, `vendor_boot_b`, `vendor_kernel_boot_b`) plus `fastboot set_active b`; `userdata` was not flashed. The booted mainline DTB carried only `/soc_compatible/B0` (`0x06:1:0:0`), and ABL accepted it on this retail B0 unit (`device.conf` lists `b0:0x06:1:0:0` alone until an A0 unit is booted). Verified USB gadget (`1d6b:0104`, NCM + CDC-ACM) and SSH (M1), read-only 512 GB Micron UFS 4.1 Hibern8/42-partition GPT scan + `boot_b` `ret=0` (G7), and read-only tmpfs `/dev/loop0` Omarchy `systemd` PID 1 + OpenSSH handoff (G8).
- `[V]` **2026-12-04 — Stock-D1 peripheral RAM bring-up:** Slot B then booted a Stock-D1 kernel + RAM-overlay image set (same five `*_b` partitions via `fastboot flash` + `fastboot set_active b`, all 108 UFS nodes + `loop0` kept `ro=1`, Slot A untouched); detailed subsystem, bus, GPIO, and LWIS findings are recorded in [`BRINGUP-NOTES.md`](BRINGUP-NOTES.md).

## Stock facts (build CD1A.260905.001.B1 baseline)

- Model: Pixel 11 Pro XL (`adb shell getprop ro.product.model`)
- Codename: kodiak (`adb shell getprop ro.product.device`)
- SoC: Tensor G6 / platform malibu (`adb shell getprop ro.boot.hardware.platform`, `ro.soc.model`)
- Root compatible: `google,mbu` (stock DTB from `vendor_kernel_boot.img`)
- `/soc_compatible` node in `CD1A.260905.001.B1`'s DTB had one child:
  - A0: product_id=0x06, major=0x00, minor=0x00, pkg_mode=0x00 (no `/soc_id`; see `CP4A.261105.040.D1` above for separate `B0` DTB)
- GPU: PowerVR (`adb shell getprop ro.hardware.egl` / `ro.hardware.vulkan`)
- RAM: 16 GB Samsung LPDDR5 (`adb shell getprop ro.boot.hardware.ddr`)
- Storage: 512 GB Micron UFS 4.1
- Build: CD1A.260905.001.B1 (`adb shell getprop ro.build.id`)
- Bootloader (`CD1A.260905.001.B1` baseline): spacecraft-17.4-16238327 on both slots (`fastboot getvar version-bootloader`, confirmed with `--set-active=b`; updated to `spacecraft-17.4-16729013` on both slots under `CP4A.261105.040.D1` above)
- Kernel: 6.12.69-android16-6-g5c5f2fea42dd-ab15835541-4k (`adb shell uname -a`)
- CPU: 6× 0xd8b (rev 1) + 1× 0xd8c (rev 0) (`/proc/cpuinfo`)
- Boot image header: v4 (`unpack_bootimg` on `init_boot.img` and `boot.img`)
- OS version: 17.0.0 (`unpack_bootimg --boot_img init_boot.img`)
- OS patch level: 2026-09 (`unpack_bootimg --boot_img init_boot.img`)
- Page size: 0x800 (`unpack_bootimg --boot_img vendor_boot.img`)
- DTB: in `vendor_kernel_boot.img` (decompiled to confirm nodes)
- Display: Verisilicon DC9x00 DPU + MIPI DSI2 (stock DTB)
- dtbo_idx: 37 (`adb shell getprop ro.boot.dtbo_idx`)
- DTBO entry 37: id=0x80406 rev=0x10000 (`mkdtboimg dump` on factory `dtbo.img`)
- AVB values: `avbtool info_image` on the factory `vbmeta.img` (from the official factory image for CD1A.260905.001.B1), plus `boot.img` and `init_boot.img`. Rollback index and security patch match the factory image; vbmeta chains boot (loc 2) and init_boot (loc 4). Same values present on slot B after the factory flash.
- Bootloader unlocked: yes
- Current confirmed bootable slots: both (factory flash + full OTA sideload)
- ABL still appends `console=null` (`adb shell cat /proc/cmdline`)

## Slots

- OrangeFox was installed via the AIO installer (`install-desktop.sh`) after the factory flash and OTA sideload, and before the calibration backup.
- Flash output not kept; the installer was set to slot b only.
- The installer replaced only the recovery part of `vendor_boot` on slot B. Slot A remains stock.
- The installer dropped the AVB footer from slot B’s vendor_boot (grown ramdisk + old footer would overflow the partition). Slot B’s vendor_boot currently has no AVB footer.
- It did not write `vbmeta`, `boot`, or `init_boot`.
- No plan to restore stock `vendor_boot` on slot A (it was never changed).

## Partition and AVB sources

- Partition sizes: `fastboot getvar partition-size:boot_b`, `partition-size:init_boot_b`, etc.
- Partition names and by-name → block mapping: from recovery (sysfs/by-name)
- AVB values: see Stock facts above (factory `vbmeta.img`)

## Hardware from stock DTB (CD1A.260905.001.B1 vendor_kernel_boot)

- Root compatible: `google,mbu` (no `soc_id`)
- `/soc_compatible` → A0 (`CD1A.260905.001.B1`; see Stock facts above)
- Watchdogs: `google,wdt` @ 0x200c4000 and 0x200c5000
- UARTs: `goog,goog-dw-apb-uart` (uart0–10, serial0/1)
- Display subsystem: `verisilicon,display-subsystem` + `verisilicon,dc9x00` DPU
- MIPI DSI2 hosts present
- UFS controller present (`ufs@3c2d0000`)
- Edge TPU: `google,edgetpu-malibu`
- AoC: `google,aoc`
- PMIC: `google,da9188mfd`
- GPU: PowerVR (no Mali nodes)
- reserved-memory: includes `xhci_dma*`, `nvmem`, `boot_metadata`

## Display and battery

- Physical resolution: 1344×2992
- Logical resolution: 1080×2404 @ 120 Hz, density 390
- LCD density: 480
- HDR: supported (types 2/3/4), max luminance 1000
- Battery: Li-ion, charge_full ~5265 mAh

## Status

- **2026-11-01 (`CD1A.260905.001.B1` unit):** Stock facts collected and both slots restored to factory. On 2026-11-01 OrangeFox’s recovery replaced slot B’s vendor_boot (stock copy saved by the installer at backup/20261101-151204/vendor_boot_b before the rebuild).
Device descriptor added in `device/kodiak/device.conf`.  
Critical calibration partitions backed up off-device with SHA-256 checksums (persist, modem_a/b, nvdata, nvram, devinfo, trusty_userdata). Taken from OrangeFox recovery on slot B (contents at that time; recovery may have mounted persist/metadata). Not a clean stock baseline.
- **2026-12-03 / 2026-12-04 (`CP4A.261105.040.D1` B0 unit):** Slot A holds untouched stock `CP4A.261105.040.D1` and bootloader `spacecraft-17.4-16729013` on both slots A and B. A fresh read-only backup of all 13 calibration/recovery partitions was taken from the Slot-B Stock-D1 NV-rescue RAM boot after the D1 update (`ro=1` across all 108 UFS nodes). Slot B subsequently booted the five `fastboot flash *_b` images for mainline `v73` M1/G7/G8 (read-only tmpfs `/dev/loop0` Omarchy root, `userdata` untouched) and the Stock-D1 RAM-overlay bring-up session (`BRINGUP-NOTES.md`).

## Mainline 7.3 hardware findings (2026-12-10)

Evidence labels: `[V]` = measured on the phone, `[C]` = compiled or tested offline only, `[U]` = unknown or not yet measured. `M/` = mainline `7.3.0-rc6-omamobile-kodiak-slotb` (a `linux-omamobile` build) booted on Slot B only, RAM-backed rootfs, all UFS LUNs kept `ro=1`; Slot A, `userdata` and the calibration partitions were never written. Kernel patches behind these findings are in unmerged draft PRs on `omamobile/linux-omamobile` (`#357`–`#398`, author sign-off pending) or on fork-only display/DTS branches (`kodiak-malibu-display-first-light`, `kodiak-malibu-dts-c97`).

- `[V]` **Boot and storage (M/):** the mainline kernel boots from Slot B with USB gadget SSH, read-only UFS (`sda`..`sdd` `ro=1`, `loop*` images `ro=1`), Sway 1.12 on `DSI-1` (`1344x2992@120`), Wi-Fi, Bluetooth, touch, haptics, AoC audio, RTC wake and `s2idle` have each been exercised on this kernel, most of them together in one boot, and `49de024.pcie` (`pcie0`) enumerated its root port (`0000:00:00.0`, `1ae0:c001`) via runtime overlay. Per-subsystem details are in [`CONNECTIVITY-PLAN.md`](CONNECTIVITY-PLAN.md), [`TOUCH-HAPTICS-PLAN.md`](TOUCH-HAPTICS-PLAN.md), [`AUDIO-PLAN.md`](AUDIO-PLAN.md), [`SUSPEND-PLAN.md`](SUSPEND-PLAN.md), [`POWER-PLAN.md`](POWER-PLAN.md), [`UFS-PLAN.md`](UFS-PLAN.md), [`USB-C-PLAN.md`](USB-C-PLAN.md), [`MODEM-PLAN.md`](MODEM-PLAN.md) and [`WAYDROID-PLAN.md`](WAYDROID-PLAN.md); the display work and Sway session proposal are tracked in [`DISPLAY-PLAN.md`](DISPLAY-PLAN.md) (#1292/#1318).
- `[U]` **Not yet measured on M/:** unplugged multi-hour battery drain, native cellular (`pci14c3,0900` modem endpoint), the camera, fingerprint, Waydroid container execution, and automatic Bluetooth headset reconnect across `s2idle` wake (A2DP playback and HFP mic capture were tested manually on paired Bluetooth headphones).
- `[U]` **Display density in `omamobile-shell`:** the OWL phone helper lists `kodiak` at `487` dpi (`1344x2992`), which has no cited source: no panel size is recorded in these notes, and the Pixel 8 Pro with the same resolution is listed at `489`. (The `LCD density: 480` and `density 390` above are Android density buckets, not the physical dpi.) Read the panel's physical size on the phone (the stock panel node's size, or the connector's EDID/size in `/sys/class/drm/`) before anything relies on `487`.
- `[C]` **Board revision name:** stock's second board revision is `google,malibu-kodiak_2` (`dtbo.img` entry `48`, above). The OWL phone helper's `boardFrom()` takes everything after the first `-` of the board's first compatible as the codename, so it would report `kodiak_2` (and find no entry in `BOARDS`) if our device tree ever carried that name. That only matters then; the lookup is unchanged.
