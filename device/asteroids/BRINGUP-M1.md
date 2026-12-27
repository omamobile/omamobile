<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (asteroids): RAM-only first light (M1)

**Status (2026-12-27):** Gates 1A, 1B, 1C, **Phase 4 (M1 RAM-only first
light)**, **Phase 5 read-only backups (`tools/nv-backup` 14/14 + full 106/106
non-`userdata`/non-`super` GPT backup + raw GPT headers)**, and **Milestone 2
RAM hardware bring-up (M2A + M2B: 120 Hz Visionox RM69220 DRM/KMS, Adreno 810
GPU + GMU v5.1.32, FocalTech SPI touch, 36 AW20036 Glyph LEDs, ADSP
battery/charging, WCN6750 Wi-Fi 6, and WCN6750 Bluetooth 5.4)** have all
**PASSED** simultaneously from RAM (`out/asteroids/boot-v4-chain.img`) with
`remoteproc_mpss` disabled and all UFS partitions enforced read-only (`ro=1`).
No partition has been flashed; stock Android remains untouched on Slot A.

This descriptor remains locked to `BOOT_METHOD=ram-only`, `BOOT_IMAGES=""`, and
`UFS_RW=""` because Phase 5 read-only A/B hashing found **30/34 A/B firmware
partitions differ** between Slot A and Slot B and Slot B carries GPT bit 55
(`unbootable=1`). Never run `fastboot flash`, `fastboot erase`,
`fastboot --set-active`, `fastboot flashing lock`, `bin/omamobile flash`, or
`bin/omamobile push` until Slot B firmware parity and a `CONTRIBUTING.md §3.1`
Qualcomm A/B GPT slot-marking entry are complete and human-approved.

## Gated bring-up runbook

Every hardware command below requires explicit human approval immediately prior
to execution. Pin `FASTBOOT_SERIAL` from `fastboot devices` for all fastboot
commands (never commit the serial).

### Gate 1A — Read-only ADB stock capture (**PASSED 2026-12-27**)

- **Expect / Pass:** `adb devices` identifies `A059` / `AsteroidsEEA`;
  `DEVICE=asteroids bin/omamobile capture asteroids-stock` saves `getprop.txt`,
  `partitions-by-name.txt`, `proc.txt`, and `vendor-modules.txt` strictly under
  `~/android/reference/asteroids-stock/`. Verified `C5.0-261209-1815`, 12 GB
  RAM, 6-LUN UFS layout, `dtb_idx=12`, `dtbo_idx=54`, bootloader locked.
- **Stop / Rollback / Risk:** Strictly read-only; zero writes.

### Gate 1B — Fastboot getvar audit and Slot A/B bootloader parity (**CAPTURED 2026-12-27**)

- **Observed `[V]`:** `product: pineapple`, `variant: SM_ UFS`,
  `version-bootloader: 01955-LANAI-1`, `unlocked: no`, `current-slot: a`
  (`successful: yes`, `unbootable: no`, `retry: 6`), slot `b`
  (`successful: yes`, **`unbootable: yes`**, `retry: 6`). Exact partition sizes
  confirmed (`boot_a/b` 96 MiB, `vendor_boot_a/b` 96 MiB, `init_boot_a/b` 8 MiB,
  `dtbo_a/b` 24 MiB, `userdata` ~224.84 GiB `f2fs`).
- **Implication:** Safe to proceed to Gate 1C (unlock) and Phase 4/5 **RAM-only**
  (`fastboot boot`) on Slot A without touching Slot B. **Hold Phase 6 (Slot B
  install)** until A/B firmware parity is confirmed (via Phase 5 read-only
  checksums or double-sideloading the matching stock Full OTA).

### Gate 1C — Hardware recovery escape and bootloader unlock (**PASSED 2026-12-27**)

- **Observed `[V]`:** `fastboot flashing unlock` succeeded, stock Android on
  Slot A booted cleanly after the wipe, USB Debugging was re-authorized on
  direct port `3-1`, and read-only `getprop` confirmed
  `ro.boot.flash.locked=0`, `ro.boot.vbmeta.device_state=unlocked`,
  `ro.boot.verifiedbootstate=orange`, `ro.boot.slot_suffix=_a`. Hardware
  forced-restart (Power hold) recovered from a paused boot splash cleanly.

### Gate 4 — Non-destructive RAM boot (`fastboot boot`) (**PASSED 2026-12-27**)

- **Observed `[V]`:**
  - Header v2 `fastboot boot` hung in ABL `01955-LANAI-1`; switched to
    two-stage header-v4 kexec chainloader (`tools/asteroids/build-v4-chain` →
    `out/asteroids/boot-v4-chain.img`, SHA-256
    `c15e456ae77cab88038e603d22e6bbe3d2df50b87555f1594f183c4ef44e2731`).
  - Stage 1 (`7.3.0-rc6-asteroids-s1+`, zero storage drivers) patched ABL's
    live 13-bank (208-byte) `/memory/reg` into Stage 2's 256-byte placeholder
    and kexec'd Stage 2 (`--mem-min=0xa8000000`).
  - Stage 2 (`7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty`): 8/8 CPUs,
    `MemTotal: 11534884 kB`, USB `1d6b:0104` NCM (`172.16.42.1`) + ACM
    (`/dev/ttyACM0`) + Dropbear SSH, `simpledrm` `/dev/fb0` (`1080x2392`),
    `/dev/watchdog0` with >76 s uptime, `/sys/class/remoteproc` empty,
    `/dev/sda` whole-disk node removed, `sdb..sdf` and all 108/108 UFS
    partitions verified `ro=1`.
- **Command (human approves immediately prior):**
  ```sh
  fastboot -s "$FASTBOOT_SERIAL" boot out/asteroids/boot-v4-chain.img
  ```
- **Rollback:** Hold Power (proven in Gate 1C) to hard-reboot into untouched
  stock Android on Slot A. Zero UFS writes occurred.

### Gate 5 — Checksummed read-only backup of modem and calibration partitions (**PASSED ON-PC 2026-12-27; OFF-PC COPY PENDING**)

- **Observed `[V]` (5A):** `tools/nv-backup -d asteroids
  ~/android/reference/asteroids-nv-backup` copied and SHA-256-verified all 14
  `NV_PARTS` + `NV_BACKUP_EXTRA` partitions (`807 MiB`); local `sha256sum -c`
  and live `--check` passed `14/14 SAME`.
- **Observed `[V]` (5B):** Streamed all **106/106** non-`userdata`/non-`super`
  GPT partitions plus raw primary and backup 4096-byte GPT headers for
  `sdb..sdf` (`3.7 GiB`) into `~/android/reference/asteroids-full-gpt-backup/`
  with 100% phone-vs-host SHA-256 verification (`fail=0`, `sha256sum -c` OK).
- **Observed `[V]` (A/B parity audit):** Read-only SHA-256 across all 34 A/B
  pairs showed **4 MATCH, 30 DIFFER** (`xbl`, `xbl_config`, `abl`, `tz`, `hyp`,
  `uefi`, `aop`, `modem`, `boot`, `vendor_boot`, `init_boot`, `dtbo`, etc.) and
  `sde` GPT `boot_b` has `unbootable=1` (`0x00f3000000000000`).
- **Remaining before Phase 6:**
  1. Duplicate both backup directories to an external drive off-PC.
  2. Bring Slot B firmware into parity with Slot A (`C5.0-261209-1815`) and add
     a reviewed `CONTRIBUTING.md §3.1` Qualcomm A/B GPT slot-marking entry.
