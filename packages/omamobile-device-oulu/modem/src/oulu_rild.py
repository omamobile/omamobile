#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Minimal native RIL bring-up core for oulu (not Android binder RIL).

The stock RIL (`mtkfusionrild` -> `librilfusion.so` -> `libmtkmipc-ril.so`)
is Bionic/AIDL-binder coupled and cannot run on Omarchy; see
../specs/ril-ims-emergency.md. This module exposes a small JSON-line Unix
socket contract with the safe bring-up subset only:
  * capabilities / SIM status / network status / signal / radio state read;
  * radio state write only when explicitly gated;
  * emergency dial, voice calls, SMS, data, IMS are hard-refused until
    separately implemented and gated.
"""
from __future__ import annotations

import json
import os
import re
import select
import socket
import stat

import oulu_telephony as tel

JSONRPC = "2.0"
MAX_LINE = 65536


def _ok(req_id, result):
    return {"jsonrpc": JSONRPC, "id": req_id, "result": result}


def _err(req_id, code, message):
    return {"jsonrpc": JSONRPC, "id": req_id, "error": {"code": code, "message": message}}


def _slot_bit(params: dict) -> int:
    slot = int(params.get("slot", 0))
    if slot < 0 or slot > 3:
        raise ValueError("slot must be 0..3")
    return (1, 2, 4, 8)[slot]


def _parse_csq(text: str):
    m = re.search(r"\+CSQ:\s*(\d+)\s*,\s*(\d+)", text)
    if not m:
        return None
    rssi, ber = int(m.group(1)), int(m.group(2))
    dbm = None if rssi == 99 else -113 + 2 * rssi
    return {"rssi": rssi, "ber": ber, "dbm": dbm}


def _parse_cereg(text: str):
    m = re.search(r"\+(?:C5GREG|CEREG|CGREG|CREG):\s*(?:(\d+)\s*,\s*)?(\d+)", text)
    if not m:
        return None
    stat = int(m.group(2))
    names = {
        0: "not-registered-not-searching",
        1: "registered-home",
        2: "not-registered-searching",
        3: "registration-denied",
        4: "unknown",
        5: "registered-roaming",
    }
    return {"stat": stat, "name": names.get(stat, "unknown")}


def _parse_cfun(text: str):
    m = re.search(r"\+CFUN:\s*(\d+)", text)
    return int(m.group(1)) if m else None


class RilCore:
    def __init__(self, session: tel.ProbeSession):
        self.session = session

    def handle_request(self, req: dict) -> dict:
        req_id = req.get("id") if isinstance(req, dict) else None
        if not isinstance(req, dict):
            return _err(req_id, -32600, "invalid request")
        method = req.get("method")
        params = req.get("params") or {}
        if not isinstance(params, dict):
            return _err(req_id, -32600, "params must be an object")
        if not isinstance(method, str):
            return _err(req_id, -32600, "method required")
        m = method[4:] if method.startswith("ril.") else method
        try:
            if m == "getCapabilities":
                return _ok(req_id, self.session.capabilities())
            if m == "getSimStatus":
                return _ok(req_id, self.session.sim_status(_slot_bit(params)))
            if m == "getNetworkStatus":
                return _ok(req_id, self.session.network_status(
                    include_mipc=bool(params.get("include_mipc", False)),
                    slot_bit=_slot_bit(params)))
            if m == "getRegistrationState":
                creg = self.session.at_readonly("AT+CREG?")
                cereg = self.session.at_readonly("AT+CEREG?")
                return _ok(req_id, {
                    "creg": _parse_cereg(creg),
                    "cereg": _parse_cereg(cereg),
                    "raw_creg": creg,
                    "raw_cereg": cereg,
                })
            if m == "getSignalStrength":
                raw = self.session.at_readonly("AT+CSQ")
                return _ok(req_id, {"csq": _parse_csq(raw), "raw": raw})
            if m == "getRadioState":
                raw = self.session.at_readonly("AT+CFUN?")
                cfun = _parse_cfun(raw)
                return _ok(req_id, {
                    "cfun": cfun,
                    "on": (cfun == 1) if cfun is not None else None,
                    "raw": raw,
                })
            if m == "setRadioState":
                if "on" not in params or not isinstance(params["on"], bool):
                    return _err(req_id, -32602, "on boolean required")
                if not self.session.enable_radio_write:
                    return _err(req_id, -32001,
                                "radio write gate closed (--enable-radio-write)")
                res = self.session.set_radio(bool(params["on"]), _slot_bit(params))
                return _ok(req_id, res)
            if m in ("emergencyDial", "emergencyCall"):
                # Hard refusal: never touch modem or claim emergency service.
                return _err(req_id, -32002,
                            "unsupported-no-emergency-call: keep stock Android slot A")
            if m in ("dial", "answerCall", "hangup", "sendSms", "activateData",
                     "deactivateData", "imsRegister", "getImsState"):
                return _err(req_id, -32003, f"not-implemented: {m}")
            return _err(req_id, -32601, f"method not found: {method}")
        except tel.GateRefused as e:
            return _err(req_id, -32001, str(e))
        except tel.IdentityError as e:
            return _err(req_id, -32004, str(e))
        except tel.EmergencyCallUnsupported as e:
            return _err(req_id, -32002, str(e))
        except Exception as e:
            return _err(req_id, -32000, f"{type(e).__name__}: {e}")


class RildServer:
    """Owner-only AF_UNIX stream server speaking one JSON request per line."""

    def __init__(self, socket_path: str, core: RilCore, *, log=None):
        self.socket_path = socket_path
        self.core = core
        self.log = log or (lambda msg: None)
        self._sock: socket.socket | None = None
        self._stop = False

    def bind(self) -> None:
        parent = os.path.dirname(self.socket_path) or "."
        os.makedirs(parent, mode=0o700, exist_ok=True)
        if os.path.lexists(self.socket_path):
            st = os.lstat(self.socket_path)
            if not stat.S_ISSOCK(st.st_mode):
                raise RuntimeError(f"refusing to replace non-socket {self.socket_path}")
            os.unlink(self.socket_path)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.bind(self.socket_path)
        os.chmod(self.socket_path, 0o600)
        s.listen(8)
        s.setblocking(False)
        self._sock = s

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
        try:
            if stat.S_ISSOCK(os.lstat(self.socket_path).st_mode):
                os.unlink(self.socket_path)
        except OSError:
            pass

    def handle_line(self, line: bytes) -> bytes:
        try:
            req = json.loads(line.decode("utf-8"))
        except Exception:
            resp = _err(None, -32700, "parse error")
        else:
            resp = self.core.handle_request(req)
        return (json.dumps(resp, sort_keys=True) + "\n").encode("utf-8")

    @staticmethod
    def serve_connection(conn: socket.socket, core: RilCore, *, timeout: float = 5.0) -> None:
        buf = bytearray()
        conn.settimeout(timeout)
        while True:
            idx = buf.find(b"\n")
            if idx < 0:
                if len(buf) > MAX_LINE:
                    conn.sendall((json.dumps(_err(None, -32600, "line too long")) + "\n").encode())
                    return
                try:
                    chunk = conn.recv(4096)
                except (socket.timeout, OSError):
                    return
                if not chunk:
                    return
                buf.extend(chunk)
                continue
            line = bytes(buf[:idx])
            del buf[:idx + 1]
            if not line.strip():
                continue
            try:
                req = json.loads(line.decode("utf-8"))
            except Exception:
                resp = _err(None, -32700, "parse error")
            else:
                resp = core.handle_request(req)
            try:
                conn.sendall((json.dumps(resp, sort_keys=True) + "\n").encode("utf-8"))
            except OSError:
                return

    def serve_forever(self) -> None:
        if self._sock is None:
            self.bind()
        assert self._sock is not None
        while not self._stop:
            r, _, _ = select.select([self._sock], [], [], 0.5)
            if not r:
                continue
            try:
                conn, _ = self._sock.accept()
            except OSError:
                continue
            with conn:
                try:
                    self.serve_connection(conn, self.core)
                except Exception as e:
                    self.log(f"rild: connection error: {type(e).__name__}")

    def stop(self) -> None:
        self._stop = True
