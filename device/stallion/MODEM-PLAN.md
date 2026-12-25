<!-- SPDX-License-Identifier: MIT -->
# stallion: the modem (Samsung S5400) and GNSS

Status (2026-11-28): **M5 passed: the S5400 boots to ONLINE in about 2 s and its main link runs at Gen3 x2. M6.1 passed: the eSIM registers (roaming, LTE) and carries mobile data, through `omamobile-sitd` 0.3.47 and `omamobile-sit-data`, with Google's modem service platform running (`omamobile-device-stallion` 0.1.11). It also runs from a cold modem with nothing typed (`omamobile-stallion-modem-up --phone`), and the cellular route takes over when Wi-Fi goes. GNSS runs (G1): gnssd in the modem's chroot, Google's HAL and our client through `omamobile-gnss` 0.2.12, NMEA to the bridge; no satellites yet, indoors. Open: a fix by a window, calls and SMS (the eSIM has no number), sleeps with the modem up.** The ROM link trains on one lane (M2.3), the doorbell BAR is mapped (`2ae92fb92`), and the ROM offers one MSI vector, which CPIF now takes (`445ca66d2`). The port is on the local kernel branch `omamobile-stallion-modem` (worktree `~/omamobile-kernel/wt-stallion-modem`, output `~/omamobile-kernel/out-stallion-modem`), on top of the charger branch (`5ed053b67`); kernel `7.3.0-rc6-omamobile-push1-g445ca66d2019`, images with `modem-cpif` and `modem-spmi`. The owner agreed on 2026-11-27 that the modem may register on the mobile network with the phone's eSIM. Follows the Pixel 9a's plan ([tegu MODEM-PLAN](../tegu/MODEM-PLAN.md)), which follows the Pixel 7 Pro's ([cheetah MODEM-PLAN](../cheetah/MODEM-PLAN.md)); this file records what differs on the 10a.

[V] read in the stock device tree, a stock binary's strings or Google's GPL source; [I] inferred.

## Safety

The 9a's rules, unchanged ([tegu MODEM-PLAN](../tegu/MODEM-PLAN.md) "Safety", AGENTS.md "Suspend and modem"):

- The NV partitions stay read-only and unmounted; the chroot works on checksum-verified RAM copies. `tools/nv-backup -d stallion --check` against the newest backup before any powered step and after any boot that hung or reset.
- One modem start per boot. Never stop and start it in place: reboot.
- Never read the modem's BAR space while its link may be down, and never ELBI or DBI with the PHY isolated: both hang the SoC.
- Every powered step attended, on the charger, with the kernel log streamed and `dmesg | grep ufshcd_err_handler` after it.
- A slot A fallback costs `userdata` ([BRINGUP-M2](BRINGUP-M2.md)): flash before a step that can hang, so slot B has three tries, and the owner holds Volume Down for fastboot.
- New on the 10a: a dump or warm reset of a crashed S5400 is refused by the port (below), so a crashed modem stays down until a reboot.

## F. Facts

### F1. Against the 9a's S5300 [V]

Stock's `cpif`, `cp_shmem`, `pcie@12100000` and PHY nodes of the two phones (factory build CP4A.261105.040.A1), and Google's GPL board files for the S5400 (`kernel/devices/google/zumapro`, branch `android-gs-tegu-6.1-android16`, `dts/zumapro-board-cp-s5400-sit.dtsi` and `zumapro-board-pcie-cp-s5400-a1.dtsi`):

| Item | 9a | 10a |
| --- | --- | --- |
| `mif,name` | `s5300` | `s5400` |
| The eleven control lines | gpp16-0..3, gpp12-2/3, gpp8-3, gpa7-3, gpa5-0..2 | the same pins |
| Partial reset | none | gpp21-6, output, no pull |
| `pci_db_addr` | 0x14e60000 | 0 |
| `pcie@12100000` `ranges` | PCI 0x14e00000 to CPU 0x40000000 | PCI 0x40000000 to CPU 0x40000000 |
| Shared memory (`cp_shmem`, the four `cp*` regions) | | identical |
| `iodevs`, mailbox fields, `link_attrs` 0x37c8, packet processor | | identical |
| S5910 clock buffer on a bit-banged SPMI bus | gpa3-0/1 | gpa3-2/3, plus an on-sequence |
| The ROM link's width | Google asks for one lane; two lanes also train | **one lane only** (M2.3) |
| The modem's PMIC on that bus (`google,cp-pmic-spmi`) | none | `pmic@0`: a warm-reset sequence and an OTP register |
| `use-dynamic-link-spd` | none | present |

So the earlier notes were wrong on two points: the shared memory and the eleven lines do not differ, and the SPMI bus is not new (the 9a has it and runs without it).

### F2. What Google's driver does differently for the S5400 [V]

From `kernel/google-modules/radio/samsung/s5400` against `.../s5300`, same branch:

- **A two-stage boot.** New boot modes (`NORMAL_BL1`, `NORMAL_BOOTLOADER` and four dump modes): the ROM takes BL1 over the Gen1 link and reports boot stage 0x3FFF; BL1 takes the bootloader and reports 0xFFFF; then the link goes down and comes back at full speed for the main firmware. One more link cycle per boot than the 9a.
- **The partial reset line** is driven high before the power-on sequence, and pulsed low for a partial reset.
- **No BAR rewriting** with the doorbell address 0: the core's BAR assignment stands and the doorbell is BAR0.
- **Shutdown** powers the link off before the modem.
- **The PMIC and the clock buffer** are written only after a warm or crash-dump reset (the PMIC) and at shutdown or a second power-on in one boot (the clock buffer). A first power-on touches neither, so the modem should boot with both left alone [I]; the 9a does.
- **Dynamic link speed** switches Gen1 and full speed by throughput. Without the property Google's path is ours: Gen1 for the ROM, then full speed.

### F3. Userspace [V, strings]

- cbd starts with the 9a's arguments (`ro.vendor.cbd.modem_type=s5100sit`); the 10a's cbd has the BL1 flow and picks it itself (how: [I], the PSP entry of the image's table of contents).
- The modem image's table of contents: BOOT, PSP, MAIN, APM, VSS, DBGCORE, RF_CFG, NV_NORM, NV_PROT, REPLAY, INFO. RF_CFG and REPLAY have no offset in the image: cbd loads RF_CFG from a file under the modem image's `images/default/` and creates a replay region file under `modem_userdata` if missing. In the chroot profile that last one lands on the RAM copy [I].
- Not checked: the listing of the modem image's `images/default/`, and what the 9a's device package and `omamobile-modem`'s props assume about the 9a (`props.conf` names gs201 and cheetah).

### F4. GNSS

The 10a's AoC node says GNSS type 2 and the board has no GNSS LDOs and the 9a's GNSS lines ([NOTES](NOTES.md)): the Kepler core in the modem, as on the 9a, reached through the modem link and a SPI link. [V] (G1): CPIF loads its image (`IOCTL_LOAD_GNSS_IMAGE`), Samsung's gnssd in the modem profile brings it to operational, and the GNSS interface's SPI (`gnss-spi`, `kepler_spi_irq_handler`) carries its traffic. The HAL (`android.hardware.gnss-service`, IGnss) is the 9a's kind, in the `gnss-slsi` profile.

## K. Kernel (offline; `omamobile-stallion-modem`, build-tested only)

| Commit | What |
| --- | --- |
| `18ef76800` | the binding: `samsung,s5400-modem` |
| `86e5826fa` | CPIF: the S5400 variant from `mif,name`, the two boot stages and their masks, the larger MSI block, no BAR fold with the doorbell at 0, the partial reset line held high before power-on, the S5400's shutdown order, a suspend refusal while the modem was powered and is not online |
| `2bad637e3` | the link driver takes the partial-reset line |
| `6149fa02e` | the board file: the modem node, the window override, the partial reset's pin group, all disabled |
| `2ff07a141`, `4810ca654`, `7e680b8b1`, `1dcce8941` | the modem's SPMI bus on two GPIOs (`spmi-bitbang`), bring-up reads of its PMIC and S5910 (`google-cp-spmi`, sequences only with `allow_write=1`), their bindings and the disabled board node (`overlays/modem-spmi.dtso` turns it on) |
| `2e1c5c26b` | the link takes a lane count: one lane for the S5400's ROM (`link_up 1 1`, and CPIF's boot power-on), all lanes otherwise |
| `2ae92fb92` | the host iATU maps the whole memory window, not Google's first 2 MiB: the S5400's BAR0 (the doorbell) lands at 0x40400000, after BARs 2-5 |
| `445ca66d2` | CPIF on an S5400 waits up to 200 ms for the ROM's MSI vectors and takes the one it offers ("Count=1/1"), the status handler sharing it. Without MSI enabled the ROM never writes its boot stage (M5 try 3) |

- Left out of CPIF, each a commented no-op or a refusal for the S5400 only: the clock buffer's sequences, the PMIC's warm-reset sequence (so the dump reset and the dump boot return `-EOPNOTSUPP` before any line moves), the four dump boot modes, dynamic link speed.
- Every S5400 difference sits behind the variant check; the port's author listed the lines other phones execute differently (lookups and checks that are false for them). Reviewed so far: the board file against stock's lines and window [V], and the changes to the control file and to the endpoint driver by reading, not line by line against Google's source. Not read yet: `bootdump_io_device.c`. To do before M5.
- Two additions that are not Google's: the endpoint probe fails if BAR0 lies outside the 2 MiB the host maps, and a non-zero doorbell address on an S5400 is refused.
- The S5400's ROM enumerates as 144d:a5a5, as the S5300's (M2.3). Its BAR sizes are still to be read (the `bus` step, or M5's probe).

## U. Userspace (offline; to do)

- **Done for M4:** the chroot from the owner's factory image (`tools/extract-vendor-chroot -p modem -d stallion`, CP4A.261105.040.A1: cbd, rfsd, gnssd, kepler.bin and the carrier configuration; installed in `/usr/lib/omamobile-vendor/modem/`, never committed); the per-phone props (`ro.hardware=stallion`, `ro.boot.hardware.platform=zumapro`, and `ro.boot.cdt_hwid`, which ABL hands Linux in `/proc/bootconfig`, so the value is written on the phone and never leaves it); `/etc/omamobile/modem-nv.sha256` from the after-stock backup's six modem lines; `omamobile-modem` 0.1.28 and `omamobile-gnss` 0.2.11 installed, `omamobile-device-stallion` 0.1.8 providing the modem policy (no start, no sleep declaration).
- **Done after M5:** `omamobile-device-stallion` 0.1.10 has the 10a's start, `omamobile-stallion-modem-up` (the 9a's script with the 10a's names and the kernel's drivers only; it refuses without the cpif node), the opt-in `omamobile-stallion-modem-boot.service` (not enabled), and sitd's drop-in (`Requisite=omamobile-stallion-modem.service`, the CP ONLINE, the screen-on hint), and provides `omamobile-sitd-policy`. Its `modem-sit.conf.d` sets `[network] sim = auto` and `[audio] card = none`.
- **`omamobile-modem-sit` 0.3.51** (derekross/omamobile#1181, closed 2026-12-05 unmerged; on main 0.3.51 is another change; built and run on the phone as 0.3.46 before the branch was rebased onto 0.3.50; the results below name the number it ran as): `[network] sim = physical | esim | auto`. The 10a's eSIM is on stack 1, whose SIT channel is `umts_ipc1` (MODEM-SIT-RESEARCH 1.1); auto takes the slot whose card is present, the tray first.
- **`omamobile-modem-sit` 0.3.52** (#1181 too, likewise not on main; M6.1; run as 0.3.47, likewise): on the second stack (`umts_ipc1`) the radio is SIT radio power on that stack (`AT+CFUN` reaches stack 0 only), the carrier manifest goes unasked before the attach settings (the modem asks on stack 0 only), and SET_PREFERRED_DATA_MODEM names the stack, through stack 0 and on its own (`radio_power.py`). SET_MOBILE_DATA_STATE carries `[data] roaming` (stock's `(enabled, roaming)`; it sent roaming 0 before, on every phone).
- **`omamobile-device-stallion` 0.1.11:** Google's modem service platform (`shared_modem_platform -s`) in the `modem-svc` vendor chroot (`tools/extract-vendor-chroot -p modem-svc -d stallion`: the daemon, servicemanager, vndservicemanager, the VINTF manifests and the UE capability files of `/vendor/firmware/uecapconfig`, from the owner's image, never committed), as the unit `omamobile-stallion-modem-svc`, which the modem's start starts after the drivers and before the CP boots. **From 0.1.15 it is opt-in, off by default** (the maintainer's decision for every phone, derekross/omamobile#1189 and #1184): a closed daemon run as root, until a day-of-use record (the files under `data/vendor/radio`, names and sizes only, and no network socket) is in. It runs only once the owner has created `/etc/omamobile/modem-svc-enable`. Without it the modem still starts, but the eSIM didn't register on stack 0 (2026-12-03 below), so an owner who wants mobile data creates the switch along with enabling the modem.
- **The eSIM by the slot mapping (decided 2026-12-05):** the maintainer chose derekross/omamobile#1207's way for every phone: sitd stays on stack 0 and maps the eSIM onto it with `SET_LOGICAL_TO_PHYSICAL_SLOT_MAPPING`, which on the 10a works with the service platform running (2026-12-03 below). #1181's second-stack path is closed. The device package sets `[network] sim_slot = auto`, since #1207's own default leaves the mapping alone. `[data] modem_roaming` is gone with #1181: the eSIM carried data with the roaming byte 0 on 12-01 (stack 1) and 12-03 (stack 0, the mapping).
- **`omamobile-gnss` 0.2.12** (G1): the 10a takes the 9a's branch (`google,zumapro-stallion`), `status` says `chip powered: modem` on the modem-core phones (there is no GNSS rail), and the HAL client builds without an NDK: bionic's and libbinder_ndk's headers from AOSP source, the project's pinned Android clang with lld, crtbegin from bionic's source and a small crtend of our own (`bionic/Makefile`, `BIONIC=` and `BINDER=`). `tools/extract-vendor-chroot` allows `-p gnss-slsi -d stallion`, and its install line now carries `STUBS`, without which gnssd can't link its connectivity stub. G1 ran with a local build of 0.2.12 that also recorded the vendor chroot's namespace PID with a shell builtin (`ns_pid_record`): the awk there reads its own `/proc/self` and records its own short-lived PID, so `run` and `ns` can't enter the namespace. The filed package leaves that fix to open #864, which carries the same change: the 10a's own start (the modem profile with `OMAMOBILE_MODEM_GNSS=1`, the HAL through `omamobile-gnss`) uses neither `run` nor `ns`, only a gnssd started by hand through `run` does.
- The RF configuration file and the replay region file (F3).
- `omamobile-device-stallion` blocks the modem unit (`10-stallion-no-start.conf`) and blacklists `cpif`, `shm_ipc` and `pcie_gs201_cp`: both stay until M5 has passed.

## Runbook

The 9a's steps ([tegu MODEM-PLAN](../tegu/MODEM-PLAN.md) "Runbooks") with the 10a's values. Read-only first, one change per boot.

### M0: read-only, the current kernel (risk: none)

- **M0.1, partitions against the backup. Passed 2026-11-27:** `tools/nv-backup -d stallion --check` against the after-stock backup of the same day: `efs`, `efs_backup`, `modem_userdata`, `persist`, `modem_a`, `modem_b`, `metadata`, `trusty_persist` and `trusty_userdata` all SAME.
- **M0.2:** the four `cp*` reserved-memory nodes against `/proc/iomem` (none System RAM); `/chosen`'s names; the modem units' state.
- **M0.3, the lines, one controller per read** (the pin controllers' `pins` files in debugfs; never all at once): gpp16-0..3, gpp12-2/3, gpp8-3 and gpp21-6 (`10840000` [I: the 9a's controller for gpp]); gpa7-3 and gpa3-2/3; gpa5-0..2; gph0-0/1. Expect outputs low or inputs and the cp2ap inputs low. **Record gpp21-6:** if the bootloader leaves the partial reset low and nothing raises it, the modem stays in reset. Record gpa5's pulls: on the 9a the bootloader's pull-downs hid the cp2ap lines.
- **M0.4:** `/sys/kernel/debug/clk/zumapro_gpio_peric0/clk_flags` reads `CLK_IS_CRITICAL` (the 9a's hang with a writable GPIO gate); PMU 0x3ec4 through the regmap reader, bit 0 clear.
- **On the laptop:** the modem image's `images/default/` listing, from the owner's factory image.
- Stop: an ap2cp output or a cp2ap input high (the bootloader left the modem powered): record it and plan a power-off before M2.

### M1: build and flash (risk: low)

The modem branch rebased on the kernel the phone runs, images with `modem-cpif` **not** applied (the board file's nodes are all disabled, so the device tree changes only by disabled nodes and the pin group). Pass: the phone as before, `smoke` clean, the pin group present.

### M2: the link only (risk: medium)

New on the 10a: **`link_up 1 1`** (one lane). With two lanes the ROM link stops in Polling.Compliance.

The link overlay (controller, PHY and modem node on, no CPIF), the link module with `allow_hw=1`, one step per run, the 9a's M2.0 to M2.4: bind; `cp_on` then `cp_off` (the partial reset high first; expect cp2ap-wakeup within 0.5 s with stock's pulls); the PMU isolation round trip; `link_up 1`, `id`, `link_down`, `cp_off` (record the S5400's device ID and BAR sizes: unknown); `bus`. Dead-man for each: `systemd-run --unit=x-deadman --on-active=120` with `link_down` and `cp_off`. Stop: "no L0" three times, a UFS error-handler pass, a hang (the watchdog).

### M3: bind CPIF, no modem power (risk: low)

`modem-cpif` applied, the link module without `allow_hw`, then `shm_ipc` and `cpif`. Pass: the 9a's device list, every ap2cp line low **and the partial reset as M0.3 found it**, PMU 0x3ec4 0, nothing changed 60 s later. Stop: a "poweron" or "link up" line. Rollback: reboot.

### M4: rfsd alone on RAM copies (risk: low)

The 9a's M4 on the 10a's chroot: the RAM copies match the backup, rfsd logs Touch and Verified and no Expand, Create or Clear. The modem stays unpowered.

### M5: first boot to ONLINE (risk: medium-high)

cbd with `CBD_ATTEMPTS=1`. Expect, new against the 9a: "Load CP BL1" and boot stage 0x3FFF, the bootloader and 0xFFFF, the link down and up again, then the main firmware and ONLINE. Stop: `-EINVAL` or `-EOPNOTSUPP` from a boot mode (the port misses a path cbd takes: record which), a boot stage that stays short of its mask (record all six MSI fields the port prints), a modem crash before ONLINE (leave it, reboot), a UFS line, any NV stop line. Afterwards M0.1 again.

### M6 and on

Two reboots with the modem up, then the SIM stage and GNSS, as the 9a's plan. Sleep with the modem up is not part of this plan.

## Results

### 2026-11-27: M0.1 to M0.4, read-only

Kernel `7.3.0-rc6-omamobile-push1-g5ed053b67bd6`.

- **M0.1:** as above, all SAME.
- **M0.2:** `cp-extra@e8000000`, `cp@ea400000`, `cp-msi@f6200000` and `cp-aoc@197fd000` are in the device tree, and the first three read "reserved" in `/proc/iomem`, none System RAM. `/chosen` has `plat` and `config`. No `omamobile-modem` or `omamobile-gnss` package on the phone yet.
- **M0.3, one controller per read:**
  - `10840000`: gpp12-2 (power on), gpp12-3 (nreset), gpp8-3, gpp16-0, gpp16-1 and gpp16-3 are inputs reading 0, pulled down except gpp16-0 and gpp16-1; gpp16-2 (pda-active) is an output at 0.
  - `10c40000`: **gpp21-6, the partial reset, is an input pulled down, reading 0.** The bootloader leaves it low, so the driver has to raise it before the power-on; the port does.
  - `154d0000`: gpa7-3 an input pulled down at 0; gpa3-2 and gpa3-3 (the SPMI pins here) inputs at 0.
  - `154e0000`: gpa5-0 (ps-hold) and gpa5-2 (phone-active) inputs at 0 with no pull; gpa5-1 (cp2ap-wakeup) an input pulled up, reading 1, as the board file's pulls have it.
  - `12040000`: gph0-0 and gph0-1 inputs pulled down at 0.
  - No ap2cp output is high: the modem is unpowered.
- **M0.4:** `zumapro_gpio_peric0` reads `CLK_IS_CRITICAL`. The PERIC1, ALIVE, FAR_ALIVE and HSI1 GPIO gates read `CLK_IGNORE_UNUSED` with an enable count of 0. The PMU's isolation bit was not read by itself; the link driver's status shows it at M2.0.

### 2026-11-27 and 11-28: M2 to M4

- **M2.0 passed** (`7.3.0-rc6-omamobile-push1-g6149fa02ed82`, `modem-link`): "modem PCIe ch0 bring-up: 2 lanes, steps enabled, modem lines here", PMU 0x3ec4 0xc0.
- **M2.1:** after `cp_on` (the partial reset high first) cp2ap-wakeup reads 1 (its pull-up), and ps-hold and phone-active stay 0 for 5 s. On the 9a they rose within 0.5 s; the S5400's ROM raises nothing before its link has trained [I]. No UFS line, Wi-Fi unaffected.
- **M2.3, two lanes: no link.** "no L0, LTSSM 0x3" on all three tries: Polling.Compliance (DesignWare's numbering), so a receiver was detected but no training sequences came back on every lane that had one.
- **M2.5, the SPMI bus** (`g1dcce8941b18`, `modem-link` and `modem-spmi`, both modules loaded by hand): with the modem off the S5910 reads 0x200 0x02, 0x201 0x00, **0x20e 0x00 (low power off)**, 0x211 0x47, 0x215 0x7f, 0x236 0x0e, 0x240 0x11: the on-sequence's values, so the clock buffer is awake, and stays so with the modem on and after `cp_off`. The modem's PMIC answers only while the modem is powered: OTP version 0x31 at 0x30e, and 0x675 0xa1, 0x67d 0xbe already (the warm-reset sequence's values). Power and clock reach the modem.
- **M2.3, one lane: link up.** Google's driver asks for one lane for the ROM, and its root complex driver sets the port logic to that width; the port didn't. With `link_up 1 1`: "link up: Gen1 x1 (target Gen1), try 1", LTSSM 0x11, `id` **endpoint 144d:a5a5 class 000000**. Commit `2e1c5c26b`. No UFS line.
- One boot after the flash of `g2e1c5c26b281` never reached the root (no journal, no pstore) and returned to fastboot with slot B's retry count still 3; `fastboot reboot` then booted normally. Not understood; watch for it.
- **M3 passed** (`g2e1c5c26b281`, `modem-cpif` and `modem-spmi`; the link module without `allow_hw`, then `shm_ipc` and `cpif`): "s5400 is created!!!", "MODEM:s5400 LINK:PCIE", the shared memory as the 9a's (IPC 0xea400000, PKTPROC 0xe8000000, PKTPROC_UL 0xe9c00000, MSI 0xf6200000, GNSS_FW 0xeac00000), "gnss_v_base=", the 9a's device list and 30 rmnet; every ap2cp output low, the partial reset an output at 0, PMU 0xc0, the CP OFFLINE. UFS 0.
- **M4 passed:** the five RAM copies match the backup, the three salted NV checksums match, baseband g5400i-260818-261007-B-16536938; rfsd: Touch, IsCsumCorrect, Verified, "file is ok"; no Expand, Create or Clear. The unit's stop left its witness, no start marker. UFS 0.
- Next, M5 after a reboot: the link module has to be loaded with `allow_hw=1` for cbd's power-on, and CPIF can't be unloaded.

### 2026-11-28: M5, three tries

Each on a fresh flash (slot B's tries refilled), with M0.1 all SAME before the first. `/run/m5-start.sh` (the 9a's start without its latch and phone service: a sleep inhibitor, the link module with `allow_hw=1`, `shm_ipc`, `cpif`, `modem check`, the profile as a transient unit with `CBD_ATTEMPTS=1`).

- **Try 1 (`g2e1c5c26b281`): cbd stopped before the power-on.** The 10a's image keeps its RF configurations as `RF_CFG_<hash>.gz` next to `modem.bin` (67 files with `hardware_config.json` and `pw_token_db`); cbd picks one from the board's CDT values (hardware index 15, project 19) and unpacks it with `timeout 60 gunzip -c ... > /data/vendor/radio/image/RF_CFG_<hash>`, and the profile had no `radio/image`: "No HW config path can be found", "BIN() open fail", "start boot fail". The CP was never powered. Fixed in `omamobile-modem` 0.1.29.
- **Try 2: the ROM link and BL1, then the endpoint probe refused.** "Power on CP", "Load CP BL1", "xmit bootloader complete!", ROM link "Gen1 x1", the bus scan: root port 144d:ecec, the S5400 144d:a5a5 class ff0000 with BAR0 64 KiB (64-bit) at 0x40400000, BARs 2-5 1 MiB each at 0x40000000-0x403fffff, an expansion ROM. The probe refused the doorbell, outside the 2 MiB the host mapped. Fixed in `2ae92fb92`.
- **Try 3 (`g2ae92fb923d2`): the ROM never answers.** Doorbell mapped ("BARs kept as assigned, doorbell at BAR0"), BL1 at 0xEA410000 (size 0xB400, its header reads "S5400"), the doorbell rung with no error, then `boot_stage` 0x0 for 5 s (`sub_boot_stage`, `otp_version`, `flag_cafe`, `db_loop_cnt`, `db_received` all 0) and "check_boot_status fail". On the 9a the ROM had written 0xFF by the first read. Read afterwards, with the CP still in BOOTING: no error bit at either end of the link (Status, DevSta, UESta, CESta, the root port's secondary status), Mem+ and BusMaster+ on both; the AP's writes to the MSI page are there (read from DRAM through `/dev/mem`). The endpoint's MSI capability is "Count=1/1" in the ROM, so CPIF's request for 4 vectors fails ("Can't get msi IRQ"), as it would in Google's driver; programming the capability by hand (address 0xf6200000, enabled) minutes later changed nothing. No UFS line in any try; Wi-Fi unaffected; the profile's stop powered the CP off each time.
- So the ROM's writes to AP memory don't land, or it never gets past its PCIe setup. Next, offline: what stock does before the ROM boot that the port doesn't. Candidates: the HSI1 S2MPU (stock opens a window per shared region with `s2mpu_open()` in `register_pcie()`; on the 9a everything passed untranslated, which the 10a's newer bootloader need not do [I]), and the RF configuration the S5400 needs in place before the ROM runs.

### 2026-11-28: M5 try 4, ONLINE

`g445ca66d2019` on a fresh flash, the same start. The ROM's MSI capability offers one vector; CPIF now takes it ("S5400: MSI offers 1 vector(s)"), enables MSI at 0xf6200000 before the doorbell, and the ROM answers at once: boot stage 0x3FFF, the bootloader and 0xFFFF, the link down, CP2AP_WAKEUP up, the link back at Gen3 x2, then INIT_START, PIF_INIT_DONE, PHONE_START, INIT_END and "s5400->state changed (BOOTING -> ONLINE)" at 17.9 s of uptime, about 2 s after power-on. No UFS line, no oops. CPIF's "umts_ipc0/oem_ipc3 not opened" lines are expected with nothing reading those channels.

### 2026-11-28: M6.1, the phone service and the eSIM (open)

Same boot. `omamobile-sitd` 0.3.45 on `umts_ipc0`: GET_SIM_STATUS answers (the SIT protocol is the S5300's), card absent. A read-only GET_SIM_STATUS on `umts_ipc1`: card present, one USIM application, ready. GET_SLOT_STATUS (through stack 0; stack 1 answers error 6) lists two slots: physical slot 0 is the eUICC (an EID, two ports), physical slot 1 the empty tray, and the modem maps logical 0 to the tray and logical 1 to the eSIM.

sitd 0.3.46 with `sim = auto` took the eSIM's channel, read its home network code (the carrier database's entry for it, APN found), set the attach APN, the data profile and NR mode 0, switched the radio on and waited 180 s for packet registration: never. What followed, by hand, one request at a time (nothing on the do-not-send list; the NV stays a RAM copy):

- `AT+CFUN` on `umts_router` reaches stack 0 only: stack 1's GET_RADIO_POWER stayed 1 (stop network). SET_RADIO_POWER 2 on `umts_ipc1` turns stack 1 on (IND_RADIO_STATE_CHANGED 2; GET_RADIO_POWER then reads 10).
- 6 s after radio on, every time: CS state 3 (denied), PS state 20 with the emergency byte 1. Stock's table maps SIT state 20 to Android's REG_EM (`ProtocolNetVoiceRegStateAdapter::GetRegState`): emergency-attached. The reject cause bytes stay 0, no IND_REG_FAILED comes (with SET_LOCATION_UPDATE_SETTING 1 too), and `AT+CEER` has "No cause information available". The serving cell's MCC is not the eSIM's home MCC: it is roaming (only "same or not" was printed, never a code).
- Changed nothing, each followed by a radio cycle on stack 1: SET_PREFERRED_DATA_MODEM 1 (on either channel), SET_UICC_SUBSCRIPTION 1, an initial attach APN left empty (the network's default), the IMEI checked (15 digits, Luhn valid, on both stacks; never printed). SET_NTW_MODE_AUTO and GET_AVAILABLE_NETWORKS are refused on stack 1 (error 2). GET_ALLOW_NETWORK 0x0403fe converts (stock's `ProtocolNetGetAllowNetworkAdapter::GetRat`) to GSM, UMTS, LTE and NR: LTE is allowed.
- SET_MODEM_CONFIG 2 is refused (error 2: both stacks already active); 1 is accepted. SET_LOGICAL_TO_PHYSICAL_SLOT_MAPPING: the 17-byte form and the 21-byte port form (stock's `BuildSimSetLogicalSlotPortMapping`: count, then physical slot and port per logical slot) mapping logical 0 to the tray are refused (error 7, error 6 through stack 1); logical 0 to (physical 0, port 0) timed out after 30 s but took effect: the eSIM then reads on stack 0 and nothing on stack 1. On stack 0 with SET_RADIO_POWER 2 and SET_PREFERRED_DATA_MODEM 0: PS 0 (not searching), emergency byte 1; `AT+CEREG?` 0,0, `+COPS: 0`. 
- OEM_SET_CARRIER_CONFIG_MANIFEST with the home carrier's manifest, unasked (the modem never sent OEM_IND_CARRIER_CONFIG_SIM_INFO on either SIT channel): accepted, the modem changed its NR mode to 1 itself, registration unchanged. The S5400 sends something on `oem_ipc3` every few seconds (protobuf-like, about 1.2 KB, not read).
- Throughout: the CP ONLINE, no UFS line.

Not known then: why the network refused. The second boot (below) answers it. Planned next, on a fresh boot with nothing else sent first: the carrier manifest and SET_PREFERRED_DATA_MODEM on the eSIM's stack before its first radio on, then SET_RADIO_POWER 2 there; then the mapping to stack 0 before the first radio on. And from the owner: whether mobile data worked on this eSIM under stock in the same place.

### 2026-11-28: M6.1 on fresh CPs: registered, the bearer up, no downlink

The owner: the eSIM is a roaming data eSIM that had working data under an Android build with Google's RIL at this place. Two boots: a plain reboot (`omamobile-stallion-modem-up` for the first time: the latch, the inhibitor, ONLINE in 8.5 s), then a fresh flash. Before each, `tools/nv-backup -d stallion --check`: all SAME.

- **Registration works with stock's order, on a fresh CP.** Through stack 0 SET_PREFERRED_DATA_MODEM 1; on stack 1 the home carrier's manifest (OEM_IND_CARRIER_CONFIG_STATUS 0, 0 seven seconds later), SET_PREFERRED_DATA_MODEM 1, the attach APN, SET_PS_SERVICE 1, then SET_RADIO_POWER 2 on stack 1 alone, never `AT+CFUN`. Security mode and identity indications (IND_SECURITY_ALGORITHMS, IND_CELLULAR_IDENTIFIER_DISCLOSURE) came 13 s after radio on, and **PS 5 and CS 5 (roaming) on LTE 65 s after radio on**. So the first boot's refusal came from its order (`AT+CFUN=1` first, no data modem, no manifest), and every later attempt in that boot inherited it.
- **The bearer:** SETUP_DATA_CALL on stack 1, CID 1: status 0, active, IPv4 with two DNS servers. The uplink reaches the CP: UL queue 1's pointers in AP memory moved to 0x12a/0x12a (the CP consumed 298 packets). **The downlink never moved:** all four DL queues kept rear 0 (the CP's delivery pointer, in sktbuf mode) with fore 4467 (the AP's buffers), the queues' MSI blocks (GIC 449-452) never fired, and every `rmnet` read rx 0. Pings over `rmnet15` (stock's name for socket 1's first bearer: `ifstart` = half the rmnet count) left the bearer up; pings over `rmnet0` were followed by the bearer's release and a run of IND_REG_FAILED. SET_MOBILE_DATA_STATE is stock's `BuildSetMobileDataState(enabled, roaming)`; sitd sends roaming 0. With 1, 1 the bearer stayed up for 25 s with nothing sent, and still no downlink.
- **A CP crash.** On the fresh flash, with SET_MOBILE_DATA_STATE 1, 1 sent before radio on (new against the run that registered): CRASH_EXIT with an empty reason 95 s after ONLINE, at the moment registration completed (the network's default bearer coming up). The profile recorded it and left it down until the reboot; no UFS line.
- **Ruled out:** the 36-bit address capability (CP 0x7, AP 0x3, but stock's tree has `pktproc_use_36bit_addr = 0` too); a write filter on the downlink region (the uplink queue the CP writes lies in the same 32 MiB `cp_rmem_1` block, and both phones' stock trees have the same reserved regions and the same `use-sysmmu`, `separated-msi` and `use-cache-coherency` on the link).
- **Differs from stock:** stock's tree has `pktproc_dl_use_hw_iocc = 1` and all three DL regions cached, where the overlay runs them uncached without IOCC (as on the 9a, where data works on stack 0). The eSIM on stack 0 (the 21-byte port mapping, logical 0 to physical 0 port 0; the CP then sends OEM_IND_CARRIER_CONFIG_SIM_INFO, which never comes on stack 1) registered in neither boot: PS 0 with the emergency byte, network requests timing out.
- Next: the data path. CPIF's legacy and pktproc downlink for a socket-1 bearer in Google's source (which queue and channel the CP uses for stack 1), and a run on stack 0 on a fresh CP with the mapping sent before anything else. Then sitd: SIT radio power on its own stack, the data modem, the manifest and the roaming flag (MODEM-PLAN U).

### 2026-11-28: M6.1 passed: mobile data on the eSIM

Two more boots (a fresh flash each; slot B's tries spent by plain reboots in between). Before each, the NV check: all SAME.

- **Two more CP crashes, and what they share.** The stack 0 run (the port mapping first, then the manifest in answer to OEM_IND_CARRIER_CONFIG_SIM_INFO, SET_PREFERRED_DATA_MODEM 0 timing out, radio on) ended in CRASH_EXIT with an empty reason as registration neared, as the earlier one on stack 1 did. In all three, the link was cycling between the CP's wake requests (up for about 100 ms, then "link down, PHY powered down", every 1-2 s), and PHONE_ACTIVE dropped 1.6-2.1 s after a link power-down with no wake request between; the FMT and RAW rings were empty.
- **Google's modem service platform.** The `oem_ipc3` traffic CPIF dropped ("oem_ipc3 is not opened", 58 times in a boot) is gIPC to `shared_modem_platform`, which stock starts at every boot (`init.shared_modem_platform_l.rc`, class core). Its services include the CP's properties, a remote file system, UE capability files, the modem's temperature (written to `cp-tm1`, absent here), logs and statistics. It ran in a new vendor-chroot profile, `modem-svc`, with a private binderfs, servicemanager and vndservicemanager, the `oem_ipc` channels and `umts_boot0` (its modem state watch), and no NV partition (stock gives it `modem_userdata/replay`). It registered its AIDL service and saw the CP go OFFLINE, BOOTING, ONLINE. At attach the CP asked it for three UE capability files: an AP PLMN mapping, a set for the serving network and an LTE set (names not recorded here). The first try failed because `/vendor/firmware/uecapconfig` was missing from the chroot; with it added, the CP retried and got all three (2975, 11821 and 50821 bytes). The drops stopped.
- **The downlink is on `rmnet0`.** With the service running, stack 1's order registered in 4.7 s (PS and CS 5, LTE) and the bearer came up (CID 1, IPv4, two DNS servers), but `rmnet15` again got nothing. One ping through each of rmnet0-3 and rmnet14-21, all up with the bearer's address: only `rmnet0` got a reply, and DL queue 0 moved for the first time. So the second stack's first bearer is `rmnet<CID - 1>`, as on stack 0 and as sitd already picks it; the `ifstart` reading above was wrong. On `rmnet0`: ping 3 of 3, both carrier DNS servers answered, HTTP got its reply, and 2 MB over HTTPS took 0.59 s (about 27 Mbit/s), DL queues 0 and 2 in use. The CP stayed ONLINE through all of it and after (25 minutes so far, no crash, no UFS line).
- **Not separated:** which of the two made the downlink work. Both changed in this boot: the service platform answering the capability requests, and the device. The earlier `rmnet0` pings (bearer released, IND_REG_FAILED) ran without the service. Nor is it known whether the service is what stopped the crashes (one boot without a crash).
- **sitd 0.3.47 end to end** (the radio already on from the test run, so not its radio-on path): `sim = auto` took the eSIM after the tray's 10 s grace, SET_PREFERRED_DATA_MODEM 1 through both stacks, the APN from the carrier database, the internet bearer (CID 1). IMS failed (the IMS bearer's setup answered status 2253: a data-only eSIM), so sitd serves data only. `omamobile-sit data on` found the bearer on `rmnet0`, added the metric-700 route behind Wi-Fi, and a request bound to `rmnet0` got its 204. The manifest is set in the phone's own `/etc/omamobile/modem-sit.conf` (`carrier_manifest`; never committed).
- **A reboot with the modem up** (`systemctl reboot`, the owner's go): the profile's stop saw the CP OFFLINE before the daemons went, the unit ended in success and removed the latch; back on slot B.
- **The cold start, unattended** (the next boot, `omamobile-stallion-modem-up --phone`): the service platform's unit, ONLINE, then sitd 0.3.47 by itself: the eSIM after the tray's grace, radio state 0 on the second stack, the manifest sent unasked, SET_PREFERRED_DATA_MODEM 1, the carrier config status 0 0, SIT radio on, **packet registration 5.4 s after radio on** (roaming, LTE), the internet bearer, IMS refused as before (data only). `omamobile-sit-data` (enabled on this phone) took `rmnet0`; 1 MB came at about 2 MB/s. With Wi-Fi switched off for a minute (a timer armed to switch it back on), the default route was `rmnet0`, names resolved and HTTPS answered; with Wi-Fi back, the route went back to it. No `oem_ipc3` drop, no UFS line.
- Next: GNSS, sleeps with the modem up (the sleep declaration), and the modem's boot unit by default once those hold.

### 2026-11-28: G1, GNSS runs; no satellites indoors

The boot after a fresh flash, `omamobile-stallion-modem-up --phone --gnss` (the modem profile with `OMAMOBILE_MODEM_GNSS=1`), indoors and away from windows.

- **The engine.** gnssd started 20 s after ONLINE, CPIF loaded the GNSS image, and gnssd brought the core from code load to operational and listened on `@GNSSND`. Two things kept it from starting on the first try (U): the image was installed without its `STUBS` file, so the connectivity stub wasn't bound in (fixed in the tool), and the profile's namespace PID file named a process that had already exited, so `run` couldn't enter the namespace (fixed in the local 0.2.12 build this session ran with; in the filed package, left to #864).
- **The session, through the package** (`omamobile-gnss force`, then `unforce`): the bridge, the service and the `gnss-slsi` profile; the HAL opened, our client registered its callbacks, started the session and NMEA, and answered the HAL's time and location requests (no injection: nothing to give it). The first NMEA sentence reached the bridge about a second after the start. Only the HAL's sensor link failed (`TGT_MEMS initInterface: fromBinder() failed`: no Android sensor service), which the 9a lives with too. The SPI link: about 8.5 Kepler interrupts a second through the session, no SPI error line.
- **No satellites.** In 15 s through the bridge's terminal: 61 `$PSAMCLK` and 61 `$PSAMAID` (Samsung's own sentences), no GGA, no GSV. A cold start indoors with no assistance data, so this says nothing yet about reception; the 9a's fixes were all by a window.
- **The stop.** After `unforce` the bridge's idle lease ended the session about a minute later; the service stopped in success, the hang marker was removed, and the modem and gnssd stayed up (the session stop ends only the HAL and client).
- Next: a session by a window or outdoors (the fix count, satellites in view and used, the time to first fix; no positions recorded); then the Location switch's path (GeoClue through the socket), as the 9a's G-stage.

### 2026-11-28: a hang with the modem up, awake

The boot after the 14:30 flash, kernel `7.3.0-rc6-omamobile-push1-g445ca66d2019`, the modem brought up with `--phone --gnss` and the GNSS session stopped (G1 above); the phone idle on the cable, awake (the modem's sleep inhibitor held), nobody using it.

- **What the journal shows.** It ends at 2,443 s of uptime (about 40 minutes after the boot), in the middle of the main link's power cycle that runs about once a second while the modem idles it: "link down, PHY powered down", the CP's wake pin, then "external PLL lock 1, … CDR lock 1", "link up: Gen3 x2", the iATU and the root port restored, and nothing after the last "root port windows restored". No oops, no watchdog line, no UFS error line.
- **What it did.** The phone stopped answering over USB (the gadget stayed on the bus, no ARP reply) and stayed so until about 18:48, when it was found and booted again; whether that boot came from the owner's buttons or a reset isn't known. Its console record in pstore was overwritten by the boots after it, before anyone read it.
- **Like the 9a's.** The 9a's test kernel hung once at a link power-up while awake (its "Suspend with the modem on" entry), and its GPIO clock gate fault hung it within minutes of ONLINE; this one came after about 40 minutes of the idle link cycle. One case is no pattern; it is recorded so the next one can be compared.
- **Not the 9a's gate fault:** `zumapro_gpio_peric0` reads `CLK_IS_CRITICAL` on `…-gf4390efbbee1`, which is the hung kernel plus three audio commits.
- **Next time:** read `/var/lib/systemd/pstore/` on the first boot after such a hang, before any other reboot. The modem stays a by-hand start until this is understood.

### 2026-11-30: a second hang with the modem up

Kernel `7.3.0-rc6-omamobile-push1-gd40999182c02`, the modem started by hand on 2026-11-29 at 23:24 and left up, the phone idle and awake (the modem's sleep inhibitor held).

- **What the journal shows** [V]: the boot ends on 2026-11-30 at 15:45:11, about 16 hours after the start, again in the idle link's power cycle: the root port's windows restored, the CP's wake pin, and last "link down, PHY powered down". No oops, no watchdog line, no UFS error line.
- **What it did** [V, the owner]: no reset. The phone stayed hung until its battery ran out, and was found black and off on 2026-12-01. The cluster watchdog didn't reset it, so a hang here isn't bounded by the watchdog.
- **No console record:** the first boot after it (the owner's buttons, 2026-12-01 21:10) was not read before the next ones, and pstore holds only the latest boot's console.
- **Two of two hangs with the modem up** came in the idle link's power cycle, 40 minutes and 16 hours after ONLINE. The start's guard counted both and held the modem off until a human cleared it (BRINGUP-M2, 2026-12-01 evening).
- **What follows:** the modem stays a by-hand start, and a by-hand start is stopped when the test ends rather than left up. Next: whether keeping the link from idling while the modem is up (the power cycle that both hangs ended in) stops the hang.


### 2026-12-03: M6.1 again, the eSIM on stack 0 after the slot mapping, with the service platform

Kernel `7.3.0-rc6-omamobile-push1-g5b6673e9ccd9`, `omamobile-modem` 0.1.29, `omamobile-modem-sit` 0.3.52 installed, `omamobile-device-stallion` 0.1.14; the modem off for the boot until this run, the phone on the charger. The question is the maintainer's on derekross/omamobile#1181: with `shared_modem_platform` running, does the eSIM register on stack 0 after `SET_LOGICAL_TO_PHYSICAL_SLOT_MAPPING`, and which eUICC port holds the profile. The run used #1207's own sitd (head `d18750b5`) from RAM through a `/run` drop-in on `omamobile-sitd.service`, nothing installed. It had one local change, the maintainer's point 2 on #1207: the mapping waits 60 s, a timeout isn't a refusal, and it goes out once. Configuration: the phone's, with `[network] sim_slot = esim` and `ims = no`. `tools/nv-backup -d stallion --check` read every NV partition SAME before and after. The owner was away; the lead ran it over USB SSH with the owner's go, under a 12-minute dead-man that would have stopped the modem.

- **The start** [V]: `omamobile-stallion-modem-up` without `--phone`: CP ONLINE about 9 s after the start, the service platform active before sitd.
- **The slots before anything was sent** [V]: `GET_SLOT_STATUS` is 421 bytes with a count of 2: four fixed 105-byte records, the two unused all zero. #1207's decoder (`len >= 1 + count x 105`) reads it correctly; a check for an exact length refuses it. Physical 0 is the eUICC (card state 1, two ports) with the profile on **port 0**, mapped to logical 1. Physical 1 is the tray (card state 0, one port), mapped to logical 0. `GET_SIM_STATUS`: stack 0 card state 0, stack 1 card state 1 with the USIM ready. #1207's `auto` would have sent the mapping too.
- **The mapping** [V]: logical 0 to physical 0 port 0, **answered after 0.6 s**, error 0. Without the service (2026-11-28) the same request went unanswered for 30 s and took effect anyway.
- **Registration** [V]: USIM ready on stack 0 (`(1, ((2, 5),))`) within a second. The modem asked for the carrier configuration on stack 0; the manifest went back and the status came back 1, cause 0. Then the radio came on, and **packet registration came 6.3 s later**: PS 5 (roaming), RAT 14 (LTE), reject 0.
- **Data** [V]: the internet bearer (CID 1) on `rmnet0` came up 23 s after sitd's start, with `SET_MOBILE_DATA_STATE` 1, 0. 3 of 3 pings and an HTTPS 204 over `rmnet0`, a few KB.
- **The slots after** [V]: logical 0 on (physical 0, port 0), the profile still on port 0, port 1 empty and unmapped, the tray unmapped. Stack 0 reads card state 1 and PS 5 (RAT 14); stack 1 reads card state 0.
- **The stop** [V]: sitd first, then `systemctl stop omamobile-stallion-modem`. The CP went OFFLINE, the latch was removed (a confirmed clean stop), there were 0 UFS error-handler lines, 0 `oem_ipc3 is not opened` lines and no failed unit. The CP went OFFLINE, BOOTING, ONLINE, OFFLINE with no crash. The modem was up about 2 minutes. The run's drop-in and files were removed, and the next boot starts sitd from the package again.
- **So:** on the 10a the eSIM registers on stack 0 once logical 0 is mapped to it, with the service platform running. The service was what the stack-0 runs of 2026-11-28 lacked. The profile sits on port 0 both before and after. The mapping way (#1207) works on the 10a, so the eSIM's own second stack (#1181) isn't needed here.
