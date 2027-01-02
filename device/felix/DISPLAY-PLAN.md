<!-- SPDX-License-Identifier: MIT -->
# Pixel Fold inner display: DECON0 → DSIM0 → ANA6707 under KMS

Status (2027-01-01): **D1 to D4 and D6 passed; D5 (120 Hz) open.** Kernel branch `omamobile-felix-display` (local, head `31b22b2b1`: binding, panel driver with sleep and wake, gs-decon, DTS description, DTS enable, the DSIM's 60 Hz timers), rebased on `omamobile-felix-battery` @ `49435ecf3` (linux-omamobile#545 and #547, unmerged) on `github/omamobile` @ `0ae2eef90`. Worktree `~/omamobile-kernel/wt-felix-display`, output `~/omamobile-kernel/out-felix-display`. The board file enables the display; `overlays/inner-display.dtso` does the same for a kernel without that commit, until it is published. Running on the phone with `omamobile-device-felix` 0.1.12. **Next:** D5, and the strip Hyprland draws at DPMS off (see Results).

The goal, in order:

1. The inner panel under `gs-decon`: flips complete on the panel's TE, with vblank events, replacing the inner simpledrm output.
2. Brightness as a backlight device.
3. A real DPMS off: the trigger masked (`screen_off=1`), and later the panel asleep (`screen_off=2`).

Out of scope here: the cover (DECON1, which stays on simpledrm), inner touch (`st,fst2`), fold-driven output switching, 120 Hz, and the panel's cold init.

## Sources

- `G/` is Google's GPL felix panel driver: `kernel/devices/google/felix`, `display/panel-samsung-ana6707-f10.c`, branch `android-gs-felix-5.10-android15-qpr1` (<https://android.googlesource.com/kernel/devices/google/felix/+/refs/heads/android-gs-felix-5.10-android15-qpr1/display/panel-samsung-ana6707-f10.c>).
- `N/` is [NOTES](NOTES.md).
- `C/` is cheetah's [DISPLAY-PLAN](../cheetah/DISPLAY-PLAN.md): the same DECON0 → DPP0 → DSIM0 pipeline, under the same drivers.

## Facts

- [V] DPP0 scans `0xfac00000` (`RDMA_BASEADDR`), 1840×2208 (`RDMA_IMG_SIZE` `0x08a00730`). That is the inner panel, on DECON0. The range is reserved (`inner_splash_mem`, linux-omamobile#72). `N/` 2026-10-27.
- [V] The init unmasks DECON0's trigger (`SIMPLEFB_TRIG_CON`, `0x1c240030` = `0x00003061`, tear source DDI0), so the inner panel takes a frame on every TE. `N/` 2026-10-27, 2026-12-31.
- [V] Under simpledrm, Hyprland lists the cover (1080×2092) first and the inner panel (1840×2208, scale 3.07) second. The session shows on both. `N/` 2026-12-31.
- [S] `G/`, the mode: 1840×2208, htotal 1840, vsync start and end 2215 and 2222, vtotal 2250, 123×148 mm, clock 248400 kHz at 60 Hz and 496800 kHz at 120 Hz. Rates 1/10/30/60/120 Hz; TE idle 350 µs.
- [S] `G/`, the link: 4 lanes, `MIPI_DSI_CLOCK_NON_CONTINUOUS`, DSC with one encoder, 2 slices of height 32, 8 bpc.
- [S] `G/`, commands:
  - brightness is DCS `0x51`, 16 bits big-endian, normal range 7–2047 (HBM 2049–3320), default 1023, with `0x53 0x20`;
  - all pixels off is `0x22`, back on is `0x13`;
  - display on `0x29` and off `0x28`; sleep out `0x11` (10 ms) and in `0x10` (120 ms);
  - the rate is `0x60 0x08` for 60 Hz and `0x60 0x00` for 120 Hz, behind `B0 62, BD 00, B0 01`, with `F7 07` to update;
  - the build code is read from `0xDB` (`0x0C` EVT1, `0x10` DVT1, `0x11` PVT);
  - the cold init: rails vddr, vddi, vci; reset; sleep out; PPS; TE on; global parameters; window; a rev-gated block.
- [S] `N/` 2026-10-20: the reset is `gpa7-1` (the Pixel 7 Pro panel's pin). The supplies are S2MPG13 LDO28S (`vci`), LDO4S (`vddi`) and `disp_vddr`. None of them is described: nothing here power-cycles the panel.
- [V] The Fold's image has no `devmem`, so `tools/display-hz` doesn't run there. `gs_decon stage=1` logs DECON0 and DPP0 and counts frames (sysfs `stats`). `gs_dsim_cmd`, with `allow_tx` off, logs the DSIM timers and sends nothing.

## Design

- **`gs-decon`**: on gs201 it knows two panels on DECON0, the S6E3HC4 (1440×3120) and the ANA6707 (1840×2208). It picks the mode table whose size matches what DPP0 scans at probe, and refuses any other size, as before. Cheetah is unchanged. The ANA6707 table offers 60 Hz only. `gs_dsim_rates[]` holds the link's 60 Hz pair, so gs-decon recognises the link and puts the panel to sleep at `screen_off=2`; 120 Hz waits for D5.
- **`panel-samsung-ana6707`** (`samsung,ana6707-f10`) takes the panel over as ABL left it, and refuses a panel held in reset (there is no cold init).
  - It registers a backlight (max 2047, default 1023). Brightness 0 turns the pixels off, and `bl_power` turns the display off.
  - `enable` and `disable` are display on and off.
  - `unprepare` is `G/`'s off sequence (the voltage block, then sleep in). `prepare` is `G/`'s initialisation from sleep out for DVT1 and later: the PPS, TE, 60 Hz, the window, the SP block and the voltage block. No reset and no rail change (D6).
  - The `0xDB` build code is logged at the first brightness write that reaches the panel.
- **DT** (`gs201-felix.dts`):
  - `&dsi0` gets `panel@0`;
  - `&decon0` gets `memory-region = <&display_pool>, <&inner_splash_mem>`;
  - `display_pool` is 92 MiB, reusable, below 4 GiB.

  `dsi0`, `decon0`, `cmu_dpu` and `cmu_disp` stay disabled; `overlays/inner-display.dtso` turns them on.

## Gated runbook

Each boot is the human's call. This phone's slot A is stock and B is not marked, so every boot spends one of B's tries, and a fallback to stock costs `userdata` (`N/` 2026-12-31). Before every boot, read `fastboot getvar retry-count:b` when in fastboot, and restore the tries with `fastboot --set-active=b` before they run out. Keep to two boots: D1 and D2 share one, and D3 and D4 the next.

Before every boot, all of these:

- the NV check: `tools/nv-backup --check <2026-12-31 backup>` (the path stays off the repository);
- a kmsg stream to the laptop: `tools/phone-ssh 'dmesg -w' > logs/felix-display-<gate>-$(date +%s).log &`;
- a hang marker: `touch /var/lib/omamobile/felix-display-<gate>` before the boot, removed once the gate passes.

Announce anything the human will see on the inner panel before it runs.

The phone now boots with the `cover-touch` overlay, but that overlay needs `&s2mpg13` and `&cover_touch`, which are only on the local `omamobile-felix-spmic` branch: it doesn't apply to this branch's DTB (fdtoverlay `FDT_ERR_NOTFOUND`, 2027-01-01). These images carry `inner-display` alone, so cover touch and the PMIC nodes are off for the display boots, which keeps to one change per boot. Only for these images, and without committing it: set `DTB_OVERLAYS=inner-display` in `device/felix/device.conf`, run `bin/omamobile images`, then remove the line.

```sh
KERNEL_DIR=~/omamobile-kernel/wt-felix-display KERNEL_OUT=~/omamobile-kernel/out-felix-display \
  PODMAN_USERNS=keep-id DEVICE=felix bin/omamobile kernel
# then modules and images the same way, with DTB_OVERLAYS set as above
```

### D1: read-only (risk low)

On the phone, before the push:

```sh
cat > /etc/modprobe.d/omamobile-felix-display-bringup.conf <<'EOF'
options gs_decon stage=1
EOF
```

`gs_dsim_cmd allow_tx` stays at its default, off. Then `bin/omamobile push` (the human's go).

**Expect:**
- `uname -r` is this build, on slot B;
- `gs-decon`'s DECON0/DPP0 dump shows `RDMA_BASEADDR` `0xfac00000` and 1840×2208;
- `gs-dsim-cmd` binds and logs DSIM0's underrun and `TE_CTRL1` (record both: they are the 60 Hz pair for `gs_dsim_rates[]`);
- `panel-samsung-ana6707` logs "taken over from the bootloader", and `/sys/class/backlight/` holds its device;
- `/proc/iomem` and the log show the `display-pool` reserved;
- `cat /sys/devices/platform/*/1c240000.display-controller/stats` gives about 60 frames/s after 10 s;
- the session still shows on both panels (no cover touch on this image, see above).

**Stop** on an abort, a missing pool (`Failed to reserve`), "unexpected scanout size", or a blank panel.

**Rollback:** push the previous image set, or from fastboot `bin/omamobile flash` with a known-good set (which sets B active and restores its tries).

### D2: brightness, same boot (risk low-medium)

Announce it: the inner panel dims.

```sh
echo 1 > /sys/module/gs_dsim_cmd/parameters/allow_tx
B=/sys/class/backlight/<ana6707 device>
echo 1023 > $B/brightness; echo 400 > $B/brightness; echo 1023 > $B/brightness
```

**Expect:** the inner panel dims and comes back, with no DSI error in the log; "build code 0x.." is logged (record it against `G/`'s map). **Stop** on a DSI timeout or a dark panel: write 1023, set `bl_power` to 0, and reboot if the panel stays dark.

### D3: KMS, next boot (risk medium)

Bring-up file:

```
options gs_decon stage=2 screen_off=0
options gs_dsim_cmd allow_tx=1
```

Then `systemctl reboot` (the human's go). systemd-backlight may restore a saved brightness at boot: that is one `0x51` write, expected.

**Expect:**
- `gs-decon` registers a DRM device, and the inner simpledrm is gone from `/sys/class/drm`; the cover's stays;
- `hyprctl monitors` lists the cover and a DSI output at 1840×2208@60, and nothing else at 1840×2208: no phantom output (raven's, `hold_boot_fb`);
- no "flip timeout" in the log; the session draws on the inner panel and moves smoothly;
- `tools/phone-smoke` shows display, GPU and session passing.

Check the shell's monitor rules and scale on the inner output: the name changes from simpledrm's.

**Stop** on a flip timeout, a frozen or black inner panel, or a second 1840×2208 output (then add `hold_boot_fb` for gs201 and rebuild).

**Rollback:** remove the bring-up file's `stage=2` line and reboot (simpledrm keeps the panel), or push the previous set.

### D4: DPMS, same boot (risk medium)

Announce it: the inner panel goes dark and comes back.

```sh
echo 1 > /sys/module/gs_decon/parameters/screen_off
hyprctl dispatch 'hl.dsp.dpms({ action = "disable" })'; sleep 5
hyprctl dispatch 'hl.dsp.dpms({ action = "enable" })'
```

Then lock and unlock, set the backlight to 0 and back, and set `bl_power` 4 and 0.

**Expect:** each goes dark and comes back with no timeout; the frame counter stops while off (`stats`).

**Stop** on a panel that doesn't come back: write `bl_power` 0 and the brightness, then `hyprctl dispatch 'hl.dsp.dpms({ action = "enable" })'`, and reboot.

### Once D4 passes

Done offline on 2027-01-01:

- **The board file.** `gs201-felix.dts` enables `dsi0`, `decon0`, `cmu_dpu` and `cmu_disp` in `975b51860` on `omamobile-felix-display`; `CHECK_DTBS` is clean against the DECON, DSIM, panel and clock schemas.
- **The package.** `omamobile-device-felix` 0.1.12 ships `vendor/modprobe.d/omamobile-display.conf` (`options gs_dsim_cmd allow_tx=1`, `options gs_decon screen_off=1`). `test/all` passes.
- **The overlay.** `overlays/inner-display.dtso` stays until that kernel change is published: it turns the display on for a kernel without it.

Still to do on the phone, each the owner's call:

1. Install 0.1.12.
2. Push a kernel with the DTS change and no overlay, and check that the display still comes up with D3's Expect lines.
3. Delete `/etc/modprobe.d/omamobile-felix-display-bringup.conf`. Its `stage=2` is the driver's default, and the package carries the rest; an `/etc` file would hide a later package change (AGENTS section 2).
4. Add a NOTES entry with the date and `uname -r`.

### D5 and D6: 120 Hz and panel sleep, one boot (risk medium)

Built offline (2027-01-01, uncommitted on `omamobile-felix-display`, release `7.3.0-rc6-omamobile-push1-g975b5186086f-dirty`; `W=1` and checkpatch clean):

- **`gs-dsim-cmd`** knows the inner link: 60 Hz is ABL's pair (`0x2bf`, `0x31603840`). 120 Hz keeps the underrun and halves `TE_CTRL1` (`0x18b01c20`). ABL's `0x2bf` is `dsim_calc_underrun()` at 120 Hz with the default 1000 µs TE idle on a link of about 1279 Mbit/s, the rate its `TE_CTRL1` gives. So gs-decon now finds the link, and it offers 120 Hz and panel sleep.
- **The panel** switches its rate with `G/`'s manual-mode set (`60 08` / `60 00`). `unprepare` is `G/`'s off sequence (the voltage block, then sleep in). `prepare` is `G/`'s enable from sleep out to before display on, for DVT1 and later: the PPS, TE, the rate, the window, the SP block, `53 20` and the voltage block. The build code `0x84` decodes to revision `0x11` with `G/`'s `get_panel_rev()`, PVT, so DVT1 and later holds. No reset pulse and no rail change: the panel sleeps and wakes over DCS alone.
- **gs-decon** offers 1840×2208 at 60 and 120. With the mif clock (`gs201.dtsi`) and the link known, 120 is the preferred mode, so **the session comes up at 120 Hz**.

Boot: slot B has one try left. Use the modules and fastboot route below, not `push`, so that `flash`'s `--set-active=b` gives B three tries again:

1. `bin/omamobile modules-push` (no reboot; the new release's folder sits beside the running one).
2. Fastboot: Power + Volume Up until the screen goes dark, then Volume Down.
3. `bin/omamobile flash` with `out-felix-display/images`.

Announce it first: the inner panel may look different at 120 Hz.

**D5 Expect:**
- "flip-only KMS on DECON0, 1840x2208, up to 120 Hz" in the log;
- `hyprctl monitors` shows DSI-1 at 120;
- `stats` gives about 120 frames/s with no flip timeout;
- the session moves smoothly.

Then switch to 60 and back to 120 through a monitor rule: same Expect at each rate.

**D6**, in the same boot: `echo 2 > /sys/module/gs_decon/parameters/screen_off`, then DPMS off for 5 s and on, three times, then lock and unlock. Announce it: the inner panel goes dark.

**D6 Expect:** "panel asleep" and "panel awake" (dynamic debug on `gs-decon.c`); no "cold init failed"; the session comes back each time, not a stale frame.

**Stop:**
- on a flip timeout or a black or striped panel at 120: a monitor rule at 60, then reboot;
- on a panel that stays dark after D6: `echo 1` to `screen_off`, DPMS on; if it's still dark, reboot.

**Rollback:** `bin/omamobile flash` from `out-felix-display/images-good-g975b5186086f` (the packaged kernel; its modules are on the phone).

### Later

- D5: 120 Hz (see its result: the panel and the link take the 120 Hz settings, and DECON still sends 60 frames a second).
- The cover on DECON1, and inner touch, each with a plan of its own.

## Results

### D1, 2027-01-01: passed

- **The boot.** Pushed to slot B from `omamobile-felix-display` plus the working changes in this plan: `uname -r` `7.3.0-rc6-omamobile-push1-g0ae2eef909f4-dirty`, `androidboot.slot_suffix` `_b`, only `inner-display` overlaid. `dtbo`, `init_boot` and `vendor_boot` were byte-identical to the 2026-12-31 installed set. The NV partitions matched the 2026-12-31 backup before the push (`devinfo` differs, as expected). The bring-up file held `options gs_decon stage=1`, and `allow_tx` was off.
- **The pool.** `OF: reserved mem: 0x00000000f0600000..0x00000000f61fffff (94208 KiB) map reusable display-pool`. As before this change, `cma: Failed to reserve 384 MiB`.
- **ABL's command line names both panels:** `exynos_drm.panel_name=dsim0:samsung-ana6707-f10` and `exynos_drm.sec_panel_name=dsim1:ea8182-f10`.
- **DECON0 (gs-decon stage 1).**
  - `GLOBAL_CON` `0x00000113` at the first probe and `0x00000133` at the second; `TRIG_CON` `0x00003061`.
  - `BLD_BG_SIZE`, `RDMA_SRC_SIZE` and `RDMA_IMG_SIZE` `0x08a00730`; `RDMA_BASEADDR` `0xfac00000`.
  - `INT_EN` `0x00003000`, `MIF` 2028 MHz, `DISP` 400 MHz.
  - It probed twice, and the first probe deferred.
- **DSIM0 (gs-dsim-cmd, read only).**
  - `LINK_STATUS1` `0x06000758`, `CLK_CTRL` `0x06131f04`, `CONFIG` `0x04887cff`.
  - `CMD_TE_CTRL0` `0x0000006e`, `CMD_TE_CTRL1` `0x31603840`, `UNDERRUN_CTRL` `0x000002bf`: the inner link's 60 Hz pair, which `gs_dsim_rates[]` doesn't hold yet ("unknown link timers: no rate switching").
  - The panel attached with 4 lanes, mode flags `0x400`.
- **The panel.** "taken over from the bootloader". `/sys/class/backlight/1c2c0000.dsi.0` read 1023, `bl_power` 0.
  - systemd-backlight tried to restore a brightness at boot, five times. Each write was refused with `allow_tx` off (`Operation not permitted`, and the driver's "build code read failed: -1"), so nothing was sent to the panel.
  - With `allow_tx=1` at boot (D3) it will write once: expected.
- **The rate.** `stats`: 602 frame starts in 10.0 s, `frame_start_mhz` 60166, so 60.2 Hz; no flips, no timeouts.
- **The session.** Hyprland still listed `Unknown-1` 1080x2092@60 and `Unknown-2` 1840x2208@60 (both simpledrm). No oops or call trace in the log.

### D2, 2027-01-01: passed

- **The setup.** The same boot as D1. `allow_tx` was set to 1 at runtime.
- **The writes.** Writes of 1023, 400 and 1023 to `/sys/class/backlight/1c2c0000.dsi.0/brightness` were all accepted, with no DSI error in the log. The frame rate stayed at 60.2 Hz, with no flip timeouts.
- **The build code.** The first write that reached the panel logged `build code 0x84`. `G/`'s `get_panel_rev()` decodes it as `((b & 0xe0) >> 3) | ((b & 0x0c) >> 2)` = `0x11`, PVT.
- **The first run couldn't be watched.** Without touch, the session's idle put the screen to sleep before the owner could see it.
- **The re-run.** Idle and sleep were held off with a transient `systemd-inhibit --what=idle:sleep` (45 s), the screen was woken with `hl.dsp.dpms({ action = "enable" })`, and then the backlight stepped 1023, 400, 1023, 100 and 1023, 6 s each. The owner saw the inner panel dim at 400, dim further at 100 and return to full each time, with no flicker or corruption.
- **Later gates.** With `allow_tx` on, the shell's own brightness handling can now reach this backlight. Hold idle off the same way for any gate that has to be watched.

### The D3 reboot fell back to stock, 2027-01-01

- **What happened.** `systemctl reboot` into D3 landed in stock's recovery on slot A ("Try again" or "Factory data reset"). The owner chose neither, and reached fastboot with the buttons.
- **The cause.** `fastboot getvar` read `current-slot` a, `slot-retry-count:b` 0, `slot-successful:b` no and `slot-unbootable:b` no. B had run out of the three tries the 2026-12-31 install gave it. The journal shows the D1 boot ending at the reboot and then the next B boot, with no Linux boot between them, so the D3 settings never ran before the fallback. It was the try count, not this change.
- **The way back.** `fastboot --set-active=b` (with the owner's yes) read back `slot-retry-count:b` 3. `fastboot reboot` then booted B with the D3 settings.
- **For later.** Stock ran on slot A, so take a fresh read-only NV backup before any radio, PMIC, AoC or Trusty work (AGENTS section 1). Until B can be marked successful on felix, every boot costs a try: count them, and restore the tries from fastboot before the third.

### D3, 2027-01-01: passed

- **The boot.** `7.3.0-rc6-omamobile-push1-g0ae2eef909f4-dirty`, slot B. The bring-up file held `options gs_decon stage=2 screen_off=0` and `options gs_dsim_cmd allow_tx=1`.
- **The takeover.** `[drm] Initialized gs-decon 0.1.0 for 1c240000.display-controller on minor 3` and "flip-only KMS on DECON0, 1840x2208, up to 60 Hz (at 60 Hz)", after "unknown DSIM timers: 60 Hz only".
  - The inner simpledrm (`fac00000.framebuffer`, card1) was evicted. The cover's simpledrm (card0) stayed.
  - `/sys/class/drm` held `card0-Unknown-1` (1080x2092) and `card3-DSI-1` (1840x2208), and nothing else at 1840x2208. There was no phantom output, so gs201 doesn't need `hold_boot_fb` here.
- **The backlight.** systemd-backlight restored the saved 1023 once, successfully. The panel logged `build code 0x84` at that write.
- **Hyprland.** It listed `DSI-1` 1840x2208@60 at scale 3.0666666 (the config's 3, as under simpledrm) as monitor 0, and `Unknown-1` 1080x2092@60 at scale 1 at 600x0.
  - The cover's scale under D1 was not read, so whether 1 is new is open. It is the cover's simpledrm either way: 2092 is not a multiple of 3.
- **The flips.** After 22 s, `stats` read 267 flips, 0 timeouts, 0 late, average latency 9.6 ms and maximum 16.6 ms, at 60 Hz.
- **`tools/phone-smoke`.** Every required check passed: display (both connectors), GPU (panthor) and session. Its "not ok" lines are the known ones from NOTES 2026-12-31: `cma: Failed to reserve`, `plymouth-start.service` and `voxtype.service`.

### D4, 2027-01-01: passed

- **The setup.** The same boot as D3. `screen_off` was set to 1 at runtime, and idle and sleep were held off with `systemd-inhibit --what=idle:sleep`.
- **Lock and unlock were not run.** Cover touch is off on this image, so the owner could not have unlocked.
- **The steps.** Each sequence ran in this order:
  - `hl.dsp.dpms({ action = "disable" })` (both outputs), 5 s, `enable`;
  - backlight 0, 5 s, 1023;
  - `bl_power` 4, 5 s, 0.
- **The kernel.** While off, `stats` read `trigger_masked 1`, and the frame counter stopped: it stayed at 8636 from +2 s to +5 s on the first run. After `enable`, frames and flips resumed with `trigger_masked 0`. On the re-run, Hyprland's last commits before the mask took about 20 more flips. Every write was accepted. `flip_timeouts` stayed 0 throughout, and the log had no DSI, DECON or panel error.
- **What the owner saw.** The owner missed the first run (10:45) and watched the re-run (10:46:38–10:47:05). The inner panel went dark at each of the three steps (the cover too at the DPMS step), and came back showing the session correctly each time, with no stale frame, garbage or flicker.

### The packaged boot, 2027-01-01: passed

- **The setup.** `omamobile-device-felix` 0.1.12 was installed on the phone with `tools/phone-install-package`, and `/etc/modprobe.d/omamobile-felix-display-bringup.conf` was deleted, leaving `modprobe -c` with the package's two options only. Then the images were pushed: the kernel branch's head `975b51860`, release `7.3.0-rc6-omamobile-push1-g975b5186086f`, with no overlay and the display enabled by the board file.
- **The result.**
  - The takeover: slot B; "flip-only KMS on DECON0, 1840x2208, up to 60 Hz"; outputs `card0-Unknown-1` and `card3-DSI-1`.
  - The settings: `allow_tx` Y, `screen_off` 1, `stage` 2.
  - The backlight: brightness 1023.
  - The flips: 239, with 0 timeouts and 0 late, and a maximum latency of 16.5 ms.
  - `tools/phone-smoke`: every required check passed, and its "not ok" lines are the known `cma` and plymouth ones.
- **Still open.** The overlay stays in the tree until the kernel branch is published.

### D5 and D6, 2027-01-01: D6 passed, D5 open

Release `7.3.0-rc6-omamobile-push1-g975b5186086f-dirty`, booted with `bin/omamobile flash` from fastboot (slot B had one try left).

- **D5, 120 Hz.**
  - gs-decon recognised the link ("link timers for 60 Hz") and offered 120 Hz. With the mif clock present 120 was preferred, and the session switched to it at 9.6 s.
  - The DSIM held the 120 Hz value (`CMD_TE_CTRL1` `0x18b01c20`, read once through `/dev/mem`). The panel was sent `G/`'s 120 Hz manual-mode set with no DSI error.
  - **DECON still sent 60 frames a second** (`FRAME_COUNT`). `HW_TE_CNT` rose about 120 a second at 60 Hz and at 120 Hz alike. On cheetah the frame counter follows the rate, so here either the panel's TE didn't change, or the counter counts two edges per TE.
  - Switches with the screen on were clean, with no flip timeouts.
  - The kernel has no tracefs, and there is no stock capture of felix's DSIM node, so the cause is open. The 120 Hz entries were taken out of the DSIM and DECON tables and out of the panel driver before the commit.
  - Google's driver uses `te_idle_us` 350 and `te_var` 1 for this panel. The 60 Hz underrun doesn't fit those with the link rate `TE_CTRL1` implies; it fits 120 Hz with the 1000 µs default. So a stock capture of `UNDERRUN_CTRL`, `CMD_TE_CTRL1` and the DSIM's `hs-clk` at 120 Hz is the next step.
- **D6, panel sleep (`screen_off=2`).**
  - Seven DPMS off and on cycles over two boots: `panel_asleep` 1, then 0, each time. No "cold init failed", no DSI error and no flip timeout; frames flowed at 60 a second after each wake.
  - The owner saw the session come back correctly each time.
  - The cover goes dark too, because the DPMS call names no monitor.
- **The strip at DPMS off.**
  - The owner saw a horizontal strip glitch for about half a second on the inner panel as it went dark. It appeared at `screen_off` 1 and 2 alike.
  - It also appeared with `allow_tx=0`, with no rate switch and no panel command, so it isn't today's code.
  - Hyprland took 452 ms from the DPMS call to the commit that masks the trigger, and flipped 20 times meanwhile. gs-decon's park and mask come after. The strip is in the frames Hyprland renders in that window.
  - It is left to the Hyprland package work ([#1459](https://github.com/omamobile/omamobile/pull/1459) and its follow-ups). A rate switch with the screen on showed no strip.
- **The rebase.** The branch moved onto `omamobile-felix-battery` (the S2MPG13 interrupt mask, the sub-PMIC, the MAX77759 with both gauges and the nvmem reboot mode), release `7.3.0-rc6-omamobile-push1-g27e66566b41a-dirty`, pushed.
  - `nvmem_max77759` is loaded and `/proc/device-tree/reboot-mode` exists (`nvmem-reboot-mode`).
  - The charger and both gauges are bound.
  - The inner panel came up on gs-decon. The only failed unit is plymouth.
  - D6's cycles passed again on it.
- **The phone's clock** ran about 10 minutes behind the owner's.
