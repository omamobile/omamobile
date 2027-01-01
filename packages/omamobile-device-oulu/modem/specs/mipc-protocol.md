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
- Because `len == 0` is the array-header discriminator, empty non-array
  value TLVs are not representable: `Tlv.serialize()`/`add_tlv()` reject
  zero-length values instead of emitting an ambiguous 8-byte TLV.
- TLVs are stored in a hashmap and serialized in iteration order; order
  is not semantically significant [I].

## Example messages

The codec builds requests from fields described here, not from captured
binary dumps:

1. `INTERNAL_OPEN_REQ` (`0x0301`, global slot `0xff`, txid 1): TLV
   `0x0100` u32 value 2, TLV `0x0101` string `"/dev/ttyCMIPC1"`, TLV
   `0x0102` u8 value 1.
2. `NW_SET_RADIO_STATE_REQ` (`0x0403`, slot bit 0x01): TLV `0x0100` one
   byte, `0x01` for on or `0x00` for off.
3. `SYS_AT_REQ` (`0x0003`): TLV `0x8100` carries a NUL-terminated AT
   command string.

## Message IDs

The 14 message IDs used by our tools are listed in `mipc-ids.tsv`, each
with a short description in our own words. No full vendor ID table is
included.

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
- **Builders:** `make_open_req` (56-byte message), `make_radio_state_req`
  (24-byte message), `make_at_req` (0x8100 wire tag), `make_sim_status_req`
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
