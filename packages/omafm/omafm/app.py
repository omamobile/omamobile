# SPDX-License-Identifier: GPL-2.0-only
"""FM Radio: the app. Talks to omafmd; needs no special rights."""
import argparse
import json
import math
import os
import socket
import sys
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GLibUnix, Gtk  # noqa: E402

from .audio import Player  # noqa: E402
from .calls import Calls  # noqa: E402

APP_ID = "org.omamobile.Radio"
SOCKET = "/run/omafm/socket"
CSS = """
.freq { font-size: 64px; font-weight: 300; font-feature-settings: "tnum"; }
.play { min-width: 72px; min-height: 72px; }
.step { min-width: 52px; min-height: 52px; }
"""


def mhz(khz):
    return f"{khz / 1000:.1f}"


class Saved:
    """Favourites and the last station."""
    def __init__(self, path=None):
        base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
        self.path = Path(path or Path(base) / "omafm/state.json")
        self.khz, self.favourites = 0, {}
        try:
            data = json.loads(self.path.read_text())
            self.khz = int(data.get("khz", 0))
            self.favourites = {int(k): str(v)[:64] for k, v in data.get("favourites", {}).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"khz": self.khz, "favourites": self.favourites}))
        tmp.replace(self.path)


class Link:
    """JSON lines to and from omafmd."""
    def __init__(self, path, state, lost):
        self.path, self.state, self.lost = path, state, lost
        self.sock, self.watch, self.buf = None, 0, b""

    def connect(self):
        if self.sock:
            return True
        s = socket.socket(socket.AF_UNIX)
        try:
            s.settimeout(5)
            s.connect(self.path)
        except OSError:
            s.close()
            return False
        self.sock, self.buf = s, b""
        self.watch = GLibUnix.fd_add_full(GLib.PRIORITY_DEFAULT, s.fileno(),
                                          GLib.IOCondition.IN | GLib.IOCondition.HUP, self.ready)
        return True

    def ready(self, *_):
        try:
            data = self.sock.recv(65536)
        except OSError:
            data = b""
        if not data:
            self.watch = 0
            self.close()
            self.lost()
            return False
        *lines, self.buf = (self.buf + data).split(b"\n")
        if lines:
            self.state(json.loads(lines[-1]))
        return True

    def say(self, cmd, **more):
        if not self.connect():
            self.lost()
            return
        try:
            self.sock.sendall(json.dumps({"cmd": cmd, **more}).encode() + b"\n")
        except OSError:
            self.close()
            self.lost()

    def close(self):
        if self.watch:
            GLib.source_remove(self.watch)
            self.watch = 0
        if self.sock:
            self.sock.close()
            self.sock = None


class Window(Adw.ApplicationWindow):
    def __init__(self, app, path, player, saved):
        super().__init__(application=app, title="FM Radio", default_width=360, default_height=720)
        self.player, self.saved = player, saved
        self.now, self.wanted, self.shown, self.sound = {}, False, None, ""
        self.inhibit_fd = -1
        self.link = Link(path, self.update, self.lost)
        self.note = ""
        self.calls = Calls(self.call_started)

        def button(icon, tip, act, *css):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER,
                           css_classes=["circular", *css])
            b.update_property([Gtk.AccessibleProperty.LABEL], [tip])
            b.connect("clicked", lambda *_: act())
            return b

        def label(*css, **kw):
            return Gtk.Label(css_classes=list(css), justify=Gtk.Justification.CENTER, wrap=True, **kw)

        self.banner = Adw.Banner()
        self.name = label("title-2")
        self.freq = label("freq")
        self.text = label("dim-label", lines=3, ellipsize=3)
        self.signal = Gtk.LevelBar(min_value=0, max_value=1, width_request=140, halign=Gtk.Align.CENTER)
        self.signal.update_property([Gtk.AccessibleProperty.LABEL], ["Signal"])
        self.info = label("caption", "dim-label")
        self.play = button("media-playback-start-symbolic", "Turn on", self.toggle, "play", "suggested-action")
        self.controls = [
            button("media-skip-backward-symbolic", "Previous station", lambda: self.seek(False), "step"),
            button("go-previous-symbolic", "Down one step", lambda: self.step(-1), "step"),
            button("go-next-symbolic", "Up one step", lambda: self.step(1), "step"),
            button("media-skip-forward-symbolic", "Next station", lambda: self.seek(True), "step")]
        row = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        for w in (*self.controls[:2], self.play, *self.controls[2:]):
            row.append(w)

        self.star = button("non-starred-symbolic", "Add to favourites", self.favourite, "flat")
        self.scan = button("view-refresh-symbolic", "Find stations", self.find, "flat")
        header = Adw.HeaderBar()
        header.pack_start(self.scan)
        header.pack_end(self.star)

        self.list = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        self.list.connect("row-activated", lambda _, r: self.tune(r.khz))
        self.empty = label("dim-label", label="Tap the round arrow at the top left to find stations.")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=24,
                      margin_start=16, margin_end=16)
        for w in (self.name, self.freq, self.text, self.signal, self.info, row, self.empty, self.list):
            box.append(w)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
            child=Adw.Clamp(maximum_size=480, child=box)))
        view.add_top_bar(header)
        view.add_top_bar(self.banner)
        self.set_content(view)
        self.connect("close-request", self.closing)
        self.restarts = 0
        GLib.timeout_add_seconds(2, self.check)
        if self.link.connect():
            self.link.say("status")
        else:
            self.lost()

    # -- phone calls come first
    def call_started(self):
        if not self.wanted and not self.now.get("on"):
            return
        self.note = "Stopped for a phone call."
        self.wanted = False
        self.silence()
        self.link.say("off")

    def may_start(self):
        if self.calls.active():
            self.note = "Not during a phone call."
            self.update(self.now)
            return False
        self.note = ""
        return True

    # -- actions
    def toggle(self):
        if self.now.get("on"):
            self.wanted = False
            self.silence()
            self.link.say("off")
        elif self.may_start():
            self.wanted = True
            self.link.say("on")
            self.link.say("tune", khz=self.saved.khz or self.now.get("low", 87500))

    def tune(self, khz):
        self.saved.khz = khz
        if self.now.get("on"):
            self.link.say("tune", khz=khz)
        else:
            self.toggle()

    def step(self, way):
        n, size = self.now, self.now["step"]
        # US stations sit on odd tenths: 87.9, 88.1 ... 107.9
        first = n["low"] + (400 if size == 200 else 0)
        last = first + (n["high"] - first) // size * size
        place = (n["khz"] - first) / size
        khz = first + size * (math.floor(place) + 1 if way > 0 else math.ceil(place) - 1)
        khz = first if khz > last else last if khz < first else khz
        self.tune(khz)

    def seek(self, up):
        self.link.say("seek", up=up)

    def find(self):
        if self.now.get("scanning"):
            self.link.say("stop")
        else:
            if not self.now.get("on"):
                if not self.may_start():
                    return
                self.wanted = True
                self.link.say("on")
            self.link.say("scan")

    def favourite(self):
        khz = self.now.get("khz")
        if khz in self.saved.favourites:
            del self.saved.favourites[khz]
        elif khz:
            self.saved.favourites[khz] = self.now.get("name", "")
        self.store()
        self.update(self.now)

    def store(self):
        try:
            self.saved.save()
        except OSError as err:
            print(f"favourites not saved: {err}", file=sys.stderr)

    # -- sound
    def listen(self):
        self.sound = self.player.start()
        if self.inhibit_fd < 0:
            # Playing with the screen off needs the phone to stay awake.
            try:
                bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
                out, fds = bus.call_with_unix_fd_list_sync(
                    "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager",
                    "Inhibit", GLib.Variant("(ssss)", ("sleep", "FM Radio", "Playing", "block")),
                    GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, 2000, None, None)
                self.inhibit_fd = fds.get(out.unpack()[0])
            except GLib.Error as err:
                print(f"no sleep lock: {err.message}", file=sys.stderr)

    def silence(self):
        self.player.stop()
        if self.inhibit_fd >= 0:
            os.close(self.inhibit_fd)
            self.inhibit_fd = -1

    def check(self):
        """Every 2 s: come back after a lost service or a dead sound program."""
        if not self.link.sock:
            if self.link.connect():
                if self.wanted and self.may_start():
                    self.link.say("on")
                    self.link.say("tune", khz=self.saved.khz or 87500)
                else:
                    self.link.say("status")
        elif self.now.get("on") and self.wanted:
            if self.player.alive():
                self.restarts = 0
            elif self.restarts < 3:
                self.restarts += 1
                self.listen()
                self.update(self.now)
            elif not self.sound:
                self.silence()
                self.sound = "The sound stopped. Turn the radio off and on to try again."
                self.update(self.now)
        return True

    # -- state
    def lost(self):
        self.silence()
        self.update({"error": "Reconnecting to the radio…" if self.wanted else "The radio service is not running."})

    def update(self, now):
        self.now = now
        on = bool(now.get("on"))
        if on and self.wanted and not self.restarts and not self.player.alive() and not self.sound:
            self.restarts = 1
            self.listen()
        if not on:
            self.silence()
            self.sound = ""
            self.restarts = 0
        khz = now.get("khz") or 0
        busy = now.get("seeking") or now.get("scanning")
        if on and khz and not busy and khz != self.saved.khz:
            self.saved.khz = khz
            self.store()
        name = now.get("name") or self.saved.favourites.get(khz, "")
        if khz in self.saved.favourites and now.get("name") and self.saved.favourites[khz] != name:
            self.saved.favourites[khz] = name
            self.store()

        shown = khz or self.saved.khz
        self.freq.set_label(mhz(shown) if shown else "–")
        self.name.set_label(name if on else "Radio off")
        self.text.set_label(now.get("text", ""))
        rssi = now.get("rssi")
        self.signal.set_visible(on)
        self.signal.set_value(min(1, max(0, ((rssi if rssi is not None else -115) + 110) / 60)))
        self.info.set_label("Looking for stations…" if now.get("scanning") else "Seeking…" if busy else
                            "MHz · Stereo" if now.get("stereo") else "MHz")
        self.play.set_icon_name("media-playback-stop-symbolic" if on else "media-playback-start-symbolic")
        tip = "Turn off" if on else "Turn on"
        self.play.set_tooltip_text(tip)
        self.play.update_property([Gtk.AccessibleProperty.LABEL], [tip])
        for b in self.controls:
            b.set_sensitive(on and not now.get("scanning"))
        self.play.set_sensitive("low" in now)
        self.scan.set_sensitive("low" in now)
        self.scan.set_icon_name("process-stop-symbolic" if now.get("scanning") else "view-refresh-symbolic")
        self.star.set_sensitive(on and bool(khz) and not busy)
        fav = khz in self.saved.favourites
        self.star.set_icon_name("starred-symbolic" if fav else "non-starred-symbolic")
        self.star.set_tooltip_text("Remove from favourites" if fav else "Add to favourites")

        note = now.get("error") or self.note or (on and self.sound) or (
            "Plug in headphones: their cable is the antenna." if now.get("headphones") is False else "")
        self.banner.set_title(note or "")
        self.banner.set_revealed(bool(note))
        self.fill(now.get("stations", []), khz if on else 0)

    def fill(self, found, khz):
        rows = [(k, n or f"{mhz(k)} MHz", True) for k, n in sorted(self.saved.favourites.items())]
        rows += [(s["khz"], f"{mhz(s['khz'])} MHz", False) for s in found
                 if s["khz"] not in self.saved.favourites]
        if (rows, khz) == self.shown:
            return
        self.shown = (rows, khz)
        self.list.remove_all()
        for k, title, fav in rows:
            sub = f"{mhz(k)} MHz" if not title.endswith(" MHz") else ""
            row = Adw.ActionRow(title=GLib.markup_escape_text(title), subtitle=sub, activatable=True)
            row.khz = k
            if fav:
                row.add_prefix(Gtk.Image(icon_name="starred-symbolic"))
            if k == khz:
                row.add_suffix(Gtk.Image(icon_name="audio-volume-high-symbolic"))
            self.list.append(row)
        self.list.set_visible(bool(rows))
        self.empty.set_visible(not rows)

    def closing(self, *_):
        self.silence()
        self.link.close()
        return False


def main():
    parser = argparse.ArgumentParser(prog="omafm")
    parser.add_argument("--socket", default=SOCKET)
    args = parser.parse_args()
    app = Adw.Application(application_id=APP_ID)
    player = Player()

    def activate(app):
        win = app.get_active_window()
        if not win:
            css = Gtk.CssProvider()
            css.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, 600)
            win = Window(app, args.socket, player, Saved())
        win.present()
    app.connect("activate", activate)
    try:
        return app.run([])
    finally:
        player.stop()


if __name__ == "__main__":
    sys.exit(main())
