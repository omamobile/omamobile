# SPDX-License-Identifier: GPL-2.0-only
"""The app against a pretend modem and radio."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

INSIDE = os.environ.get("OMAFM_PRIVATE_BUS")


class CallTest(unittest.TestCase):
    @unittest.skipIf(INSIDE, "already inside")
    def test_calls_on_a_private_bus(self):
        done = subprocess.run(["dbus-run-session", "--", sys.executable, __file__],
                              env={**os.environ, "OMAFM_PRIVATE_BUS": "1"}, capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


def inside():
    os.environ["DBUS_SYSTEM_BUS_ADDRESS"] = os.environ["DBUS_SESSION_BUS_ADDRESS"]
    import gi
    from gi.repository import Gio, GLib
    from omafm.app import Window
    from omafm.calls import MM, Calls
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    modem, call, root = "/org/freedesktop/ModemManager1/Modem/0", "/org/freedesktop/ModemManager1/Call/0", "/org/freedesktop/ModemManager1"
    now = {"calls": [], "state": 0}
    def om(c, s, p, i, m, a, inv):
        inv.return_value(GLib.Variant("(a{oa{sa{sv}}})", ({modem: {f"{MM}.Modem.Voice": {"Calls": GLib.Variant("ao", now["calls"])}}},)))
    X = lambda body: Gio.DBusNodeInfo.new_for_xml(f"<node>{body}</node>").interfaces[0]
    server = Gio.DBusConnection.new_for_address_sync(os.environ["DBUS_SYSTEM_BUS_ADDRESS"], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
    import threading
    ctx = GLib.MainContext.new(); ready = threading.Event()
    def serve():
        ctx.push_thread_default()
        server.register_object(root, X('<interface name="org.freedesktop.DBus.ObjectManager"><method name="GetManagedObjects"><arg type="a{oa{sa{sv}}}" direction="out"/></method></interface>'), om)
        server.register_object(call, X(f'<interface name="{MM}.Call"><property name="State" type="i" access="read"/></interface>'), None, lambda *_: GLib.Variant("i", now["state"]))
        Gio.bus_own_name_on_connection(server, MM, 0, lambda *_: ready.set(), None)
        GLib.MainLoop.new(ctx, False).run()
    threading.Thread(target=serve, daemon=True).start()
    assert ready.wait(5)

    class Radio:  # the window's logic without a display
        call_started, may_start, toggle, find = Window.call_started, Window.may_start, Window.toggle, Window.find
        def __init__(self):
            self.said, self.quiet, self.wanted, self.note = [], 0, False, ""
            self.now = {"on": False, "low": 87500}
            self.saved = type("S", (), {"khz": 98500})
            self.link = self
            self.calls = Calls(self.call_started)
        def say(self, cmd, **kw):
            self.said.append(cmd)
            if cmd in ("on", "off"): self.now["on"] = cmd == "on"
        def silence(self): self.quiet += 1
        def update(self, now): pass
    def settle():
        end = GLib.get_monotonic_time() + 300000
        while GLib.get_monotonic_time() < end: GLib.MainContext.default().iteration(False)

    r = Radio()
    r.toggle(); assert r.now["on"] and r.wanted, "starts without calls"
    now.update(calls=[call], state=3)
    server.emit_signal(None, modem, f"{MM}.Modem.Voice", "CallAdded", GLib.Variant("(o)", (call,))); settle()
    assert not r.now["on"] and not r.wanted and r.quiet == 1 and "Stopped" in r.note, "a ringing call stops it"
    r.toggle(); r.find(); assert not r.now["on"] and "Not during" in r.note, "cannot start in a call"
    now["state"] = 7
    server.emit_signal(None, call, f"{MM}.Call", "StateChanged", GLib.Variant("(iiu)", (4, 7, 0))); settle()
    assert not r.now["on"], "stays off after the call"
    r.toggle(); assert r.now["on"] and not r.note, "an ended call still listed does not block it"
    server.emit_signal(None, call, f"{MM}.Call", "StateChanged", GLib.Variant("(iiu)", (4, 7, 0))); settle()
    assert r.now["on"], "a call ending does not stop it"
    server.emit_signal(None, call, f"{MM}.Call", "StateChanged", GLib.Variant("(iiu)", (0, 1, 0))); settle()
    assert not r.now["on"], "dialing stops it"
    print("ok")


if __name__ == "__main__":
    inside() if INSIDE else unittest.main()
