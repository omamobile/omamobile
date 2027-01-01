#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Telephony probe/session backend for oulu (offline mock + guarded device).

Used by `oulu-probe` and `oulu-rild`. Read-only by default:
  * AT commands are restricted to an explicit read-only allowlist;
  * identifiers (ICCID/IMSI/IMEI) are redacted in output by default;
  * radio-state changes require an explicit gate (`enable_radio_write`);
  * emergency calls are never implemented or claimed;
  * device mode requires the oulu device-tree identity and refuses
    block-device node paths.
"""
from __future__ import annotations

import os
import re
import select
import stat
import time

import oulu_mipc as mipc

IDENTITY_COMPAT_PATHS = (
    "/proc/device-tree/compatible",
    "/sys/firmware/devicetree/base/compatible",
)
IDENTITY_MODEL_PATHS = (
    "/proc/device-tree/model",
    "/sys/firmware/devicetree/base/model",
)

READ_ONLY_AT_ALLOWLIST = {
    "AT",
    "ATI",
    "AT+CFUN?",
    "AT+CPIN?",
    "AT+CCID",
    "AT+ICCID",
    "AT+CIMI",
    "AT+CREG?",
    "AT+CEREG?",
    "AT+CGATT?",
    "AT+CSQ",
    "AT+COPS?",
    "AT+CGSN",
    "AT+CGMM",
    "AT+CGMR",
}

IDENTIFIER_AT = {"AT+CCID", "AT+ICCID", "AT+CIMI", "AT+CGSN"}
ENABLE_MARKER = "/etc/omamobile/oulu-modem-enable"
EMERGENCY_REFUSAL = (
    "emergency calls are not supported by this userspace; keep stock Android slot A"
)


def modem_enabled(marker: str | None = None) -> bool:
    """Human-gated enable marker shared by all device-mode tools."""
    return os.path.exists(marker or ENABLE_MARKER)


class TelephonyError(RuntimeError):
    pass


class IdentityError(TelephonyError):
    pass


class GateRefused(TelephonyError):
    pass


class EmergencyCallUnsupported(TelephonyError):
    pass


def check_oulu_identity(paths: tuple[str, ...] | None = None) -> dict:
    """Verify this Linux instance is the XT2519V (oulu) via DT compatible."""
    compat = None
    for p in (paths or IDENTITY_COMPAT_PATHS):
        try:
            with open(p, "rb") as f:
                compat = f.read()
            if compat:
                break
        except OSError:
            continue
    if not compat:
        raise IdentityError("device-tree compatible not readable; refusing device access")
    text = compat.replace(b"\x00", b" ").decode("utf-8", "replace").lower()
    if "oulu" not in text or "mt6878" not in text:
        raise IdentityError(f"identity gate: not oulu/mt6878 ({text[:120]})")
    model = ""
    for p in IDENTITY_MODEL_PATHS:
        try:
            with open(p, "rb") as f:
                model = f.read().replace(b"\x00", b" ").decode("utf-8", "replace").strip()
            if model:
                break
        except OSError:
            continue
    return {"compatible": text.strip(), "model": model}


def mask_token(tok: str) -> str:
    if len(tok) <= 4:
        return tok
    keep = 2 if len(tok) <= 8 else 2
    return tok[:keep] + "*" * (len(tok) - keep - 2) + tok[-2:]


_SENSITIVE_RE = re.compile(r"(?<![A-Za-z0-9])([0-9A-Fa-f]{6,})(?![A-Za-z0-9])")


def redact_output(text: str) -> str:
    """Mask digit/hex strings >=6 chars (ICCID, IMSI, IMEI, MSISDN)."""
    def repl(m: re.Match) -> str:
        tok = m.group(1)
        if tok.isdigit() or (any(c.isdigit() for c in tok) and len(tok) >= 12):
            return mask_token(tok)
        return tok
    return _SENSITIVE_RE.sub(repl, text)


def normalize_at(cmd: str) -> str:
    cmd = cmd.strip().rstrip("\r\n")
    if not cmd:
        raise TelephonyError("empty AT command")
    up = cmd.upper()
    if up not in READ_ONLY_AT_ALLOWLIST:
        raise GateRefused(f"AT command not in read-only allowlist: {cmd.split()[0][:32]}")
    return cmd


class ATChannel:
    """Line-oriented AT exchange on a raw fd (e.g. /dev/ccci_at)."""

    def __init__(self, fd: int, timeout: float = 2.0):
        self.fd = fd
        self.timeout = timeout

    def _write(self, data: bytes) -> None:
        deadline = time.monotonic() + self.timeout
        view = memoryview(data)
        while view:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise TimeoutError("AT write timeout")
            p = select.poll()
            p.register(self.fd, select.POLLOUT)
            if not p.poll(max(1, int(remain * 1000))):
                raise TimeoutError("AT write poll timeout")
            try:
                n = os.write(self.fd, view)
            except BlockingIOError:
                continue
            if n <= 0:
                raise OSError("AT write returned 0")
            view = view[n:]

    def command(self, cmd: str) -> str:
        cmd = normalize_at(cmd)
        self._write(cmd.encode("ascii") + b"\r")
        deadline = time.monotonic() + self.timeout
        buf = bytearray()
        while time.monotonic() < deadline:
            p = select.poll()
            p.register(self.fd, select.POLLIN)
            if not p.poll(max(1, int((deadline - time.monotonic()) * 1000))):
                break
            try:
                chunk = os.read(self.fd, 4096)
            except BlockingIOError:
                continue
            if not chunk:
                break
            buf.extend(chunk)
            text = buf.decode("utf-8", "replace")
            if "OK" in text or "ERROR" in text or "NO CARRIER" in text:
                if text.rstrip().endswith(("OK", "ERROR", "NO CARRIER")):
                    return text
        if not buf:
            raise TimeoutError(f"AT timeout for {cmd}")
        return buf.decode("utf-8", "replace")


class MockModem:
    """Deterministic in-memory modem for offline tests/demos (no device)."""

    def __init__(self):
        self.radio_on = True
        self.pin_ready = True
        self.sim_present = True
        self.received_mipc: list[mipc.MipcMessage] = []
        self.received_at: list[str] = []

    # --- AT -----------------------------------------------------------------
    def handle_at(self, cmd: str) -> str:
        cmd = normalize_at(cmd)
        self.received_at.append(cmd)
        up = cmd.upper()
        if up == "AT":
            return "\r\nOK\r\n"
        if up == "ATI":
            return "\r\nManufacturer: Motorola (mock)\r\nModel: oulu XT2519V mock\r\nOK\r\n"
        if up == "AT+CFUN?":
            return f"\r\n+CFUN: {1 if self.radio_on else 4}\r\nOK\r\n"
        if up == "AT+CPIN?":
            if not self.sim_present:
                return "\r\n+CME ERROR: 10\r\n"
            return "\r\n+CPIN: READY\r\nOK\r\n"
        if up in ("AT+CCID", "AT+ICCID"):
            if not self.sim_present:
                return "\r\nERROR\r\n"
            return "\r\n+CCID: 8900000000000000001F\r\nOK\r\n"
        if up == "AT+CIMI":
            if not self.sim_present:
                return "\r\nERROR\r\n"
            return "\r\n000000000000000\r\nOK\r\n"
        if up == "AT+CREG?":
            return "\r\n+CREG: 0,1\r\nOK\r\n"
        if up == "AT+CEREG?":
            return "\r\n+CEREG: 0,1\r\nOK\r\n"
        if up == "AT+CGATT?":
            return "\r\n+CGATT: 1\r\nOK\r\n"
        if up == "AT+CSQ":
            return "\r\n+CSQ: 20,99\r\nOK\r\n"
        if up == "AT+COPS?":
            return '\r\n+COPS: 0,0,"Test Net",7\r\nOK\r\n'
        if up == "AT+CGSN":
            return "\r\n000000000000001\r\nOK\r\n"
        if up == "AT+CGMM":
            return "\r\nXT2519V-mock\r\nOK\r\n"
        if up == "AT+CGMR":
            return "\r\nNR17.RC.MP.V18.6.6.P165.02.360R-mock\r\nOK\r\n"
        return "\r\nERROR\r\n"

    # --- MIPC ---------------------------------------------------------------
    def mipc_exchange(self, msg: mipc.MipcMessage) -> mipc.MipcMessage:
        self.received_mipc.append(msg)
        txid = msg.txid
        mid = msg.msg_id
        if mid == mipc.MSG_INTERNAL_OPEN_REQ:
            rsp = mipc.MipcMessage(mipc.MSG_INTERNAL_OPEN_CNF, msg.sim_ps, txid)
            mipc.add_tlv(rsp, mipc.TAG_RESULT, 0)
            return rsp
        if mid == mipc.MSG_NW_SET_RADIO_STATE_REQ:
            v = msg.get(mipc.TAG_PARAM)
            if v and len(v) >= 1:
                self.radio_on = bool(v[0])
            rsp = mipc.MipcMessage(mipc.MSG_NW_SET_RADIO_STATE_CNF, msg.sim_ps, txid)
            mipc.add_tlv(rsp, mipc.TAG_RESULT, 0)
            return rsp
        if mid == mipc.MSG_SIM_STATUS_REQ:
            rsp = mipc.MipcMessage(mipc.MSG_SIM_STATUS_CNF, msg.sim_ps, txid)
            mipc.add_tlv(rsp, mipc.TAG_RESULT, 0)
            # Synthetic status TLV (schema not RE'd; tests only digest it).
            mipc.add_tlv(rsp, mipc.TAG_PARAM, bytes([1 if self.sim_present else 0]))
            return rsp
        if mid == mipc.MSG_NW_GET_SIGNAL_REQ:
            rsp = mipc.MipcMessage(mipc.MSG_NW_GET_SIGNAL_CNF, msg.sim_ps, txid)
            mipc.add_tlv(rsp, mipc.TAG_RESULT, 0)
            return rsp
        if mid == mipc.MSG_NW_GET_PLMN_LIST_REQ:
            rsp = mipc.MipcMessage(mipc.MSG_NW_GET_PLMN_LIST_CNF, msg.sim_ps, txid)
            mipc.add_tlv(rsp, mipc.TAG_RESULT, 0)
            return rsp
        if mid == mipc.MSG_SYS_AT_REQ:
            at_cmd = msg.get(mipc.TAG_AT_CMD)
            text = at_cmd.rstrip(b"\x00").decode("ascii", "replace") if at_cmd else ""
            try:
                reply = self.handle_at(text)
            except TelephonyError as e:
                reply = f"\r\nERROR ({e})\r\n"
            rsp = mipc.MipcMessage(mipc.MSG_SYS_AT_CNF, msg.sim_ps, txid)
            mipc.add_tlv(rsp, mipc.TAG_RESULT, 0)
            mipc.add_tlv(rsp, mipc.TAG_AT_CMD, reply)
            return rsp
        rsp = mipc.MipcMessage((mid + 1) & 0xFFFF, msg.sim_ps, txid)
        mipc.add_tlv(rsp, mipc.TAG_RESULT, 0xFFFFFFFF)
        return rsp


class MockBackend:
    name = "mock"

    def __init__(self):
        self.modem = MockModem()
        self._txid = 0

    def next_txid(self) -> int:
        self._txid = 1 if self._txid >= 0xFFFF else self._txid + 1
        return self._txid

    def at(self, cmd: str) -> str:
        return self.modem.handle_at(cmd)

    def mipc_request(self, msg: mipc.MipcMessage, timeout: float = 2.0,
                     expect_id: int | None = None) -> mipc.MipcMessage | None:
        if msg.txid == 0:
            msg.txid = 1
        rsp = self.modem.mipc_exchange(msg)
        if expect_id is not None and rsp.msg_id != expect_id:
            return None
        return rsp

    def close(self) -> None:
        pass


class DeviceBackend:
    """Real device backend; MUST only be used after identity gate passes."""

    name = "device"

    def __init__(self, at_path: str = "/dev/ccci_at",
                 mipc_path: str = "/dev/ccci_mipc1", *, timeout: float = 2.0,
                 skip_identity_check: bool = False,
                 enable_marker: str | None = None):
        # Human enable marker comes before identity checks and any device open.
        if not modem_enabled(enable_marker):
            raise GateRefused(
                f"modem not enabled: missing enable marker {enable_marker or ENABLE_MARKER}")
        if not skip_identity_check:
            self.identity = check_oulu_identity()
        else:
            self.identity = {"compatible": "skipped", "model": ""}
        self._fds: list[int] = []
        self.at_path = at_path
        self.mipc_path = mipc_path
        self._at_fd = self._open_char(at_path)
        try:
            self._mipc_fd = self._open_char(mipc_path)
        except Exception:
            os.close(self._at_fd)
            raise
        self.at_ch = ATChannel(self._at_fd, timeout=timeout)
        self.mipc = mipc.FdMipcTransport(self._mipc_fd, timeout=timeout)

    @staticmethod
    def _open_char(path: str) -> int:
        st = os.stat(path)
        if stat.S_ISBLK(st.st_mode):
            raise TelephonyError(f"refusing block device: {path}")
        if not stat.S_ISCHR(st.st_mode):
            raise TelephonyError(f"not a char device: {path}")
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        return fd

    def next_txid(self) -> int:
        return self.mipc.next_txid()

    def at(self, cmd: str) -> str:
        return self.at_ch.command(cmd)

    def mipc_request(self, msg: mipc.MipcMessage, timeout: float = 2.0,
                     expect_id: int | None = None) -> mipc.MipcMessage | None:
        return self.mipc.request(msg, timeout=timeout, expect_id=expect_id)

    def close(self) -> None:
        for fd in (self._at_fd, self._mipc_fd):
            try:
                os.close(fd)
            except OSError:
                pass


class ProbeSession:
    """Read-only telephony probes plus explicitly gated radio state."""

    def __init__(self, backend, *, enable_radio_write: bool = False,
                 redact: bool = True):
        self.backend = backend
        self.enable_radio_write = enable_radio_write
        self.redact = redact

    def capabilities(self) -> dict:
        return {
            "device": "Motorola Edge 2025 XT2519V (oulu, MT6878)",
            "backend": self.backend.name,
            "at_readonly": True,
            "mipc": True,
            "sim_status": True,
            "network_status": True,
            "radio_state_read": True,
            "radio_state_write_enabled": self.enable_radio_write,
            "radio_state_write_gate": "--enable-radio-write",
            "sms": False,
            "data_bearer": False,
            "voice": False,
            "volte": False,
            "voWiFi": False,
            "ims": False,
            "emergency_call": False,
            "emergency_policy": "never-claim; keep stock slot A for calls/emergency",
        }

    def at_readonly(self, cmd: str) -> str:
        cmd = normalize_at(cmd)
        out = self.backend.at(cmd)
        if self.redact:
            out = redact_output(out)
        return out

    def _fmt_at(self, cmd: str) -> str:
        try:
            out = self.at_readonly(cmd).strip()
            return out
        except Exception as e:
            return f"error: {type(e).__name__}: {e}"

    def sim_status(self, slot_bit: int = mipc.SLOT_BITS[0]) -> dict:
        req = mipc.make_sim_status_req(slot_bit=slot_bit)
        if hasattr(self.backend, "next_txid"):
            req.txid = self.backend.next_txid()
        else:
            req.txid = 1
        rsp = self.backend.mipc_request(req, timeout=2.0,
                                        expect_id=mipc.MSG_SIM_STATUS_CNF)
        result = {
            "mipc_sim_status": {
                "request": mipc.msg_name(req.msg_id),
                "reply": None if rsp is None else mipc.msg_name(rsp.msg_id),
                "result": None if rsp is None else rsp.result_code(),
                "ok": bool(rsp and rsp.result_ok()),
                "tlv_digest": [] if rsp is None else [
                    {"type": f"0x{t.type:04x}", "len": len(t.value),
                     "array": (t.array_base, t.array_count) if t.is_array else None}
                    for t in rsp.tlvs
                ],
            },
            "at_cpin": self._fmt_at("AT+CPIN?"),
            "at_ccid": self._fmt_at("AT+CCID"),
        }
        return result

    def network_status(self, *, include_mipc: bool = False,
                       slot_bit: int = mipc.SLOT_BITS[0]) -> dict:
        out = {
            "at_creg": self._fmt_at("AT+CREG?"),
            "at_cereg": self._fmt_at("AT+CEREG?"),
            "at_cgatt": self._fmt_at("AT+CGATT?"),
            "at_csq": self._fmt_at("AT+CSQ"),
            "at_cops": self._fmt_at("AT+COPS?"),
        }
        if include_mipc:
            q = mipc.make_nw_get_signal_req(slot_bit=slot_bit)
            q.txid = self.backend.next_txid() if hasattr(self.backend, "next_txid") else 2
            r = self.backend.mipc_request(q, timeout=2.0,
                                          expect_id=mipc.MSG_NW_GET_SIGNAL_CNF)
            out["mipc_nw_get_signal"] = {
                "ok": bool(r and r.result_ok()),
                "result": None if r is None else r.result_code(),
                "reply": None if r is None else mipc.msg_name(r.msg_id),
            }
        return out

    def radio_state(self) -> dict:
        return {"at_cfun": self._fmt_at("AT+CFUN?")}

    def set_radio(self, on: bool, slot_bit: int = mipc.SLOT_BITS[0]) -> dict:
        if not self.enable_radio_write:
            raise GateRefused(
                "radio state write refused: pass --enable-radio-write "
                "(and perform the on-device gate) to allow NW_SET_RADIO_STATE")
        open_req = mipc.make_open_req(txid=1)
        self.backend.mipc_request(open_req, timeout=1.0,
                                  expect_id=mipc.MSG_INTERNAL_OPEN_CNF)
        req = mipc.make_radio_state_req(bool(on), slot_bit=slot_bit, txid=2)
        if hasattr(self.backend, "next_txid"):
            req.txid = self.backend.next_txid()
        rsp = self.backend.mipc_request(
            req, timeout=2.0, expect_id=mipc.MSG_NW_SET_RADIO_STATE_CNF)
        if rsp is None:
            raise TelephonyError("no NW_SET_RADIO_STATE_CNF reply")
        return {
            "msg": mipc.msg_name(rsp.msg_id),
            "result": rsp.result_code(),
            "ok": rsp.result_ok(),
        }

    def emergency_call(self) -> None:
        raise EmergencyCallUnsupported(EMERGENCY_REFUSAL)
