#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MIPC wire codec for MT6878/oulu stock telephony protocol (offline).

Derived from the protocol descriptions in ../specs/mipc-protocol.md and
../specs/mipc-ids.tsv (protocol facts only; no vendor code or binary data).

Wire format (LE):
  0..3   u32 magic 0x24541984
  4..7   u32 reserved (0)
  8      u8  sim_ps slot bitmask (0xff = global)
  9      u8  reserved (0)
  10..11 u16 msg_id
  12..13 u16 txid
  14..15 u16 tlv_len (bytes of TLV area after the 16-byte header)

TLV: u16 type, u16 len, value[len], zero pad to 8-byte boundary.
  * The 0x8000 bit is part of the wire type (e.g. TAG_AT_CMD 0x8100) and is
    preserved on serialize; lookup masks it off (type & 0x7fff), matching
    mipc_msg_get_tlv in libmipc.
  * Array/container TLV: type, u16 0, u32 0, u32 0, u16 base_idx, u16 count
    (16 bytes, no following value; elements follow as ordinary TLVs whose
    types are base_idx + i).
"""
from __future__ import annotations

import errno
import os
import select
import struct
import time
from dataclasses import dataclass, field

MIPC_MAGIC = 0x24541984
MIPC_HDR_LEN = 16
MIPC_MAX_TLV_LEN = 0xFFFF
MIPC_MAX_PACKET_LEN = MIPC_HDR_LEN + MIPC_MAX_TLV_LEN
SLOT_GLOBAL = 0xFF
SLOT_BITS = (0x01, 0x02, 0x04, 0x08)  # SIM/slot 0..3
SLOT_VALID_MASK = 0x0F
TAG_RESULT = 0x0000
TAG_PARAM = 0x0100
TAG_STRING = 0x0101
TAG_BYTE = 0x0102
TAG_AT_CMD = 0x8100  # SYS_AT_REQ payload string (NUL-terminated)
TYPE_FLAG = 0x8000
TYPE_MASK = 0x7FFF

# Message IDs used by the bring-up tools (full table: specs/mipc-ids.tsv).
MSG_SYS_AT_REQ = 0x0003
MSG_SYS_AT_CNF = 0x0004
MSG_INTERNAL_OPEN_REQ = 0x0301
MSG_INTERNAL_OPEN_CNF = 0x0302
MSG_NW_SET_RADIO_STATE_REQ = 0x0403
MSG_NW_SET_RADIO_STATE_CNF = 0x0404
MSG_NW_GET_PLMN_LIST_REQ = 0x0409
MSG_NW_GET_PLMN_LIST_CNF = 0x040A
MSG_NW_GET_SIGNAL_REQ = 0x0411
MSG_NW_GET_SIGNAL_CNF = 0x0412
MSG_SIM_STATUS_REQ = 0x050F
MSG_SIM_STATUS_CNF = 0x0510
MSG_CALL_APPROVE_INCOMING_CMD = 0x8901
MSG_CALL_APPROVE_INCOMING_RSP = 0x8902


class MipcError(ValueError):
    """Malformed MIPC packet/frame."""


def _align8(n: int) -> int:
    return (n + 7) & ~7


def valid_slot_mask(sim_ps: int) -> bool:
    return sim_ps == SLOT_GLOBAL or (0 < sim_ps <= SLOT_VALID_MASK and sim_ps & ~SLOT_VALID_MASK == 0)


@dataclass
class Tlv:
    type: int
    value: bytes = b""
    array_base: int | None = None
    array_count: int | None = None

    @classmethod
    def array(cls, tlv_type: int, base_idx: int, count: int) -> "Tlv":
        return cls(
            type=tlv_type & 0xFFFF,
            value=struct.pack("<HH", base_idx & 0xFFFF, count & 0xFFFF),
            array_base=base_idx & 0xFFFF,
            array_count=count & 0xFFFF,
        )

    @property
    def is_array(self) -> bool:
        return self.array_base is not None and self.array_count is not None

    @property
    def lookup_type(self) -> int:
        return self.type & TYPE_MASK

    def serialize(self) -> bytes:
        if self.is_array:
            if not (0 <= self.array_base <= 0xFFFF and 0 <= self.array_count <= 0xFFFF):
                raise MipcError("array TLV base/count out of range")
            return struct.pack(
                "<HHIIHH",
                self.type & 0xFFFF,
                0,
                0,
                0,
                self.array_base,
                self.array_count,
            )
        value = bytes(self.value)
        if len(value) == 0:
            raise MipcError("empty non-array TLV is not representable (len 0 is array header)")
        if len(value) > MIPC_MAX_TLV_LEN:
            raise MipcError("TLV value too long")
        body = struct.pack("<HH", self.type & 0xFFFF, len(value)) + value
        return body + b"\x00" * (_align8(len(body)) - len(body))


@dataclass
class MipcMessage:
    msg_id: int
    sim_ps: int = SLOT_GLOBAL
    txid: int = 0
    tlvs: list[Tlv] = field(default_factory=list)

    def header(self) -> bytes:
        tlv_len = sum(len(t.serialize()) for t in self.tlvs)
        if tlv_len > MIPC_MAX_TLV_LEN:
            raise MipcError("MIPC TLV area exceeds u16 length")
        return struct.pack(
            "<IIBBHHH",
            MIPC_MAGIC,
            0,
            self.sim_ps & 0xFF,
            0,
            self.msg_id & 0xFFFF,
            self.txid & 0xFFFF,
            tlv_len,
        )

    def serialize(self) -> bytes:
        out = bytearray(self.header())
        for tlv in self.tlvs:
            out.extend(tlv.serialize())
        return bytes(out)

    def get(self, tlv_type: int) -> bytes | None:
        want = tlv_type & TYPE_MASK
        for t in self.tlvs:
            if not t.is_array and t.lookup_type == want:
                return t.value
        return None

    def get_array(self, tlv_type: int) -> tuple[int, int] | None:
        want = tlv_type & TYPE_MASK
        for t in self.tlvs:
            if t.is_array and t.lookup_type == want:
                return t.array_base, t.array_count
        return None

    def get_u32(self, tlv_type: int) -> int | None:
        v = self.get(tlv_type)
        if v is None or len(v) < 4:
            return None
        return struct.unpack_from("<I", v, 0)[0]

    def get_i32(self, tlv_type: int) -> int | None:
        v = self.get_u32(tlv_type)
        if v is None:
            return None
        return struct.unpack("<i", struct.pack("<I", v))[0]

    def result_code(self) -> int | None:
        return self.get_u32(TAG_RESULT)

    def result_ok(self) -> bool:
        return self.result_code() == 0


def add_tlv(msg: MipcMessage, tlv_type: int, value) -> MipcMessage:
    """Append a TLV. int -> u32 LE, str -> UTF-8 + NUL, bytes/bytearray as-is."""
    if isinstance(value, bool):
        value = struct.pack("<I", int(value))
    elif isinstance(value, int):
        value = struct.pack("<I", value & 0xFFFFFFFF)
    elif isinstance(value, str):
        value = value.encode("utf-8") + b"\x00"
    value = bytes(value)
    if len(value) == 0:
        raise MipcError("empty non-array TLV is not representable (len 0 is array header)")
    msg.tlvs.append(Tlv(tlv_type & 0xFFFF, value))
    return msg


def add_array(msg: MipcMessage, tlv_type: int, base_idx: int, count: int) -> MipcMessage:
    msg.tlvs.append(Tlv.array(tlv_type, base_idx, count))
    return msg


def parse(data: bytes, *, max_packet_len: int = MIPC_MAX_PACKET_LEN,
          allow_trailing: bool = False) -> MipcMessage:
    if len(data) < MIPC_HDR_LEN:
        raise MipcError("short MIPC header")
    magic, reserved, sim_ps, rsv8, msg_id, txid, tlv_len = struct.unpack_from(
        "<IIBBHHH", data, 0
    )
    if magic != MIPC_MAGIC:
        raise MipcError(f"bad MIPC magic 0x{magic:08x}")
    total = MIPC_HDR_LEN + tlv_len
    if total > max_packet_len:
        raise MipcError(f"MIPC packet too long ({total} > {max_packet_len})")
    if len(data) < total:
        raise MipcError(f"truncated MIPC packet: have {len(data)} need {total}")
    if not allow_trailing and len(data) != total:
        raise MipcError(f"trailing bytes after MIPC packet ({len(data) - total})")
    msg = MipcMessage(msg_id=msg_id, sim_ps=sim_ps, txid=txid)
    off = MIPC_HDR_LEN
    end = total
    while off < end:
        if off + 4 > end:
            raise MipcError("truncated MIPC TLV header")
        tag, length = struct.unpack_from("<HH", data, off)
        if length == 0:
            # Array/container header: 16 bytes, type, base_idx, count.
            if off + 16 > end:
                raise MipcError("truncated array TLV header")
            if struct.unpack_from("<II", data, off + 4) != (0, 0):
                raise MipcError("invalid array TLV header")
            base, count = struct.unpack_from("<HH", data, off + 12)
            msg.tlvs.append(Tlv.array(tag, base, count))
            off += 16
            continue
        size = _align8(4 + length)
        if off + size > end:
            raise MipcError("truncated MIPC TLV")
        value = data[off + 4 : off + 4 + length]
        msg.tlvs.append(Tlv(tag, value))
        off += size
    if off != end:
        raise MipcError("MIPC TLV area does not end on packet boundary")
    return msg


class MipcStreamDecoder:
    """Incremental framing for byte streams (misc char device or mock pipe)."""

    def __init__(self, *, max_packet_len: int = MIPC_MAX_PACKET_LEN):
        self._buf = bytearray()
        self.max_packet_len = max_packet_len
        self.dropped_bytes = 0

    @property
    def buffered(self) -> int:
        return len(self._buf)

    def feed(self, data: bytes) -> list[MipcMessage]:
        if data:
            self._buf.extend(data)
        out: list[MipcMessage] = []
        while len(self._buf) >= 4:
            magic = struct.unpack_from("<I", self._buf, 0)[0]
            if magic != MIPC_MAGIC:
                # Resynchronise: keep at most 3 tail bytes that could be a
                # partial magic and drop garbage. Count what was discarded.
                idx = self._buf.find(struct.pack("<I", MIPC_MAGIC), 1)
                if idx < 0:
                    keep = min(3, len(self._buf))
                    self.dropped_bytes += len(self._buf) - keep
                    del self._buf[: len(self._buf) - keep]
                    break
                self.dropped_bytes += idx
                del self._buf[:idx]
                continue
            if len(self._buf) < MIPC_HDR_LEN:
                break
            tlv_len = struct.unpack_from("<H", self._buf, 14)[0]
            total = MIPC_HDR_LEN + tlv_len
            if total > self.max_packet_len:
                raise MipcError(f"MIPC frame too long ({total} > {self.max_packet_len})")
            if len(self._buf) < total:
                break
            frame = bytes(self._buf[:total])
            del self._buf[:total]
            out.append(parse(frame))
        return out

    def reset(self) -> None:
        self._buf.clear()


# ---------------------------------------------------------------------------
# Request builders (wire-verified where noted; unknown schemas flagged)
# ---------------------------------------------------------------------------

def make_open_req(txid: int = 1, path: str = "/dev/ttyCMIPC1") -> MipcMessage:
    """INTERNAL_OPEN_REQ 0x0301 (56-byte message with open TLVs)."""
    msg = MipcMessage(MSG_INTERNAL_OPEN_REQ, sim_ps=SLOT_GLOBAL, txid=txid)
    add_tlv(msg, TAG_PARAM, 2)
    add_tlv(msg, TAG_STRING, path)
    add_tlv(msg, TAG_BYTE, b"\x01")
    return msg


def make_radio_state_req(on: bool, slot_bit: int = SLOT_BITS[0],
                         txid: int = 0) -> MipcMessage:
    """NW_SET_RADIO_STATE_REQ 0x0403, TLV 0x0100 one byte."""
    msg = MipcMessage(MSG_NW_SET_RADIO_STATE_REQ, sim_ps=slot_bit, txid=txid)
    add_tlv(msg, TAG_PARAM, bytes([1 if on else 0]))
    return msg


def make_at_req(command: str, slot_bit: int = SLOT_BITS[0],
                txid: int = 0) -> MipcMessage:
    """SYS_AT_REQ 0x0003, TLV 0x8100 NUL-terminated AT string [V disasm].

    Wire TLV type keeps 0x8100 (the 0x8000 bit is not masked on serialize).
    """
    if "\x00" in command:
        raise MipcError("AT command contains NUL")
    msg = MipcMessage(MSG_SYS_AT_REQ, sim_ps=slot_bit, txid=txid)
    add_tlv(msg, TAG_AT_CMD, command)
    return msg


def make_sim_status_req(slot_bit: int = SLOT_BITS[0], txid: int = 0) -> MipcMessage:
    """SIM_STATUS_REQ 0x050f, no TLVs."""
    return MipcMessage(MSG_SIM_STATUS_REQ, sim_ps=slot_bit, txid=txid)


def make_nw_get_signal_req(slot_bit: int = SLOT_BITS[0], txid: int = 0) -> MipcMessage:
    """NW_GET_SIGNAL_REQ 0x0411, no TLVs."""
    return MipcMessage(MSG_NW_GET_SIGNAL_REQ, sim_ps=slot_bit, txid=txid)


def make_nw_get_plmn_list_req(slot_bit: int = SLOT_BITS[0], txid: int = 0) -> MipcMessage:
    """NW_GET_PLMN_LIST_REQ 0x0409, no TLVs."""
    return MipcMessage(MSG_NW_GET_PLMN_LIST_REQ, sim_ps=slot_bit, txid=txid)


def make_call_approve_rsp(call_id: int, seq: int, approve: bool,
                          slot_bit: int = SLOT_BITS[0], txid: int = 0) -> MipcMessage:
    """CALL_APPROVE_INCOMING_RSP 0x8902 (TLV widths inferred [I]).

    Present for protocol completeness/unit tests only; the bring-up tools
    never answer calls (voice is not implemented, emergency calls never
    claimed).
    """
    msg = MipcMessage(MSG_CALL_APPROVE_INCOMING_RSP, sim_ps=slot_bit, txid=txid)
    add_tlv(msg, TAG_PARAM, 1 if approve else 0)
    add_tlv(msg, 0x0102, call_id)
    add_tlv(msg, 0x0103, seq)
    return msg


# ---------------------------------------------------------------------------
# Optional transport helper (used by oulu-probe / oulu-rild on device or mock)
# ---------------------------------------------------------------------------

class FdMipcTransport:
    """Blocking-with-timeout MIPC exchange over a raw file descriptor."""

    def __init__(self, fd: int, *, timeout: float = 2.0):
        self.fd = fd
        self.timeout = timeout
        self.decoder = MipcStreamDecoder()
        self.pending: list[MipcMessage] = []
        self._next_txid = 1

    def next_txid(self) -> int:
        txid = self._next_txid
        self._next_txid = 1 if txid >= 0xFFFF else txid + 1
        return txid

    def write_all(self, data: bytes, timeout: float | None = None) -> None:
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        view = memoryview(data)
        while view:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("MIPC write timeout")
            p = select.poll()
            p.register(self.fd, select.POLLOUT)
            if not p.poll(max(1, int(remaining * 1000))):
                raise TimeoutError("MIPC write poll timeout")
            try:
                n = os.write(self.fd, view)
            except BlockingIOError:
                continue
            if n <= 0:
                raise OSError("MIPC write returned 0")
            view = view[n:]

    def send(self, msg: MipcMessage) -> None:
        self.write_all(msg.serialize())

    def recv(self, timeout: float | None = None) -> MipcMessage | None:
        if self.pending:
            return self.pending.pop(0)
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        while True:
            if self.pending:
                return self.pending.pop(0)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            p = select.poll()
            p.register(self.fd, select.POLLIN)
            if not p.poll(max(1, int(remaining * 1000))):
                return None
            try:
                chunk = os.read(self.fd, 65536)
            except BlockingIOError:
                continue
            if not chunk:
                return None
            frames = self.decoder.feed(chunk)
            if frames:
                self.pending.extend(frames)
                return self.pending.pop(0)

    def request(self, msg: MipcMessage, timeout: float | None = None,
                expect_id: int | None = None) -> MipcMessage | None:
        if msg.txid == 0:
            msg.txid = self.next_txid()
        self.send(msg)
        deadline = time.monotonic() + (self.timeout if timeout is None else timeout)
        deferred: list[MipcMessage] = []
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.pending = deferred + self.pending
                return None
            got = self.recv(remaining)
            if got is None:
                self.pending = deferred + self.pending
                return None
            if got.txid == msg.txid and (expect_id is None or got.msg_id == expect_id):
                self.pending = deferred + self.pending
                return got
            deferred.append(got)


def load_ids(path: str | None = None) -> dict[int, str]:
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        for cand in (
            os.path.join(here, "..", "specs", "mipc-ids.tsv"),
            os.path.join(here, "..", "..", "..", "specs", "mipc-ids.tsv"),
            "/usr/share/omamobile-modem/mipc-ids.tsv",
        ):
            if os.path.exists(cand):
                path = cand
                break
    if path is None:
        raise FileNotFoundError("mipc-ids.tsv not found")
    ids: dict[int, str] = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            ids[int(parts[0], 16)] = parts[1]
    return ids


def msg_name(msg_id: int, ids: dict[int, str] | None = None) -> str:
    if ids is None:
        try:
            ids = load_ids()
        except Exception:
            ids = {}
    return ids.get(msg_id, f"0x{msg_id:04x}")


def describe(msg: MipcMessage, ids: dict[int, str] | None = None,
             max_value: int = 32) -> str:
    parts = [f"{msg_name(msg.msg_id, ids)}(0x{msg.msg_id:04x})",
             f"slot=0x{msg.sim_ps:02x}", f"txid=0x{msg.txid:04x}"]
    for t in msg.tlvs:
        if t.is_array:
            parts.append(f"tlv[0x{t.type:04x}]=array(base={t.array_base},count={t.array_count})")
            continue
        v = t.value
        shown = v[:max_value].hex()
        if len(v) > max_value:
            shown += f"..({len(v)}B)"
        parts.append(f"tlv[0x{t.type:04x}]=len{len(v)}:{shown}")
    return " ".join(parts)
