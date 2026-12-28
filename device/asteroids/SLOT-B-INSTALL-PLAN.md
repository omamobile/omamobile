<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (asteroids): Slot B persistent install plan (Phase 6)

**Status (2026-12-28): Gates S0–S4 PASSED (`[V]`) on the owner's development handset — unplugged standalone cold boot from Slot B (`boot_b`) verified with Slot A stock Android untouched. Local GPT bit-54 marking is recorded below as a `CONTRIBUTING.md §3.1` event; `device/asteroids/device.conf` remains locked at `BOOT_METHOD=ram-only` (without `SLOT_B_MARK`) until maintainers review a `§3.1` entry.**

## Verified Gate Results (`2026-12-28`, `[V]`)

| Gate | Action & Evidence | Result |
| --- | --- | --- |
| **MBNv7 A/B Audit** | Read-only forensic check of all 19 Qualcomm MBNv7 firmware partitions in `~/android/reference/asteroids-full-gpt-backup/`: `19/19` identical `common_metadata`/`qti_metadata`/`oem_metadata` and anti-rollback index `0`; `vbmeta_{a,b}` `rollback_idx=0`; `vendor_boot_{a,b}` bootconfig identical (`175 B`). | **PASS** |
| **Gate S0 (Offline Build)** | Updated `tools/asteroids/stage1-init` (`CONFIG_BOOT_CONFIG=y` in Stage 1, zero storage drivers, forwards `androidboot.slot_suffix=_b` only — never `_a`) and `tools/asteroids/build-v4-desktop --modem-overlay --audio-overlay --slot-b` (`boot_b userdata` allowlist, `UFS_RW_LUNS=sde`, `omamobile-root`, `usb-recovery=no`, and 96 MiB `avbtool.py add_hash_footer` signed with AOSP `testkey_rsa4096.pem`, `rollback_index=1775347200`). Built `out/asteroids/boot-v4-slotb-volte.img` (`100,663,296 B`, SHA-256 `ae86f6b4d7bc9be6f54f0828ee09dc724bf33c7fb399de0b8a936372eb9aeaa5`). | **PASS** |
| **Gate S1 (RAM Dry-Run)** | Non-destructive `fastboot boot out/asteroids/boot-v4-slotb-volte.img` booted in `20 s`; `0` failed units; `/dev/sda` & `/dev/sde` deleted; `107/107` non-`userdata` partitions `ro=1` (Slot A `_a` suffix intentionally not forwarded). | **PASS** |
| **Gate S2 (Slot B Cold Boot)** | Flashed **ONLY `boot_b`** (`sde40`), set active Slot B, rebooted. First attempt without an AVB hash footer returned to Fastboot with `slot-unbootable:b: yes` because stock `vbmeta_b` chains `boot` (Rollback Index Location `3`). After appending the 96 MiB `AVBf` hash footer, Slot B cold-booted standalone in `11 s` with `androidboot.slot_suffix=_b`, `/dev/sda` & `/dev/sde` deleted, ONLY `sda13 (userdata)` and `sde40 (boot_b)` writable (`106/106` others `ro=1`), `4/4` UFS NV hashes unchanged, `0` failed units, and `tools/phone-smoke` passing `boot (required) | ok [slot b]` and `storage guard (required) | ok`. | **PASS** |
| **Gate S3 (GPT Bit 54, local §3.1 event)** | With explicit owner confirmation, ran `tools/mark-slot-b --device asteroids --write` against `sde` entry 39 (`boot_b`, LBAs `1, 3, 1048572, 1048575`): updated attributes to `0x007f000000000000` (`priority 3, active yes, retry 7, successful yes, unbootable no`), entry-array CRC `0xb64cf54c -> 0x1f3768b1`, `O_DIRECT` read-back verified, and `8/8` sector backups verified in `~/android/reference/asteroids/mark-slot-b-sde/SHA256SUMS`. | **PASS** |
| **Gate S4 (Unplugged Standalone Reboot)** | Unplugged USB cable and rebooted via **System → Reboot**: cold-booted standalone into Omarchy 4.5 + Hyprland (`initramfs` → Arch `switch_root` in `2.61 s`, brief dark kexec transition after the Nothing/Android splash). After re-plugging USB: `tools/mark-slot-b` confirmed `0x007f000000000000 (retry 7, successful yes)` persisted across reboot; `/dev/sda` & `/dev/sde` deleted; ONLY `userdata` and `boot_b` writable (`106/106` others `ro=1`); `4/4` UFS NV hashes unchanged byte-for-byte; `tools/phone-smoke` passed all required checks (`boot (required) | ok [slot b]`, `storage guard (required) | ok`, `root`, `kernel health`, `USB gadget`, `display`, `GPU`, `session`, `lock`, `touch`, `buttons`, `Wi-Fi`, `battery`, `sound cards`, `sensors`, `thermal`). Note: `omamobile-asteroids-ims-pdn.service` timed out after `300 s` only because the SIM PIN had not been entered yet on the fresh boot. | **PASS** |

> [!NOTE]
> **Disclosure (`CONTRIBUTING.md §3.1`):** Marking `boot_b` successful (`bit 54`) on Qualcomm A/B GPT LUN `sde` occurred on the owner's personal development handset before a `CONTRIBUTING.md §3.1` exception has been reviewed and merged. Stock Android remains untouched on Slot A (`fastboot --set-active=a` reachable via Volume Down + Power), full `106/106` partition + GPT backups and `8/8` `mark-slot-b` sector backups are archived off-repo, and `device/asteroids/device.conf` remains strictly `BOOT_METHOD=ram-only` (without `SLOT_B_MARK`) in this repository until maintainers review a `§3.1` entry.

## AVB Hash Footer Requirement on `boot_b` (`[V]`)

Stock `vbmeta_b` carries a Chain Partition descriptor for `boot` (Rollback Index
Location `3`). Even with the bootloader unlocked, Qualcomm ABL `01955-LANAI-1`
rejects a raw header-v4 `boot_b` image lacking an `AVBf` footer and immediately
marks `slot-unbootable:b: yes` without decrementing `slot-retry-count:b` or
starting the kernel. Appending a 96 MiB (`100,663,296` bytes) `AVBf` hash
footer (`avbtool.py add_hash_footer --partition_name boot --algorithm
SHA256_RSA4096 --rollback_index 1775347200`, matching `bin/omamobile`'s
`AVB_FOOTERS` mechanism) allows ABL to boot `boot_b` directly without modifying
`vbmeta_b`.

## Read-only MBNv7 A/B anti-rollback & firmware audit (`2026-12-28`, `[V]`)

Forensic inspection of `~/android/reference/asteroids-full-gpt-backup/` across
all 19 Qualcomm MBNv7 low-level firmware partitions (`xbl` [2 embedded MBNv7
segments `sw_id=0x35,0x36`], `xbl_config`, `multiimgoem`, `uefi`, `aop`,
`aop_config`, `tz`, `hyp`, `abl`, `keymaster`, `devcfg`, `qupfw`, `uefisecapp`,
`imagefv`, `shrm`, `cpucp`, `cpucp_dtb`, `featenabler`, `xbl_ramdump`) proved:

- **19/19 have byte-identical `common_metadata` (24 B), `qti_metadata` (224 B),
  and `oem_metadata` (224 B)** (`CM_eq=True, QM_eq=True, OM_eq=True`) with
  identical anti-rollback index (`0`) and identical `QC_IMAGE_VERSION_STRING`:
  - `xbl_a` == `xbl_b`: `BOOT.MXF.2.1-01955-LANAI-1.88923.7` (`HT_eq=True`, code identical)
  - `tz_a` == `tz_b`, `hyp_a` == `hyp_b`: `TZ.XF.5.28.0-00040-LANAIAAAAANAZT-1.133619.2` (`HT_eq=True`)
  - `uefi_a` == `uefi_b`: `BOOT.MXF.2.1-01955-LANAI-1.88923.2`
  - `aop_a` == `aop_b`: `AOP.HO.5.0-00787-LANAI_E-1.105766.3` (`HT_eq=True`)
  - `vbmeta_a` == `vbmeta_b`: `AVB0 v1.0 flags=0 rollback_idx=0`
  - `vendor_boot_a` == `vendor_boot_b` bootconfig: identical 175 bytes (no `kernel.*` overrides).
- Slot B (`C5.0-261106-1007`) is the previous Nothing OS 5.0 monthly build that
  ran on this handset prior to `C5.0-261209-1815` (Slot A); Virtual A/B set bit
  55 (`unbootable=1`) on `boot_b` only when `super` merged Slot A.
- **No bootloader, XBL, TZ, ABL, vbmeta, or modem partition is ever touched.**
  Only `boot_b` (`sde40`, 96 MiB) is flashed, and once Slot B boots cleanly,
  only GPT bit 54 (`successful`) on `boot_b` (entry 39 of `sde`) is set via
  `tools/mark-slot-b` across LBAs `1`, `3`, `1048572`, and `1048575`.

## Gated Slot B Bring-Up Runbook

- **Gate S0 (Offline, zero risk):** Build `out/asteroids/boot-v4-slotb-volte.img`
  with `CONFIG_BOOT_CONFIG=y` in Stage 1 (forwarding `androidboot.slot_suffix=_b`
  only, never `_a`), zero storage drivers in Stage 1, and Stage 2 allowlist
  `boot_b userdata` + `UFS_RW_LUNS=sde` + `omamobile-root` + `usb-recovery=no`.
  Verify image `< 96 MiB` and preserve `boot-v4-desktop-volte.img` untouched.
- **Gate S1 (RAM dry-run, attended, low risk):** With explicit owner approval,
  `reboot-to bootloader`, capture `fastboot getvar` slot flags, and RAM-boot
  `fastboot -s <serial> boot out/asteroids/boot-v4-slotb-volte.img`.
  - **Pass:** Boots cleanly into Omarchy 4.5 + Hyprland + 5G + VoLTE; because
    `current-slot` is still `a`, Stage 1 refuses to forward `_a` and every boot
    partition stays `ro=1`.
  - **Rollback:** Hold Power + Vol Down -> `fastboot boot out/asteroids/boot-v4-desktop-volte.img`.
- **Gate S2 (Flash `boot_b` ONLY + `--set-active=b`, attended, medium risk):**
  With explicit owner approval in Fastboot:
  1. `fastboot -s <serial> flash boot_b out/asteroids/boot-v4-slotb-volte.img`
  2. `fastboot -s <serial> --set-active=b`
  3. `fastboot -s <serial> reboot`
  - **Pass:** Cold-boots standalone into Omarchy from Slot B; `/proc/cmdline`
    contains `androidboot.slot_suffix=_b`; `/dev/sda` and `/dev/sde` whole-disk
    nodes removed; ONLY `userdata` (`sda13`) and `boot_b` (`sde40`) writable
    (`106/106` other partitions `ro=1`); `4/4` UFS NV hashes unchanged; `0`
    failed units; 120 Hz display, Wi-Fi, 5G, VoLTE (`imsd`), and audio working.
  - **Stop / Rollback:** If Slot B fails to reach SSH/Hyprland within 60 s, hold
    Volume Down + Power -> Fastboot -> `fastboot -s <serial> --set-active=a`
    (and optionally `fastboot -s <serial> flash boot_b ~/android/reference/asteroids-full-gpt-backup/boot_b.img`).
- **Gate S3 (Mark Slot B successful in `sde` GPT, attended, medium risk):**
  1. Dry-run read-only `tools/mark-slot-b --device asteroids` and verify entry 39
     (`boot_b`), LBAs `1, 3, 1048572, 1048575`, `active=1, unbootable=0,
     successful=0`, and CRC plan.
  2. With explicit owner confirmation, run `tools/mark-slot-b --device asteroids
     --write` (saves old+new sectors + `SHA256SUMS` to
     `~/android/reference/asteroids/mark-slot-b-sde/`, sets bit 54, verifies
     `O_DIRECT` read-back).
  - **Rollback:** `tools/mark-slot-b` `restore boot_b` or archived
    `sde-{primary,backup}-gpt.bin`.
- **Gate S4 (Unplugged standalone reboot proof, low risk):**
  Unplug USB cable -> tap System -> Reboot -> verify cold standalone boot into
  Omarchy 4.5 + Hyprland + 5G + VoLTE with no PC attached -> re-plug USB and
  verify `tools/phone-smoke` reports `boot (required) | ok` and `4/4` NV hashes
  unchanged.

`device/asteroids/device.conf` remains locked at `BOOT_METHOD=ram-only`,
`BOOT_IMAGES=""`, and `UFS_RW=""` until every prerequisite below is satisfied
and human-approved.

## Verified `sde` GPT layout (`[V]`)

Read-only inspection of `~/android/reference/asteroids-full-gpt-backup/sde-{primary,backup}-gpt.bin`
(4096-byte logical/physical sectors, `num_entries=96`, `entry_size=128`, verified
CRC32 `0xa472949a`):

- **LUN:** `sde` (holds all slotted boot and firmware partitions; `userdata`
  lives on `sda`).
- **Sectors for `tools/mark-slot-b` (`CONTRIBUTING.md §3.1`):**
  - Primary GPT header: **LBA `1`**
  - Entry 39 (`boot_b`) primary entry sector: **LBA `3`** (`ent_lba=2`, entry
    39 at byte offset `4992` -> sector `+1`)
  - Entry 39 (`boot_b`) backup entry sector: **LBA `1048572`** (`ent_lba=1048571`
    + sector `+1`)
  - Backup GPT header: **LBA `1048575`**
- **Future descriptor key (only after §3.1 review):**
  ```sh
  UFS_RW_LUNS="sde"
  SLOT_B_MARK="sde boot_b 1 3 1048572 1048575"
  ```
- **Observed attributes before Slot B install (`[V]`):**
  - `boot_a` (entry 10): `0x0077000000000000` (`prio=3 active=1 retry=6 succ=1 unbootable=0`)
  - `boot_b` (entry 39): `0x00f3000000000000` (`prio=3 active=0 retry=6 succ=1 unbootable=1`)
  - `dtbo_b` (entry 43), `vendor_boot_b` (entry 50), `init_boot_b` (entry 54):
    `0x00fb000000000000` (`unbootable=1`, bit 55 set).
- **Expected `boot_b` attributes after Slot B install + `fastboot --set-active=b` +
  `tools/mark-slot-b --device asteroids --write`:**
  - Setting active clears `unbootable` and `successful`; `mark-slot-b` sets bit
    54 (`successful=1`) on entry 39 and recomputes the entry-array CRC and both
    header CRCs across LBAs `1`, `3`, `1048572`, and `1048575` only.
- **Rollback for GPT corruption:** `tools/mark-slot-b` saves all four old and
  new sectors with `SHA256SUMS` in `~/android/reference/asteroids/mark-slot-b-sde/`
  before writing and supports `restore boot_b`. Raw primary and backup GPT
  headers for `sde` are also archived in
  `~/android/reference/asteroids-full-gpt-backup/sde-{primary,backup}-gpt.bin`.
  Stock Android remains untouched on Slot A (`fastboot -s "$FASTBOOT_SERIAL"
  --set-active=a`, reachable via hardware buttons Volume Down + Power from
  powered-off state).

## Prerequisites before unlocking Slot B

1. **Off-PC backup copy:** Copy the verified read-only backups to external
   storage off this host:
   - `~/android/reference/asteroids-nv-backup/` (`807 MiB`, 14/14 SHA-256)
   - `~/android/reference/asteroids-full-gpt-backup/` (`3.7 GiB`, 106/106 SHA-256)
   - `~/android/reference/asteroids-stock/vendor_a.img` (`1.7 GiB`, EROFS)
2. **Slot B firmware parity (`C5.0-261209-1815`):** Phase 5 SHA-256 hashing
   proved **30 of 34 A/B partition pairs differ** between Slot A and Slot B
   (`xbl`, `xbl_config`, `abl`, `tz`, `hyp`, `uefi`, `aop`, `cpucp`,
   `keymaster`, `pvmfw`, `shrm`, `modem`, `boot`, `vendor_boot`, `init_boot`,
   `dtbo`, etc.) and Slot B carries `unbootable=1`. Never run
   `fastboot --set-active=b` or flash `boot_b` until Slot B carries matching
   `C5.0-261209-1815` firmware (safest path: sideload the official matching
   Nothing Full OTA in stock Android/Recovery so the OEM updater populates
   Slot B cleanly), then re-verify A/B parity read-only from RAM Linux.
3. **Refresh NV backup & review §3.1 entry:** After any stock Android boot
   (including OTA sideloading), re-run `tools/nv-backup -d asteroids` per
   `CONTRIBUTING.md §3.3`, review and add the `asteroids` Qualcomm A/B GPT
   exception to `CONTRIBUTING.md §3.1`, and verify `device/asteroids/chainload/`
   under `BOOT_METHOD=qcom-abl` (`tools/dodge-chain`) with `fastboot boot`
   before writing `boot_b` or `userdata`.

## Offline firmware extraction (`[V]`)

`tools/extract-vendor-firmware -d asteroids <SOURCE> -o <OUTDIR>` extracts and
validates all verified M2B firmware (Adreno 810 GPU/GMU/ZAP, ADSP + ADSP DTB,
WPSS + WCN6750 Wi-Fi 6 board/regdb, and WCN6750 Bluetooth 5.4 rampatch/NVM)
directly from the owner's `modem_a.img`, `bluetooth_a.img`, and `vendor_a.img`
without mounting any partition image and without committing proprietary blobs.
