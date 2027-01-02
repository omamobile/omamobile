# SPDX-License-Identifier: GPL-2.0-only
"""Qualcomm WCNSS ("iris") FM receiver protocol.

HCI-style packets, one per message on the APPS_FM channel:
  command: opcode (le16, ogf << 10 | ocf), length, parameters
  event:   event code, length, parameters
Layouts follow the GPL-2.0 radio-iris driver in Qualcomm's Android kernels.
"""
import struct
import time
from collections import deque

RECV, COMMON = 0x13, 0x15


def op(ogf, ocf):
    return ogf << 10 | ocf


ENABLE, DISABLE, GET_CONF, SET_CONF = (op(RECV, n) for n in (1, 2, 3, 4))
SET_MUTE, SET_STEREO = op(RECV, 5), op(RECV, 6)
GET_STATION, SEARCH, CANCEL_SEARCH = op(RECV, 0x0A), op(RECV, 0x0E), op(RECV, 0x11)
RDS_PROCESS, EVENT_MASK = op(RECV, 0x13), op(RECV, 0x16)
TUNE = op(COMMON, 1)

EV_TUNE, EV_RDS_LOCK, EV_STEREO, EV_SERVICE = 1, 2, 3, 4
EV_PS, EV_TEXT, EV_COMPLETE, EV_STATUS = 0x09, 0x0A, 0x0F, 0x10
EV_SEARCH_DONE = 0x12

# low kHz, high kHz, step kHz, emphasis (0 = 75 us), spacing code, RDS standard (0 = RBDS)
REGIONS = {
    "us": (87500, 108000, 200, 0, 0, 0),
    "eu": (87500, 108000, 100, 1, 1, 1),
    "japan": (76000, 95000, 100, 1, 1, 1),
}


class TunerError(Exception):
    pass


def text(raw):
    """RDS text: printable ASCII, the rest dropped. Radio data is untrusted."""
    raw = raw.split(b"\r")[0].split(b"\0")[0]
    return " ".join("".join(chr(c) if 32 <= c < 127 else " " for c in raw).split())


class Tuner:
    """Blocking commands; events change the state and call `changed`."""

    def __init__(self, transport, region="us", changed=lambda: None, timeout=3.0):
        self.io = transport
        self.low, self.high, self.step, self.emphasis, self.spacing, self.rds = REGIONS[region]
        self.changed = changed
        self.timeout = timeout
        self.replies = deque()
        self.on = False
        self.searching = False
        self.search_done = False
        self.mono = False
        self.clear_station()
        self.freq = 0

    def clear_station(self):
        self.name = self.radiotext = ""
        self.rssi = self.sinr = None
        self.stereo = self.valid = self.rds_sync = False

    # -- packets
    def feed(self, packet):
        while len(packet) >= 2:
            code, size = packet[0], packet[1]
            body, packet = packet[2:2 + size], packet[2 + size:]
            if len(body) == size:
                self.event(code, body)

    def event(self, code, body):
        if code == EV_COMPLETE and len(body) >= 4:
            self.replies.append((struct.unpack_from("<H", body, 1)[0], body[3], body[3:]))
            return
        if code == EV_STATUS and len(body) >= 4:
            self.replies.append((struct.unpack_from("<H", body, 2)[0], body[0], body[:1]))
            return
        if code == EV_TUNE and len(body) >= 11:
            self.station(body)
        elif code == EV_RDS_LOCK and body:
            self.rds_sync = bool(body[0])
        elif code == EV_STEREO and body:
            self.stereo = bool(body[0])
        elif code == EV_SERVICE and body:
            self.valid = bool(body[0])
        elif code == EV_PS and len(body) >= 16:
            count = body[7]
            parts = [text(body[8 + 8 * i:16 + 8 * i]) for i in range(count)]
            self.name = " ".join(p for p in parts if p)[:64]
        elif code == EV_TEXT and len(body) >= 5:
            self.radiotext = text(body[5:69])
        elif code == EV_SEARCH_DONE:
            self.searching = False
            self.search_done = True
        else:
            return
        self.changed()

    def station(self, body):
        _, freq, valid, rssi, stereo, rds, _mute, sinr = struct.unpack_from("<BIBbBBBb", body)
        if freq != self.freq:
            self.clear_station()
        self.freq, self.valid, self.rssi = freq, bool(valid), rssi
        self.stereo, self.rds_sync, self.sinr = bool(stereo), bool(rds), sinr

    def pump(self, wait=0.0):
        packet = self.io.recv(wait)
        if packet:
            self.feed(packet)
        return bool(packet)

    def command(self, opcode, params=b""):
        self.replies.clear()
        self.io.send(struct.pack("<HB", opcode, len(params)) + params)
        end = time.monotonic() + self.timeout
        while True:
            while self.replies:
                got, status, body = self.replies.popleft()
                if got == opcode:
                    if status:
                        raise TunerError(f"command {opcode:#06x} refused (status {status:#x})")
                    return body
            left = end - time.monotonic()
            if left <= 0:
                raise TunerError(f"no answer to command {opcode:#06x}")
            self.pump(left)

    # -- operations
    def power_on(self):
        if self.on:
            return
        self.command(ENABLE)
        self.on = True
        try:
            self.command(SET_MUTE, bytes((0, 1)))
            self.set_mono(self.mono)
            self.command(EVENT_MASK, bytes((7,)))
            self.command(SET_CONF, struct.pack("<BBBBII", self.emphasis, self.spacing,
                                               self.rds, 0, self.low, self.high))
            self.command(RDS_PROCESS, struct.pack("<I", 7))
        except Exception:
            self.power_off()
            raise

    def power_off(self):
        if not self.on:
            return
        self.on = self.searching = False
        self.clear_station()
        self.command(DISABLE)

    def tune(self, khz):
        khz = min(max(int(khz), self.low), self.high)
        self.stop_search()
        # Before the command: the chip may report the station before it answers.
        self.clear_station()
        self.freq = khz
        self.command(TUNE, struct.pack("<I", khz))
        if self.freq != khz:  # a late report about the station before
            self.clear_station()
            self.freq = khz

    def seek(self, up=True):
        self.stop_search()
        self.search_done = False
        self.command(SEARCH, bytes((0, 1, 0 if up else 1)))
        self.searching = not self.search_done

    def stop_search(self):
        if self.searching:
            self.command(CANCEL_SEARCH)
            self.searching = False

    def set_mono(self, mono):
        self.mono = bool(mono)
        if self.on:
            self.command(SET_STEREO, bytes((int(self.mono), 1, 1, 1)))

    def refresh(self):
        body = self.command(GET_STATION)
        if len(body) >= 11:
            self.station(body)
