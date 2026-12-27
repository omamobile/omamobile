<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (asteroids): Slot B persistent install plan (Phase 6)

**Status (2026-12-27): BLOCKED ON PREREQUISITES (no Slot B write performed).**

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
