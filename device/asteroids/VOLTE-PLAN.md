<!-- SPDX-License-Identifier: MIT -->
# Nothing Phone (3a) (`asteroids` / SM7635) — VoLTE Calls & Earpiece Bring-Up Plan

Status (2026-12-28): **Gates V0–V4 PASSED (`[V]`) — Live audible VoLTE voice calls + hardware earpiece routing verified on Vivacom BG (`284-03`)** (incoming VoLTE call untested; emergency calls unsupported).

Target hardware: **Nothing Phone (3a)** (`asteroids`, Model `A059`, EEA 12 GB / 256 GB, Qualcomm Snapdragon 7s Gen 3 / `SM7635` / `milos`).
Goal: Bring up two-way VoLTE voice calling (outgoing & incoming calls in `omaphone` + Omarchy Call Card) and true top-speaker hardware earpiece routing (`HiFi (Earpiece, Mic)`) using Omamobile's Qualcomm IMS stack (Catcrafts `imsd` + `omatel-agent` IMS backend + `OMATEL_CALL_PROFILE`, following `omamobile/omamobile#1529` and `omamobile/omatel#21`), while keeping UFS NV partitions read-only (`rmtfs -r`) and earpiece audio strictly ear-safe.

`[V]` = verified on real hardware or in stock artifacts. `[I]` = inference to verify at gate.

---

## Verified Starting Baseline (`[V]`)

- **Modem & IMS Capabilities (`Vivacom BG`, `qmicli` + `qrtr-lookup`):**
  - QRTR services active: `Voice service` (9), `IMS QMI Priv` (77), `IMS application` (33), `IMS settings` (18).
  - LTE serving system reports `Voice support: 'yes'`, `IMS voice support: 'yes'`, `5G NSA Available: 'yes'`.
  - WDS 3GPP Profile `[2]` is already provisioned with `APN: 'ims'`, `APN type: 'ims'`, `PDP type: 'ipv4-or-ipv6'`, `PDP context number: '2'`.
- **Audio Hardware (`TFA9873` + `WCD9378`):**
  - `2-0034` (`Left`) = bottom speaker; `2-0035` (`Right`) = top earpiece/speaker.
  - Stock `tfa98xx.cnt` contains distinct `speaker` (`DCA=1` boost ON) and `receiver` (`DCA=0` boost OFF, `0x02[4]=1`, `0x5f[9:6]=15` earpiece gain) profiles for both devices.
  - PipeWire/WirePlumber exposes `Nothing-Phone-3a` via ALSA UCM2 (`HiFi`), with stereo speakers (`hw:0,0`) and stereo `AMIC1`/`AMIC3` mics (`hw:0,1`) verified live.
- **Missing Kernel Prerequisite (`[V]`):**
  - Running kernel `#9` (`boot-v4-desktop-audio.img`) already has `CRYPTO_AUTHENC=y`, `CRYPTO_AES=y`, `CRYPTO_CBC=y`, `CRYPTO_HMAC=y`, `CRYPTO_SHA1=y`, `CRYPTO_SHA256=y`, `CRYPTO_MD5=m`, `CRYPTO_DES=m`, but lacks `XFRM_USER`, `INET_ESP`, `INET6_ESP`, and `CRYPTO_NULL` required for IMS IPsec SAs.

---

## Hard Safety Invariants

1. **Zero UFS / NV Writes:** Keep `/dev/sda` removed, all 107 non-`userdata` UFS partitions `ro=1`, `rmtfs -r -v -o /var/lib/omamobile/modem-efs` strictly read-only RAM-shadow (never `-P`), and never write `stop` to MPSS remoteproc. Re-check `4/4` UFS NV SHA-256 hashes after live VoLTE calls.
2. **Ear-Safe Earpiece Ceiling:** Top earpiece (`2-0035`) is held directly against the user's ear. Keep bottom amp (`2-0034`) powered down (`Left Amp Switch = 0`), top amp in hardware `Receiver` profile (`DCA=0`, boost OFF), and digital DSP ceiling at `<= 2048/8192` (`-12 dB`) during bring-up before holding to an ear.
3. **No PII in Logs or Git:** Ship `imsd` with Omamobile's `0003-do-not-log-imsi.patch` so IMSI, IMEI, AOR, P-Associated-URIs, SIP message bodies, and phone numbers never enter the journal or public reports.
4. **Opt-In Gating & Rollback:** Keep IMS units gated behind `/etc/omamobile/ims.enable` and `ExecCondition=/usr/bin/modprobe -q -a xfrm_user esp4 esp6` (matching `dodge`). Preserve `out/asteroids/boot-v4-desktop-audio.img` untouched as instant rollback while testing `out/asteroids/boot-v4-desktop-volte.img`.
5. **Emergency Calls Unsupported:** `omaphone` / `omatel-agent` explicitly refuse emergency numbers (`112`, `911`, etc.); never represent this WIP port as supporting emergency calls.

---

## Gated Bring-Up Runbook

### Gate V0 — Offline Kernel IPsec + `tfa9873` Earpiece Driver + `imsd` / `omatel` Build
- **Action:**
  1. Enable `CONFIG_XFRM=y`, `CONFIG_XFRM_ALGO=y`, `CONFIG_XFRM_USER=m`, `CONFIG_INET_ESP=m`, `CONFIG_INET6_ESP=m`, `CONFIG_INET_XFRM_TUNNEL=m`, `CONFIG_INET6_XFRM_TUNNEL=m`, `CONFIG_NET_KEY=m`, and `CONFIG_CRYPTO_NULL=y` in `device/asteroids/kernel.config` and kernel build.
  2. Add clean `Amp Switch` (per-amp power/mute gate) and `Amp Mode` (`Speaker` / `Receiver` applying `tfa98xx.cnt` profiles with `DCA=0` in Receiver mode) to `sound/soc/codecs/tfa9873.c` (`checkpatch --strict` and `W=1` clean).
  3. Build `out/asteroids/boot-v4-desktop-volte.img` (keeping `boot-v4-desktop-audio.img` untouched) and stage new modules on phone.
  4. Update `HiFi.conf` UCM2 with `SectionDevice."Earpiece"` (`ConflictingDevice [ "Speaker" ]`) so PipeWire exposes both `HiFi (Speaker, Mic)` and `HiFi (Earpiece, Mic)`.
  5. Build `vo-amrwbenc`, Catcrafts `imsd` (pinned `640d26124885` + Omamobile PR #1529 patches + `imsd-uim-auth`), and `omatel-agent` (`omamobile/omatel#21` IMS backend + `OMATEL_CALL_PROFILE`) on-device for `aarch64`.

### Gate V1 — Attended RAM Boot into IPsec Kernel & Ear-Safe Earpiece Verification
- **Action (after explicit human confirmation):**
  1. RAM-boot `out/asteroids/boot-v4-desktop-volte.img`; verify `modprobe -a xfrm_user esp4 esp6`, `0` failed units, `4/4` UFS NV partitions `ro=1`, `remoteproc0/1/2` running, and `NothingPhone3a` sound card active.
  2. Verify PipeWire lists both `HiFi (Speaker, Mic)` and `HiFi (Earpiece, Mic)` profiles.
  3. Switch to `HiFi (Earpiece, Mic)` and play a gentle `-18 dBFS` tone (announced first), confirming ONLY the top earpiece (`2-0035`) plays cleanly at low ear-safe volume while bottom speaker (`2-0034`) stays silent; switch back to `HiFi (Speaker, Mic)` and confirm stereo speakers restore cleanly.

### Gate V2 — IMS PDN Bring-Up & SIP/AKA VoLTE Registration (`imsd`)
- **Action:**
  1. Bring up the `ims` bearer (`qmapmux0.1@rmnet_ipa0`) alongside internet data (`qmapmux0.0`), confirming P-CSCF IP & route and verifying internet data stays unaffected.
  2. Start `imsd` cleanly; verify USIM AKA auth (`imsd-uim-auth`), IPsec ESP SA creation (`ip xfrm state` shows active SAs without leaking keys), and `net.catcrafts.IMS1` reporting `Registered=true`.
  3. Confirm zero PII (IMSI/IMEI/phone numbers) in `journalctl -u imsd`.

### Gate V3 — Live Outgoing & Incoming VoLTE Calls (`omaphone` + `omatel-agent`)
- **Action (attended with owner):**
  1. Configure `OMATEL_CALL_PROFILE="HiFi (Earpiece, Mic)"` drop-in and restart `omatel-agent`; confirm `org.omamobile.Phone1` attaches to `imsd`.
  2. Place an outgoing call from `omaphone` -> verify automatic switch to `HiFi (Earpiece, Mic)` before media starts, clear 2-way voice audio, and automatic restore to `HiFi (Speaker, Mic)` + mic release on hang-up.
  3. Receive an incoming call -> verify ringing + call card + answer -> 2-way audio -> clean hang-up.
  4. Re-verify `4/4` UFS NV hashes byte-for-byte unchanged (`ro=1`) and `tools/phone-smoke` passing.

### Gate V4 — Packaging, Docs & PR #1722 Update
- **Action:** Persist `HiFi.conf` earpiece profile, opt-in IMS systemd units/drop-ins (gated on `/etc/omamobile/ims.enable`), `device/asteroids/kernel.config`, `VOLTE-PLAN.md`, `NOTES.md`, and `docs/DEVICES.md`; run `tools/pr-check` + `tests/packages omamobile-device-asteroids` and push to PR #1722.

---

## Verified Hardware Results (`2026-12-28`, `[V]`)

- **Gate V0 & V1 PASS (`out/asteroids/boot-v4-desktop-volte.img`, SHA-256 `7c23e7f1cf2814c7e0d5ac2ddcb5c17b3c00114cedf8189c7b84438547687678`, kernel `7.3.0-rc6-omamobile-push1-g7ac3b99b38a0-dirty #10`):**
  - Enabled IPsec options in `device/asteroids/kernel.config`; `modprobe -a xfrm_user esp4 esp6` loads cleanly alongside `xfrm_algo` and `crypto_null`.
  - Extended `sound/soc/codecs/tfa9873.c` with `SOC_SINGLE_BOOL_EXT("Amp Switch")` and `SOC_ENUM_EXT("Amp Mode")` (`Speaker` / `Receiver`, applying exact `tfa98xx.cnt` profile records with `DCA=0` boost disabled in `Receiver` mode; `checkpatch.pl --strict` `0 errors, 0 warnings`, `W=1` clean).
  - Updated `HiFi.conf` UCM2 with `SectionDevice."Earpiece"` (`ConflictingDevice [ "Speaker" ]`, `Left Amp Switch = 0`, `Right Amp Mode = Receiver`, `Right Amp Switch = 1`, `stream0.vol_ctrl0 = 2048` `-12 dB`). PipeWire exposes both `HiFi (Mic, Speaker)` (default) and `HiFi (Earpiece, Mic)`; verified live mixer toggle and gentle `-18 dBFS` 523 Hz earpiece tone with bottom speaker silent.
- **Gate V2 PASS (Automatic IPv4 IMS PDN & Live Vivacom BG Registration):**
  - Built `vo-amrwbenc 0.1.3`, Catcrafts `imsd` (`640d26124885` + Omamobile PR #1529 patches `0001..0004` + `imsd-uim-auth` + IPv4 IMS PDN/P-CSCF discovery patch, `10/10` unit tests passing), and `omatel-agent` (`omamobile/omatel#21` with `OMATEL_CALL_PROFILE`).
  - Discovered Vivacom BG (`284-03`, Nokia IMS core) operates an **IPv4-only IMS PDN** (`qmapmux0.1`, MTU `1358`, IPv4 P-CSCFs returned via QMI WDS TLV `0x23` when connecting WDS `profile-id=2` with `IMS_IP_TYPE=ipv4v6`).
  - Updated `ims-pdn-up.sh` with dual-stack IPv6/IPv4 support, IPv4 P-CSCF PCO discovery (`pco-requested 1, profile-pcscf-via-pco 1`), and idempotent `ufw-before-input` / `ufw6-before-input` rules (`esp`, TCP/UDP `45061:45062`, UDP `50004:50005`).
  - Real `omamobile-asteroids-ims-pdn.service` + `imsd.service` (opt-in behind `/etc/omamobile/ims.enable`) brought up `qmapmux0.1` alongside `qmapmux0.0` (5G/LTE data unaffected), established `4` IPsec ESP SAs (`aes-cbc` + `hmac-sha-1-96`), logged `REGISTERED (fresh)` + `reg-event SUBSCRIBE -> 200` + `reg-event: our binding is active`, redacted all PII (`<redacted>`), and connected `omatel-agent` (`imsd found` -> `IMS registration`).
- **Gate V3 PASS (Live Audible VoLTE Calls + Safety Invariants):**
  - Carrier finding on Vivacom BG (`284-03`, Nokia MGW): offering narrowband `AMR/8000` (`pt=99`) caused the Nokia media gateway to accept `200 OK` while reporting `sender_pkts=0` in RTCP SR; setting `/etc/imsd.env` `PRECOND=1` and `CODECS=AMR-WB,PCMA` immediately unlocked live RTP downlink on both `AMR-WB/16000` (`rx=183`) and `PCMA/8000` (`rx=254, rx_played=254, tx=274, tx_mic=257, late=0, qdrop=0`, speech RMS `-17.2 dBFS`, peak `-3.1 dBFS`).
  - Verified live outgoing VoLTE calls to carrier IVR `123` with clear audible voice in the top earpiece (`HiFi (Earpiece, Mic)`), bottom speaker silent, live mic uplink active, and automatic profile restoration to `HiFi (Mic, Speaker)` on hang-up.
  - Safety invariants re-verified post-call: `0` failed systemd units, `107/107` non-`userdata` UFS partitions `ro=1` (`non_userdata_rw=0`), `4/4` UFS NV hashes (`modemst1`, `modemst2`, `fsg`, `fsc`) matched the pre-radio EFS baseline byte-for-byte, and `tools/phone-smoke` passed all required checks (`storage guard`, `root`, `kernel health`, `systemd units`, `USB gadget`, `display`, `GPU`, `session`, `lock`, `touch`, `buttons`, `Wi-Fi`, `battery`, `sound cards`, `sensors`, `thermal`).
- **Open follow-ups:**
  - Incoming VoLTE call (`MT INVITE`) verification with a second handset (and checking `omatel-agent` profile switch timing before `imsd-media` spawns `pw-play`/`pw-record` on answer).
  - Emergency calls (`112`, `911`) remain explicitly unsupported.
  - Upstream IPv4 IMS PDN + `ufw` rules to `imsd` / `omamobile/omamobile#1529` and `tfa9873` `Amp Switch`/`Amp Mode` to `linux-omamobile`.
