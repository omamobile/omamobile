# SPDX-License-Identifier: GPL-2.0-only
import json, socket, struct, sys, tempfile, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from omafm import iris, rpmsg, sim
from omafm.daemon import Daemon


class TunerTest(unittest.TestCase):
    def tuner(self, **kw):
        chip = sim.Channel(**kw)
        self.addCleanup(chip.close)
        return chip, iris.Tuner(chip, timeout=0.2)

    def drain(self, t):
        while t.pump():
            pass

    def test_a_report_before_the_answer_counts(self):
        chip, t = self.tuner()
        t.power_on()
        push, held = chip.push, []

        def late_answer(code, body):  # the chip's answer comes last
            if code == iris.EV_STATUS:
                held.append((code, body))
            else:
                push(code, body)
        chip.push = late_answer
        send = chip.send

        def and_answer(packet):
            send(packet)
            while held:
                push(*held.pop())
        chip.send = and_answer
        t.tune(98500)
        self.assertEqual((t.stereo, t.valid, t.rds_sync, t.name), (True, True, True, "MONTREAL"))
        t.event(iris.EV_TUNE, struct.pack("<BIBbBBBbB", 0, 88500, 1, -60, 1, 1, 0, 20, 0))
        self.assertEqual((t.freq, t.name), (88500, ""))

    def test_packets_on_the_wire(self):
        chip, t = self.tuner()
        t.power_on()
        self.assertEqual(chip.sent[0], (0x4C01, b""))
        self.assertIn((0x4C04, struct.pack("<BBBBII", 0, 0, 0, 0, 87500, 108000)), chip.sent)
        t.tune(98500)
        self.assertEqual(chip.sent[-1], (0x5401, struct.pack("<I", 98500)))
        t.power_off()
        self.assertEqual(chip.sent[-1], (0x4C02, b""))

    def test_station_details(self):
        _, t = self.tuner()
        t.power_on(); t.tune(98500); self.drain(t)
        self.assertEqual((t.freq, t.name, t.radiotext), (98500, "MONTREAL", "Now playing: test tone"))
        self.assertEqual((t.rssi, t.stereo, t.valid), (-62, True, True))
        t.event(iris.EV_TUNE, t.io.info())  # the chip repeats it when the signal changes
        self.assertEqual((t.name, t.radiotext), ("MONTREAL", "Now playing: test tone"))
        t.tune(99900)
        self.assertEqual((t.name, t.radiotext), ("", ""))

    def test_seek_both_ways_and_wrap(self):
        _, t = self.tuner()
        t.power_on(); t.tune(95900); self.drain(t)
        for up, want in ((True, 98500), (True, 105700), (True, 88500), (False, 105700)):
            t.seek(up); self.drain(t)
            self.assertEqual((t.freq, t.searching), (want, False))

    def test_tune_is_kept_inside_the_band(self):
        chip, t = self.tuner()
        t.power_on(); t.tune(162400)
        self.assertEqual(chip.freq, 108000)

    def test_silent_and_refusing_chip(self):
        _, t = self.tuner(silent=[iris.ENABLE])
        self.assertRaisesRegex(iris.TunerError, "no answer", t.power_on)
        self.assertFalse(t.on)
        chip, t = self.tuner(refuse=[iris.SET_CONF])
        self.assertRaisesRegex(iris.TunerError, "refused", t.power_on)
        self.assertFalse(chip.on)

    def test_broken_packets(self):
        _, t = self.tuner()
        for raw in (b"", b"\1", b"\1\xff\0", b"\x0f\1\0", b"\x09\3abc", b"\x0a\1x", b"\x55\0", b"\1\3abc",
                    b"\x09\x10" + bytes(7) + b"\xff" + b"A" * 8):
            t.feed(raw)
        t.feed(bytes((10, 69)) + bytes(5) + (b"\x1b[31m<b>\xff\r").ljust(64, b"\0"))
        self.assertEqual(t.radiotext, "[31m<b>")


class ControlDeviceTest(unittest.TestCase):
    def tree(self, fm_edge):
        root = Path(tempfile.mkdtemp())
        (root / "bus/rpmsg/devices").mkdir(parents=True)
        (root / "class/rpmsg").mkdir(parents=True)
        for n in range(3):
            edge = root / f"devices/r{n}:smd-edge"
            (edge / "ctrl").mkdir(parents=True)
            c = root / f"class/rpmsg/rpmsg_ctrl{n}"; c.mkdir()
            (c / "device").symlink_to(edge / "ctrl")
        if fm_edge is not None:
            name = f"r{fm_edge}:smd-edge.APPS_FM.-1.-1"
            (root / f"devices/r{fm_edge}:smd-edge/{name}").mkdir()
            (root / "bus/rpmsg/devices" / name).symlink_to(root / f"devices/r{fm_edge}:smd-edge/{name}")
        return root

    def test_only_the_edge_with_fm(self):
        self.assertEqual(rpmsg.find_control(self.tree(1)), "rpmsg_ctrl1")
        self.assertEqual(rpmsg.find_control(self.tree(2)), "rpmsg_ctrl2")
        self.assertIsNone(rpmsg.find_control(self.tree(None)))


class DaemonTest(unittest.TestCase):
    def setUp(self):
        self.path = tempfile.mkdtemp() + "/s"
        listener = socket.socket(socket.AF_UNIX); listener.bind(self.path); listener.listen(4)
        self.chips, self.broken = [], None
        def make():
            if self.broken:
                raise OSError(self.broken)
            self.chips.append(sim.Channel()); return self.chips[-1]
        self.d = Daemon(listener, make, jack=lambda: True)
        self.thread = threading.Thread(target=self.loop, daemon=True); self.stop = False
        self.thread.start()
        self.addCleanup(self.finish)

    def loop(self):
        while not self.stop:
            self.d.turn(0.02)

    def finish(self):
        self.stop = True; self.thread.join(5)

    def client(self):
        s = socket.socket(socket.AF_UNIX); s.settimeout(5); s.connect(self.path)
        self.addCleanup(s.close); return s, s.makefile()

    def until(self, f, test):
        for _ in range(400):
            s = json.loads(f.readline())
            if test(s):
                return s
        self.fail("state never came")

    def say(self, s, **msg):
        s.sendall(json.dumps(msg).encode() + b"\n")

    def test_listen_and_leave(self):
        s, f = self.client()
        self.assertFalse(json.loads(f.readline())["on"])
        self.say(s, cmd="on"); self.say(s, cmd="tune", khz=92500)
        got = self.until(f, lambda x: x["name"])
        self.assertEqual((got["khz"], got["name"], got["headphones"]), (92500, "THE BEAT", True))
        f.close(); s.close()
        end = time.time() + 5
        while not self.chips[0].closed and time.time() < end:
            time.sleep(0.02)
        self.assertTrue(self.chips[0].closed); self.assertFalse(self.chips[0].on)

    def test_scan(self):
        s, f = self.client()
        self.say(s, cmd="on"); self.say(s, cmd="scan")
        self.until(f, lambda x: x["scanning"])
        got = self.until(f, lambda x: not x["scanning"])
        self.assertEqual([x["khz"] for x in got["stations"]], sorted(sim.STATIONS))
        self.assertEqual(got["khz"], 88500)

    def test_bad_requests_do_not_stop_it(self):
        s, f = self.client()
        for raw in (b"\n", b"{}\n", b"[]\n", b'"x"\n', b'{"cmd":"boom"}\n', b"\xff\xfe\n", b"[" * 1000 + b"\n"):
            s.sendall(raw)
            self.until(f, lambda x: x["error"] == "bad request")
            self.say(s, cmd="status")
            self.until(f, lambda x: not x["error"])
        self.say(s, cmd="tune", khz=1)
        self.until(f, lambda x: "off" in x["error"])
        self.say(s, cmd="on")
        for khz in ("a", None, [], 1e400):
            self.say(s, cmd="tune", khz=khz)
            self.until(f, lambda x: x["error"] == "bad request")
            self.say(s, cmd="status")
            self.until(f, lambda x: not x["error"])

    def test_chip_disappears(self):
        s, f = self.client()
        self.say(s, cmd="on"); self.until(f, lambda x: x["on"])
        def gone(*_):
            raise OSError("the FM channel closed")
        self.chips[0].send = gone
        self.say(s, cmd="tune", khz=98500)
        got = self.until(f, lambda x: x["error"])
        self.assertFalse(got["on"])
        self.say(s, cmd="on"); self.until(f, lambda x: x["on"])
        self.assertEqual(len(self.chips), 2)

    def test_leaves_with_the_last_client(self):
        self.d.leave = True
        s, f = self.client(); self.say(s, cmd="on"); self.until(f, lambda x: x["on"])
        self.assertTrue(self.d.running)
        f.close(); s.close()
        end = time.time() + 5
        while self.d.running and time.time() < end:
            time.sleep(0.02)
        self.assertFalse(self.d.running); self.assertTrue(self.chips[0].closed)

    def test_no_fm_hardware(self):
        self.broken = "this phone's radio chip offers no FM channel"
        s, f = self.client(); self.say(s, cmd="on")
        self.say(s, cmd="tune", khz=98500); self.say(s, cmd="scan"); time.sleep(0.2)
        g = self.client()[1]  # a newcomer gets the state after all of that
        self.assertIn("no FM channel", json.loads(g.readline())["error"])

    def test_one_client_leaving_keeps_the_other(self):
        a, fa = self.client(); b, fb = self.client()
        self.say(a, cmd="on"); self.until(fb, lambda x: x["on"])
        fa.close(); a.close()
        self.say(b, cmd="tune", khz=98500)
        self.assertTrue(self.until(fb, lambda x: x["khz"] == 98500)["on"])


if __name__ == "__main__":
    unittest.main()
