<!-- SPDX-License-Identifier: MIT -->
# External display over USB-C (DisplayPort Alt-Mode, 2K/4K): plan (caiman, zumapro / Tensor G4)

Status (2026-12-20): **research only, nothing built, nothing run on the phone.** No other device in this repo
has DP out (kodiak lists it as `[U]`, kodiak/USB-C-PLAN.md:11,157). Written offline from the linux-omamobile
worktree `~/git/linux-omamobile/.worktrees/caiman` (`L/`), the Google caimito DTS in `~/tmp/caimito` (`C/`),
and the repo plans. Google's GPL kernel is NOT local (no `gs-*` tree found), so every stock-side DP fact
(DP controller base, DECON instance, lane mapping, resolution cap) is `[I]` or open.

Marks: `[V]` read in a file (path:line), `[I]` inference to check on the device or in Google's source.

## 1. The chain, one row per link

| # | Link | Status | Size to finish |
| --- | --- | --- | --- |
| 1 | MAX77779 TCPC (i2c-0 0x25) | **exists**, never loaded on caiman | DT + guarded run: small |
| 2 | TCPM, PD, `typec_displayport`, orientation | **exists** in tree; wiring is DT + glue | small to medium |
| 3 | USB3/DP combo PHY (0x11130000) | **port**: DP half of the PMA is not programmed anywhere | large |
| 4 | DP transmitter (Google `dwc_dptx`) | **from scratch** (no mainline equivalent) | very large |
| 5 | DECON feeding DP, `gs_decon` | **from scratch** for modeset; gs_decon is flip-only | very large |
| 6 | Resolution / refresh | stock cap not verified | read-only check |

## 2. Facts per link

### 1. Port controller
- caiman's TCPC is the MAX77779, I2C 0x25 on `108d0000.i2c` (`i2c-0`), reads give vendor/product 0x56/0x04/0x79, VBUS present at 0x1e, USBSW_CTRL 0x93=0x09; no driver binds. [V] device/caiman/NOTES.md:129-131
- linux-omamobile has the driver: `tcpci_maxim_core.c` with `maxim,max77779-tcpc` and `max77779_variant` (contaminant detection off, ADC/CCOVPDIS registers differ). [V] `L/drivers/usb/typec/tcpm/tcpci_maxim_core.c:520-523,628`
- tegu (same SoC, same chip, same bus) already runs it as dual-role with `compatible = "maxim,max77779-tcpc"`, IRQ gpa8-3 level-low. [V] `L/arch/arm64/boot/dts/exynos/google/zumapro-tegu.dts:545-557`
- caiman's node is disabled and uses the MAX77759 compatible pair `maxim,max77759-tcpci`, `maxim,max33359`, IRQ `<3 8>` (edge/level flag 8 = level low), sink-only connector. [V] `L/.../zumapro-caiman.dts:380-396`. Must become `maxim,max77779-tcpc` (tegu's) before it binds correctly. [I]
- tegu's TCPC is a device-link consumer of the MAX77779 charger (`chgin-otg`); unbinding the charger unbinds the TCPC and took the role switch with it. Caiman has the same PMIC family. [V] device/tegu/USB-HOST-PLAN.md:339-346
- Data-switch rule: TCPC opens USBSW_CTRL on unplug and Linux must write 0x09 back (cheetah fix, in `tcpci_maxim` commit `ad5027c04`). [V] device/cheetah/USB-C-PLAN.md:32; `git log` of tcpci_maxim_core.c
- Charging and VBUS out are separate gates (B3/B4 in cheetah, H1-H5 in tegu); DP does not need VBUS out but a dock/monitor with PD will negotiate roles. [I]

### 2. TCPM / PD / DP altmode / orientation
- In tree: `drivers/usb/typec/altmodes/displayport.c` (calls `drm_connector_oob_hotplug_event` for HPD, `typec_mux_set` for pin assignment), `tcpm.c` registers port altmodes from the connector's DT `altmodes` node (`typec_port_register_altmodes`). [V] `L/drivers/usb/typec/altmodes/displayport.c:190,214`; `L/drivers/usb/typec/tcpm/tcpm.c:8950`
- caiman's connector today is `power-role = "sink"`, `try-power-role = "sink"`, no `altmodes`, no `data-role` graph, no PD sink PDOs. [V] `zumapro-caiman.dts:388-394`. Needs `altmodes { displayport { svid = <0xff01>; vdo = <...>; }; }` and a `typec_mux`/`typec_switch` consumer. [I]
- Orientation today reaches only the USB PHY: `phy-exynos5-usbdrd.c` registers a `typec_switch` when DT has `orientation-switch` and uses it for the USBDP lane mux (`pma_lane_mux_sel`). That code is the gs101/gs201 combo PHY path, not wired to zuma. [V] `L/drivers/phy/samsung/phy-exynos5-usbdrd.c:819-860,1899-2009`
- In-tree TCPM has no per-pin DP mux for this SoC: it needs a `typec_mux` that (a) tells the PHY which lanes are DP (2-lane pin D / 4-lane pin C), (b) tells the DP TX to start, (c) flips SBU for AUX. Google's stock does this inside its own driver stack. [I]
- SBU/AUX mux: unknown whether a discrete part sits on the board (`gpio-sbu-mux`, `fsa4480`, `ptn36502` exist in `L/drivers/usb/typec/mux/`) or the MAX77779 vendor registers drive it. Not in `C/` (caiman common dtsi has no `usb`/`typec`/`dp` strings; grep empty). [V] `L/drivers/usb/typec/mux/`, grep of `~/tmp/caimito`. Open question 2.

### 3. USB3/DP combo PHY
- zuma's USB control block runs high-speed only: `usbdrd_phy` (0x11100000) with the eUSB2 PHY; "the USB3/DP combo PHY (0x11130000) is left alone"; dwc3 `maximum-speed = "high-speed"`, `phys = <&usbdrd_phy 0>`, `usb2-phy` only. [V] `L/.../zuma.dtsi:1036-1053,1131-1141`; zumapro inherits (`zumapro.dtsi:1044-1160`)
- `zuma_usb32drd_phy` drvdata reuses Exynos 2200 link registers + eUSB2; there is no USB3 or DP path for zuma. [V] `L/drivers/phy/samsung/phy-exynos5-usbdrd.c:2111-2123`
- The tree does contain a USBDP g2-v4 PMA init with `LANE_MUX_SEL_DP` register defines, but it is the gs101 pipe3 path (`exynos5_usbdrd_gs101_pipe3_init`), and nothing programs the DP-side PMA (lane mux to DP, link-rate PLL, TRSV swing/pre-emphasis). [V] `phy-exynos5-usbdrd.c:318-346,775-905,1744-1777`
- Whether the zuma/zumapro combo PHY is the same IP and register map as gs101's (so the gs101 code can be reused) is unverified. [I]
- Mainline has `phy-rockchip-usbdp` / Qualcomm QMP combo as DP-PHY structure models (`phy_configure_opts_dp`: lanes, link rate, swing). Samsung's `phy-exynos-dp-video.c` is the old eDP PHY (PMU bit only) and is useless here. [V] `L/drivers/phy/samsung/phy-exynos-dp-video.c:1-20`; [I] on the models
- Prereq: USB3 SS on the same PHY (needs the PMA init + orientation + eUSB2 repeater already in use). USB3 SS and DP 2-lane share the PHY, so USB3 SS bring-up is step 1 of this link. [I]

### 4. DP transmitter
- Stock uses Google's out-of-tree `dwc_dptx` (Synopsys DesignWare DP TX 1.4 IP as wrapped by Google) bound as a component of the display subsystem (kodiak: `dwc_dptx.ko` loads with `vs_drm.ko`, a different SoC). [V] device/kodiak/DISPLAY-PLAN.md:48. For zumapro the controller base/IRQ/driver name are [I]: Google's `exynos displayport` driver from the Pixel 6-9 GPL tree.
- Mainline has no DWC DP TX driver. The nearest mainline pieces: `drm_dp_helper` (AUX, link training helpers), `drm_bridge_connector`, `drm_dp_link_train_*`; Rockchip `analogix_dp` and Cadence `mhdp8546` are different IP. `exynos_dp.c` is the Analogix eDP glue for Exynos5 (compatible `samsung,exynos5-dp`) and is not this IP. [V] `L/drivers/gpu/drm/exynos/exynos_dp.c:243`; [I] on IP differences
- Work: register block (controller, AUX channel, HPD, link training CR/EQ, MST off), DP audio off initially, EDID read over AUX, link config from PHY (link 1: HBR2 x2 lanes or x4 with no USB3). All from Google's GPL source, if obtainable. [I]

### 5. DECON feeding DP
- `gs_decon` is DECON0 flip-only: "keeps the bootloader's DECON, DSIM and DSC configuration and only flips DPP0", panel on DSI command mode, 60/120 Hz via DSIM. It cannot time a new mode. [V] `L/drivers/gpu/drm/google/Kconfig:20-38`; device/caiman/NOTES.md:170-190 (opt-in, not yet run on the phone)
- Per-SoC data is fixed modes (`tegu_decon_modes`/`hk3_decon_modes` for zumapro/zuma) with `.start_hw_trigger`; only DECON0 (`19470000`, `19900000` DMA) is described. [V] `L/drivers/gpu/drm/google/gs-decon.c:255-320`; `L/.../zuma.dtsi:1392-1402`; `zumapro.dtsi:1789`
- DP is a separate encoder on a DECON that the bootloader did not start (ABL only lights the panel; stock caiman modes 1280x2856 and 960x2142, DSIM-only). Which DECON instance feeds DP (stock: DECON1 or 2 `[I]`) and its register base is NOT in `C/` (only `&drmdecon0` appears). [V] `~/tmp/caimito/zuma-caiman-display.dtsi:43-61`; device/caiman/NOTES.md:43
- So the DECON work is real modesetting (cold init): clocks (DISP CMU), power domain, PLL, DPP/window config, DECON timing generator, video-mode output to the DP TX, shadow update, vblank IRQs, SYSMMU for DPP. `gs_decon`'s model (DRM atomic, single plane, aperture takeover) is a seed for the KMS side only. [I]
- DSC is on for the panel; the DP path would use DSC off (or DP DSC if stock does it at 4K, [I]). [I]
- Per-DECON instance plumbing: new `decon1`/`decon2` nodes in `zumapro.dtsi`, a separate DRM CRTC+connector (DP-1), and the framebuffer compositor (Hyprland/aquamarine) needs two cards or one card with two CRTCs; one KMS device is simpler (DRM master handover is already an open issue on husky, ROADMAP.md:64). [I]

### 6. Maximum mode (stock)
- Stock external-display limits are NOT verified here. Tensor G4's public pitch is DP 1.4 / 4K60 over USB-C; Pixel 9 Pro's own spec was not fetched. [I]
- 2K/4K needs HBR2 x4 (no USB3: 4K60 8-bit = 12.54 Gbps vs 21.6 Gbps for HBR2 x4, 10.8 for x2: 4K30 fits x2) so "4K60 plus USB3" is likely impossible by lane count unless the phone does DP 2-lane + USB3 and stays at 4K30/2K60. [I] by DP bandwidth arithmetic
- Target for the first light: 1920x1080@60, then 2560x1440@60, then 3840x2160@30/60. [I]

## 3. Design

1. Keep the base DTB untouched; every step is an overlay (cheetah's `usbc-tcpm-test.dtso` / `usbc-role-test.dtso` pattern). [V] device/cheetah/USB-C-PLAN.md:106-115
2. Reuse the guarded runs (dead-man timer, hardware watchdog, slot B fallback) from cheetah/tegu for anything that touches the TCPC or the USB data switch; the TCPC reset drops USB2 and macOS never re-enumerates. [V] device/cheetah/USB-C-PLAN.md:40-60; device/caiman/NOTES.md:129-136
3. DP is out-of-tree-driver-sized; do it as a separate kernel branch `omamobile-caiman-dp` with its own worktree and `KERNEL_OUT` (CLAUDE.local.md rule), not on `omamobile-caiman`.
4. First display target on a separate DRM card. Do not change `gs_decon` stage 2 on the internal panel.

## 4. Gated order (stop at the first red gate)

| Gate | What | Pass | Cost |
| --- | --- | --- | --- |
| DP0 | Read-only: stock Android `dmesg`/`/sys/class/typec`, `/sys/class/drm`, DT (`/proc/device-tree`) for DP, DECON1, SBU mux, max mode; fetch Google GPL (`gs-google-modules`: display, usb) | DP controller base, DECON instance, mux part, resolution cap written down | hours, no risk |
| DP1 | TCPC alone: overlay `max77779-tcpc` + charger regulator dependency, guarded; no altmode | `/sys/class/typec/port0` appears; replug keeps SSH (USBSW_CTRL 0x09 rewritten) | small; risk: USB2 drop |
| DP2 | PD + partner discovery on a DP dock/monitor: `tcpm` log shows SVID 0xff01 discovery, `typec_displayport` binds, HPD uevent | `port0-partner` has `displayport` altmode | small |
| DP3 | USB3 SS on the combo PHY (PMA init, orientation switch, `maximum-speed` up) | SS device enumerates at 5 Gbps both orientations | large |
| DP4 | DP PHY lane config + DP TX link training only (no scanout): AUX EDID read, HPD, CR/EQ pass | `edid-decode` of the monitor from the kernel; link trained at HBR/HBR2 | very large |
| DP5 | DECON1/2 cold-init + DPP + a static test pattern on the monitor | pattern on the monitor | very large |
| DP6 | DRM card/CRTC/connector, Hyprland second output, hot-plug | 1080p60, then 1440p, then 4K | large |

## 5. Size estimate (rough, [I])

- DP1-DP2: days (all in-tree code). DP3: 1-2 weeks (PMA tables from Google GPL). DP4: weeks, with GPL source; open-ended without it. DP5-DP6: weeks. Overall a multi-month port; the single blocker is access to Google's `dwc_dptx` and display-DECON source.

## 6. Open questions

1. Does Google's caimito GPL kernel (`gs-google-modules` display/usb) exist locally or fetchable? DP controller address, DECON instance, `dp_cal`/PHY tables all hinge on it.
2. SBU/AUX mux and lane-orientation part: discrete mux on I2C/GPIO, or MAX77779 vendor registers? Not in `~/tmp/caimito`.
3. Is the zumapro combo PHY register map (0x11130000) the gs101 USBDP g2-v4, or a newer revision?
4. Does the Pixel 9 Pro stock DP cap at 4K60 or 4K30 when USB3 is active (check on stock, read-only, DP0)?
5. Does the MAX77779 TCPC node need `maxim,max77779-tcpc` plus the charger's `chgin-otg` supply on caiman as it does on tegu (USB-HOST-PLAN.md:339), or can DP go ahead with the TCPC alone?
6. Which of the 2 or 3 CRTCs the Hyprland session should own: one `drm` card with the DSI panel plus a DP head, or two cards.
