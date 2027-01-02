# SPDX-License-Identifier: GPL-2.0-only
"""A pretend FM chip, for tests and for trying the app on a PC."""
import os
import struct
from . import iris

STATIONS = {88500: "CBC 1", 92500: "THE BEAT", 95900: "VIRGIN", 98500: "MONTREAL", 105700: "RYTHME"}


class Channel:
    def __init__(self, stations=None, silent=(), refuse=()):
        self.stations = STATIONS if stations is None else stations
        self.silent, self.refuse = set(silent), set(refuse)
        self.r, self.w = os.pipe()
        self.queue, self.sent = [], []
        self.on, self.freq, self.closed = False, 87500, False

    def fileno(self):
        return self.r

    def push(self, code, body):
        self.queue.append(bytes((code, len(body))) + body)
        os.write(self.w, b"x")

    def complete(self, opcode, status=0, body=b""):
        self.push(iris.EV_COMPLETE, struct.pack("<BHB", 1, opcode, status) + body)

    def info(self):
        real = self.freq in self.stations
        return struct.pack("<BIBbBBBbB", 0, self.freq, real, -62 if real else -103, real, real, 0,
                           25 if real else -5, 0)

    def tuned(self):
        self.push(iris.EV_TUNE, self.info())
        if self.freq in self.stations:
            name = self.stations[self.freq].encode().ljust(8)[:8]
            self.push(iris.EV_PS, bytes(7) + b"\1" + name)
            self.push(iris.EV_TEXT, bytes(5) + b"Now playing: test tone\r".ljust(64, b"\0"))

    def send(self, packet):
        opcode, size = struct.unpack_from("<HB", packet)
        body = packet[3:]
        assert len(body) == size
        self.sent.append((opcode, body))
        if opcode in self.silent:
            return
        if opcode in self.refuse:
            return self.complete(opcode, 0x0C)
        if opcode == iris.ENABLE:
            self.on = True
        elif not self.on:
            return self.complete(opcode, 0x0C)
        if opcode == iris.DISABLE:
            self.on = False
        if opcode == iris.TUNE:
            self.push(iris.EV_STATUS, struct.pack("<BBH", 0, 1, opcode))
            self.freq = struct.unpack("<I", body)[0]
            self.tuned()
        elif opcode == iris.SEARCH:
            self.push(iris.EV_STATUS, struct.pack("<BBH", 0, 1, opcode))
            order = sorted(self.stations, reverse=bool(body[2]))
            ahead = [f for f in order if (f < self.freq if body[2] else f > self.freq)]
            if order:
                self.freq = (ahead or order)[0]
            self.tuned()
            self.push(iris.EV_SEARCH_DONE, b"\0")
        elif opcode == iris.GET_STATION:
            self.push(iris.EV_COMPLETE, struct.pack("<BH", 1, opcode) + self.info())
        else:
            self.complete(opcode)

    def recv(self, wait):
        if not self.queue:
            return b""
        os.read(self.r, 1)
        return self.queue.pop(0)

    def close(self):
        if not self.closed:
            os.close(self.r)
            os.close(self.w)
        self.closed = True
