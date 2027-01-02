# SPDX-License-Identifier: MIT
# app/tags.py against the stand-in neard, on a private session bus.
import os, sys, tempfile
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.realpath(__file__))
from gi.repository import Gio, GLib
sys.path.insert(0, here)
from fake_neard import FakeNeard, ADAPTER, TAG
sys.path.insert(0, os.path.join(here, "..", "app"))
import tags

fails = 0
def case(name, got, want=True):
    global fails
    print(("ok" if got == want else "not ok") + f" - {name}" + ("" if got == want else f": {got!r}, not {want!r}"))
    fails += got != want

loop = GLib.MainContext.default()
def until(condition, seconds=3):
    end = GLib.get_monotonic_time() + int(seconds * 1e6)
    while not condition() and GLib.get_monotonic_time() < end:
        loop.iteration(False) or GLib.usleep(2000)
    return bool(condition())

def reason(function, value):
    try:
        return function(value)["Type"]
    except ValueError:
        return "refused"

# What may be written
for typed, want in (("example.org", "https://example.org"), (" https://example.org/a?b=c ", "https://example.org/a?b=c"),
                    ("example.org:8080/x", "https://example.org:8080/x"), ("tel:5550100", "tel:5550100")):
    case(f"link {typed.strip()}", tags.link_record(typed)["URI"], want)
for typed in ("", "  ", "two words.org", "ftp://example.org", "file:///etc/passwd", "https://", "http:x", "tel:", "\u00e9.org",
              "a\nb.org", "a" * 900):
    case(f"no link from {typed[:20]!r}", reason(tags.link_record, typed), "refused")
case("text keeps its spaces and accents", tags.text_record(" é \n")["Representation"], " é \n")
for typed in ("", " \n", "a\0b", "é" * 401):
    case(f"no text from {typed[:8]!r}", reason(tags.text_record, typed), "refused")

# neard sets a blank tag up before it finds a record too long for it
for record, want in ((tags.link_record("example.org"), False), (tags.link_record("https://" + "a" * 38), False),
                     (tags.link_record("https://" + "a" * 39), True), (tags.link_record("geo:" + "1" * 38), True),
                     (tags.text_record("a" * 38), False), (tags.text_record("a" * 39), True), (tags.text_record("é" * 20), True)):
    case(f"{str(list(record.values())[-1])[:14]!r}... is {'long' if want else 'fine'} for a blank tag", tags.long_for_blank(record), want)

# What a tag may open
for uri, want in (("https://example.org", True), ("TEL:5550100", True), ("file:///etc/passwd", False), ("javascript:x", False),
                  ("https://example.org/\nx", False), ("https://a b", False), ("example.org", False)):
    case(f"{uri!r} {'opens' if want else 'is only shown'}", tags.openable(uri), want)

# The lock omamobile-nfc-open looks at
with tempfile.TemporaryDirectory() as run:
    first, second = tags.Hold(run), tags.Hold(run)
    first.set(True); second.set(True)
    case("one holder at a time", (first.fd is not None, second.fd), (True, None))
    first.set(False); second.set(True)
    case("let go when not in front", second.fd is not None)
    second.set(False)

# neard, from missing to a tag
address = os.environ["DBUS_SESSION_BUS_ADDRESS"]
flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
bus, theirs = (Gio.DBusConnection.new_for_address_sync(address, flags, None, None) for _ in range(2))
changes = []
tags.POLL_RETRY_SECONDS = tags.NEARD_START_SECONDS = 1
app = tags.Tags(bus, lambda: changes.append(1))
until(lambda: changes)
case("no neard", app.status(), "stopped")
neard = FakeNeard(theirs); neard.own()
case("neard starts", until(lambda: app.status() == "ready"))
case("in the background it doesn't look for tags", "StartPollLoop" in neard.calls, False)
app.set_active(True)
case("in front it does", until(lambda: "StartPollLoop" in neard.calls))
neard.property(ADAPTER, "org.neard.Adapter", Powered=False)
case("switched off", until(lambda: app.status() == "off"))
neard.property(ADAPTER, "org.neard.Adapter", Powered=True)
until(lambda: app.status() == "ready")

# Who polls. "service" stands for omamobile-nfc-open: a connection of its own.
service = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
def polling():
    return app.objects.get(ADAPTER, {}).get("org.neard.Adapter", {}).get("Polling")
def serve(method):
    service.call(NEARD, ADAPTER, "org.neard.Adapter", method,
                 GLib.Variant("(s)", ("Initiator",)) if method == "StartPollLoop" else None, None, 0, -1, None, None)
    until(lambda: polling() is (method == "StartPollLoop"))
def settle():  # longer than a retry
    until(lambda: False, 1.3)
NEARD = "org.neard"
until(lambda: polling() and app.started); settle()
neard.tap([]); until(lambda: app.tag()[0]); neard.lift(); until(lambda: polling() and not app.tag()[0])
neard.calls.clear(); app.set_active(False)
case("its own loop ends with it, also after a tag", until(lambda: polling() is False) and neard.calls, ["StopPollLoop"])
app.set_active(True); until(lambda: polling() and app.started); settle()
neard.calls.clear(); serve("StopPollLoop"); app.set_active(True); settle()
case("stopped by the service: it isn't started again", neard.calls, ["StopPollLoop"])
serve("StartPollLoop"); neard.calls.clear(); app.set_active(False); settle()
case("the service's loop goes on when the app leaves", (neard.calls, polling()), ([], True))
serve("StopPollLoop"); neard.calls.clear(); app.set_active(True)
case("back in front, it looks for tags again", until(lambda: polling() and app.started) and neard.calls, ["StartPollLoop"])
neard.stop(); until(lambda: app.status() == "stopped"); app.set_active(False); app.set_active(True); settle()
neard.objects[ADAPTER]["org.neard.Adapter"]["Polling"] = False; neard.calls.clear(); neard.own()
until(lambda: app.status() == "ready"); until(lambda: False, 0.3)
case("neard starts under the app: the service goes first", "StartPollLoop" in neard.calls, False)
case("and without a service the app does it", until(lambda: "StartPollLoop" in neard.calls))
until(lambda: app.started)

old = [{"Type": "Text", "Representation": f"n{i}"} for i in range(12)]
neard.tap(old)
case("a tag and its records, in order", until(lambda: app.tag()[0] and app.records(TAG) == old))

LINK = {"Type": "URI", "URI": "https://example.org"}
def write(mode, record=LINK, path=TAG, seconds=3):
    neard.mode, got = mode, []
    app.write(path, record, got.append)
    until(lambda: got, seconds)
    return got[0] if got else "no answer"

case("a write that worked", write("good"), None)
case("and the tag holds it", until(lambda: app.records(TAG) == [LINK]))
tags.CONFIRM_SECONDS = 1
case("neard says yes but the write failed", "didn't read back" in (write("silent") or ""))
case("neard says yes but something else is there", "didn't read back" in (write("garbled") or ""))
case("too small", "refused" in (write("refuse") or ""))
case("the next write works again", write("good", tags.text_record("é ok")), None)
case("the tag leaves during the write", "moved away" in (write("gone") or ""))
case("no tag", "moved away" in (write("good") or ""))
neard.tap([LINK], read_only=True)
until(lambda: app.tag()[0] and app.records(TAG))
neard.calls.clear()
case("a locked tag", "locked" in (write("good") or ""))
case("isn't even tried", "Write" in neard.calls, False)
neard.lift(); neard.tap([LINK])
until(lambda: app.tag()[0] and not app.tag()[1]["ReadOnly"] and app.records(TAG))
neard.mode, late = "silent", []
app.write(TAG, LINK, late.append)
neard.add(f"{TAG}/record1", "org.neard.Record", LINK)
until(lambda: late, 0.04)
case("a late first reading isn't the write read back", late, [])
until(lambda: late)
neard.lift(); neard.tap([LINK])
until(lambda: app.tag()[0] and app.records(TAG))
tags.CONFIRM_SECONDS = 5
neard.mode, got = "silent", []
app.write(TAG, LINK, got.append); app.write(TAG, LINK, got.append)
case("one write at a time", "under way" in got[0])
neard.stop()
case("neard stops during a write", until(lambda: len(got) == 2) and "stopped" in got[1])
case("and nothing is left over", (app.status(), app.objects, app.job), ("stopped", {}, None))
sys.exit(1 if fails else 0)
