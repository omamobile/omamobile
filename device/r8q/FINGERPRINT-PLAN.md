<!-- SPDX-License-Identifier: MIT -->

# Galaxy S20 FE (`r8q`, SM8250) Fingerprint Implementation Plan & Runbook

**Status (`2026-12-01`):** Active bring-up — **Kernel Stages FP1–FP3 implemented offline** (`wt-r8q-fp` / branch `r8q-fingerprint`, output `out-r8q-fp`).
**Hardware:** Goodix `GW9558` (`goodix,gw9558x`) optical under-display SPI sensor (`gpio67` LDO power, `gpio131` reset; XPU-owned `qupv3_se7_spi` / `spi@99c000`)
**TEE:** Qualcomm QSEE (`qseecom@82400000`, `0x3a00000` inside `removed_mem`, version `0x1402000`), Trusted Apps `cmnlib64` + `securefp` (`goodixopt`)
**Architecture:** Mainline Linux 7.3 kernel drivers (`goodix-gw9558`, `panel-samsung-s6e3fc3` HBM/FOD, `qcom_qseecom_user` `/dev/qseecom` on `qcom_scm` + `qcom_tzmem` SHM bridge + CMA `dma_heap`) + minimal Android chroot (`qseecomd` + `libbauthserver.so` `ss_fingerprint_*`) bridged to `omamobile_udfps` / `fprintd` / Omarchy lockscreen.

---

## 1. Hardware & Stock Architecture Inventory

Evidence from `reference-r8q/live.dts`, `reference-r8q/dmesg.txt`, `reference-r8q/lineage-kernel.config`, and the extracted stock vendor rootfs/firmware:

| Component | Stock `r8q` Evidence | Notes |
| --- | --- | --- |
| **Platform sensor node** | `gw9558@0` (`compatible = "goodix,gw9558x"`) | `goodix,chip_id = "GW9558"`, `goodix,modelinfo = "G781"`, `spi-max-frequency = 25 MHz` (`0x17d7840`), `goodix,gpio_pwr` = `gpio67` (`fps_ldo`), `goodix,gpio_reset` = `gpio131` (`fps_rst`); no AP `interrupts` property wired on this node |
| **Optical geometry & white mask** | `goodix,position`, `goodix,rb = "525,215,-1,FFFFFF"` | Under-display optical circle location/size and full-white illumination value (`#FFFFFF`) |
| **SPI controller & factory node** | `qupv3_se7_spi: spi@99c000` -> `gw9558-spi@0` (`goodix,gw9558x_factory`) | Uses `GPIO 20–23` (`qup7`). In upstream `arch/arm64/boot/dts/qcom/sm8250-samsung-common.dtsi`, `&tlmm` marks `gpio-reserved-ranges = <20 4>, /* SPI (fingerprint scanner) */` because Qualcomm XPU/TZ owns those pins during normal operation |
| **Stock kernel config & dmesg** | `CONFIG_SENSORS_FINGERPRINT=y`, `CONFIG_QSEECOM=y`, `CONFIG_QTEE_SHM_BRIDGE=y` | `dmesg.txt`: `fps_gw9558_work_func_debug: ldo: 0, sleep: 0, tz: 1 type: goodixopt` |
| **QSEE reserved DRAM** | `qseecom@82400000` (`qseecom_region` 28 MiB, `qseecom_ta_region` 48 MiB) | Dedicated XPU/TZ memory regions reserved in DT (`no-map` in mainline `sm8250-samsung-r8q`) |
| **TrustZone Applications (TA)** | `securefp.mdt` + `securefp.b00..b07` (~18 MiB across split segments; `securefp.b04` = 12.8 MiB) | Signed, encrypted QSEE TA loaded by `libbauthtzcommon.so` (`QSEECom_start_app(..., "securefp")`), alongside `skeymast` / `skm` (`QKM`/`SKM`) and auth-token handles |
| **Stock userspace HAL chain** | `android.hardware.biometrics.fingerprint-service.samsung` -> `libsfp_sensor.so` / `libbauthserver.so` -> `libbauthtzcommon.so` -> `libQSEEComAPI.so` (`/dev/qseecom`) + `qseecomd` | Uses Samsung AIDL implementation (`hardware/samsung/aidl/fingerprint/Fingerprint.cpp`), `libgf_in_system_lib.so`, `libdrmfs.so`, `ssgtzd`, `android.hardware.gatekeeper@1.0-service-mdfpp`, `android.hardware.keymaster@4.0-service.samsung`, and `vendor.qti.hardware.qseecom@1.0` / `qteeconnector@1.0` |
| **Display & Touch FOD hooks** | Panel `samsung,gamma_mode2_hbm_tx_cmds_revA` (`53 20`, `51 03 ff`), `samsung,fod-dim-lut`; `init.fingerprint.rc` writes `"fod_enable,1,1,0"` to `/sys/class/sec/tsp/cmd`; `stm,support_fod` | Optical capture requires HBM illumination over the sensor circle plus touchscreen FOD press-zone coordination (`/dev/uinput` / `ro.vendor.fingerprint.request_touch_event`) |

---

## 2. Why a Native Mainline / `libfprint` Driver Is Not Possible

1. **XPU-locked SPI bus (`GPIO 20–23`):** Qualcomm TrustZone reserves `qupv3_se7` SPI (`gpio20..23`) via XPU access control (`sm8250-samsung-common.dtsi` `gpio-reserved-ranges = <20 4>`). Unprivileged AP Linux cannot claim or bit-bang `spi@99c000` in normal operation without tripping an XPU/TZ fault; `goodix,gw9558x` (`gw9558@0`) on stock only manages power (`gpio67`) and reset (`gpio131`) while QSEE runs the SPI transfers.
2. **Closed TA firmware and template crypto (`securefp`):** Image capture, lens/pixel calibration, anti-spoof processing, template enrollment/matching, and hardware key wrapping all execute inside the signed, encrypted `securefp` QSEE TrustZone image. Neither Goodix nor Samsung publishes the `GW9558` SPI protocol or firmware keys.

---

## 3. Why a `cheetah`-Style Minimal Android Chroot Is Blocked Today

[`device/cheetah/FINGERPRINT-RESEARCH.md`](../cheetah/FINGERPRINT-RESEARCH.md) works on Pixel 7 Pro because Google ships open-source **Trusty** kernel support, a clean standalone Goodix HAL (`libQSEECom`-free), mainline/vendor-derived panel **LHBM** sysfs commands (`53 30`/`53 20` already in `s6e3fc3` for P10), and `/dev/sg*` RPMB access. On `r8q`, four structural gaps stand in the way:

1. **QSEECOM vs. Trusty / Upstream `qcomtee` Mismatch:**
   - Mainline 7.3 on `r8q` enables `CONFIG_QCOM_QSEECOM=y` (kernel-internal client bus; `qcom_scm` logs `qseecom: found qseecom with version 0x1402000` -> `qseecom: untested machine, skipping` on SM8250 with **no `/dev/qseecom` userspace chardev**) and `CONFIG_QCOMTEE=m` (`/dev/tee0` reports `qcomtee: QTEE version 0.0.0`, upstream MINK/GP-TEE ABI).
   - Samsung's `libQSEEComAPI.so`, `qseecomd`, and `libbauthtzcommon.so` explicitly open **`/dev/qseecom`** and require Qualcomm's out-of-tree `QSEECOM_IOCTL_*` chardev ABI (`QSEECom_start_app_V2`, `QSEECom_send_cmd`, ION/DMA-BUF shared buffers, `qseecomd` RPMB/FS listeners). Carrying Qualcomm's downstream `qseecom.c` forward onto Linux 7.3 is a large non-upstreamable kernel patchset.
2. **RPMB & Storage-Guard Interaction (`AGENTS.md` §1):**
   - `out-r8q/.config` currently leaves `# CONFIG_RPMB is not set`, and the storage guard locks all 77 UFS partitions read-only (`ro=1`). While RPMB is technically separate from GPT partitions, `qseecomd` (`libdrmfs.so`) also services vendor secure-filesystem requests targeting `/efs/biometrics` and `/data/vendor/biometrics` and links alongside Samsung Gatekeeper/Keymaster (`skeymast`, `mdfpp`). Running `qseecomd` safely would require carefully wrapping or stubbing filesystem listeners to `userdata` only so NV/EFS partitions can never be touched.
3. **Missing Panel HBM / FOD & Touchscreen FOD Infrastructure:**
   - `drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` on `r8q` only drives normal `MIPI_DCS_SET_DISPLAY_BRIGHTNESS` (`max_brightness = 1023`) and has no HBM (`53 20`, `samsung,fod-dim-lut`) toggle for optical sensor illumination.
   - `drivers/input/touchscreen/stmfts.c` supports 16-byte Type-B touch events on `r8q`, but exposes neither Samsung's `/sys/class/sec/tsp/cmd` (`fod_enable,1,1,0`) nor FOD press-area state notifications. Hyprland/Wayland lockscreen integration would also need to render the `#FFFFFF` FOD spot (`525,215`) synchronized with panel HBM frames.
4. **Heavy Samsung Vendor HAL Dependency Chain:**
   - Unlike Pixel's single-purpose Goodix HAL, `android.hardware.biometrics.fingerprint-service.samsung` pulls in Samsung's Binder/Auth stack (`libsfp_sensor.so`, `libbauthserver.so`, `libbauthtzcommon.so`, `libfloatingfeature.so`, `libsecnativefeature.so`), Qualcomm QSEE/QTEE services, and Samsung Gatekeeper/Keymaster (`mdfpp`) for Hardware Auth Token (HAT) verification.

---

## 4. Phased Implementation Architecture & Gated Runbook (`2026-12-01`)

Re-auditing the stock `r8q` binaries (`reference-r8q/extracted/vendor_root`) and
mainline Linux 7.3 (`qcom_scm` + `qcom_tzmem` SHM bridge + `DMABUF_HEAPS_CMA`)
showed a much cleaner path than porting CAF's 10k-line `qseecom.c` + Binder/Keymaster stack:

- `libbauthserver.so` exports 11 plain C entry points (`ss_fingerprint_open`,
  `ss_fingerprint_pre_enroll`, `ss_fingerprint_enroll`, `ss_fingerprint_authenticate`,
  `ss_fingerprint_enumerate`, `ss_fingerprint_remove`, `ss_fingerprint_cancel`,
  `ss_fingerprint_request`, etc.) — `omamobile-fp-bridge` can call them directly
  inside the minimal chroot without needing `servicemanager` / Gatekeeper / Keymaster.
- `libQSEEComAPI.so` only needs `ion_open` / `ion_alloc_fd` / `ion_close` (which
  an `LD_PRELOAD` shim maps directly onto `/dev/dma_heap/reserved` CMA DMA-BUFs)
  and a clean native Linux 7.3 `/dev/qseecom` driver (`qcom_qseecom_user.c`) built
  on `qcom_scm_qseecom_raw_call` + `qcom_tzmem_shm_bridge_create/delete`.
- `secapp-region` (`0x82400000`, `0x3a00000`) is already reserved `no-map` inside
  `removed_mem` (`0x80b00000..0x88400000`) in `sm8250-samsung-common.dtsi`.
- Real `efs`, `sec_efs`, and `persist` partitions stay `ro=1` under the storage
  guard; the chroot's `/persist/data` and `/efs/biometrics` are read-only-seeded
  copies under `/var/lib/omamobile-fp/` on `userdata`.

### Kernel & Overlay Deliverables (`wt-r8q-fp` / `out-r8q-fp`)

Offline build & verification (`2026-12-01`, `7.3.0-rc6-omamobile-push1-gc2a2ab10f3e9-dirty`):
- `W=1` (`clang-r596125`, `LLVM=1`): **0 warnings** on `goodix-gw9558.o`, `qcom_qseecom_user.o`, `panel-samsung-s6e3fc3.o`.
- `tools/r8q-kernel` + `tools/r8q-boot verify` + `./tests/device-overlays` (96/96): **PASS**.
- `out-r8q-fp/recovery-fp-test.img` (`usbc-otg-test` + `fingerprint-sensor` + `fingerprint-qsee`): `sha256: 6f29b562ddae649dce2bf51c01f40d7fb0c85096d47adc61956b3b238fd9c6f0`.
- `out-r8q-fp/modules-7.3.0-rc6-omamobile-push1-gc2a2ab10f3e9-dirty.tar.zst` (1826 modules): `sha256: d4efe8a530d68fa4cde7c3dff7bb485ae0e3a0403778845a42890f6913829302`.

| Stage | Component | Path | Default State |
| --- | --- | --- | --- |
| **FP1** | Goodix `GW9558` AP power/reset driver (`/dev/goodix_fp` + `/sys/class/fingerprint/fingerprint/*`) | `drivers/misc/goodix-gw9558.c` + `device/r8q/overlays/fingerprint-sensor.dtso` | DT `disabled`; module `m` |
| **FP2** | `S6E3FC3` optical HBM/FOD mode (`local_hbm_mode`, `local_hbm_max_timeout` 3 s, `allow_lhbm`) | `drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` | `allow_lhbm=0` (opt-in) |
| **FP3** | Native Linux 7.3 `/dev/qseecom` driver on `qcom_scm` + `qcom_tzmem` SHM bridge + DMA-BUF | `drivers/firmware/qcom/qcom_qseecom_user.c` + `device/r8q/overlays/fingerprint-qsee.dtso` | DT `disabled`; module `m` |
| **Probe** | Read-only & low-risk kernel probe tool | `tools/r8q-fp-probe` | Read-only by default |

### Gated Bring-Up Runbook (Human Approval Required Before Each Hardware Gate)

**Prerequisites:**
- Off-repo NV backup verified (`~/omamobile-kernel/reference-r8q/nv-backup-20261117-full/SHA256SUMS`).
- Rollback image ready: `recovery-stable-20261122.img` (`stable-image.conf`), flashed via Heimdall in Download Mode (see [PORT-PLAN.md](PORT-PLAN.md) Single-Slot Safety Checklist).

#### Gate FP1+FP2+FP3a — Kernel drivers, read-only QSEE query & AP GPIO check (Risk: Low–Medium, Reversible, ZERO RPMB/EFS writes) — **PASSED (`2026-12-01`)**
- Booted `7.3.0-rc6-omamobile-push1-gc2a2ab10f3e9-dirty` (`recovery-fp-test.img`, `sha256: 6f29b562...`) with `goodix_gw9558` and `qcom_qseecom_user` blacklisted via `/etc/modprobe.d/omamobile-fp-bringup.conf`: 0 failed systemd units, USB SSH `172.16.42.1` clean.
- **`[FP1]` PASS:** `modprobe goodix_gw9558` registered `/dev/goodix_fp` and `/sys/class/fingerprint/fingerprint/*` (`vendor=GOODIX`, `name=GW9558`, `MODEL_INFO='G781'`); `tools/r8q-fp-probe --sensor --power-cycle` toggled `gpio67` LDO + `gpio131` reset cleanly (`resetcnt: 0 -> 1`).
- **`[FP2]` PASS (sysfs):** `/sys/class/backlight/ae94000.dsi.0/local_hbm_mode = 0`, `local_hbm_max_timeout = 3000`, `allow_lhbm = N`.
- **`[FP3a]` PASS:** `modprobe qcom_qseecom_user` registered `/dev/qseecom` (`version 0x1402000`; `secapp-region` notify returned `-22` because ABL already configured it via `qcom,appsbl-qseecom-support`); `tools/r8q-fp-probe --qsee` confirmed `QSEOS version: 0x1402000`, read-only `APP_LOADED_QUERY` for `securefp` and `skeymast` succeeded (`ENOENT`, not loaded yet), and CMA DMA-BUF alloc (`/dev/dma_heap/default_cma_region`, 4096 B) succeeded.
- **NV backup check (`AGENTS.md` §1):** Live `efs` (`/dev/sda9`, `ro=1`), `sec_efs` (`/dev/sda12`, `ro=1`), and `persist` (`/dev/sda8`, `ro=1`) sha256 checksums all **EXACT MATCH** `~/omamobile-kernel/reference-r8q/nv-backup-20261117-full/SHA256SUMS`.

Runbook commands (for reference):
1. **Flash & boot test image** (human approval required):
   - Push `~/omamobile-kernel/out-r8q-fp/modules-*.tar.zst` (`DEVICE=r8q bin/omamobile modules-push`).
   - Flash `~/omamobile-kernel/out-r8q-fp/recovery-fp-test.img` (`usbc-otg-test` + `fingerprint-sensor` + `fingerprint-qsee`) from Download Mode with Heimdall (see [PORT-PLAN.md](PORT-PLAN.md) Single-Slot Safety Checklist).
2. **Run read-only probe:**
   ```sh
   tools/phone-ssh 'python3 - --all' < tools/r8q-fp-probe
   ```
   - **Expect/Pass:**
     - `[FP1]`: `/sys/class/fingerprint/fingerprint/{vendor=GOODIX,name=GW9558,position,rb}` present; `GF_IOC_INIT`/`GET_FW_INFO`/`MODEL_INFO=G781` succeed.
     - `[FP2]`: `/sys/class/backlight/*/local_hbm_mode` reads `0`, `local_hbm_max_timeout` reads `3000`, `allow_lhbm=N`.
     - `[FP3]`: `/dev/qseecom` returns `QSEOS version: 0x1402000`; `APP_LOADED_QUERY` for `securefp`/`skeymast` returns clean `ENOENT` (or loaded `app_id`); CMA `/dev/dma_heap/reserved` 4 KiB alloc succeeds; `dmesg` shows `secapp-region` notify `ret=0 res=0x0` with zero SErrors/panics.
   - **Stop condition:** Any SError, QSEE SCM error on `secapp-region` notify, or missing USB/display/Wi-Fi.
   - **Rollback:** restore `recovery-stable-20261122.img` (`stable-image.conf`) from Download Mode with Heimdall (see [PORT-PLAN.md](PORT-PLAN.md) Single-Slot Safety Checklist).
3. **Optional FP1 GPIO power/reset toggle (Risk: Low):**
   ```sh
   tools/phone-ssh 'python3 - --sensor --power-cycle' < tools/r8q-fp-probe
   ```
   - **Expect/Pass:** `resetcnt` increments `0 -> 1`, zero regulator/GPIO faults.
4. **Optional FP2 HBM visual check (Risk: Low — announce screen flash to human first!):**
   - Enable `allow_lhbm=1` temporarily, write `1` to `local_hbm_mode` for 1 s, write `0`, confirm screen brightens and returns to normal DBV (and auto-times out after 3 s).

#### Gate FP4 — Minimal `r8q` Chroot, `qseecomd`, `cmnlib64` + `securefp` TA Load (Risk: High — Human Gate + NV Checksum Check Before First `qseecomd` / RPMB Run!)
- Extract minimal Android bionic + vendor libs (`qseecomd`, `libQSEEComAPI.so`, `libdrmfs.so`, `libdrmtime.so`, `librpmb.so`, `libssd.so`, `libbauthtzcommon.so`, `libbauthserver.so`, `libgf_in_system_lib.so`) from the owner's `super.img` + `vendor_root` into `/usr/lib/omamobile-fp/root` (never committed).
- Build `omamobile-fp-shim-r8q.so` (adds `ion_open`/`ion_alloc_fd`/`ion_close` -> `/dev/dma_heap/reserved` CMA DMA-BUF on top of `fingerprint/shim/omamobile-fp-shim.c`).
- Stage `cmnlib64.{mdt,b00..b05}` and `securefp.{mdt,b00..b07}` into `/lib/firmware/qcom/sm8250/samsung/r8q/`.
- Verify NV partition checksums (`efs`, `sec_efs`, `persist`) match `nv-backup-20261117-full/SHA256SUMS`, seed private read-only copies under `/var/lib/omamobile-fp/`, confirm all real partitions are `ro=1`, and obtain explicit human approval before first `qseecomd` + `securefp` load.

#### Gate FP5 — `omamobile-fp-bridge-r8q` + `fprintd` + Omarchy Lockscreen
- Build `omamobile-fp-bridge-r8q` calling `libbauthserver.so`'s `ss_fingerprint_*` and exposing `/run/omamobile-fp/sock/bridge.sock` (`READY x y r`, `ENROLL`, `AUTH`, `LIST`, `DELETE`, `CANCEL`) with `S6E3FC3` HBM + white FOD circle coordinates from `goodix,position`/`goodix,rb`.
- Enroll and verify unlock on the Omarchy lock screen via `omamobile-fp-ctl` / `fprintd` / Quickshell.

---

## 5. Offline Completion & Gated Runbook (2026-12-02)

### Offline status — COMPLETE
- Kernel cleanup: `qcom_qseecom_user` gated on `qcom,appsbl-qseecom-support`
  (SCM node in `sm8250-samsung-r8q.dts` + `fingerprint-qsee.dtso`); debug
  hex dumps removed; unregister retries `-EBUSY` under `cmd_lock` and never
  frees `l->sb` on failure. `checkpatch --strict` clean (DT compatible-string
  warnings only).
- Clean rebuild: `tools/r8q-kernel` → `7.3.0-rc6-omamobile-push1-gc2a2ab10f3e9-dirty`
  (7/7 config asserts, image verified). Modules: 1826 modules, 18 MiB tarball.
- Recovery image packed (NOT flashed): `out-r8q-fp/recovery-fp-test.img`
  (`usbc-otg-test` + `fingerprint-sensor` + `fingerprint-qsee`),
  sha256 `2dcf81b5eb437f88c01e0f21ce792d148254e915f45a03d936156b375c1875d4`.
- Userspace/packaging: r8q dispatch in `omamobile-fp-chroot`; r8q chroot
  once-per-boot marker + `ssd` ro check; `omamobile-fingerprint` 0.1.20;
  `omamobile-shell` 0.2.159; `omamobile-device-r8q` fingerprint modprobe
  service. `out/fingerprint-r8q/{omamobile-fp-shim-r8q.so,omamobile-fp-bridge-r8q}`
  rebuilt via `make -C fingerprint -f Makefile.r8q`.
- Gates: `tools/pr-check` ok; `tests/packages` all ok; `tests/device-overlays`
  96/96 ok.

### Gated runbook (human approval required per gate)

**Gate A — live `fprintd-verify` test (read-only, low risk):**
1. Confirm NV checksums against the off-repo backup (`nv-backup-20261117-full`).
2. Push the matching modules: `DEVICE=r8q bin/omamobile modules-push` (or
   `tools/r8q-modules` without `--reboot`).
3. On the phone: `fprintd-verify` / the fingerprint unlock test via the
   Omarchy lockscreen; watch `dmesg` for `goodix_gw9558` /
   `qcom_qseecom_user` errors.
- **Stop condition:** any SError, QSEE SCM error, or missing USB/display.
- **Rollback:** restore `recovery-stable-20261122.img` (`stable-image.conf`) from Download Mode with Heimdall (see [PORT-PLAN.md](PORT-PLAN.md) Single-Slot Safety Checklist; human call).

**Gate B — package install + module push + `/dev/sda24` flash + cold boot:**
1. Flash the fresh image (`recovery-fp-test.img`) from Download Mode with
   Heimdall; restore `recovery-stable-20261122.img` (`stable-image.conf`) via
   Download Mode to roll back if it fails (see [PORT-PLAN.md](PORT-PLAN.md)
   Single-Slot Safety Checklist).
2. Cold boot; verify `uname -r` matches the packed kernel; confirm
   `/dev/qseecom`, `/dev/goodix_fp`, `/dev/sg*` present and
   `omamobile-fp` unit active.
- **Stop condition:** boot hangs, or `uname -r` mismatch; do NOT retry
  blindly — use the recovery/stable image.

- **Gate C — git commits (human signs off):**
  - Main repo: normal commits (no `Signed-off-by:` needed for non-kernel files;
    no AI attribution beyond what the session asks).
  - Kernel tree (`wt-r8q-fp`): upstream-style commits, human `Signed-off-by:`,
    NO AI `Signed-off-by:`.
  - Grep the diff for identifiers (`[0-9a-f]{2}(:[0-9a-f]{2}){5}`, serials,
    SSIDs) before committing.

### Cold-boot verification result (2026-12-02, `7.3.0-rc6-omamobile-push1-gc2a2ab10f3e9-dirty`)
- **Packages installed natively on `r8q`:** `omamobile-device-r8q 0.1.40-2`,
  `omamobile-fingerprint 0.1.20-1`, `omamobile-shell 0.2.159-1` (temporary
  `/etc/modprobe.d/omamobile-fp-bringup.conf` and bring-up files removed).
- **Flashed & booted:** `recovery-fp-test.img` (`sha256 2dcf81b5eb437f88c01e0f21ce792d148254e915f45a03d936156b375c1875d4`)
  flashed to `/dev/sda24` with read-back verification + matching modules pushed.
- **Cold-boot checks PASS:**
  - `goodix_gw9558`, `qcom_qseecom_user` (refcount 10), `sg`, and
    `panel_samsung_s6e3fc3` (`allow_lhbm=Y`) all loaded cleanly at boot.
  - `systemctl --failed`: **0 failed units**; `omamobile-r8q-fingerprint.service`
    and `omamobile-fp.service` started automatically.
  - Storage guard: `persist` (`/dev/sda8`), `efs` (`/dev/sda9`), `sec_efs`
    (`/dev/sda12`), and `ssd` (`/dev/sda7`) all `ro=1`; once-per-boot guard
    (`/run/omamobile-fp/qseecomd-started`) cleanly refused a second `start`.
  - UI & persistence: `/run/omamobile-fp-ui/state.json` publishes
    `"light":"#ffffff"` at `(540,2144,r=100)`, `omamobile.fingerprint` places
    the target at `(225, 893.3, r=41.7)`, `fprintd-list alarm` shows
    `right-index-finger`, and lockscreen fingerprint unlock works.
  - `tools/phone-smoke`: all required checks (`storage guard`, `root`,
    `kernel health`, `systemd units`, `USB gadget`, `session`, `lock`,
    `display`, `GPU`, `touch`, `buttons`, `Wi-Fi`, `battery`, `sound cards`,
    `sensors`, `cameras`) PASS.
