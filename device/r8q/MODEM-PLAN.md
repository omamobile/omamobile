<!-- SPDX-License-Identifier: MIT -->

# Modem & Cellular — Samsung Galaxy S20 FE (r8q)

> **Note:** Runbooks below dated before 2026-12-03 used `tools/r8q-flash-recovery`, since removed; it is not the method. Until #1241 is settled, `recovery` is written only from Download Mode by the owner (see [PORT-PLAN.md](PORT-PLAN.md) Single-Slot Safety Checklist).

**Status:** **`[mdm-05]` HARDWARE + OPT-IN PACKAGE VERIFIED (2026-11-25).** On `7.3.0-rc6-omamobile-push1-g84e3a3589fc8-dirty`, aligning `r8q` SDX55M MHI channels with stock (`EFS 10/11`, `QMI1 16/17`, `IP_CTRL 18/19` DTR, `IP_HW0 100/101` + `ER4/ER5`) plus `mhi_pci_recovery_work()` `poll_work` rescheduling, `tqftpserv` `TQFTP_QRTR_VERSION=3` serving `modem_pr` (`549_7_0.mbn`, `mcfg_hw/sw`), `rmtfs -r`, and the `r8q-sahara` EFS listener on `/dev/wwan0sahara1` keeps `SDX55M` stable in `EE: MISSION MODE` with zero `remotefs_sahara.c:850` NOC resets. SIM `PIN1` unlock, `ModemManager` detection (`/org/freedesktop/ModemManager1/Modem/0`, `registered`, `lte`, `52%`), and LTE packet data over `mhi_hwip0` (`ping 1.1.1.1` `22.0 ms`, `mux-id=0,ep-type=pcie,ep-iface-number=4`) are all verified with NV/modem partitions `ro=1`. Packaged opt-in in `omamobile-device-r8q` `0.1.38` + `tqftpserv` `1.2-2` (`omamobile-r8q-modem-{sahara,efs}.service` unenabled). Rich history: §8, §9, §10, and the `[mdm-05]` live run at the end.
**Safety:** All NV/calibration partitions stay read-only (`ro=1`); `rmtfs -r` reads only, and EFS writeback handling stays in RAM/tmpfs; off-repo NV backup matches.
**Last Updated:** 2026-11-25

**Normal boot (2026-11-18): the modem reaches SBL, but the modem power-on
removes the SD card.** With the normal `recovery-modem.img` (kernel
`g70a925aeee09`, modem overlay), PCIe2 comes up and the SDX55 enumerates
(`0002:01:00.0 [17cb:0306]`); `mhi1` powers on and reports `Device already in
SBL`. When `mhi_pci_generic` binds, `mmc0: card 0001 removed` fires 0.3 s later,
the root goes `emergency_ro`, `wwan.ko` becomes unreadable and
`mhi_wwan_ctrl` cannot create `/dev/wwan*`. The stock DT explains it: `sdhc_2`
uses `cd-gpios = gpio77` (not AP2MDM 56/57), has no `vmmc-supply`, and `pcie2`
has no 3.3 V rail; the modem's power-on browns out the always-on 3.3 V rail.
The rescue image (no SD root) is the only working modem configuration. See
§12. The stable image was restored with heimdall; the SD card came back and the
root is read-write again.

---

## 1. Safety Rules (Mandatory)

0. **Dual-boot non-destructive constraint relaxed by the owner
   (2026-11-19):** the phone holds no data the owner needs, so
   LineageOS/Android partitions may be overwritten, formatted or removed
   when a bring-up step genuinely requires it — the dual-boot way back
   is a convenience now, not a constraint. **Exception, for a hardware
   reason, not a data reason:** the NV/calibration partitions stay
   read-only — `efs*`, `sec_efs`, `persist`, `modemst1/2`, `fsg`, `fsc`,
   `mdm1m9kefs1/2/3/c`, `mdmddr`, `param`, `steady`, `devinfo` hold the
   modem's IMEI and RF calibration, which cannot be regenerated; wiping
   them kills the radio permanently. `device.conf`'s `UFS_RW` stays
   `userdata`.
1. **Verify NV backup & read-only guard before any modem work (`AGENTS.md` §1):**
   - Device descriptor `device/r8q/device.conf` defines:
     - `NV_PARTS="efs sec_efs persist modemst1 modemst2 fsg fsc mdm1m9kefs1 mdm1m9kefs2 mdm1m9kefsc mdm1m9kefs3 mdmddr"` (commit `839eb96`)
     - `NV_BACKUP_EXTRA="param steady devinfo"`
   - Check storage guard on phone: `tools/phone-ssh 'r8q-preflight --json'` (expected `"ufs_guard":{"ok":true,"detail":"77 UFS partitions read-only"}`).
   - Verify off-repo backup with `-d r8q`:
     `tools/nv-backup -d r8q --check ~/omamobile-kernel/reference-r8q/nv-backup-20261117`
   - Take a fresh RO backup after any stock/LineageOS boot before touching Linux modem services.
2. **Never write NV partitions from Linux.** All NV partitions stay `ro=1`. Only `omamobile-modem`'s per-phone overlay on `userdata` (`/var/lib/omamobile/modem-nv-overlay`) may persist allowed modem writes once explicitly enabled.
3. **One change per boot & human approval required:** Ask the human before packing/flashing any new overlay onto `sda24` or rebooting.

---

## 2. Verified Hardware Topology (`live.dts` + Mainline Kernel)

SM8250 has no on-die `remoteproc_mpss`; stock `r8q` (`androidboot.baseband=mdm`) uses an **external Snapdragon X55M modem (`qcom,ext-sdx55m`) over PCIe2 + MHI**:

- **Root complex & PHY:** `&pcie2` (`pcie@1c10000`) and `&pcie2_phy` (`phy@1c16000`, `compatible = "qcom,sm8250-qmp-modem-pcie-phy"`), already defined (`disabled`) in `sm8250.dtsi`, matching upstream `sm8250-sony-xperia-edo.dtsi`:
  - `perst-gpios = <&tlmm 85 GPIO_ACTIVE_LOW>`, `wake-gpios = <&tlmm 87 GPIO_ACTIVE_HIGH>` (`clkreq` GPIO 86)
  - `pcie2_phy` supplies: `vdda-phy-supply = <&vreg_l5a_0p88>`, `vdda-pll-supply = <&vreg_l9a_1p2>`
- **Modem handshake GPIOs (stock `mdm0: qcom,mdm0` & `ap2mdm`/`mdm2ap`):**
  - `mdm2ap`: `tlmm` **GPIO 1** (`err_fatal`), **GPIO 3** (`status`)
  - `ap2mdm`: `tlmm` **GPIO 56** (`status`), **GPIO 57** (`err_fatal`), plus PMIC GPIO 7 (`ap2mdm_errfatal2`)
- **Kernel modules already built (`=m`) in `7.3.0-rc6-omamobile-push1-gf3a5609d121b`:**
  - `phy-qcom-qmp-pcie.ko`, `mhi.ko`, `mhi_pci_generic.ko`, `mhi_net.ko`, `mhi_wwan_ctrl.ko`, `mhi_wwan_mbim.ko`, `qrtr-mhi.ko`.
- **NV Backup & Firmware State (verified 2026-11-17):**
  - Full off-repo RO backup `~/omamobile-kernel/reference-r8q/nv-backup-20261117-full`: **15/15 `SAME`** on 2026-11-17 with `tools/nv-backup -d r8q --check` (the original 10, plus `mdm1m9kefs1/2/c/3` and `mdmddr`). This is the backup to check before and after every Stage 2 run.
  - The five external SDX55M UFS partitions are `sda4` (`mdm1m9kefs1`), `sda5` (`mdm1m9kefs2`), `sda6` (`mdm1m9kefsc`), `sdd4` (`mdm1m9kefs3`), `sdd2` (`mdmddr`), all `ro=1` and included in the backup above.
  - Firmware staged read-only from `/dev/sda20` (`modem`, VFAT, `ro=1`) into `/lib/firmware/qcom/sdx55m/` on the phone (and `qdsp6m.qdb` into `/lib/firmware/qcom/sdx55/`), with `sbl1.mbn` and `qdsp6sw.mbn` diffed against the source. The full image set is present (`apps`, `aop`, `acdb`, `apdp`, `devcfg`, `efs1/2/3`, `hyp`, `mdmddr`, `multi_image_qti`, `qdsp6sw`, `sbl1`, `sec`, `tz`, `xbl_cfg`).
  - The vendor loader's `sahara_map_arr` (observed in `lib64/libmdmimgload.so` on this device) gives the SDX55M image IDs: 6 apps, 8 qdsp6sw, 9/34 mdmddr, 16/17/20 mdm1m9kefs1/2/3, 21 sbl1, 23 aop, 25 tz, 33 hyp, 36 multi_image_qti, 38 xbl_cfg, 40 apdp, 41 devcfg, 42 sec. IDs 28/30/31/37 belong to that library's other platforms and are not staged.

---

## 3. Phased Bring-Up Plan

### 3.1 Phase 1: Isolated `pcie2` / `pcie2_phy` Overlay Probe (PASSED — 2026-11-17)

1. Added `device/r8q/overlays/modem.dtso` enabling `&pcie2_phy` (`vreg_l5a_0p88`, `vreg_l9a_1p2`) and `&pcie2` (with `ap2mdm`/`mdm2ap` pinmuxes).
2. Packed `recovery-modem-test.img` (`7.3.0-rc6-omamobile-push1-gf3a5609d121b` + `--dual-boot --overlay modem`) and booted on `sda24`.
3. **Observed results (`2026-11-17`):**
   - `qcom-pcie 1c10000.pcie: PCIe Gen.3 x2 link up` (`15.752 Gb/s` at `8.0 GT/s x2`), zero IOMMU/SMMU or RPMh faults.
   - `0002:01:00.0 [17cb:0306]` (`Qualcomm Technologies, Inc SDX55 [Snapdragon X55 5G]`, Subsystem `[17cb:010c]`) enumerated cleanly.
   - `mhi-pci-generic 0002:01:00.0: MHI PCI device found: foxconn-sdx55`; `mhi0` powered ON (`Power on setup success`), and BHI `oem_pk_hash` + `serial_number` sysfs nodes populated.
   - Loaded `mhi0` stopped cleanly before channel creation with:
     `mhi mhi0: No firmware image defined or !sbl_size || !seg_len`
     because `drivers/bus/mhi/host/pci_generic.c` matches `PCI_DEVICE_SUB(0x17cb, 0x0306, 0x17cb, 0x010c)` to `mhi_foxconn_sdx55_info` (`.fw = NULL`) instead of `mhi_qcom_sdx55_info` (`.fw = "qcom/sdx55m/sbl1.mbn"`).

### 3.2 Phase 2: Firmware Staging, `pci_generic` BHI Quirk, Sahara, `rmtfs` & QRTR

**Done offline (2026-11-17), no phone writes:**

1. Full 15-partition RO NV backup and check: `nv-backup-20261117-full`, 15/15 `SAME`.
2. Firmware staged RO from `/dev/sda20` into `/lib/firmware/qcom/sdx55m/` (plus `qdsp6m.qdb`), source-verified.
3. Kernel branch `modem-stage2` on `omamobile-r8q-signed` (`wt-r8q`), commits:
   - `7896cfb4b` `net: wwan: add WWAN_PORT_SAHARA and MHI SAHARA channel mapping` — exposes MHI SBL SAHARA channels as `/dev/wwan*sahara*` through `mhi_wwan_ctrl`.
   - `4d5ae30a8` `bus: mhi: pci_generic: load qcom/sdx55m/sbl1.mbn on Samsung r8q` — on `samsung,r8q`, use a dedicated profile with `.fw = "qcom/sdx55m/sbl1.mbn"` (BHI) and SAHARA/DIAG/MBIM/QMI/IPCR/DUN/FIREHOSE/IP_SW0/IP_HW0 channels.
   - `CONFIG_MHI_BUS_DEBUG=y` for state/channel inspection.
   - `tools/kernel-pr-check` clean; built in `~/omamobile-kernel/out-r8q-modem`.
4. Artifacts (all at `~/omamobile-kernel/out-r8q-modem/`):
   - `modules-7.3.0-rc6-omamobile-push1-g4d5ae30a8318.tar.zst` — sha256 `780a1a0da41abea2a102b5999a3dc94daa29a351eb64d677bf4611b9104d063b`.
   - `recovery-modem-s2.img` — `--dual-boot --overlay camera-uw --overlay modem`, sha256 `c1d99560fa0f7e90a3083f28fe164bddd967a3175e1fce2d9c72ff8ab8233cc7` (`recovery-modem-s2.tar.md5` is the same image for Odin/Heimdall).
5. `tools/r8q-sahara` — read-only userspace Sahara v2 loader. `python3 - --dry-run` on the phone reports all r8q sources present and readable; it logs every requested image ID and refuses to guess a missing one.

**Still pending:** human-approved writes and the first attended Sahara/BHI run — see §4. After that, adapt/build `packages/omamobile-modem` (`rmtfs`, `tqftpserv`, `pd-mapper`) for `r8q` + `qrtr-mhi`.

### 3.3 Phase 3: ModemManager & WWAN Data (With SIM)

1. Test `mhi_wwan_ctrl` / `mhi_wwan_mbim` / `mhi_net` + `ModemManager` (`mmcli -L`).
2. Test SIM detection, registration, and mobile data.

---

## 4. Stage 2 gated runbook (2026-11-17)

All commands are run from the repo root on the laptop. `OMAMOBILE_SSH_KEY` points at the r8q key. **Steps 1-4 are writes and need the human's explicit go.** Read-only steps come first.

### Step 0 — read-only preflight (no approval needed)

```sh
cd ~/Work/omarchy-mobile-s20fe
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'r8q-preflight --json'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/nv-backup -d r8q --check \
  ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
python3 -m py_compile tools/r8q-sahara
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'python3 - --dry-run' < tools/r8q-sahara
sha256sum ~/omamobile-kernel/out-r8q-modem/recovery-modem-s2.img
```

- **Expect / Pass:** `"ufs_guard":{"ok":true,"detail":"77 UFS partitions read-only"}`; `15/15 SAME`; `all r8q image sources present and readable`; image hash `c1d99560fa0f7e90a3083f28fe164bddd967a3175e1fce2d9c72ff8ab8233cc7`.
- **Stop condition:** any backup mismatch, missing source, or hash mismatch — do not continue.
- **Rollback:** none. **Risk:** none (read-only).

### Step 1 — install modules for the new kernel (WRITE — needs go)

```sh
DEVICE=r8q KERNEL_DIR=~/omamobile-kernel/wt-r8q KERNEL_OUT=~/omamobile-kernel/out-r8q-modem \
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./bin/omamobile modules-push
```

- **Expect / Pass:** installs `/usr/lib/modules/7.3.0-rc6-omamobile-push1-g4d5ae30a8318` and runs `depmod`; the phone may still report its running kernel as `...-gf3a5609d121b`, which is fine — these modules are for the next boot.
- **Stop condition:** `modules-push` refuses because the folder holds hand-installed modules. Stop and ask; do **not** set `OMAMOBILE_MODULES_REPLACE=1` without a separate decision.
- **Rollback:** the old module tree stays in place; nothing is deleted. **Risk:** low (rootfs write).

### Step 2 — stage the Sahara loader and delay MHI binding (WRITE — needs go)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'cat > /usr/local/bin/r8q-sahara' < tools/r8q-sahara
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'chmod 755 /usr/local/bin/r8q-sahara
   printf "blacklist mhi_pci_generic\n" > /etc/modprobe.d/omamobile-r8q-sahara-bringup.conf
   depmod -a'
```

The blacklist keeps `0002:01:00.0` unbound until the loader is listening, so the SBL's Sahara HELLO (20 s timeout) is not missed. `qrtr-mhi` and Wi-Fi use the MHI core, not this driver, so they are unaffected.

- **Expect / Pass:** `r8q-sahara --dry-run` still passes from `/usr/local/bin`; the blacklist file exists.
- **Stop condition:** any existing `omamobile-r8q-sahara-bringup.conf` with other contents — stop and inspect rather than overwrite.
- **Rollback:** `rm /etc/modprobe.d/omamobile-r8q-sahara-bringup.conf && depmod -a`. **Risk:** low.

### Step 3 — flash the new recovery image to `sda24` (WRITE — needs go)

```sh
KERNEL_OUT=~/omamobile-kernel/out-r8q-modem OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" \
  ./tools/r8q-flash-recovery ~/omamobile-kernel/out-r8q-modem/recovery-modem-s2.img
```

- **Expect / Pass:** `PARTNAME=recovery`, image staged in `/tmp` and sha256-verified before the write, partition set back to `ro=1` afterwards; `boot`/`sda23` (LineageOS) untouched.
- **Stop condition:** partition name/size check fails, or the staged hash differs. The tool stops before writing.
- **Rollback:** re-flash the previous verified image (`KERNEL_OUT=~/omamobile-kernel/out-r8q-fold ./tools/r8q-flash-recovery out-r8q-fold/recovery-omamobile.img`). **Risk:** medium (recovery slot only; single-slot device, so the human must be ready to recover).

### Step 4 — reboot into the new image (needs go; affects the screen)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'systemctl reboot'
```

- **Expect / Pass:** phone returns on `sda24` with `uname -r` = `7.3.0-rc6-omamobile-push1-g4d5ae30a8318`; `r8q-preflight --json` guard still `ok`.
- **Stop condition:** phone does not return — use the normal r8q recovery path, do not send more commands.
- **Rollback:** Step 3 rollback, then reboot. **Risk:** medium.

### Step 5 — attended first Sahara handshake (loader writes only to the modem port)

Start the log stream **first**, in a laptop terminal:

```sh
mkdir -p logs/r8q
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'python3 /usr/local/bin/r8q-sahara --device /dev/wwan0sahara0 --wait 180 --max-images 4' \
  2>&1 | tee logs/r8q/sahara-stage2-first.log
```

Then, in a second terminal, release the driver:

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'modprobe mhi_pci_generic'
```

- **Expect / Pass:** `MHI PCI device found: qcom-sdx55m` in `dmesg`; BHI loads `qcom/sdx55m/sbl1.mbn`; `/dev/wwan0sahara0` appears; the loader logs `HELLO` followed by `IMAGE ID <n> ...` for the first four requests, then exits at `--max-images`. No NV partition is written (all sources are opened `O_RDONLY`).
- **Stop condition:** no HELLO within the 50 s MHI ready timeout (capture `dmesg` and `/sys/kernel/debug/mhi/mhi0/`, then stop — do not repeatedly modprobe); a request for a cross-platform ID (28/30/31/37); any `SAME`→`DIFFERENT` in a fresh NV check.
- **Rollback:** unbind/remove the module and remove the bringup blacklist; re-check the 15-partition backup. **Risk:** low to the phone; the modem may simply fail to finish booting.

### Step 6 — full serve run and evidence

If Step 5 produced a clean ID sequence, repeat without `--max-images`, then capture evidence:

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'dmesg | grep -iE "mhi|sahara|sdx55" | tail -80; echo ===; ls /sys/kernel/debug/mhi/ 2>/dev/null; echo ===; cat /sys/bus/pci/drivers/mhi_pci_generic/*/uevent 2>/dev/null | head'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/nv-backup -d r8q --check \
  ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
```

Record the results in this plan (§6, with the date and `uname -r`), quoting only the relevant lines, not whole logs. **Check for identifiers before quoting.** Remove the bringup blacklist once the modem path is stable, and decide whether the loader belongs in `packages/omamobile-device-r8q` or stays a bring-up tool.

---

## 5. Rollback

If an attended overlay test breaks boot or stability:
1. Re-flash `sda24` without `--overlay modem` using the verified `out-r8q-fold/recovery-omamobile.img` (`--dual-boot`).
2. Reboot; confirm `r8q-preflight --json` and the 15-partition NV check are clean.
3. Remove `/etc/modprobe.d/omamobile-r8q-sahara-bringup.conf` if it was installed.

---

## 6. Status

| Item | Status | Notes |
|------|--------|-------|
| UFS storage guard (`77` parts `ro=1`) | ✅ Verified | Checked live via `r8q-preflight --json` |
| Full NV backup (`nv-backup-20261117-full`) | ✅ Verified | `15/15 SAME` (2026-11-17, `tools/nv-backup -d r8q --check`) |
| Stock topology (`SDX55M` on `pcie2` + `mhi`) | ✅ Identified | Modules already built (`mhi_pci_generic`, `qrtr-mhi`, `mhi_wwan_*`) |
| `device/r8q/overlays/modem.dtso` | ✅ Verified | `pcie2` Gen.3 x2 link up; `0002:01:00.0` `[17cb:0306]`/`[17cb:010c]` probed cleanly |
| Stage 2 kernel (`modem-stage2`) | ✅ Built | `7896cfb4b` + `4d5ae30a8`; `kernel-pr-check` clean; `out-r8q-modem` |
| Stage 2 artifacts | ✅ Packed | `modules-...-g4d5ae30a8318.tar.zst`, `recovery-modem-s2.img` (hashes in §3.2) |
| `tools/r8q-sahara` | ✅ Dry-run passed | All r8q image sources present/readable on the phone |
| BHI `sbl1.mbn` load & Sahara handshake | ⏳ Runbook §4 | Needs human go for writes and an attended run |
| `omamobile-modem` (`rmtfs`/`pd-mapper`) & `ModemManager` | ⏳ Pending | Follows a successful Sahara transfer |

---

## 8. Stage 3A — PCIe2 MSI in the endpoint IOMMU domain (2026-11-17)

**Why the first Stage 2 run stalled.** *(The reading below was written before the logs were re-read; §9.2 corrects the one part it got wrong — READY is polled, so `mhi1` did reach `Wait for device to enter SBL`, and it is the SBL's later BHI interrupt that never arrived. The conclusion, that the MSI is what is missing, stands.)* `mhi1` powered on and BHI loaded `sbl1.mbn`, but the device stayed in `EE: PRIMARY BOOTLOADER` and no `/dev/wwan*sahara*` channel appeared. `pci 0002:01:00.0: Adding to iommu group 13` shows the endpoint is behind `apps_smmu`. The DWC host's iMSI-RX uses the RC's cfg0 address (`0x64100000`) as the MSI target, and that address is not mapped in the endpoint's IOMMU domain, so the endpoint's MSI writes fault. MHI event rings therefore never raise an interrupt, the SBL execution-environment transition never completes, and the SAHARA channels are never created. This matches the MHI documentation's BHI/SBL flow (the host must observe the device's state transitions) and the same failure has been reproduced on another SM8250 SDX55M device with these PCI IDs.

**Change (kernel `modem-stage3`, commit `5be4efd5e`):** `drivers/pci/controller/dwc/pcie-designware-host.c` calls `iommu_dma_prepare_msi()` when allocating the endpoint's MSI on PCIe2 (cfg0 `0x64100000`) and lets `msi_msg_set_addr()` place the allocated IOVA in the message. PCIe0 (the QCA6390 Wi-Fi card) keeps the raw iMSI-RX path it already works on. `CONFIG_IRQ_MSI_IOMMU=y` is already set in `device/r8q/kernel.config`'s build.

**Artifacts** (`~/omamobile-kernel/out-r8q-modem3/`):
- `modules-7.3.0-rc6-omamobile-push1-g5be4efd5e298.tar.zst`
- `recovery-modem-s3-msi.img` — sha256 `19a203d747df775d1b5583c0ee408fe2dd9f39697f7054d1ab098f93a0e89c52`

### Step 0 — read-only preflight (no approval needed)

```sh
cd ~/Work/omarchy-mobile-s20fe
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'r8q-preflight --json'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/nv-backup -d r8q --check \
  ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'cat /etc/modprobe.d/omamobile-r8q-sahara-bringup.conf; mount | grep " / "'
sha256sum ~/omamobile-kernel/out-r8q-modem3/recovery-modem-s3-msi.img
```

- **Expect / Pass:** guard `77 UFS partitions read-only`; `15/15 SAME`; the blacklist still present; `/` mounted `rw`; image hash `19a203d7…`.
- **Stop condition:** backup mismatch, guard not ok, root not `rw`, or the blacklist missing.
- **Rollback:** none. **Risk:** none (read-only).

### Step 1 — install the new modules (WRITE — needs go)

```sh
DEVICE=r8q KERNEL_DIR=~/omamobile-kernel/wt-r8q KERNEL_OUT=~/omamobile-kernel/out-r8q-modem3 \
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./bin/omamobile modules-push
```

- **Expect / Pass:** installs `/usr/lib/modules/7.3.0-rc6-omamobile-push1-g5be4efd5e298` and runs `depmod`.
- **Stop condition:** `modules-push` refuses (hand-installed modules in the folder). Stop and ask; do not set `OMAMOBILE_MODULES_REPLACE=1`.
- **Rollback:** the old module tree stays. **Risk:** low.

### Step 2 — flash the Stage 3A image to `sda24` (WRITE — needs go)

```sh
KERNEL_OUT=~/omamobile-kernel/out-r8q-modem3 OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" \
  ./tools/r8q-flash-recovery ~/omamobile-kernel/out-r8q-modem3/recovery-modem-s3-msi.img
```

- **Expect / Pass:** `PARTNAME=recovery`, staged and sha256-verified, written, read back at `19a203d7…`, `sda24 ro=1` afterwards.
- **Stop condition:** partition name/size check fails or the staged hash differs (the tool stops before writing).
- **Rollback:** re-flash the previous verified image (`out-r8q-modem/recovery-modem-s2.img`). **Risk:** medium (recovery slot only).

### Step 3 — reboot (needs go; affects the screen)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'systemctl reboot'
```

Start `tools/r8q-boot-watch --key ~/.ssh/omamobile-r8q --log logs/r8q/stage3a-reboot.log` first. USB re-enumeration after a reboot has taken several minutes before; allow time and check the screen before assuming a hang.

- **Expect / Pass:** phone returns with `uname -r` = `7.3.0-rc6-omamobile-push1-g5be4efd5e298`; guard ok; root `rw`.
- **Stop condition:** no return after several minutes and a dark screen — ask the human to force-restart (Power ~30 s, then Power; or Power + Volume Down ~10 s).
- **Rollback:** Step 2 rollback, then reboot. **Risk:** medium.

### Step 4 — attended SBL/MSI check (loader writes only to the modem port)

Start the log stream first:

```sh
mkdir -p logs/r8q
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'dmesg -w' \
  > logs/r8q/stage3a-dmesg.log 2>&1 &
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'python3 /usr/local/bin/r8q-sahara --device /dev/wwan0sahara0 --wait 180 --max-images 4' \
  2>&1 | tee logs/r8q/stage3a-sahara.log
```

Then release the driver in a second terminal:

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'modprobe mhi_pci_generic'
```

- **Expect / Pass:** `MHI PCI device found: qcom-sdx55m`; `mhi1` reaches `EE: SECONDARY_BOOTLOADER` (or beyond) instead of staying in PRIMARY BOOTLOADER; `/dev/wwan0sahara0` appears; the loader logs `HELLO` and the first `READ_DATA` image IDs. Check `dmesg | grep -iE "mhi|sahara|iommu"` and `/proc/interrupts | grep -i mhi` to confirm the MHI event IRQs now increment.
- **Stop condition:** the device still reads PRIMARY BOOTLOADER after the MSI fix, or no event interrupts appear; any `I/O error`/`emergency_ro` on the root filesystem; a request for a cross-platform image ID (28/30/31/37).
- **Rollback:** unbind/remove the module, remove the bringup blacklist, re-check the 15-partition backup. **Risk:** low to the phone; the root image is on the SD card, so keep journald quiet and stop on any storage error.

### Stage 3A results — 2026-11-17 (kernel `7.3.0-rc6-omamobile-push1-g5be4efd5e298`)

The runbook was run with the owner's go. Steps 0-2 passed:

- preflight: guard `77 UFS partitions read-only`, NV 15/15 `SAME`, root `rw`, image `19a203d7…`.
- modules installed for `g5be4efd5e298`.
- `sda24` written, read back `19a203d7…`, and left `ro=1` (`/sys/block/sda/sda24/ro`); the tool's own status echo then used `/sys/block/sda24/ro`, which is not a path, so it printed an empty value after the write (fixed 2026-11-17: the echo now uses `/sys/block/sda/sda24/ro`).

**Result — the phone reset.** With the loader waiting on `/dev/wwan0sahara0`, `modprobe mhi_pci_generic` printed `MHI PCI device found: qcom-sdx55m` and `mhi mhi1: Power on setup success`, and the SSH connection was reset at once. The host watcher saw the USB gadget disappear and the phone come back as a fresh boot; the device never printed `Wait for device to enter SBL or Mission mode` and no SAHARA port appeared. So the PCIe2 MSI change did not produce a usable SBL transition: the machine went down at (or immediately after) MHI power-on.

**Recovery.** The first boot after the reset did not detect the SD card that holds `/omarchy-r8q.img` (`omamobile: loop: /dev/mmcblk0p1 not present`; the initramfs held in its rescue shell). A host-side `sdhci_msm` unbind/bind attempt did not answer and the phone reset again; the next boot enumerated `/dev/mmcblk0p1` and mounted the root image cleanly (no ext4 recovery errors). After that: guard ok, NV 15/15 `SAME` (`param` differs as expected after a flash), modem driver not loaded, and `/` mounted `rw`.

**Reading.** The patch is line-for-line the approach used on another SM8250/SDX55M port, so the difference is likely in this base or this device's PCIe2/IOMMU wiring rather than in the idea. Two candidates to check before another attempt:

1. the MSI IOVA is not in the endpoint's SMMU context (different stream ID for MSI than for DMA), so the first MSI write faults and the abort takes the SoC down;
2. the write is translated to cfg0 but the RC does not terminate it there, with the same outcome.

A softdog/`softlockup_panic` reset after a hang fits the observed delay as well as an immediate abort does; the log ends at power-on either way, so the mechanism is not yet proven.

**Do not repeat this test as-is.** Any kernel carrying `5be4efd5e` resets the phone when `mhi_pci_generic` binds. Keep the bringup blacklist in place (`/etc/modprobe.d/omamobile-r8q-sahara-bringup.conf`) until a different approach is agreed. The next step is offline: compare the endpoint's SMMU stream IDs and the MSI/IOMMU domain flags against the reference port, and decide whether to (a) drop the MSI change and go back to the "no event interrupt" stall, or (b) build a diagnostic kernel that maps the MSI at probe and reads back the SMMU fault state, under a dead-man switch. **Done 2026-11-17: §9 records the comparison and the decision (the stock memory-doorbell MSI controller; no polling shortcut exists, and the diagnostic kernel stays optional).**

**Way back (2026-11-17).** `device/r8q/stable-image.conf` pins the image that was verified end-to-end before this work (`7.3.0-rc6-omamobile-push1-g3667ab368ef9`, sha256 `66fe127f…d8503`, packed `--dual-boot --overlay camera-uw`). `tools/r8q-flash-recovery --stable` writes those exact bytes to `sda24` and refuses a rebuild that no longer hashes to the record; `--dry-run` stops after the checks. The phone was restored with it after Stage 3A: `sda24` read back the same sha256 and stayed `ro=1`, the next boot reported the recorded release, the temporary blacklist and `/usr/local/bin/r8q-sahara` were removed, and `tools/r8q-stable-check` passed every check (release, `sda24`, 77/77 `ro=1`, root `rw`, PCIe2/PHY `disabled`, no SDX55M on `mhi_pci_generic`, modules present). Restore the same record after any further experiment; a rebuilt kernel needs its own hardware pass and a new record, never a silent replacement of this one.

---

## 9. Offline Design After Stage 3A — the PCIe2 MSI Path (2026-11-17)

**Design only.** Nothing in this section was run on the phone. The phone stays
on the stable image (§8, [`stable-image.conf`](stable-image.conf)); every write,
flash and reboot below needs the human's go, and the driver work in 9.5 is
laptop-only.

### 9.1 What the three trees actually do

| | Stock `qcom,pci-msm` | Mainline `qcom,pcie-sm8250` | `pcie-gs201-cp.c` (same tree) |
|---|---|---|---|
| MSI controller | `qcom,pci-msi` at doorbell `0x17a10040`, 32 GIC SPIs per root complex | DWC iMSI-RX; `PCIE_MSI_ADDR` = `cfg0_base` = `0x64100000` | DWC iMSI-RX; target = a `no-map` reserved page (`cp-msi@f6200000`) |
| Doorbell kind | memory register | address match inside the controller | address match inside the controller, RAM |
| Who translates the write | `apps_smmu` (RID → SID from `iommu-map`) | none expected: iMSI-RX is meant to terminate the TLP | none expected (Google's driver sets `pp->msi_data` to the reserved page, no IOMMU mapping) |
| MHI DMA domain | separate `qcom,iommu-group`, pool `0x20000000-0x3fffffff`, `fastmap`, coherent | the endpoint's default `dma-iommu` domain | the CPIF driver's own IOMMU |
| Evidence | `~/omamobile-kernel/reference-r8q/live.dts` `pcie2_msi`; stock `/proc/interrupts`: `gic_msm_pci_msi` `0x340+` named `mhi` | `sm8250.dtsi` `&pcie2`; `pcie-designware-host.c` | driver source in this tree |

Stock gives each root complex its own node at the **same** doorbell address,
with a distinct SPI bank:

| Node | Doorbell | SPIs |
|---|---|---|
| `pcie0_msi` | `0x17a10040` | `0x300-0x31f` |
| `pcie1_msi` | `0x17a10040` | `0x320-0x33f` |
| `pcie2_msi` | `0x17a10040` | `0x340-0x35f` |

`&pcie2` carries `msi-parent = <&pcie2_msi>`, and stock's interrupt list shows
the modem's ten MHI vectors on the `0x340` bank. The block therefore receives a
plain memory write from the endpoint and selects the bank by root complex.
Mainline has no driver for `qcom,pci-msi` (checked in this tree: no match in
`drivers/irqchip` or `drivers/pci`).

### 9.2 What the two runs actually show

The Stage 2 log (`logs/r8q/sahara-stage2-dmesg.log`) ends with:

```
mhi mhi1: Requested to power ON
mhi mhi1: Power on setup success
mhi mhi1: Wait for device to enter SBL or Mission mode
```

so `mhi_ready_state_transition()` **did** succeed. It polls `MHISTATUS` every
25 ms (`mhi_poll_reg_field()` in `drivers/bus/mhi/host/pm.c`), so READY needs no
interrupt. The message is printed after the event rings are set up and the MHI
state is set to M0. What never followed was the device's move to SBL: the SBL
changes `BHI_EE` and signals the host with the **BHI interrupt**, an MSI;
`mhi_intvec_threaded_handler()` reads the new EE and `mhi_sbl_transition()`
creates the Sahara channels. With no MSI the host never reads the new EE, never
creates `/dev/wwan*sahara*`, and the device waits in SBL. That is the Stage 2
stall: one missing interrupt, no fault on the phone.

Stage 3A then died about 0.3 s after the same power-on point, **before** the
`Wait for device to enter SBL or Mission mode` line — i.e. during or just after
the ready transition, at the moment the device first signals the host. The
change had mapped the doorbell with `iommu_dma_prepare_msi()` and programmed the
endpoint with a `dma-iommu` IOVA, while `PCIE_MSI_ADDR` still held `0x64100000`.
The iMSI-RX matches the address it is given; with a different address in the
message the write is no longer a doorbell, and after translation it is an
ordinary write to the PCIe2 config/DBI block. That is not a legal DMA target —
an abort there, or a corrupted controller block, fits a reset with no further
log. The recipe is wrong in principle: `iommu_dma_prepare_msi()` is for a
**memory** doorbell (GIC ITS, MBI, GICv2m), not for an address-matching doorbell
inside the DWC core.

Two details stay open because the phone died before they could be observed: the
exact tap point of the iMSI-RX (before or after the inbound TBU) and whether the
write aborted or landed in the config block. The design below does not depend on
either answer, which is why it is preferred over another iMSI-RX variant.

### 9.3 Decision

**Design A (adopted): give PCIe2 the stock MSI topology in mainline.** Add a
small platform MSI controller for `qcom,pci-msi` (a memory doorbell plus 32
parent SPIs), attach it to `&pcie2` with `msi-parent`, and leave iMSI-RX to
PCIe0 (the QCA6390 Wi-Fi, which works on it today).

- The endpoint's write is a normal translated memory write to `0x17a10040`,
  exactly as on stock.
- The generic MSI core maps the doorbell into the endpoint's domain with
  `iommu_dma_prepare_msi()`, and the message carries that IOVA — correct here,
  because the hardware doorbell really is memory.
- `dw_pcie_host_init()` sees `msi-parent` and turns `use_imsi_rx` off for PCIe2
  only; no DWC MSI registers are armed for that host.
- The driver is a near-copy of `drivers/irqchip/irq-gic-v3-mbi.c` (a doorbell
  register, a bitmap of SPIs, `iommu_dma_prepare_msi()` in `alloc`,
  `msi_msg_set_addr()` in `compose`, `msi_parent_ops` +
  `msi_create_parent_irq_domain()`), roughly 150 lines plus the binding.

**Design B (fallback, only if A cannot work):** keep iMSI-RX and point
`pp->msi_data` at a `no-map` reserved page, as `pcie-gs201-cp.c` does. It is
cheap, but it only works if the iMSI-RX tap sits before the SMMU — the exact
question Stage 2/3A left open — and it needs a device-tree `memory-region` plus
a way to override `msi_data` from the r8q side. It is a diagnostic step, not
the first choice.

**Rejected:** anything that programs an IOVA into `PCIE_MSI_ADDR` while
`use_imsi_rx` is true (that is `5be4efd5e`).

### 9.4 Why not just poll

READY is polled, but SBL is not: the device announces its move to SBL with the
BHI interrupt, and `mhi_intvec_threaded_handler()` is what reads the new EE and
creates the Sahara channels. The data path needs interrupts for the same reason
— every event ring and the BHI doorbell are MSIs. A polling variant could at
best observe the device's state, not run it. There is no "drop MSI" shortcut
that reaches a usable modem.

### 9.5 Implementation plan (offline, no phone)

1. **Kernel branch** `r8q-modem-msi` off `modem-stage2` (`4d5ae30a8`, the
   `pci_generic.c` `samsung,r8q` BHI quirk). Do **not** carry `5be4efd5e`.
2. **Driver** `drivers/irqchip/irq-qcom-pci-msi.c` (+ Kconfig, Makefile),
   modeled on `irq-gic-v3-mbi.c`:
   - parse the `reg` doorbell and the 32 parent interrupts; one bitmap per
     instance;
   - `alloc`: pick the next free SPI and call
     `iommu_dma_prepare_msi(info->desc, doorbell)`;
   - `compose`: `msg->data = vector index`, then
     `msi_msg_set_addr(desc, msg, doorbell)`;
   - `msi_parent_ops` with MBI's required/supported flags, created with
     `msi_create_parent_irq_domain()`.
3. **Binding** `Documentation/devicetree/bindings/interrupt-controller/qcom,pci-msi.yaml`:
   `compatible = "qcom,pci-msi"`, one `reg` (doorbell), `msi-controller`, the
   32 `interrupts`; `#msi-cells = <0>` is the default.
4. **r8q device tree** (base `sm8250-samsung-r8q.dts`, so the controller exists
   before the modem overlay enables the link):
   `pcie2_msi: msi-controller@17a10040 { compatible = "qcom,pci-msi"; reg =
   <0x17a10040 0x4>; msi-controller; interrupts = <GIC_SPI 832 ... 863>; }`
   and `&pcie2 { msi-parent = <&pcie2_msi>; };`. The stock DT uses a zero-sized
   `reg` and shares the address across three nodes; the r8q node declares the
   four bytes and uses only the `0x340` bank.
5. **Config:** `CONFIG_QCOM_PCI_MSI=y` in `device/r8q/kernel.config` (built in,
   because the MSI controller must exist before the PCI host probes).
6. **Gates:** `bin/omamobile kernel` with its own output tree,
   `checkpatch --strict`, `dt-validate` on the new binding and the r8q DTB, and
   `tools/kernel-pr-check --build` for the touched files.
7. **Runbook §10** (new, gated, attended): read-only preflight, modules, flash
   `sda24`, reboot, then the Sahara loader waiting while `mhi_pci_generic`
   binds, under a log stream and a dead-man switch. Stop on any SMMU context
   fault, `I/O error` on the root, or a reset. Rollback is
   `tools/r8q-flash-recovery --stable`.

### 9.6 What cannot be settled offline

1. **The SMMU context of the doorbell mapping.** `iommu-map` routes RID `0x100`
   to SID `0x1d01`, so the mapping should land in the endpoint's own domain.
   Stock's separate MHI group (pool `0x20000000-0x3fffffff`) is a downstream
   device; mainline has no per-MHI group. Confirm the IOVA appears in the right
   domain with the IOMMU debugfs before the first MHI bind.
2. **Whether Linux may touch `0x17a10040` — ANSWERED (2026-11-20, RE +
   ablation): it must not.** The page is the GIC-600's GICA
   message-based alias (GICD+0x10000, all registers write-only;
   `GICA_SETSPI_NSR` at +0x40), stock and mainline-MBI use the address
   as a value only, and our probe's "proof" readl is the configuration
   that power-offs the phone during kernel start on cold/ssh-reboot
   boots ([NOTES §32-33](NOTES.md)). The doorbell becomes
   address-as-data in the driver (no ioremap, no read, ever); the
   §10 Step 3 "doorbell reads 0x0" check line goes with it.
3. **How the block selects the bank.** All three stock nodes share the address,
   so the selection must be by root complex. r8q uses only the `0x340` bank;
   the first test should allocate one vector to keep the question small.
4. **The endpoint's MSI capability.** Stock shows ten MHI vectors, so MSI or
   MSI-X with ten vectors is enough; the first link-up should print the
   negotiated vector count (`pci_alloc_irq_vectors` and MHI both log it).
5. **Whether the modem's SBL needs a specific DMA IOVA range.** If the first MHI
   event still does not arrive with a working MSI, this is the next suspect,
   not the MSI controller.

### 9.7 Optional read-only diagnostic before the driver

If the mechanism should be proven first, a kernel with only

- a one-shot SMMU context-fault log (SID, SSID, address, FSR; no panic), and
- a readback of `PCIE_MSI_ADDR_LO/HI`, `PCIE_MSI_INTR0_ENABLE` and the
  endpoint's MSI/MSI-X message after `pci_alloc_irq_vectors()`

keeps the Stage 2 path and should behave like Stage 2 (no reset). It turns "no
MSI" into either "SMMU context fault at `0x64100000`" (confirms 9.2) or "the
message address is not `0x64100000`" (a different bug). It needs a flash and a
reboot, so it waits for a go; it is **not** required before Design A.

### 9.8 Rules for the next attempt

- The phone stays on the stable image until the new kernel has passed its own
  hardware run; every test starts from `tools/r8q-stable-check --phone`.
- One change per boot: the MSI controller first, then the MHI bind.
- Never bind `mhi_pci_generic` with an NV overlay on, and never leave the
  modules installed after the test: restore the blacklist from §8 or reflash the
  stable image.
- Any reset costs more than one boot before the SD card returns (Stage 3A
  showed one boot without `/dev/mmcblk0p1`). Do not power-cycle a phone that is
  still answering, and check the guard and the 15-partition NV checksums after
  any reset.

---

## 10. Stage 4 Runbook — the qcom,pci-msi doorbell (NOT RUN)

**Gated and attended. Every write, flash and reboot below needs the human's
go.** The kernel is `r8q-modem-msi` (binding + driver, off `modem-stage2`
`4d5ae30a8`, without `5be4efd5e`); the s20fe side is this branch
(`CONFIG_QCOM_PCI_MSI=y`). Pack from its own output tree
(`~/omamobile-kernel/out-r8q-msi`); never reuse a Stage 3A artifact.

**Artifacts (packed 2026-11-17, laptop-only):**
- `modules-7.3.0-rc6-omamobile-push1-gff311d19e68f.tar.zst` — sha256 `35a5c87a…be5599464ab8`
- `modules-7.3.0-rc6-omamobile-push1-gc3867f30962c.tar.zst` — sha256 `1e7c057d…0a705ef7b20a4a8`
- `recovery-modem-s4-msi.img` — sha256 `cbd7c657…584c09c33c` (79 MB, AVB-signed),
  packed with `--dual-boot --overlay modem`; MSI data is now the bank base
  `0x10080000` ORed with the offset (stock names this bank
  `0x10080000+i`).
  (`43f4c7b6…` lacked the pack flags; `2ca70c35…` oopsed in compose;
  `d12c1796…` used SPI numbers; `b2d18af5…` used bare offsets. Zero
  interrupts on each. All discarded. `cbd7c657…` was never flashed: the
  root went `emergency_ro` again before `modules-push`, so the phone was
  powered off with `sda24` still holding `b2d18af5…`.)

### Step 0 — read-only preflight (no approval needed)

Same as §8 Step 0, plus: `uname -r` is the recorded stable release and
`mhi_pci_generic` is not loaded. Rebuild the images only from
`KERNEL_OUT=~/omamobile-kernel/out-r8q-msi` and confirm the new sha256
matches the record above before flashing.

- **Expect / Pass:** guard `77 UFS partitions read-only`; NV 15/15 `SAME`;
  root `rw`; image hash matches the record.
- **Stop condition:** any mismatch. **Rollback:** none. **Risk:** none.

### Step 1 — install the new modules (WRITE — needs go)

`DEVICE=r8q KERNEL_DIR=~/omamobile-kernel/wt-r8q KERNEL_OUT=~/omamobile-kernel/out-r8q-msi ./bin/omamobile modules-push`
(plus the r8q Sahara bringup blacklist from §8, re-applied).

- **Expect / Pass:** modules for the new release install, `depmod` clean.
- **Stop condition:** `modules-push` refuses (hand-installed modules).
  Stop and ask. **Rollback:** the old module tree stays.

### Step 2 — flash the Stage 4 image to `sda24` (WRITE — needs go)

`tools/r8q-flash-recovery` with the Stage 4 image from the record above.

- **Expect / Pass:** staged and sha256-verified, written, read back
  identical, `sda24 ro=1` afterwards (check `/sys/block/sda/sda24/ro`).
- **Stop condition:** hash differs. The tool stops before writing.
  **Rollback:** re-flash the stable image (`tools/r8q-flash-recovery --stable`).
- **Fallback (2026-11-17):** if the phone is in the rescue shell, the
  LUN flag cannot be cleared there (no `/dev/sda` node, sysfs `ro` is
  read-only) and the tool aborts before writing anything. Flash from
  Download Mode instead, per `RUNBOOK-DISPLAY-GPU.md` Gate A:
  `heimdall flash --RECOVERY <image> --no-reboot`, then power the phone
  off and back on (a plain power-on boots `sda24`, [NOTES §24](NOTES.md);
  the Volume Up + Power combo is not needed), and verify by reading `sda24` back (`dd` sha) and
  `uname -r` — a Heimdall flash once left a stale image behind
  (NOTES §2). Writes `sda24` only; `sda23`/LineageOS untouched.

### Step 3 — reboot (needs go; affects the screen)

`tools/phone-ssh 'systemctl reboot'` with `tools/r8q-boot-watch` running
first, as in §8 Step 3.

- **Expect / Pass:** `uname -r` is the new release; guard ok; root `rw`;
  `dmesg | grep -i "qcom-pci-msi"` shows the probe line and `32 SPIs
  from 832` (no doorbell readback — the fixed driver never reads the
  alias page, [NOTES §33](NOTES.md)); **no reset**.
- **Stop condition:** no return after several minutes (ask the human;
  Power ~30 s, never send commands to a silent phone); a reset at any
  point; an SMMU context fault naming `0x17a10040`.
  **Rollback:** Step 2 rollback, then reboot. **Risk:** medium.

### Step 4 — first MSI vector, no modem bind yet (attended)

With the log stream running (`dmesg -w` to `logs/r8q/stage4-dmesg.log`),
allocate **one** MSI vector without binding the modem: e.g.
`pci_alloc_irq_vectors()` on the PCIe2 port via debugfs if available, else
bind `mhi_pci_generic` only after Step 4b passes. (Detail to be filled
once the packed kernel's debugfs/port layout is known.)

- **Expect / Pass:** one parent SPI (832) is requested; `/proc/interrupts`
  shows the `QCOM-PCI-MSI` domain; no fault, no reset.
- **Stop condition:** SMMU fault, `I/O error` on the root, or a reset.
  **Rollback:** unbind, restore the blacklist, re-check the 15-partition
  backup.

### Step 4b — attended SBL/MSI check (loader writes only to the modem port)

Only after Step 4 passes. Same shape as §8 Step 4: the Sahara loader
waiting on `/dev/wwan0sahara0`, then `modprobe mhi_pci_generic` in a
second terminal, under the log stream and a dead-man switch.

- **Expect / Pass:** `MHI PCI device found: qcom-sdx55m`;
  `Wait for device to enter SBL or Mission mode`; then an SBL transition
  (`EE: SECONDARY_BOOTLOADER` or beyond), `/dev/wwan0sahara0`, and the
  loader's first `IMAGE ID`s — with the MHI event IRQs incrementing in
  `/proc/interrupts`.
- **Stop condition:** still PRIMARY BOOTLOADER after the MSI fix; no event
  interrupts; any `I/O error`/`emergency_ro`; a cross-platform image ID
  (28/30/31/37); a reset.
  **Rollback:** unbind/remove the module, remove the bringup blacklist,
  re-check the 15-partition backup — then reflash the stable image, as in §8.

### Results — Stage 4 (2026-11-17, HALTED on a storage stop-condition)

**What ran.** Image `2ca70c35…` (first correct pack) was flashed via
Download Mode/Heimdall after the SSH flasher proved unable to clear the
LUN flag from the rescue shell; read back `2ca70c35…`, `ro=1`. The phone
booted Arch, and the driver probed cleanly — doorbell reads `0x0`, 32
SPIs from 832, no SMMU fault — but the root port's async MSI allocation
oopsed on a NULL `chip_data` in compose: the per-device chip copy carries
the callback, so it runs on the leaf irq_data (MBI reads
`data->parent_data` for the same reason). The oops wedged async, hanging
the first `modprobe`. Fixed (`aafa78617`), rebuilt, modules pushed and
reflashed from Arch with the SSH tool (`d12c1796…`, read back verified),
rebooted — full story in §10 history.

**MSI allocation: WORKS.** On `gaafa78617e1a`, the root port holds a live
`QCOM-PCI-MSI` vector (`PCIe PME, aerdrv, PCIe bwctrl`, SPI 832), and the
modem bind allocated ten vectors (`bhi` + `mhi`, `0002:01:00.0`) with no
fault and no hang. But every count stayed at zero and the device never
left `PRIMARY BOOTLOADER`: the programmed data was the SPI number
(`0x348` = 840 in the endpoint's MSI capability), while the doorbell
selects 1-of-32 **by index** — classic MSI shares one data value with the
device ORing in the vector, so anything above 31 is silently dropped, no
fault, no interrupt. The middle-domain hwirq is now the bank offset and
the GIC parent alloc still takes `spi_start + offset` (`ff311d19e`,
committed, **not yet run on hardware**).

**STORAGE HALT.** During the stalled bind the loop root started failing
writes (`I/O error, dev loop0`, spread across sectors, no mmc errors),
the journal aborted, `/` went `emergency_ro`, and eventually even
executing `/usr/bin/dd` failed with EIO. The bind was undone (`rmmod`
clean), `modules-push` for the new release was correctly refused (ro
root), and the phone was synced + powered off via SysRq. Cause unknown:
media wear vs. a transient glitch. No NV partition was ever written
(NV 15/15 `SAME` on every check); `sda24` holds the untested `b2d18af5…`
image and the phone cannot return to Arch until the SD-backed
`/omarchy-r8q.img` is checked.

**Way back.** The SD card must be checked on a laptop (card reader):
`fsck` the partition and the ext4 image inside it; if the card is dying,
replace it — the rootfs is rebuildable (`tools/build-rootfs`) and no
phone-unique data lives in it beyond the demo/user layer. Until the root
is healthy, no modem bind, no flash, no reboot-to-test. The stable
`sda24` reflash (`--stable`) is also blocked on the same root (its
preflight needs a working phone); Download Mode + Heimdall stays the
available write path. The offset-data fix (`ff311d19e` + image) is ready
to test once storage is green.

---

## 11. SD-less Rescue Test — MSI Delivery Without the SD Card (2026-11-17)

**Why.** The SD-backed root went `emergency_ro` twice with block-layer
write errors, halting all Stage 4 work that needs Arch (`modules-push`,
NV re-checks). The modem bind itself needs no Arch: kernel + modules +
BHI firmware + a shell. `tools/r8q-boot pack --overlay modem
--rescue-test` stages the kernel modules tarball, `sbl1.mbn`/`sec.elf`
(read from the phone over SSH, hashes match) and `pciutils` into the
initramfs and packs **without** `--dual-boot`, so the phone stops at the
rescue shell (SSH works there, proven). The SD card stays out of the
phone: zero SD involvement, and the UFS storage guard still applies.

**Image (packed 2026-11-17, laptop-only):**
- `recovery-modem-rescue.img` — sha256 `452b3ed8…e69ca874b8fd`,
  kernel `7.3.0-rc6-omamobile-push1-g14d313c015f5` (GIC-hwirq message
  data + debugfs doorbell trigger + GICD SETSPI control knob),
  modem overlay, rescue modules + firmware verified inside the packed
  ramdisk (2913 entries: `mhi_pci_generic.ko`, `sdx55m/sbl1.mbn`,
  `sec.elf`, `lspci`, `dropbear`, Rust `r8q-sahara-rs`).

**Runbook (all phone writes need a go):**
0. Preflight: phone off, SD card OUT, USB plugged. (No NV check possible
   without Arch; the NV partitions stay untouched and read-only either
   way — the UFS guard marks them at boot and nothing in this test
   writes UFS.)
1. Download Mode + `heimdall flash --RECOVERY recovery-modem-rescue.img
   --no-reboot` (sda24 only, read back afterwards).
2. VolUp+Power boot to the rescue shell; SSH in.
3. `insmod /lib/modules/*/kernel/drivers/bus/mhi/host/mhi.ko` then
   `insmod .../mhi_pci_generic.ko`; watch `dmesg`, `/proc/interrupts`
   (`QCOM-PCI-MSI` counts), `/dev/wwan*`.
4. **Pass:** Sahara port nodes appear, MHI event counts increment from
   zero, `SECONDARY BOOTLOADER` in the log. That proves MSI delivery;
   the full Sahara download waits for healthy storage (no Python in
   rescue).
5. **Stop:** SMMU fault, reset, or still-zero counts (then the address
   mapping, not the data, is the suspect — §10 history).
6. Afterwards: power off via SysRq; reflash stable or the next test image
   the same way. No blacklist/modules cleanup needed (nothing installed).

**Status:** image packed and verified; flashing and the bind need the
human's go for Download Mode + the rescue SSH session.

### Results — Stage 4 rescue trigger test (2026-11-17, DELIVERY PROVEN)

**2026-11-18: the modem reaches AMSS.** See NOTES for the full record.
The remaining gate after delivery was the modem's own jump: the host was
not asserting AP2MDM_STATUS (gpio56), and the SAHARA walk was spread over
14 channel reopenings (each a STOP/RESET/START) where stock serves it over
one session (`ks -n`). With gpio56 high from the PCIe2 pinctrl state and
one open channel, the SBL completed the image set and entered mission
mode: `Mission mode doorbell offsets: CHDBOFF=0x300 ERDBOFF=0x700`,
`EE: MISSION MODE`, AMSS channels `QMI/MBIM/IPCR/IP_HW0/IP_SW0`, and
`/dev/wwan0{qmi,mbim,qcdm,at}0` all present.

**The image that achieved it:** `recovery-modem-rescue.img`, sha256
`0e3c74b5…77f1acef`, packed 2026-11-18 with `--overlay modem
--rescue-test` on kernel `gbd4cb8a49313` (sda24 held these exact
bytes when AMSS was reached).

The downstream `pci-msm-msi` source (winnerx tree) settled the data
question: its compose programs the **parent GIC hwirq** (`irqd_to_hwirq`
of the GIC irqdata). With the GIC's +32 SPI translation that is 864+i
for our bank (DT 832+i) — the stock `0x10080000+i` display numbers are
that driver's internal numbering, not doorbell data, and classic MSI
only carries 16 bits anyway.

Proven live from the rescue shell with a debugfs doorbell trigger:
- `SETSPI 864`/`872` increments the port/BHI counts — the GIC side
  (parent mapping, unmask, handler) is correct.
- `fire 872`/`873` increments the BHI/mhi1 counts — the doorbell
  decoder takes the GIC SPI hwirq as data. Values 0-33, 832, 840 and
  the old `0x10080008` stay silent.
- The fired BHI interrupts drove the real MHI stack: the host read
  `BHI_EXECENV=0x1` (SBL), transitioned to M0, created `mhi0_SAHARA`,
  and `/dev/wwan0sahara0` appeared after `mhi_wwan_ctrl` (+ its `wwan`,
  `gnss` deps) was insmodded.

The endpoint's own MSI never arrived only because the running driver
programmed data `0x0008` (truncated bank base) instead of `872+j`.
`irqchip: qcom-pci-msi: program the GIC SPI hwirq as message data`
programs exactly the proven value — and the retest with it (image
`bcb62616…`, rescue shell, no manual trigger) showed unassisted counts
on the BHI and event vectors, the host transition to SBL/M0, and
`/dev/wwan0sahara0` attached (`port wwan0sahara0 attached`). MSI
delivery is DONE. What remains is the Sahara firmware download, which
needs Python and the full firmware set — i.e. healthy storage, not a
rescue shell.

### Kernel branch state (2026-11-18)

The work is on the local branch `r8q-modem-msi` in
`~/omamobile-kernel/wt-r8q` (off `modem-stage2`, `4d5ae30a8`, which
carries the r8q `mhi_pci_generic` BHI quirk from the device package's
kernel config): the `qcom,pci-msi` binding and driver (doorbell, GIC
SPI hwirq as message data, debugfs fire/SETSPI bring-up knobs), the
MHI SBL/AMSS support (ported from the reference port, with the
channel-START skip removed because r8q's SBL answers it), and a
MAINTAINERS entry. `tools/kernel-pr-check` passes everything except
the human `Signed-off-by`, which the maintainer adds through
`tools/publish-kernel`'s flow; the two CHECKs it lists
(`MACRO_ARG_REUSE`, `PARENTHESIS_ALIGNMENT`) are inherited style in
the touched macro, not regressions. Build and gate were run with the
tree's own output directory (`out-r8q-msi`).


---

## 12. Normal Boot vs the SD Card (`2026-11-18`)

**What was run.** `recovery-modem.img` (sha256 `344eafe5…`, kernel
`7.3.0-rc6-omamobile-push1-g70a925aeee09`, `--dual-boot --overlay modem`,
normal initramfs + Arch root on the microSD image) was flashed to `sda24`
and booted. The loader and modules were staged on the root beforehand.

**What worked.**

- PCIe2 link up: `qcom-pcie 1c00000.pcie: PCIe Gen.2 x1 link up`.
- SDX55 enumerated: `0002:01:00.0 [17cb:0306] Qualcomm SDX55`.
- `mhi1: Requested to power ON`, `Power on setup success`,
  `Device already in SBL, queuing transition`.
- `qcom-pci-msi` is built in (`CONFIG_QCOM_PCI_MSI=y`); the PCI2 MSI works.

**What failed.**

- At the `mhi_pci_generic` bind (`43.7 s`), `mmc0: card 0001 removed` fired at
  `44.0 s`. The root became `rw,...,emergency_ro`; `blockdev`, `sha256sum` and
  `wwan.ko` returned EIO; `mhi_wwan_ctrl` could not load; no `/dev/wwan*`.
- The SD card came back after the stable image was restored (heimdall, image
  `66fe127f…`) and the root is read-write again; the journal aborted, so the
  root image is not pristine. A data backup was taken at
  `~/omamobile-kernel/reference-r8q/root-data-20261118.tar.zst`
  (sha256 `3762e761…`, 1.7 GiB).

**Why it is a board power issue, not the modem stack.** The stock `live.dts`
shows `sdhc_2: cd-gpios = <&tlmm 77>` (not the AP2MDM 56/57 pins), no
`vmmc-supply` on `sdhc_2`, and a `pcie2` node with `vreg-1p8`, `vreg-0p9`,
`vreg-cx` and `gdsc-vdd` but no 3.3 V supply. The mainline `pcie-qcom` logs
`supply vddpe-3v3 not found, using dummy regulator`. The modem's 3.3 V rail is
therefore always on and shared with the SD card; the modem's power-on current
browns the card out. The rescue image worked because it had no SD root.

**Run 2 on the native root (2026-11-18).** `recovery-modem-native.img` (kernel
`7.3.0-rc6-omamobile-push1-g70a925aeee09`, `--overlay modem`, no
`omamobile.loop=`, `UFS_RW=userdata`) booted with `/dev/sda36` as the root.
The SD card **still dropped** (`mmc0: card 0001 removed`) at modem power-on, and
the root stayed `rw` with no ext4/I/O errors: the blocker is gone.

The first attempt did not bring the modem up because the copied root still held
the rescue-test blacklist from §5 Step 2,
`/etc/modprobe.d/omamobile-r8q-sahara-bringup.conf` (`blacklist
mhi_pci_generic`). With it moved to `/root/bringup-backup/`, `modprobe
mhi_pci_generic` produced:

```
mhi-pci-generic 0002:01:00.0: MHI PCI device found: qcom-sdx55m
mhi mhi1: Requested to power ON
mhi mhi1: Power on setup success
mhi mhi1: Device already in SBL, queuing transition
wwan wwan0: port wwan0sahara0 attached
```

The SDX55's MSI vectors are live (`QCOM-PCI-MSI-PCI-MSI-0002:01:00.0` 1-4,
`mhi`), and `/dev/wwan0sahara0` is the firmware channel. USB and Wi-Fi both
survived the power-on. **Lesson:** a bring-up blacklist in `/etc/modprobe.d`
shadows the driver after the root moves; the plan's Step 3 removal is not
optional.

**Run 3 — AMSS reached on the userdata root (2026-11-18).** The same image
and root, with the one-channel loader (`--wait 200 --probe 3 --idle 90`)
started over Wi-Fi before the modem powered: the SBL's set was served in one
open channel (`acdb`, `qdsp6sw` 83 MB, `apps`, `apdp`, ...), the MHI entered
**`EE: MISSION MODE`**, and `wwan0qmi0`, `wwan0mbim0`, `wwan0at0` appeared.
That is the first mission-mode window on the userdata root.

About 1 s later the root port reported a **Completion Timeout**:

```
pcieport 0002:00:00.0: Recovering Root Port due to Link Down
AER: Multiple Uncorrectable (Non-Fatal) Error messages received
pcieport 0002:00:00.0: PCIe Bus Error: severity=Uncorrectable (Non-Fatal)
  device [17cb:010b] error status/mask=00004000/00400000
  [14] CmpltTO | Requester | Transaction Layer (First)
Root Port has been reset ... AER: device recovery successful
```

No SMMU context fault. The host's first AMSS transaction timed out, the link
dropped and the endpoint reset back to SBL. The mission-mode channels were
real but short-lived. The next questions: the shared 3.3 V rail under the
AMSS load (the same rail that browns the SD), or the AMSS init timing (the
host's transaction before the endpoint answers). The one-channel loader's
`unexpected cmd 9` after the `mode=2` HELLO is the final SBL command; it does
not affect the transition.

**Run 3 follow-up — the link dies after mission mode (2026-11-18).** The
first mission-mode window was followed by a link that never settled:

- `CmpltTO | Requester | Transaction Layer` (Uncorrectable Non-Fatal) with
  `Link Down`, root-port reset, AER recovery;
- then `RxErr | Receiver | Physical Layer` (Correctable) and more link-downs,
  plus a fatal "no details found" from the ghost `0002:ff:1f.7`;
- at 679 s: `Failed to reset Root Port: -5`, `broken device, retraining
  non-functional downstream link at 2.5GT/s`, `Data Link Layer Link Active not
  set in 100 msec`, `subordinate device reset failed`; `/dev/wwan*` gone.

The link trains at **2.5 GT/s x1** (capability 8 GT/s x2). **ASPM is disabled**
on the root port, and the L1 substates are off, so ASPM is not the trigger.
The modem's `1c00000.pcie-vddpe-3v3` and `-vdda` are **dummy regulators**
(0 mA, 0 mV): the 3.3 V rail is not modelled or monitored. The errors are
physical-layer (RxErr) plus a completion timeout, so the leading hypotheses
are the shared 3.3 V rail under the AMSS load and the PCIe PHY/link training,
with the `0002:ff:1f.7` fatal as a possible MSI/doorbell side effect.

A reboot is needed to power the endpoint again (the PCIe link reset no longer
recovers). The next run should capture the regulator/clk state and the AER
counters from the first second of mission mode.

**Research result (2026-11-18, independent review).** Two corrections and two
mechanisms:

- **Which controller is the modem:** `1c10000.pcie` (`linux,pci-domain = <2>`,
  the modem) trains **Gen3 x2** and carried the 83 MB SBL set at that rate;
  `1c00000.pcie` is the QCA6390 Wi-Fi and is the source of the "Gen.2 x1" line.
  The link degraded to 2.5 GT/s x1 only after the first CmpltTO.
- **MSI is not the cause:** a rejected MSI is a posted write and cannot produce
  `CmpltTO | Requester`; an unmapped endpoint write would raise an SMMU context
  fault, and none was logged. The `0002:ff:1f.7` fatal is AER decoding a
  garbage TLP header on the retraining link.
- **PHY is secondary:** 83 MB moved error-free at Gen3 x2 before the CmpltTO;
  RxErr appears only after it. **3.3 V** remains plausible (dummy
  `vddpe-3v3`/`vdda`, shared rail) but a brown-out should bite during the SBL
  transfer, not exactly at the AMSS jump.
- **Best fit: the modem resets itself.** The one-channel log ends with a
  `mode=2` HELLO and `unexpected cmd 9`; cmd 9 is **MEMORY_DEBUG**, the modem's
  EFS-dump offer. The reference port documents that without a response the
  modem times out (~38 s) and crashes via a **PS_HOLD warm reset**, which
  drops PCIe. Second: the MHI entry has no `.no_m3`, so the first M3 runtime
  suspend arms 2 s after the mission ports idle; the reference port sets
  `.no_m3 = true` for the same reason.

**Next experiment (ranked):** (1) `.no_m3 = true` in
`mhi_samsung_r8q_sdx55_info`; (2) the loader declines the `mode=2` HELLO
(`HELLO_RESP mode=0`) instead of accepting it and stopping on cmd 9; (3)
capture AER counters, `LnkSta` and MHI PM state from mission-mode entry; (4)
only if those fail, cap the link (`max-link-speed = <2>`) or model the 3.3 V
rail. The stock `live.dts` shows the modem PHY supplies as L5A 0.88 V and L9A
1.2 V and votes CX to max while pcie2 runs; the mainline overlay has the first
two and no CX vote.

### Run 4 — `.no_m3` + mode-2 decline (2026-11-18)

The two fixes from the research: the kernel sets `.no_m3 = true` on the r8q
MHI entry (`r8q-modem-nom3`, commit `05ae9a461`), and the loader replies
`HELLO_RESP mode=0` to the mode-2 MEMORY_DEBUG offer instead of accepting it.

0. **Read-only preflight.** The endpoint from run 3 is failed; a reboot is
   needed. `tools/nv-backup -d r8q --check <backup>` must be 15/15.
1. **Modules (write):** install `out-r8q-nom3/modules-<release>.tar.zst`, then
   `depmod -a <release>`.
2. **Image (laptop):** pack `--overlay modem` from `out-r8q-nom3` to
   `recovery-modem-nom3.img`; it must report `userdata`/`omamobile-root` and no
   `omamobile.loop=`.
3. **Flash (write):** write it to `sda24`; readback sha256 must match.
4. **Reboot (needs go):** as soon as SSH answers, start the loader before the
   modem powers: `r8q-sahara --wait 200 --probe 3 --idle 90`. The log should
   show `declined memory-debug` at the end of the set.
5. **Capture from mission-mode entry:** loader log; `dmesg` AER (no `CmpltTO`,
   `RxErr` or `Link Down`); `lspci -vv -s 0002:01:00.0` `LnkSta`;
   `cat /sys/bus/pci/devices/0002:01:00.0/power/runtime_status` (`active`, no
   M3); MHI `EE: MISSION MODE`; `/dev/wwan*`.

**Pass:** the mission window survives past 60 s with clean AER and
`runtime_status=active`. **Stop:** any `CmpltTO`, `RxErr`, link-down or reset;
capture the first second's AER/LnkSta/PM state and stop. Rollback: the stable
native image (`7799b1e2…`).

**Run 4 result (Gen2, 2026-11-18).** The DTB cap took effect
(`qcom-pcie 1c10000.pcie: PCIe Gen.2 x2 link up`), but the AMSS jump still
trips `RxErr` (Physical Layer) then `CmpltTO` (Transaction Layer), the link
resets, and the loader's loop repeats (apdp → mode-2 declined →
`multi_image_qti` → channel EIO). The mission mode is reached, but the link
does not hold. The pstore is empty and the restarts seen were clean Shutdown
targets (no stale-CPU liveness reboot). Next: **Gen1**
(`max-link-speed = <1>`, 2.5 GT/s), then the PHY/3.3 V suspects.

**Run 4 result (Gen1, 2026-11-18).** `LnkSta: Speed 2.5GT/s (downgraded), Width x2`
— the cap works, but the AMSS jump still reports `RxErr`, `Rollover`, `Timeout`
and `CmpltTO`, then link down. **The phone restarts because the AER recovery
hangs**: the last kernel event is `pci_reset_bus_function+0x1d0`, the pstore is
empty, and the hardware watchdog (`qcom_wdt`, 30 s) resets it; there is no
stale-CPU liveness line. Next: `pci=noaer` to remove the AER reset path and
see whether the phone survives the AMSS jump (Gen1 kept, `.no_m3` kept).

**Run 4 result (noaer, 2026-11-18).** `pci=noaer` did not change the
outcome. The pstore's last line is
`pcieport 0002:00:00.0: unlocked secondary bus reset via:
pci_reset_bus_function+0x1d0/0x1e8`, and the phone reboots via `qcom_wdt`
after the hang. The reset is **not AER**: the controller's link-down
interrupt calls `pci_host_handle_link_down()` →
`pcie_do_recovery(..., pci_host_reset_root_port)` →
`pci_bus_error_reset()` → `pci_reset_bus_function()`, which invokes
qcom's `reset_root_port` callback (`qcom_pcie_reset_root_port`: flush
wait, `qcom_pcie_host_deinit`, `qcom_pcie_host_init`, wait for link).
`pci=noaer` only disables AER error reporting; this path is compiled in
and runs regardless. So noaer is a dead end and is dropped from the next
image. The boot also shows the link re-trains at Gen1 x2
(`PCIe Gen.1 x2 link up`) both at boot and after the first reset.

Next: the CX vote. Stock has `vreg-cx-supply` +
`qcom,vreg-cx-voltage-level = <0xffff 0x100 0x00>` on all three PCIe
nodes; mainline `pcie2` has only `PCIE_2_GDSC`. The mainline idiom is
`required-opps` on the device node (as `sc8280xp` does): genpd parses it
(`genpd_set_required_opp`), and the GDSC domain's performance state
propagates to its parent RPMHPD CX. Test with
`required-opps = <&rpmhpd_opp_turbo>` on `pcie2`, DT-only.

**Run 5 preparation (CX vote, 2026-11-18).** Stock votes VDD_CX to max on
every PCIe node (`vreg-cx-supply` + `qcom,vreg-cx-voltage-level =
<0xffff 0x100 0x0>`); mainline `pcie2` has only `PCIE_2_GDSC`. The
mainline equivalent is the RPMHPD CX domain plus `required-opps`, as
sc8280xp does, but `dev_pm_domain_attach()` attaches only the first power
domain and `pcie-qcom` does not call `devm_pm_domain_attach_list()`, so CX
cannot be attached through `pcie2`. It is attached through GCC instead
(the gcc driver does attach all its domains), which makes every GDSC a CX
subdomain and lets `pcie2`'s GDSC performance state propagate up to CX.
The overlay therefore adds `power-domains = <&rpmhpd 0>` (RPMHPD_CX) to
`clock-controller@100000` and `required-opps = <&rpmhpd_opp_turbo_l1>` to
`pcie2`. Image `recovery-modem-cx.img` (`f2dfafa7…`), Gen1, no `noaer`.
Verified in the packed DTB: required-opps resolves to `opp10`
(`opp-level = <0x1a0>`) and the gcc domain to `rpmhpd` cell 0.

**Run 5 result (CX vote, 2026-11-18).** The vote applies on every boot
(`pm_genpd_summary`: `cx on 416`), and it **removed the AER-recovery
hang**: a boot now runs through several complete recoveries
(`Root Port has been reset` → `PCI slot reset done` →
`AER: device recovery successful` → `PCIe Gen.1 x2 link up`) where every
earlier boot hung in the first `pci_reset_bus_function` and was reset by
`qcom_wdt` at ~60 s.

**Correction (same day):** the `EE: MISSION MODE` read during these runs
was `mhi1`, the **Wi-Fi** (QCA6390 on `0000:01:00.0`, mission mode when
ath11k is up), not the modem. The modem is `mhi0` (SDX55 on
`0002:01:00.0`); today it only cycles **SBL → failed AMSS → SBL**, and
no `wwan0qmi0`/`wwan0mbim0`/`wwan0at0` appeared. Whether the modem
itself reached mission mode in any of today's boots is unverified. With
the autotest disabled, the modem sits in `EE: SECONDARY BOOTLOADER`,
reachable on `/dev/wwan0sahara0`, and the phone stays up.

The autotest's endless retry still ends each boot (~2-3.5 min): the fatal
cycle is `mhi_wwan_ctrl mhi0_SAHARA: Failed to queue buffer` (x16) →
`wwan0sahara0 disconnected` → `mhi-pci-generic: failed to power up MHI
controller` → `PCI error detected, state = 2` → `device recovery started`
→ then a silent wedge (one pstore shows `[dpu error] enc35 frame done
timeout` as the last line) and a watchdog reset with no panic recorded.
During the cycles the modem's internal bridges report
`AER: Multiple Correctable + Uncorrectable (Fatal) Error messages`
(from `0002:ff:1f.7`).

**Correction of an earlier reading:** the `Reached target Shutdown`
lines in the journal are the **user manager** (`systemd --user`, the
`Removed session` teardown after SSH logouts), not system shutdowns.
The boots die silently mid-recovery; they are not clean shutdowns.

The autotest is `enabled`, so every boot restarts the loop and the phone
power-cycles on its own; it is masked on the phone to hold a stable
state (`systemctl mask r8q-modem-autotest.service`, unmask to retest).

**Post-run 5 findings (2026-11-18).**

- **The MHI controller numbering is probe-order dependent and swaps
  between boots**: in earlier runs the modem was `mhi1` (see the quotes
  above), on 2026-11-18 the modem was `mhi0` (SDX55 at `0002:01:00.0`)
  and `mhi1` was the **Wi-Fi** (QCA6390 at `0000:01:00.0`, mission mode
  whenever ath11k is up). Never identify the modem's controller by
  name: resolve it from the PCI path
  (`/sys/devices/platform/soc@0/1c10000.pcie/pci0002:00/0002:01:00.0/mhi*`).
  The phone-side autotest script hardcodes `mhi1`, so its mission-mode
  gate has been reading the Wi-Fi all along; fix it before the next run.
- **Stability with the autotest disabled:** 8 samples over 6 minutes,
  phone alive throughout (uptime 133 s to 452 s, 43-44.8 °C). The reboot
  churn was entirely the autotest's endless retries.
- **A mid-serve stop wedges the modem.** Stopping the loader while the
  modem held a partial image set left it to make its own attempt
  (~216 s): the link dropped, the AER recovery succeeded, and the modem
  ended `EE: DISABLE / MHI state: RESET / Device: Inactive` with no
  sahara port. It does not wait in SBL for a loader that vanished.
- **`soc_reset` does not recover that state.**
  `echo 1 > /sys/bus/mhi/devices/mhi0/soc_reset` produced no kernel
  event, no port, and the state stayed DISABLE. A cold PMIC power cycle
  (full power-off, not a warm reboot) is the only way back to a fresh
  SBL from there.

**Run 6 (one-shot from a cold boot, 2026-11-18).** With the autotest
disabled and the phone cold-power-cycled, a single `r8q-sahara` serve
(apdp → acdb → **qdsp6sw 83 MB** → apps, `HELLO mode=1` after the big
image) **completed the AMSS jump cleanly**: no AER storm, no link-down
recovery, `mhi mhi0: Mission mode doorbell offsets`, and the
mission-mode ports attached (`wwan0qcdm0/mbim0/qmi0/at0`). The loader
exited when the sahara channel dropped (`could not reopen`) — no churn.
The earlier RxErr/CmpltTO storms were the autotest's reopen loop
re-serving a transitioning modem, not the jump itself.

The modem then left mission mode within ~60 s and now cycles on its
own: it retains the images in RAM, re-attempts AMSS, drops the link
each time, and the AP recovers every cycle (the CX vote) back to
`EE: SECONDARY BOOTLOADER`. The phone stays up through the cycles.
This is the flashless-modem pattern: AMSS boots from RAM, asks the host
for its remote services over QRTR, gets no answer (no
rmtfs/pd-mapper/tqftpserv installed) and reboots. **The remaining
blocker is the userspace, not the link.**

**Run 7 (userspace installed, 2026-11-18).** `qrtr`/`rmtfs`/`pd-mapper`/
`tqftpserv` built and installed on the phone. From a cold boot with
`tqftpserv` up and one clean serve, the modem reached mission mode and
**`qrtr-lookup` showed its QRTR services for the first time**: node 3
(the modem) advertising the *Modem embedded file system service* (the
EFS counterpart of `rmtfs`), thermal and time services; node 1 carrying
tqftpserv's TFTP service.

It still dropped back to SBL within a minute, and the cause is now
precise: **`rmtfs` has no shared-memory window**. It starts, fails to
open `/dev/qcom_rmtfs_mem1` (the `qcom,rmtfs-mem` region is not in the
DT and `CONFIG_QCOM_RMTFS_MEM` is not set), and its `/dev/mem` fallback
cannot mmap. The EFS handshake can never complete, so the flashless
modem reboots. `pd-mapper` also exited to its start limit (`no pd maps
available`, no remoteproc bound) — the known caveat; QMI is tried
without it first.

The 6-minute hold watch after the serve: the modem cycled SBL for
~2 minutes (30-90 s samples), then wedged into `EE: DISABLE` and stayed
there for the rest of the watch, with rmtfs never serving a request (its
log never grew past the startup errors).

Next: add `CONFIG_QCOM_RMTFS_MEM=y` and a dynamically allocated
`qcom,rmtfs-mem` reserved-memory region (the address is negotiated with
the modem over QMI, so `alloc-ranges` from free System RAM
(`0xc0000000`, per `/proc/iomem`) instead of a stock hole; stock's map
has none free).

### Run 8 — qcom,rmtfs-mem + rmtfs -r hold test (2026-11-18)

Run 7's precise blocker: the userspace is installed and the modem asks for
its file system service, but `rmtfs` has no shared-memory window to answer
with. Run 8 boots the first kernel that has one: `CONFIG_QCOM_RMTFS_MEM`
moves from `=m` to `=y` and `modem.dtso` reserves a dynamically allocated
2 MiB `qcom,rmtfs-mem` region from free System RAM (commit `467d26e3`). A
correction to run 7's record: the installed kernel was built `=m`, not "not
set" — the prior `g05ae9a4610fe` tarball carried an inert `rmtfs_mem.ko`.
With no region in the DT no device ever existed, so the observation stands
and only the config reading was wrong.

**The one honest caveat, so the result is read right.** The window is raw
physical RAM and `rmtfs` hands that *physical* address to the modem over
QMI. The modem then DMAs to it through `pcie2`, whose `iommu-map` routes the
endpoint to `apps_smmu` SID `0x1d01` (sm8250.dtsi), and this build has
`CONFIG_IOMMU_DEFAULT_DMA_STRICT=y`. That strict DMA domain maps only
DMA-API allocations — the MHI rings work because the host programs IOVAs —
and nothing in mainline maps the rmtfs window into it (`rmtfs_mem.c` does no
DMA mapping, and no in-tree sm8250/sc8280xp board pairs `qcom,rmtfs-mem`
with an IOMMU'd PCIe modem; the in-tree users are integrated-modem boards
with `qcom,vmid`). Stock never had this gap because its MHI DMA domain is a
fixed `0x20000000-0x3fffffff` pool (§9.1), a downstream mechanism. So the
modem's first EFS access to the window is *expected* to raise an `arm-smmu`
context fault naming `SID=0x1d01` at the region's `phys_addr`. That is a
recorded outcome of this run, not a surprise to hide: the dmesg check in
Step 8 exists to catch it, and the fix it points to (an identity/bypass
window for the endpoint, the stock pool's equivalent) is a one-change
follow-up, never a mid-run improvisation.

**Artifacts (laptop-only, rebuilt with `DEVICE=r8q`, packed and verified 2026-11-18):**

- `modules-7.3.0-rc6-omamobile-push1-g05ae9a4610fe.tar.zst` — sha256
  `6f5434e68a72f15cc521b34f7cf46dacb3c5ad9040fc5d6a110d8f97f6ac7647`
  (16,888,783 bytes). The kernel tree is unchanged (HEAD `05ae9a461`), so
  the release string is the same as runs 4-7 and the tarball keeps the
  same filename, without `rmtfs_mem.ko` (built in now via
  `CONFIG_QCOM_RMTFS_MEM=y`, alongside `CONFIG_QCOM_PCI_MSI=y` and
  `CONFIG_TOUCHSCREEN_STMFTS=y`).
- `recovery-modem-rmtfs.img` — sha256
  `a3c8b811a0eb02a1b260b29049fe63ce46c8d9e411dac4053fd524cfe2aa2185`
  (82,694,144 bytes, AVB-signed), packed from `out-r8q-nom3` with
  `tools/r8q-boot pack --overlay modem` and **without** `--dual-boot`:
  `userdata` in the packed `/etc/omamobile-ufs-rw`, the `omamobile-root`
  label gate, no `omamobile.loop=` on the cmdline.
- **`uname -r` cannot prove this boot.** The release string is identical to
  the image on `sda24` today, so NOTES §2's verify-with-uname rule is blind
  here. Proof is the `sda24` readback sha256
  (`a3c8b811a0eb02a1b260b29049fe63ce46c8d9e411dac4053fd524cfe2aa2185`) plus
  `/dev/qcom_rmtfs_mem1` existing after the flash.

Offline checks done 2026-11-18: `modem.dtso` compiles clean with the tree's
`dtc -@`, `fdtoverlay` merges cleanly onto `sm8250-samsung-r8q.dtb`, and
the packed image's embedded DTB contains `rmtfs-region` matching
`sm8250.dtsi`'s reserved-memory cells (`#address-cells = <2>`,
`#size-cells = <2>`; `alloc-ranges = <0x0 0xc0000000 0x0 0x40000000>`,
`size = <0x0 0x200000>`, `no-map`, `qcom,client-id = <1>`).

#### Step 0 — read-only preflight (no approval needed)

The phone must be up in the Arch root; if it is not after run 7's watch,
bring it there first.

```sh
cd ~/Work/omarchy-mobile-s20fe
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'r8q-preflight --json'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/nv-backup -d r8q --check \
  ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'sha256sum /dev/sda24; systemctl is-enabled r8q-modem-autotest.service 2>&1 || true'
grep -E 'CONFIG_QCOM_RMTFS_MEM=|CONFIG_IOMMU_DEFAULT_DMA_STRICT=' \
  ~/omamobile-kernel/out-r8q-nom3/.config
python3 -m py_compile tools/r8q-sahara
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'python3 - --dry-run' < tools/r8q-sahara
```

- **Expect / Pass:** guard `77 UFS partitions read-only`; `15/15 SAME`; the
  current `sda24` sha printed for the record; the autotest reads `masked`
  (its mission-mode gate hardcodes `mhi1`, the Wi-Fi, so it stays masked);
  the finished build's `.config` shows `CONFIG_QCOM_RMTFS_MEM=y` and
  `CONFIG_IOMMU_DEFAULT_DMA_STRICT=y`; `all r8q image sources present and
  readable`.
- **Stop condition:** any NV `DIFFERENT`, guard not ok, missing image
  sources, or the autotest not masked.
- **Rollback:** none. **Risk:** none (read-only).

#### Step 1 — install the rebuilt modules (WRITE — needs go)

`CONFIG_QCOM_RMTFS_MEM` moved from `=m` to `=y`, so the modules tree changes
with the release string held fixed.

```sh
DEVICE=r8q KERNEL_DIR=~/omamobile-kernel/wt-r8q KERNEL_OUT=~/omamobile-kernel/out-r8q-nom3 \
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./bin/omamobile modules-push
```

- **Expect / Pass:** installs
  `/usr/lib/modules/7.3.0-rc6-omamobile-push1-g05ae9a4610fe` — the same
  name as the installed tree, new content without `rmtfs_mem.ko` — and runs
  `depmod`. The "phone runs ..." note will not appear (same release); that
  is expected, and the manifest check is built for exactly this ("a rebuilt
  module under the same release name is fine").
- **Stop condition:** `modules-push` refuses (a module changed by hand
  since the last push). Stop and ask; never set `OMAMOBILE_MODULES_REPLACE=1`
  without a separate decision.
- **Rollback:** the old tree is replaced wholesale and the previous tarball
  is gone under its filename; the way back is the stable image's own release
  tree (`g3667ab368ef9`, already installed on the root). **Risk:** low
  (rootfs write).

#### Step 2 — prepare `/var/lib/rmtfs` (WRITE — needs go; touches no partition)

No package creates this directory or its symlinks (the packaged helper is a
follow-up once the layout is proven), so it is prepared by hand, resolving
each partition by `PARTNAME` in `/sys/class/block/*/uevent`. Never mount,
write or resize these partitions: `rmtfs -r` only ever reads them, and every
modem write stays in its RAM shadow.

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'set -e
  mkdir -p /var/lib/rmtfs
  for n in modemst1 modemst2 fsc fsg; do
    u=$(grep -l "^PARTNAME=$n$" /sys/class/block/*/uevent | head -1)
    [ -n "$u" ] || { echo "$n: PARTNAME not found"; exit 1; }
    d=/dev/$(basename "$(dirname "$u")")
    [ "$(cat /sys/class/block/${d#/dev/}/ro)" = 1 ] || { echo "$n: $d is not ro=1"; exit 1; }
    ln -sfn "$d" /var/lib/rmtfs/"$n"
    echo "$n -> $d (ro=1)"
  done
  ls -l /var/lib/rmtfs'
```

- **Expect / Pass:** four symlinks, each target `ro=1`. Upstream's storage
  table maps `modem_fs1→modemst1`, `modem_fs2→modemst2`, `modem_fsc→fsc`,
  `modem_fsg→fsg`; `mdm1m9kefs1/2/3` and `mdmddr` are **not** in the table,
  so a request for them is logged and rejected ("request for unknown
  partition '…', rejecting") — that log is the discovery step, not a
  failure to hide.
- **The `-o` prefix is unverified.** rmtfs v1.3's `-o`-over-`-P` precedence
  could not be checked offline (the source is not cached on the laptop),
  and run 7 never got past the rmtfs-mem open to exercise it. The foreground
  `-v` run prints every path it opens: if it looks under
  `/dev/disk/by-partlabel/` instead of `/var/lib/rmtfs`, record it and stop
  — the unit or layout follows from that log.
- **Stop condition:** a `PARTNAME` not found, or any target not `ro=1`.
- **Rollback:** `rm -rf /var/lib/rmtfs` (it holds only symlinks).
  **Risk:** low.

#### Step 3 — pack and verify the image (DONE offline 2026-11-18; laptop only)

```sh
KERNEL_OUT=~/omamobile-kernel/out-r8q-nom3 tools/r8q-boot pack --overlay modem \
  ~/omamobile-kernel/out-r8q-nom3/recovery-modem-rmtfs.img
sha256sum ~/omamobile-kernel/out-r8q-nom3/recovery-modem-rmtfs.img
tmpd=$(mktemp -d)
~/omamobile-kernel/out-r8q-nom3/scripts/dtc/dtc -q -@ -I dts -O dtb \
  -o "$tmpd/modem-run8.dtbo" device/r8q/overlays/modem.dtso
~/omamobile-kernel/out-r8q-nom3/scripts/dtc/fdtoverlay \
  -i ~/omamobile-kernel/out-r8q-nom3/arch/arm64/boot/dts/qcom/sm8250-samsung-r8q.dtb \
  -o "$tmpd/r8q-run8.dtb" "$tmpd/modem-run8.dtbo"
~/omamobile-kernel/out-r8q-nom3/scripts/dtc/dtc -q -I dtb -O dts "$tmpd/r8q-run8.dtb" \
  | grep -A9 'rmtfs-region'
rm -rf "$tmpd"
```

- **Expect / Pass:** the pack stages the native root (`userdata`,
  `omamobile-root`, no `omamobile.loop=`) and signs with the AVB footer at
  82,694,144 bytes; the decompiled overlaid DTB shows the `rmtfs-region`
  node with `compatible = "qcom,rmtfs-mem"`, `size = <0x0 0x200000>`,
  `no-map`, `qcom,client-id = <1>`, `alloc-ranges = <0x0 0xc0000000 0x0 0x40000000>`.
  Verified 2026-11-18 (`a3c8b811…`, embedded DTB and ramdisk checked).
- **Stop condition:** pack or `fdtoverlay` errors; the node missing or its
  values wrong (a wrong cells count silently lands the region anywhere —
  the gs201 lesson, checked here against `sm8250.dtsi`'s 2/2 cells).
- **Rollback:** none (nothing written to the phone). **Risk:** none.

#### Step 4 — flash via Download Mode (WRITE — needs go)

Download Mode, not the SSH flasher: the flash takes a full power-off, and
only a cold PMIC cycle returns the modem from run 7's `EE: DISABLE` wedge
(a warm reboot does not, and `soc_reset` does not either). Writes `sda24`
only; `boot`/`sda23` (LineageOS) untouched.

1. Power the phone fully off; enter Download Mode (hold Volume Up + Volume
   Down, plug in USB; or `adb reboot download` if it is in LineageOS).
2. `heimdall detect`, then
   `heimdall flash --RECOVERY ~/omamobile-kernel/out-r8q-nom3/recovery-modem-rmtfs.img --no-reboot`.

- **Expect / Pass:** `Device detected`; `100%` transfer; a clean session
  end.
- **Stop condition:** any Heimdall protocol or write error — do not retry
  blind. A Heimdall flash once left a stale image behind (NOTES §2), so the
  readback in Step 5 is mandatory.
- **Rollback:** `tools/r8q-flash-recovery
  ~/omamobile-kernel/out-r8q-uw/recovery-stable-native.img` (sha256
  `7799b1e2…`, re-verified 2026-11-18 — check it again before flashing).
  **Risk:** medium (recovery slot; single-slot device, the human ready to
  recover).

#### Step 5 — cold boot and first verification (needs go; affects the screen)

Power the phone off and back on — a plain power-on boots `sda24`
([NOTES §24](NOTES.md); the Volume Up + Power combo is not needed); wait
for the USB gadget at `172.16.42.1`.

- **Expect / Pass:** SSH answers; `sha256sum /dev/sda24` equals the recorded
  image sha; `/dev/qcom_rmtfs_mem1` exists; `cat
  /sys/class/rmtfs/qcom_rmtfs_mem1/{phys_addr,size,client_id}` reads
  `client_id 1`, size `0x200000`, and a `phys_addr` inside
  `0xc0000000..0x100000000`; `r8q-preflight --json` guard ok; `/` mounted
  `rw`. That is the proof the new image booted (`uname -r` cannot show it).
- **Seen once before (NOTES §22):** the first boot after a Heimdall flash
  stopped before the USB gadget; one forced restart (Power + Volume Down)
  booted normally. Try that once before calling the image bad, and capture
  the initramfs console if it repeats.
- **Stop condition:** no enumeration after the restart, guard not ok, or no
  `qcom_rmtfs_mem1` device.
- **Rollback:** Step 4 rollback, then boot. **Risk:** medium.

#### Step 6 — userspace up (attended; the read-only test order)

Stream the log first, then start the daemons; `rmtfs` runs in the
foreground with its log on the laptop.

```sh
mkdir -p logs/r8q
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'dmesg -w' \
  > logs/r8q/run8-dmesg.log 2>&1 &
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'systemctl start tqftpserv pd-mapper'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'rmtfs -r -v -P -o /var/lib/rmtfs' 2>&1 | tee logs/r8q/run8-rmtfs.log
```

- **Expect / Pass:** `tqftpserv` up; `pd-mapper` may exit to its start
  limit with `no pd maps available` (no modem remoteproc is bound — the
  known caveat: record it and try QMI without it); `rmtfs` stays up, maps
  `/dev/qcom_rmtfs_mem1` and waits for the modem's EFS service. Its log
  shows the paths it opens (the Step 2 `-o` check) and, once the modem asks,
  every requested partition path.
- **Stop condition:** `rmtfs` exits at startup; any read-write open of a
  partition in its log — stop at once; any oops or UFS error.
- **Rollback:** stop the three services; nothing is persisted (the RAM
  shadow). **Risk:** low.

#### Step 7 — one clean serve (attended; the loader writes only to the modem port)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'python3 - --wait 200 --probe 3 --idle 90' < tools/r8q-sahara 2>&1 | tee logs/r8q/run8-sahara.log
```

- **Expect / Pass:** `HELLO`, the 14-image set over one open channel (`acdb`,
  `qdsp6sw` 83 MB, `apps`, `apdp`, ...), `declined memory-debug` on the
  mode-2 offer, then `EE: MISSION MODE` with the mission ports attached;
  the loader exits when the channel drops (no reopen loop — the autotest
  stays masked).
- **Stop condition:** no HELLO within the wait (the modem may still be
  wedged `DISABLE` if the power cycle did not happen — cold-boot again, do
  not re-serve a wedged modem); a cross-platform image ID (28/30/31/37); a
  `CmpltTO`/`RxErr`/link-down storm.
- **Rollback:** none beyond stopping; the modem may fail to finish
  booting. **Risk:** low.

#### Step 8 — mission-mode checks (read-only)

Resolve the modem's controller from the PCI path, never by name:
`mhi0`/`mhi1` swap between boots (the post-run-5 finding; the autotest's
hardcoded `mhi1` reads the Wi-Fi).

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh '
  m=$(ls -d /sys/devices/platform/soc@0/1c10000.pcie/pci0002:00/0002:01:00.0/mhi* | head -1)
  echo "modem controller: $m"
  cat /sys/kernel/debug/mhi/$(basename "$m")/states
  ls /dev/wwan0*
  qrtr-lookup
  dmesg | grep -iE "arm-smmu|context fault"
  dmesg | grep -iE "CmpltTO|RxErr|Link Down"'
```

- **Expect / Pass:** the PCI-resolved controller in mission mode; the
  mission ports; run 7's QRTR services (node 3's *Modem embedded file
  system service*, thermal and time; node 1's TFTP). The SMMU grep coming
  back clean is the full pass. An `Unhandled context fault ...
  iova=<the Step 5 phys_addr>` with `SID=0x1d01` is the recorded expected
  failure mode — capture the whole two-line FSR report (fsr/iova/fsynr/
  cbfrsynra and the SID) and let the run continue to the hold watch; the
  modem will cycle, and that is the measurement.
- **Stop condition:** none of its own; the hold watch decides.
- **Rollback:** none. **Risk:** none (read-only).

#### Step 9 — six-minute mission-mode hold watch (attended)

Sample every ~30 s for 6 minutes (run 7's watch used 30-90 s samples over
the same span): the debugfs `states` of
the PCI-resolved controller, `ls /dev/wwan0*`, `qrtr-lookup`'s service list,
the rmtfs log's growth — every requested partition path,
`mdm1m9kefs*` included — and the dmesg tail for SMMU and link lines.

- **Pass (full):** the modem holds mission mode for the full 6 minutes,
  `rmtfs` answers every EFS request from the RAM shadow, no SMMU fault, no
  link drop. The userspace wins; SIM/QMI (the
  [MODEM-USERSPACE](MODEM-USERSPACE.md) order) is next.
- **Pass (partial, recorded):** the modem still cycles. With the SMMU fault
  at the window, the blocker is the strict DMA domain and the next change is
  one per boot: an identity/bypass window for the endpoint (the §9.1 stock
  pool's equivalent) in the overlay. With unknown-name rejections in the
  rmtfs log, the storage table or the `-o` layout grows next. Either way,
  the requested-path list is the take.
- **Stop condition:** any read-write open of a partition, oops, UFS error
  handler, the phone leaving the bus, or a watchdog reset — capture what
  exists and stop. After any reset, re-run `tools/nv-backup -d r8q --check`
  (15/15) before anything else.
- **Rollback:** `tools/r8q-flash-recovery
  ~/omamobile-kernel/out-r8q-uw/recovery-stable-native.img` — the daily
  native image, sha256 `7799b1e2…` (verify before flashing; its release's
  modules are already installed on the root).
  `tools/r8q-flash-recovery --stable` restores the older SD-loop image
  (`66fe127f…`, `--dual-boot`): that is the way back for a broken
  `userdata` root, not this run's rollback. **Risk:** low throughout:
  read-only services, RAM-shadow writes, no NV partition ever opened for
  writing.

Record the results in this section with the date, the filled-in sha256s
and the release, quoting only the relevant log lines.

**Run 8 results (2026-11-19, `7.3.0-rc6-omamobile-push1-g05ae9a4610fe`):**

- `r8q-sahara` served all 14 Sahara images cleanly (`END_OF_IMAGE image=40 status=0`)
  and `mhi0` transitioned to `EE: MISSION MODE` (`Mission mode doorbell offsets:
  CHDBOFF=0x300 ERDBOFF=0x700` at `802.372s`; `wwan0qmi0` attached at `802.376s`).
- `Node 3` advertised 12 early QMI services (`15, 17, 21 [EFS], 22 [Time], 23,
  24, 34, 36, 49, 66, 227, 232`; no `WDS/DMS/NAS/UIM` yet), and zero
  `arm-smmu` faults occurred, but `rmtfs -r -v -P -o /var/lib/rmtfs`
  (`logs/r8q/run8-rmtfs.log`) received zero packets from `Node 3`.
- At `818.832s` (+16.46 s after mission mode), `pcieport 0002:00:00.0: Recovering
  Root Port due to Link Down` fired and the modem returned to SBL (`HELLO
  mode=2`, declined memory-debug).
- Deep research identified 4 offline kernel/DT/config causes addressed before
  Run 9:
  1. `drivers/bus/mhi/host/pm.c` (`mhi_pm_mission_mode_transition()`): called
     `__mhi_device_get_sync()` before re-reading `CHDBOFF`/`ERDBOFF` and never
     updated `mhi_cntrl->wake_db` from SBL's offset (`0x3f8`, which landed on
     Channel 31 doorbell instead of `0x6f8`). Fixed by reading/bounds-checking
     `CHDBOFF`/`ERDBOFF` and updating `wake_db` (clearing `wake_set` if moved)
     plus ring doorbell pointers *before* `__mhi_device_get_sync()`.
  2. `drivers/bus/mhi/host/pci_generic.c` (`mhi_samsung_r8q_sdx55_channels`):
     matched stock `live.dts` (`MHI_EVENT_CONFIG_SW_DATA(2, 64)`) for `IPCR`
     channels 20/21 (`64` elements on event ring `2` instead of `8` on ring `0`).
  3. `device/r8q/kernel.config`: added `# CONFIG_QCOM_PD_MAPPER is not set` so
     in-kernel `qcom_pd_mapper` no longer hijacks QRTR `Service 64` without a
     `mdm/modem/root_pd` (`165`) domain.
  4. `device/r8q/overlays/modem.dtso`: added stock `ap2mdm_errfatal2_default`
     (`pm8150l_gpios` `gpio7`: `output-low; input-disable; bias-disable`) to
     `pcie2` `pinctrl-0`.

### Run 9 — Gated Runbook (`r8q-modem-nom3`, MHI `wake_db` + `IPCR` ring 2/64 + no `qcom_pd_mapper` + `ap2mdm_errfatal2`)

**Goal:** Boot `7.3.0-rc6-omamobile-push1-g561090d2799a` with
`recovery-modem-nom3.img` (`4e6d8cdfcbf9da6138b252c13613cfc11a9fb7e528c9b1e0d6257f6e39ff47ff`),
verify `mhi0` stays in `EE: MISSION MODE` with live `rmtfs` / `tftp` traffic or
captures exact in-window diagnostics (`mhi0` debugfs + `qrtr-lookup` +
`dmesg`) if `apps_smmu` (`SID 0x1d01`) faults next.

#### Step 0 — Read-only preflight on currently booted phone (LOW risk)
- **Commands:**
  ```sh
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh '
    uname -r
    r8q-preflight --json
  '
  ```
- **Expect / Pass:** SSH answers on `172.16.42.1`, NV checksums pass (`15/15`,
  zero `ro=0` NV blocks).
- **Stop condition:** Any NV checksum mismatch or unexpected `ro=0` block.
- **Rollback:** N/A (read-only).

#### Step 1 — Push Run 9 kernel modules over USB SSH (MEDIUM risk — WRITE)
- **Approval required:** Ask human before running `modules-push`.
- **Commands:**
  ```sh
  TAR=~/omamobile-kernel/out-r8q-nom3/modules-7.3.0-rc6-omamobile-push1-g561090d2799a.tar.zst
  sha256sum "$TAR"
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" OMAMOBILE_SSH_SHARE=1 \
    ./bin/omamobile modules-push "$TAR"
  ```
- **Expect / Pass:** `sha256sum` matches
  `89fcb4c717534d15c0fd183b367f834d3ce9572e7e09e3fae8468f28289e4e28`;
  `/usr/lib/modules/7.3.0-rc6-omamobile-push1-g561090d2799a` is installed
  without `qcom_pd_mapper.ko` or `rmtfs_mem.ko`. (New release dir, so
  `OMAMOBILE_MODULES_REPLACE=1` is not needed.)
- **Stop condition:** Non-zero exit or sha256 mismatch.
- **Rollback:** `rm -rf /usr/lib/modules/7.3.0-rc6-omamobile-push1-g561090d2799a`
  does not affect the currently booted kernel or daily `out-r8q-uw` modules.

#### Step 2 — Flash `recovery-modem-nom3.img` & cold/warm boot (MEDIUM risk — WRITE)
- **Approval required:** Ask human before flashing `sda24` and before rebooting.
- **Path A (Over USB SSH when already booted into Omarchy Recovery on `userdata`):**
  ```sh
  IMG=~/omamobile-kernel/out-r8q-nom3/recovery-modem-nom3.img
  sha256sum "$IMG"
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/r8q-flash-recovery "$IMG"
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh 'reboot-to recovery'
  ```
  *(Note: if `mhi0` was wedged in `EE: DISABLE` on that boot and warm `reboot-to recovery` does not power-cycle SDX55M `PON`, use Path B's full `poweroff`.)*
- **Path B (Download Mode cold flash — clears `EE: DISABLE`):**
  1. Power off cleanly so `userdata` (`sda36`) unmounts and SDX55M loses `PON`:
     ```sh
     OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh 'poweroff'
     ```
  2. Enter Download Mode (hold **Vol Up + Vol Down** while plugging USB), ensure **only one** `04e8:685d` device is present in `lsusb`, and run `heimdall flash` directly (do not run `heimdall detect` beforehand without `--resume`):
     ```sh
     IMG=~/omamobile-kernel/out-r8q-nom3/recovery-modem-nom3.img
     sha256sum "$IMG"
     heimdall flash --RECOVERY "$IMG" --no-reboot
     ```
  3. Exit Download Mode (**Vol Down + Power** ~7 s) then boot Recovery (**Vol Up + Power** with USB plugged).
- **Expect / Pass:** `sha256sum` matches
  `4e6d8cdfcbf9da6138b252c13613cfc11a9fb7e528c9b1e0d6257f6e39ff47ff`;
  write and readback succeed (`sda24 ro=1`).
- **Stop condition:** Non-zero write exit or readback sha256 mismatch.
- **Rollback:** Flash known-good daily native image:
  `tools/r8q-flash-recovery ~/omamobile-kernel/out-r8q-uw/recovery-stable-native.img`
  (`7799b1e2…`).

#### Step 3 — Verify Run 9 kernel & runtime environment (LOW risk)
- **Commands:**
  ```sh
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh '
    uname -r
    lsmod | grep -E "pd_mapper|rmtfs|mhi|qrtr" || true
    ls -la /dev/qcom_rmtfs_mem* /var/lib/rmtfs/
    dmesg | grep -iE "rmtfs|mhi|pcie|ap2mdm" | tail -n 30
    r8q-preflight --json
  '
  ```
- **Expect / Pass:**
  - `uname -r` prints `7.3.0-rc6-omamobile-push1-g561090d2799a`
  - `qcom_pd_mapper` and `rmtfs_mem` are **not** loaded
  - `/dev/qcom_rmtfs_mem1` exists, `/var/lib/rmtfs/modem_fs1..` symlinks intact
  - NV checksums match, all NV partitions `ro=1`
  - `mhi0` is in `SBL` (`wwan0sahara0` present)
- **Stop condition:** Wrong kernel release, missing `/dev/qcom_rmtfs_mem1`,
  `mhi0` already in `EE: DISABLE`, or any NV check failure.
- **Rollback:** `tools/r8q-flash-recovery ~/omamobile-kernel/out-r8q-uw/recovery-stable-native.img`.

**Run 9 results (2026-11-19, `7.3.0-rc6-omamobile-push1-g561090d2799a`):**

- Pushed `1820` modules via `bin/omamobile modules-push` (`89fcb4c7...`) and
  flashed `recovery-modem-nom3.img` (`4e6d8cdf...`) to `sda24` over USB SSH via
  `tools/r8q-flash-recovery`, then booted straight into it via `reboot-to recovery`
  (zero Download Mode needed).
- Step 3 passed: `uname -r` = `7.3.0-rc6-omamobile-push1-g561090d2799a`,
  `qcom_pd_mapper` and `rmtfs_mem` absent, `/dev/qcom_rmtfs_mem1` and
  `/var/lib/rmtfs/*` intact, all 12 NV partitions `ro=1`, `gpio56` (`out high`),
  `gpio57` (`out low`), `pm8150l gpio7` (`out low`), `mhi0` in `SBL`.
- Step 4 (`logs/r8q/run9-{dmesg,rmtfs,capture}.log`):
  - `r8q-sahara` served all 14 images (`END_OF_IMAGE status=0`), reaching
    `EE: MISSION MODE` (`[   92.270249] mhi mhi0: Mission mode doorbell offsets:
    CHDBOFF=0x300 ERDBOFF=0x700`, `wwan0qmi0` attached `[   92.283188]`).
  - `T+0s`, `T+2s`, `T+5s` debugfs captures confirmed `wake: false`,
    `IPCR(20)` TX advancing (`wp: 0xfffcd030 -> 0xfffcd040 -> 0xfffcd050`),
    and `IPCR(21)` (`er=2, len=0x400`) receiving `18` packets at `T+0s`
    (`wp: 0xfffcc120`, registering the 12 `Node 3` early QMI services), then
    `0` further packets from `Node 3` at `T+2s` and `T+5s`.
  - `rmtfs -r -v -P -o /var/lib/rmtfs` logged `registering services` and QRTR
    control messages (`from: 1:-2`, `bye from 3`), with **zero** `rmtfs` QMI
    requests from `Node 3`, and `qmicli -d /dev/wwan0qmi0 --dms-get-manufacturer`
    timed out.
  - At `[  106.080270]` (**+13.81 s** after mission mode), `pcieport
    0002:00:00.0: Recovering Root Port due to Link Down` fired with zero
    `arm-smmu` faults. (Second `reboot-to recovery` at `11:49:17` hit the
    warm-reboot USB re-enumeration quirk.)
- **Next (Run 10 diagnostic script ready in scratch `run10_diag.py`):**
  1. Monitor `gpio1` (`mdm2ap_errfatal`) and `gpio3` (`mdm2ap_status`) during the
     `0..15 s` window + bind QRTR `Service 64` listener to catch whether
     `Node 3` queries `SERVREG_LOC`.
  2. When SDX55M resets with Sahara `HELLO mode=2`, read the read-only
     `MEMORY_DEBUG` table and small `sfr`/`err`/`dmesg` regions to capture
     SDX55M's exact panic reason.

**Run 10–11 results (2026-11-19, `7.3.0-rc6-omamobile-push1-g561090d2799a`):**

- `run10_diag.py watch` (`logs/r8q/run10-{dmesg,rmtfs,watch,capture}.log`)
  captured live GPIO state transitions across the full Mission Mode window
  without `qmicli`:
  - `gpio56` (`AP2MDM_STATUS`) = `out:high`, `gpio57` (`AP2MDM_ERRFATAL`) =
    `out:low`, `pm8150l gpio7` (`AP2MDM_ERRFATAL2`) = `out:low`, `gpio85`
    (`PERST#`) = `out:high`.
  - At `1586.401`, `gpio3` (`mdm2ap_status`) transitioned `in:high`.
  - SDX55M remained in Mission Mode for **32.2 s** (`2.3x` longer without
    `qmicli`), then at `1618.624` `gpio1` (**`mdm2ap_errfatal`**) asserted
    **`in:high`** for ~0.9 s while `mdm2ap_status` was still `high`, then both
    dropped and `Link Down` fired at `[1619.506844]`. This proves the Mission
    Mode exit is an internal SDX55M software **`ERR_FATAL`** rather than a
    random PCIe electrical drop.
- `run10_diag.py memdump` observed `HELLO mode=0` (not `mode=2`) after `Link
  Down`, matching Run 8b (`logs/r8q/run8b-sahara.log:2-16`) where SBL asks for
  `mdmddr.mbn` (`34`) / `apdp.mbn` (`40`) before offering `HELLO mode=2`
  (`MEMORY_DEBUG`); closing `/dev/wwan0sahara0` on `mode != 2` tore down MHI to
  `EE: DISABLE`.
- Offline comparison against stock `live.dts` and `qdsp6sw.mbn` showed:
  - `qdsp6sw.mbn` uses `QMI RMTFS` (`Service 14`), `SERVREG_LOC` (`Service 64`),
    and `RFS TFTP` (`Service 4096`).
  - Stock `live.dts` dedicates `ER0` strictly to control events (`32` elements),
    puts `SW_DATA` (`256` elements, `intmod=0`) on `ER1..ER3`, `QMI0(14/15)` at
    `64` elements on `ER1` (`UL`) and `ER2` (`DL`), `SAHARA(2/3)` at `128` on
    `ER1`, `DIAG(4/5)` at `64` on `ER1`/`ER3`, and `DUN(32/33)` at `64` on `ER3`.

**Run 12 results (2026-11-19, `7.3.0-rc6-omamobile-push1-g7e390b575f95`):**

- After USB-C replug, verified `uname -r` = `7.3.0-rc6-omamobile-push1-g7e390b575f95`,
  15/15 NV backup match (`nv-backup-20261117-full`, all 12 NV partitions `ro=1`),
  and `DYNAMIC_DEBUG_OK`.
- `run12_diag.py watch` confirmed QRTR `Service 64` (`SERVREG_LOC`) responder works
  for SM8250 DSPs (`(1, 16387)` `avs/audio`, `(5, 13)`, `(9, 14)`, `(10, 9)`).
- `r8q-sahara` served all 14 images -> `EE: MISSION MODE` (`[494.570]`, `IPCR(20/21)`
  + `IP_SW0(46/47)` + `IP_HW0(100/101)` auto-started). `qrtr-lookup` showed both
  `Node 2` (`SDX55M` `apps.mbn`: `IPA control service 49`, `Core sound 20`,
  `RFS 14 inst 2`) and `Node 3` (`qdsp6sw.mbn`), but `qmicli` timed out and
  `rmtfs`/`tqftpserv`/`Service 64` saw zero requests from `Node 2`/`Node 3` before
  `Link Down` fired at `[508.680]` (`+14.11 s`).
- `run12_diag.py memdump` served `apdp.mbn` (`40`) on `HELLO mode=0`, advanced to
  `HELLO mode=2` (`MEMORY_DEBUG`, `is64=False`, `0x8fdbb4e0`), and captured
  `/tmp/sdx55-crash/Summary.txt` + `sbl1_{pre,post}_log.txt`:
  - `MPSS` and `APPS` crash fields were empty; **TrustZone** recorded
    **`TZ reset reason : (6) : TZBSP_ERR_FATAL_NOC_ERROR`** and
    **`AOSS_CC_RESET_STATUS from SDI: (0x803) : SECURE_WDOG_EXPIRE ...`**.
  - Cross-checking `apps.mbn`, `tz.mbn`, and stock `live.dts` showed stock has
    no `IP_SW0(46/47)` and maps `IP_HW0(100/101)` to `ER7`/`ER8` (`512`
    elements) paired with SM8250 IPA (`Service 49`); auto-starting
    `IP_HW0(100/101)` via `mhi_net` on `ER4`/`ER5` drives `apps.mbn` into
    `ipa_per_mhi_start` / `GSI` / `Fatal IPA error - SNOC error!`.
  - Following `memdump` exit, a later MHI reset/recovery at `[621.55]` (`failed
    to power up MHI controller -> PCI error detected, state = 2 -> device
    recovery started`) locked up the display/USB (`[621.61] dpu_encoder_frame_done_timeout`),
    requiring a manual power-cycle before Run 13.

**Run 13 results (2026-11-19, `7.3.0-rc6-omamobile-push1-g1a9e0035a3ad`):**

- Booted `7.3.0-rc6-omamobile-push1-g1a9e0035a3ad` cleanly (`IP_SW0`/`IP_HW0`
  removed; `15/15` NV backup match, all 12 NV partitions `ro=1`).
- `r8q-sahara --idle 5` entered `EE: MISSION MODE` (`[2461.813]`) without the
  `failed to announce new service (from 2:-2)` error, and `Node 3` `(3, 27)`
  queried QRTR `Service 64` for `'tms/pddump_disabled'` (`[2461.818]`).
- Even without `qmicli`, SDX55M still exited Mission Mode at `+13.18 s`
  (`[2474.996]`, Boot #1) and re-booted via `r8q-sahara` into Boot #2
  (`[2478.782]`) where `pcieport 0002:00:00.0` logged AER `RxErr | Rollover |
  Timeout | CmpltTO` at `+16.24 s` (`[2495.026]`) -> `Link Down`.
- `lspci -vv -s 0002:01:00.0` in Mission Mode proved `LnkCtl: ASPM L0s L1
  Enabled` (and `/sys/bus/pci/devices/0002:01:00.0/link/{l0s_aspm,l1_aspm,l1_1_*,l1_2_*}`
  all `1`, forced by `qcom_pcie_enable_aspm()` in `pcie-qcom.c`) despite stock
  `live.dts` declaring `qcom,no-l0s-supported`.
- Second `memdump` confirmed `TZ reset reason : (6) : TZBSP_ERR_FATAL_NOC_ERROR`.

**Run 14 flashed (`7.3.0-rc6-omamobile-push1-g5a9100572bde`, awaiting replug):**

- Kernel commit `5a9100572` (`wt-r8q`, `r8q-modem-nom3`) adds `no_aspm = true`
  to `mhi_samsung_r8q_sdx55_info` and calls `pci_disable_link_state(pdev,
  PCIE_LINK_STATE_ALL)` before `pci_save_state(pdev)` in `mhi_pci_probe()`.
- Pushed `1820` modules (`modules-7.3.0-rc6-omamobile-push1-g5a9100572bde.tar.zst`)
  over SSH, flashed `recovery-modem-nom3.img` (sha256
  `257583d1f8a45f50ef0844a0504c5865baf5e8064e7141b109286c1f205eb868`) to
  `/dev/sda24` with all 12 NV partitions verified `ro=1`, and ran
  `reboot-to recovery`.

#### Step 4 — Attended Run 9 modem bring-up + in-window capture (MEDIUM risk — modem RAM-only, NV `ro=1`)
- **Approval required:** Ask human before starting `r8q-sahara` / modem bring-up.
- **Commands:**
  1. Start laptop-side `dmesg -w`, `tqftpserv`, and line-buffered
     `rmtfs -r -v -P -o /var/lib/rmtfs` logging into `logs/r8q/run9-*.log`.
  2. Verify `/sys/kernel/debug/mhi/mhi0/{states,channels,events}` exists.
  3. Trigger `r8q-sahara` and immediately poll/snapshot `mhi0` debugfs,
     `qrtr-lookup`, and `qmicli -d /dev/wwan0qmi0 --dms-get-manufacturer` within
     the `0..20 s` window after `EE: MISSION MODE`:
     ```sh
     # On phone (scripted): start r8q-sahara -> on MISSION MODE dump states/channels/events,
     # qrtr-lookup, qmicli --dms-get-manufacturer, and capture dmesg for arm-smmu / Link Down.
     ```
- **Expect / Pass:**
  - `rmtfs -r -v -P -o /var/lib/rmtfs` logs real `rmtfs` requests from `Node 3`
  - `qmicli` returns `QUALCOMM INCORPORATED` (or `WDS/DMS/NAS/UIM` appear in
    `qrtr-lookup`)
  - No `pcieport 0002:00:00.0: Recovering Root Port due to Link Down`
  - **Next diagnostic if `apps_smmu` faults:** `dmesg` shows `arm-smmu`
    unhandled context fault (`SID 0x1d01`) — expected next step per Run 8 /
    SMMU plan (`MODEM-PLAN.md` lines 1130–1146), not an NV risk.
- **Stop condition:** `Link Down` repeats, unexpected kernel oops/panic, or
  `PCIE` fails to recover.
- **Rollback:** Power off phone, then (if needed) flash `out-r8q-uw/recovery-stable-native.img` in Download Mode.

**Resolution (2026-11-18).** The root now lives on `userdata` (`sda36`, ext4
label `omamobile-root`, 105 GiB), installed with
[RUNBOOK-USERDATA-ROOT](RUNBOOK-USERDATA-ROOT.md) and verified: `systemd`
running, Hyprland up, exactly one writable UFS partition. The SD card is no
longer in the boot path, so its drop at modem power-on is now harmless. The
normal-boot test can be repeated with the `out-r8q-msi` kernel (native image +
its modules in the root) — that is the next run, and it is still attended.

**Next, in order.**

1. ~~**Move the root to `userdata` (UFS).**~~ **Done** (2026-11-18): the root is
   on `userdata`; the descriptor's `UFS_RW="userdata"` and the label-gated
   native image are in place. Repeat the modem test against it.
2. **Or model a modem 3.3 V load switch/rail** from the schematic, if the
   hardware has one; the stock DT does not describe one, so this needs the
   board schematic, not just the DT.
3. **Then the userspace.** `ModemManager 1.24.2-2` is installed; the kernel QRTR
   name service is in `qrtr.ko`. `qrtr`, `rmtfs`, `pd-mapper` and `tqftpserv`
   are researched in [MODEM-USERSPACE](MODEM-USERSPACE.md): upstream tags,
   the r8q-specific `rmtfs -r -P -v` (never `-s`), the by-partlabel and
   `mdm1m9kefs*` caveats, and the read-only test order. The SIM/QMI test waits
   for a link that survives the AMSS.

---

## 13. Stage 5 — SFR capture, `remotefs_sahara.c:850`, and SAHARA-in-AMSS (2026-11-19)

### 13.1 What Runs 15–19 added (kernel `7.3.0-rc6-omamobile-push1-g238696e3884c-dirty`)

Three changes on `r8q-modem-nom3` (`wt-r8q`, uncommitted on top of `g238696e3884c`), all
verified live in Run 19 (`logs/r8q/run19-*.log`):

1. **MHI SFR (Subsystem Failure Reason).** `MHI_CMD_SFR_CFG` (opcode 73) support in
   the MHI host (`common.h`, `internal.h`, `init.c`, `main.c`, `pm.c`,
   `include/linux/mhi.h`) with `mhi_cntrl->sfr_len = 256` for `samsung,r8q`
   (`pci_generic.c`): a 256-byte DMA buffer configured at mission-mode entry
   (`mhi_init_sfr()`), logged and freed at power-down, readable at
   `/sys/bus/mhi/devices/mhi0/sfr`. The SDX55M DMA's its exact crash string there
   during the ~0.9 s `mdm2ap_errfatal` (gpio1) window before the `PS_HOLD` reset.
2. **QRTR HELLO race fix** (`net/qrtr/af_qrtr.c`): the name service announces all
   local services immediately when a remote HELLO arrives — all 18 services on
   Node 2 (APSS) and Node 3 (MPSS) now enumerate at T+0 of mission mode, with zero
   "failed to announce new service" errors.
3. **`mhi_pci_recovery_work` uses `mhi_async_power_up()`:** SBL idle recovery no
   longer times out after 50 s and locks up display/USB (Run 12's `[621.55]`
   failure mode). Run 19 exercised it live: AER link-down at `[157.2]` → slot
   reset → `device recovery started` → back to `EE: SECONDARY BOOTLOADER` at
   `[158.260]` in ~1 s, display and USB unaffected.

**Run 19 (2026-11-19).** `r8q-sahara --wait 25` served the image set, mission mode
entered at `[133.776]` (`Mission mode doorbell offsets: CHDBOFF=0x300 ERDBOFF=0x700`,
`MHI SFR configured (iova=0x1fff3000 len=256)`), `rmtfs`/`tqftpserv` saw no requests,
and at `[157.210]` (**+23.4 s** after mission mode) the SFR buffer captured the exact
APSS crash reason before the reset:

    ssr:AP:remotefs_sahara.c:850:Assertion remotefs_sahara_info.sahara_status == SAHARA_END_OF_IMG_TRANSFER fail:

### 13.2 Why the assert fires (apps.mbn RE, 2026-11-19)

`apps.mbn` (SDX55M APSS) ships `remotefs_sahara.c`, a Sahara memory-debug client on
MHI channels 2/3 (`SAHARA`). RE of `0x808a89ae..0x808a92a0` (literal pool at
`0x809217a4`) shows `remotefs_sahara_memory_debug()` sets
`sahara_state = SAHARA_MEM_DBG_START`, builds a 48-byte `HELLO` in mode 2
(`SAHARA_MODE_MEMORY_DEBUG`) and transmits it on channel 3 with a 5000 ms timeout,
then waits for `HELLO_RESP` on channel 2. Our table declared SAHARA
`ee_mask = BIT(MHI_EE_SBL)` only, so at the SBL → AMSS transition
`mhi_pm_mission_mode_transition()` destroys the SAHARA MHI device — the destroy
pass runs with the *old* EE and `mhi_unprepare_from_transfer()` resets both
channels — the transmit fails, `sahara_status` never reaches
`SAHARA_END_OF_IMG_TRANSFER`, and APSS asserts at line 850. That assert resets the
whole modem and wipes the very crash data (MPSS reason, `err_fatal`, ULogs) the
memory-debug session was supposed to deliver — which is why Run 12's post-reset
crashdload capture found empty MPSS/APPS fields. The shipped client using ch 2/3
in AMSS means the stock host table keeps them valid in AMSS; ours did not.

### 13.3 The Stage 5 change (Run 20, same worktree)

- `drivers/bus/mhi/host/pci_generic.c`: new
  `MHI_CHANNEL_CONFIG_UL/DL_SBL_AMSS` macros
  (`ee_mask = BIT(MHI_EE_SBL) | BIT(MHI_EE_AMSS)`) and the r8q table entries for
  channels 2/3 use them. The transition still destroys and re-creates the SAHARA
  port (fresh channel, fresh `mhi_wwan_ctrl` port at the same
  `/dev/wwan0sahara0` node), now valid in AMSS. **Module-only change** — the
  `sda24` recovery image is unchanged, and `mhi_pci_generic.ko` can be reloaded
  live.
- `run17_diag.py memdump --after-mission SECONDS` (source: scratch
  `run17_diag.py`, deployed `/usr/local/bin/`): waits for `mhi0` MISSION MODE,
  then opens the fresh port and answers the in-AMSS `HELLO mode=2` — accepting
  the memory-debug session that the SBL loader deliberately declines — reading
  the debug table and dumping every non-DDR region, the ULog list, `mhi_ctx`,
  `pcie_ctx`, `smem_head`, `tz_data` into `/tmp/sdx55-crash/`.
- `r8q-sahara` (source: scratch `r8q-sahara.py`): once its SBL session has
  started, an EIO now means the EE transition tore the port down — it exits
  instead of reopening, so it cannot steal the recreated port from the memdump
  listener.

### 13.4 Run 20 gated runbook — SAHARA-in-AMSS + in-mission-mode dump capture

Runs on the phone as it stands (SBL, USB up). The only shared-storage write is the
same-release modules replace; **no `sda24` flash, no reboot**. Same userspace set
as Run 19 (`rmtfs -r -P -v`, `tqftpserv`, `run17_diag.py watch`, no `pd-mapper`),
so the only delta is the channel masks plus the listener.

#### Step 0 — read-only preflight (LOW risk)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh '
  uname -r
  cat /sys/kernel/debug/mhi/mhi0/states
  cat /sys/bus/mhi/devices/mhi0/sfr
  r8q-preflight --json
'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/nv-backup -d r8q --check \
  ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
```

- **Expect / Pass:** `-dirty` kernel; `EE: SECONDARY BOOTLOADER`; NV backup
  15/15 `SAME`; `r8q-preflight --json` reports only `sda36` writable (the
  approved `UFS_RW="userdata"` root — the guard's `ok:false` names no other
  partition).
- **Stop condition:** any NV mismatch or any `ro=0` block besides `sda36`.

#### Step 1 — push the rebuilt modules (MEDIUM risk — WRITE, needs go)

```sh
sha256sum ~/omamobile-kernel/out-r8q-nom3/modules-7.3.0-rc6-omamobile-push1-g238696e3884c-dirty.tar.zst
KERNEL_DIR="$HOME/omamobile-kernel/wt-r8q" KERNEL_OUT="$HOME/omamobile-kernel/out-r8q-nom3" \
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" OMAMOBILE_SSH_SHARE=1 \
  ./bin/omamobile modules-push
```

- **Expect / Pass:** same-release in-place replace (the phone runs the same
  release and its tree matches the last push's manifest, so no
  `OMAMOBILE_MODULES_REPLACE=1` is needed or wanted).
- **Stop condition:** any refusal — do not force it without understanding why.
- **Rollback:** none needed; the running kernel keeps its loaded modules until
  Step 3 re-probes.

#### Step 2 — deploy the updated tools (LOW risk — `/usr/local/bin` only)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'cat > /usr/local/bin/run17_diag.py && python3 -m py_compile /usr/local/bin/run17_diag.py' \
  < "$HOME/.gemini/antigravity-cli/brain/e4be2a24-e1c7-43ec-a0aa-8d1b484d6e83/scratch/run17_diag.py"
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'cat > /usr/local/bin/r8q-sahara && python3 -m py_compile /usr/local/bin/r8q-sahara' \
  < "$HOME/.gemini/antigravity-cli/brain/e4be2a24-e1c7-43ec-a0aa-8d1b484d6e83/scratch/r8q-sahara.py"
```

#### Step 3 — live MHI reload with the new channel table (MEDIUM risk — modem only)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh '
  pkill -x rmtfs 2>/dev/null || true
  pkill -x tqftpserv 2>/dev/null || true
  pkill -f "run17_diag.py" 2>/dev/null || true
  echo 0002:01:00.0 > /sys/bus/pci/drivers/mhi-pci-generic/unbind
  sleep 1
  modprobe -r mhi_pci_generic
  modprobe mhi_pci_generic
  sleep 3
  cat /sys/kernel/debug/mhi/mhi0/states
  ls -l /dev/wwan0sahara0
'
```

- **Expect / Pass:** `mhi0` re-probes with the new table and lands back in
  `EE: SECONDARY BOOTLOADER` (the SDX55M stays powered; the SBL survives host
  MHI re-init the same way it survives AP reboots).
- **Stop condition:** unbind hangs (SSH still answers) or `EE: DISABLE` after
  re-probe → stop and recover with a reboot (human at the phone; the warm-reboot
  USB re-enumeration quirk may need one replug).
- **Risk:** display/USB are untouched (separate controller); worst case is a
  wedged modem driver, recovered by reboot.

#### Step 4 — Run 20 capture (attended; modem RAM only, NV `ro=1`)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh '
  rm -rf /tmp/sdx55-crash /tmp/run20-*.log
  nohup dmesg -w > /tmp/run20-dmesg.log 2>&1 </dev/null &
  nohup rmtfs -r -P -v > /tmp/run20-rmtfs.log 2>&1 </dev/null &
  nohup tqftpserv -d > /tmp/run20-tqftpserv.log 2>&1 </dev/null &
  nohup python3 -u /usr/local/bin/run17_diag.py watch > /tmp/run20-watch.log 2>&1 </dev/null &
  nohup python3 -u /usr/local/bin/run17_diag.py memdump --after-mission 90 --wait-sec 150 \
    > /tmp/run20-memdump.log 2>&1 </dev/null &
  python3 -u /usr/local/bin/r8q-sahara --wait 30 > /tmp/run20-sahara.log 2>&1
'
```

Then poll for ~2 min: `cat /sys/kernel/debug/mhi/mhi0/states`,
`/sys/bus/mhi/devices/mhi0/sfr`, `tail /tmp/run20-memdump.log`, and — the decisive
check — `ls -l /dev/wwan0sahara0` **in mission mode** (the node used to vanish).

- **Expect / Pass — any of:**
  - **A:** at ~+20-25 s the memdump log shows `HELLO ... mode=2` → the debug
    table → regions saved to `/tmp/sdx55-crash/` **without a modem reset**. Stream
    the dump + logs to `logs/r8q/run20-*` and read the MPSS crash reason — this
    is the data every prior run lost to the `:850` reset.
  - **B:** no memory-debug offer and `gpio1` never asserts for 60+s — the closed
    channels were themselves the +23 s trigger; proceed to pd-mapper/rmtfs work
    in a live mission mode.
- **Stop condition:** the SFR prints a *new* assert line (progress — capture it
  and iterate), an unexpected kernel oops, or any NV `ro=0`.
- **Rollback:** `tools/r8q-flash-recovery --stable` restores the verified
  no-modem baseline if the modem work needs to be abandoned.

#### After the run

- `tools/nv-backup -d r8q --check ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full`
  (always, per §1).
- Record the outcome here with the kernel release; commit the Stage 5 kernel
  work (`SFR`, QRTR fix, `mhi_async_power_up`, SAHARA `SBL|AMSS`) on
  `r8q-modem-nom3` once the human signs off.

**Run 20 results (2026-11-19, live module reload, no reboot, kernel
`7.3.0-rc6-omamobile-push1-g238696e3884c-dirty`).**

- Steps 1-3 executed as written: same-release modules replace (tarball
  `809b95ff…`), `/usr/local/bin` tool deploy, unbind → `modprobe -r` →
  `modprobe mhi_pci_generic` — all clean, `sda24` untouched, NV 15/15 `SAME`
  before and after, display/USB unaffected throughout.
- The serve completed (14 images, `apps.mbn` via `mode=1`) but the modem
  died **~0.3 s after the AMSS handoff**: AER `CmpltTO → Link Down` at
  `[9710.8]`, no `gpio1` ERRFATAL pulse, no mission-mode transition (no
  doorbell-offsets line, SFR never configured), AER recovery back to SBL in
  ~1.9 s. First occurrence of an *instant* handoff death — runs 17-19 all
  had +13-23 s AMSS windows.

**Run 21 results (merged lifecycle tool, same kernel, no reboot).**

- `tools/r8q-sahara` rewritten into stock-`mdm_helper` shape: one fd held
  across the whole lifecycle, EIO → reopen the AMSS-re-created port, `HELLO
  mode=2` accepted and served through `run17_diag.py`'s table walker, and a
  `RESET` sent after each completed dump (the SBL crashdload client waits
  for it — without it the SBL sits forever; a bare `RESET` probe also
  revived a wedged SBL client, `RESET_RESP` received). Deployed to the
  phone; the repo copy is the source of record.
- The SBL crashdload flow is now served end-to-end for the first time:
  `apdp` → `HELLO mode=2` → full 32-entry table (`2.87 MB`: Summary,
  `sbl1_{pre,post}_log`, OCIMEM, AOP/DCC regions, `DDR CS0` listed) →
  `RESET` → clean normal boot. The post-crash `Summary.txt` again: MPSS and
  APPS crash fields wiped by the reset, `TZ reset reason : (6) :
  TZBSP_ERR_FATAL_NOC_ERROR`, `SECURE_WDOG_EXPIRE`, PS_HOLD warm PON.
- **The crash loop is a warm-boot pathology:** every modem boot since the
  phone's 18:19 power-on (the modem never lost power) dies **~250 ms into
  AMSS** — `gpio3` (`mdm2ap_status`) goes `in:high` at AMSS entry,
  `gpio1` (`mdm2ap_errfatal`) pulses ~250 ms later, no host mission-mode
  transition runs (states never show MISSION MODE, SFR stays `empty`, no
  doorbell lines in dmesg). Cold boots (runs 9-19 first boots) gave +13-23 s
  windows with a completed transition. Stock never warm-resets this modem
  (`esoc` cuts its power rails), so the instant death is a warm-cycle
  artifact, not the `remotefs_sahara` story of §13.2.
- Logs: `logs/r8q/run20-*.log`, `run21*.log`, `run20-21-logs.tgz`; two dump
  sets pulled to the laptop (run 20's and the warm-loop's, both stale, both
  `TZBSP_ERR_FATAL_NOC_ERROR`).

### Gotcha (2026-11-20): AER's soc reset lands the modem in EDL, and
### the next probe times out

`mhi_pci_reset_prepare()` calls `mhi_soc_reset()` as part of the PCI
error-recovery sequence, and the r8q profile has `.edl_trigger = true`:
after a crash whose AER slot reset runs, the modem can sit in EDL, and
any subsequent `mhi-pci-generic` probe fails with
`failed to power up MHI controller ... -110` (the power-up waits for
SBL). Observed after stopping the crash loop mid-cycle and re-probing:
debugfs loses `mhi0`, `lspci` still shows the function, and no unbind/
rebind cycle recovers it. **Recovery: power-cycle the phone** (S-Boot
re-PONs and re-initializes the modem; the next boot probes a fresh
SBL). Do not unbind/rebind a modem that just went through an AER
slot reset - check `dmesg | tail` for `reset`/`-110` first.

**Run 26 (2026-11-20): the DIAG handshake is silent too.** The client
opened `/dev/wwan0qcdm0` at mission entry, sent `DIAG_CTRL_MSG_REG`
(catch-all) and `DTR`, and received **nothing** until the +32.4 s death
(EIO at the reset). Same for the QRTR replies our fake Service-64
sends: no follow-up queries ever come back, consistent with the
modem not receiving them. **The next discriminator (Run 27, prepared):
the UL channel ring state** - our QRTR/DIAG packets queue into UL
rings (IPCR ch20, DIAG ch4); if the device never consumes them, the
debugfs `channels` view will show `wp` ahead of `rp`, proving
host-to-device channel data is dead (the command ring demonstrably
works: the SFR config is accepted and the SFR buffer is DMA'd back).
That would explain every silent service at once - the modem gets none
of our answers (servreg, diag, QMI), its clients time out on their own
deadlines, and the last one asserts `remotefs_sahara.c:850` at +32 s.
Run 27 was launched but the modem had landed in EDL from the previous
loop's AER reset; the UL-ring probe runs after the power-cycle
recovery.

**Run 27 (2026-11-20, after the power cycle): UL ring freeze PROVEN.**
Through the whole mission window (1 Hz debugfs snapshots): DIAG(4) UL
ring `rp` frozen at element 1 with `wp` at element 4 (3 unconsumed
TREs - our REG/DTR/DIAGMODE handshake), IPCR(20) `rp` frozen with 8
unconsumed TREs (our QRTR replies), from mission entry to the +32.4 s
death. Device-to-host on the same channel pair works. Mainline also
validates the channel-START completion code
(`mhi_update_channel_state`, main.c:1420: `ccs != MHI_EV_CC_SUCCESS`
fails the prepare), so the frozen rings are not silently-rejected
STARTs: the device accepted them (the ports appeared) and never
consumed. The starvation chain is proven end-to-end: every silent
service (servreg, DIAG, QMI) is the modem not receiving our answers,
and its own remotefs_sahara deadline fires the :850 assert at +32 s.

**Gotcha: the WiFi chip is a second MHI controller in debugfs.** The
S20 FE's QCA6390 WLAN (ath11k_pci, `0000:01:00.0`) creates `mhi1`
alongside the modem's `mhi0` - and it prints the same
`Mission mode doorbell offsets: CHDBOFF=0x300 ERDBOFF=0x700` because
our klein-derived re-read patch is in the shared MHI core. It is a
healthy, working MHI mission-mode device on the same phone: a free
control experiment. Never hardcode `mhi0` when reading
`/sys/kernel/debug/mhi/` - find the modem by a channel name only it
has (SAHARA/DIAG/IPCR).

**Run 29 (2026-11-20): the doorbell-delivery discriminator - reads
back PROVEN, offsets PROVEN RIGHT, the AMSS just never acts.** A
read-only userspace probe (`/usr/local/bin/r8q_mmio_probe.py`, source
in the antigravity scratch) mmap'd BAR0
(`/sys/bus/pci/devices/0002:01:00.0/resource0`, 4 KB) and sampled the
control region, the channel doorbells, BHI EXECENV (exact EE phase)
and the debugfs ctxt at 4 Hz, sweeping the whole BAR for known
doorbell values every 8 s. Results from a clean SBL->AMSS lifecycle:

- EE timestamps: SBL at +271.9, AMSS at +274.6, death at +307.5
  (mission lifetime 32.9 s, the bug's signature, again).
- **CHDBOFF reads 0x300 in SBL and in AMSS** - the "0x0 -> 0x300"
  move the klein patch exists for NEVER HAPPENS on r8q; our re-read
  is a no-op here and the SBL doorbells (Sahara ch2/3, demonstrably
  consumed) are at the same 0x300 window as AMSS.
- **Doorbell registers read back the exact values the kernel wrote,
  through the healthy window**: `db[ch4]@0x320 = 0x1e3ba040` (the DIAG
  ctxt wp), `db[ch20]@0x3a0 = 0x1f26a060` (the IPCR ctxt wp),
  `db[ch2]@0x310 = 0x1fff35d0` (SAHARA), `CRDB@0x70 = 0x1fff4070`.
  The wrong-offset / dead-space / XPU-blocked doorbell theory is
  DEAD: our writes land in live registers at the published window.
- The UL freeze is captured in the same samples: `DIAG rp` frozen at
  `0x100000001`, `IPCR rp` frozen at `0x200000001` (the device's own
  ctxt writes - its DMA path into host memory works), wp frozen at
  elem 4/6 from entry to death.
- The control region survives the EE switch unchanged (REGLEN 0x100,
  CFG 0x40b80, the power-up-programmed ring pointers at 0x58/0x60/
  0x68 all stable) - consistent with the cmd ring working across
  the jump.

**Where that leaves the root cause:** the device receives our
doorbells (they sit in its registers), accepted our channel STARTs
(CC_SUCCESS), DMA-writes our ctxt, and simply never fetches UL ring
elements in AMSS. Whatever stock does that arms the AMSS UL fetch
path - a ctxt CHSTATE write the host must make, an MHICFG/doorbell-
mode config step, a post-EE channel RESET+re-START, a doorbell
re-ring with the device's expected format - is the remaining
hypothesis space. The vendor msm-4.19 mission-mode flow is being
compared against ours to name it (Run 28's partial data - a live
CRDB readback mid-crash - already proved the readback method valid;
its full story was lost with the /tmp power cycle, superseded by
Run 29).

### Run 22 runbook — cold-boot lifecycle attempt (2026-11-19)

Same kernel, same tools, no push, no flash. The only difference from run 21
is a cold modem power-on: the phone must be powered off once so the SDX55M
loses PON (the warm boots above cannot be recovered any other way).

#### Step 1 — power off and back on (WRITE — needs go; affects the phone)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh 'poweroff'
```

Then power the phone back on (replug USB once Linux is up if it does not
re-enumerate — the known warm-reboot quirk).

#### Step 2 — preflight and launch (read-only + `/usr/local/bin` only)

```sh
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh '
  uname -r; cat /sys/kernel/debug/mhi/mhi0/states; cat /sys/bus/mhi/devices/mhi0/sfr
'
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/nv-backup -d r8q --check \
  ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full
```

Expect: SBL (fresh cold boot), NV 15/15 `SAME`. Then start the set from
§13.4 Step 4 but with the merged loader:

```sh
nohup python3 -u /usr/local/bin/run17_diag.py watch  > /tmp/run22-watch.log 2>&1 </dev/null &
nohup rmtfs -r -P -v                            > /tmp/run22-rmtfs.log  2>&1 </dev/null &
nohup tqftpserv -d                              > /tmp/run22-tqftp.log  2>&1 </dev/null &
nohup python3 -u /usr/local/bin/r8q-sahara --wait 240 --idle 120 \
                                                 > /tmp/run22-sahara.log 2>&1 </dev/null &
```

- **Expect / Pass:** the run-19 cold-boot signature: `Mission mode doorbell
  offsets` + `MHI SFR configured` in dmesg, `/dev/wwan0sahara0` re-created and
  re-opened by the loader at the transition, then at ~+20-25 s the live
  `HELLO mode=2` from `apps.mbn`'s `remotefs_sahara` — accepted, dumped with
  **non-empty** MPSS/APPS crash fields into `/tmp/sdx55-crash/`, `RESET`
  sent, and the modem **staying in mission mode** past the +23 s wall for
  the first time.
- **Stop condition:** the instant (~250 ms) death on a *cold* boot (kills
  the warm-cycle theory — capture dmesg + SFR and stop), any NV mismatch, or
  an unexpected oops.
- **Rollback:** restore `recovery-stable-20261122.img` (`stable-image.conf`) from Download Mode with Heimdall if modem work must stop (see [PORT-PLAN.md](PORT-PLAN.md) Single-Slot Safety Checklist).

**Run 22 results (2026-11-19, cold boot after poweroff, kernel
`7.3.0-rc6-omamobile-push1-g238696e3884c-dirty`).**

- The cold boot reproduced the run-19 signature exactly: the mission-mode
  transition completed (`EE: MISSION MODE` ~69 s after boot, the loader's fd
  EIO'd at the transition destroy and re-attached to the re-created port),
  the AMSS window ran **+40 s**, and the SFR armed on the cold boot caught
  the same crash reason: `ssr:AP:remotefs_sahara.c:850:…`. NV 15/15 `SAME`.
- So with the `SBL|AMSS` mask, the host re-created and held the SAHARA port
  open through the whole window — and the remotefs_sahara transmit **still
  failed device-side**. The destroy pass in `mhi_pm_mission_mode_transition()`
  runs `mhi_unprepare_from_transfer()`, which **resets the channel on the
  device as well**; apps.mbn's AMSS expects the SBL-opened channel to have
  survived the EE switch. Stock's msm-4.19 has no destroy pass at its
  mission-mode transition at all (`mhi_create_devices()` only *adds* —
  verified in `vendor-r8q/drivers/bus/mhi/core/mhi_pm.c:492-583`), which is
  why stock's `mdm_helper` keeps one `/dev/mhi_SAHARA` fd across the whole
  lifecycle.
- The post-crash loop resumed and was serviced cleanly (crash → SBL
  crashdload → dump → RESET), and the warm-cycle instant deaths continue on
  warm boots only. Logs: `logs/r8q/run22-*.log` (laptop copy pending),
  `/tmp/run22-*.log` on the phone.

### Stage 5b — preserve channels that survive an EE transition (2026-11-19)

- `drivers/bus/mhi/host/main.c` (`mhi_destroy_device`): with an execution
  environment passed in `data`, destroy only devices whose channels are
  **not valid in it** (the old logic destroyed everything that "started in
  the old EE", which included any channel valid in both).
- `drivers/bus/mhi/host/pm.c` (`mhi_pm_mission_mode_transition`): pass the
  **new** EE to the destroy pass. A `SBL|AMSS` channel now carries its state
  across the SBL → AMSS switch — no `device_del`, no
  `mhi_unprepare_from_transfer`, no channel RESET — so the host fd stays
  valid across the jump and apps.mbn's `remotefs_sahara` finds the channel
  alive, as on stock. SBL-only channels are still destroyed (they do not
  match the new EE), so tables without dual-mask channels behave exactly as
  before.
- Run 23 = the Run 22 runbook unchanged, on a build carrying this fix
  (module-only again: `mhi.ko`). The expected pass: at ~+20-40 s the loader
  receives the live `HELLO mode=2` **on the same fd it opened in SBL** —
  no EIO, no reopen — and captures the first pre-reset MPSS/APPS crash
  fields.

**Run 23 results (2026-11-19 evening, warm reboot, Stage 5b live).**

- The fix works exactly as designed: the mission transition completed
  (`[39.715] Mission mode doorbell offsets`, `MHI SFR configured`) with **no
  `wwan0sahara0 disconnected` line** — the destroy pass skipped the
  surviving channel, the loader's SBL fd rode through untouched, and the
  AMSS ports (`qcdm/mbim/qmi/at0`) attached alongside it.
- The modem still died at **+32.9 s** with the same SFR string
  (`ssr:AP:remotefs_sahara.c:850`), and the loader received **nothing**
  during the window.

**Run 24 results (5 Hz debugfs poller + raw qcdm read).**

- Every mission-window sample across multiple crash-loop cycles:
  `pending packets: 0`, event rings drained; the last nominal sample
  (`441.27`) flips directly to `Linkdown or Error Fatal Detect` at
  `441.48`. The raw DIAG port read returned 0 bytes (the DIAG stream needs
  a client handshake before it flows).
- Conclusion: **the `remotefs_sahara` transmit never reached any host
  ring** — with the host channel provably untouched and alive. The `:850`
  assert is the modem's own crash handler failing while the modem dies,
  not a host-channel fault, and the live memory-debug session cannot be
  answered: the crash is a bus-level death.

### Strategic conclusions (2026-11-19 evening)

1. **The +16-40 s death is a modem-internal NOC-level fault.** Every
   crashdload `Summary.txt` since run 12 — including run 20's instant
   handoff death and every loop cycle — records
   `TZ reset reason : (6) : TZBSP_ERR_FATAL_NOC_ERROR` +
   `SECURE_WDOG_EXPIRE` with a PS_HOLD warm reset, and the MPSS/APPS
   crash fields wiped. A NOC error kills the bus, so the crash handler's
   dump TX fails with it; the SBL-phase crashdload capture (which the
   lifecycle loader now takes cleanly every cycle) is the postmortem.
2. **MPSS PDR starvation is unlikely.** The harvested stock
   `/vendor/firmware_mnt/image/` (stock's own `firmware_class.path`) has
   `adspr/adspua/cdspr/slpir/slpius` PD maps and **no modem map at all** —
   stock's kernel service-locator answers the modem's servreg queries
   with nothing modem-specific, i.e. our QRTR-64 fake is stock-equivalent.
   And the run-19/23 watches show MPSS querying `tms/pddump_disabled` once
   at mission entry, getting its answer, then no retries before death.
3. **The host side is now stock-shaped everywhere we can verify:** the
   channel survives the EE switch (Stage 5b), the SFR is armed and
   captures the reason string every crash, the lifecycle loader serves
   SBL images, accepts and dumps memory-debug tables, and closes them
   with the RESET the SBL client waits for.

### Format research (2026-11-19, public sources)

- **DCC SRAM:** the descriptor walk is fully public — Qualcomm's own
  GPL parser [`quic/dcc-parser`](https://github.com/quic/dcc-parser)
  (`dcc_parser.py --v2`) plus the `dcc_v2.c` driver define it: `0xC000…`
  words are link descriptors (offset/length capture pairs), `0x80000000`
  a read-modify-write (skip mask+value), address descriptors encode
  `(word & 0x0FFFFFFF) << 4` with bit 28 = write, bit 29 = APB; captured
  data follows the descriptors in the same order; empty SRAM is
  `0xDEDEDEDE` and `0xC0000000|len==0` ends a list. Our capture's
  `0x2070000a`/`0x11468fb0` decode as address descriptors for
  `0x070000A0` and `0x1468FB00` (OCIMEM+0xfb00). The `"dcc"` magic +
  `0xffffffff` wrapper is not publicly documented; treat as a section
  boundary and validate by descriptor-implied word counts.
- **NOC error (`TZBSP_ERR_FATAL_NOC_ERROR`):** NOC decode/timeout errors
  **FIQ to TrustZone** (Qualcomm RB5 SRM, "Erroneous transaction on
  bus"): the decoded fields — XPU ID, faulting address, BID/PID/MID/VMID
  — are printed in the **TZ log**, not the AOP log. The decode tooling
  (`print_tz_log.py`, `NoC_error_decode_log.py`) ships only in the
  OEM-only TZ.XF drop. The register *idiom* is public in our own vendor
  tree (`gladiator_erp.c`: errlog0=opcode/error-code/len,
  errlog1=master/route ID, errlog3/4=faulting address low/high, codes
  SLV/DEC/UNS/DISC/SEC/HIDE/TMO). For the modem-side TZ diag blob (the
  encrypted `TZ diag log` in Summary.txt) the dictionary is not
  available; the priority is to avoid needing it (a live capture or a
  stable mission mode).
- **AOP log:** buffer location/format is firmware-build-specific
  (Qualcomm's `hansei.py` resolves it from the `aop.mbn` ELF symbols;
  requires the AOP source drop). A first pass is a DATARAM ASCII scan
  (done — config/const data only, no runtime log in the captured
  32 KiB window).
- **SBL logs:** the rendered `B/D/S - <µs> - <message>` grammar is
  Qualcomm-documented; the records carry literal strings (no ID table),
  and the pre/post files are the IMEM buffer and the DDR-relocated one
  (SBL relocates its log after DDR init). Both decoded as text here.

### Next steps (laptop-first, no phone risk)

1. **Decode `DCC_SRAM.BIN`** from the captured dumps (two sets on the
   laptop under `/tmp/opencode/run21-dumps/`): the DCC capture holds the
   NOC error registers — the faulting master and address — which name the
   actual cause. Needs the SDX55M DCC dump layout (vendor kernel / TZ
   sources for the register map).
2. If the DCC decode is inconclusive: **enable the DIAG stream**
   (`/dev/wwan0qcdm0` with a diag-client handshake) during the window for
   the modem's own logs, and **`qmicli -d qrtr://…`** probes at mission
   entry to time MPSS's QMI liveness against the death.
3. Then the userspace completion (rmtfs/tqftpserv are installed and
   running; `pd-mapper` needs a map the stock image never ships for the
   external modem — only worth revisiting if the modem's logs ask for
   it).

### Stage 5c — event-ring polling (2026-11-19, from the klein precedent)

- The klein patches (`~/omamobile-kernel/klein-patches/`, Caullen
  Sasnett's Black Shark 3 mainline work for the **same SDX55M modem**)
  document: *"MSI workaround: manually check each event ring and
  schedule its processing tasklet if events are pending. Use this … when
  MSI delivery is unreliable."* — a 50 ms poll worker on its SDX55M
  profile. Its other two patches (mission-mode doorbell re-read, SBL
  handling) were already in this tree.
- Re-reading run 24's data with that lens: `pending packets: 0` is a
  chardev-level counter. The channels debugfs snapshot showed
  **SAHARA(3) with `wp` 0x5a0 ahead of `rp` during a mission window** —
  the `remotefs_sahara` transmits DID land in the channel ring; the host
  never processed the events because the MSI never fired. The `:850`
  assert is the modem timing out on a handshake whose data sits
  unconsumed in our own ring — not a failed transmit at all.
- Commit `69e130a27` ports the klein workaround: `mhi_poll_event_rings()`
  in the MHI core plus a 50 ms `poll_events` worker in `mhi-pci-generic`,
  enabled on the r8q's SDX55M profile, with a ~5 s `MHISTATUS/BHI_EE`
  status log, and polling resumed across PCI error recovery.

#### Run 25 runbook — polling + the live dump attempt

Same launch as Run 22/23 on a build carrying `69e130a27` (new release
name — the push stages for the next boot, so one reboot is required;
the warm RESET-lineage boots complete transitions and run +33 s
windows, a warm reboot suffices, poweroff is the fallback):

1. `bin/omamobile modules-push` (new release, stages for next boot).
2. `reboot-to recovery` (human at the phone; replug USB if needed).
3. Verify `uname -r` is the new release and dmesg shows
   `Event ring polling enabled`.
4. Start the set: `run17_diag.py watch`, `rmtfs -r -P -v`,
   `tqftpserv`, and `r8q-sahara --wait 240 --idle 120`.
   - **Expect / Pass:** at ~+33 s the loader receives the **live**
     `HELLO mode=2` **on the same fd it opened in SBL** — polled events
     deliver it within 50 ms — dumps the table with **non-empty**
     MPSS/APPS crash fields into `/tmp/sdx55-crash/`, sends `RESET`, and
     apps.mbn completes its SSR handling: **mission mode holds** for the
     first time.
   - **Stop condition:** `Link Down` with no mode=2 offer received (the
     MSI theory dies — capture the poll status lines and SFR), any NV
     mismatch, or an unexpected oops.
   - **Rollback:** the poll is additive; disable by `.poll_events = false`
     or `tools/r8q-flash-recovery --stable`.

**Run 25 results (2026-11-19 night, kernel `g69e130a27a94`, event-ring
polling live — "Event ring polling enabled" at boot, the loader's fd
riding the EE switch, polling resumed across every AER recovery).**

- The crash still fired at **+32.4 s** (`gpio1` high at `133.7`, SFR
  written, reset at `134.6`), and the loader received **nothing**
  during the window — with every event ring polled at 50 ms. The
  `142.99` dump was the post-crash SBL crashdload (stale Summary, empty
  fields, the same TZ NOC signature), not the live session.
- The MSI-delivery theory is dead: the remotefs_sahara session fails
  before anything reaches the host ring — consistent with apps.mbn's
  own RE string `tloc_socket_ipcr_modem.c: could not resolve remote
  host`: the crash handler fails at its transport **resolve/open**
  step, not on the wire.
- The window has no visible starving client: exactly one QRTR query
  (`tms/pddump_disabled`) at mission entry, then silence; `rmtfs` and
  `tqftpserv` see nothing all window. The +32 s deadline is internal
  to apps.mbn.
- **The live-session strategy is retired.** Stock collects modem dumps
  live because its esoc driver *holds* the modem in the error state
  via the ap2mdm handshake (past the ~870 ms SDI watchdog); without
  that driver the crash handler cannot finish inside the window, and
  the NOC-level fault kills the bus regardless. The SBL-phase
  crashdload capture — which this tooling now takes cleanly every cycle
  — is the postmortem, and its constant result is
  `TZBSP_ERR_FATAL_NOC_ERROR` + `SECURE_WDOG_EXPIRE`.
- **Next (the modem's own voice):** enable the DIAG stream
  (`/dev/wwan0qcdm0`, a diag-client handshake) during the window to
  read apps.mbn/MPSS logs directly — the one source that can name what
  fails at +32 s; then the DCC walk with the public
  `quic/dcc-parser` semantics per the format research above. NV
  15/15 `SAME` before and after.

## 14. USB Gadget Investigation & Tooling (gadget missing on the new image, 2026-11-20)

The USB gadget (dwc3 NCM+ACM) goes missing on the new image; the stable
baseline brings it up. Full plan (architecture, phone-side diagnostics,
automation scripts, decision tree, stable escape):
[USB-GADGET-PLAN.md](USB-GADGET-PLAN.md). Findings: the gadget-breaking
delta is **not** the MHI patch (the M3-cycle-free revert — flashed
successfully via heimdall on 2026-11-20 — the phone is on it — the gadget
is still missing); the tree delta stable→reverted is the modem work
(the PCIe MSI bank DTS additions + the MHI host changes) with **no
drivers/usb or drivers/phy changes** — the gadget drivers are identical
between the trees. The user reads the phone's logs: "no usb host,
crashing in 20s" — the phone is down (gadget missing; SSH to 172.16.42.1
times out; the laptop sees no USB device). Status + the gadget-delta
candidates (including the native-vs-SD-root difference and the
"phone crashes early on the new image" bisect): [NOTES §25](NOTES.md).
The gadget subagent investigation is running (see
[USB-GADGET-PLAN.md](USB-GADGET-PLAN.md) §B / the subagent session
e0940af77ffezlQM11AA7czoav).

When SSH is up again (the gadget brings it), the gadget status is:
`ls /sys/class/udc` → `a600000.usb`; `lsusb` shows the gadget (the Omarchy
gadget, VID 1d6b); `cat /sys/class/udc/*/state` — the mainline strings.

## 15. Native sda36 [mdm-03] → [mdm-04] → [mdm-05] Runbook (2026-11-22)

**Goal:** Boot the SDX55M modem from native sda36 (no SD card), capture DIAG
logs during the +32 s mission window, and verify ModemManager + rmtfs +
pd-mapper + tqftpserv readiness — strictly opt-in, disabled by default,
NV partitions staying ro=1.

**Prerequisites (from [mdm-03] & [mdm-04]):**
- Kernel with PCIe2 + QMP modem PHY overlay compiles and applies cleanly.
- The modem.dtso overlay (device/r8q/overlays/modem.dtso) applies onto the
  base DTB (4d235a595 base DTS) without errors.
- The recovery-modem-sda36-test.img packs and verifies (sha256 recorded below).
- NV partitions backed up and checksum-verified (tools/nv-backup).

### Preflight (Read-Only)

1. **NV backup check:**
   ```sh
   tools/nv-backup -d r8q --check <backup-dir>
   ```
   All NV_PARTS must report `SAME`. If any differ, take a fresh backup
   first (`tools/nv-backup -d r8q <new-dir>`). **Stop if any NV differs**
   — a stock boot may have written to them.

2. **Overlay compiles:**
   ```sh
   DTC=~/omamobile-kernel/out-r8q/scripts/dtc/dtc ./tests/device-overlays
   ```
   All overlays compile with `dtc -@`.

3. **Image verification (offline):**
   ```sh
   KERNEL_OUT=$HOME/omamobile-kernel/out-r8q \
     ./tools/r8q-boot pack --overlay modem \
       ~/omamobile-kernel/out-r8q/recovery-modem-sda36-test.img
   KERNEL_OUT=$HOME/omamobile-kernel/out-r8q \
     ./tools/r8q-boot verify \
       ~/omamobile-kernel/out-r8q/recovery-modem-sda36-test.img
   ```
   Record exact sha256. Expected: `ANDROID!` magic, AVB-signed.
   **Recorded sha256: 0def722487d077118147c797077cf2b1c645b56268417fdadf1badee15a46663**

4. **DIAG tool self-test:**
   ```sh
   python3 -m py_compile tools/r8q-modem-diag
   python3 tools/r8q-modem-diag --self-test
   ```
   All 16 checks must pass.

5. **Live phone preflight (over SSH):**
   ```sh
   OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'r8q-preflight --json'
   ./tools/r8q-stable-check --phone
   ```
   Must confirm `"ufs_guard":{"ok":true,"detail":"77 UFS partitions read-only"}` and baseline health before flashing. **Stop if SSH or guard fails.**

### Step 1: Flash the modem test image (gated, human says yes)

```sh
# Flash to recovery partition (sda24) via storage-guard-aware readback helper
KERNEL_OUT=$HOME/omamobile-kernel/out-r8q \
  OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" \
  ./tools/r8q-flash-recovery ~/omamobile-kernel/out-r8q/recovery-modem-sda36-test.img
```

- **Expect/Pass:** Stages image in `/tmp`, unlocks `sda24` briefly, `dd`s to `/dev/sda24`, relocks `ro=1`, and verifies readback sha256 (`0def722487d077118147c797077cf2b1c645b56268417fdadf1badee15a46663`).
- **Stop condition:** readback sha256 mismatch or partition guard failure (`tools/r8q-flash-recovery` aborts cleanly).
- **Rollback:** `OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/r8q-flash-recovery --stable` (or Heimdall in Download Mode with the pinned `recovery-stable-20261122.img`).

### Step 2: Boot and SSH in (gated, human says yes)

```sh
# Reboot cleanly into the staged sda24 image, then wait for USB NCM gadget.
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'systemctl reboot'
./tools/r8q-wait-gadget 120
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh --fresh 'uname -r && findmnt / && ls -l /dev/wwan*'
```

- **Expect/Pass:** `/dev/sda36` stays `rw`, `mhi_pci_generic` binds `0002:01:00.0`, and `/dev/wwan0*` nodes enumerate cleanly without storage errors.
- **Stop condition:** SSH to 172.16.42.1 times out for >120 s. **Do not send more commands; hold Power + Volume Down for forced restart or Volume Up + Volume Down + USB for Download Mode.**
- **Rollback:** `tools/r8q-flash-recovery --stable`, then `systemctl reboot`.

### Step 3: DIAG log capture during the +32 s mission window

```sh
# Stream DIAG from the phone cleanly (no persistent root install required):
mkdir -p logs/r8q
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh \
  'python3 - --device /dev/wwan0qcdm0 --duration 45' < tools/r8q-modem-diag \
  2>&1 | tee logs/r8q/r8q-diag-sda36.log
```

- **The DIAG tool** (`tools/r8q-modem-diag`) opens `/dev/wwan0qcdm0`, sends
  `DIAG_LOG_MASK_ENABLE` for MSG category (0x0001), and captures HDLC frames.
  It saves timestamped binary logs to `logs/r8q/` and decodes printable
  strings + crash keywords during capture.
- **Expect/Pass:** DIAG port opens, mask-enable sent, log frames received.
  The 45 s window covers the +32 s crash from Run 25.
- **Stop condition:** DIAG port not found (`/dev/wwan0qcdm0` missing), or
  no log frames received after 10 s (the modem may not reach mission mode
  without the SD card — this is expected in the SBL-only phase).
- **Post-capture decode:**
  ```sh
  python3 tools/r8q-modem-diag --decode logs/r8q/r8q-diag-YYYYMMDD-HHMMSS.bin
  ```

### Step 4: Verify NV 15/15 SAME (read-only)

```sh
# After the capture, verify NV partitions are unchanged:
tools/nv-backup -d r8q --check <backup-dir>
```

- **Expect/Pass:** all NV_PARTS report `SAME`.
- **Stop condition:** any NV differs — stock may have written during this
  boot. Take a fresh backup.

### Step 5: [mdm-05] ModemManager + rmtfs + pd-mapper + tqftpserv readiness

**Audit summary (packages/omamobile-modem + packages/omamobile-device-r8q):**

- **omamobile-modem (packages/omamobile-modem/):**
  - The modem chroot (rfsd + cbd) works on RAM copies of NV partitions only.
  - NV partitions stay ro=1 via udev rule `60-omamobile-modem-nv-ro.rules`.
  - The NV overlay (`omamobile-modem nv-overlay`) captures writes to
    `efs/nv_normal.bin` when `/etc/omamobile/modem-nv-overlay-enable` exists.
  - **Disabled by default:** the boot target `omamobile-modem-boot.target`
    is enabled by the device package only. On r8q, no vendor wants link
    exists, so the modem is off by default.
  - **Opt-in:** `systemctl enable omamobile-modem-boot.target` starts it;
    `systemctl mask omamobile-modem-boot.target` keeps it off.
  - **r8q adjustments needed:** none for the core modem stack. The Qualcomm
    PCIe2 + MHI (`mhi_pci_generic` / `mhi_wwan_ctrl`) driver handles the SDX55M
    PCIe link; the userspace QMI/MBIM path is standard.

- **ModemManager + rmtfs + pd-mapper + tqftpserv:**
  - **pd-mapper** (packages/omamobile-device-r8q PKGBUILD `depends`): maps
    the SDX55M's resource tables. Required for rmtfs to find the modem's
    shared memory regions.
  - **rmtfs** (from the modem chroot profile): provides a virtual filesystem
    to the modem for EFS reads/writes. Uses `/dev/qcom_rmtfs_mem1` from the
    modem.dtso overlay's `qcom,rmtfs-mem` reserved memory region.
  - **tqftpserv** (from the modem chroot profile): serves firmware files
    to the modem over QMI. Handles the modem's firmware download requests.
  - **ModemManager:** handles QMI/MBIM at the host side. The SDX55M presents
    as a QMI/MBIM device once the MHI link is up. No r8q-specific ModemManager
    config is needed — the driver stack (PCIe2 → MHI → QMI/MBIM) is generic.
  - **The DIAG port** (`/dev/wwan0qcdm0`) is separate from the QMI data
    path. It's opened by `tools/r8q-modem-diag` for log capture.

- **Safe helpers for [mdm-05]:**
  - `tools/r8q-modem-diag`: DIAG log capture (created above, opt-in).
  - `tools/r8q-flash-recovery --stable`: restore the stable baseline image.
  - `tools/r8q-boot verify`: verify any packed image before flashing.
  - `tools/nv-backup --check`: verify NV partitions before/after any step.
  - **No r8q-specific device config changes needed** for the modem stack.
    The modem.dtso overlay provides the PCIe2, QMP PHY, rmtfs memory region,
    and AP2MDM/MDM2AP GPIOs. The rest is generic.

- **Strict opt-in, disabled by default:**
  - No systemd units are enabled for the modem on r8q.
  - The modem.dtso overlay is **not** in the descriptor's DTB_OVERLAYS
    (it's applied manually for bring-up tests only).
  - NV partitions are never listed in UFS_RW allowlist.
  - The DIAG tool is a standalone script, never loaded at boot.

### Rollback

```sh
# Restore the stable baseline image:
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/r8q-flash-recovery --stable
OMAMOBILE_SSH_KEY="$HOME/.ssh/omamobile-r8q" ./tools/phone-ssh 'systemctl reboot'
```

- **Rollback risk:** low — the recovery partition is overwritten, but the
  LineageOS boot partition (sda23) and userdata (sda36) are untouched.
- **NV rollback:** `tools/nv-backup -d r8q --check <backup-dir>` confirms
  NV is unchanged. If it differs, take a fresh backup.

### Results Template (fill in after each run)

```
Date: YYYY-MM-DD
Kernel: <uname -r>
Image sha256: <recorded sha256>
NV check: SAME / DIFFERENT
DIAG frames captured: <count>
Crash keywords found: <count>
Modem reached ONLINE: yes / no / N/A
Notes: <free text>
```

### Live Run (`2026-11-22`, native `/dev/sda36`)

- **Kernel:** `7.3.0-rc6-omamobile-push1-g4d235a595f28` (`recovery-modem-sda36-test.img`, `sha256: 0def722487d077118147c797077cf2b1c645b56268417fdadf1badee15a46663`)
- **Root & NV check:** `/dev/sda36 rw`; `tools/nv-backup -d r8q --check ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full`: `14/14` NV partitions `SAME` (`param` different as expected) before and after Mission Mode + DIAG captures.
- **PCIe2 / MHI / Sahara / Mission Mode:** `0002:01:00.0 SDX55` trained PCIe2 Gen.1 x2, exposed `/dev/qcom_rmtfs_mem1` and `/dev/wwan0sahara0`; started read-only `rmtfs -r` and `tqftpserv` cleanly, ran `tools/r8q-sahara`, transferred all 17 firmware/UFS images (`qdsp6sw.mbn`, `apps.mbn`, etc.), and reached `EE: MISSION MODE` (`ee=2`), attaching `/dev/wwan0qcdm0`, `/dev/wwan0mbim0`, `/dev/wwan0qmi0`, and `/dev/wwan0at0`.
- **`[mdm-04]` Cold-boot DIAG capture (`tools/r8q-modem-diag` rewrite, async HDLC):**
  - Rewrote `tools/r8q-modem-diag` (commit `c5568d38`) to use genuine Qualcomm async HDLC (`0x7E`/`0x7D`, X.25/PPP FCS `0x8408`), `VERNO`, `EXT_BUILD_ID`, dynamic `GET_SSID_RANGE -> SET_RT_MASK`, and `DIAG_EXT_MSG_F` (`0x79`) decoding.
  - Captured `220` HDLC frames (`109` F3 messages, `16` crash hits, `17,502` bytes) inside the Mission Mode window:
    - `VERNO: Sep 26 202507:31:04Jul 03 202516:00:00sdx55.rm`
    - `BUILD_ID: MPSS.HI.2.0.c3.4-00026-SDX55_RMTEFS_PACK-1.1546.283.32119.73`
    - Exact MPSS failure isolated: `[tftp_connection.c, 359] conn opened sd = 37163, name = [sid = 4096, iid = 3]` -> `[tftp_socket_ipcr_modem.c, 220] could not resolve remote host` (`Timeout while WRQ` to `[4096,3]` probing `/readwrite/ota_firewall/ruleset` and `/readonly/firmware/image/modem_pr/so/549_7_0.mbn`), plus `CMD(0x60): mdm/modem/root_pd`.
- **`[mdm-05]` QRTR `[sid=4096, iid=3]` test (`tqftp_iid3.so`) & dual root-cause analysis:**
  - Testing `LD_PRELOAD=/var/tmp/tqftp_iid3.so` calling `qrtr_publish(sock, 4096, 1, 3)` showed `4096 1 3 1 16393 TFTP` in `qrtr-lookup`, yet MPSS still hit `tftp_socket_ipcr_modem.c, 220: could not resolve remote host` and `apps.mbn` hit `ssr:AP:remotefs_sahara.c:850`.
  - Disassembly + `net/qrtr` audit identified two distinct bugs explaining why neither SDX55M node resolves `[4096, 3]`:
    1. **Raw `pkt.server.instance` encoding:** `libqrtr` `qrtr_publish(sock, 4096, version=1, instance=3)` packs `(instance << 8) | version` = `0x0301` (`769`), whereas Qualcomm's raw `ipcr` TFTP client (`tftp_socket_ipcr_modem.c`, unlike QMI services) resolves raw `instance = 3` (`0x0003`). Publishing `0x0003` corresponds to `qrtr_publish(sock, 4096, 3, 0)` (or raw `QRTR_TYPE_NEW_SERVER` with `instance = 3`).
    2. **Multi-node bridge bug in `net/qrtr/af_qrtr.c:372-375`:** Both `Node 2` (`apps.mbn`) and `Node 3` (`MPSS`/`qdsp6sw.mbn`) sit behind the single `mhi0_IPCR` endpoint (`qdev->ep`), which records only the first node ID in `node->nid`. Whenever `to->sq_port == QRTR_PORT_CTRL` (`qrtr_bcast_enqueue` `NEW_SERVER` broadcasts AND `ctrl_cmd_hello` replies), `qrtr_node_enqueue()` overwrites `hdr->dst_node_id` with `READ_ONCE(node->nid)`, so whichever node (`2` or `3`) didn't claim `node->nid` never receives Linux's `HELLO` `NEW_SERVER` announcements!
- **`[mdm-05]` Live verification of QRTR + TFTP fix (`2026-11-22`, `7.3.0-rc6-omamobile-push1-g84e3a3589fc8`, `recovery-modem-qrtr-test.img`, `sha256: ef62c66c562d38e981ca515b79d90bd087a1960e8544b7add22ecac4786fe5eb`):**
  - Applied the `af_qrtr.c` multi-node `QRTR_PORT_CTRL` fix (`wt-r8q-modem-qrtr` `84e3a3589`) + `tqftp_iid3_raw.so` (`wire 0x0003`: `4096 Ver=3 Inst=0`).
  - **Live QRTR/TFTP SUCCEEDED:** MPSS (`Node 3`) resolved `1:16393` (`tqftpserv`) cleanly, opened/wrote `/var/lib/tqftpserv/server_check.txt` (`"hello"`), wrote and read `/readwrite/mcfg.tmp`, queried `so/549_7_0.mbn`, `ota_firewall/ruleset`, `mcfg_hw/mbn_hw.dig`, `mcfg_sw/mbn_sw.dig`, and streamed `7718` DIAG HDLC frames (`986` F3s, `ipa_ctl_clk`, `rfcommon_efs`, `VAdcLog` through `52.399 s`).
  - **`modem_pr` + `firmware_class.path=/lib/firmware` + post-MCFG DIAG & port probes (`2026-11-23`):**
    - Staged `/lib/firmware/image/modem_pr/` (copied read-only from `/dev/sda20`, `ro=1`, `2.6M`) and symlinks under `/lib/firmware/{modem_pr,qcom/sdx55m/modem_pr,qcom/sm8250/samsung/r8q/{modem_pr,image}}`. `LD_PRELOAD=/var/tmp/tqftp_trace3.so` proved `/sys/module/firmware_class/parameters/path` (empty by default on `r8q`) must contain `/lib/firmware`; once set before starting `tqftpserv`, it opened and served `/readonly/firmware/image/modem_pr/so/549_7_0.mbn`, `/readwrite/mcfg.tmp` (read/write/unlink), `mcfg_hw/mbn_hw.dig`, and `mcfg_sw/mbn_sw.dig` over QRTR to Node 3 (`MPSS`).
    - Post-MCFG DIAG (`2,516,082` bytes, `71,127` HDLC frames, `6,551` F3 messages, `134` crash-keyword hits) showed MPSS loading EU LTE band combos (`policyman_lte.c`), starting `qmi_wms`/`qmi_pbm`/`qmi_mmode`/`qmi_modem` and `dsatutil_ex` (`ATCoP`), running `LTE_RRC_SIM_UPDATE_REQ`, and camping GSM (`MCC=262 MNC=3`, `ARFCN=978`).
    - Probed host interfaces at `+1.5–2 s` into `EE: MISSION MODE`:
      - `/dev/wwan0at0` (`DUN` `32/33`) responded (`ATE0 -> OK`; `ATI` -> `SAMSUNG ELECTRONICS CORPORATION`, `SM-G780G`, `G780GXXSHEYJ1`, `SVN: 01`, `+GCAP: +CGSM`); `AT+CPIN?` returned `+CME ERROR: SIM not inserted` (even with a physical SIM inserted), and `AT+COPS?`/`CREG?`/`CEREG?`/`CSQ` returned `ERROR`.
      - `/dev/wwan0qmi0` (`QMI0` `14/15`): `qmicli -v` sent QMI CTL `Allocate CID` (`dms`) and timed out after `4 s` with no reply.
      - `/dev/wwan0mbim0` (`MBIM` `12/13`): `mbimcli -v` failed open (`closed`; stock `live.dts` defines `QMI0 14/15`, `QMI1 16/17`, `IP_CTRL 18/19`, `IPCR 20/21`, `DUN 32/33`, `IP_HW0 100/101`, and no `12/13 MBIM` channel).
      - `qrtr://2` & `qrtr://3`: `DMS`/`UIM` return `QMI protocol error (3): 'Internal'` (infrastructure services only on QRTR).
    - **Remaining `[mdm-05]` blockers:** `rmtfs -r` still receives zero requests and `apps.mbn` still resets at `+11.34–18.60 s` with `TZBSP_ERR_FATAL_NOC_ERROR` + `ssr:AP:remotefs_sahara.c:850` (stock `IP_HW0`/`qcom,ipa-mpm`/QRTR `Service 49 IPA` remain unbridged in mainline); SIM power/UIM detection and QMI/MBIM data remain blocked until Mission Mode holds without the APSS NOC reset.
    - **NV check:** `tools/nv-backup -d r8q --check ~/omamobile-kernel/reference-r8q/nv-backup-20261117-full` confirmed `14/14` NV partitions `SAME` (`param` expected-diff), all `ro=1`.
- **Rollback:** Restore pinned `recovery-stable-20261122.img` (`sha256: f84a754ad5d28935998b396ab08e4b6051abcf0e3969e40897c611bd4fb3464e`).

### Live Run (`2026-11-25`, `[mdm-05]` SIM unlock, `ModemManager`, & `mhi_hwip0` LTE data)

- **Kernel:** `7.3.0-rc6-omamobile-push1-g84e3a3589fc8-dirty` (`wt-r8q-modem-qrtr` commits `f7704e3a2`, `0a18fd0eb`, `2163a657a`)
- **Kernel fixes:**
  1. `drivers/bus/mhi/host/pci_generic.c`: aligned `mhi_samsung_r8q_sdx55_channels` with stock (`EFS 10/11`, `QMI1 16/17`, `IP_CTRL 18/19`, `IP_HW0 100/101`) + `ER4` (`1024`) / `ER5` (`2048`) `MHI_EVENT_CONFIG_HW_DATA`, and updated `mhi_pci_recovery_work()` to cancel/reschedule `poll_work` across link/AER recovery so polled event rings survive.
  2. `drivers/net/wwan/mhi_wwan_ctrl.c`: mapped `EFS` -> `WWAN_PORT_SAHARA` (`/dev/wwan0sahara1`), bound `IP_CTRL` internally without exposing a userspace port, and sent the 20-byte `MHI_IP_CTRL_CMD_SER` DTR set/clear message over `IP_CTRL` on `WWAN_PORT_QMI` open/close.
- **Userspace & Sahara/QRTR/TFTP:**
  - All NV/modem/efs/persist partitions verified `ro=1`.
  - With `rmtfs -r -v -P -o /var/lib/rmtfs`, `tqftpserv -d` (`TQFTP_QRTR_VERSION=3`, wire `0x0003` + `/lib/firmware/qcom/sm8250/samsung/r8q/modem_pr`), and `r8q-sahara` on `/dev/wwan0sahara1` (`--probe 0 --wait 1800`):
    - Sahara SBL transfer -> `EE: MISSION MODE` (`[46.533]`), zero `remotefs_sahara.c:850` crashes across repeated `m9kefs2` writebacks (`t=87s`), zero `Failed to queue buffer` errors.
    - `tqftpserv` served `so/549_7_0.mbn`, `mcfg.tmp`, `mcfg_hw/mbn_hw.dig`, `mcfg_sw/mbn_sw.dig` to `Node 3`.
- **SIM, `ModemManager`, & `mhi_hwip0` data verification:**
  - `qmicli -p -d /dev/wwan0qmi0`: `Mode: 'online'` automatically on boot, full `gsm/wcdma/lte` bands (`1,2,3,4,5,7,8,12,13,17,20,26,28,32,38,40,41,66`), `ROW_Commercial` active, SIM `PIN1` verified -> `Registration state: 'registered'`, `CS: 'attached'`, `PS: 'attached'`.
  - `ModemManager` (`1.24.2-2`) with `wwan*sahara*` ignored (`ID_MM_PORT_IGNORE=1`): `/org/freedesktop/ModemManager1/Modem/0`, `primary port: wwan0qmi0`, `ports: mhi_hwip0 (net), wwan0at0 (at), wwan0qcdm0 (ignored), wwan0qmi0 (qmi)`, `state: registered`, `access tech: lte`, `signal quality: 52%`, `packet service state: attached`. (Upstream MM 1.24.2 does not pass `QMI_WDS_BIND_MUX_DATA_PORT` for `multiplex=none` and segfaults on a second `multiplex=requested` bearer.)
  - LTE packet data verified over `mhi_hwip0`: `qmicli -p -d /dev/wwan0qmi0 --wds-bind-mux-data-port="mux-id=0,ep-type=pcie,ep-iface-number=4"` + `--wds-start-network="3gpp-profile=1,ip-type=4"` + `mhi_hwip0` UP (`MTU 1500`) -> `ping -c 3 1.1.1.1`: `2 received` (`49.7 ms`, `22.0 ms`, `RX: 168 bytes (2 packets)`, `TX: 1128 bytes (16 packets)`).
- **Opt-in packaging (`tqftpserv 1.2-2`, `omamobile-device-r8q 0.1.38`, `tools/r8q-extract-firmware`):**
  - `packages/tqftpserv`: added `0001-qrtr-version-env.patch` (`TQFTP_QRTR_VERSION`, default `1`).
  - `packages/omamobile-device-r8q`: added `77-mm-r8q-ignore.rules`, `10-r8q-tqftpserv.conf` (`TQFTP_QRTR_VERSION=3`), `/usr/lib/omamobile/r8q/{r8q-sahara,run17_diag.py}`, and opt-in unenabled `omamobile-r8q-modem-{sahara,efs}.service` (`ConditionPathExists=/lib/firmware/qcom/sdx55m/apps.mbn`).
  - `tools/r8q-extract-firmware`: extracts `sdx55m/` to `qcom/sdx55m/` and `modem_pr/` directly to `qcom/sm8250/samsung/r8q/modem_pr/`.



### Live Run (`2026-12-02`, ModemManager + SMS + SIM PIN UX & Voice Audio Assessment)

- **Kernel:** combined daily `7.3.0-rc6-omamobile-push1-gc616bd19a646` with SDX55M LTE home registration under ModemManager + NetworkManager; 5 modem units enabled at boot.
- **Userspace (`omamobile-shell`):** ModemManager + NetworkManager fallback (no `omamobile-sit`), real `Modem.Voice` / `Modem.Messaging` capability reporting, and in-UI SIM PIN/PUK unlock (stdin-only, never argv).
- **SMS reception:** confirmed live via ModemManager (`/org/freedesktop/ModemManager1/SMS/0`); `omatel-agent` (`omaphone` / `omamessages`) connected to ModemManager.
- **Voice call audio assessment** (from `reference-r8q/live.dts`): external SDX55M <-> SM8250 ADSP voice frames use `qcom,voice-mhi-audio` (`voice_mhi_audio`, `memory-region = <0x271>`, `voice_mhi_voting`). Mainline `sound/soc/qcom/qdsp6/` has no `q6voice` or `qcom,voice-mhi-audio` driver yet, so call signaling/UI works, while in-call voice audio awaits kernel `voice-mhi` / `q6voice` driver bring-up plus a `Voice Call` UCM2 verb and `callaudiod`.
- **Hardware GPS / GNSS (`omamobile-gnss 0.2.12`):** SDX55M `QMI_LOC_START` initially returned `QMI protocol error (46): GeneralError` because the GNSS engine lock was unset (`--loc-get-engine-lock` missing). Calling `qmicli -p -d /dev/wwan0qmi0 --loc-inject-time` and `--loc-set-engine-lock=none` unlocked the hardware GNSS receiver immediately: `mmcli -m any --location-enable-gps-nmea --location-enable-gps-raw` succeeded and streamed live NMEA (`$GPGSV`/`$GPGGA`/`$GPRMC`, 13 satellites in view, 26–28 dB-Hz SNR indoors) with zero proprietary Qualcomm location daemons. Wired into `omamobile-gnss` as a `ModemManager` GPS backend for the Location quick-settings tile and GeoClue.
