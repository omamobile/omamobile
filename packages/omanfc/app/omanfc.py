#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""NFC Tags: see what a tag holds, and write a link or text to one."""
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import tags  # noqa: E402

APP_ID = "org.omamobile.NfcTags"
SETTLE_MS = 200  # a tag and its records arrive as separate signals
SUMMARY_RECORDS = 4  # listed in the "replace?" question, each cut to
SUMMARY_LENGTH = 60

# status: (title, text)
STATUS = {
    "stopped": ("NFC isn't running", "The NFC service (neard) is off on this phone."),
    "denied": ("No access to NFC", "This user isn't allowed to use the NFC service."),
    "missing": ("No NFC here", "No NFC chip was found."),
    "off": ("NFC is off", "Turn it on with the NFC tile in the quick settings."),
    "ready": ("Ready for a tag", "Hold a tag against the back of the phone."),
}
LINK_NAMES = {"http": "Web link", "https": "Web link", "tel": "Phone number",
              "mailto": "E-mail", "geo": "Place"}


def describe(record):
    """(title, text, link) of a record; link is None unless it may be opened."""
    kind = record.get("Type", "")
    uri = record.get("URI") or ""
    text = record.get("Representation") or ""
    if uri:
        title = LINK_NAMES.get(tags.scheme(uri), "Link")
        # The address first: the text is the tag's own, and may pose as another one.
        return title, f"{uri}\n{text}" if text else uri, uri if tags.openable(uri) else None
    if kind == "Text":
        return "Text", text, None
    if kind == "AAR":
        return "Android app", record.get("AndroidPackage") or "", None
    if kind == "MIME":
        mime = record.get("MIME") or "unknown type"
        return ("Wi-Fi login", "", None) if "wfa.wsc" in mime else ("Data", mime, None)
    return kind or "Unknown", "This app can't show this kind of record.", None


def summary(found):
    """What a tag holds, for the question: a line per record, whatever line
    breaks are in it, so that no record can push the others out of view."""
    lines = []
    for record in found[:SUMMARY_RECORDS]:
        title, text, _link = describe(record)
        text = " ".join(text.split())
        if len(text) > SUMMARY_LENGTH:
            text = text[:SUMMARY_LENGTH - 1] + "…"
        lines.append(f"{title}: {text}" if text else title)
    if len(found) > SUMMARY_RECORDS:
        lines.append(f"and {len(found) - SUMMARY_RECORDS} more")
    return "\n".join(lines)


class Window(Adw.ApplicationWindow):
    def __init__(self, app, bus):
        super().__init__(application=app, title="NFC Tags", default_width=400, default_height=720)
        self.set_size_request(300, 300)
        self.hold = tags.Hold()
        self.settle = 0
        self.pending = None   # the record waiting for a tag
        self.question = None  # the "replace?" dialog, and the tag it is about
        self.shown = None

        self.toasts = Adw.ToastOverlay()
        self.nav = Adw.NavigationView()
        self.toasts.set_child(self.nav)
        self.set_content(self.toasts)
        self.nav.add(self._read_page())
        self.write_page = self._write_page()
        self.wait_page = self._wait_page()

        self.tags = tags.Tags(bus, self._soon)
        self.connect("notify::is-active", self._focus)
        self.connect("close-request", self._close)
        self._refresh()

    # Pages

    def _read_page(self):
        write = Gtk.Button(label="Write", tooltip_text="Write a tag")
        write.connect("clicked", lambda _b: self.nav.push(self.write_page))
        header = Adw.HeaderBar()
        header.pack_end(write)
        self.status = Adw.StatusPage(icon_name=APP_ID)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18,
                            margin_bottom=18, margin_start=12, margin_end=12)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                    child=Adw.Clamp(maximum_size=600, child=self.list))
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.status, "status")
        self.stack.add_named(scroll, "tag")
        return self._page("NFC Tags", "read", header, self.stack)

    def _write_page(self):
        self.kind = Adw.ComboRow(title="What to write", model=Gtk.StringList.new(["Link", "Text"]))
        self.link = Adw.EntryRow(title="Link, such as example.org", input_purpose=Gtk.InputPurpose.URL)
        self.text = Adw.EntryRow(title="Text", visible=False)
        self.kind.connect("notify::selected", self._kind)
        for row in (self.link, self.text):
            row.connect("changed", lambda _r: self.problem.set_visible(False))
            row.connect("entry-activated", self._compose)
        group = Adw.PreferencesGroup(description="This replaces everything the tag holds.")
        for row in (self.kind, self.link, self.text):
            group.add(row)
        self.problem = Gtk.Label(wrap=True, xalign=0, visible=False, css_classes=["error"])
        button = Gtk.Button(label="Write to a tag", halign=Gtk.Align.CENTER,
                            css_classes=["suggested-action", "pill"])
        button.connect("clicked", self._compose)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18,
                      margin_bottom=18, margin_start=12, margin_end=12)
        for child in (group, self.problem, button):
            box.append(child)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                    child=Adw.Clamp(maximum_size=600, child=box))
        return self._page("Write a tag", "write", Adw.HeaderBar(), scroll)

    def _wait_page(self):
        self.wait = Adw.StatusPage(icon_name=APP_ID)
        page = self._page("Write a tag", "wait", Adw.HeaderBar(), self.wait)
        page.connect("hidden", self._forget)
        return page

    @staticmethod
    def _page(title, name, header, child):
        view = Adw.ToolbarView(content=child)
        view.add_top_bar(header)
        return Adw.NavigationPage(title=title, tag=name, child=view)

    # The tag on the phone

    def _focus(self, *_args):
        # A write goes on if the app loses the front for a moment.
        active = self.is_active() or self.tags.job is not None
        self.hold.set(active)
        self.tags.set_active(active)

    def _soon(self):
        if not self.settle:
            self.settle = GLib.timeout_add(SETTLE_MS, self._settled)

    def _settled(self):
        self.settle = 0
        self._refresh()
        return GLib.SOURCE_REMOVE

    def _refresh(self):
        state = self.tags.status()
        title, text = STATUS[state]
        self.status.set_title(title)
        self.status.set_description(text)
        path, tag = self.tags.tag()
        found = self.tags.records(path) if path else []
        # What was read stays on the screen after the tag is taken away.
        if path and (path, tag, found) != self.shown:
            self.shown = (path, tag, found)
            self._show(tag, found)
        self.stack.set_visible_child_name("tag" if self.shown and state == "ready" else "status")
        if self.question and self.question[1] != path:
            dialog, self.question = self.question[0], None
            dialog.force_close()
        if self.pending and not self.tags.job and not self.question:
            if state != "ready":
                self._waiting(title, text)
            elif path:
                self._ask(path, tag, found)
            else:
                self._waiting("Hold a tag to the phone", "Keep it against the back until it's done.")

    def _show(self, tag, found):
        while child := self.list.get_first_child():
            self.list.remove(child)
        locked = " · locked" if tag.get("ReadOnly") else ""
        about = Adw.PreferencesGroup(title=f"NFC tag · {tag.get('Type', 'unknown type')}{locked}")
        if not found:
            about.add(Adw.ActionRow(title="Nothing to show",
                                    subtitle="It is empty, or a card that doesn't share what it holds."))
        self.list.append(about)
        for record in found:
            self.list.append(self._record(*describe(record)))

    def _record(self, title, text, link):
        group = Adw.PreferencesGroup(title=title)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12,
                      margin_bottom=12, margin_start=12, margin_end=12)
        # set_text, never markup: this comes from the tag.
        label = Gtk.Label(wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, xalign=0, selectable=False)
        label.set_text(text or "This app can't use this yet.")
        box.append(label)
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.END)
        if link:
            button = Gtk.Button(label="Open", css_classes=["suggested-action"])
            button.connect("clicked", self._open, link)
            buttons.append(button)
        if text:
            button = Gtk.Button(label="Copy")
            button.connect("clicked", self._copy, link or text)
            buttons.prepend(button)
            box.append(buttons)
        group.add(Gtk.ListBoxRow(child=box, activatable=False, css_classes=["card"]))
        return group

    def _open(self, _button, link):
        def opened(launcher, result):
            try:
                launcher.launch_finish(result)
            except GLib.Error:
                self._toast("No app opened this link")
        Gtk.UriLauncher.new(link).launch(self, None, opened)

    def _copy(self, _button, text):
        self.get_clipboard().set(text)
        self._toast("Copied")

    def _toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text, timeout=3))

    # Writing

    def _kind(self, *_args):
        self.link.set_visible(self.kind.get_selected() == 0)
        self.text.set_visible(self.kind.get_selected() == 1)
        self.problem.set_visible(False)

    def _compose(self, *_args):
        try:
            if self.kind.get_selected() == 0:
                record = tags.link_record(self.link.get_text())
            else:
                record = tags.text_record(self.text.get_text())
        except ValueError as error:
            self.problem.set_text(str(error))
            self.problem.set_visible(True)
            return
        self.pending = record
        self.nav.push(self.wait_page)
        self._refresh()

    def _waiting(self, title, text, working=False):
        self.wait.set_title(title)
        self.wait.set_description(text)
        self.wait.set_child(Adw.Spinner(height_request=48) if working else None)

    def _ask(self, path, tag, found):
        """Always, also for an empty tag. neard formats one without NFC data
        before it writes, and on Type 2 chips that block is written for good.
        A transit ticket looks just like that, and nothing here can tell."""
        if tag.get("ReadOnly"):
            self._waiting("This tag is locked", "It can't be changed. Try another one.")
            return
        self._waiting("Tag found", "Keep it against the back of the phone.")
        heading = "Replace what's on this tag?" if found else "Write to this tag?"
        body = summary(found) if found else \
            ("It looks empty. Writing may set it up as an NFC tag first, which can't be undone. "
             "Bank cards, transit tickets, door cards and game figures look empty too: "
             "never write to those.")
        if not found and tags.long_for_blank(self.pending):
            body += ("\n\nThis is long for a blank tag: it may be refused, "
                     "with the tag already changed for good.")
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("write", "Replace" if found else "Write")
        dialog.set_response_appearance("write", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_close_response("cancel")
        dialog.connect("response", self._answered, path)
        self.question = (dialog, path)
        dialog.present(self)

    def _answered(self, _dialog, response, path):
        if not self.question:
            return  # the tag was taken away: _refresh closed it and waits again
        self.question = None
        if response != "write":
            self.nav.pop_to_tag("write")
            return
        self._waiting("Writing", "Don't move the tag.", working=True)
        self.tags.write(path, self.pending, self._written)

    def _written(self, problem):
        self.pending = None  # at once: the tag is still there, and must not be asked about again
        self._focus()
        if problem:
            self._waiting("Not written", problem)
        else:
            self.nav.pop_to_tag("read")
            self._toast("Written, and read back")

    def _forget(self, _page):
        self.pending = None

    def _close(self, _window):
        self.hold.set(False)
        self.tags.set_active(False)
        return False


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window = None

    def do_activate(self):
        if not self.window:
            # The tests run a stand-in neard on the session bus.
            kind = Gio.BusType.SESSION if os.environ.get("OMANFC_TEST_BUS") else Gio.BusType.SYSTEM
            self.window = Window(self, Gio.bus_get_sync(kind, None))
        self.window.present()


if __name__ == "__main__":
    GLib.set_prgname(APP_ID)
    sys.exit(App().run(sys.argv))
