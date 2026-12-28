# caiman (Google Pixel 9 Pro): stock facts

Read from a retail unit (hardware revision MP1.0) and from the matching
factory image. No identifiers here; raw captures stay outside git.

## Stock build

| Fact | Value | Source |
|---|---|---|
| Build | `CP4A.261205.008.B2`, Android 17, SPL 2026-12-05 | `ro.build.id`, factory zip |
| Bootloader | `ripcurrentpro-17.0-16433847` | `ro.bootloader`, factory zip |
| Radio | `g5400c-260818-261007-b-16536938` | factory zip |
| init_boot header | v4, `os_version 17.0.0`, `os_patch_level 2026-12` | `unpack_bootimg` |
| AVB | `SHA256_RSA4096` | `avbtool info_image init_boot.img` |

## SoC and board

| Fact | Value | Source |
|---|---|---|
| Platform | `zumapro` (`ro.boot.hardware.platform`), `product_id 0x9875` | getprop, base DTB `/soc_compatible` |
| CPUs | 4 × 0xd80, 3 × 0xd81, 1 × 0xd82 | `/proc/cpuinfo` |
| RAM | 16 GB (`MemTotal` 15957120 kB) | `/proc/meminfo` |
| Boot device | `13200000.ufs` | `ro.boot.bootdevice` |
| `ro.boot.dtbo_idx` | 49 | getprop |
| dtbo entry 49 | `board_id 0x60906`, `board_rev 0x10000` | `mkdtboimg dump dtbo.img` |
| dtbo entries | 60; caiman's family is `0x609xx` (tegu uses `0x60b06`) | same |
| vendor_kernel_boot DTBs | 8 concatenated: 0–3 `google,zuma`, 4–7 `google,zumapro` | `unpack_bootimg` |

So `DTBO_BOARD_ID=0x60906`, `DTBO_BOARD_REV=0x10000`.

## Partitions

A/B, dynamic partitions. Boot set per slot: `boot init_boot vendor_boot
vendor_kernel_boot dtbo`, plus `vbmeta vbmeta_system vbmeta_vendor`. Same
names as tegu, so tegu's `BOOT_IMAGES` and `UFS_RW` apply unchanged.

## Live device tree (stock, root)

| Fact | Value | Source |
|---|---|---|
| Model | `ZUMA PRO CAIMAN MP board based on ZUMA PRO` | live DT |
| Panel | `google,gs-cm4` (`panel-gs-cm4.ko`), DSI `19440000.drmdsim` | live DT, dmesg |
| Panel modes | 1280x2856 and 960x2142 at 120 Hz; DECON starts at 1280x2856, Android then switches to 960x2142 | dmesg |
| Touch | Synaptics S3908 (`synaptics,tcm-spi`) on `spi20` CS0, 10 MHz, mode 0 | live DT |
| Touch IRQ / reset | gpn0 pin 0 level-low / gpp1 pin 1 active-low | live DT |
| Touch supplies | avdd S2MPG14 LDO4M, vdd LDO25M | live DT |
| `abl@f8800000` | size `0x1000000` (tegu carries `0x2000000`) | live DT |
| Splash | no `splash`/`framebuffer` node; `0xfac00000` is plain System RAM under Android | live DT, `/proc/iomem` |

Touch wiring matches tegu's `touchscreen@0` (same bus, pins and rails), and
mainline's `syna,s3908` driver covers it. No mainline driver for the cm4
panel, so first light is ABL's simple-framebuffer.

`pkvm_guest_firmware`, `sec_pt` and `sec_dram` are in the live DT but not in
`zumapro-reserved-memory.dtsi`: ABL adds them at boot.

## First boot (M1, slot B), 2026-12-17

Our kernel (7.3.0-rc6, `zumapro-caiman.dts`) boots from slot B: USB NCM
gadget and SSH from the initramfs, UFS at HS-G4 behind the storage guard,
`gpio-keys` registered. The panel keeps ABL's Google logo.

Three display registers, read once each from the SSH shell with the logo up:

| Register | Value |
| --- | --- |
| DPP0 `RDMA_BASEADDR_P0` (0x19900040) | `0xfac00000` |
| DECON0 `GLOBAL_CON` (0x19470020) | `0x00000133` |
| DECON0 `TRIG_CON` (0x19470030) | `0x00003070` |

Husky's and akita's values. ABL's splash is at 0xfac00000, and the trigger
is masked (`HW_TRIG_MASK_DECON` set, `HW_TRIG_EN` clear), so the cm4 panel
runs in command mode: a console needs `SIMPLEFB_TRIG_CON="0x19470030 0x3061"`
and a `simple-framebuffer` node, as on akita. No `/dev/fb0` yet: the board
DTS has no such node, and `exynos-drm` is a module the initramfs doesn't load.

## Second boot (M1, slot B): console and touch

With a `simple-framebuffer` node (1280x2856, stride 5120, `a8r8g8b8`) over
`framebuffer@fac00000` and `SIMPLEFB_TRIG_CON="0x19470030 0x3061"`, the init
draws on the panel: `/dev/fb0` is `simpledrmdrmfb`, virtual size 1280,2856.
The full-screen console confirms the splash size `0xdf2000`.

Touch: `synaptics-tcm spi0.0: S3908GA1B0-15.0, TouchComm v1`, 12800x28560,
10 objects; input device "Synaptics TouchComm Touchscreen".

`arch: cannot mount /dev/sda34` is expected: userdata still holds stock's
f2fs, no Omamobile root is installed yet.

Observed on the host and the phone:

- `reboot-to bootloader` over SSH hung the phone (SSH gone, gadget still
  enumerated, no fastboot); after a long black screen ABL fell back to stock
  on slot A. Reflash from there with `omamobile flash --from-slot-a`.
- The gadget's link-local IPv6 address changed between boots. IPv4 to
  172.16.42.1 from macOS still gets no ARP reply; SSH works over link-local.

## M2: Omarchy root on userdata, slot B, 2026-12-17

The M2 root image (`omamobile-device-caiman` plus the published packages)
was written to `userdata` (`sda34`) over SSH from the initramfs (`dd` from a
gzip stream, read back by SHA-256), because fastboot by the buttons was
unreliable on this unit. It boots to sddm, autologin, Hyprland under uwsm on
simpledrm with llvmpipe: 1280x2856@60, scale 2.67, touch as `event1`,
`systemctl is-system-running` = running. The first boot grows the root to
460G.

**Slot fallback costs userdata.** As on tegu, ABL gives slot B three tries
after `fastboot --set-active=b` and spends one on every boot while B isn't
marked successful. At zero it boots stock on slot A, and stock formats
`userdata` (it happened once here: the next slot B boot said
`arch: cannot mount /dev/sda34`). A `reboot -f` from the initramfs shell
spends a try too.

**devinfo is version 3.19** (`sdd1`, 8 KiB, magic `DEVI`). The slot bytes at
0x30 and 0x34 decode exactly to `fastboot getvar`:

| Slot | Bytes | Decoded | getvar |
|---|---|---|---|
| a | `02 1a 00 00` | successful, fastboot-ok, retry 2 | successful yes, retry 2 |
| b | `02 14 00 00` | active, retry 2 | current b, successful no, retry 2 |

So the package builds cheetah's `omamobile-bootctl` with
`OMAMOBILE_DEVINFO_EXTRA_MINOR=19` and ships `omamobile-boot-success`.
The unit is staged but not enabled at boot (no wants link), pending the
maintainer's decision on a devinfo write from a device package.
Its first run on the test phone, by hand, planned and wrote one byte, `0x35: 14 -> 16`;
the partition's SHA-256 afterwards equals the backup's with that byte set,
and `sdd` and `sdd1` read `ro=1` again.

**USB data switch.** The Type-C chip is tegu's: I2C reads at 0x25 on
`108d0000.i2c` (`i2c-0`) give `0x00=0x56 0x01=0x04 0x02=0x79` (MAX77779),
`0x1e=0x0d` (VBUS present), `0x93=0x09` (switch closed); no driver binds it.
After one boot the gadget read `configured` but macOS never brought its NCM
link up, and after a replug the phone left the bus; the kernel logged no
dwc3 or Type-C event. tegu's usb-rescue, renamed, is in the package for that.
Replug test with it running: the gadget still read `configured`, the
watcher found `USBSW_CTRL 0x00` with VBUS present and wrote `0x09` back,
and SSH over the same link-local address answered on the first try.

**Idle and heat.** The phone runs warmer than on stock. `cpuidle`'s driver
is `none` (no idle states in the DT), schedutil holds the clusters at 1.7,
0.65 and 1.9 GHz with almost nothing running, and llvmpipe composites on the
CPU. Five minutes after boot: big and mid 43 °C, little and GPU 42 °C,
thermal zones on step_wise.

## GPU (panthor) through the `gpu` overlay, 2026-12-17

The board DTS had `&gpu` and its OPP table disabled and no `&cmu_g3d` at
all, so the GPU had no clock provider and no platform device.
`overlays/gpu.dtso` turns on `cmu_g3d`, `gpu` and the OPP table with
tegu's 13 levels; only `vendor_kernel_boot` changed (pushed to slot B over
SSH). With panthor still blacklisted, `1f000000.gpu` appeared and nothing
was deferred. `modprobe panthor` then:

    Mali-G715 id 0xb8a2 major 0x1 minor 0x3 status 0x0
    shader_present=0x1110055 l2_present=0x1 tiler_present=0x1
    CSF FW using interface v2.8.0
    Initialized panthor 1.9.0 for 1f000000.gpu on minor 1

plus `_opp_set_regulators: no regulator (mali) found`, harmless as on
cheetah (ACPM owns the voltage). devfreq lists 150-890 MHz, simple_ondemand;
the GPU runtime-suspends and resumes on its own.

Hyprland on simpledrm then renders on it through Mesa's kmsro (mesa 26.2.4,
no Mesa change): aquamarine says `Renderer: Mali-G715 MC7 (Panfrost)` (GLES
3.2 is refused, 3.0 used). Idle temperatures dropped from 43 to 38-40 °C.
Smoother than llvmpipe, still far from stock: every frame is a linear
buffer that simpledrm copies with the CPU (14.6 MB a full frame, no page
flip), at 60 Hz. The fix is the real display controller (`gs_decon`).

## Battery through the `battery` overlay

`overlays/battery.dtso` adds tegu's `fuel-gauge@36` and `charger@69` (MAX77779,
shunt 2 mOhm) to `hsi2c6`; the TCPC at 0x25 stays disabled. Read-only on the
phone: 0x36 DEVNAME 0x5100, RepSOC 0x08c0; 0x69 reg 0x00 0xbb. Neither
driver (`max77779_battery`, `max77779_charger`) takes an interrupt or charge
limits: the charger keeps its OTP current and voltage and writes nothing at
bind. Only `vendor_kernel_boot` changes (the overlaid DTB); both modules are
already built (`omamobile.config`), loaded by hand on the boot that tests it.

The charger bound at boot charged the battery at 51 C with no temperature
guard in the driver. `omamobile-caiman-charge-guard` (unit enabled by
omamobile-device-caiman, polls every 20 s, logs state changes only) writes
`inhibit-charge` to `max77779-charger/charge_behaviour` from 45.0 C and `auto`
again at 40.0 C or below, by `max77779-battery/temp` (0.1 C). The gauge is no
longer blacklisted, so udev loads it with the overlay's node. No temperature
reading: charging stays as it is, logged once. It releases only an inhibit it
set, so a later charge limit (tegu's `omamobile-tegu-charge-limit` style, also
`charge_behaviour`) is not fought; the two must not write one file blindly,
so such a limit has to take over the 45 C rule instead of running beside it.

The gauge has no battery model after a power-on reset: capacity is unreliable
until one is loaded. The 2 mOhm shunt is tegu's, not verified for caiman.

## Real display (gs_decon), opt-in

The board DTS leaves `decon0` disabled; the panel overlay enables it with
DSIM0, and gs_decon removes simpledrm by aperture at stage 2.
gs_decon stays blacklisted (modprobe by name ignores it).
`omamobile-caiman-graphics-start` loads it, marker first; the unit runs
only when `/etc/omamobile/caiman-gs-decon` exists, its content the stage:

| stage | does |
| --- | --- |
| 0 | logs DECON/DPP0 state, read only |
| 1 | also counts frame interrupts (sysfs `stats`), starts the trigger |
| 2 | registers the DRM device, takes the screen from simpledrm (default) |

Stage 2 writes `/run/omamobile-caiman-display-card`; the uwsm env uses it,
else the simpledrm card. Not run on the phone yet.

Stage 2 recovers by itself. A start sets `panic_on_oops=1`, `panic=10` and
`softlockup_panic=1`, then leaves the marker in phase `session` instead of
clearing it. `omamobile-caiman-graphics-confirm` (timer, 90 s after the display
manager) clears it only if dmesg has no oops, Hyprland holds the display's card
and `stats` `frame_done` advances, and resets the sysctls. Otherwise the marker
stays and the next boot stays on simpledrm (`--retry` after reading the log).
The recovery has to live in the system: caiman's ABL ignores the boot.img
cmdline on `fastboot boot`, so a one-shot kernel argument cannot do it.

## Wi-Fi at boot

`omamobile-caiman-wifi` runs by default, independent of the display flag.
With the `wifi` overlay (PCIe host `13120000` okay, `wifi-dma-pool`) and the
BCM4390 B1 firmware staged it loads `phy_zuma_pcie`, `pcie_gs201`, waits for
`0000:01:00.0` (about 1 s), then `brcmfmac` (`wlp1s0` in about 2 s). The same
sequence worked by hand on the phone. The modules stay blacklisted; the marker
`/var/lib/omamobile/caiman-wifi-started` is synced before the first load, and a
leftover one skips Wi-Fi for that boot (`omamobile-caiman-wifi-start --retry`).
`/etc/omamobile/caiman-no-wifi` turns it off.

## Bluetooth at boot

`omamobile-caiman-bt` runs by default, before the display manager: the shell
binds org.bluez once and never retries. With the `bt` overlay and
`BCM.google,zumapro-caiman.hcd` staged it loads `hci_uart` (hci0 in about 4 s,
patch download), then starts bluetoothd, which waits behind
`omamobile-bt-addr@hci0` (tegu's, shared: address from `chosen/config/bt_addr`).
Same marker, `--retry` and blacklist rules as Wi-Fi; opt-out
`/etc/omamobile/caiman-no-bt`. The load worked by hand on the phone.

## CPU idle

The `cpuidle` overlay adds stock's C2 states (`psci-suspend-param 0x10000`,
core power-down, `local-timer-stop`) and `cpu-idle-states` on every core: the
A520 cores 0-3 (70/160/2000 us entry/exit/min-residency), the A720 cores 4-6
(150/190/2500) and the X4 core 7 (235/220/3500), copied from
`~/android/reference/caiman-factory/dtb.dts:694-735`. Stock's DT lists nine
cores (the X4 at `0x800`); the mainline DT has eight, so the X4's state goes
to cpu7 by capacity. No cluster or domain state: powering down cluster 0
resets the phone (tegu NOTES). `CONFIG_ARM_PSCI_CPUIDLE=y` is in the running
kernel; `omamobile.config` does not set it. Not yet tested on the phone; the
sleep must disable `cpuidle/state1` (tegu's hook) before any s2idle, because
tegu's C2 never woke from s2idle.

## 2026-12-21: panel brightness, SoC power domains, battery power

- Panel (CM4): overlay `panel` enables DSIM0 and `panel@0`; kernel
  `panel-google-cm4` (branch `omamobile-caiman-panel`) registers
  `/sys/class/backlight/19440000.dsi.0`, max 3271 (top of the normal DBV
  range, HBM closed), default 1209. dmesg: `19440000.dsi.0 attached: 4 lanes`;
  gs-decon still runs flip-only at 60 Hz, its port unlinked. With
  `gs_dsim_cmd.allow_tx=1` the shell slider moves the brightness end to end
  and `bl_power` 4/0 blanks and restores the panel (owner watched both).
- Power domains: overlay `pd` turns `pd_bw` (BigWave, PMU 0x2380) on and
  drops `pd_ignore_unused`; kernel branch `omamobile-caiman-pd` whitelists
  0x2380/0x2384 in the zuma PMU regmap. `pm_genpd_summary`: `bw off-0`, no
  SMC or SError. The stock domain list is in the factory DTB
  (`zumapro-pm-domains.dtsi` upstream of it): 21 `samsung,exynos-pd`.
- Idle drain before any domain off: about 500 mA with CPUs idle in C2;
  panel 30-100 mA, modem about 50 mA, Wi-Fi power save nothing measurable,
  MIF 2028 to 421 MHz awake nothing measurable.
- Battery: `power_now` gives UPower its energy rate (2.0-2.3 W idle);
  `charge_control_end_threshold` stops charging at the threshold and 100
  resumes it (branch `omamobile-caiman-battery2`).

## 2026-12-22: modem at boot

- [V] `omamobile-modem-boot.target` enabled on the phone. After a reboot, at
  2 min uptime: eSIM ready, home LTE, the internet bearer on `rmnet0`, a ping
  through it answers. IMS still fails ("data call did not become active",
  sitd serves data only), so no calls or SMS.
