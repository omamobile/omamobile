<!-- SPDX-License-Identifier: MIT -->
# OnePlus 8 (instantnoodle) bring-up notes

Findings from one retail OnePlus 8 (`IN2010`, `oneplus,instantnoodle`,
Qualcomm SM8250 / Snapdragon 865), newest first. Identifiers and captures
stay off the repository.

## Read this first: there is no stock system to go back to

**This phone has no stock Android on either slot.** Slot A holds this
port's previous boot image, not stock, and `super` no longer holds stock's
system.
A start that fails can't fall back to Android. The maintainer allowed the
port on that basis ([2026-12-27][ruling]), and the phone stays out of the
installer and the install tools: `BOOT_METHOD=android-v0` makes
`bin/omamobile flash`, `push` and `fastboot` and `tools/install-phone`
refuse it. Everything on it was written by hand by its owner.

If a start fails, in this order:

1. **Fastboot by the buttons.** Power off, then hold Volume Up, Volume Down
   and Power together until the fastboot screen appears. Holding the same
   three also restarts a phone that hangs (done on this one, 2026-12-26), and
   so does holding Volume Up and Power alone (2026-12-27, in the running
   system). Both cut the power without a clean shutdown.
   The bootloader is stock's and this port never writes it. Don't wait for
   the phone to change slots by itself: starts use up no tries ("Slot flags"
   below).
2. **Start a known good boot image from RAM**, `fastboot boot boot.img`. It
   writes nothing. If that one starts, the boot image was at fault: flash the
   good one to `boot_b`.
3. **Slot A**, `fastboot --set-active=a`: the previous boot image and the same
   root on `userdata`, so it helps when `boot_b` or `dtbo_b` is damaged, not
   when the root is.
   It rewrites the partition table's slot flags, so ask the maintainer first,
   as before any new write to `boot_b`. Step 2 needs no write in the meantime.
4. **A broken root**: flash the root image to `userdata` again. Everything on
   it is lost.
5. **Stock Android** comes back only from the full backup of this phone's own
   partitions, made before the first write, over EDL (Qualcomm's 9008 mode).
   Four partitions were written back that way on 2026-12-26; a complete
   restore has not been tried. Without such a backup, don't write anything.

[ruling]: https://github.com/omamobile/omamobile/pull/1680#issuecomment-8109563545

## State

| Date | What | Checked on |
| --- | --- | --- |
| 2026-12-29 | `boot_b` flashed with the kernel below, checked from RAM first, its initramfs with [#1369](https://github.com/omamobile/omamobile/pull/1369)'s way to find `userdata`. A normal start from slot B: Wi-Fi, the modem through 0.1.10's units, 5G and mobile data up, no failed units; `tools/phone-smoke` passes every required check | the phone |
| 2026-12-29 | under test builds of that kernel, started from RAM: VoLTE calls in and out with both sides heard (by hand, "Known gaps"); suspend with the modem up, and a call, a text and the power key that end it ("Modem", Suspend) | the phone |
| 2026-12-29 | device packages 0.1.11 (the speakers' filter) and 0.1.12 (ModemManager's suspend mode as a setting of the package; tried by hand) | the computer only: package tests |
| 2026-12-27 | the modem's switch and units of device package 0.1.10 ("Modem" below) | the computer only: package tests and an install in a container |
| 2026-12-27 | the modem, by hand, under a kernel started from RAM: firmware loaded in 4 s, a SIM put in while running, 5G and LTE, mobile data (IPv4 and IPv6 through ModemManager and NetworkManager), a text sent and two received, positions from GNSS with 3 to 4 m accuracy by a window, 47 minutes without an error, and the radio's partitions read-only throughout | the phone |
| 2026-12-27 | Volume Up and Power held in the running system restart the phone: the journal ends without any shutdown message, and the next start is normal, from slot B with no failed units. The partition table's slot flags are still those below | the phone, by the owner |
| 2026-12-27 | a second start from slot B: the slot flags are as after the first (below, "Slot flags"). A fresh read-only backup of 18 partitions (the modem's, `persist` and other calibration), checked against checksums taken on the phone | the phone |
| 2026-12-26 | started from slot B, with device package 0.1.8 and the kernel below: Wi-Fi, speakers, microphones and the DSPs up, no failed units; `tools/phone-smoke` passes every required check | the phone |
| 2026-12-26 | a USB-C monitor's sound: PipeWire switches to the monitor when it is plugged in and back to the speakers when it is taken out; heard by the owner. Plugging it in no longer takes the network down (below, "USB-C monitor") | the phone |
| 2026-12-26 | the root image from `userdata` and the boot image from `boot_a`: the desktop at 1080x2400, 90 Hz on the GPU, touch, Wi-Fi, Bluetooth powered, battery and charging readings, the DSPs, SSH over USB, H.264 decoding by `venus` (300 frames the same as the software decoder's) | the phone |
| 2026-12-26 | front and ultrawide cameras with this port's own libcamera build, run from a temporary directory: pictures with sensible exposure | the phone |
| 2026-12-26 | installed: device package 0.1.1, that libcamera build and the boot image with the PMIC's reboot reason built in: cameras, torch and vibration, tried by the owner | the phone |
| 2026-12-26 | both speakers and both microphones: a tone on each side, recorded by the microphones; 8 s without a gap through PipeWire with 0.1.2's rule in a separate session; then installed, and heard by the owner. 0.1.1 still asked for S16, which the playback front end doesn't take, and had only "Dummy Output" | the phone |
| 2026-12-26 | rebooting to fastboot with the new boot image, tried by the owner | the phone |
| 2026-12-26 | device package 0.1.6: the sensor service starts at boot and the screen turns the right way up in all four directions, tried by the owner. It takes x = +y and y = -x of the chip's axes, not the device tree's mount matrix: that one's x and y have the signs iio-sensor-proxy wants (upright reads y < 0), the reverse of the kernel's documentation, and 0.1.5, which used it, was upside down | the phone |
| 2026-12-26 | `tools/phone-smoke` on 0.1.6, still on slot A: every required check but the boot slot; no failed units | the phone |
| 2026-12-26 | descriptor, device package, kernel options, boot image and root image built | the computer only |

## Slots and what is on them (CONTRIBUTING.md §3.1)

**Slot A does not hold stock Android.** This is a §3.1 event. The owner had
replaced stock with another Linux system before this port began (`boot_a`,
`dtbo_a` and `super`). Full backups of its original partitions, taken before
that, are kept off the repository. What the maintainer decided, and the way
back, are at the top of this file.

The port runs from slot B since 2026-12-26. Its first starts, the same day,
were from slot A. It is put on the phone by hand with `fastboot`:
`BOOT_METHOD=android-v0` makes `flash`, `push` and the installer refuse it.

| Partition | Written by this port | What it holds now |
| --- | --- | --- |
| `userdata` | `fastboot flash userdata` (sparse image) | the root image; whatever was there is lost |
| `boot_b` | `fastboot flash boot_b` | the boot image |
| `dtbo_b` | `fastboot flash dtbo_b` | an empty DT table. The stock one is applied onto any DTB ABL starts and breaks a mainline one |
| `boot_a` | `fastboot flash boot_a`, after a RAM start (`fastboot boot`) | the previous boot image, with kernel `omamobile-v1-20261226`: the fallback, not stock |
| `dtbo_a` | no; written before this port | an empty DT table |
| `storsec_b`, `reserve2`, `reserve3`, `reserve4` | once, in EDL mode | this phone's own backup of them. An earlier flash of stock firmware, outside this port, had overwritten them |

`super`, `vbmeta_*`, the bootloader, the radio firmware, `persist` and the
modem's partitions are not written by this port. This phone has no
`persist_bkp` partition: it is in neither its partition tables nor the
backup.

**The two slots hold different firmware builds**: A's is ColorOS from June
2023, B's from April 2024 but for `uefisecapp_b`, `imagefv_b` and `logo_b`,
which are A's. Both start this kernel. Nothing here changes that.

**Slot flags** are GPT attributes on this phone, so `fastboot
--set-active=b`, which made the switch, rewrites the partition table. After
the first start from B, `boot_b` read active, priority 3, 7 tries left, not
successful, and `boot_a` priority 2, 7 tries left, not successful. After the
second start from B, on 2026-12-27, both read the same. Those are the GPT
attributes as Linux reads them at boot. `fastboot getvar all` says the same
later that day:

| | `slot-successful` | `slot-unbootable` | `slot-retry-count` |
| --- | --- | --- | --- |
| `a` | no | no | 7 |
| `b` (current) | no | no | 7 |

A start uses up no try here, and the bootloader's code says why. Slot B's
`abl` (built 2024-06-06, disassembled from the backup) takes a try from a
slot that is not successful only when the *other* slot is: the new count is
the old one minus the other slot's successful bit. Slot A's (2023) does the
same. So with neither slot marked, starts are not limited, and the phone
never changes slots by itself. **Marking slot A successful would make slot B
count down from 7.** Nothing in this port marks a slot.

There is no `SLOT_B_MARK`: that needs a §3.1 entry first. The maintainer
asked on 2026-12-27 not to flash or switch anything more until the flags have
been looked at. On 2026-12-29 the owner decided to flash `boot_b` once more
before that. No slot was switched and no flag was set.

**Written in EDL mode (9008)**, from the logs and notes, after the complete backup of
2026-12-16 and 17. Only the last one belongs to this port:

| Date | What | Partitions |
| --- | --- | --- |
| 2026-12-19 | a write test | `boot_b` with its own backup, and 1 MB in `logdump`, put back afterwards |
| 2026-12-19 | stock H2OS 11, then stock ColorOS 13 (F.68) | slot A's bootloader and firmware, `boot_a`, `dtbo_a`, `recovery_a`, `vbmeta_a`, `vbmeta_system_a`; `uefisecapp_b`, `imagefv_b`, `logo_b`; the shared `apdp`, `msadp` (H2OS only), `spunvm`, `logfs`, `config`, `modemdump`, `op2`, `mdm_oem_stanvbk`, `super`, `metadata`, `userdata`; ColorOS also `reserve2`, whose image is larger than the partition and ran over `reserve3`, `reserve4` and `storsec_b` |
| 2026-12-26 | the phone's own backup | `storsec_b`, `reserve2`, `reserve3`, `reserve4`, read back identical |

`mdm_oem_stanvbk` is one of the modem's: it held the H2OS package's file and
now holds ColorOS's, neither unique to this phone. Never written in EDL mode:
the partition tables, `persist`, `param`, `devinfo`, `frp`, `secdata`,
`modemst*`, `fsg`, `fsc`, `mdm1m9kefs*`, `mdm_oem_dycnvbk`, the UFS firmware
and the rest of slot B.

For the system before this port, flash its boot image to `boot_a`; its root
is in `super`, which this port doesn't touch.

## Where the kernel comes from

Linus's tree and linux-omamobile have no OnePlus 8. The kernel is Linux
6.19 with the phone's device tree and drivers, from
[`gitercn/mainline-instantnoodle`, tag `omamobile-v2-20261229`][kernel]
at commit `2311c6e40317`: [`Xo666/mainline-instantnoodle`][base] with
everything proposed there in [Xo666/mainline-instantnoodle#5][pr5] (charger,
sound through a USB-C monitor with a patch [from dri-devel][dpaudio], the USB
network's fixes from mainline, the modem, suspend with it, calls), and one
commit on top that names the flash LED `white:torch`, which the torch tile
looks for. Moving the board onto
linux-omamobile is open work. The base commit brings in several drivers at
once; where each came from and under which licence has to be listed before
that.

Its options are that tree's own `op8efi_defconfig` with
[`kernel.config`](kernel.config) on top, not `defconfig` with
`omamobile.config`. Built with clang 23.1.7:

```
git clone --single-branch -b omamobile-v2-20261229 https://github.com/gitercn/mainline-instantnoodle linux
cd linux && git rev-parse HEAD   # 2311c6e40317ee3fabf193f0d99da025bd77d531
make ARCH=arm64 LLVM=1 O=$KERNEL_OUT op8efi_defconfig
scripts/kconfig/merge_config.sh -m -O $KERNEL_OUT $KERNEL_OUT/.config <repo>/device/instantnoodle/kernel.config
make ARCH=arm64 LLVM=1 O=$KERNEL_OUT olddefconfig
make ARCH=arm64 LLVM=1 O=$KERNEL_OUT LOCALVERSION= -j"$(nproc)" Image.gz dtbs modules
```

The modem's part is seven commits to run it and three to let it sleep. Five
of the seven are by Santiago Villavicencio from the Galaxy S20 FE's kernel
(`bus: mhi`, `net: wwan`, `net: qrtr`), brought to 6.19, one gives the
OnePlus 8 the same modem settings, and one is the device tree. That one takes
the modem's interrupts through the GICv3's message frame at `0x17a10000`,
described by address (`mbi-alias`) and never read: on the S20 FE a read there
switched the phone off.

`LOCALVERSION=` keeps the `+` of an untagged tree out of the release name.

- `msm`, the panel, UFS and the USB gadget are built in: the initramfs needs
  no modules, and msm has the panel before the session starts.
- The remote processors' loaders are modules. Built in, they probe before
  the root is there, find no firmware and stay offline.

[kernel]: https://github.com/gitercn/mainline-instantnoodle/tree/omamobile-v2-20261229
[base]: https://github.com/Xo666/mainline-instantnoodle
[pr5]: https://github.com/Xo666/mainline-instantnoodle/pull/5
[dpaudio]: https://lkml.iu.edu/2510.0/03021.html

## The boot image

[`build-images`](build-images) packs it: header v2, a gzip kernel, the DTB
in its own section at `0x01f00000`, page size 4096, kernel at `0x8000`,
ramdisk at `0x01000000`, tags at `0x100`. An image of that layout with this
kernel tree starts from `boot_a` and `boot_b` on this phone. The boot partitions are
96 MiB.

```
DEVICE=instantnoodle KERNEL_OUT=$KERNEL_OUT bin/omamobile initramfs
KERNEL_OUT=$KERNEL_OUT device/instantnoodle/build-images      # $KERNEL_OUT/images/boot.img
```

The initramfs carries the builder's SSH public keys (its rescue SSH), so a
boot image built this way is for the builder's own phone.

## Firmware

Nothing of the vendor's is in this repository or in the device package.
linux-firmware supplies `qcom/a650_sqe.fw`, `qcom/a650_gmu.bin`, the
QCA6390 Bluetooth files and a Wi-Fi set. The device tree also asks for the
phone's own signed files, which come from its stock Android:

| File under `qcom/sm8250/OnePlus/` | For | In the stock system |
| --- | --- | --- |
| `a650_zap.mbn` | the GPU | `vendor`, `firmware/a650_zap.*` |
| `adsp.mbn`, `cdsp.mbn`, `slpi.mbn` | sound, compute, sensors | `modem`, `image/*.mdt` and `.bNN` |
| `venus.mbn` | video | `modem`, `image/venus.*` |

Without the zap shader the GPU doesn't start, so neither does the desktop.
The owner puts the files into `/usr/lib/firmware/updates/`, which the
kernel searches first and no package owns. They go in whole (one `.mbn` per
image, not split), since the loader follows only 40 links for a request.
Reading them from the phone's own partitions at boot, as the OnePlus 8T's
port does ([#1138](https://github.com/omamobile/omamobile/pull/1138)), is
open: on this phone `super` no longer holds the stock `vendor`.

The modem's files are the exception: the phone copies them out of its own
`modem` partition itself (below).

## Modem

An external SDX55M on PCIe, the Galaxy S20 FE's ([its
plan](../r8q/MODEM-PLAN.md)), with no flash of its own: the phone sends it
its firmware and serves its files each time it starts. The device package has
all of it, off. It stays off until the owner turns it on:

1. Take the read-only radio backup first (`tools/nv-backup`;
   CONTRIBUTING.md §3.3), and a fresh one after any start of stock Android.
2. Start the kernel above ("Where the kernel comes from"), or a later one.
3. Install `rmtfs`, `tqftpserv` and `qrtr` (`tools/build-packages`, by name),
   `mtools`, `libqmi` and `modemmanager`.
4. `sudo omamobile-instantnoodle-modem on`. The first time it copies the
   firmware (about 105 MB) out of the modem partition of the slot the phone
   runs from, with mtools and without mounting it.

`omamobile-instantnoodle-modem status` says what is there and what runs.
`off` keeps the modem off from the next boot on; it doesn't stop a running
one, since the driver is loaded once per boot.

What keeps it safe:

- **The radio's partitions are never written.** A start is refused unless
  each one is there and read-only in the kernel. `rmtfs` runs with `-r` only.
  What the modem wants written back goes to `/run/omamobile-modem-efs`, for
  root only, and is gone after a reboot. Those files hold the IMEI: never
  share them.
- **A start that hangs the phone happens once.** A marker is on disk from
  before the driver loads until the modem has run for a minute. A boot that
  finds it leaves the modem alone, until `retry`. A modem that doesn't answer
  within a minute leaves the marker too.
- **Nothing loads by itself:** `mhi_pci_generic` is blacklisted and no unit is
  enabled.

| Unit | What it does |
| --- | --- |
| `omamobile-instantnoodle-modem` | the checks, `rmtfs`' links, then everything below in order |
| `omamobile-instantnoodle-modem-firmware` | the firmware over Sahara, and again if the modem restarts; a crash's memory to `/run/omamobile-modem-crash` |
| `omamobile-instantnoodle-modem-efs` | what the modem writes back, to RAM |
| `omamobile-instantnoodle-modem-wda` | QMAPv5 on the data path, which ModemManager 1.24 doesn't set on PCIe |

- The modem comes up with its radio off (`shutting-down`); ModemManager
  switches it on. Without that, GNSS sees no satellites either.
- After a cold start the modem finds the SIM but doesn't select its USIM
  application, and ModemManager then says `sim-missing` until it is restarted.
  `sdx55-sim` selects it first, as the OnePlus 13's port does. After putting a
  SIM in while the phone runs: `sudo systemctl restart ModemManager`.
- The modem asks `rmtfs` for `oem_stanvbk` and `oem_dycnvbk`; here the partitions are
  `mdm_oem_stanvbk` and `mdm_oem_dycnvbk`.
- The S20 FE's device tree drives the PMIC's GPIO 7 low for the modem. Here
  that pin is the volume-down key, so this one doesn't.
- Mobile data needs a connection with the operator's settings:
  `nmcli connection add type gsm ifname '*' gsm.auto-config yes`.
  Until one is up, the status bar crosses the signal out: mobile data is off.
  Quick settings' Mobile data button works from omamobile-shell 0.2.190 (it
  makes the connection itself the first time); before that it says "No modem".
- Positions are not in this package. The receiver answers over QRTR (node 3)
  and gave positions here with a reader of our own;
  [#933](https://github.com/omamobile/omamobile/pull/933) teaches
  `omamobile-gnss` the same, and has not been tried on this phone.

Tried on the phone (2026-12-27, this kernel started from RAM, a SIM in at
power-on): the modem is up 4 s after the unit starts and registers on 5G about
40 s into the boot, mobile data connects by itself with Wi-Fi keeping
the default route, all 15 partitions stay read-only.

- About 90 s into that boot the modem read every operator's configuration over
  TFTP and switched to the SIM's, which dropped mobile data for a few seconds.
  It keeps nothing of what it chose (what it writes stays in RAM), so expect
  that at every boot [I].
- ModemManager 1.24.2 crashed in that moment, and in 2 of 4 later switches of
  mobile data; systemd starts it again and the modem is back 8 s later.
  `transaction_complete()` in `mm-netlink.c` reads a transaction after freeing
  it. ModemManager's main branch has the fix (`9317cbc4702c`), its 1.24 branch
  not yet; Arch's `PKGBUILD` with that commit cherry-picked builds here.
- **Sleep.** With the first seven commits the modem costs 130 to 210 mA with
  the screen off, mobile data on or off: the driver entry it shares with the
  S20 FE keeps it from sleeping at all. The other three let it sleep (M3) two
  seconds after its last message and turn the PCIe link off with it, as the
  vendor's kernel does. Either side ends that: the phone by using the modem, the
  modem by pulling WAKE# (GPIO 87). From D3hot, with the link left on, the
  modem's PME never reached the phone, and after two minutes the modem gave up
  its link until the next restart, so the driver entry and the link's part
  belong together.

  Tried on 2026-12-27 with a kernel started from RAM: 100 wake-ups by the phone
  in a row, the slowest answer after 0.34 s; a network scan whose results the
  modem delivered by waking the phone; mobile data with 14 of 14 packets
  answered, the first after a sleep 0.2 s later than the others. After a start
  the modem needs about 90 s before it sleeps for the first time.

  Medians over 18 s with the fuel gauge, screen off, mobile data off, USB
  connected but not feeding the phone (so not comparable with the figures in
  "Known gaps"): 458 to 471 mA before, 431 to 439 mA with the link's CX corner
  as in the vendor's device tree, 362 to 377 mA asleep. With mobile data
  connected and idle the modem slept for 57 % of four minutes, 363 mA asleep and
  425 mA awake, 387 mA on average.

  Unplugged, on Wi-Fi, mobile data connected and idle: 370 mA on average over a
  minute, 338 mA asleep and 385 mA awake, against 504 to 524 mA before (mobile
  data off) and 246 mA without the modem. The rest is not the link's. No packet
  crossed the data interface in 48 s, but the modem reported its transmitter in
  traffic all the time and woke the phone four times, so it is probably the
  radio itself [I].

- **Suspend.** The way systemd suspends, with the modem up, takes three
  changes that no release has yet; without them the modem wakes the phone
  after 3 to 9 s every time:
  - ModemManager with `--test-quick-suspend-resume`, set in this package. It
    keeps the modem at suspend and lets it report only calls and texts.
    1.24.2 aborts there if another program has a bearer
    (`mm_iface_modem_count_bearers`); its main branch has the fix
    (`0edcb916ad2b`).
  - ModemManager's [merge request 1511](https://gitlab.freedesktop.org/mobile-broadband/ModemManager/-/merge_requests/1511),
    open: no data connection reports during suspend.
  - NetworkManager 1.58.1 disconnects every bearer of the modem at suspend, also
    the one 81voltd has for VoLTE, and the modem asks for that one again at
    once ([work item 2050](https://gitlab.freedesktop.org/NetworkManager/NetworkManager/-/work_items/2050)).

  Tried on 2026-12-29 with all three and a kernel started from RAM, mobile
  data and VoLTE connected: of six suspends of 60 and 240 s through
  `systemctl suspend`, four lasted until the alarm, one of them the whole
  240 s. The modem ended the other two after 4 and 51 s to write its settings
  to the phone (Sahara, MHI channel 11), one of them right after ModemManager
  had been restarted. In its first two minutes the modem reads and writes
  files all the time, so a suspend then ends after seconds. Mobile data is
  back 1 s after a wake, Wi-Fi on 5 GHz 2 s after it.

  Open: on 2.4 GHz Wi-Fi sometimes doesn't come back. The phone associates,
  but the access point's key handshake never arrives, and that stays so until
  another restart; NetworkManager then takes the 5 GHz network.

  A call and a text wake the phone (2026-12-29, 22 more suspends in one
  start; the modem was busy and refused one of them). Two calls and one text
  came in suspend, and each was the modem's first message after the wake. The
  screen was on and the phone rang within a second of a call; a text only
  shows in the shade, as omamobile does everywhere.

  What else ends a suspend: about 90 s after the phone changes between 4G and
  5G the modem writes its settings back. With steady reception that was every
  10 to 50 minutes, with weak reception (LTE at -106 dBm) every two minutes.

  Power, 15 minutes on the battery with charging paused and the USB cable in:
  about 107 mA in suspend, 160 mA awake with the screen off. The SoC's deep
  states are still missing (`aosd` stays at 0).

## Speakers

The owner heard music crackle. Measured on 2026-12-27 with test tones and the
phone's own microphones, the battery at 4.0 V:

- **Main speaker** (amplifier `0x35`, right channel): clean up to -7 dBFS,
  clipping hard from -6 dBFS on at 400, 1200 and 2500 Hz alike. That is the
  battery's voltage: the level is the same with the boost converter off.
- **Earpiece** (`0x34`, left channel): at 1200 Hz 7 % distortion at -36 dBFS,
  31 % at -24, 83 % at -9. It follows the loudness, not the signal: with
  12 dB less gain in the amplifier the same loudness has the same
  distortion, so it is the speaker itself or its line. Whether every
  OnePlus 8's does this is not known [?].
- **The amplifiers' registers** hold their reset values on both. The vendor
  driver's settings for this revision (`0x0c74`) change nothing but the gain,
  2 dB more. The kernel driver turned the boost converter on with its highest
  voltage because of variables it didn't initialize; fixed in the kernel
  above.
- No gap or click in 8 s of a steady tone.

Stock runs NXP's speaker protection on the DSP, which we don't send. Device
package 0.1.11 has a PipeWire filter instead: mono on the main speaker, a
200 Hz high-pass and a limiter at -8 dBFS, the earpiece silent. Tried without
the limiter, with 20 tones at once (peaks at 0 dBFS, full volume): 10 % of
the sound was distortion before, 5 % with the high-pass and 4.4 dB less; next
to the earpiece 19 % and 5 %. Don't raise the boost voltage without the
protection.

## USB-C monitor

The picture is 4K at 30 Hz (two lanes). Two kernel faults were in the way of
using one, and the kernel above has the fixes for both:

- **No sound**: the ADSP could not start the DisplayPort port (`0x6020`, a
  timeout). Since 6.16 the shared HDMI codec sets up the display's audio
  side in `.prepare`, after the DSP has started its port.
- **A dead network**: a monitor switches the USB port to host mode, which
  frees the gadget while `usb0` still points at it. The next program that
  lists the network interfaces (here Chromium) oopsed in `rtnl_fill_ifinfo`
  with the RTNL lock held; after that `sshd`, NetworkManager and `sudo` hung
  until a restart. With the fix, `usb0` moves to `/sys/devices/virtual`
  while the monitor is in and back afterwards: 40 `ip -d link` with it
  plugged in and 20 after, no oops.

WirePlumber ranks sinks by PCM number, which puts the monitor below the
speakers, so the device package ranks it above them.

## Known gaps

- **Suspend** is off (`10-instantnoodle-no-suspend.conf`): it works, but with
  the modem up only with a patched ModemManager and NetworkManager ("Modem",
  Suspend).
- **Idle power**: about 246 mA (0.93 W) with the screen off, on Wi-Fi and
  unplugged, so roughly 11 hours. Device package 0.1.9 took it down from
  296 mA with Wi-Fi power save. Measured on 2026-12-27 with the fuel gauge,
  45 s a step, power save switched by `iw`; every other step was within
  5 mA: Wi-Fi off altogether, dictation stopped, the sensor service stopped,
  runtime suspend allowed for USB. The SoC never enters its deep states
  (`qcom_stats`: `aosd`, `cxsd` and `ddr` stay at 0) while the system runs,
  so the rest needs suspend.
- **Cameras**: the front (IMX471) and ultrawide (IMX481) sensors need
  libcamera's sensor entries; without them every picture is flat grey.
  [#934](https://github.com/omamobile/omamobile/pull/934) adds both with the
  black level and gain measured here (64 at 10 bits; 1024 / (1024 - code)).
  The pictures above came from this port's own build with those values and
  other tuning files; #934's have not been tried here, and its `imx481.yaml`
  drives a focus lens, which this phone's device tree doesn't have. The
  ultrawide's driver has one mode, 4656x3496 at 7.5 frames/s. Colours are
  not calibrated.
- **Main camera** (IMX586): no driver, and its node in the device tree is
  commented out. The stock module's settings put the sensor in C-PHY mode
  on three trios (`0x0111` = 3, `0x0114` = 2, 19.2 MHz clock; 4000x3000 at
  30 frames/s and up), where the other two are four-lane D-PHY. This
  kernel's CAMSS takes D-PHY only. Two series on linux-media add C-PHY:
  David Heidelberg's (v9, 2026-06-17) and Anusha Arun Nandi's on top of it
  (2026-07-17), with SM8250 tables and tested on SM8250. It then needs a
  sensor driver, libcamera entries and the focus motor.
- **Positioning**: the GNSS receiver is in the modem, and `omamobile-gnss`
  can't read it before
  [#933](https://github.com/omamobile/omamobile/pull/933), so the Location
  tile says "No GNSS".
- **Proximity** (STK3310) and the compass (MMC5603) have kernel readings
  that nothing serves; the proximity threshold is not checked.
- **Shell animations** stutter: quickshell's main thread stays on the little
  cores at about 1 GHz. A utilisation clamp of 512 on that thread alone cut
  the longest block from 65-69 to 43 ms (launcher), 39-43 to 10 ms (quick
  settings) and 25-28 to 8 ms (recents). Not in the device package yet; its
  power cost is not measured.
- **Fingerprint reader**: no driver.
- **Modem**: off unless its owner turns it on ("Modem"). No calls with this
  package: the kernel has them, but `81voltd` (VoLTE) and the program that
  opens the sound path aren't packaged.
- **Charging**: OnePlus's own fast charging (Warp) is not implemented. USB PD
  chargers and ordinary ones work.
- **Clock**: the PMIC's clock starts at 1970 and can't be set, so the time
  is right only once the network has given it.
- **Mesa**: `[omamobile]`'s build has no Adreno driver, so the root image is
  built with `--allow-missing "mesa vulkan-panfrost"` and takes Arch Linux
  ARM's Mesa.
  `mesa` is held back in the phone's `pacman.conf` (`IgnorePkg`), or the
  first newer `[omamobile]` build would replace it and stop the desktop.

## The root image

A contributor's build (docs/RELEASES.md §10), with the packages this phone
doesn't use left out of the import:

```
tools/local-key-init instantnoodle
tools/fetch-published out/instantnoodle/published
tools/build-packages --local instantnoodle --import <the packages it needs> packages/omamobile-device-instantnoodle
KERNEL_OUT=$KERNEL_OUT tools/build-rootfs --local instantnoodle --channel stable --allow-missing "mesa vulkan-panfrost"
```

On 2026-12-26 the published repository did not have the `aquamarine
0.16.0-2` that `rootfs/packages.pinned` lists yet, and nothing resolved
without it. Arch Linux ARM's own file (SHA-256 as pinned, its signature
good and kept) went into the local repository by hand.
