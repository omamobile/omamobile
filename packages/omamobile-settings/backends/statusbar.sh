#!/bin/bash
# SPDX-License-Identifier: MIT
# The status bar for the Settings app's Status bar page. Prints one line of JSON.
#   statusbar.sh get                       {"batteryStyle":"icon-percent","icons":{"bluetooth":true,...}}
#   statusbar.sh battery STYLE         STYLE: icon percent icon-percent horizontal horizontal-percent
#   statusbar.sh icon NAME on|off      NAME: bluetooth wifi cell dnd unread
#   statusbar.sh reload                ask the shell to reload again (the page's Try again after a failed reload)
# (each answers like get, with the state after the change)
# The shell's bar (omamobile.bar) reads these from shell.json's bar object: bar.batteryStyle and
# bar.statusIcons.<name> (false hides; anything else shows). Without batteryStyle the older bar.showBatteryPercent
# decides, as in the bar: false is "icon", anything else "icon-percent". The charging bolt has no setting: the bar
# always shows it while charging.
# Other keys of shell.json are kept: the file is compared again right before the rename, and a change somebody else made
# meanwhile starts the edit over from the new file. A missing or empty one starts from the phone's profile
# (omamobile-shell, what omamobile-setup-user seeds), or without it Omarchy's defaults (Omarchy never merges), one that does not parse or is not "version": 1 is never written: the shell ignores
# such a file and leaves it alone too. Written through a unique temp file and a rename, under a flock (shell.json.lock
# beside it; Omarchy's own writers do not take it). Nothing is written when the value is already there. After a write the running shell
# is told with `omarchy-shell shell reloadConfig` (5 s at most); if that fails the JSON carries an "error" (the
# value is saved) and the next set reloads again. That mark is in the runtime directory: after a restart the shell has
# read the file anyway. The answer is always what the file holds after the call.
set -euo pipefail
set +x
export OMARCHY_PATH=${OMARCHY_PATH:-/usr/share/omarchy}
profile=${OMAMOBILE_SHELL_PROFILE:-/usr/share/omamobile/shell/profile/shell.json}
exec /usr/bin/python3 -I - "$HOME/.config/omarchy/shell.json" "$profile" "$OMARCHY_PATH/config/omarchy/shell.json" \
  "${XDG_RUNTIME_DIR:-/run/user/$UID}/omamobile-statusbar-reload-pending" "$@" <<'PY'
import fcntl, json, os, subprocess, sys, tempfile
shell_path, profile_path, defaults_path, pending_path, *args = sys.argv[1:]
STYLES = ["icon", "percent", "icon-percent", "horizontal", "horizontal-percent"]
ICONS = ["bluetooth", "wifi", "cell", "dnd", "unread"]
USAGE = "usage: get | reload | battery STYLE | icon NAME on|off"
def out(d, rc=0): print(json.dumps(d, separators=(",", ":"))); sys.exit(rc)
def fail(m): out({"error": m}, 2)

if args == ["get"]: verb = "get"
elif args == ["reload"]: verb = "reload"
elif len(args) == 2 and args[0] == "battery" and args[1] in STYLES: verb = "battery"
elif len(args) == 3 and args[0] == "icon" and args[1] in ICONS and args[2] in ("on", "off"): verb = "icon"
else: fail(USAGE)

class Unreadable(Exception): pass
class Changed(Exception): pass
def raw(path):
    try:
        with open(path, "rb") as f: return f.read()
    except FileNotFoundError: return None
    except OSError: raise Unreadable()
def load(path): return parse(raw(path))
def parse(data):
    """None for a missing or empty file; Unreadable for one that does not parse or is not version 1."""
    if data is None or not data.strip(): return None
    try: d = json.loads(data)
    except ValueError: raise Unreadable()
    if not isinstance(d, dict) or d.get("version") != 1: raise Unreadable()
    return d

def state(cfg):
    bar = cfg.get("bar") if isinstance(cfg, dict) and isinstance(cfg.get("bar"), dict) else {}
    style = bar.get("batteryStyle")
    if not (isinstance(style, str) and style in STYLES):
        style = "icon" if bar.get("showBatteryPercent") is False else "icon-percent"
    icons = bar.get("statusIcons") if isinstance(bar.get("statusIcons"), dict) else {}
    return {"batteryStyle": style, "icons": {n: icons.get(n) is not False for n in ICONS}}

def save(path, d, seen):
    path = os.path.realpath(path)  # a symlinked shell.json (dotfiles) stays a link
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".shell.json.", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(d, indent=2, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
        if os.path.exists(path): os.chmod(tmp, os.stat(path).st_mode & 0o777)
        if raw(path) != seen: raise Changed()
        os.replace(tmp, path)
    except BaseException:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def reload():
    try:
        return subprocess.run(["timeout", "-k", "1", "5", "omarchy-shell", "shell", "reloadConfig"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except OSError: return False

try:
    os.makedirs(os.path.dirname(shell_path), exist_ok=True)
    lock = open(shell_path + ".lock", "a")
except OSError: fail("cannot open shell.json's folder")
with lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    try: cfg = load(shell_path)
    except Unreadable: fail("shell.json is not readable") if verb != "get" else out(dict(state({}), error="shell.json is not readable"))
    if verb == "get":
        # a change saved while the shell did not reload: say so until a later change reloads it
        out(dict(state(cfg), error="saved, but the shell did not reload its settings") if os.path.exists(pending_path) else state(cfg))
    if verb == "reload":
        result = state(cfg)
        if reload():
            try: os.unlink(pending_path)
            except OSError: pass
        else: result["error"] = "the shell did not reload its settings"
        out(result, 3 if "error" in result else 0)
    pending = os.path.exists(pending_path)
    for attempt in range(5):
        try:
            seen = raw(shell_path)
            cfg = parse(seen)
        except Unreadable: fail("shell.json is not readable")
        for start in (profile_path, defaults_path):
            if cfg is not None: break
            try: cfg = load(start)
            except Unreadable: pass
        if cfg is None: fail("cannot read shell.json")
        bar = cfg.get("bar") if isinstance(cfg.get("bar"), dict) else {}
        before = json.dumps(bar, sort_keys=True)
        if verb == "battery": bar["batteryStyle"] = args[1]
        else:
            icons = bar.get("statusIcons") if isinstance(bar.get("statusIcons"), dict) else {}
            icons[args[1]] = args[2] == "on"
            bar["statusIcons"] = icons
        if json.dumps(bar, sort_keys=True) == before and (seen or b"").strip(): break
        cfg["bar"] = bar
        try: save(shell_path, cfg, seen)
        except Changed: continue
        except (OSError, ValueError, Unreadable): fail("cannot write shell.json")
        pending = True
        break
    else: fail("shell.json keeps changing, try again")
    result = state(cfg)
    if pending:
        # the mark goes down before the reload, so a run killed meanwhile still leaves it for the next change
        try: open(pending_path, "w").close()
        except OSError: pass
        if reload():
            try: os.unlink(pending_path)
            except OSError: pass
        else: result["error"] = "saved, but the shell did not reload its settings"
    out(result, 3 if "error" in result else 0)
PY
