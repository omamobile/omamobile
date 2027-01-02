# SPDX-License-Identifier: MIT
"""The app's side of neard: which tag is there, what it holds, and writing.

No GTK here, so test/tags.py can run all of it against a stand-in neard.

neard 0.20 answers Tag.Write twice: once with success as soon as the write
has started, and again when it has ended, which D-Bus drops. A failed write
therefore looks like a good one. What tells them apart is what neard does
next: after a write that worked it reads the tag again and publishes its
records again. So a write counts as done only when a record with what we
wrote has come back from the tag.
"""
import fcntl
import os

from gi.repository import Gio, GLib

NEARD = "org.neard"
ADAPTER = "org.neard.Adapter"
TAG = "org.neard.Tag"
RECORD = "org.neard.Record"
OBJECTS = "org.freedesktop.DBus.ObjectManager"
PROPERTIES = "org.freedesktop.DBus.Properties"

CONFIRM_SECONDS = 8
POLL_RETRY_SECONDS = 3
NEARD_START_SECONDS = 5  # omamobile-nfc-open starts polling 2 s after neard
MAX_BYTES = 800  # of link or text; the common tags hold 140 to 880 in all
# neard sets a blank Type 2 tag up as one of 48 bytes, whatever its real size,
# and only then refuses a message over 45 (src: nfctype2_write()). Around a
# text go 7 of those ("en"), around a link 5.
BLANK_BYTES = 38

# What a tag may ask the phone to open. Anything else is only shown.
OPENABLE = ("http", "https", "tel", "mailto", "geo")


def scheme(uri):
    head, colon, _ = uri.partition(":")
    return head.lower() if colon else ""


def openable(uri):
    return scheme(uri) in OPENABLE and uri.isprintable() and " " not in uri


def link_record(typed):
    """The record for a typed link; ValueError, with the reason, if it is none."""
    uri = typed.strip()
    if not uri:
        raise ValueError("Type a link first.")
    if not uri.isascii() or not uri.isprintable() or " " in uri:
        raise ValueError("A link can't have spaces or accented letters.")
    # "example.org:8080/x" has a colon and no scheme; "tel:5550100" has one.
    if "://" not in uri and scheme(uri) not in OPENABLE:
        uri = "https://" + uri
    if not openable(uri):
        raise ValueError("Use a web, phone, e-mail or map link.")
    if scheme(uri) in ("http", "https"):
        host = uri.split("://", 1)[1] if "://" in uri else ""
        if not host or host[0] in "/?#:":
            raise ValueError("That link has no address.")
    elif not uri.split(":", 1)[1]:
        raise ValueError("That link has no address.")
    if len(uri) > MAX_BYTES:
        raise ValueError("That link is too long for a tag.")
    return {"Type": "URI", "URI": uri}


def text_record(typed):
    if not typed.strip():
        raise ValueError("Type some text first.")
    if "\0" in typed or len(typed.encode()) > MAX_BYTES:
        raise ValueError("That text is too long for a tag.")
    return {"Type": "Text", "Encoding": "UTF-8", "Language": "en", "Representation": typed}


def long_for_blank(record):
    """May neard refuse this record on a blank tag after it changed the tag?"""
    value = record.get("URI") or record.get("Representation") or ""
    for prefix in ("https://", "http://", "tel:", "mailto:"):  # one byte on the tag
        if record["Type"] == "URI" and value.startswith(prefix):
            value = value[len(prefix):]
            break
    return len(value.encode()) > BLANK_BYTES


def same_record(found, wanted):
    key = "URI" if wanted["Type"] == "URI" else "Representation"
    return found.get("Type") == wanted["Type"] and found.get(key) == wanted[key]


class Hold:
    """Held while the app is in front, so that omamobile-nfc-open leaves the
    tags to it. A lock, not a flag file: the kernel drops it if we crash."""

    def __init__(self, directory=None):
        directory = directory or GLib.get_user_runtime_dir()
        self.path = os.path.join(directory, "omanfc.lock")
        self.fd = None

    def set(self, held):
        if held and self.fd is None:
            try:
                fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
            except OSError:
                return
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                return
            self.fd = fd
        elif not held and self.fd is not None:
            os.close(self.fd)
            self.fd = None


class Tags:
    """Follows neard and calls on_change() after every change."""

    def __init__(self, bus, on_change):
        self.bus = bus
        self.on_change = on_change
        self.objects = {}
        self.running = False
        self.denied = False
        self.active = False   # poll only while the app is in front
        self.wanted = False   # came to the front and saw no poll loop yet
        self.started = None   # the adapter whose poll loop we started
        self.missed = False   # neard wasn't there: it is about to start
        self.poll_timer = 0
        self.job = None       # the write under way
        for name, handler in (("InterfacesAdded", self._added), ("InterfacesRemoved", self._removed)):
            bus.signal_subscribe(NEARD, OBJECTS, name, None, None, Gio.DBusSignalFlags.NONE, handler)
        bus.signal_subscribe(NEARD, PROPERTIES, "PropertiesChanged", None, None,
                             Gio.DBusSignalFlags.NONE, self._properties)
        Gio.bus_watch_name_on_connection(bus, NEARD, Gio.BusNameWatcherFlags.NONE,
                                         self._appeared, self._vanished)

    # What is there

    def _first(self, interface):
        for path in sorted(self.objects):
            if interface in self.objects[path]:
                return path, self.objects[path][interface]
        return None, None

    def status(self):
        """"stopped", "denied", "missing", "off" or "ready"."""
        if self.denied:
            return "denied"
        if not self.running:
            return "stopped"
        _path, adapter = self._first(ADAPTER)
        if adapter is None:
            return "missing"
        return "ready" if adapter.get("Powered") else "off"

    def tag(self):
        """(path, properties) of the tag on the phone, or (None, None)."""
        return self._first(TAG)

    def records(self, tag_path):
        """Its records in order; record10 comes after record9."""
        found = [(len(path), path, interfaces[RECORD]) for path, interfaces in self.objects.items()
                 if RECORD in interfaces and path.startswith(tag_path + "/")]
        return [record for _length, _path, record in sorted(found, key=lambda item: item[:2])]

    # neard's signals

    def _appeared(self, _bus, _name, _owner):
        self.running = True
        if self.missed and not self.poll_timer:
            # omamobile-nfc-open goes first: a loop of ours would end with us.
            self.poll_timer = GLib.timeout_add_seconds(NEARD_START_SECONDS, self._poll_again)
        self.missed = False
        self.bus.call(NEARD, "/", OBJECTS, "GetManagedObjects", None, None,
                      Gio.DBusCallFlags.NO_AUTO_START, -1, None, self._listed)

    def _listed(self, bus, result):
        try:
            self.objects = bus.call_finish(result).unpack()[0]
            self.denied = False
        except GLib.Error as error:
            self.denied = "AccessDenied" in (Gio.DBusError.get_remote_error(error) or "")
        self._changed()

    def _vanished(self, _bus, _name):
        self.running = self.denied = False
        self.objects = {}
        self.started = None
        self.missed = True
        self._end_write("NFC stopped while writing. Read the tag to see what it holds.")
        self._changed()

    def _added(self, _bus, _sender, _path, _interface, _signal, parameters):
        path, interfaces = parameters.unpack()
        self.objects.setdefault(path, {}).update(interfaces)
        job = self.job
        if job and RECORD in interfaces and path.startswith(job["path"] + "/"):
            if job["old"]:
                pass  # still the first reading of the tag, not ours read back
            elif same_record(interfaces[RECORD], job["record"]):
                self._end_write(None)
        self._changed()

    def _removed(self, _bus, _sender, _path, _interface, _signal, parameters):
        path, interfaces = parameters.unpack()
        known = self.objects.get(path, {})
        for interface in interfaces:
            known.pop(interface, None)
        if not known:
            self.objects.pop(path, None)
        if self.job:
            self.job["old"].discard(path)
        if self.job and path == self.job["path"] and TAG in interfaces:
            self._end_write("The tag moved away too soon. Hold it still and try again.")
        self._changed()

    def _properties(self, _bus, _sender, path, _interface, _signal, parameters):
        interface, changed, _invalidated = parameters.unpack()
        if path in self.objects:
            self.objects[path].setdefault(interface, {}).update(changed)
            # neard also ends the loop for each tag it finds, but then says so
            # together with the new Mode, and starts it again (ConstantPoll).
            # Polling alone: someone stopped it, and it is no longer ours.
            if path == self.started and changed.get("Polling") is False and "Mode" not in changed:
                self.started = None
            self._changed()

    def _changed(self):
        self._poll()
        self.on_change()

    # Looking for tags

    def set_active(self, active):
        if active and not self.active:
            self.wanted = True
        self.active = active
        if active:
            self._poll()
        elif self.started and not self.job:
            path, self.started = self.started, None
            self._call(path, ADAPTER, "StopPollLoop")

    def _poll(self):
        """Start the poll loop if nobody has. omamobile-nfc-open normally
        does; this is for a phone where only neard runs. Once each time the
        app comes to the front: a loop that stops later was stopped on
        purpose, such as for a dark screen, and the window stays active then."""
        path, adapter = self._first(ADAPTER)
        if adapter and adapter.get("Polling"):
            self.wanted = False
        if not self.active or not self.wanted or self.poll_timer or self.status() != "ready" or self.tag()[0]:
            return
        self.poll_timer = GLib.timeout_add_seconds(POLL_RETRY_SECONDS, self._poll_again)

        def started(bus, result):
            try:
                bus.call_finish(result)
            except GLib.Error:
                return  # someone else was first, or it is tried again
            self.wanted = False
            if self.active:
                self.started = path
            else:  # the app left the front meanwhile
                self._call(path, ADAPTER, "StopPollLoop")
        self.bus.call(NEARD, path, ADAPTER, "StartPollLoop", GLib.Variant("(s)", ("Initiator",)),
                      None, Gio.DBusCallFlags.NO_AUTO_START, -1, None, started)

    def _poll_again(self):
        self.poll_timer = 0
        self._poll()
        return GLib.SOURCE_REMOVE

    def _call(self, path, interface, method):
        self.bus.call(NEARD, path, interface, method, None, None,
                      Gio.DBusCallFlags.NO_AUTO_START, -1, None, None)

    # Writing

    def write(self, path, record, done):
        """Write one record in place of what the tag holds. done(None) when it
        has been read back, or done(reason)."""
        if self.job:
            done("Another write is still under way.")
            return
        tag = self.objects.get(path, {}).get(TAG)
        if tag is None:
            done("The tag moved away too soon. Hold it still and try again.")
            return
        if tag.get("ReadOnly"):
            done("This tag is locked: it can't be changed.")
            return
        # neard withdraws the old records before it publishes the new ones.
        old = {p for p, o in self.objects.items() if RECORD in o and p.startswith(path + "/")}
        job = self.job = {"path": path, "record": record, "done": done, "timer": 0, "old": old}
        job["timer"] = GLib.timeout_add_seconds(CONFIRM_SECONDS, self._unconfirmed, job)
        values = {key: GLib.Variant("s", value) for key, value in record.items()}

        def answered(bus, result):
            try:
                bus.call_finish(result)  # only "started": see the top of this file
            except GLib.Error as error:
                if self.job is not job:
                    return
                name = Gio.DBusError.get_remote_error(error) or ""
                if name.endswith("PermissionDenied"):
                    self._end_write("This tag is locked: it can't be changed.")
                else:
                    self._end_write("The tag refused it. It may be too small, or not made for writing.")
        self.bus.call(NEARD, path, TAG, "Write", GLib.Variant("(a{sv})", (values,)), None,
                      Gio.DBusCallFlags.NO_AUTO_START, CONFIRM_SECONDS * 1000, None, answered)

    def _unconfirmed(self, job):
        if self.job is job:
            job["timer"] = 0
            self._end_write("The tag didn't read back what was written. Take it off, "
                            "put it back and check what it holds.")
        return GLib.SOURCE_REMOVE

    def _end_write(self, reason):
        job, self.job = self.job, None
        if job is None:
            return
        if job["timer"]:
            GLib.source_remove(job["timer"])
        job["done"](reason)
