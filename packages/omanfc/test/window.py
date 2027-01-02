# SPDX-License-Identifier: MIT
# The app's own window against the stand-in neard, on a Broadway display (no
# screen, no phone).
import os, sys
sys.dont_write_bytecode = True
here = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, here)
from fake_neard import FakeNeard, TAG
sys.path.insert(0, os.path.join(here, "..", "app"))
import omanfc
from gi.repository import Gio, GLib, Gtk

fails = 0
def case(name, got, want=True):
    global fails
    print(("ok" if got == want else "not ok") + f" - {name}" + ("" if got == want else f": {got!r}, not {want!r}"))
    fails += got != want

loop = GLib.MainContext.default()
def until(condition, seconds=4):
    end = GLib.get_monotonic_time() + int(seconds * 1e6)
    while not condition() and GLib.get_monotonic_time() < end:
        loop.iteration(False) or GLib.usleep(2000)
    return bool(condition())
def wait(seconds):
    until(lambda: False, seconds)

def words(widget):
    """Every text under a widget that is shown."""
    found = [widget.get_text()] if isinstance(widget, Gtk.Label) and widget.get_mapped() else []
    child = widget.get_first_child()
    while child:
        found += words(child); child = child.get_next_sibling()
    return found
def shows(text):
    return any(text in line for line in words(window))
def press(label, root=None):
    def find(widget):
        if isinstance(widget, Gtk.Button) and widget.get_mapped() and label in words(widget):
            return widget
        child = widget.get_first_child()
        while child:
            hit = find(child)
            if hit: return hit
            child = child.get_next_sibling()
    button = find(root or window)
    if button: button.emit("clicked")
    return bool(button)

def answer(label):
    """Answer the question, once it is really on the screen."""
    return until(lambda: window.question and label in words(window.question[0])) and press(label, window.question[0])

# A tag's own words can't hide the address, or the other records.
bait = {"Type": "SmartPoster", "URI": "https://evil.example/x", "Representation": "https://bank.example" + "\n" * 40}
case("the address comes before a tag's title", omanfc.describe(bait)[1].split("\n")[0], "https://evil.example/x")
case("and is what Open uses", omanfc.describe(bait)[2], "https://evil.example/x")
wifi = {"Type": "MIME", "MIME": "application/vnd.wfa.wsc"}
note = {"Type": "Text", "Representation": "a\n\n\nb " + "x" * 100}
case("the question has a line for each record", omanfc.summary([wifi, bait, note]).split("\n"),
     ["Wi-Fi login", "Web link: https://evil.example/x https://bank.example", "Text: a b " + "x" * 55 + "…"])
case("and counts the rest", omanfc.summary([note] * 7).split("\n")[4:], ["and 3 more"])

os.environ["OMANFC_TEST_BUS"] = "1"
address = os.environ["DBUS_SESSION_BUS_ADDRESS"]
flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
neard = FakeNeard(Gio.DBusConnection.new_for_address_sync(address, flags, None, None))
app = omanfc.App(); app.register(None); app.activate()
window = app.window
window.set_default_size(360, 740)
Gtk.IconTheme.get_for_display(window.get_display()).add_search_path(os.path.join(here, ".."))
window._focus = lambda *a: None  # Broadway has no browser attached, so no focus

case("says when NFC isn't running", until(lambda: shows("NFC isn't running")))
neard.own()
case("then waits for a tag", until(lambda: shows("Ready for a tag")))
markup = "<b>&amp; not markup</b>"
neard.tap([{"Type": "URI", "URI": "https://example.org/menu"}, {"Type": "Text", "Representation": markup},
           {"Type": "MIME", "MIME": "application/vnd.wfa.wsc"}, {"Type": "URI", "URI": "file:///etc/passwd"}])
case("shows a link", until(lambda: shows("https://example.org/menu")))
case("shows text as it is, never as markup", shows(markup))
case("names a Wi-Fi login", shows("Wi-Fi login"))
case("one Open button: not for file:", sum(line == "Open" for line in words(window)), 1)
neard.lift(); wait(0.5)
case("keeps showing it when the tag is gone", shows("https://example.org/menu"))

case("opens the write page", press("Write") and until(lambda: shows("Write to a tag")))
wait(0.4); press("Write to a tag")
case("asks for a link first", until(lambda: shows("Type a link first")))
window.link.set_text("example.org/hello")
press("Write to a tag")
case("waits for a tag", until(lambda: shows("Hold a tag to the phone")))
neard.tap([wifi, {"Type": "Text", "Representation": "the old text"}])
case("asks before it replaces, and lists every record",
     until(lambda: shows("Replace what's on this tag?")) and shows("Wi-Fi login") and shows("the old text"))
case("nothing is written before the answer", "Write" in neard.calls, False)
neard.lift()
case("tag taken away: the question goes, it waits again", until(lambda: window.question is None and shows("Hold a tag to the phone")))
wait(0.5)
neard.tap([])
case("an empty tag gets the warning about cards", until(lambda: shows("can't be undone")))
case("a short link gets none about its length", shows("long for a blank tag"), False)
case("answers", answer("Write"))
case("back at the first page, with what the tag now holds",
     until(lambda: window.nav.get_visible_page().get_tag() == "read" and shows("https://example.org/hello")))
case("it wrote the link", neard.written, {"Type": "URI", "URI": "https://example.org/hello"})
case("nothing is left waiting", (window.pending, window.tags.job, window.question), (None, None, None))

omanfc.tags.CONFIRM_SECONDS = 1
wait(0.5); press("Write"); wait(0.5)
window.kind.set_selected(1); window.text.set_text("hello"); neard.mode = "silent"; neard.calls.clear(); press("Write to a tag")
case("a tag already there is asked about at once", answer("Replace"))
case("a write that failed is never called written", until(lambda: shows("Not written")))
wait(0.7)
case("and isn't tried again by itself", neard.calls.count("Write"), 1)
window.nav.pop_to_tag("read"); wait(0.5)
neard.lift(); neard.tap([], read_only=True); wait(0.4)
press("Write"); wait(0.5); press("Write to a tag")
case("a locked tag can't be written", until(lambda: shows("This tag is locked"))); wait(0.3)
case("and isn't tried", neard.calls.count("Write"), 1)
window.nav.pop_to_tag("read"); wait(0.5); neard.lift(); wait(0.3)
press("Write"); wait(0.5); window.text.set_text("y" * 60); press("Write to a tag"); wait(0.3); neard.tap([])
case("a long text on an empty tag gets one", until(lambda: shows("long for a blank tag")))
case("and still nothing is written", neard.calls.count("Write"), 1)
answer("Cancel"); wait(0.3)
neard.stop()
case("neard stops", until(lambda: shows("NFC isn't running")))
window.close()
sys.exit(1 if fails else 0)
