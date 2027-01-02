# SPDX-License-Identifier: MIT
# omamobile-nfc-open's app_has_tags(): the NFC Tags app's lock, held, free,
# missing, and files the user could put in its place.
import fcntl, importlib.machinery, importlib.util, os, pwd, sys, tempfile, types
sys.dont_write_bytecode = True  # never a __pycache__ next to bin/omamobile-nfc-open

gi = types.ModuleType("gi"); gi.require_version = lambda *a: None
repo = types.ModuleType("gi.repository"); repo.Gio = repo.GLib = types.SimpleNamespace()
sys.modules.update({"gi": gi, "gi.repository": repo})
loader = importlib.machinery.SourceFileLoader("nfc_open", os.path.join(os.path.dirname(__file__), "..", "bin", "omamobile-nfc-open"))
nfc = importlib.util.module_from_spec(importlib.util.spec_from_loader("nfc_open", loader)); loader.exec_module(nfc)

fails = 0
def case(name, got, want):
    global fails
    print(("ok" if got == want else "not ok") + f" - {name}")
    fails += got != want

me = pwd.getpwuid(os.getuid()).pw_name
with tempfile.TemporaryDirectory() as run:
    home = f"{run}/{os.getuid()}"; lock = f"{home}/omanfc.lock"
    case("no runtime directory", nfc.app_has_tags(me, run), False)
    os.mkdir(home)
    case("the app never ran", nfc.app_has_tags(me, run), False)
    app = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    case("the app is not in front", nfc.app_has_tags(me, run), False)
    fcntl.flock(app, fcntl.LOCK_EX)
    case("the app is in front", nfc.app_has_tags(me, run), True)
    os.rename(lock, f"{home}/real"); os.symlink("real", lock)
    case("a symlink to a held lock", nfc.app_has_tags(me, run), False)
    os.unlink(lock); os.rename(f"{home}/real", lock); os.close(app)
    case("the app is gone", nfc.app_has_tags(me, run), False)
    os.unlink(lock); os.mkfifo(lock)
    case("a FIFO", nfc.app_has_tags(me, run), False)
    case("no such user", nfc.app_has_tags("no-such-user-here", run), False)
sys.exit(1 if fails else 0)
