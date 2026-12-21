<!-- SPDX-License-Identifier: MIT -->
# oulu telephony RIL / IMS / VoLTE / emergency-call coupling notes

Status: offline notes (2026-12-19). No device access; no vendor blobs.
Sources: `USERSPACE-RE.md` §§1, 3.1-3.4, `FIRMWARE-RE.md` §8, owner
`vendor_a` extraction (read-only, not committed), and `mipc-ids.tsv`.

## 1. Stock RIL stack (Android Bionic/AIDL binder)

| Layer | Component | Coupling |
| --- | --- | --- |
| launcher | `/vendor/bin/hw/mtkfusionrild` | `-l libmtk-ril.so`; opens `/dev/ttyCMIPC1`, `/dev/ttyC0`; dlopens `RIL_Init`; AOSP-style event loop |
| registrar | `librilfusion.so` | `AServiceManager_addService`; registers AIDL v2 `IRadioConfig/default`, per-slot `IRadioData/Messaging/Modem/Network/Sim/Voice/Ims`, `ISap`, and `vendor.mediatek.hardware.mtkradioex.{data,dch,ims,messaging,modem,network,rcs,sim,voice}` (~37 services for DSDS); imports 9 `android.hardware.radio.*-V2-ndk.so` + `android.hardware.radio.ims-V1-ndk.so` |
| RIL impl | `libmtk-ril.so` / forced `libmtkmipc-ril.so` (`ro.vendor.mtk_mipc_support=1`) | Bionic, binder NDK, HIDL base, `netdagent`, `libtflite.so`, MTK RIL libs, Android properties, sockets `sap_uim_socket1`, `rild-oem`, `volte_imsvt1`, `rild-atci`; 989 MIPC message IDs |
| transport | `libmipc.so`, `libtrm.so` | Bionic; `/dev/ttyCMIPC*` raw tty termios + readiness `md1:4` from `/sys/kernel/ccci/boot`; `/dev/ccci_md1_sta`, `/dev/wwan_pwrctl` |
| init | `mtkrild.rc` | service `vendor.ril-daemon-mtk`; user `radio`; groups include `net_admin net_raw inet audio log`; capabilities `BLOCK_SUSPEND NET_ADMIN NET_RAW WAKE_ALARM`; oneshot, disabled; started by `vendor.ril.mtk=1` / `ro.vendor.mtk_mipc_support=1` |

Why the stock RIL cannot run on Omarchy:

1. Every library is Android 34 AArch64 Bionic (`/system/bin/linker64`, bionic
   `libc`, `libc++`, `liblog`, `libcutils`, `libbinder*`, `libhidlbase`), not
   glibc/musl.
2. It needs Android binder/hwservicemanager/servicemanager/vndservicemanager,
   Android property service, `netdagent`, and an AIDL `IRadio` client
   (telephony framework); there is no D-Bus/ModemManager bridge.
3. It expects the vendor kernel ABI (`/dev/ttyCMIPC*`, `/dev/ttyC*`,
   `/dev/ccci_ioctl0..4`, `/dev/ccci_ccb_ctrl`, `/dev/ccci_md1_sta`,
   `/sys/kernel/ccci/boot` = `md1:4`, CCB/state/RPC ioctls). The mainline
   driver provides misc `/dev/ccci_*` channels, read-only/limited compat
   ioctls and `/sys/kernel/ccci/boot`, but no tty layer, no full CCB page
   protocol, no `ccci_ioctl0..4`, no `wwan_pwrctl`.
4. `libtflite.so`/`libprotobuf` and vendor sockets/services complete the
   closure. A vendor-RIL chroot would be a heavy Android runtime container,
   a fallback/oracle only.

## 2. Native minimal RIL bring-up (`oulu-rild`)

`user-tools/pkg/omamobile-modem-oulu/src/oulu-rild` is **not** an Android
binder RIL. It is an owner-only AF_UNIX JSON-line service (socket mode 0600)
that exposes only bring-up-safe telephony reads plus an explicitly gated
radio-state write:

| Method | Backing | Notes |
| --- | --- | --- |
| `ril.getCapabilities` | static | reports supported/unsupported matrix and emergency policy |
| `ril.getSimStatus` | MIPC `0x050f SIM_STATUS_REQ` (+ AT `AT+CPIN?`, `AT+CCID` redacted) | reply TLV schema beyond result is [U]; digest only |
| `ril.getRegistrationState` | AT `AT+CREG?`, `AT+CEREG?` | read-only allowlist |
| `ril.getSignalStrength` | AT `AT+CSQ` | parse RSSI/BER/dBm |
| `ril.getNetworkStatus` | AT `CREG/CEREG/CGATT/CSQ/COPS` + optional MIPC `0x0411` | MIPC get-signal schema inferred [I] |
| `ril.getRadioState` | AT `AT+CFUN?` | read-only |
| `ril.setRadioState` | MIPC `0x0301 OPEN` then `0x0403 NW_SET_RADIO_STATE_REQ` | refused (-32001) unless `--enable-radio-write`; on-device human gate first |
| `ril.emergencyDial` / `ril.emergencyCall` | **none** | always error -32002 `unsupported-no-emergency-call`; never touches modem |
| `ril.dial`, `answerCall`, `hangup`, `sendSms`, `activateData`, `deactivateData`, `imsRegister`, `getImsState` | **none** | error -32003 `not-implemented` |

Mapping to stock AIDL (for a future bridge or vendor-chroot adapter):

| Stock AIDL call | Native method | Status |
| --- | --- | --- |
| `IRadioConfig.getSimSlotsStatus` | not exposed | [U], needs MIPC/AT schema |
| `IRadioSim.getSimStatus` / `getIccCardStatus` | `ril.getSimStatus` partial | only CPIN/CCID/status result; no full AIDL struct |
| `IRadioNetwork.getSignalStrength` / `getRegistrationState` | `ril.getSignalStrength`, `ril.getRegistrationState` | AT data only |
| `IRadioModem.getRadioState` / `setRadioPower` | `ril.getRadioState`, gated `ril.setRadioState` | write gate enforced |
| `IRadioMessaging` (SMS) | not implemented | needs SMS MIPC/AT schema + test SIM gate |
| `IRadioData` (data) | not implemented | needs AT `CGDCONT`/`EIF` or MIPC `APN_*`/`DATA_ACT_CALL` + `ccmni` netdev + networkd |
| `IRadioVoice` (calls) | not implemented | needs call control + speech/audio + approval |
| `IRadioIms` / `IMtkRadioExIms` | not implemented | needs full IMS stack |

Developer options / properties that would need shims in a vendor-RIL
container: `ro.vendor.mtk_mipc_support=1`, `persist.vendor.ims_support=1`,
`persist.vendor.volte_support=1`, `persist.vendor.mtk.volte.enable=1`,
`persist.vendor.mims_support=2`, `persist.vendor.radio.msimmode=dsds`,
`ro.vendor.md.state.path1/path2/ready`, `vendor.ril.mtk`, plus
`netdagent`, `vndbinder`, `servicemanager`, `hwservicemanager`, properties,
and audio services.

## 3. MIPC coupling for calls / IMS (IDs verified in `mipc-ids.tsv`)

Call/voice families (124 CALL IDs): `CALL_DIAL_REQ/CNF` `0x0901/0x0902`,
`CALL_HANGUP_REQ/CNF` `0x0905/0x0906`, `CALL_ANSWER_REQ/CNF`
`0x0907/0x0908`, `CALL_GET_CALL_STATUS_REQ/CNF` `0x0909/0x090a`,
`CALL_GET_ECC_LIST` `0x0913/0x0914`, `CALL_IVS_ONEKEY_ECALL`
`0x091b/0x091c`, `CALL_APPROVE_INCOMING_CMD/RSP` `0x8901/0x8902`,
`CALL_STATUS_IND` `0x4901`, `CALL_EVENT_IND` `0x4902`.

IMS/WFC families: `IMS_*` `0x0a00..0x0a1d` (config/state/PDIS/NAPTR/
service session/UAC/data channel), indications `IMS_STATE_IND` `0x4a01`,
`IMS_SUPPORT_ECC_IND` `0x4a02`, `IMS_REG_IND` `0x4a05`, `IMS_VOPS_IND`
`0x4a07`; WFC `0x0b00..0x0b09` incl. `WFC_SET_EMC_AID_REQ` `0x0b04`.
Exact TLV schemas for these are **not decoded** [U]; IDs alone do not
provide a call or emergency implementation.

## 4. VoLTE / IMS / VoWiFi feasibility

- Stock IMS is an Android `system_ext` Java `ImsService` + `libimsma*`
  media plane + vendor `librcs_volte_core.so`, `rcs_volte_stack`,
  `volte_rcs_ua`, `volte_clientapi_ua`, `libipsec_ims_shr.so`, talking over
  HIDL/AIDL binder, local sockets and Android audio/telephony HALs. It is
  not a standalone Linux daemon.
- Modem exposes IMS ports `/dev/ccci_imsa/imsc/imsdc/imsem/imsm/imsv` and
  `ccci_epdg1..4` (not created by the mainline driver yet) and expects a
  SIP UA / IMS framework over MIPC `IMS_*`/`CALL_*` plus an IMS PDN over
  `ccmni` and IPsec/ePDG for Wi-Fi calling.
- A native implementation needs IMS APN/PDN, P-CSCF discovery, ISIM/AKA
  credentials, SIP REGISTER/INVITE, SDP/RTP, AMR-WB/EVS codecs, 3GPP
  headers/PANI, carrier profiles from `mcf_ota`/`carrier`, audio path and
  the modem's UAC/call approval. This is a large standalone project, not a
  bring-up checkbox. A vendor IMS container would require the Android
  framework/Java IMS stack + audio/binder; defer.
- Voice path gaps: `/dev/ccci_aud` exists in the driver, but raw audio
  mmap (`/dev/ccci_raw_audio`), speech/audio routing (MT6878 AFE/MT6369
  hostless audio), MIPC call approval/indications, and call audio are not
  implemented. Calls/VoLTE/VoWiFi are therefore **not supported** now.

## 5. Emergency-call policy (hard rule)

1. **Never claim emergency calling.** This port has no ECC/regulatory path,
   no IMS, no CS fallback, no voice audio, no carrier certification, no
   stable modem reset/thermal/suspend behavior.
2. **Never dial or test emergency numbers** during bring-up (no 112/911/000
   etc., AT or MIPC). `CALL_GET_ECC_LIST`/`IMS_SUPPORT_ECC_IND`/`WFC_SET_EMC_AID`
   are listed only as protocol facts, not implemented.
3. `oulu-probe emergency` and `oulu-rild ril.emergencyDial` refuse and touch
   nothing; automated tests assert refusal.
4. **Keep stock Android slot A bootable** for calls/emergency until a
   separately designed, certified voice path exists. Document/communicate
   that Omarchy on this device is not an emergency phone.
5. Any future emergency/VoLTE work must be a separate gated design with
   legal/regulatory review; no "best-effort" emergency claim.

## 6. Remaining unknowns

- Exact TLV schemas for SIM status, signal, SMS, calls, IMS/WFC.
- Whether oulu `mtkfusionrild` uses `libmtk-ril.so` or forced
  `libmtkmipc-ril.so` at runtime (property suggests forced; exact runtime
  selection [U]).
- Whether NR17 firmware requires MIPC vs AT for data bearer setup
  (`AT+EIF` vs `APN_*`/`DATA_ACT_CALL`).
- `libccci_tc1_srv.so` location and whether any RPC op outside our safe
  subset is required during HS2.
- Speech channel/audio implementation and call approval flow.
- IMS/ePDG ports needed by modem and carrier config selection from `mcf_ota`.
