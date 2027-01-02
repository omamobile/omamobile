# SPDX-License-Identifier: MIT
"""A stand-in neard for the tests, on the session bus. Like neard 0.20, Write
answers "success" at once, and only the records published afterwards say
whether the tag took it. A tag ends the poll loop, which neard says together
with the new Mode, and the loop goes on when the tag leaves (ConstantPoll).
`mode` picks what the tag does:
  good      the write works, the records come back
  silent    the write fails and nothing says so
  garbled   something else comes back
  gone      the tag leaves during the write
  refuse    neard refuses at once (too small)
"""
from gi.repository import Gio, GLib

XML = """<node>
 <interface name="org.freedesktop.DBus.ObjectManager">
  <method name="GetManagedObjects"><arg direction="out" type="a{oa{sa{sv}}}"/></method>
 </interface>
 <interface name="org.neard.Adapter">
  <method name="StartPollLoop"><arg direction="in" type="s"/></method>
  <method name="StopPollLoop"/>
 </interface>
 <interface name="org.neard.Tag">
  <method name="Write"><arg direction="in" type="a{sv}"/></method>
 </interface></node>"""
ADAPTER, TAG = "/org/neard/nfc0", "/org/neard/nfc0/tag0"


def variants(properties):
    kinds = {bool: "b", str: "s"}
    return {k: GLib.Variant(kinds[type(v)], v) for k, v in properties.items()}


class FakeNeard:
    def __init__(self, bus):
        self.bus, self.mode, self.calls, self.resume = bus, "good", [], False
        self.objects = {ADAPTER: {"org.neard.Adapter": {"Powered": True, "Polling": False, "Mode": "Idle"}}}
        interfaces = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}
        for path, name in (("/", "org.freedesktop.DBus.ObjectManager"), (ADAPTER, "org.neard.Adapter"),
                           (TAG, "org.neard.Tag")):
            bus.register_object(path, interfaces[name], self._call, None, None)

    def own(self):
        self.owner = Gio.bus_own_name_on_connection(self.bus, "org.neard", Gio.BusNameOwnerFlags.NONE, None, None)

    def stop(self):
        Gio.bus_unown_name(self.owner)

    def _emit(self, name, signature, *values):
        self.bus.emit_signal(None, "/", "org.freedesktop.DBus.ObjectManager", name, GLib.Variant(signature, values))

    def add(self, path, interface, properties):
        self.objects.setdefault(path, {})[interface] = properties
        self._emit("InterfacesAdded", "(oa{sa{sv}})", path, {interface: variants(properties)})

    def remove(self, path):
        for interface in self.objects.pop(path, {}):
            self._emit("InterfacesRemoved", "(oas)", path, [interface])

    def property(self, path, interface, **changed):
        self.objects[path][interface].update(changed)
        self.bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             GLib.Variant("(sa{sv}as)", (interface, variants(changed), [])))

    def tap(self, records, read_only=False, kind="Type 2"):
        self.resume = self.objects[ADAPTER]["org.neard.Adapter"]["Polling"]
        self.property(ADAPTER, "org.neard.Adapter", Polling=False, Mode="Initiator")
        self.add(TAG, "org.neard.Tag", {"Type": kind, "ReadOnly": read_only})
        self.publish(records)

    def publish(self, records):
        for number, record in enumerate(records):
            self.add(f"{TAG}/record{number}", "org.neard.Record", record)

    def lift(self):
        for path in sorted(self.objects, reverse=True):
            if path.startswith(TAG):
                self.remove(path)
        self.property(ADAPTER, "org.neard.Adapter", Mode="Idle")
        if self.resume:
            self.property(ADAPTER, "org.neard.Adapter", Polling=True)

    def _call(self, _bus, _sender, path, _interface, method, parameters, invocation):
        self.calls.append(method)
        if method == "GetManagedObjects":
            objects = {p: {i: variants(v) for i, v in o.items()} for p, o in self.objects.items()}
            invocation.return_value(GLib.Variant("(a{oa{sa{sv}}})", (objects,)))
            return
        if method in ("StartPollLoop", "StopPollLoop"):
            invocation.return_value(None)
            self.property(path, "org.neard.Adapter", Polling=method == "StartPollLoop")
            return
        if self.mode == "refuse":
            invocation.return_dbus_error("org.neard.Error.Failed", "No space left on device")
            return
        invocation.return_value(None)
        self.written = parameters.unpack()[0]
        GLib.timeout_add(50, self._after_write)

    def _after_write(self):
        if self.mode == "gone":
            self.lift()
            return False
        for path in [p for p in self.objects if p.startswith(TAG + "/")]:
            self.remove(path)
        if self.mode == "good":
            self.publish([self.written])
        elif self.mode == "garbled":
            self.publish([{"Type": "Text", "Representation": "half a te"}])
        return False
