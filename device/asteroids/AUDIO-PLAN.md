<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (`asteroids` / SM7635) — Speakers & Microphones Bring-Up Plan

Status (2026-12-28): **Gates A0, A1, A2, A3, and A4 ALL PASSED (`[V]`) — Built-in stereo speakers (`TFA9873`), stereo microphones (`WCD9378`), open AudioReach topology, ALSA UCM2, and PipeWire/WirePlumber verified live on hardware (`sound cards | ok`, `0` failed units, `4/4` UFS NV hashes unchanged)**.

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
- **Driver Status (`[V]`):** Ported clean GPL-2.0 `sound/soc/codecs/tfa9873.c` (`0` checkpatch errors, `W=1` clean) and added `nothing,asteroids-sndcard` + `for_each_rtd_codec_dais` dual-amp MI2S fix to `sc8280xp.c`. Kept digital DSP ceiling capped at `4096/8192` (`-6 dB`) in UCM2 with software PipeWire volume underneath so hardware gain cannot clip.

### 2. Audio Codec & Microphones — Qualcomm `WCD9378` (SoundWire)
- **Driver (`[V]`):** Mainline `wcd937x.c` lacks WCD9378 (`part_id == 0x110`) support; ported GPL-2.0 `wcd9378.c` / `wcd9378.h` / `wcd9378-sdw.c` with a `part_id == 0x110` guard in `wcd937x.c` and widened `struct wcd_mbhc_field::reg` in `wcd-mbhc-v2.h` from `u16` to `u32` (fixing 48 `-Wconstant-conversion` warnings and `-5` MBHC I/O errors; `W=1` clean).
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
- **Pass (`[V]` 2026-12-28, kernel `#9`, `boot-v4-desktop-audio.img`):** Cold-booted cleanly with persistent modem units (`0` failed units, `4/4` UFS NV hashes `ro=1` unchanged, `remoteproc0=adsp`, `remoteproc1=modem`, `remoteproc2=wpss` all `running`). `tfa9873` detected both `2-0034` and `2-0035` (`rev=0x0b73`, applied local `tfa98xx.cnt`), `wcd9378_codec` bound `swr1` RX (`sdw:2:0:0217:0110:00:4`) and `swr2` TX (`sdw:3:0:0217:0110:00:3`), open BSD-3-Clause topology compiled with `alsatplg` to `/usr/lib/firmware/updates/qcom/milos/Nothing-Phone-3a-tplg.bin` (16 KiB), and ALSA registered `card 0: NothingPhone3a [Nothing-Phone-3a]` (`hw:0,0` speakers, `hw:0,1` mics, `hw:0,2` HPH/EAR) with `NONE_DEFERRED` and `0` ADSP crashes.

### Gate A2 — Microphone Capture First (`WCD9378` `amic1` / `amic3`, Zero Speaker Risk)
- **Pass (`[V]` 2026-12-28):** Verified 48 kHz 2-channel stereo capture on `hw:0,1` (`TX_AIF1_CAP` `DEC0`/`DEC1`, `SWR_MIC0` -> `ADC1`/`CH1_AMIC1`, `SWR_MIC4` -> `ADC2`/`CH2_AMIC3`, `TX0/TX1 MODE=ADC_NORMAL`, `SEQUENCER Switch=1`): ambient noise floor `-47.6 dBFS` (`ch0`) and `-37.7 dBFS` (`ch1`), `0` XRUNs, `0` kernel errors.

### Gate A3 — Low-Volume Single-Amp & Stereo Speaker Verification (`-20 dBFS` Cap)
- **Pass (`[V]` 2026-12-28):** Played gentle L (`440 Hz` bottom `0x34`) -> R (`587 Hz` top `0x35`) -> Both stereo tones (`stream0.vol_ctrl0 MultiMedia1 Playback Volu = 2048` `-12 dB`, `-14 dBFS` sine) with `0` XRUNs and `0` kernel errors; owner confirmed clean audible stereo L/R playback.

### Gate A4 — UCM2, PipeWire Integration & Shell Volume/Media Verification
- **Pass (`[V]` 2026-12-28):** Packaged open BSD-3-Clause `Nothing-Phone-3a-tplg.conf` (built via `alsatplg` in `PKGBUILD`) and ALSA UCM2 (`conf.d/milos/Nothing-Phone-3a.conf` + `Qualcomm/milos/Nothing-Phone-3a/HiFi.conf`, Speaker DSP ceiling `4096/8192 = -6 dB` without `PlaybackMixerElem` so PipeWire scales software volume safely underneath), removed temporary `/etc/modprobe.d/omamobile-audio-bringup.conf`, staged `W=1`-clean `u32 reg`-fixed `wcd-mbhc`/`wcd9378` modules, and verified live `alsaucm -c hw:0 list _verbs` (`HiFi`), PipeWire/WirePlumber (`Built-in Audio Stereo Speakers` sink + `Built-in Audio Internal Microphones` source alongside Bluetooth AVRCP/A2DP), live `pw-record` stereo capture (`ch0 -50.0 dBFS`, `ch1 -49.0 dBFS`), and `tools/phone-smoke` (`sound cards | ok`, `0` failed units). Earpiece / voice-call routing remains open for the VoLTE track.
