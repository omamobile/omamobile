<!-- SPDX-License-Identifier: MIT -->
# Display plan: Verisilicon DC9x00 -> DW CD-PHY G301 / DSI2H -> PKKDA AMOLED (kodiak / malibu)

Status (2026-12-07): **Stock D1 KMS verified in RAM-only rescue (`1344x2992@120`); mainline Tier 4 display stack staged and compile-verified offline (`status = "disabled"`).** On the Pixel 11 Pro XL (`kodiak`) running Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) in RAM-only rescue with all 108 UFS disk/partition nodes `ro=1`, `vs-drm` exposes `/dev/dri/card0` (`1344x2992x120@120` preferred, 4 CRTCs, 2 connectors, 5 encoders, 14 planes) and drives Sway (`WLR_RENDERER=pixman`) + `omamobile-shell` at 120 Hz via GEM flink (`DRM_IOCTL_GEM_FLINK`/`OPEN`) and CPU `dumb_buffer` scanout. Because Kodiak has no Linux Vulkan/GLES GPU driver yet, its initial Omamobile session runs Sway with Pixman software rendering until a hardware GPU or software-GL Hyprland path is ready (`#1292` adds the first `swaymsg` fallback in `omamobile-home`). Offline on `davidsilvasmith/linux-omamobile` (`malibu-tier4-display`, based on `malibu-tier3-ufs`), the shared Tensor G6 display engine (`malibu-dc9x00.c`), CPM display domains/clocks, `phy-google-malibu-cdphy.c`, `verisilicon-dsi2h.c`, and shared `panel-gs-pkcgda.c` (`google,gs-pkkda`) compiled with `ARCH=arm64 LLVM=1 W=1` (`0` errors, `0` warnings) and passed schema checks (`dt_binding_check`, `CHECK_DTBS=y W=1`) on `malibu-tier5-peripherals`. All new mainline display DT nodes stay `status = "disabled"` until gated hardware bring-up.

Goal, in order of value:

1. **Reproducible stock D1 KMS & MMIO tracing** via `malibu-stock-kms-probe` (`--dump`, `--atomic`, `SETCRTC`), without Android `init` or SELinux composer dependencies.
2. **Mainline DC9x00 staged validation** (`malibu_dc9x00.stage=0` BE CSR sample -> `stage=1` BE0 `frame-start` IRQ -> `stage=2` flip-only atomic KMS at `1344x2992`) where bootloader scanout remains active.
3. **Cold mainline DSI2H + CD-PHY G301 + `google,gs-pkkda` panel bring-up** (`30/60/120` Hz, sysfs backlight, DPMS off/on), required on D1 rescue/fastboot handoffs where ABL leaves D-PHY powered down (`DSI power handoff from bootloader: dt=0 reg=0`).
4. **Render-node / 2D composition clarity** (`drm_g2d` `/dev/dri/card1` vs PowerVR DXT `70.3.2448.1042` / CPU SwiftShader/llvmpipe fallback).

Path abbreviations:

- `D1/` = Stock `CP4A.261105.040.D1` (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`) RAM-rescue hardware measurements and stock D1 kernel modules (`vs_drm.ko`, `mipi-dsi2h.ko`, `mipi-cdphy.ko`, `panel-gs-pkcgda.ko`, stock D1 DTB)
- `B1/` = Stock `CD1A.260905.001.B1` baseline (`vendor_kernel_boot` DTB facts in `device/kodiak/NOTES.md`)
- `L/` = `davidsilvasmith/linux-omamobile` (`malibu-tier4-display`, `malibu-tier5-peripherals`, `malibu-tier11-touch-desktop`)
- `O/` = `omamobile` (`tools/malibu/`, `device/kodiak/`)

---

## 1. Facts with evidence

### 1.1 Shared Malibu (`sswrp-dpu` @ `0x0f400000`) hardware blocks

| What | Value | Evidence |
| --- | --- | --- |
| Display controller | `dc9x00@f600000`, `reg = <0x0f600000 0x160000>` (`0x11f000` in D1); `dpu-gpcsr` at `0x0f790000` | `D1/stock DTB`, `L/malibu-display.dtsi` [V] |
| Interrupt routing | `dpu_sgia@f46e080` (`GIC_SPI 0xe5`) -> `dpu_be_sgia@f46e020` (`hwirq 4` = `outpath0_frm_start`) | `D1/stock DTB`, `L/malibu-display.dtsi` [V] |
| CPM power domains | `sswrp_dpu_pd` (`dpu.v`) -> `dpu_be_pd` (`DpuBe.v`) -> `dpu_fe0_pd` (`DpuFe0.v`) -> `dpu_dsi0_pd` (`DpuDsi0.v`) | `D1/pm_genpd_summary`, `L/clk-google-malibu-cpm.c` [V] |
| Display clocks (`LPCM 0x23`) | `BE` / `FE0` / `FE1` at `356 MHz`; `dpu_dsi0_pix_clk` at `150 MHz`; `oscillator_cdphy` at `38.4 MHz` (`0x249f000`) | `D1/clk_summary`, `L/malibu-display.dtsi` [V] |
| CD-PHY 0 (`synopsys,dw-mipi-cdphy-v2`, G301) | `cdphy-tx` `0x0f7c0000` (`0x18000`) + `u0-apb-regbank` `0x0f7d8800` (`0x800`); `is_cphy = <0>` (D-PHY); APB state `0x7124` bit 8; ready `0x70bc` | `D1/mipi-cdphy.ko`, `L/phy-google-malibu-cdphy.c` [V] |
| DSI2 Host 0 (`verisilicon,dc9x00-mipi-dsi2h`) | `0x0f7d8000` (`0x800`), 4 lanes (`max_data_lanes = <4>`), `datarate = <0x558>` (`1368` Mbps/lane; `0x4b0` = `1200` on secondary), `ipi_clk = 75000` kHz, `phy_clk = 1200000`, `sys_clk = 300000`, `lptx_clk = 20000`; CRI regs `0x2c0..0x2d0` | `D1/stock DTB`, `D1/mipi-dsi2h.ko`, `L/verisilicon-dsi2h.c` [V] |
| Secondary DSI1 / CD-PHY 1 | `0x0f7e0000` (`0x18000`) / `0x0f7f8800` (`0x800`) + DSI2H `0x0f7f8000` (`0x800`), disabled on default panel | `D1/stock DTB`, `L/malibu-display.dtsi` [V] |
| DC9x00 FE0 / BE0 registers | `0x80004` (`BE_INTR_EN0`: `BIT(25)\|BIT(26)`), `0x80008` (`BE_INTR_STS0` W1C: `BIT(0)` frm_start, `BIT(1)` frm_done, `BIT(25)` vblank, clear `0xffff1fff`), `0x8001c` (`BE_CONFIG_COMMIT` `BIT(0)`), `0xb6004` (`DISP0_SW_SOF_TRIGGER`), `0x1802c/0x18030` (`Y_ADDR_LO/HI`), `0x18044` (`Y_STRIDE`), `0x1805c` (`FB_SIZE`), `0x18088` (`LAYER_CTRL` preserve `0xc080c7feU`, `BIT(0)` en, `29:24` `0x0=ARGB8888`/`0x1=XRGB8888`), `0x28000` (`LAYER_SHADOW_CTRL` bit 0), `0x0f6d4004` (`BE_MUX`) | `D1/vs_drm.ko`, `L/malibu-dc9x00.c` [V] |

### 1.2 Kodiak panel (`google,gs-pkkda`) & live D1 KMS observations

| What | Value | Evidence |
| --- | --- | --- |
| Panel compatible & driver | `google,gs-pkkda` (`panel-gs-pkcgda.ko` shared with `grizzly` `google,gs-cgyda`); regulators `vci`/`vddi`/`vddd`; GPIOs `reset-gpios`, `err_fg-gpios`, `tout-gpios`, `pmic_irq-gpio` | `D1/panel-gs-pkcgda.ko`, `L/panel-gs-pkcgda.c` [V] |
| DRM card0 (`vs-drm 1.0.0`) | `4` CRTCs, `2` connectors (`499` DSI-1 connected, `502` type 10 disconnected), `5` encoders (`469` active), `14` planes (`253` primary active on CRTC `32`, FB `508`), `dumb_buffer=1` | `D1/malibu-stock-kms-probe --dump`, `D1/sysfs` (`/sys/class/drm/card*/device/uevent`) [V] |
| Modes exposed on `DSI-1` | Preferred `1344x2992x120@120` (also `1344x2992x120@240`, `@480`; `1080x2404x120@120`, `@240`, `@480`) | `D1/malibu-stock-kms-probe --dump` [V] |
| Active CRTC0 telemetry | `1344x2992`, `core_clock_hz = 277466112`, `rd_avg_bw_mbps = 1931`, `rd_peak_bw_mbps = 2591`, `rd_rt_bw_mbps = 4263` | `D1/malibu-stock-kms-probe --dump` [V] |
| Panel properties & backlight | `brightness_level = 2960` (`/sys/class/backlight/panel0-backlight`, tested `2960..5960`), `operation_rate = 120`, `panel_idle_support = 1`, `refresh_ctl_early_exit_enabled = 1`, `min_luminance = 5`, `max_luminance = 10000000`, `hdr_formats = 12` | `D1/malibu-stock-kms-probe --dump`, `BRINGUP-NOTES.md` [V] |
| Bootloader D-PHY handoff | `mipi-dsi2h` logs `DSI power handoff from bootloader: dt=0 reg=0` on D1 rescue/fastboot boot (ABL leaves D-PHY powered down) | `D1/dmesg` (`mipi-dsi2h`) [V] |
| PRIME & `drm_g2d` / PowerVR | `vs_drm` reports `prime=3` in caps, but cross-fd `drmPrimeFDToHandle` returns `-ENOSYS` (`get_sg_table` absent); `/sys/class/drm/card1` (`drm_g2d`, `226:1`) lacks `/dev/dri/card1` in static rescue `/dev`; PowerVR BVNC `70.3.2448.1042` (`dxt-volcanic-mismatch`) has no `/dev/dri/renderD128` (`trusty:virtio`/`gpu_secure` `-ENOENT`, unsupported by upstream `powervr` DRM) | `D1/sysfs` (`/sys/class/drm/card1*`, `/dev/dri/`), `D1/dmesg`, `BRINGUP-NOTES.md` [V] |
| Component dependency on D1 | Stock `sswrp_dpu@f400000:display-subsystem` requires `dwc_dptx.ko` alongside `vs_drm.ko`, `mipi-dsi2h.ko`, `mipi-cdphy.ko`, `panel-gs-pkcgda.ko` | `BRINGUP-NOTES.md` [V] |
| Mainline cold modeset on Kodiak | Mainline `malibu-dc9x00.c` `stage=2` assumes ABL active scanout unless paired with cold `cdphy` + `dsi2h` + `panel-gs-pkcgda` enablement | `L/malibu-tier4-display` (local staging branch) [I — verify on mainline boot] |

---

## 2. Design and options

1. **Mainline DRM (`malibu-dc9x00.c`) + cold CD-PHY/DSI2H/panel over Android RAM Composer:**
   - **Option A (Stock D1 `vs_drm` + `malibu-stock-kms-probe.c`):** Lowest-friction diagnostic tool (minimal pure DRM UAPI binary in `tools/malibu/malibu-stock-kms-probe.c`, merged in `#1274`) for capturing cold DSI2H/CD-PHY/DC9x00 MMIO sequences on D1 without Android `init`, SELinux, `servicemanager`, or `pvrsrvkm`. Stays in `O/tools/malibu/` only; never goes to `linux-omamobile`.
   - **Option B (Restricted RAM Android Composer):** Blocked by multi-service Android init/SELinux/APEX plumbing and not needed to trace cold DSI2 modeset.
   - **Option C (Chosen upstream track):** Shared Tensor G6 `malibu-dc9x00.c` (`stage=0` BE CSR sample -> `stage=1` BE0 `frame-start` IRQ -> `stage=2` flip-only atomic KMS over bootloader framebuffer) layered cleanly over `phy-google-malibu-cdphy.c` (`G301`), `verisilicon-dsi2h.c` (`CRI 0x2c0..0x2d0`), and `panel-gs-pkcgda.c` (`google,gs-cgyda` `1280x2856` and `google,gs-pkkda` `1344x2992` parameterized via `of_device_get_match_data()`).
2. **Board-specific vs shared split:** `malibu-display.dtsi` holds shared `dpu_sgia`, `dpu_be_sgia`, `dc9x00@f600000`, `dsi0_phy`/`dsi2h0`, and `dsi1_phy`/`dsi2h1` (`status = "disabled"`). `malibu-kodiak.dts` supplies only the `google,gs-pkkda` panel node, `1344x2992` timing/props, power rails, and panel GPIOs.
3. **Userspace compositor and rendering fallback (Sway until GPU is up):** Until a 3D GPU path exists for PowerVR `70.3.2448.1042` DXT, Kodiak's initial Omamobile session runs **Sway** (`WLR_RENDERER=pixman` + dumb buffers / DMA-BUF PRIME on mainline `malibu-dc9x00.c`; `vs_drm` on D1 requires GEM flink rather than cross-fd PRIME). `omamobile-shell` under Sway (`HYPRLAND_INSTANCE_SIGNATURE` unset, `SWAYSOCK` set) needs the following compositor IPC fallbacks beyond `#1292` (`omamobile-home`, `Launcher.qml:goHome()`, `Switcher.qml:goHome()`):
   - **Launcher (`packages/omamobile-shell/bin/omamobile-launch`):** `hyprctl` `monitors -j` / `workspaces -j` / `clients -j` / `dispatch` / `eval` (`L44-L181` [V]) -> `swaymsg -t get_outputs` / `get_workspaces` / `get_tree` / `workspace number` / `exec`.
   - **Switcher & fullscreen detection (`Switcher.qml`, `Launcher.qml`, `Back.qml`):** `Switcher.qml` already enumerates and activates/closes windows via Wayland `ToplevelManager.toplevels` (`L47-L105` [V], supported by Sway's `wlr-foreign-toplevel-management`), with only its fallback force-close (`clearAllCheck()` at `Switcher.qml:123` [V]) calling `hyprctl dispatch hl.dsp.window.close`; `Launcher.qml:544-570` and `Back.qml:83-109` [V] read `Hyprland.focusedWorkspace` / `Hyprland.refreshToplevels()` for `fullscreenOnScreen` and need a Sway / `ToplevelManager` equivalent.
   - **Back gesture (`packages/omamobile-shell/plugins/omamobile.back/BackModel.js`):** calls `hyprctl activewindow -j` and `hyprctl dispatch` (`L37-L40` [V]) -> `swaymsg -t get_tree` and Wayland/Sway close or key dispatch under Sway.
   - **Power key & sleep (`bin/omamobile-keys`, `bin/omamobile-sleepd`):** `omamobile-keys` (`L70`, `L142`, `L321` [V]) and `omamobile-sleepd` (`L82` [V]) read `hyprctl activewindow -j` / `hyprctl monitors -j` (`dpmsStatus`) and dispatch `hl.dsp.dpms` -> `swaymsg -t get_outputs` (`dpms`) and `swaymsg "output * power off"` under Sway.
   - **Screenrecord & browser setup (`bin/omamobile-screenrecord:43`, `bin/omamobile-browser-setup:41` [V]):** read display geometry/scale via `hyprctl monitors -j` -> `swaymsg -t get_outputs` under Sway.
   - **Already guarded:** `bin/omamobile-osk:113` and `bin/omamobile-keyboard-theme:289` [V] already gate `hyprctl` on `HYPRLAND_INSTANCE_SIGNATURE` (`#1291` moves OSK lifecycle onto `mobi.phosh.OSK.service`).

---

## 3. What was built (staged offline; not yet hardware-verified on mainline)

### 3.1 `davidsilvasmith/linux-omamobile` (`malibu-tier4-display` and `malibu-tier5-peripherals`)

| Patch series | Subject | Scope |
| --- | --- | --- |
| Tier 4 bindings | `dt-bindings: describe Grizzly DSI0 power domains and PHY` | CPM display domain IDs + CD-PHY binding |
| Tier 4 bindings | `dt-bindings: display: describe Malibu DC9x00 frame-start` | `google,malibu-dc9x00.yaml` |
| Tier 4 bindings | `dt-bindings: clock: google,malibu-cpm-io: add Malibu display clock IDs` | `MALIBU_CPM_CLK_{DSI0_PIXEL,DSI_PHY,DISPLAY_BE,DISPLAY_FE0}` |
| Tier 4 CPM | `clk: google: add Malibu CPM display domains, clocks, and BE mux gate` | `dpu.v`/`DpuBe.v`/`DpuDsi0.v`, `0x23` clocks, `malibu_cpm_check_be_csr` |
| Tier 4 irqchip | `irqchip: google: report SGIA masked state for BE CSR guard` | `malibu_sgia_get_state` |
| Tier 4 DPU | Initial CD-PHY scaffold + `malibu-dc9x00` IRQ/BE-mux/PM guard | Shared DPU scaffold |
| Tier 4 KMS | `drm/google: malibu-dc9x00: add optional flip-only atomic KMS stage over bootloader display` | `stage=0/1/2` (`1280x2856` & `1344x2992`) |
| Tier 4 DTS | `arm64: dts: google: ...` | Disabled display IRQ routing and Kodiak `dsi0_phy` |
| Tier 4/5 bindings | `dt-bindings: display: ...` | `verisilicon,dc9x00-mipi-dsi2h.yaml` (`reg` cell fix), `google,gs-pkcgda.yaml`, `malibu-dsi-cdphy.yaml` |
| Tier 4 PHY | `phy: google: implement Synopsys DW MIPI CD-PHY G301 driver` | `dw_dphy_{init,set_mode,configure,power_on,power_off}_g301` |
| Tier 4 DSI2H | `drm/bridge: add Verisilicon DC9x00 MIPI DSI2 Host driver` | `verisilicon-dsi2h.c` (`CRI 0x2c0..0x2d0`) + bridge hook |
| Tier 4 panel | `drm/panel: add shared Pixel 11 CGYDA/PKKDA AMOLED panel driver` | `panel-gs-pkcgda.c` (`google,gs-pkkda`, `30/60/120` Hz, DSC) |
| Tier 4 DTS | `arm64: dts: google: add disabled Malibu CD-PHY, DSI2H, and panel nodes` | Shared `malibu-display.dtsi` + disabled `malibu-kodiak.dts` panel |

### 3.2 `omamobile` (`tools/malibu`)

- `origin/main` (`6b451e30`, `#1274`): `tools/malibu/malibu-stock-kms-probe.c` (`--dump`, `--atomic`, legacy `SETCRTC`, `--no-hold`), compiled offline `-Werror`, tested via `tests/malibu-stock-kms-probe`, and verified with `tools/pr-check`.

---

## 4. Risks

- **SError / SoC abort on unpowered display blocks:** Reading `dc9x00` (`0x0f600000`), `cdphy` (`0x0f7c0000`), or `dsi2host` (`0x0f7d8000`) registers before CPM `dpu.v` / `DpuBe.v` / `DpuFe0.v` / `DpuDsi0.v` domains and `LPCM 0x23` clocks are active will abort the SoC. Always go through `pm_runtime` / CPM domains, never raw `/dev/mem`.
- **BE0 IRQ storm:** Enabling `BE_INTR_EN0` (`0x80004`) without matching W1C acknowledgment on `BE_INTR_STS0` (`0x80008`) can flood `GIC_SPI 0xe5` (`dpu_sgia`). Keep `stage=0` as the default until `stage=1` confirms bounded TE/vblank frequency (`<= 125 Hz`).
- **Panel rail / DCS sequencing:** Driving `google,gs-pkkda` without verified `vci`/`vddi`/`vddd` delays or valid DSC PPS packets risks panel blanking or reset until reboot; keep `status = "disabled"` in DTS and test with a single gated bring-up overlay per boot.
- **UFS safety during RAM boots:** Every display probe boot must keep all UFS disk and partition nodes `ro=1` (Slot A and calibration partitions untouched).

---

## 5. Gated runbook

Ask the human before any flash, reboot, or screen-affecting run (`AGENTS.md` §1). Every step assumes RAM-only Slot-B boot (`ro=1` verified before and after) and a live `dmesg`/`kmsg` stream over USB SSH. Hardware gates below are deferred until an attended Slot-B boot window with human sign-off and verified read-only Slot-A / calibration protections.

### Gate D0 — Read-only Stock D1 DRM & clock/domain baseline (completed)

- **Commands:** Run `malibu-stock-kms-probe --dump --card /dev/dri/card0` (read-only DRM ioctls; allocates and writes nothing); read `/sys/class/drm/card*/device/uevent`, `/sys/class/drm/card*/dev`, `/sys/kernel/debug/clk/clk_summary` (if debugfs mounted), and `/sys/block/sd*/ro` (`cat /sys/block/sd*/ro`; writes nothing).
- **Expect/Pass:** `card0` (`vs-drm`) lists `1344x2992x120@120` preferred, 4 CRTCs, 14 planes; `ro=1` across all UFS nodes.
- **Stop if:** Any UFS node is not `ro=1`, or `/dev/dri/card0` is missing/hung.
- **Rollback:** None (read-only).
- **Risk:** None.

### Gate D1 — Stock D1 atomic modeset + MMIO trace capture (optional cold-init reference)

- **Commands:** Enable dynamic debug on `mipi_cdphy`, `mipi_dsi2h`, and `vs_drm`, then run `malibu-stock-kms-probe --atomic --hold 3` on D1 RAM rescue.
- **Expect/Pass:** `ATOMIC OK` at `1344x2992@120`, clean `RMFB`/`DESTROY_DUMB` teardown, and captured `G301` CD-PHY + `dsi2host` cold init register sequence in `dmesg`.
- **Stop if:** CRTC commit returns `-EINVAL`/`-EBUSY` or hangs > 5 s, or USB NCM drops.
- **Rollback:** Power-cycle / reboot to Slot B rescue; `--hold 3` auto-releases dumb FB after 3 s.
- **Risk:** Low (exercises existing stock D1 drivers in RAM only).

### Gate D2 — Mainline `malibu_dc9x00.stage=0` (read-only BE CSR + CPM check)

- **Commands:** RAM-boot `malibu-tier4-display` kernel + `malibu-kodiak.dtb` with default `malibu_dc9x00.stage=0`; check `dmesg | grep -E 'malibu-dc9x00|cpm|sgia'` and `cat /sys/block/sd*/ro`.
- **Expect/Pass:** `dpu.v`/`DpuBe.v`/`DpuDsi0.v` power domains and `0x23` clocks attach without SError; `sample_be_csr` reads `0x0f6d4004` cleanly; all UFS nodes `ro=1`.
- **Stop if:** Kernel panic, SError, watchdog reset, or any UFS node `ro!=1`.
- **Rollback:** Reboot / `fastboot --set-active=a` (or re-flash known-good Slot B boot images).
- **Risk:** Medium (first mainline DPU power-domain vote on `kodiak`).

### Gate D3 — Mainline `malibu_dc9x00.stage=1` (BE0 `frame-start` IRQ check)

- **Commands:** Boot with `malibu_dc9x00.stage=1` (over active bootloader scanout); sample `/proc/interrupts` over 2 s.
- **Expect/Pass:** `outpath0_frm_start` (`hwirq 4` on `dpu_be_sgia`) increments at ~60–120 Hz (`<= 125 Hz` ceiling), zero IRQ storm, zero hard lockup.
- **Stop if:** IRQ count exceeds 150/s, unhandled IRQ disables line, or SSH stalls.
- **Rollback:** Boot with `malibu_dc9x00.stage=0` (default).
- **Risk:** Medium.

### Gate D4 — Mainline `malibu_dc9x00.stage=2` (flip-only atomic KMS)

- **Commands:** Boot with `malibu_dc9x00.stage=2`; run `malibu-stock-kms-probe --dump --card /dev/dri/card0` then `--atomic --hold 3` (if ABL left active scanout).
- **Expect/Pass:** `/dev/dri/card0` registers `1344x2992`, `DRM_IOCTL_MODE_PAGE_FLIP` / `ATOMIC` scans out visibly via FE0 layer 0 (`0x1802c..0x18088`, `0x8001c`, `0xb6004`). Note: expected to require Gate D5 if ABL leaves D-PHY powered down (`dt=0 reg=0`).
- **Stop if:** Bus hang / SError on FE0 write or `card0` fails to register.
- **Rollback:** `malibu_dc9x00.stage=0`.
- **Risk:** Medium.

### Gate D5 — Cold CD-PHY G301 + DSI2H CRI + `google,gs-pkkda` overlay bring-up

- **Commands:** Apply bring-up overlay enabling `&dsi0_phy`, `&dsi2h0`, and `&panel` (`google,gs-pkkda`) with `malibu-dc9x00` bridge hook; blacklist display modules on first boot and `modprobe` manually while streaming `/dev/kmsg`.
- **Expect/Pass:** `phy-google-malibu-cdphy` reaches `0x70bc` ready, `verisilicon-dsi2h` CRI transfers (`0x2c0..0x2d0`) succeed, `panel-gs-pkcgda` probes `1344x2992@120` + backlight sysfs, DPMS off/on restores picture cleanly.
- **Stop if:** CD-PHY PLL fails to lock, CRI transfer times out, or panel stays dark after DPMS toggle.
- **Rollback:** Boot DTB without overlay (nodes stay `status = "disabled"`).
- **Risk:** Medium (first cold panel power/DCS sequence on mainline).

---

## 6. Results and open questions

### 6.1 Results

- **2026-12-05 (`6.12.81-android16-6-gf5369e7496cb-ab16467452-4k`, Stock D1 RAM-rescue on Kodiak Slot B, `ro=1`):**
  - Read-only DRM & sysfs checks (`ls -l /dev/dri/ /sys/class/drm/`, `cat /sys/class/drm/card*/device/uevent /sys/class/drm/card*/dev` — writes nothing): `/dev/dri/card0` (`vs-drm 1.0.0`, `1344x2992x120@120` preferred, 4 CRTCs, 2 connectors, 5 encoders, 14 planes, `dumb_buffer=1`), `/sys/class/drm/card1` (`drm_g2d`, `226:1`, no `/dev/dri/card1` node in static rescue `/dev`).
  - `malibu-stock-kms-probe --dump --card /dev/dri/card0` (read-only DRM ioctl query; writes nothing): `active_crtc=32`, `fb=508`, `1344x2992`, `core_clock_hz=277466112`, `rd_avg_bw_mbps=1931`, `rd_peak_bw_mbps=2591`, `rd_rt_bw_mbps=4263`, `brightness_level=2960`, `operation_rate=120`.
  - Read-only PowerVR / Trusty / render-node inspection (`ls -l /dev/dri/renderD* /sys/module/pvrsrvkm/`, `dmesg | grep -E 'pvr|pvrsrvkm|trusty|gpu_secure'`, `ls /usr/share/vulkan/icd.d/` — writes nothing): BVNC `70.3.2448.1042` (`dxt-volcanic-mismatch`), `trusty:virtio`/`gpu_secure` `-ENOENT`, no `/dev/dri/renderD128`; Waydroid/Mesa uses CPU SwiftShader/llvmpipe fallback.
- **2026-12-05 (Offline compile & schema check, `malibu-tier4-display` and `malibu-tier5-peripherals`):**
  - `ARCH=arm64 LLVM=1 W=1`: `0` errors, `0` warnings across all display `.o` targets, modular `.ko` targets, and `google/malibu-kodiak.dtb`.
  - `checkpatch.pl --strict --no-tree`: `0` code warnings/checks (excluding human DCO placeholder).
  - `dt_binding_check` and `CHECK_DTBS=y W=1 google/malibu-kodiak.dtb` (`dt-validate 2026.9` on `malibu-tier5-peripherals`): `0` errors, `0` warnings.
  - `tools/malibu/malibu-stock-kms-probe.c` (`#1274`): compiled `-Werror`, `tests/malibu-stock-kms-probe` and `tools/pr-check` passed.

### 6.2 Open questions

1. Does ABL on `kodiak` keep any bootloader framebuffer/D-PHY clocks alive when booting the mainline `malibu-kodiak.dtb` directly (allowing `stage=2` flip-only KMS before Gate D5), or is `dt=0 reg=0` cold DSI init strictly required from boot?
2. Which exact `vci` / `vddi` / `vddd` regulator supplies and DCS init / DSC PPS tables are needed for `google,gs-pkkda` `30/60/120` Hz + TE (`240/480` Hz) under mainline `panel-gs-pkcgda.c`?
3. Can `drm_g2d` (`card1`) or a future PowerVR DXT/Mesa Vulkan path supply hardware-accelerated 2D/3D buffers, or does Kodiak stay on CPU llvmpipe/SwiftShader for initial desktop releases?
