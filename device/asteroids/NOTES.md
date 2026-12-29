<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (asteroids) bring-up notes

Stage 0 / Phase 1 stock facts, Phase 2 stock boot-image dissection, Phase 4/5
RAM-only first-light and read-only backup records, and Phases 6–7 local desktop
and modem bring-up records from one retail Nothing Phone (3a) (`A059`, EEA
12 GB / 256 GB). Slot A stock Android and Slot B remain untouched (`device.conf`
is locked to `BOOT_METHOD=ram-only`; Phases 6–7 ran with a local Arch/Omarchy
root on `userdata` booted via `fastboot boot`). Raw captures (`getprop`,
partition map, `/proc`, unpacked stock images, NV/GPT backups) stay outside the
repository under `~/android/reference/` and `~/android/factory/`; only
anonymized facts are recorded here.

`[V]` = verified from the handset, stock archive, or kernel source.
`[I]` = inferred from SM7635 references; still to verify on hardware.

## 2026-12-27: stock facts (read-only, adb, no root) and C5.0-261209-1815 dissection

### Handset and stock OS

- `[V]` Model `A059` (`ro.product.model`), device `Asteroids`
  (`ro.product.device`), product `AsteroidsEEA`, hardware SKU `EEA`,
  manufacturer Nothing. Strictly `A059` (`asteroids`); excludes Phone (3a)
  Lite (`Galaxian`, MT6878) and Phone (4a) (`Frogger`, SM7635-AC).
- `[V]` SoC: Qualcomm `SM7635` (`ro.soc.model`, Snapdragon 7s Gen 3), stock
  platform `volcano` (`ro.board.platform`, `ro.boot.product.vendor.sku`),
  upstream mainline SoC codename `milos`.
- `[V]` CPU: 8 arm64 cores — four `0xd80` (Cortex-A520) and four `0xd81`
  (Cortex-A720).
- `[V]` RAM: 12 GB (`ro.boot.ddr_size` 12288; `MemTotal` 11,680,604 kB).
- `[V]` GPU: Adreno 810 (`gen8` `0x44010000`, `3d00000.gpu` + GMU `v5.1.32`
  on SM7635).
- `[V]` Stock OS: Android 17 / Nothing OS 5.0, display ID `C5.0-261209-1815`,
  fingerprint `Nothing/AsteroidsEEA/Asteroids:17/CQ2A.260522.002-CP2A.260605.016/2612091815:user/release-keys`,
  security patch `2026-12-01`, first API level 35 (board API level 34).
- `[V]` Stock kernel: `6.1.172-android14-11-g4538f521463f` (aarch64).
- `[V]` Bootloader: `01955-LANAI-1` (`ro.boot.bootloader`). Baseband:
  `MPSS.DE.3.1.4.c4-00099-MILOS_GEN_PACK-1.193371.5.196356.6`.
- `[V]` Boot state at capture: **locked** (`ro.boot.flash.locked` 1,
  `ro.boot.vbmeta.device_state` locked, `ro.boot.verifiedbootstate` green,
  `ro.boot.veritymode` enforcing, AVB 1.4 / vbmeta 1.2). Active slot `_a`.
  A/B with virtual A/B (`ro.virtual_ab.enabled` true) and dynamic partitions
  (`super`).
- `[V]` Core controllers from boot properties and stock bootconfig: UFS host
  `1d84000.ufshc`, USB controller `a600000.dwc3`, display MDP
  `ae00000.qcom,mdss_mdp` (`card0-DSI-1`, Flexible AMOLED, 1080x2392).
- `[V]` Live device-tree selection: `ro.boot.dtb_idx` 12 and
  `ro.boot.dtbo_idx` 54.

### Fastboot `getvar all` (`[V]`, 2026-12-27, Gate 1B)

Captured read-only in bootloader fastboot (`is-userspace: no`) to
`~/android/reference/asteroids-stock/fastboot-getvar-all.txt`:

- `product`: `pineapple` (Qualcomm SoC family string, not `asteroids`; pin
  every fastboot command with `-s` to the handset's serial).
- `variant`: `SM_ UFS`; `hw-revision`: `10000`; `secure`: `yes`; `unlocked`:
  `no`.
- `version-bootloader`: `01955-LANAI-1`; `version-baseband`:
  `00099-MILOS_GEN_PACK-1.193371.5.196356.6`; `max-download-size`: `805306368`.
- Slots (`slot-count: 2`): `current-slot: a`; slot A is `slot-successful:a:yes`,
  `slot-unbootable:a:no`, `slot-retry-count:a:6`; slot B is
  `slot-successful:b:yes`, **`slot-unbootable:b:yes`**, `slot-retry-count:b:6`.
  Because fastboot reports only the active slot's `version-bootloader` and slot
  B is marked unbootable, **never switch to or flash slot B** until Phase 5
  read-only backups verify A/B firmware parity (or the matching Full OTA is
  sideloaded twice from stock Android).
- Key partition sizes: `boot_a`/`b` `0x6000000` (96 MiB), `vendor_boot_a`/`b`
  `0x6000000` (96 MiB), `init_boot_a`/`b` `0x800000` (8 MiB), `dtbo_a`/`b`
  `0x1800000` (24 MiB), `recovery_a`/`b` `0x6400000` (100 MiB), `pvmfw_a`/`b`
  `0x100000` (1 MiB), `vbmeta_a`/`b` `0x10000` (64 KiB), `userdata`
  `0x3835DB3000` (~224.84 GiB, `f2fs`).

### UFS LUN and partition layout (`[V]`, `/dev/block/by-name`)

Storage is UFS across six LUNs (`sda` through `sdf`, 108 partitions total):

| LUN | Key partitions |
| --- | --- |
| `sda` | `ssd` (`sda1`), **`persist`** (`sda2`), `misc`, `keystore`, `frp`, `super` (`sda6`), `vbmeta_system_a`/`_b`, `vbmeta_vendor_a`/`_b`, `metadata`, `rawdump`, **`userdata`** (`sda13`) |
| `sdb` | `xbl_a`, `xbl_config_a`, `multiimgqti_a`, `multiimgoem_a`, `apdp` |
| `sdc` | `xbl_b`, `xbl_config_b`, `multiimgqti_b`, `multiimgoem_b`, `apdpb` |
| `sdd` | `ALIGN_TO_128K_1`, `cdt`, `ddr` |
| `sde` | All slotted firmware and boot images: `uefi`, `aop`, `aop_config`, `tz`, `hyp`, **`modem_a`** (`sde6`)/`_b` (`sde35`), `bluetooth`, `abl`, `dsp`, `keymaster`, **`boot_a`** (`sde11`)/`_b` (`sde40`), `devcfg`, `qupfw`, `vbmeta`, **`dtbo_a`** (`sde15`)/`_b` (`sde44`), `uefisecapp`, `imagefv`, `shrm`, `vm-bootsys`, `cpucp`, `featenabler`, **`vendor_boot_a`** (`sde22`)/`_b` (`sde51`), `qmcs`, `qweslicstore`, `recovery_a`/`_b`, `xbl_ramdump`, **`init_boot_a`** (`sde27`)/`_b` (`sde55`), `cpucp_dtb`, `pvmfw_a`/`_b`; plus **`devinfo`** (`sde58`), `toolsfv`, `logfs`, `nt_log`, `nt_kmsg`, `nt_uefi`, `nt_reserve1`/`2`, `binfo`, `storsec`, `uefivarstore`, `secdata`, `vm-persist`, `mdcompress`, `connsec`, `tzsc`, **`spunvm`** (`sde74`), `xbl_sc_*`, `dpm` |
| `sdf` | `ALIGN_TO_128K_2`, **`modemst1`** (`sdf2`), **`modemst2`** (`sdf3`), **`fsg`** (`sdf4`), **`fsc`** (`sdf5`) |

Port implications:

- **`boot_*`, `init_boot_*`, `vendor_boot_*`, and `dtbo_*` live on `sde`, while
  `userdata` lives on `sda`.** Any future persistent Slot B setup will require
  `UFS_RW_LUNS=sde` in the storage guard and a reviewed `CONTRIBUTING.md §3.1`
  entry for Qualcomm A/B GPT slot attributes. Until Phases 4 and 5 pass, the
  descriptor remains pinned to `BOOT_METHOD=ram-only`, `BOOT_IMAGES=""`, and
  `UFS_RW=""`.
- Never write `xbl*`, `abl*`, `vbmeta*`, `pvmfw*`, `modem*`, `devinfo`,
  `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `spunvm`, or any `_a`
  partition.

### Stock boot images and merged stock DTB (`[V]`, `Asteroids_C5.0-261209-1815`)

Unpacked offline from the SHA-256-verified `Asteroids_C5.0-261209-1815` boot
archive (all 8 boot/vbmeta images matched the release manifest):

- `boot.img`: 96 MiB (`100,663,296` B), Android header v4, gzip-compressed
  kernel (`14,145,176` B), 0 ramdisk, AVB `SHA256_RSA4096` chained footer.
- `init_boot.img`: 8 MiB (`8,388,608` B), Android header v4, OS version
  `17.0.0`, patch level `2026-12`, ramdisk `2,563,954` B.
- `vendor_boot.img`: 96 MiB (`100,663,296` B), Android header v4, page size
  `4096`, kernel load `0x00008000`, ramdisk load `0x01000000`, tags
  `0x00000100`, DTB load `0x01f00000`, 13 concatenated DTBs (`6,835,082` B).
  **DTB #12** (`ro.boot.dtb_idx=12`, `444,483` B) is `Qualcomm Technologies,
  Inc. Volcano SoC` (`compatible = "qcom,volcano"`, `qcom,msm-id = <0x27c
  0x10000>`, `qcom,board-id = <0x0 0x0>`).
- `dtbo.img`: 23 MiB (`24,117,248` B), DTBO table v0, 64 entries. **DTBO #54**
  (`ro.boot.dtbo_idx=54`, `224,992` B) carries `qcom,msm-id = <0x280 0x10000
  0x281 0x10000 0x27c 0x10000>`, `qcom,board-id = <0x0b 0x00>`,
  `qcom,oem-id = <0x01>`, `qcom,pmic-id = <0x00 ... 0x59>`.

Key hardware parameters verified from merged `dtb-12.dtb + dtbo.54`
(`~/android/reference/stock-unpacked-261209/asteroids-stock.dts`):

- **Continuous splash framebuffer (`splash_region`):** `0x0 0xe3940000` size
  `0x0 0x2b00000` (44 MiB), `1080x2392` (`0x438` x `0x958` from FocalTech
  display coordinates).
- **Ramoops (`ramoops_region@0x81f20000`):** `0x0 0x81f20000` size `0x400000`
  (`console-size = 0x200000`, `pmsg-size = 0x200000`, `no-map`).
- **UFS (`ufshc@1d84000` / `ufsphy_mem@1d80000`):** reset GPIO `tlmm 167`
  (`GPIO_ACTIVE_LOW`), `vcc-supply = <&vreg_l12b>` (800 mA),
  **`vccq2-supply = <&vreg_l4f>` (750 mA)** — differs from Fairphone Gen 6's
  `vccq`/`vreg_l5f`, `limit-tx/rx-hs-gear = <3>`, PHY `vdda-phy = <&vreg_l2b>`,
  `vdda-pll = <&vreg_l4b>`.
- **USB / eUSB2 repeater (`eusb2-repeater@fd00`):** `vdd18 = <&vreg_l7b>`,
  `vdd3 = <&vreg_l17b>`, `qcom,param-override-seq = <0x06 0x51 0x01 0x53 0x05
  0x54 0x03 0x55 0x06 0x57 0x03 0x59>`.
- **Touch (`focaltech@0` on `spi0`):** `focaltech,fts_ts`, 12 MHz SPI, IRQ
  `tlmm 19`, reset `tlmm 20`, `vddio = <&vreg_l11b>`, `vci = <&vreg_l22b>`.
- **Reboot mode:** `pmk8550_sdam_2` (`sdam@7100`), `restart@48` (`bits = <0x01
  0x07>`).
- **Stock vendor modules confirm:** WCN6750 Wi-Fi/BT (`qca_cld3_qca6750.ko`),
  TFA98xx speaker amps (`tfa98xx_dlkm.ko`), WCD9378 codec (`wcd9378_dlkm.ko`),
  AW20036 Glyph LEDs (`led_aw20036.ko`), ST21NFC (`st21nfc.ko`), Goodix
  fingerprint (`goodix_fp.ko`), FSA4480 USB-C audio/SBU mux (`fsa4480-i2c.ko`),
  and Gunyah hypervisor (`hvc_gunyah.ko`, `gh_ctrl.ko`).

## Upstream kernel baseline (`omamobile/linux-omamobile`, `v7.3-rc6`)

- `[V]` `omamobile/linux-omamobile` (`omamobile` branch) already contains
  `arch/arm64/boot/dts/qcom/milos.dtsi`,
  `arch/arm64/boot/dts/qcom/milos-nothing-asteroids.dts`, Milos clock/pinctrl/
  interconnect/DPU/Iris drivers, `pmk8550.dtsi` (`nvmem-reboot-mode`), and
  `drivers/watchdog/gunyah_wdt.c`.
- `[V]` Upstream `milos-nothing-asteroids.dts` leaves `&remoteproc_mpss`,
  `&remoteproc_adsp`, `&remoteproc_cdsp`, and `&remoteproc_wpss` enabled
  (`status = "okay"`), omits `&ufs_mem_hc`/`&ufs_mem_phy` and
  `simple-framebuffer`, and routes `&usb_1` through `pmic-glink` (`usb-role-switch`).
  For Milestone 1 RAM-only bring-up, all four remoteprocs must be disabled,
  `&usb_1` forced to peripheral high-speed mode for ADSP-free initramfs
  enumeration, and `&ufs_mem_hc` wired with verified `A059` rails behind the
  read-only PID 1 storage guard.

## 2026-12-27: RAM-only first light (Phase 4) and read-only audit (Phase 5)

### Why a two-stage header-v4 kexec chainloader is required

- `[V]` Under `fastboot boot`, Qualcomm ABL `01955-LANAI-1` hangs on Android
  header v2 images (`Booting OKAY [10.173s]`, USB `18d1:d00d` unresponsive, no
  kernel handoff).
- `[V]` Packed as a kernel-only gzip Android header v4 image
  (`out/asteroids/boot-v4-chain.img`, 30 MiB, SHA-256
  `c15e456ae77cab88038e603d22e6bbe3d2df50b87555f1594f183c4ef44e2731`), ABL hands
  off cleanly to Stage 1 (`7.3.0-rc6-asteroids-s1+`, zero storage drivers,
  `CONFIG_ARM_SMMU=n`, `CONFIG_CMDLINE_FORCE="rdinit=/c/init panic=10
  irqchip.gicv3_nolpi=1 clk_ignore_unused pd_ignore_unused"`).
- `[V]` ABL injects **13 memory banks (208 bytes)** into `/memory/reg` on the
  12 GB handset (including a 918 MiB contiguous free window at
  `0xa7000000..0xe05fffff` and upper RAM at `0x880000000..0xaffffffff`). Stage
  2's DTS reserves a 16-bank (256-byte) placeholder in `/memory@0` that Stage 1
  patches in-place from `/proc/device-tree/memory/reg` before running
  `kexec -c -l --mem-min=0xa8000000`.
- `[V]` Dropping `power-domains` on `&apps_rsc` prevents `fw_devlink` from
  stalling `rpmh-rsc` (and downstream RPMh clocks/GCC/regulators) after kexec
  when PSCI cpuidle genpd does not rebind. Deleting `reg` on the 10 Milos NoC
  interconnect nodes skips TZ-protected QoS MMIO writes (`qnoc-milos` logs
  `-EINVAL` and proceeds with BCM voters active).
- `[V]` `ramoops@81f20000` (`4 MiB`) preserves Stage 1 console logs across a
  warm `sysrq b` reboot back into stock Android, readable without root via
  `adb shell dumpsys dropbox --print SYSTEM_LAST_KMSG`.

### Stage 2 RAM-only verification (`[V]`)

- `[V]` Kernel: `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #1 SMP PREEMPT
  aarch64`.
- `[V]` Compute & memory: 8 of 8 CPUs online (4x Cortex-A520 `0x410fd801`, 4x
  Cortex-A720 `0x410fd811`), `MemTotal: 11534884 kB`.
- `[V]` USB gadget & SSH: `1d6b:0104` (`Omamobile` / `Nothing Phone (3a)`)
  enumerated on `a600000.usb` with CDC NCM (`172.16.42.1` phone,
  `172.16.42.2/24` host, ~1.7 ms ping, ~20 MiB/s sustained transfer), CDC ACM
  (`/dev/ttyACM0`), and Dropbear key-only SSH.
- `[V]` Storage guard (fail-closed): `/etc/omamobile-ufs-rw` absent; shared
  `initramfs/init` removed `/dev/sda` whole-disk node and set `sdb..sdf` plus
  **all 108 of 108 UFS partitions** to `ro=1`. All 6 LUNs (`4096`-byte logical
  and physical sectors) match Gate 1A exactly.
- `[V]` Remoteprocs: `/sys/class/remoteproc` empty (all four remoteprocs
  disabled; baseband NVRAM untouched).
- `[V]` Display, watchdog, and buttons: `simpledrm` bound `/dev/dri/card0` and
  `/dev/fb0` on `e3940000.framebuffer` (`1080x2392`, `TER16x32` console);
  `/dev/watchdog0` registered and uptime exceeded 65 s cleanly with zero
  resets; `pmic_pwrkey`, `pmic_resin`, and `gpio-keys` bound.

### Read-only NV backup, GPT attributes, and Slot A/B parity (`[V]`)

- `[V]` `tools/nv-backup -d asteroids ~/android/reference/asteroids-nv-backup`
  copied and SHA-256-verified all 14 `NV_PARTS` + `NV_BACKUP_EXTRA` partitions
  (`807 MiB`) read-only; both local `sha256sum -c` and live `--check` passed
  `14/14 SAME`.
- `[V]` Full read-only GPT backup into
  `~/android/reference/asteroids-full-gpt-backup/` copied and phone-vs-host
  SHA-256-verified all **106/106** non-`userdata`/non-`super` partitions plus
  raw primary and backup GPT headers for `sdb..sdf` (`3.7 GiB`, `fail=0`).
- `[V]` Read-only `sde` GPT header inspection (4096-byte LBAs, `bak_lba=1048575`,
  `ent_lba=2`, `bak_ent_lba=1048571`, `num_ent=96`, `ent_sz=128`, verified
  CRC32 `0xa472949a`):
  - `boot_a` (`sde11`, entry 10, `P_ENT=2`, `B_ENT=1048571`):
    `attr=0x0077000000000000` (`prio=3 active=1 retry=6 succ=1 unbootable=0`)
  - `boot_b` (`sde40`, entry 39, `P_ENT=3`, `B_ENT=1048572`):
    `attr=0x00f3000000000000` (`prio=3 active=0 retry=6 succ=1 unbootable=1`);
    future `tools/mark-slot-b` LBAs: `sde boot_b 1 3 1048572 1048575`
    (recorded in `SLOT-B-INSTALL-PLAN.md`, gated on `CONTRIBUTING.md §3.1`)
  - `dtbo_b`/`vendor_boot_b`/`init_boot_b`: `attr=0x00fb000000000000`
    (`unbootable=1`, `bit 55` set).
- `[V]` Read-only SHA-256 comparison of all 34 A/B partition pairs across all
  LUNs found **4 MATCH** (`dsp`, `multiimgqti`, `qweslicstore`, `vm-bootsys`)
  and **30 DIFFER** (including `xbl`, `xbl_config`, `abl`, `tz`, `hyp`, `uefi`,
  `aop`, `cpucp`, `keymaster`, `pvmfw`, `shrm`, `modem`, `boot`, `vendor_boot`,
  `init_boot`, `dtbo`). **Phase 6 (Slot B install) remains strictly blocked**
  until Slot B firmware is brought to parity with Slot A (e.g., via official
  Nothing Full OTA sideload) and a `CONTRIBUTING.md §3.1` Qualcomm A/B GPT
  slot-marking entry is reviewed.

## 2026-12-27: Milestone 2A — Native 120 Hz display, touch, and 36 Glyph LEDs (RAM-only)

Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #6`
(`out/asteroids/boot-v4-chain.img`, SHA-256
`6b8992b1e9190a18d22c6b0c4e25753b225b9ffda9ecf4913d0e83713f49ba71`), strictly
RAM-only (`113/113` UFS partitions + boot LUNs `ro=1`, `/dev/sda` removed, `0`
remoteprocs):

- `[V]` **Native 120 Hz Visionox RM69220 DRM/KMS (`panel-raydium-rm69220`):**
  This `A059` unit carries the **Visionox** RM69220 variant
  (`qcom,mdss_dsi_rm69220_fhd_plus_120hz_vid_vxn` from stock DTBO #54), which
  differs from Phone (3a) Pro's BOE panel in DSC `slice_height=8` (vs 13),
  porches `48/4/24` x `108/4/16`, 119-pair DCS init sequence, and `120 ms` off
  delay. Parameterized `panel-raydium-rm69220.c` for `"nothing,asteroids-rm69220-vxn"`
  and preserved panel-specified `dsc->first_line_bpg_offset = 12` in
  `dsi_host.c`.
- `[V]` **Clean first-boot MDSS handoff:** Because bootloader continuous splash
  leaves `disp_cc_mdss_core_gdsc` on at boot, Linux `7.3` sets
  `genpd->stay_on = true` until `mdss_probe()` completes, blocking GDSC
  collapse during `mdss_probe()` and causing DSI CMD DMA `-110` + `ctl 1 reset
  failure: -22` + `vblank wait timed out` on first probe. Adding
  `GENPD_FLAG_NO_STAY_ON` to `disp_cc_mdss_core_gdsc` in `dispcc-milos.c` plus
  a `qcom,milos-mdss`-scoped runtime PM suspend/reset before
  `of_platform_populate()` in `msm_mdss.c` yielded clean first-boot
  initialization at `1.87 s`: `card1-DSI-1` `connected` `1080x2392`,
  `fb0: msmdrmfb`, backlight `ae94000.dsi.0` (`3515/4095`, live dimming
  verified), `124` DSI IRQs, `159` VSYNC IRQs, **0** `cmd dma tx failed`, **0**
  `ctl 1 reset failure`, **0** `vblank wait timed out`.
- `[V]` **SMMU quirk noted:** Adding `qcom,milos-mdss` to
  `qcom_smmu_actlr_client_of_match[]` causes a Gunyah hypervisor trap on
  `ARM_SMMU_CB_ACTLR`; leave `arm-smmu-qcom.c` unmodified and keep
  `arm-smmu.disable_bypass=0` on Stage 2 cmdline.
- `[V]` **Touchscreen (`focaltech_fts_spi` on `a80000.spi`):** Enabling
  `CONFIG_QCOM_GPI_DMA=y` bound `gpi_dma0`/`gpi_dma1`; `spi0.0` detected
  `chip=0x56 fw=0x41` and registered `input2` (`focaltech_ts`, IRQ 152 on
  `msmgpio 19`).
- `[V]` **36 Glyph LEDs (`awinic,aw20036` on `880000.i2c`):** Bound at
  `0-003a` exposing all 36 `white:glyph-1/2/3-*` LEDs (`0 -> 40 -> 0` sysfs
  write/readback verified with zero I2C errors); `fcs,fsa4480` bound at
  `0-0042`.
- `[V]` **Local off-repo firmware extraction:** Extracted the handset's own
  `ADSP`, `CDSP`, `WPSS/WCN6750`, `IPA`, and `Bluetooth` blobs from verified
  read-only `modem_a.img`/`bluetooth_a.img` backups, plus `gen80300_sqe.fw`,
  `gen80300_gmu.bin`, `gen80300_zap.mbn`, and `vpu33_4v.mbn` from read-only
  `vendor_a` EROFS inside `/dev/sda6` (`super`, `ro=1`), stored strictly
  outside the repo under `~/android/reference/asteroids-firmware/` (`chmod 700`).

## 2026-12-27: Milestone 2B.1 — Adreno 810 GPU, GMU, and Devfreq (RAM-only)

Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #7`
(`out/asteroids/boot-v4-chain.img`, SHA-256
`2f3571ea3f385e573c2ee7d83bdbdba00807b416a2d74ceec806746f1e5f2027`), strictly
RAM-only (`113/113` UFS partitions + boot LUNs `ro=1`, `/dev/sda` removed, `0`
remoteprocs):

- `[V]` **Adreno 810 (`0x44010000`) + GMU + SMMU:** Added `gpu@3d00000` and
  `gmu@3d6c000` to `milos.dtsi` (`qcom,kaanapali-gxclkctl.h`), enabled
  `CONFIG_SM_GPUCC_MILOS=y`, registered `adreno_gmu_driver` with
  `driver_managed_dma = true` (`a6xx_gmu.c` / `adreno_device.c`), and deferred
  DRM client setup (`client_setup_task`) so early fbdev does not block GPU
  firmware loading before `/lib/firmware` is ready.
- `[V]` **Live GPU & GMU initialization:** `3da0000.iommu` (`adreno_smmu`, 24
  stream groups, 22 context banks), `3d00000.gpu`, `3d6c000.gmu`, `gpucc`, and
  `gxclkctl` bound cleanly alongside first-boot 120 Hz display (`0` timeouts).
  Staging the extracted `gen80300_sqe.fw` + `gen80300_gmu.bin` +
  `gen80300_zap.mbn` (`183 KiB`) into RAM `/lib/firmware/qcom/` and opening
  `/dev/dri/renderD128` loaded **GMU firmware `v5.1.32`** in `117 ms`,
  registered `/sys/class/devfreq/3d00000.gpu` (`simple_ondemand`, 10 OPP steps
  from `264 MHz` to `1150 MHz`), and cleanly runtime-suspended both GPU and GMU
  back to `suspended` with **0** GPU/SMMU faults.

## 2026-12-27: Milestone 2B.2 — ADSP Battery/Charging, WCN6750 Wi-Fi 6, and Bluetooth 5.4 (RAM-only)

Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #7`
(`out/asteroids/boot-v4-chain.img`, SHA-256
`32fe7b09c3c050d4e8ba852f6ab563e646f18aa2803aedd2e4cb25ccb07788c1`), strictly
RAM-only (`113/113` UFS partitions + boot LUNs `ro=1`, `/dev/sda` removed,
`remoteproc_mpss` strictly disabled, `qcom_q6v5_pas=m`), with all M2A + M2B.1
+ M2B.2 subsystems running simultaneously:

- `[V]` **ADSP + Battery & Charging (`remoteproc0` + `qcom-battmgr`):**
  Enabled `&remoteproc_adsp` (`qcom/milos/nothing/asteroids/adsp.mdt` +
  `adsp_dtb.mdt`). Loading `qcom_glink_smem`, `qcom_pd_mapper`,
  `qcom_q6v5_pas`, `pmic_glink`, `qcom_battmgr`, `qrtr`, and `qrtr-smd` booted
  ADSP in `200 ms` (`remoteproc0=adsp:running`) and populated
  `/sys/class/power_supply/qcom-battmgr-bat` (`93%`, `Charging`, `4.26 V`,
  `+291 mA`, `23.0 °C`, `Good`, `Li-ion`, `Fast`,
  `FUDI_NOTHING_24111_4920MAH_AVERAGED_MASTERSLAVE_SEPT24TH2024`) and
  `qcom-battmgr-usb` (`online=1`, `4.834 V`, `456 mA`, `500 mA` limit).
- `[V]` **WCN6750 Wi-Fi 6 (`remoteproc1` + `17110040.wifi` / `ath11k_ahb`):**
  Added `wifi@17110040` (`qcom,wcn6750-wifi`, `apps_smmu 0x1400`, `GIC_SPI
  768..799`, `smp2p_wlan_out`) to `milos.dtsi` and enabled `&remoteproc_wpss`
  (`qca6750/wpss.mdt`) + `&wifi`. Symlinking `qca6750/{bdwlan.elf,regdb.bin}`
  to `/lib/firmware/ath11k/WCN6750/hw1.0/{board.bin,regdb.bin}` and loading
  `ath11k_ahb` booted WPSS in `100 ms` (`remoteproc1=wpss:running`), identified
  `wcn6750 hw1.0` (`soc_id 0x40140120`,
  `WLAN.MSL.3.0.1-00156-QCAMSLSWPLZ-1.192948.2.197829.6`), and registered
  `phy0` + `wlan0` (`rfkill` unblocked; note `wlan0` comes up with an all-zero
  MAC until userspace assigns a locally administered or NV address, after which
  `ip link set wlan0 up` sets `flags=0x1003` cleanly).
- `[V]` **WCN6750 Bluetooth 5.4 (`890000.serial` / `uart11` + `hci_uart` + `btqca`):**
  Added fixed `2.2 V` regulator `pm3001a_s1j` (`&pmr735b_gpios 1`) and
  `bluetooth` (`qcom,wcn6750-bt`, `tlmm 53` reset, `tlmm 45` swctrl,
  `3.2 Mbps`) under `&uart11`. Staging `qca/{msbtfw12.mbn,msnv12.bin}` and
  loading `bluetooth` + `btqca` + `hci_uart` enumerated `hci0` (`QCA Product
  ID 0x15`, `SOC 0x40140120`, `ROM 0x102`,
  `BTFW.MOSELLE.1.2.0-00350-PATCHZ-1`) and logged
  `Bluetooth: hci0: QCA setup on UART is completed` (`rfkill` unblocked).
- `[V]` **Rear Flash / Torch LED (`pm7550_flash` / `leds-qcom-flash`):**
  Loading `led-class-flash` + `leds-qcom-flash` bound `pmic@1:led-controller@ee00`
  exposing `/sys/class/leds/white:flash` (`max_brightness=255`; live sysfs
  write/readback `0 -> 40 -> 0` verified with zero errors).
- `[V]` **Full M2 coexistence verified:** Display (`1080x2392`, `0` vblank
  timeouts), Adreno 810 GPU (`GMU v5.1.32`, `simple_ondemand` `264–1150 MHz`),
  FocalTech touchscreen (`focaltech_ts`), 36 Glyph LEDs, ADSP battery/charging,
  WCN6750 Wi-Fi 6 (`phy0`/`wlan0`), and WCN6750 Bluetooth 5.4 (`hci0`) all ran
  simultaneously in RAM with `113/113` UFS `ro=1` and `mpss` disabled (raw log
  saved off-repo at `~/android/reference/asteroids-m1/m2b2-all-dmesg.txt`).

## 2026-12-27: Phase 6 — Live 120 Hz Omarchy 4.5 + Hyprland desktop, Adreno 810 GMEM fix, and 6/6 ADSP sensors

Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #8`
(`out/asteroids/boot-v4-desktop.img`, RAM-only header-v4 kexec chainloader)
with an Arch Linux ARM + Omarchy 4.5 rootfs installed on `userdata`
(`/dev/sda13`, auto-expanded to `222 GiB`). Slot A stock Android
(`C5.0-261209-1815`) and Slot B (`sde`) remain untouched, `/dev/sda` is removed
by the initramfs storage guard, and all 107 non-`userdata` UFS partitions stay
`ro=1` (`device/asteroids/device.conf` remains locked to
`BOOT_METHOD=ram-only`, `BOOT_IMAGES=""`, `UFS_RW=""`).

- `[V]` **DPU `CTM` / DSPP atomic modeset fix (`dpu_crtc.c`):** On
  `dpu_10_2_milos`, `LM_2`+`LM_3` are the only paired layer mixers for dual-LM
  DSC (`1080x2392@120`), and neither carries a DSPP (`DSPP_0` sits on unpaired
  `LM_0`). Advertising CRTC `CTM` caused Aquamarine atomic modeset to fail with
  `-ENAVAIL (-119)`. Gating `CTM` advertisement in `dpu_crtc_supports_color_mgmt()`
  restored clean `1080x2392@120 Hz` Hyprland modeset and DPMS off/on wake.
- `[V]` **Adreno 810 GPU OPP cap (`1050 MHz`) and Freedreno `sysmem` depth-clear workaround (`FD_MESA_DEBUG=gmem`):**
  - The top `1150 MHz` OPP (`opp-1150000000`) stalled rendering (`3.7 FPS` /
    `272 ms/frame`); deleting it in DTS and capping devfreq at `1050 MHz`
    (`80-asteroids-gpu.rules`) restored `166.1 FPS` / `6.02 ms/frame`.
  - Under Mesa `26.3.3` Freedreno `a810`, an offscreen GBM/GLES3 reproducer
    confirmed `sysmem` rendering fails depth-buffer clear (leaving depth `0.0`,
    so `GL_LESS` rejects 100% of fragments while `GL_ALWAYS` passes), causing
    single-draw Qt Quick frames (wallpaper, overlays, menu transitions, lock
    screen) to black out or flicker. Exporting `FD_MESA_DEBUG=gmem` in
    `70-asteroids.conf` and `uwsm/env.d/20-omamobile-asteroids-graphics`
    restores full hardware Adreno 810 acceleration (`0.0%` idle CPU) with zero
    blackouts or flicker.
- `[V]` **WCN6750 Bluetooth 5.4 pairing & A2DP audio (`hci0`):** With
  `omamobile-bt-addr@hci0.service` programming a deterministic BD_ADDR and
  PipeWire/WirePlumber registering BlueZ5 A2DP endpoints (`AAC`, `SBC`,
  `aptX`, `LDAC`, `Opus`), pairing through the Quick Settings Bluetooth sheet
  and A2DP audio playback (`/org/bluez/hci0/dev_<MAC>/sep2/fd0: fd(26) ready`)
  both worked cleanly on the handset. Note: `bluetoothd` logged `socket(STREAM,
  RFCOMM): Protocol not supported (93)` for Hands-Free (HFP), so `BT_RFCOMM`
  stays queued alongside voice-call audio.
- `[V]` **Rear torch (`white:torch`), haptics (`feedbackd`), and NFC (`neard`):**
  Renamed `&pm7550_flash` to `LED_FUNCTION_TORCH` (`/sys/class/leds/white:torch`)
  with `video` group access for the Quick Settings torch tile.
  `rt6010-haptics` (`1-005f`, `f0=170.0 Hz`, `input4` / `/dev/input/event4`) is
  wired to `feedbackd` via `72-omamobile-feedbackd.rules` (`FEEDBACKD_TYPE=vibra`,
  `uaccess`; verified `/usr/lib/feedbackd` holds `/dev/input/event4` open and
  fires `fbcli -E button-pressed`). `st54j` NFC (`nfc0`) is live with
  `neard.service` + `omamobile-nfc-open.service` active and polling (`Powered=true`,
  `Polling=true`, Quick Settings NFC tile toggle works; physical tag tap still
  to check).
- `[V]` **6/6 Qualcomm SM7635 ADSP SSC sensors and auto-rotation:** Using
  `hexagonrpc` with copy-up overlay write support (`-O /var/lib/hexagonrpc/asteroids`,
  `-R /usr/share/qcom/milos/nothing/asteroids`), factory-parsed `persist`
  registry + `dsp_a/adsp` libraries + `vendor_a` sensor configs (`mtime=@1230768000`),
  all six sensors stream live via `ssccli` and `iio-sensor-proxy 3.9-1`
  (accelerometer, gyroscope, ambient light, proximity, magnetometer, compass),
  driving auto-rotation and `omamobile-doubletap`.

## 2026-12-27: Phase 7 — SM7635 cellular modem, 5G/LTE data, and SMS (zero UFS NV writes)

Full gated runbook and results: [MODEM-PLAN.md](MODEM-PLAN.md). Verified on
`7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #8`
(`out/asteroids/boot-v4-desktop-modem.img`, SHA-256
`e61fc996e364f886e6087618db5682fd3f959ca1b4909dfd5c060118367cdba4`, built with
`device/asteroids/overlays/modem.dtso`):

- `[V]` **Critical `rmtfs_mem` TZ invariant:** Unlike Fairphone Gen 6
  (`0x600000`), Nothing Phone (3a) TrustZone enforces exact access control on
  `rmtfs_mem@e1f00000` size **`0x280000` (2.5 MiB)** matching `milos.dtsi` and
  stock `asteroids-stock.dts`. Enlarging it caused `modem_ac.c:281` fatal crash
  124 ms after MPSS start; keeping `0x280000` booted MPSS cleanly in `1.05 s`.
- `[V]` **Read-only RAM-shadow NV & IPA v5.2 + MPSS + `ModemManager`:**
  With `ipa` (`qcom,milos-ipa`, `rmnet_ipa0`) probed first, `rmtfs -r -v -o
  /var/lib/omamobile/modem-efs` (strictly read-only against local `0400` copies,
  never `-P`) + `tqftpserv` running, MPSS `recovery=disabled` (never stopped
  while running), and in-kernel `qcom_pd_mapper` (`sm8550_domains`) serving
  `msm/modem/root_pd` ID `180`, `ModemManager 1.24.2` (`qcom-soc`) registered
  `home` on LTE + 5G NR (`100%` signal). NetworkManager activated
  `qmapmux0.0@rmnet_ipa0` (route metric `700` below Wi-Fi `600`) with dual-stack
  IPv4 (`17.7 ms` min ping) + IPv6 (`18.9 ms` min ping) + HTTPS `HTTP/2 200`,
  and incoming SMS delivery was verified through `ModemManager` + `omatel-agent`
  into `omamessages`. Added `omamobile-asteroids-sms-watch.service` (user unit)
  to restart `omatel-agent` automatically when `ModemManager` unlocks a
  PIN-locked SIM while `Messages1.Ready` is still `false`.
- `[V]` **GNSS / QMI LOC diagnostic:** `ModemManager` advertises
  `3gpp-lac-ci, gps-raw, gps-nmea, agps-msa, agps-msb` (`3gpp-lac-ci` active)
  and `qmicli --loc-set-engine-lock=none` succeeds, but `qmicli --loc-start`
  returns `QMI protocol error (46): 'GeneralError'` (`--loc-get-nmea-types`
  returns `NotSupported`), so GNSS fix remains open pending SM7635 LOC init
  research.
- `[V]` **Zero UFS NV modification verified:** All 107 non-`userdata` UFS
  partitions stayed `ro=1`, `/dev/sda` stayed removed, and `modemst1`,
  `modemst2`, `fsg`, `fsc` matched pre-radio off-repo `SHA256SUMS` `4/4`
  byte-for-byte after live 5G + SMS testing.

## 2026-12-28: Phase 8 — Built-in stereo speakers, microphones, UCM2, and PipeWire (`[V]`)

Full gated runbook and results: [AUDIO-PLAN.md](AUDIO-PLAN.md). Verified on
`7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #9`
(`out/asteroids/boot-v4-desktop-audio.img`, SHA-256
`5f0f6da3f3e90eecc96c373b863c26e13d4f05c5c4c4123f58505fa5116440b2`, built with
`device/asteroids/overlays/modem.dtso` + `audio.dtso`):

- `[V]` **Cold-boot persistent modem + audio coexistence:** Booted cleanly with
  `omamobile-asteroids-{rmtfs,tqftpserv,modem}.service` + `ModemManager.service`
  active (`0` failed units, `remoteproc0/1/2` all `running`, `4/4` UFS NV
  hashes `ro=1` byte-for-byte unchanged).
- `[V]` **Sound card, dual `TFA9873` amps, and `WCD9378` SoundWire codec:**
  Dual `tfa9873` amps (`2-0034` bottom / `2-0035` top, `rev=0x0b73`, loading
  owner's local off-repo `tfa98xx.cnt`), `wcd9378_codec` (`swr1` RX + `swr2` TX
  with `u32 reg` fix in `wcd-mbhc-v2.h`), `sc8280xp` (`nothing,asteroids-sndcard`
  with `for_each_rtd_codec_dais` dual-amp MI2S fix), and open BSD-3-Clause
  topology (`Nothing-Phone-3a-tplg.conf` compiled via `alsatplg`) registered
  `card 0: NothingPhone3a [Nothing-Phone-3a]` (`hw:0,0` speakers, `hw:0,1`
  mics, `hw:0,2` HPH/EAR) with `0` ADSP crashes.
- `[V]` **Verified live audio + PipeWire/UCM2:**
  - Microphones (`hw:0,1`): 48 kHz stereo capture of `AMIC1` (`ADC1`/`SWR_MIC0`)
    + `AMIC3` (`ADC2`/`SWR_MIC4`) verified in raw ALSA (`-47.6` / `-37.7 dBFS`)
    and PipeWire `pw-record` (`-50.0` / `-49.0 dBFS`, `0` XRUNs).
  - Speakers (`hw:0,0`): Gentle L (`440 Hz` bottom `0x34`) -> R (`587 Hz` top
    `0x35`) -> Both stereo tones verified audibly by owner (`0` XRUNs / kernel
    errors); UCM2 caps AudioReach digital gain at `4096/8192` (`-6 dB`) without
    exposing `PlaybackMixerElem` so PipeWire scales software volume safely below
    clipping.
  - PipeWire/WirePlumber: `wpctl status` exposes `Built-in Audio Stereo
    Speakers` and `Built-in Audio Internal Microphones` alongside Bluetooth A2DP.
  - Also compiled `CONFIG_BT_RFCOMM=m` (`rfcomm.ko`) for future Bluetooth HFP.
- `[V]` **Firmware extractor updated (`tools/extract-vendor-firmware -d asteroids`):**
  Extended to extract `ipa_fws`, `modem`, `adspr`/`adsps`/`adspua`/`battmgr`/`modemr`
  JSON service registries, and `vendor/firmware/tfa98xx.cnt` speaker tuning
  alongside GPU/ADSP/WPSS/BT firmware; verified against both `tests/extract-vendor-firmware`
  and the handset's own `modem_a.img` / `bluetooth_a.img` / `vendor_a.img` backups.
- `[V]` **Battery charge-limit probe (`qcom-battmgr-bat`):** Tested
  `charge_control_start_threshold` / `charge_control_end_threshold` live on
  `57%` battery (`+1.07 A` charging). Writing `end=55` immediately stopped
  charging (`status=Full`, `-4.5 mA`), confirming PMIC GLINK charge control
  reaches hardware; however, once SM7635 ADSP firmware latches `Full` on a
  USB session, raising `end` to `85` or `100` (even toggling `BATT_CHG_CTRL_EN=0`
  and `BATTMGR_CHG_CTRL_LIMIT_EN` `enable=0`) does not resume charging until
  the USB cable is replugged. Left `charge-limit.conf` intentionally omitted
  until the Nothing OS `NT_CHARGE_ENABLE` / ADSP re-arm path is solved cleanly.

## 2026-12-28: Phase 9 — VoLTE voice calls (`imsd`) and hardware earpiece routing (`[V]`)

Full gated runbook and carrier findings: [VOLTE-PLAN.md](VOLTE-PLAN.md). Verified
on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #10`
(`out/asteroids/boot-v4-desktop-volte.img`, SHA-256
`7c23e7f1cf2814c7e0d5ac2ddcb5c17b3c00114cedf8189c7b84438547687678`):

- `[V]` **Kernel IPsec + `tfa9873` hardware Receiver earpiece mode:**
  Added `XFRM_USER`, `INET_ESP`, `INET6_ESP`, `INET{,6}_XFRM_TUNNEL`, `NET_KEY`,
  and `CRYPTO_NULL` to `device/asteroids/kernel.config` (`modprobe -a xfrm_user
  esp4 esp6` verified). Extended `sound/soc/codecs/tfa9873.c` with `Amp Switch`
  and `Amp Mode` (`Speaker` / `Receiver`, applying `tfa98xx.cnt` profile records
  with `DCA=0` boost off in `Receiver` mode; `checkpatch --strict` and `W=1`
  clean). Added `SectionDevice."Earpiece"` (`Left Amp Switch = 0`, `Right Amp
  Mode = Receiver`, `stream0.vol_ctrl0 = 2048` `-12 dB`) to UCM2 `HiFi.conf`;
  PipeWire exposes `HiFi (Mic, Speaker)` and `HiFi (Earpiece, Mic)` cleanly.
- `[V]` **Live VoLTE registration and audible calls (Vivacom BG `284-03`):**
  Built Catcrafts `imsd` (`640d26124885` + Omamobile PR #1529 patches + IPv4 IMS
  PDN/P-CSCF discovery support, `10/10` unit tests passing) and `omatel-agent`
  (`omamobile/omatel#21` with `OMATEL_CALL_PROFILE="HiFi (Earpiece, Mic)"`).
  Opt-in `omamobile-asteroids-ims-pdn.service` + `imsd.service` (gated behind
  `/etc/omamobile/ims.enable` and IPsec module check) brought up Vivacom's
  IPv4-only IMS PDN (`qmapmux0.1` alongside `qmapmux0.0` 5G data), discovered
  IPv4 P-CSCFs automatically via QMI WDS PCO, established `4` IPsec ESP SAs
  (`aes-cbc` + `hmac-sha-1-96`), logged `REGISTERED (fresh)` + `reg-event: our
  binding is active` with `<redacted>` PII, and placed live audible outgoing
  VoLTE calls to carrier IVR `123` (`PRECOND=1`, `CODECS=AMR-WB,PCMA`;
  `rx=254, rx_played=254, tx=274, tx_mic=257, late=0, qdrop=0`) through the top
  earpiece with bottom speaker silent and automatic restore to stereo speakers
  on hang-up. Incoming calls (`MT INVITE`) remain untested; emergency calls
  (`112`, `911`) are unsupported.
- `[V]` **Post-call safety invariants & `phone-smoke`:** All `107/107`
  non-`userdata` UFS partitions remained `ro=1`, `4/4` UFS NV hashes matched
  the pre-radio EFS snapshot byte-for-byte, `0` systemd units failed, and
  `tools/phone-smoke` passed all required checks.

## 2026-12-28: Phase 10 — Standalone Slot B boot (AVB footer + unplugged reboot, local §3.1 event) (`[V]`)

Full gated runbook, forensic MBNv7 A/B audit, and GPT sector record:
[SLOT-B-INSTALL-PLAN.md](SLOT-B-INSTALL-PLAN.md). Verified on
`7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #10`
(`out/asteroids/boot-v4-slotb-volte.img`, `96 MiB` AVB-footed, SHA-256
`ae86f6b4d7bc9be6f54f0828ee09dc724bf33c7fb399de0b8a936372eb9aeaa5`):

- `[V]` **Forensic MBNv7 A/B parity & ARB audit:** Verified all `19/19`
  Qualcomm MBNv7 low-level firmware partitions (`xbl` [`sw_id=0x35,0x36`],
  `xbl_config`, `multiimgoem`, `uefi`, `aop`, `aop_config`, `tz`, `hyp`, `abl`,
  `keymaster`, `devcfg`, `qupfw`, `uefisecapp`, `imagefv`, `shrm`, `cpucp`,
  `cpucp_dtb`, `featenabler`, `xbl_ramdump`) have byte-identical
  `common_metadata`, `qti_metadata`, and `oem_metadata`, anti-rollback index
  `0`, identical `QC_IMAGE_VERSION_STRING` (`BOOT.MXF.2.1-01955-LANAI-1.88923.7`,
  `TZ.XF.5.28.0`), identical `175 B` `vendor_boot_{a,b}` bootconfig, and
  `vbmeta_{a,b}` `rollback_idx=0`.
- `[V]` **AVB hash footer & Stage 1 bootconfig forwarding:** Stock `vbmeta_b`
  chains `boot` (Rollback Index Location `3`), so unlocked Qualcomm ABL
  requires a 96 MiB (`100,663,296 B`) `AVBf` hash footer (`SHA256_RSA4096`,
  `rollback_index=1775347200`, matching `bin/omamobile`'s `AVB_FOOTERS`) on
  `boot_b` without touching `vbmeta_b`. Stage 1 enables `CONFIG_BOOT_CONFIG=y`
  (zero storage drivers) and forwards `androidboot.slot_suffix=_b` only (never
  `_a`) to Stage 2.
- `[V]` **Cold Slot B boot + GPT bit-54 marking (local §3.1 event) + unplugged
  standalone reboot:** After passing a non-destructive RAM dry-run (Gate S1),
  flashed **ONLY `boot_b`** (`sde40`), set Slot B active, and cold-booted
  standalone in `11 s` (Gate S2). Marked `boot_b` successful (`bit 54` ->
  `0x007f000000000000`, `priority 3, active yes, retry 7, successful yes,
  unbootable no`, entry-array CRC `0xb64cf54c -> 0x1f3768b1`, LBAs `1, 3,
  1048572, 1048575`, `8/8` sector backups verified) via `tools/mark-slot-b` on
  the owner's development handset (Gate S3; transparently disclosed as a local
  `CONTRIBUTING.md §3.1` event while `device/asteroids/device.conf` stays
  locked at `BOOT_METHOD=ram-only` pending maintainer §3.1 review). Unplugged
  USB and rebooted via **System → Reboot** (Gate S4): cold-booted standalone
  into Omarchy 4.5 + Hyprland (`initramfs` -> Arch `switch_root` in `2.61 s`),
  persisted `slot-successful:b = yes` / `retry 7`, kept `/dev/sda` & `/dev/sde`
  removed with ONLY `userdata` and `boot_b` writable (`106/106` other
  partitions `ro=1`), preserved `4/4` UFS NV hashes byte-for-byte, kept Slot A
  stock Android untouched, and passed all required checks in
  `tools/phone-smoke` (`boot (required) | ok [slot b]`, `storage guard
  (required) | ok`; `omamobile-asteroids-ims-pdn.service` timed out after
  `300 s` only because the SIM PIN was still locked on the fresh boot).
- `[V]` **Daily-driver cold-boot polish (`2026-12-28`, hands-free Slot B cold
  boot verified):**
  - **PMK8550 read-only RTC software offset (`asteroids-rtc` +
    `90-asteroids-rtc.rules` + `omamobile-asteroids-rtc-{restore.service,save.timer,save.service}`):**
    `rtc_pm8xxx.ko` (`CONFIG_RTC_HCTOSYS=y`) stepped the system clock back to
    `1970-08-11` when probing `rtc0`. Restoring `rtc0/since_epoch + offset`
    on `rtc0` `add` snaps wall time back to exact `2026-12-28` within `1 s`
    even offline without ever opening/writing `/dev/rtc0`, while
    `omamobile-asteroids-rtc-save.timer` + shutdown `ExecStop` keep
    `/var/lib/omamobile/rtc-offset` synced after NTP.
  - **Cold-boot QMI UIM Primary GW provisioning (`asteroids-modem`):**
    On cold boots with read-only `rmtfs -r`, MPSS leaves the USIM application
    in `detected` without a `Primary GW` session until userspace binds it,
    causing `ModemManager` to latch `sim-missing`. Activating
    `--uim-change-provisioning-session="slot=<n>,activate=yes,session-type=primary-gw-provisioning,aid=..."`
    (scanning slots 1 and 2, never logging AID) in `asteroids-modem` before
    `ModemManager` starts fixed cold-boot cellular reliability (matching
    OnePlus 13 `dodge`).
  - **Non-blocking VoLTE startup (`asteroids-imsd-launch` +
    `10-asteroids-imsd.conf`):** Moved `ims-pdn-up.sh` out of `ExecStartPre`
    into `imsd.service`'s `Type=simple` main process, cleared pre-start
    `EnvironmentFile=` and unset stale `IMSD_IDLE`, and kept
    `omamobile-asteroids-ims-pdn.service` manual-only. Cold boot time dropped
    from `10m 45s` to **`13.0 s`** (`graphical.target` in `7.8 s`), `0` failed
    systemd units (`tools/phone-smoke`: `systemd units | ok | none failed`),
    and hands-free cold boot brought up Vivacom BG 5G (`96%`) + `imsd:
    REGISTERED (fresh)` (`4` ESP SAs) automatically with SIM PIN disabled.
  - **Earpiece volume tuning (`HiFi.conf`):** Because Nothing's `tfa98xx.cnt`
    `receiver` profile already disables DC-DC boost (`DCA=0`) and applies
    hardware receiver attenuation, raised `SectionDevice."Earpiece"`
    `stream0.vol_ctrl0` from `2048` (`-12 dB`) to `6144` (`-2.5 dB`, `+9.5 dB`)
    while keeping `Left Amp Switch = 0`, `Right Amp Mode = Receiver`, and
    PipeWire software volume underneath.

## 2026-12-28: Phase 11 — Suspend (`s2idle`) & Standby Power (`[V]`)

Full gated runbook and measured power logs: [SUSPEND-PLAN.md](SUSPEND-PLAN.md).
Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #10` (Slot B):

- `[V]` **Forced `s2idle` (`freeze`) & UFS `spm_lvl=5`:** Qualcomm PSCI
  advertises `deep`, so `/sys/power/mem_sleep` defaults to `[deep]`;
  `10-omamobile-sleep.conf` locks systemd to `SuspendState=freeze` /
  `MemorySleepMode=s2idle` with hibernation disabled. `pm_test=platform`
  uncovered UFS `ufshcd_uic_hibern8_exit: ret = 5` at `spm_lvl=3`;
  `80-asteroids-ufs-pm.rules` sets `spm_lvl=5` (Device PowerDown + Link OFF),
  eliminating the error and resuming UFS cleanly in `31.7 ms`.
- `[V]` **Power-key & RTC wake + multi-cycle `systemctl suspend` soak:**
  Passed `pm_test` (`freezer`, `devices`, `platform`), first real `12 s`
  `s2idle`, Power-key wake (`IRQ 145: pmic_pwrkey`; patched `omamobile-sleepd`
  to recognize `pmic_pwrkey` and light the lock screen), and 10+ consecutive
  `systemctl suspend` cycles with Wi-Fi 6 (`ath11k_ahb`, `23.1 ms`), 5G
  (`qmapmux0.0`, `22.2 ms`), VoLTE (`qmapmux0.1` + `imsd` + `4` ESP SAs via
  `omamobile-asteroids-ims-sleep` and `90-asteroids-imsd` NM dispatcher),
  ST54J NFC poll-pause hook (`omamobile-asteroids-nfc`), display, touch, and
  audio all recovering cleanly (`0` failed units, `4/4` UFS NV hashes `ro=1`
  unchanged). Noted upstream `modemmanager 1.24.2-2`
  `mm_iface_modem_count_bearers` abort on suspend with 2 multiplexed bearers
  (systemd auto-restarts MM cleanly and `90-asteroids-imsd` restores VoLTE).
- `[V]` **Measured unplugged standby battery drain (`qcom-battmgr-bat` +
  `qcom_stats`):**
  - Screen-off awake (30 s, Wi-Fi + 5G + VoLTE active): **`230.9 mA` (`958 mW`)**.
  - Unplugged real `s2idle` (63 s, `rc=0`, `IRQ 244`): **`81.2 mA` (`336 mW`)**
    (`d_cc = 1,421 μAh`, ~65% power drop, ~60 h / 2.5 days standby on 5,000 mAh),
    achieving **`99.5%` APSS** (`59.71 s / 60 s`) and **`98.3%` MPSS**
    (`61.93 s / 63 s`) sleep residency (`aosd`/`cxsd`/`ddr` stay `0` while
    `clk_ignore_unused`/`pd_ignore_unused` remain on cmdline).
  - Enabled `omamobile-sleep` auto-sleep toggle (`omamobile-sleepd`).

## 2026-12-29: Phase 12 — Deep SoC Sleep & Standby Optimization (`[V]`)

Verified on `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #12` (both RAM-booted
and flashed to Slot B; cold boot `11.53 s`, `5.90 s` to `graphical.target`, `0`
failed units, `4/4` UFS NV partitions `ro=1`):

- `[V]` **Unused clock/GDSC/regulator cleanup:** Dropped `clk_ignore_unused`,
  `pd_ignore_unused`, and `regulator_ignore_unused` from Stage 2 cmdline and
  built `CONFIG_SM_CAMCC_MILOS=y` + `CONFIG_SM_VIDEOCC_MILOS=y` in-kernel so
  `clk: Disabling unused clocks` and `PM: genpd: Disabling unused power
  domains` power down unused camera PLLs and video clocks/GDSCs at boot.
- `[V]` **Interconnect `sync_state`, live `ddr_stats`, and `MC0` sleep floor:**
  Disabled unbound `&crypto` (`crypto@1dfa000`) so all `12/12` interconnect
  providers reach `state_synced=1` (zero `INT_MAX` votes). Added `qcom,qmp =
  <&aoss_qmp>` to `sram@c3f0000` (matching stock DTB) to enable live
  `/sys/kernel/debug/qcom_stats/ddr_stats`. Added `bcm_mc0.sleep_floor = true`
  (`vote_y[QCOM_ICC_BUCKET_SLEEP] = 1`, matching SM8750 `dodge`) to prevent
  Qualcomm RPMh `PS_HOLD` hardware resets when the last DDR voter drops out
  during unplugged `s2idle` (3/3 clean unplugged wakes).
- `[V]` **ADSP Island sleep (`92.2%`), `WPSS` power-off (`100%`), and BT UART
  runtime PM:** Added `SYSTEM_SLEEP_PM_OPS(pm_runtime_force_suspend,
  pm_runtime_force_resume)` to `wcd9378-sdw`, `lpass-{rx,tx,va,wsa}-macro`,
  `soundwire/qcom`, and `pinctrl-milos-lpass-lpi`, moving `adsp` &
  `adsp_island` from `0%` (permanently held awake by audio macro clocks) to
  **`92.2%`** (`253.8 s / 275.3 s`, 50 wakeups). Added
  `omamobile-asteroids-wifi` (`systemd-sleep` unbind/bind of `17110040.wifi`)
  so `WPSS` powers off `100%` during `s2idle` and re-boots cleanly after thaw
  in ~`380 ms` once `pd-mapper`/`tqftpserv` are awake. Switched `890000.serial`
  (BT UART11) to `power/control="auto"` (verified BT power-on/scan and
  return to `suspended`, dropping its `qup1_core_master` vote).
- `[V]` **Measured unplugged deep-sleep standby (`275.3 s` / `4 min 35 s`,
  live 5G + VoLTE active):** `d_cc = 4,855 μAh` -> **`63.5 mA` (`246 mW` @
  `3.876 V` OCV, ~79 h / 3.3 days on 5,000 mAh)** — a **26.8% standby power
  reduction** vs Phase 11 (`336 mW` / `81.2 mA`), with `95.2%` APSS, `92.2%`
  ADSP/Island, `100%` WPSS off, `59.1%` MPSS, and `75.2%` DDR at `547 MHz`
  floor (`cxsd`/`aosd` stay `0` by design under the `MC0` sleep floor).

## Remaining gaps vs. Pixel 7 Pro (`cheetah`)

This port is **WIP** and not yet at Pixel 7 Pro parity. Open items:

1. `CONTRIBUTING.md §3.1` Qualcomm A/B GPT review + `device.conf` Slot B
   integration (unplugged standalone Slot B boot is verified on the owner's
   handset via `boot_b` AVB hash footer + local `tools/mark-slot-b`; repo
   `device.conf` remains locked at `BOOT_METHOD=ram-only` pending §3.1 review
   and `omamobile-asteroids-ims-pdn.service` SIM-locked boot-wait polish).
2. Incoming VoLTE call (`MT INVITE`) verification and emergency call support
   (outgoing VoLTE calls + hardware earpiece routing are verified; `imsd` IPv4
   support and `omatel#21` are pending upstream merge).
3. Cameras (CAMSS + main/telephoto/ultrawide/front sensors + `libcamera`).
4. GNSS / GPS (QMI LOC / GeoClue outdoor fix).
5. Full `CXSD`/`AOSD` entry without the `MC0` sleep floor (`s2idle` already
   runs at `63.5 mA` / `246 mW` with live 5G + VoLTE, `95.2%` APSS, `92.2%`
   ADSP/Island, `100%` WPSS off, and `clk_ignore_unused`/`pd_ignore_unused`
   dropped; `MC0` sleep floor is required to avoid RPMh `PS_HOLD` reset).
6. Optical UDFPS fingerprint unlock (`fprintd` / QSEE).
7. NFC physical tag tap verification (`neard` + `omamobile-nfc-open` are active
   and polling on `/org/neard/nfc0`).
8. USB-C role-switch and active charging limit control (telemetry only today).
9. Upstreaming clean per-subsystem kernel PRs to `omamobile/linux-omamobile`
   (`tools/kernel-pr-check` + human `Signed-off-by:`).
