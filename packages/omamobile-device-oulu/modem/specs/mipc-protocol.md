<!-- SPDX-License-Identifier: MIT -->
# MIPC wire protocol (stock oulu `libmipc.so`)

Status: offline static RE (2026-12-18), no device access. Evidence:
`vendor_a/lib64/libmipc.so` (Ghidra/capstone disassembly),
`libmtkmipc-ril.so` (`RfxMipcData`, `RfxSender`), and cross-check with
GPL-2.0-or-later MT6878 toolkit `mm-mtk-ccci-mipc.c`/`modemd/src/mipc.rs`.

## Header (16 bytes, little-endian)

| Offset | Size | Field | Meaning |
| ---: | ---: | --- | --- |
| 0 | 4 | magic | `0x24541984` (bytes `84 19 54 24`) |
| 4 | 4 | reserved | 0 |
| 8 | 1 | sim_ps | slot bitmask: `0x01` slot0/SIM0, `0x02` slot1, `0x04` slot2, `0x08` slot3; `0xff` = global/no-slot (`INTERNAL_OPEN_REQ`, registration) |
| 9 | 1 | reserved | 0 |
| 10 | 2 | msg_id | u16 message ID (see `mipc-ids.tsv`) |
| 12 | 2 | txid | u16 transaction ID, echoed in response |
| 14 | 2 | tlv_len | u16 bytes of TLV area; packet length = 16 + tlv_len |

Slot mapping in `libmtkmipc-ril.so`:
`slotIdChangeToMipcSlotId` returns 1 for slot 0, table {2,4,8} for RIL
slots 1..3; `0xff` is used for global requests.

## TLVs

Normal TLV: `u16 type; u16 len; u8 value[len]; zero pad to 8-byte boundary`
(total = round_up(4 + len, 8)). The serializer copies 4+len bytes and
advances `(4+len+7)&~7`. Lookup uses `type & 0x7fff`.

- Tag `0x0000` in responses carries result code (u32); `getResult()`
  reads tag 0, returns 2 if absent. Success value is 0 in toolkit code;
  full enum in `libmtkmipc-ril` (`convertMipcResultToRil`) not decoded [U].
- Array/container form (from `mipc_msg_add_array`, `get_tlv_num`,
  `get_idx`): a 16-byte header with `len == 0`: `u16 type; u16 0; u32 0;
  u32 0; u16 base_idx; u16 count`, followed by element TLVs whose types
  are `base_idx + i`; `get_idx(tag, i)` looks up `base_idx + i`.
- TLVs are stored in a hashmap and serialized in iteration order; order
  is not semantically significant [I].

## Known vectors

Sample packets from GPL toolkit against stock `libmipc`/`libmtkmipc-ril`
(`modemd/src/mipc.rs`, `ccci-server.py`) and verified by parsing:

1. `INTERNAL_OPEN_REQ` (msg_id `0x0301`, slot `0xff`, txid 1; TLVs:
   `0x0100` u32=2, `0x0101` string `/dev/ttyCMIPC1`, `0x0102` u8=1):

   `8419542400000000ff00010301002800000104000200000001010f002f6465762f747479434d495043310000000000000201010001000000`

2. `NW_SET_RADIO_STATE_REQ` (msg_id `0x0403`, slot `0x01`, txid
   `0x0102`, TLV `0x0100` len1 value `01` (on) or `00` (off)):

   `841954240000000001000304020108000001010001000000`

3. `SYS_AT_REQ` (msg_id `0x0003`): `mtkfusionrild` calls
   `mipc_msg_init(3, 1)`, adds TLV `0x8100` with NUL-terminated AT string
   (e.g. `AT+EURCRPT=2`), then `mipc_msg_sync` (disasm at
   `libmtkmipc-ril` 0x1a7bd0).

## Message IDs

989 valid IDs/names extracted by emulating `mipcIdToString` in
`libmipc.so` with Unicorn (`scripts/mipc_ids.py`), saved in
`specs/mipc-ids.tsv`. Groups: NW 267, SIM 144, CALL 124, SYS 115,
DATA 80, SS 49, IMS 39, INTERNAL 27, SMS 25, APN 25, WFC 24, PHB 21,
MIPC 21, STK 17, EMBMS 11.

Common requests:

| ID | Name | Notes |
| --- | --- | --- |
| `0x0003`/`0x0004` | `SYS_AT_REQ`/`SYS_AT_CNF` | AT over MIPC, TLV `0x8100` |
| `0x0301` | `INTERNAL_OPEN_REQ` | open transport |
| `0x0307`/`0x030b` | `SYS_REGISTER_IND_REQ`/`SYS_REGISTER_CMD_REQ` | register indications/commands |
| `0x0403`/`0x0404` | `NW_SET_RADIO_STATE_REQ/CNF` | TLV `0x0100` len1 on/off |
| `0x050f`/`0x0510` | `SIM_STATUS_REQ/CNF` | SIM status |
| `0x0605`/`0x0606` | `SMS_SEND_REQ/CNF` | SMS send |
| `0x0901`/`0x0902` | `CALL_DIAL_REQ/CNF` | dial |
| `0x0201`/`0x0202`, `0x4201` | `DATA_ACT_CALL_REQ/CNF`, `DATA_ACT_CALL_IND` | data activation |
| `0x4901`/`0x4902` | `CALL_STATUS_IND`/`CALL_EVENT_IND` | call URCs |
| `0x8901`/`0x8902` | `CALL_APPROVE_INCOMING_CMD/RSP` | incoming call approval (TLVs 0x100 call id, 0x103 seq; RSP 0x100 approve, 0x102 call id, 0x103 seq) |

## Transport expectation vs mainline

- Stock `libmipc.so` `OPENCOM(path)`: `open(path, O_RDWR|O_NOCTTY|O_NONBLOCK)`,
  clear `O_NONBLOCK`, `tcgetattr`/`cfmakeraw`/`tcflush`/`tcsetattr`
  (errors ignored), then blocking read/write threads. Path is caller
  supplied: `/dev/ttyCMIPC1` in `mtkfusionrild`; default string
  `/dev/ttyCMIPC0`; alternate `/dev/wwanD0MIPC2`.
- Stock readiness: `CHECK_MD_READY` reads `ro.vendor.md.state.path1/
  path2/ready` (default `/sys/kernel/ccci/boot`) and waits for bytes
  `"md1:4"`.
- Stock power/reset: `libtrm.so` uses `/dev/ccci_md1_sta`,
  `/dev/wwan_pwrctl`.
- Mainline `L/`: MIPC channel 216/217 is `/dev/ccci_mipc1` (raw misc char
  device); readiness is sysfs `state == ready`; no tty/termios is needed;
  write/read raw MIPC packet bytes. Implement framing natively rather
  than loading stock `libmipc.so` (Bionic-only and expects the old
  readiness/tty ABI).

## Implementation notes (2026-12-19, `oulu_mipc.py` / `oulu_telephony.py`)

- **Audit fix:** the earlier prototype masked TLV type with `& 0x7fff` in
  `serialize()`, corrupting `SYS_AT_REQ` tag `0x8100` to `0x0100` on the
  wire. The codec now preserves the full 16-bit type on serialize/parse and
  masks `0x8000` only on lookup (`get`), matching `mipc_msg_get_tlv`.
- **Array TLVs:** `add_array`/`Tlv.array` encode the 16-byte extended header
  (`u16 type; u16 0; u32 0; u32 0; u16 base_idx; u16 count`) and `parse`
  round-trips it; `get_array()` returns `(base_idx, count)`. Elements are
  ordinary TLVs addressed by `base_idx + i`.
- **Stream framing:** `MipcStreamDecoder.feed()` handles partial headers,
  arbitrary read chunking, multiple frames per read, garbage resync (counts
  dropped bytes) and rejects overlong frames (`tlv_len` u16; max 65551 B).
  `parse()` rejects trailing bytes, truncated headers/TLVs and bad magic.
- **Transport/client:** `FdMipcTransport` does poll-based read/write with
  timeout, txid allocation, `request(expect_id=...)` matching and defers
  unrelated frames instead of dropping them.
- **Builders:** `make_open_req` (exact 56-B vector), `make_radio_state_req`
  (exact 24-B vector), `make_at_req` (0x8100 wire tag), `make_sim_status_req`
  (0x050f), `make_nw_get_signal_req` (0x0411), `make_nw_get_plmn_list_req`
  (0x0409), `make_call_approve_rsp` (0x8902, TLV widths inferred [I]).
  SIM/NW request/cnf TLV layouts beyond result tag remain [U]; tools emit a
  tag/length digest and do not guess field meanings.
- **Probe/RIL mock + gates:** `oulu-probe` restricts AT to a read-only
  allowlist, redacts ICCID/IMSI/IMEI by default, refuses radio-state writes
  without `--enable-radio-write`, refuses emergency calls, and supports
  `--mock` (in-memory modem). `oulu-rild` exposes the minimal JSON-line
  Unix-socket API in `specs/ril-ims-emergency.md` with the same gates and a
  hard `unsupported-no-emergency-call` error.
