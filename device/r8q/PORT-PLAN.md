<!-- SPDX-License-Identifier: MIT -->

# Omarchy Mobile — Samsung Galaxy S20 FE (`r8q`, SM-G780G) Port Plan

- **Status (`2026-11-22`):** the phone runs the native UFS root on `/dev/sda36` cleanly (`omamobile-device-r8q 0.1.34-1`, `recovery-stable-20261122.img` live). Details: [NOTES §40–§53](NOTES.md).

| Subsystem | State |
| --- | --- |
| Boot | `sda24` (recovery) → **native root `sda36`** (LABEL `omamobile-root`, `77/77` UFS `ro=1`); the failing microSD is out of the path |
| Session | `sddm` autologin → Hyprland + `quickshell` + `squeekboard` (`omamobile-settings 0.1.3-1` built & installed natively on phone) |
| AI | `omamobile-ai` serves the **pi-tuned LFM3-1.7B** — Q8_0 base + harbor-pi LoRA, `10.5 tok/s` out (§42); `pi` = the session user's `mise` install |
| RAM | `zram` `2.7 G` + MGLRU (`ttl 1 s`) + `4 G` swapfile = **`6.8 G` tiered swap** (NOTES §46) |
| Battery | **verified live**: `99–100 %`, `4.37 V`, `27.5 °C`, `health Good`, thermals `38.0–42.3 °C` (NOTES §44 + `phone-smoke`) |
| Display | **`1080x2400@120` achieved** (NOTES §49): zero DSI/TE errors, compute under load clean at the doubled refresh |
| GPU | **Vulkan compute demonstrated** (NOTES §48): `pp64 30.23 t/s`, `tg16 1.37 t/s`, clean exit; a fault-induced recovery ran once and **the desktop survived it**. Serving stays on CPU; the `-p 512` stall bisect & DPU post-recovery restore remain |
| Audio & Sensors | **Stage 14 achieved (speakers + earpiece + DMIC3 mic)** (`2026-11-21`, NOTES §51–§52): `pd-mapper 1.1-2` + `omamobile-device-r8q 0.1.30-1` (`-9.5 dB` L/R CS35L41 + `Earpiece`), `dmic-va.dtso` (`vreg_l4c_1p8` + `dmic23_active` + `2.4 MHz`) + `50-r8q-audio.conf` (`S16LE`/`48k`), full-duplex + `pw-record` clean (`rms=10.29`), SLPI accel/light live |
| Cameras | **ultrawide & telephoto verified end-to-end in `omacam` (`0.1.33-1`)** (`NOTES §52–§53`): `cam -l` lists `s5k3l6xx` + `hi847`, `omacam-lenses.toml` (`4200x3120` + `3256x2448`) confirmed clean viewfinder & `0.5x <-> 3x` zoom switching; IMX555/IMX616 drivers remain (base DTS fold tracked in `krn-03`) |
| Torch & Haptics | **Stage 9 achieved (`0.1.34-1` + `recovery-haptics.img`)** (`NOTES §53, §56`): `torch.dtso` (`gpio-leds` on `GPIO 117`/`126`) drives Flashlight tile ON/OFF; `haptics.dtso` (`max77705-haptic` + `clk-pwm` `gcc_gp2_clk_src` `clk_rcg2_gp_ops` `20 kHz` + `vreg_l10c_3p2` `3.2 V`) drives `feedbackd` vibration physically |
| Kernel | `r8q-base-dts-fold` (`7.3.0-rc6-omamobile-push1-g4d235a595f28`) **running, pinned** in `stable-image.conf` (`f84a754a…464e`); **38 of 83** commits ahead of `omamobile` still need human `Signed-off-by:` |
| Modem | SDX55M reached `AMSS` (`EE: MISSION MODE`, `MODEM-PLAN` §10) in rescue boot; parked in daily boot (`pcie2` disabled); next: test `modem.dtso` on native `sda36` + opt-in SIM/QMI/MBIM |
| Way back | [`stable-image.conf`](stable-image.conf) pins `out-r8q/recovery-stable-20261122.img` (`g4d235a595f28`, `f84a754a…464e`): flash from Download Mode with Heimdall (see the Single-Slot Safety Checklist below) |
- **Boot model correction (2026-11-20, owner-observed):** `sda24` is this phone's **power-on default** — a plain power-on boots our kernel; there is **no automatic fallback to LineageOS** (`sda23` contents remain untouched but unreachable by an ordinary boot). `Volume Up + Power` is not needed to boot our image; Download Mode (Volume Up + Volume Down + cable from power-off) is the always-available recovery path. Details: [NOTES §24](NOTES.md).

---

## Single-Slot Safety Checklist (`CONTRIBUTING.md` §3.1)

Because `r8q` has a single set of boot partitions (no `_a`/`_b` slots), it stays on `BOOT_METHOD=ram-only` and `UFS_RW=""` until a guarded `recovery` write path is agreed with the maintainer:

1. **Initramfs no-USB-host panic behavior ([NOTES §25](NOTES.md)):**
   - The shared initramfs prints a message about falling back to slot A when no USB host attaches, but `r8q` has no slot A (`sda24` is the power-on default). A panic reboots back into `sda24`.
   - Before any guarded boot-partition writes are enabled for `r8q`, either the initramfs stays up with the screen lit on single-slot devices or the owner uses Download Mode (below) to recover.
2. **Full read-only backup before first flash:**
   - Every UFS partition except `userdata` and `super` (including `boot`, stock/LineageOS `recovery`, `efs`, `sec_efs`, `persist`, `modemst1`, `modemst2`, `fsg`, `fsc`, `mdm1m9kefs*`, `mdmddr`, `param`, `steady`, `devinfo`, and `ssd`) was copied read-only off-device and verified against on-phone `sha256sum` reads before any radio, PMIC, QSEE, or partition work (`~/omamobile-kernel/reference-r8q/nv-backup-20261117-full`, outside the repository).
   - Every non-`userdata` UFS partition remains `ro=1` at boot (`77` partitions guarded; only `userdata` writable).
3. **Button-by-button way back to LineageOS `boot` and `recovery`:**
   - `boot` (`sda23`) is never modified by Omamobile.
   - To restore LineageOS `recovery` (`sda24`):
     1. Power the phone completely off (or force restart by holding **Power + Volume Down** ~10 s until the screen goes black, then immediately release).
     2. Hold **Volume Up + Volume Down** together and plug in the USB cable from the laptop to enter Samsung **Download Mode**.
     3. Press **Volume Up** once at the warning prompt to continue into Download Mode.
     4. On the laptop, flash the verified backed-up LineageOS recovery image with `heimdall flash --RECOVERY <verified-lineage-recovery.img>` (and `--BOOT <verified-lineage-boot.img>` if `boot` ever needs restoring).
     5. The phone reboots cleanly back into LineageOS.

---

## Reference Docs & Safety Rules

- **Detailed Chronicles:** [NOTES.md](NOTES.md) (crash postmortems & root causes)
- **Hardware Baseline:** `SM-G780G` (`r8q`, SM8250, `msm-id=<0x164 0x20001>`, `board-id=<0x8 0x6>`), ~5.5 GiB LPDDR5, `S6E3FC3`/`AMS646YD01` (`1080x2400`), `stmfts` (`i2c5@49`), `max77705` (`i2c0`), dual `cs35l41` (`i2c11`), `sdhc_2` (`mmcblk0p1`).

> **Safety Rules ([AGENTS.md](../../AGENTS.md)):** Never touch `boot`, `super`, bootloader, `vbmeta`, or NV partitions; ask before every flash or reboot; build in container (`tools/build-packages --local r8q`); mask all serials/MACs/IMEIs; run `tools/pr-check` and `tests/packages` before every push.
