#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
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
import threading
import time

import oulu_telephony as tel

JSONRPC = "2.0"
MAX_LINE = 65536
MAX_CONN_BYTES = 1 << 20
MAX_CONN_SECONDS = 300.0
MAX_CONNECTIONS = 16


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
    def __init__(self, session: tel.ProbeSession | None):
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
        if m in ("emergencyDial", "emergencyCall"):
            # Hard refusal: never touch modem or claim emergency service.
            return _err(req_id, -32002,
                        "unsupported-no-emergency-call: keep stock Android slot A")
        if m in ("dial", "answerCall", "hangup", "sendSms", "activateData",
                 "deactivateData", "imsRegister", "getImsState"):
            return _err(req_id, -32003, f"not-implemented: {m}")
        if self.session is None:
            return _err(req_id, -32000, "no telephony backend")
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
        self._core_lock = threading.Lock()
        self._conns: set[socket.socket] = set()
        self._conn_lock = threading.Lock()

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

    def _shutdown_connections(self) -> None:
        with self._conn_lock:
            conns = list(self._conns)
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
        self._shutdown_connections()
        try:
            if stat.S_ISSOCK(os.lstat(self.socket_path).st_mode):
                os.unlink(self.socket_path)
        except OSError:
            pass

    @staticmethod
    def _process_line(line: bytes, core: RilCore, lock) -> bytes:
        try:
            req = json.loads(line.decode("utf-8"))
        except Exception:
            resp = _err(None, -32700, "parse error")
        else:
            if lock is None:
                resp = core.handle_request(req)
            else:
                with lock:
                    resp = core.handle_request(req)
        return (json.dumps(resp, sort_keys=True) + "\n").encode("utf-8")

    @staticmethod
    def _error_line(code: int, message: str) -> bytes:
        return (json.dumps(_err(None, code, message), sort_keys=True) + "\n").encode("utf-8")

    @staticmethod
    def _send(conn: socket.socket, payload: bytes) -> bool:
        try:
            conn.sendall(payload)
            return True
        except OSError:
            return False

    def handle_line(self, line: bytes) -> bytes:
        return self._process_line(line, self.core, self._core_lock)

    @classmethod
    def serve_connection(cls, conn: socket.socket, core: RilCore, *, timeout: float = 5.0,
                         max_total_bytes: int | None = MAX_CONN_BYTES,
                         max_seconds: float | None = MAX_CONN_SECONDS,
                         lock=None) -> None:
        buf = bytearray()
        conn.settimeout(timeout)
        deadline = None if max_seconds is None else time.monotonic() + max_seconds
        received = 0
        while True:
            now = time.monotonic()
            if deadline is not None and now >= deadline:
                cls._send(conn, cls._error_line(-32600, "connection lifetime exceeded"))
                return
            idx = buf.find(b"\n")
            if idx >= 0:
                if idx > MAX_LINE:
                    cls._send(conn, cls._error_line(-32600, "line too long"))
                    return
                line = bytes(buf[:idx])
                del buf[:idx + 1]
                if not line.strip():
                    continue
                resp = cls._process_line(line, core, lock)
                if not cls._send(conn, resp):
                    return
                continue
            if len(buf) > MAX_LINE:
                cls._send(conn, cls._error_line(-32600, "line too long"))
                return
            if max_total_bytes is not None and received >= max_total_bytes:
                cls._send(conn, cls._error_line(-32600, "connection too large"))
                return
            wait = timeout
            if deadline is not None:
                remain = deadline - time.monotonic()
                if remain <= 0:
                    cls._send(conn, cls._error_line(-32600, "connection lifetime exceeded"))
                    return
                if wait is None or remain < wait:
                    wait = remain
            if wait is not None:
                conn.settimeout(max(0.001, wait))
            recv_size = 4096
            if max_total_bytes is not None:
                recv_size = min(recv_size, max_total_bytes - received)
                if recv_size <= 0:
                    cls._send(conn, cls._error_line(-32600, "connection too large"))
                    return
            try:
                chunk = conn.recv(recv_size)
            except (socket.timeout, OSError):
                return
            if not chunk:
                return
            received += len(chunk)
            buf.extend(chunk)

    def _serve_client(self, conn: socket.socket) -> None:
        try:
            self.serve_connection(conn, self.core, lock=self._core_lock)
        except Exception as e:
            self.log(f"rild: connection error: {type(e).__name__}")
        finally:
            with self._conn_lock:
                self._conns.discard(conn)
            try:
                conn.close()
            except OSError:
                pass

    def serve_forever(self) -> None:
        if self._sock is None:
            self.bind()
        assert self._sock is not None
        try:
            while not self._stop:
                r, _, _ = select.select([self._sock], [], [], 0.5)
                if not r:
                    continue
                try:
                    conn, _ = self._sock.accept()
                except OSError:
                    continue
                with self._conn_lock:
                    if len(self._conns) >= MAX_CONNECTIONS:
                        too_many = True
                    else:
                        self._conns.add(conn)
                        too_many = False
                if too_many:
                    self._send(conn, self._error_line(-32600, "too many connections"))
                    try:
                        conn.close()
                    except OSError:
                        pass
                    continue
                threading.Thread(
                    target=self._serve_client, args=(conn,),
                    name="oulu-rild-conn", daemon=True).start()
        finally:
            self._shutdown_connections()

    def stop(self) -> None:
        self._stop = True
