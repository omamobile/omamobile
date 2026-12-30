#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The cusco fingerprint bridge against a simulated vendor library.

    cusco.py BRIDGE FAKE_HAL        (fingerprint/test/cusco builds both)

No phone and no vendor files: the touchscreen, the circle and the screen
state are pipes and plain files, and fake-anc-hal.c returns the results each
check asks for. What has to hold: only a 500 with an enrolled id is ever a
MATCH, and the circle is off after every way out.
"""
import json
import multiprocessing
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

BRIDGE, HAL = sys.argv[1:3]
UNIT = 16                       # touch units to a panel pixel
CENTER = (540, 2154)
GOOD = "0 0 300 500 4242"
checks = 0


class Failed(Exception):
    pass


def ok(cond, what):
    global checks
    checks += 1
    if not cond:
        raise Failed(f"FAIL: {what}")


class Phone:
    """One bridge with its simulated devices. hold: the circle is a device
    that is lit while held open (a pipe here), else a 1/0 file."""

    def __init__(self, hold=True, limit=10, ids="4242\n", start=True):
        self.dir = tempfile.mkdtemp()
        self.hold, self.limit, self.proc = hold, limit, None
        for d in ("hal", "inhibit", "tally", "state"):
            os.mkdir(self.p(d))
        self.put("hal/ids", ids)
        self.put("hal/calls", "")
        self.put("dpms", "On\n")
        self.put("sensor", "")
        os.mkfifo(self.p("touch"))
        self.touch = os.open(self.p("touch"), os.O_RDWR | os.O_NONBLOCK)
        self.lit = False
        if hold:
            os.mkfifo(self.p("light"))
            self.light = os.open(self.p("light"), os.O_RDONLY | os.O_NONBLOCK)
        else:
            self.put("light", "0\n")
        if start:
            self.start()

    def p(self, name):
        return os.path.join(self.dir, name)

    def put(self, name, text):
        with open(self.p(name), "w") as f:
            f.write(text)

    def get(self, name):
        with open(self.p(name)) as f:
            return f.read()

    def calls(self):
        return [line.split()[0] for line in self.get("hal/calls").splitlines()]

    def start(self):
        self.err = open(self.p("log"), "a")
        self.proc = subprocess.Popen(
            [BRIDGE, "--hal", HAL, "--sensor", self.p("sensor"), "--touch", self.p("touch"),
             "--lhbm", self.p("light"), "--dpms", self.p("dpms"), "--socket", self.p("sock"),
             "--attempts", self.p("state/attempts"), "--password-seen", self.p("tally"),
             "--inhibit", self.p("inhibit"), "--ui-state", self.p("ui.json"),
             "--hal-limit", str(self.limit)],
            env={**os.environ, "FAKE_HAL": self.p("hal")}, stderr=self.err)
        self.wait(lambda: os.path.exists(self.p("sock")), "the bridge starts")

    def wait(self, cond, what, timeout=5):
        end = time.monotonic() + timeout
        while not cond():
            if time.monotonic() > end:
                print(self.get("log"))
                raise Failed(f"FAIL: timeout: {what}")
            time.sleep(0.01)

    def is_lit(self):
        """The circle now. A pipe with no writer reads as end of file."""
        if not self.hold:
            return self.get("light").strip() == "1"
        while True:
            try:
                data = os.read(self.light, 64)
            except BlockingIOError:
                return self.lit
            self.lit = bool(data)
            if not data:
                return False

    def events(self, *evs):
        os.write(self.touch, b"".join(struct.pack("qqHHi", 0, 0, *e) for e in evs + ((0, 0, 0),)))

    def down(self, at=CENTER, slot=0):
        self.events((3, 0x2f, slot), (3, 0x39, 5), (3, 0x35, at[0] * UNIT), (3, 0x36, at[1] * UNIT))

    def up(self, slot=0):
        self.events((3, 0x2f, slot), (3, 0x39, -1))

    def stop(self):
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            self.proc.wait(5)
        ok(not self.is_lit(), "the circle is off once the bridge ended")


class Client:
    def __init__(self, phone):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(phone.p("sock"))
        self.buf = b""
        ok(self.line() == "READY 540 2154 91", "READY names the sensor")

    def send(self, text):
        self.s.sendall(text.encode())

    def line(self, timeout=5):
        """One line; "" when the bridge is gone, None when it says nothing."""
        end = time.monotonic() + timeout
        while b"\n" not in self.buf:
            left = max(0, end - time.monotonic())
            if not select.select([self.s], [], [], left)[0]:
                return None
            try:
                data = self.s.recv(4096)
            except ConnectionResetError:
                return ""
            if not data:
                return ""
            self.buf += data
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode()

    def until(self, *words, timeout=5):
        """Lines up to the first that starts with one of WORDS."""
        got = []
        while True:
            line = self.line(timeout)
            ok(line is not None, f"an answer ({words}) after {got}")
            got.append(line)
            if not line or line.split()[0] in words:
                return got


ENDS = ("MATCH", "NOMATCH", "LOCKOUT", "ERROR")


def attempt(phone, client, script):
    """AUTH, one touch with SCRIPT's results, and the lines it gave."""
    phone.put("hal/verify", script + "\n")
    client.send("AUTH\n")
    ok(client.line() == "FINGER NEEDED", "AUTH asks for a finger")
    phone.down()
    got = client.until(*ENDS)
    phone.up()
    ok(not phone.is_lit(), f"the circle is off after {script}")
    return got


def attempts_on_disk(phone):
    return int(phone.get("state/attempts"))


def test_match(hold):
    ph = Phone(hold)
    c = Client(ph)
    ph.put("hal/delay", "300")
    ph.put("hal/verify", GOOD + "\n")
    c.send("AUTH\n")
    ok(c.line() == "FINGER NEEDED", "AUTH asks for a finger")
    ok(json.loads(ph.get("ui.json"))["op"] == "auth", "the desktop sees the operation")
    ok(not ph.is_lit(), "no circle before the finger")
    ph.down()
    ph.wait(lambda: "capture-start" in ph.calls(), "the capture starts")
    ok(ph.is_lit(), "the circle is lit during the capture")
    got = c.until(*ENDS)
    ok(got == ["FINGER DOWN", "FINGER UP", "MATCH 4242"], f"500 with an enrolled id matches: {got}")
    ok(not ph.is_lit(), "the circle is off after a match")
    ph.wait(lambda: json.loads(ph.get("ui.json"))["last"] == "match", "the desktop sees the match")
    ok(attempts_on_disk(ph) == 0, "a match clears the count")
    ph.up()
    ph.stop()


def test_rejections():
    cases = {
        "501, no match": "0 0 300 501 4242",
        "502, no match, stop": "0 0 300 502 4242",
        "500 with an unknown id": "0 0 300 500 999",
        "500 without an id": "0 0 300 500 0",
        "550, not a comparison result": "0 0 300 550 4242",
        "0, plain success": "0 0 300 0 4242",
        "1, an error": "0 0 300 1 4242",
        "a negative error": "0 0 300 -1 4242",
        "extraction failed": "0 0 307 500 4242",
        "fake finger": "0 0 304 500 4242",
        "extraction gave 0": "0 0 0 500 4242",
        "extraction gave 500": "0 0 500 500 4242",
        "capture timed out": "0 110 300 500 4242",
        "capture check failed": "0 114 300 500 4242",
        "capture gave 300": "0 300 300 500 4242",
        "capture gave 500": "0 500 300 500 4242",
        "verify did not start": "202 0 300 500 4242",
    }
    for what, script in cases.items():
        ph = Phone()
        c = Client(ph)
        got = attempt(ph, c, script)
        if script.split()[:3] != ["0", "0", "300"]:
            ok("compare" not in ph.calls(), f"{what}: nothing is compared")
        ok(got[-1] == "NOMATCH", f"{what} is a rejection: {got}")
        ok(attempts_on_disk(ph) == 1, f"{what} counts as an attempt")
        ok("verify-end" in ph.calls() and ph.calls()[-1] == "idle", f"{what}: the sensor rests")
        ph.stop()


def test_no_ids():
    ph = Phone(ids="")
    ok(attempt(ph, Client(ph), GOOD)[-1] == "NOMATCH", "500 with nothing enrolled is a rejection")
    ph.stop()


def test_hang_and_crash(hold):
    for what, script in {"start hangs": "9999 0 300 500 4242", "capture hangs": "0 9999 300 500 4242",
                         "extraction hangs": "0 0 9999 500 4242", "comparison hangs": "0 0 300 9999 4242",
                         "capture crashes": "0 9998 300 500 4242",
                         "comparison crashes": "0 0 300 9998 4242"}.items():
        ph = Phone(hold, limit=1)
        c = Client(ph)
        got = attempt(ph, c, script)
        ok(got[-1] == "" and not any(g.startswith("MATCH") for g in got),
           f"{what}: the connection ends without a match: {got}")
        ok(ph.proc.wait(5) == 4, f"{what}: the bridge ends")
        ok(not ph.is_lit(), f"{what}: the circle is off")
        ok(attempts_on_disk(ph) == 1, f"{what}: the attempt stays counted")


def test_cancel():
    ph = Phone()
    c = Client(ph)
    c.send("CANCEL\n")
    ok(c.line() == "ERROR 5", "CANCEL with nothing running")
    c.send("AUTH\nCANCEL\n")
    ok(c.until(*ENDS)[-1] == "ERROR 5", "CANCEL while waiting for a finger")
    ph.put("hal/delay", "400")
    # the result arrives after the CANCEL: it must not unlock
    for script, count in ((GOOD, 0), ("0 0 300 501 4242", 1)):
        ph.put("hal/calls", "")
        ph.put("hal/verify", script + "\n")
        c.send("AUTH\n")
        ph.down()
        ph.wait(lambda: "capture-start" in ph.calls(), "the capture starts")
        c.send("CANCEL\n")
        got = c.until(*ENDS)
        ok(got[-1] == "ERROR 5" and not any("MATCH" in g for g in got), f"CANCEL during a capture: {got}")
        ok(not ph.is_lit(), "CANCEL leaves the circle off")
        ok(attempts_on_disk(ph) == count, f"a cancelled {script} leaves {count} attempts")
        ok(c.line(0.3) is None, "one answer to CANCEL")
        ph.up()
        time.sleep(0.1)
    ph.stop()


def test_client_leaves():
    ph = Phone()
    c = Client(ph)
    ph.put("hal/delay", "300")
    ph.put("hal/verify", GOOD + "\n")
    c.send("AUTH\n")
    ph.down()
    ph.wait(lambda: "capture-start" in ph.calls(), "the capture starts")
    c.s.close()
    ph.wait(lambda: ph.calls()[-1] == "idle", "the sensor rests")
    ok(not ph.is_lit(), "the circle is off when the client left")
    ph.up()
    c = Client(ph)
    ok(c.line(0.3) is None, "the next client gets nothing of the old one")
    c.send("AUTH\n")
    ok(c.line() == "FINGER NEEDED", "and can start its own")
    d = Client(ph)
    ok(c.line() == "", "a new client replaces the old one")
    d.send("STATUS\n")
    ok(d.line() == "OK", "the new client is served")
    d.send("AU")
    ok(d.line(0.3) is None, "half a command does nothing")
    d.send("TH\n")
    ok(d.line() == "FINGER NEEDED", "until its end arrives")
    d.send("x" * 600)
    ok(d.until("ERROR")[-1] == "", "an overlong line ends the connection")
    ph.stop()


def test_killed(hold):
    signals = [signal.SIGTERM, signal.SIGINT] + ([signal.SIGKILL] if hold else [])
    for sig in signals:
        ph = Phone(hold)
        c = Client(ph)
        ph.put("hal/delay", "400")
        ph.put("hal/verify", GOOD + "\n")
        c.send("AUTH\n")
        ph.down()
        ph.wait(lambda: "capture-start" in ph.calls(), "the capture starts")
        ok(ph.is_lit(), "the circle is lit")
        ph.proc.send_signal(sig)
        ph.wait(lambda: not ph.is_lit(), f"{sig.name} turns the circle off", 0.3)
        got = c.until(*ENDS)
        ok(not any(g.startswith("MATCH") for g in got), f"{sig.name}: no match: {got}")
        ph.proc.wait(5)
        ok(not ph.is_lit(), f"{sig.name}: the circle stays off")


def test_lockout():
    ph = Phone()
    ph.put("tally/user", "")
    c = Client(ph)
    for i in range(5):
        ok(attempt(ph, c, "0 0 300 501 4242")[-1] == "NOMATCH", f"attempt {i + 1}")
        time.sleep(0.05)

    def locked(why):
        ph.put("hal/calls", "")
        ph.put("hal/verify", GOOD + "\n")
        c.send("AUTH\n")
        ok(c.line() == "LOCKOUT -1", why)
        ph.down()
        ok(c.line(0.5) is None and not ph.calls(), f"{why}: a finger does nothing")
        ph.up()

    locked("five failures ask for the password")
    ph.stop()
    ph.start()
    c = Client(ph)
    locked("a restart keeps the lockout")
    ph.put("tally/user", "a wrong password")
    locked("a wrong password keeps it")
    os.rename(ph.p("tally/user"), ph.p("old"))
    locked("a missing tally file keeps it")
    ph.put("tally/user", "")
    locked("a new empty tally file is no password")
    os.rename(ph.p("tally/user"), ph.p("older"))
    ph.put("tally/user", "")
    locked("nor is a replaced one")
    ph.put("tally/user", "")
    ok(attempt(ph, c, GOOD)[-1] == "MATCH 4242", "the right password ends it, with the file empty before")
    ph.stop()
    for text in ("junk\n", "", "-3\n", "99\n"):
        ph.put("state/attempts", text)
        ph.start()
        c = Client(ph)
        locked(f"an unreadable count ({text!r}) asks for the password")
        ph.stop()
    ph.start()
    c = Client(ph)
    c.send("RESETLOCKOUT\n")
    ok(c.line() == "OK", "RESETLOCKOUT")
    ok(attempt(ph, c, GOOD)[-1] == "MATCH 4242", "the sensor works again")
    # one short of the limit, a match starts the count again
    for i in range(4):
        attempt(ph, c, "0 0 300 501 4242")
        time.sleep(0.05)
    ok(attempt(ph, c, GOOD)[-1] == "MATCH 4242", "a match on the fifth")
    ok(attempts_on_disk(ph) == 0, "clears the count")
    ph.stop()


def test_uncounted():
    """No way to count, no attempt."""
    ph = Phone()
    c = Client(ph)
    os.rename(ph.p("state"), ph.p("gone"))
    ok(attempt(ph, c, GOOD)[-1] == "ERROR 1", "an attempt that cannot be counted is refused")
    ok("capture" not in ph.calls(), "and never captured")
    ph.stop()


def test_touch():
    ph = Phone()
    c = Client(ph)
    ph.put("hal/verify", GOOD + "\n")
    c.send("AUTH\n")
    ok(c.line() == "FINGER NEEDED", "AUTH asks for a finger")
    ph.down((540, 2154 - 95))
    ok(c.line(0.6) is None, "a finger outside the circle does nothing")
    ph.up()
    ph.down()
    time.sleep(0.1)
    ph.up()
    ok(c.line(0.6) is None, "a brush does nothing")
    ph.put("inhibit/osk-user", "")
    ph.down()
    ok(c.line(0.6) is None, "the on-screen keyboard keeps the sensor off")
    os.unlink(ph.p("inhibit/osk-user"))
    ok(c.line(0.6) is None, "for the whole touch")
    ph.up()
    ok(attempts_on_disk(ph) if os.path.exists(ph.p("state/attempts")) else True, "none of them counts")
    ok("capture" not in ph.calls(), "and none is captured")
    # the finger leaves, or leaves and comes back, during the capture
    ph.put("hal/delay", "300")
    for back in (False, True):
        ph.put("hal/calls", "")
        ph.put("hal/verify", GOOD + "\n")
        if back:
            c.send("AUTH\n")
        ph.down()
        ph.wait(lambda: "capture-start" in ph.calls(), "the capture starts")
        ph.up()
        if back:
            ph.down()
        got = c.until(*ENDS)
        ok(got[-1] == "NOMATCH" and "ACQUIRED 13 113" in got, f"a finger that left is rejected: {got}")
        ok("compare" not in ph.calls(), "without a comparison")
        ph.up()
        time.sleep(0.1)
    # one capture per touch, also across attempts
    ph.put("hal/delay", "60")
    ph.put("hal/verify", "0 0 300 501 1\n" + GOOD + "\n")
    c.send("AUTH\n")
    ph.down()
    ok(c.until(*ENDS)[-1] == "NOMATCH", "first attempt")
    c.send("AUTH\n")
    ok(c.line() == "FINGER NEEDED", "second attempt")
    ok(c.line(0.6) is None, "waits for the finger to lift")
    ph.up()
    ph.down()
    ok(c.until(*ENDS)[-1] == "MATCH 4242", "and takes the next touch")
    ph.stop()


def test_screen_off():
    ph = Phone()
    c = Client(ph)
    ph.put("dpms", "Off\n")
    ph.put("hal/verify", GOOD + "\n")
    c.send("AUTH\n")
    ok(c.line() == "FINGER NEEDED", "AUTH with the screen off waits")
    ph.down()
    ok(c.line(0.6) is None and not ph.is_lit(), "a finger on a dark screen lights nothing")
    ph.up()
    ph.put("dpms", "On\n")
    ph.put("hal/delay", "300")
    ph.down()
    ph.wait(lambda: "capture-start" in ph.calls(), "the capture starts")
    ph.put("dpms", "Off\n")
    ok(c.until(*ENDS)[-1] == "NOMATCH", "the screen going off rejects the attempt")
    ok(not ph.is_lit(), "with the circle off")
    ph.stop()


def test_dark():
    """A circle that cannot be lit."""
    ph = Phone(hold=False)
    os.unlink(ph.p("light"))
    c = Client(ph)
    ph.put("hal/verify", GOOD + "\n")
    c.send("AUTH\n")
    ph.down()
    ok(c.until(*ENDS)[-1] == "NOMATCH", "no light, no match")
    ok("capture" not in ph.calls(), "and no capture")
    ph.proc.terminate()
    ph.proc.wait(5)


def enroll(ph, c, results):
    ph.put("hal/enroll", "".join(f"{r}\n" for r in results))
    c.send("ENROLL\n")
    ok(c.line() == "FINGER NEEDED", "ENROLL asks for a finger")
    got = []
    for _ in results:
        ph.down()
        got += c.until("ACQUIRED", "ERROR")
        time.sleep(0.05)
        ok(not ph.is_lit(), "the circle is off between touches")
        ph.up()
        time.sleep(0.05)
        if got[-1].startswith("ERROR"):
            return got
    return got


def test_enroll():
    ph = Phone(ids="")
    c = Client(ph)
    got = enroll(ph, c, [401] * 5 + [403, 113] + [401] * 14 + [400])
    got += c.until("ENROLLED", "ERROR")
    left = [int(g.split()[2]) for g in got if g.startswith("PROGRESS")]
    ok(left == list(range(19, -1, -1)), f"progress counts the good touches: {left}")
    ok("ACQUIRED 11 403" in got and "ACQUIRED 13 113" in got, "bad touches are told, and it goes on")
    ok(got[-1] == "ENROLLED 777001", f"the finger is saved: {got[-1]}")
    ok(c.until("LIST", timeout=0.2)[-1] if c.buf else True, "nothing follows")
    c.send("LIST\n")
    ok(c.until("LIST")[-1] == "LIST 777001", "LIST names it")
    ok(attempt(ph, c, "0 0 300 500 777001")[-1] == "MATCH 777001", "it unlocks")
    c.send("DELETE 5\n")
    ok(c.line() == "ERROR 6", "DELETE of an unknown id")
    c.send("DELETE 777001x\n")
    ok(c.line() == "ERROR 6", "DELETE of a bad id")
    c.send("DELETE 777001\n")
    ok(c.line() == "DELETED 777001", "DELETE")
    ok(attempt(ph, c, "0 0 300 500 777001")[-1] == "NOMATCH", "a deleted finger does not unlock")
    c.send("LIST\n")
    ok(c.line() == "LIST", "LIST of nothing")

    ok(enroll(ph, c, [404] * 10)[-1] == "ERROR 2", "ten bad touches in a row end it")
    ok("enroll-save" not in ph.calls()[-4:], "without saving")
    c.send("ENROLL\n")
    ok(c.line() == "FINGER NEEDED", "ENROLL again")
    c.send("AUTH\n")
    ok(c.line() == "ERROR 2", "one operation at a time")
    c.send("CANCEL\n")
    ok(c.line() == "ERROR 5", "CANCEL ends the enrollment")
    ok("enroll-cancel" in ph.calls()[-3:] and not ph.get("hal/ids").strip(), "and saves nothing")
    c.send("NONSENSE\n")
    ok(c.line() == "ERROR 2", "an unknown command")
    ph.stop()


def run(name, *args):
    global checks
    checks = 0
    globals()["test_" + name](*args)
    return f"ok - {name}{' (sysfs circle)' if args == (False,) else ''}: {checks} checks"


JOBS = [(n, h) for n in ("match", "hang_and_crash", "killed") for h in (True, False)] + [
    (n,) for n in ("rejections", "no_ids", "cancel", "client_leaves", "lockout", "uncounted",
                   "touch", "screen_off", "dark", "enroll")]

if __name__ == "__main__":
    with ProcessPoolExecutor(8, mp_context=multiprocessing.get_context("fork"),
                             max_tasks_per_child=None) as pool:
        for job in [pool.submit(run, *j) for j in JOBS]:
            try:
                print(job.result(60), flush=True)
            except Exception as e:      # a bridge that hangs is a failure too
                print(f"FAIL: {e!r}", flush=True)
                os._exit(1)
    print("ok - cusco bridge against a simulated vendor library")
