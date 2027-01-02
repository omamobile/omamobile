# SPDX-License-Identifier: GPL-2.0-only
"""omafmd: owns the FM chip. One JSON object per line on a unix socket.

Requests: {"cmd": "on" | "off" | "status" | "stop"}, {"cmd": "tune", "khz": N},
{"cmd": "seek", "up": bool}, {"cmd": "scan"}, {"cmd": "mono", "mono": bool}.
Every change sends the full state to every client. The radio turns off when the
last client leaves.
"""
import argparse
import fcntl
import json
import os
import selectors
import signal
import socket
import time
from pathlib import Path

from . import iris

MAX_LINE = 1024
MAX_SCAN = 80


def headphones():
    """True/False from the jack switch, None when the phone reports no jack."""
    for caps in Path("/sys/class/input").glob("event*/device/capabilities/sw"):
        try:
            if not int(caps.read_text().split()[-1], 16) & 1 << 2:  # SW_HEADPHONE_INSERT
                continue
            fd = os.open(f"/dev/input/{caps.parts[-4]}", os.O_RDONLY | os.O_CLOEXEC)
        except (OSError, ValueError):
            continue
        try:
            bits = bytearray(8)
            fcntl.ioctl(fd, 0x8008451B, bits)  # EVIOCGSW(8)
            return bool(bits[0] & 1 << 2)
        except OSError:
            continue
        finally:
            os.close(fd)
    return None


class Daemon:
    def __init__(self, listener, make_channel, region="us", jack=headphones,
                 leave=False):
        self.listener, self.make_channel, self.region, self.jack = listener, make_channel, region, jack
        self.sel = selectors.DefaultSelector()
        listener.setblocking(False)
        self.sel.register(listener, selectors.EVENT_READ, self.accept)
        self.clients, self.leave = {}, leave
        self.channel = self.tuner = self.scan = None
        self.stations, self.error, self.dirty = [], "", False
        self.running, self.next_poll = True, 0
        self.jack_state = jack()

    # -- state
    def state(self):
        t = self.tuner
        low, high, step = iris.REGIONS[self.region][:3]
        s = {"on": bool(t and t.on), "low": low, "high": high, "step": step, "khz": 0,
             "name": "", "text": "", "rssi": None, "stereo": False, "valid": False, "mono": False,
             "seeking": False}
        if t and t.on:
            s.update(khz=t.freq, name=t.name, text=t.radiotext, rssi=t.rssi, stereo=t.stereo,
                     valid=t.valid, mono=t.mono, seeking=t.searching)
        s.update(scanning=self.scan is not None, stations=self.stations, error=self.error,
                 headphones=self.jack_state)
        return s

    def mark(self):
        self.dirty = True

    def broadcast(self):
        self.dirty = False
        line = json.dumps(self.state()).encode() + b"\n"
        for conn in list(self.clients):
            try:
                conn.send(line)
            except OSError:  # includes a client that stopped reading
                self.drop(conn)

    # -- clients
    def accept(self, _):
        conn, _ = self.listener.accept()
        conn.setblocking(False)
        self.clients[conn] = b""
        self.sel.register(conn, selectors.EVENT_READ, self.read)
        self.mark()

    def drop(self, conn):
        if conn in self.clients:
            del self.clients[conn]
            self.sel.unregister(conn)
            conn.close()
        if not self.clients:
            self.off()
            if self.leave:  # systemd starts us again for the next client
                self.running = False

    def read(self, conn):
        try:
            data = conn.recv(4096)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            return self.drop(conn)
        *lines, rest = (self.clients[conn] + data).split(b"\n")
        if len(rest) > MAX_LINE:
            return self.drop(conn)
        self.clients[conn] = rest
        for line in lines:
            self.request(line)

    def request(self, line):
        self.mark()
        try:
            msg = json.loads(line)
            cmd = msg["cmd"]
            if cmd in ("tune", "seek", "scan", "mono", "stop") and not (self.tuner and self.tuner.on):
                self.error = self.error or "the radio is off"  # keep why it did not start
                return
            self.error = ""
            if cmd == "on":
                self.on()
            elif cmd == "off":
                self.off()
            elif cmd == "status":
                pass
            elif cmd in ("tune", "seek", "scan", "mono", "stop"):
                self.scan = None
                if cmd == "tune":
                    self.tuner.tune(int(msg["khz"]))
                elif cmd == "seek":
                    self.tuner.seek(bool(msg.get("up", True)))
                elif cmd == "mono":
                    self.tuner.set_mono(bool(msg["mono"]))
                elif cmd == "stop":
                    self.tuner.stop_search()
                else:
                    self.stations = []
                    self.tuner.tune(self.tuner.low)
                    self.scan = self.tuner.low
                    self.tuner.seek(True)
            else:
                raise ValueError("unknown command")
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            self.error = "bad request"
        except iris.TunerError as err:
            self.error = str(err)
        except OSError as err:
            self.lost(err)

    # -- radio
    def on(self):
        if self.tuner:
            return
        self.channel = self.make_channel()
        self.tuner = iris.Tuner(self.channel, self.region, self.mark)
        try:
            self.tuner.power_on()
        except iris.TunerError:
            self.close()
            raise
        self.sel.register(self.channel, selectors.EVENT_READ, self.radio)

    def close(self):
        channel, self.channel, self.tuner, self.scan = self.channel, None, None, None
        if channel:
            try:
                self.sel.unregister(channel)
            except (KeyError, ValueError):
                pass
            channel.close()

    def off(self):
        if self.tuner:
            try:
                self.tuner.stop_search()
            except (OSError, iris.TunerError):
                pass
            try:
                self.tuner.power_off()
            except (OSError, iris.TunerError) as err:
                self.error = str(err)
        self.close()
        self.mark()

    def lost(self, err):
        self.close()
        self.error = f"radio chip: {err}"
        self.mark()

    def radio(self, _):
        self.tuner.pump()

    def step_scan(self):
        """After each seek: keep the station, go on until the band wraps."""
        t = self.tuner
        if not t or not t.search_done:
            return
        t.search_done = False
        if self.scan is None:
            return
        t.refresh()
        if t.freq <= self.scan or len(self.stations) >= MAX_SCAN:
            self.scan = None
            if self.stations:
                t.tune(self.stations[0]["khz"])
        else:
            self.scan = t.freq
            self.stations = self.stations + [{"khz": t.freq, "rssi": t.rssi}]
            t.seek(True)
        self.mark()

    def tick(self, now):
        self.next_poll = now + 2
        jack = self.jack()
        if jack != self.jack_state:
            self.jack_state = jack
            self.mark()
        t = self.tuner
        if t and t.on and not t.searching and self.scan is None and t.freq:
            old = (t.rssi, t.stereo)
            t.refresh()
            if old != (t.rssi, t.stereo):
                self.mark()

    def turn(self, wait=2.0):
        for key, _ in self.sel.select(wait):
            if key.fileobj is self.listener or key.fileobj in self.clients or key.fileobj is self.channel:
                try:
                    key.data(key.fileobj)
                except iris.TunerError as err:
                    self.error = str(err)
                    self.mark()
                except OSError as err:
                    self.lost(err)
        try:
            self.step_scan()
            if self.clients and time.monotonic() >= self.next_poll:
                self.tick(time.monotonic())
        except iris.TunerError as err:
            self.scan, self.error = None, str(err)
            self.mark()
        except OSError as err:
            self.lost(err)
        if self.dirty:
            self.broadcast()

    def run(self):
        while self.running:
            self.turn(2.0 if self.clients else None)
        self.off()


def main():
    parser = argparse.ArgumentParser(prog="omafmd")
    parser.add_argument("--region", choices=iris.REGIONS, default="us")
    parser.add_argument("--socket", help="listen here instead of systemd's socket")
    parser.add_argument("--sim", action="store_true", help="pretend radio, no hardware")
    args = parser.parse_args()
    if args.socket:
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(args.socket)
        listener.listen(4)
    elif os.environ.get("LISTEN_FDS") == "1" and os.environ.get("LISTEN_PID") == str(os.getpid()):
        listener = socket.socket(fileno=3)
    else:
        parser.error("no socket: start it through omafmd.socket or give --socket")
    if args.sim:
        from .sim import Channel
    else:
        from .rpmsg import Channel
    daemon = Daemon(listener, Channel, args.region, leave=not args.socket)

    def stop(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        daemon.run()
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        daemon.off()


if __name__ == "__main__":
    main()
