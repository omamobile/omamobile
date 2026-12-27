<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (`asteroids` / SM7635) — Speakers & Microphones Bring-Up Plan

Status (2026-12-28): **Gate A0 PASSED (`[V]`) — `boot-v4-desktop-audio.img`, `tfa9873`/`sc8280xp`/`rfcomm` modules, and `audio.dtso` built & staged; Ready for Gate A1 Attended RAM Boot**.

Target hardware: **Nothing Phone (3a)** (`asteroids`, Model `A059`, EEA 12 GB / 256 GB, Qualcomm Snapdragon 7s Gen 3 / `SM7635` / `milos`).
Goal: Bring up built-in stereo speakers, earpiece, and microphones over mainline Qualcomm AudioReach (`q6apm` + `lpass_{rx,tx,va}macro` + `swr1`/`swr2` + `wcd9378` + dual `tfa9873` smart amplifiers + PipeWire/UCM2), while keeping speaker thermal/excursion safety strict and never committing proprietary vendor audio blobs (`tfa98xx.cnt`, ACDB).

`[V]` = verified from stock `asteroids-stock.dts` (`C5.0-261209-1815`), off-repo `vendor_a.img`, or kernel trees. `[I]` = inference to verify at gate.

---

## Verified Hardware Architecture (`[V]`)

### 1. Dual Smart Speaker Amplifiers — NXP/Goodix `TFA9873` (`9873N1B`)
- **I2C Bus:** `qupv3_se13_i2c` (`i2c@898000` / `&i2c13` in mainline `milos.dtsi`), verified in `asteroids-stock.dts` lines `13050–13080`:
  - **`tfa9873_l` (`0x34`):** `reset-gpios = <&tlmm 141 GPIO_ACTIVE_HIGH>` (`0x8d` in stock DT)
  - **`tfa9873_r` (`0x35`):** `reset-gpios = <&tlmm 142 GPIO_ACTIVE_HIGH>` (`0x8e` in stock DT)
- **Exact Silicon Revision:** `vendor_a:/firmware/tfa98xx.cnt` header identifies `9873N1B` / `TFA9873N1B0` with profiles `speaker`, `receiver` (earpiece), `YMMI_Speaker`, `Powerdown_All.standby`, and `calibrate.cal`.
- **Audio Bus / DAI:** `PRIMARY_MI2S_RX` (`&q6apmbedai PRIMARY_MI2S_RX`, `LPASS_CLK_ID_PRI_MI2S_IBIT`, `i2s0` pinctrl — `i2s0_sck`, `i2s0_ws`, `i2s0_sd0`, `i2s0_sd1` confirmed active in `asteroids-stock.dts`).
- **Driver Status:** Mainline `7.3-rc6` carries `tfa9879.c` and `tfa989x.c`, not `tfa9873.c`; GPL-2.0 reference driver exists in `omnipha/linux-qualcomm-sm7635` (`sound/soc/codecs/tfa9873.c`) and must be reviewed, cleaned up (`checkpatch --strict`, `W=1`), and kept behind explicit volume caps.

### 2. Audio Codec & Microphones — Qualcomm `WCD9378` (SoundWire)
- **Mainline Driver (`[V]`):** Already in `omamobile/linux-omamobile` `7.3-rc6` (`sound/soc/codecs/wcd937x.c` + `wcd937x-sdw.c`).
- **SoundWire Slaves (`asteroids-stock.dts`):**
  - RX slave (`swr1` / `lpass_rxmacro`): `reg = <0x10 0x1170224>` (`wcd9378_rx`)
  - TX slave (`swr2` / `lpass_txmacro`): `reg = <0x10 0x1170223>` (`wcd9378_tx`)
- **Reset & Regulators:** `reset-gpios = <&tlmm 162 GPIO_ACTIVE_LOW>`, `vdd-rxtx-supply = <&vreg_l7b>` (`1.8 V`), `vdd-io-supply = <&vreg_l7b>` (`1.8 V`), `vdd-buck-supply = <&vreg_l8b>` (`1.8 V`), `vdd-mic-bias-supply = <&vreg_bob>` (`3.328 V`), `micbias1 = 2750 mV`, `micbias2 = 2700 mV`, `micbias3 = 2750 mV`.
- **Microphones (`vendor_a:/etc/audio/sku_volcano/resourcemanager_volcano_qrd.xml`):** Analog microphones **`amic1`** and **`amic3`** routed over `CODEC_DMA-LPAIF_RXTX-TX-3` (`TX_CODEC_DMA_TX_3`).
- **USB-C Analog Audio Mux:** `fcs,fsa4480` at `0-0042` is already bound in our live kernel.

### 3. LPASS AudioReach Infrastructure (`milos.dtsi`)
- Already present in `wt-asteroids/arch/arm64/boot/dts/qcom/milos.dtsi`: `q6apm`, `q6apmbedai`, `q6apmdai`, `q6prm-lpass-clocks`, `lpass_tlmm` (`3440000`), and `lpass_ag_noc`.
- Ready to port from `ref-milos/arch/arm64/boot/dts/qcom/milos.dtsi`: `lpass_rxmacro@3200000`, `lpass_txmacro@3220000`, `lpass_wsamacro@3240000`, `lpass_vamacro@33f0000`, and `swr0`/`swr1`/`swr2` (`qcom,soundwire-v1.7.0`), plus `qcom,milos-sndcard` (`qcom,sm8450-sndcard` machine driver).
- **AudioReach Topology:** Requires a `milos-nothing-asteroids` `audioreach-tplg` binary built cleanly from open `audioreach-topology` M4 templates (no proprietary ACDB binary shipped in git) and matching ALSA UCM2 config.

---

## Hard Safety Invariants

1. **Speaker Protection & Gain Ceiling:** Never play audio through `tfa9873@34` or `tfa9873@35` without an explicit low digital volume ceiling (`-20 dB` or lower during bring-up, single short `-20 dBFS` sine bursts under `timeout`) until amp thermal/excursion behavior is measured by ear and register readback. Never run `speaker-test` at `0 dBFS`!
2. **One Change Per Boot & Bring-Up Overlay:** Keep `&i2c13` (`tfa9873`), `wcd9378`, `lpass_*macro`, and `sound` `status = "disabled"` in the base DTS and enable them through `device/asteroids/overlays/audio.dtso` while testing on RAM-only `fastboot boot` images (`boot-v4-desktop-audio.img`, preserving known-good `boot-v4-desktop-modem.img`).
3. **Zero Storage / NV Impact:** Keep `/dev/sda` removed, all 107 non-`userdata` UFS partitions `ro=1`, and `rmtfs -r` unchanged.
4. **No Proprietary Blobs in Git:** `tfa98xx.cnt` (if ever needed) stays extracted locally by `tools/extract-vendor-firmware` on the user's machine; never commit `.cnt`, `.acdb`, or binary `.tplg` dumps containing vendor data.

---

## Gated Bring-Up Runbook

### Gate A0 — Offline Kernel Config, `milos.dtsi` Macros & `tfa9873` Review (Zero Phone Risk)
- **Action:**
  1. Port `lpass_{rx,tx,va}macro` and `swr1`/`swr2` nodes into `milos.dtsi` (matching `ref-milos`), keeping board nodes `status = "disabled"` in `milos-nothing-asteroids.dts`.
  2. Audit `tfa9873.c` for clean GPL-2.0 provenance, `checkpatch.pl --strict`, `W=1`, and safe default attenuation/mute on probe.
  3. Enable `CONFIG_SND_SOC_QCOM_SM8450`, `CONFIG_SND_SOC_QDSP6`, `CONFIG_SND_SOC_WCD937X_SDW`, `CONFIG_SND_SOC_LPASS_{RX,TX,VA}_MACRO`, `CONFIG_SOUNDWIRE_QCOM`, and `CONFIG_SND_SOC_TFA9873` as modules (`=m`), plus `CONFIG_BT_RFCOMM=m` (for Bluetooth HFP later).
  4. Build `device/asteroids/overlays/audio.dtso` and `out/asteroids/boot-v4-desktop-audio.img`.
- **Pass (`[V]` 2026-12-28):** `tfa9873.o` and `sc8280xp.o` compiled clean under `W=1` (`0` errors in `checkpatch --strict`), `tests/device-overlays` passed (`audio.dtso` compiles with `dtc -@`), base DTB keeps all new audio nodes `disabled`, `out/asteroids/boot-v4-desktop-audio.img` (`31 MiB`, SHA-256 `5f0f6da3f3e90eecc96c373b863c26e13d4f05c5c4c4123f58505fa5116440b2`) packed cleanly with `modem.dtso` + `audio.dtso`, and `out/asteroids/boot-v4-desktop-modem.img` (`e61fc996...`) stayed untouched. Staged stripped `snd-soc-tfa9873.ko`, `snd-soc-sc8280xp.ko`, `rfcomm.ko`, local `tfa98xx.cnt`, and `/etc/modprobe.d/omamobile-audio-bringup.conf` on the phone (no reboot yet).

### Gate A1 — Silent Bus & Codec Probe (Attended RAM Boot, No Sound Played)
- **Action (after explicit human confirmation):**
  1. RAM-boot `boot-v4-desktop-audio.img`, keep `tfa9873` / `snd-soc-sm8450` blacklisted initially, stream `/dev/kmsg`.
  2. Probe `swr1` + `swr2` + `wcd937x-sdw` -> confirm `WCD9378` RX/TX SoundWire slaves enumerate cleanly with zero bus errors.
  3. Probe `i2c13` + `tfa9873` (`0x34`, `0x35`) -> confirm both chips ACK I2C and read chip ID cleanly while muted.
  4. Load `q6apm` + `snd-soc-sm8450` + open `audioreach-tplg` -> confirm `aplay -l` and `arecord -l` list the sound card (`0` ADSP crashes, `0` kernel oops, `remoteproc0=adsp:running` stays healthy alongside sensors and modem).
- **Stop:** Any ADSP crash (`remoteproc0`), SoundWire enumeration hang, I2C NACK on `0x34`/`0x35`, or broken sensor stream.
- **Rollback:** Reboot to `out/asteroids/boot-v4-desktop-modem.img`.

### Gate A2 — Microphone Capture First (`WCD9378` `amic1` / `amic3`, Zero Speaker Risk)
- **Action:** Configure `TX_CODEC_DMA_TX_3` + `WCD9378` `AMIC1` / `AMIC3` mixer paths and record a 3-second WAV with `arecord`; verify non-zero speech waveform and clean noise floor (`-45` to `-30 dBFS` speaking).
- **Pass:** Audible clean microphone recording verified on laptop/headphones; zero overrun/ADSP errors.

### Gate A3 — Low-Volume Single-Amp & Stereo Speaker Verification (`-20 dBFS` Cap)
- **Action (announce before playing sound):**
  1. Set digital mixer ceiling to `-20 dB` (software + amp attenuation).
  2. Play a 1-second `-20 dBFS` 440 Hz tone to left/bottom amp (`0x34`) alone, then right/top amp (`0x35`) alone, confirming stereo L/R mapping and clean tone with zero clipping/crackling.
  3. Test earpiece (`receiver`) low-level routing on the top speaker.
- **Stop:** Any pop/click/DC thump, distortion, overheating, or speaker current/temp fault flag in TFA9873 status registers.

### Gate A4 — UCM2, PipeWire Integration & Shell Volume/Media Verification
- **Action:** Add ALSA UCM2 profile (`HiFi` stereo speakers + earpiece + internal mic + Bluetooth coexistence), verify PipeWire exposes `Built-in Audio` sink/source cleanly, hardware volume keys and Quick Settings audio work, and `tools/phone-smoke` reports `sound cards | ok`.
- **Pass:** Clean media playback, microphone recording, BT A2DP handoff, 6/6 sensors + 5G modem coexistence, `0` failed systemd units, and `4/4` UFS NV hashes unchanged.
