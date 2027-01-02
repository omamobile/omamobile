# SPDX-License-Identifier: GPL-2.0-only
"""Tells when a phone call rings or runs, from ModemManager. Only reads."""
from gi.repository import Gio, GLib

MM = "org.freedesktop.ModemManager1"
ENDED = 7  # MM_CALL_STATE_TERMINATED; ended calls can stay listed


class Calls:
    def __init__(self, started):
        self.started = started
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        except GLib.Error:
            self.bus = None
            return
        self.bus.signal_subscribe(None, f"{MM}.Modem.Voice", "CallAdded", None, None,
                                  Gio.DBusSignalFlags.NONE, lambda *_: started())
        self.bus.signal_subscribe(None, f"{MM}.Call", "StateChanged", None, None,
                                  Gio.DBusSignalFlags.NONE, self.changed)

    def changed(self, *args):
        if args[5].unpack()[1] != ENDED:
            self.started()

    def ask(self, path, iface, method, args, kind):
        return self.bus.call_sync(MM, path, iface, method, args, GLib.VariantType(kind),
                                  Gio.DBusCallFlags.NO_AUTO_START, 1500).unpack()[0]

    def active(self):
        """True when a call exists that has not ended."""
        if not self.bus:
            return False
        props = "org.freedesktop.DBus.Properties"
        try:
            objects = self.ask("/org/freedesktop/ModemManager1", "org.freedesktop.DBus.ObjectManager",
                               "GetManagedObjects", None, "(a{oa{sa{sv}}})")
        except GLib.Error:
            return False  # no modem service, so no calls
        for ifaces in objects.values():
            for call in ifaces.get(f"{MM}.Modem.Voice", {}).get("Calls", []):
                try:
                    if self.ask(call, props, "Get", GLib.Variant("(ss)", (f"{MM}.Call", "State")), "(v)") != ENDED:
                        return True
                except GLib.Error:
                    pass  # gone in the meantime
        return False
