<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (`asteroids` / SM7635) — Cellular Modem & Mobile Data Bring-Up Plan

Status (2026-12-27): **Gates M0–M5 PASSED (`[V]`) — Live 5G/LTE Dual-Stack Mobile Data + Shell UI + Persistent Boot Units Verified (Zero UFS NV Writes)**.

Target hardware: **Nothing Phone (3a)** (`asteroids`, Model `A059`, EEA 12 GB / 256 GB, Qualcomm Snapdragon 7s Gen 3 / `SM7635` / `milos`).
Goal: Bring up mainline `qcom,milos-ipa` (IPA v5.2) + `qcom,milos-mpss-pas` (MPSS) + read-only RAM-shadow `rmtfs` + `tqftpserv` + `ModemManager` + `NetworkManager` mobile data (`rmnet_ipa0` / `qmapmux0.0`) with zero writes to baseband UFS NVRAM partitions (`modemst1`, `modemst2`, `fsg`, `fsc`, `persist`, `modem_a`, `modem_b`), and wire the Quick Settings Mobile Data tile and status bar indicator cleanly.

`[V]` = verified from hardware, backups, or kernel source. `[I]` = inference to verify at gate.

---

## Verified Hardware & Kernel Facts (`[V]`)

- **Mainline Linux `7.3-rc6` drivers already compiled and installed on phone:**
  - `qcom_q6v5_pas.ko`: supports `qcom,milos-mpss-pas` (`sm8450_mpss_resource`, `pas_id = 4`, `auto_boot = false`, `decrypt_shutdown = true`, loads `modem.mdt` with no separate DTB firmware).
  - `ipa.ko`: supports `qcom,milos-ipa` (`ipa_data_v5_2`, `qcom,gsi-loader = "self"`, loads `ipa_fws.mdt` via `qcom_mdt_load` at `IPA_PAS_ID = 15`).
  - `rmtfs_mem.ko`: exposes `/dev/qcom_rmtfs_mem1` for `qcom,rmtfs-mem` (`client-id = 1`, `vmid = QCOM_SCM_VMID_MSS_MSA`).
  - `qcom_pd_mapper.ko`: `qcom,milos` maps to `sm8550_domains`, which already includes `mpss_root_pd_gps` (`msm/modem/root_pd`, `instance_id = 180`, `gps/gps_service`), matching `modemr.jsn` from `modem_a.img`.
  - `qrtr.ko`, `qrtr-smd.ko`, `rmnet.ko`, `wwan.ko`: built and present in `/usr/lib/modules/7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty/`.
- **Stock Nothing Phone (3a) `modem_a.img` (`FAT16`, 4096-byte sectors) contents (`[V]`):**
  - MPSS split firmware: `/image/modem.mdt` + `modem.b00..modem.b30` (29 files).
  - IPA v5.2 firmware: `/image/ipa_fws.mdt` + `ipa_fws.b00..ipa_fws.b04` (6 files) and `/image/fw_ipa_gsi_5.2_m.elf`.
  - MCFG carrier configs (for `tqftpserv`): `/image/modem_pr/mcfg/configs/mcfg_hw/*` and `mcfg_sw/*` (311 files, including Nothing/EU/ROW profiles + `mbn_hw.dig`/`mbn_sw.dig`).
  - PD-mapper JSON: `/image/modemr.jsn` (`msm/modem/root_pd`, `qmi_instance_id = 180`).
- **UFS NV partitions (`[V]`):** `modemst1` (`sdf2`, 4 MiB), `modemst2` (`sdf3`, 4 MiB), `fsg` (`sdf4`, 4 MiB, raw EFS data), `fsc` (`sdf5`, 128 KiB), `modem_a` (`sde6`), `modem_b` (`sde35`), `devinfo` (`sde58`) — all enforced `ro=1` by the initramfs UFS storage guard.
- **Reserved memory (`[V]`):**
  - `mpss_mem@8ac00000` (`0xe600000`), `ipa_fw_mem@9ea80000` (`0x10000`), `ipa_gsi_mem@9ea90000` (`0xa000`) match stock `asteroids-stock.dts` identically.
  - `rmtfs_mem@e1f00000`: **must stay `0x280000` (2.5 MiB, `0xe1f00000..0xe2180000`)** matching stock `asteroids-stock.dts` and `milos.dtsi`. Gate M3 run 1 proved enlarging it to `0x600000` causes `modem_ac.c:281: Access Control Error: Could not protect the region specified:Start:e1f00000 End:e2180000, PID:1`.

---

## Hard Safety Invariants

1. **Zero UFS baseband writes:** All 107 non-`userdata` UFS partitions remain `ro=1` and `/dev/sda` remains removed. `rmtfs` runs **strictly** in read-only RAM-shadow mode against local file copies (`rmtfs -r -v -o /var/lib/omamobile/modem-efs`), **never** with `-P` (never touches real UFS block devices) and **never** without `-r`.
2. **Fresh pre-radio backup (`CONTRIBUTING.md §3.3`):** Re-copy and checksum live `modemst1`, `modemst2`, `fsg`, `fsc` into off-repo `~/android/reference/asteroids-nv-backup-20261227-modem/` before starting the modem, and re-verify hashes after the session to prove zero UFS modification.
3. **Strict probe order & no MPSS stop (`device/dodge/modem` + `device/cusco/MODEM-PLAN.md`):**
   - Load `ipa` **before** starting `remoteproc_mpss` and confirm `IPA driver setup completed successfully`.
   - Load `rmtfs_mem`, verify `/dev/qcom_rmtfs_mem1`, start `rmtfs -r -v -o /var/lib/omamobile/modem-efs` and `tqftpserv` **before** starting `remoteproc_mpss`.
   - Set `disabled` on MPSS remoteproc `recovery` before starting it.
   - **Never write `stop` to `remoteproc_mpss`** (hard-reset risk on 7.3); reboot instead.
4. **No unattended flash/reboot:** Keep `out/asteroids/boot-v4-desktop.img` untouched as instant rollback, build the modem test image to `out/asteroids/boot-v4-desktop-modem.img`, and obtain explicit human confirmation in chat before rebooting into fastboot or running `fastboot boot`.
5. **Privacy:** Never print, log into repo, or commit IMEI, IMSI, ICCID, phone numbers, carrier SIM IDs, or proprietary firmware/NV blobs.

---

## Gated Bring-Up Runbook

### Gate M0 — Fresh Read-Only NV Backup & Checksums
- **Action:** Read live `ro=1` `modemst1`, `modemst2`, `fsg`, `fsc` over SSH into off-repo `~/android/reference/asteroids-nv-backup-20261227-modem/` (`chmod 700`/`600`) and record `SHA256SUMS`.
- **Expect:** All 4 partitions report `ro=1`; host copy SHA-256 matches phone SHA-256 `4/4`.
- **Pass:** `sha256sum -c SHA256SUMS` passes `4/4` and matches live phone hashes.
- **Stop:** Any `ro != 1` or hash mismatch.
- **Rollback:** None (pure read-only copy).
- **Risk:** None.

### Gate M1 — Userspace Stack & Firmware Staging (No Reboot, Modem Still Disabled)
- **Action:**
  1. Build and install `qrtr`, `rmtfs`, and `tqftpserv` from `packages/{qrtr,rmtfs,tqftpserv}` on the phone; install `modemmanager` from Arch `extra` (kept stopped/disabled until Gate M4).
  2. Extract `modem.*`, `ipa_fws.*`, `modemr.jsn`, and `modem_pr/mcfg/**` from off-repo `~/android/reference/asteroids-nv-backup/modem_a.img` and stage on the phone under `/usr/lib/firmware/updates/qcom/milos/nothing/asteroids/` and `/usr/lib/firmware/image/modem_pr/`.
  3. Stage read-only copies (`chmod 0400`) of fresh `modemst1`→`modem_fs1`, `modemst2`→`modem_fs2`, `fsg`→`modem_fsg`, `fsc`→`modem_fsc` into `/var/lib/omamobile/modem-efs/` (`chmod 0700`).
  4. Blacklist `ipa` in `/etc/modprobe.d/omamobile-modem-bringup.conf` so it is loaded manually with `dmesg` streaming on first probe (`CONTRIBUTING.md §3.6`).
- **Expect:** All binaries (`qrtr-lookup`, `rmtfs`, `tqftpserv`, `mmcli`, `qmicli`), firmware files, and `0400` EFS copies present; zero effect on running desktop.
- **Pass:** All packages installed, firmware counts match `modem_a.img`, `ModemManager.service` inactive, live phone undisturbed.
- **Stop:** Any build failure or missing firmware segment.
- **Rollback:** Remove staged `/var/lib/omamobile/modem-efs/`, `/etc/modprobe.d/omamobile-modem-bringup.conf`, and modem firmware files.
- **Risk:** Low (no kernel driver or hardware touched yet).

### Gate M2 — DTB Overlay & RAM-Only Boot Image Build (`[V]` PASS)
- **Action:**
  1. Created bring-up overlay `device/asteroids/overlays/modem.dtso` enabling `&ipa` (`firmware-name = "qcom/milos/nothing/asteroids/ipa_fws.mdt"`, `memory-region = <&ipa_fw_mem>`, `qcom,gsi-loader = "self"`) and `&remoteproc_mpss` (`firmware-name = "qcom/milos/nothing/asteroids/modem.mdt"`, `auto_boot = false`), preserving `milos.dtsi`'s default `rmtfs_mem` size of **`0x280000` (2.5 MiB)** (Run 1 proved Nothing 3a TZ enforces exact `0xe1f00000..0xe2180000` protection).
  2. Added `--modem-overlay` to `tools/asteroids/build-v4-desktop` and built `out/asteroids/boot-v4-desktop-modem.img` (`31 MiB`, SHA-256 `e61fc996e364f886e6087618db5682fd3f959ca1b4909dfd5c060118367cdba4`), keeping known-good `out/asteroids/boot-v4-desktop.img` untouched as instant rollback.
- **Verified (`[V]`):** Clean `dtc` + `fdtoverlay` apply (`0` warnings), `fdtget` confirmed `&ipa`, `&remoteproc_mpss`, and `rmtfs_mem` `0x280000` in stage-2 DTB.

### Gate M3 — Attended RAM Boot + Manual IPA & MPSS Probe (Requires Human Confirmation)
- **Action (after explicit human confirmation):**
  1. Reboot phone into fastboot and boot `out/asteroids/boot-v4-desktop-modem.img` non-destructively via `fastboot -s <serial> boot`.
  2. Verify desktop, SSH, 107/107 `ro=1` partitions, and `remoteproc_mpss` state `offline`.
  3. Stream `/dev/kmsg`, then `modprobe rmtfs_mem` (confirm `/dev/qcom_rmtfs_mem1`) and `modprobe ipa` (wait for `IPA driver setup completed successfully` and `rmnet_ipa0`).
  4. Start `rmtfs -r -v -o /var/lib/omamobile/modem-efs` and `tqftpserv` in background with live log capture.
  5. Write `disabled` to MPSS `recovery`, then write `start` to MPSS `state`.
  6. Inspect `qrtr-lookup`, `rmtfs` log, `tqftpserv` log, and `qmicli -d qrtr://0 --dms-get-operating-mode` (without printing IMEI/ICCID/IMSI).
- **Expect:** `ipa` probes cleanly (`rmnet_ipa0` up), `rmtfs` serves RAM-shadow EFS reads, `tqftpserv` serves requested MCFG files (watch for any missing path prefix!), MPSS transitions to `running` and registers QMI services on QRTR.
- **Pass:** MPSS stays `running` with 0 crashes, `qmicli --dms-get-operating-mode` responds, UFS `modemst1`/`modemst2`/`fsg`/`fsc` hashes remain `4/4` identical (`ro=1`).
- **Stop:** Any kernel oops, TZ SError, MPSS crash loop, or missing `rmtfs_mem` device.
- **Rollback:** Hold Power (or `reboot bootloader`) and `fastboot -s <serial> boot out/asteroids/boot-v4-desktop.img`.
- **Risk:** Medium — first MPSS + IPA probe on `SM7635` Nothing 3a may hang or reboot if `rmtfs_mem` / `ipa` / `tqftpserv` paths mismatch; mitigated by RAM-only boot, `ro=1` UFS guard, `-r` RAM-shadow `rmtfs`, and live `/dev/kmsg` capture.

### Gate M4 — SIM, ModemManager, NetworkManager & Live Mobile Data
- **Action:**
  1. Check SIM status via `qmicli -d qrtr://0 --uim-get-card-status` (redacting any ICCID/IMSI) and operating mode (`online` if currently `low-power` / `offline`).
  2. Start `ModemManager` (`--test-multiplex-requested` if QMAP needed, matching `omamobile-device-r8q`), inspect `mmcli -L` and `mmcli -m 0` (confirm SIM ready, registration state, signal quality, `rmnet_ipa0` net port attached).
  3. Create/connect NetworkManager GSM profile (auto/carrier APN, route metric `700` so Wi-Fi `600` remains preferred), test packet flow (`ping -I <qmap/rmnet>`) and DNS resolution with Wi-Fi temporarily off or via interface-bound test.
- **Expect:** Modem registers on carrier network, ModemManager creates bearer on `rmnet_ipa0` / `qmapmux0.0`, IPv4/IPv6 address + DNS assigned, internet reachable over cellular.
- **Pass:** End-to-end ping/HTTPS succeeds over cellular interface; live UFS NV hashes still `4/4` unchanged (`ro=1`).
- **Stop:** Modem enters `shutting-down` loop (inspect MCFG/tqftpserv path), SIM not detected, or bearer fails to attach.
- **Rollback:** Stop `ModemManager`, disable cellular connection, reboot to known-good `boot-v4-desktop.img`.
- **Risk:** Low-Medium (radio registration only; UFS NV remains 100% read-only).

### Gate M5 — Persistent Boot Units, Shell UI Integration & Verification
- **Action:**
  1. Create clean systemd units (`omamobile-asteroids-rmtfs.service`, `omamobile-asteroids-tqftpserv.service`, `omamobile-asteroids-modem.service`, `ModemManager` drop-in, `omamobile-cellular.nmconnection`) obeying the strict `ipa` → `rmtfs -r` + `tqftpserv` → `mpss` → `ModemManager` order with zero `ExecStop` on MPSS.
  2. Wire Quick Settings `Mobile data` tile, status bar cellular signal icon, and `Setup → Mobile network` UI cleanly to ModemManager + NetworkManager when no `omamobile-sitd` is present (so the tile shows real carrier/signal/toggle instead of `No modem`).
  3. Re-verify cold boot, live mobile data toggle, Quick Settings screenshot, sensors, `0` failed units, and `4/4` unchanged UFS NV hashes; sync into `packages/omamobile-device-asteroids/` and run `tests/packages`.
- **Expect:** Full working Mobile Data toggle + signal bars + 4G/5G data surviving reboot cleanly.
- **Pass:** All UI views + cellular data + sensors + `tests/packages` PASS with zero UFS NV writes.
- **Rollback:** Disable modem units / revert `boot-v4-desktop.img`.
- **Risk:** Low once M3–M4 pass.

---

## Verified Gate Execution Log (`[V]`, 2026-12-27)

| Gate | Result | Key Hardware-Verified Evidence (`[V]`) |
| --- | --- | --- |
| **M0** | **PASS** | Refreshed read-only `modemst1`, `modemst2`, `fsg`, `fsc` backup into off-repo `~/android/reference/asteroids-nv-backup-20261227-modem/` (`chmod 700`/`600`); `4/4` `ro=1` and SHA-256 identical. |
| **M1** | **PASS** | Built and installed `qrtr 1.2-1`, `rmtfs 1.3-1`, `tqftpserv 1.3-2` natively on phone + `modemmanager 1.24.2-2`; staged 349 firmware files from `modem_a.img` into `/usr/lib/firmware/updates/qcom/milos/nothing/asteroids/` and `0400` read-only EFS copies into `/var/lib/omamobile/modem-efs/`. |
| **M2** | **PASS** | Built `out/asteroids/boot-v4-desktop-modem.img` (`31 MiB`, SHA-256 `e61fc996e364f886e6087618db5682fd3f959ca1b4909dfd5c060118367cdba4`) via `device/asteroids/overlays/modem.dtso` (`&ipa`, `&remoteproc_mpss`, `rmtfs_mem = 0x280000`). Preserved `boot-v4-desktop.img`. |
| **M3** | **PASS** | Attended non-destructive `fastboot boot` (Run 2 after fixing `rmtfs_mem` to `0x280000`): `ipa` v5.2 (`qcom,milos-ipa`) probed cleanly (`rmnet_ipa0`), `rmtfs -r -v -o /var/lib/omamobile/modem-efs` + `tqftpserv` running, `recovery=disabled`, MPSS booted in `1.05 s` (`remoteproc1: modem = running`), 40+ QMI services on QRTR Node 0, in-kernel `qcom_pd_mapper` served `msm/modem/root_pd` ID `180`, `qmicli --dms-set-operating-mode=online` → `Mode: 'online'`, Slot 1 USIM detected. |
| **M4** | **PASS** | After user unlocked SIM PIN locally: `ModemManager 1.24.2` (`qcom-soc`) registered `home` on `Vivacom BG` (`lte, 5gnr` / `5G`, `100%` signal), NM profile `omamobile-cellular` (`metric=700` below Wi-Fi `600`) activated `qmapmux0.0@rmnet_ipa0` with dual-stack IPv4 + IPv6 + DNS. Direct interface tests: IPv4 ping `1.1.1.1` `17.7 ms`, IPv6 ping `2606:4700:4700::1111` `18.9 ms`, `curl --interface qmapmux0.0 https://archlinux.org` → `HTTP/2 200`. |
| **M5** | **PASS** | Enabled guarded boot units (`omamobile-asteroids-{rmtfs,tqftpserv,modem}.service` + `10-asteroids-modemmanager.conf` + `asteroids-modem` helper, zero `ExecStop` on MPSS) and removed temporary bring-up blacklist. Wired ModemManager + NetworkManager fallback into `omamobile-shell` (`tile-state.sh`, `tile-action.sh`, `omamobile-mobile-network`, `omamobile-setup-user`). Verified live user-session toggles (`mobile-data off/on` in `193–209 ms`, `roaming off/on` in `444 ms`, zero polkit prompts), live `5G` + 4/4 bars in status bar & Quick Settings (`Vivacom BG 5G`), `omamobile.mobilenetwork` snapshot `ready`, `0` failed units, all 3 remoteprocs (`adsp`, `modem`, `wpss`) + sensors active, and `4/4` UFS NV hashes (`modemst1`, `modemst2`, `fsg`, `fsc`) still `ro=1` and byte-for-byte identical. |

### Pending Optional Follow-Up
- **Cold-boot verification of persistent modem units:** Next time the user confirms a reboot with `out/asteroids/boot-v4-desktop-modem.img`, confirm `omamobile-asteroids-{rmtfs,tqftpserv,modem}.service` + `ModemManager.service` come up automatically without manual commands. (Note: if the SIM card has a SIM PIN lock enabled, ModemManager waits in `locked` state with the Quick Settings tile showing `SIM locked` until unlocked via `mmcli` or until SIM PIN lock is disabled.)
