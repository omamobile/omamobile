#!/bin/bash
# SPDX-License-Identifier: MIT
# Display settings for the Settings app: brightness (the backlight, through brightnessctl, on the device
# omarchy-hw-display names like the shell does) and the refresh rate (applied live through
# `hyprctl eval hl.monitor{...}` with the monitor's own name, size, position, scale and transform).
# Prints one line of JSON.
#   display.sh get                 {"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":60}
#                                  (saved: the kept choice, 0 for none; default: the device default below when the
#                                  panel lists it, 0 for none)
#   display.sh set brightness N    N is 10, 25, 50, 75 or 100 (never below 10, so the screen cannot go black)
#   display.sh set refresh N       N must be one of the rates the monitor lists at its current size
#   display.sh set refresh preferred   go back to the device default (below), else the panel's preferred mode
#   display.sh seed                once per user at a session start (phone.lua): moves a choice from the old rate file (earlier test builds)
#                                  into monitors.lua, else writes the device default there (see seed below)
# The choice lives in one place, Omarchy's ~/.config/hypr/monitors.lua: the mode of the panel's own monitor rule
# (see mlua). Hyprland applies it at every config load, so a reload keeps it with nothing re-applied. A set is first
# sent live with `hyprctl eval` (the transform kept) and read back: with the screen off (DPMS) Hyprland ignores a
# monitor rule and still exits 0, and a rate that does not take is not saved. The write to monitors.lua that follows
# makes Hyprland reload its config by itself (it watches the file: on an 8 Pro on 2026-12-01 its log had
# "monitors.lua modified, reloading" after each tap, and the rate held through each reload). That reload is not
# prevented here; whether it turns a turned (landscape) screen back has not been tested yet. set refresh takes a
# lock, so two changes never interleave.
# The device default is a bare number in /usr/share/omamobile/refresh-rate-default, shipped by a device package that
# wants a rate other than Hyprland's pick (husky: 60, as its panel scans out every frame at 120 even when idle);
# seed writes it, and Default goes back to it, only when the panel lists it. "saved" is 0 while monitors.lua holds
# the default (or nothing the panel lists). The rates are the monitor's own availableModes at its current width and
# height. The monitor is the built-in panel (DSI-* or eDP-*), else the only one, else the focused one. Without a
# monitor the brightness still works and "refresh" reads -1 with no rates.
# The test runs a copy of this script with `fake` set to a file holding the brightness (a number) and the monitor
# JSON (two lines): no tool is run then. Nothing in the environment sets it.
set -euo pipefail
set +x
verb=${1:-}; key=${2:-}; value=${3:-}
fail() { printf '{"error":"%s"}\n' "$1"; exit 2; }
fake=''
[[ -z $fake || -r $fake ]] || fail "cannot read the test file"

get_brightness() {
  local v dev
  if [[ -n $fake ]]; then v=$(sed -n 1p "$fake")
  else
    dev=$(omarchy-hw-display 2>/dev/null || true)
    if [[ -n $dev ]]; then v=$(brightnessctl -d "$dev" -m 2>/dev/null | head -n1 | awk -F, '{gsub("%","",$4); print $4}')
    else v=$(brightnessctl --class=backlight -m 2>/dev/null | head -n1 | awk -F, '{gsub("%","",$4); print $4}'); fi
  fi
  [[ $v =~ ^[0-9]+$ ]] || return 1
  echo "$v"
}
set_brightness() {
  local dev
  dev=$(omarchy-hw-display 2>/dev/null || true)
  if [[ -n $dev ]]; then brightnessctl -d "$dev" --quiet set "${1}%" >/dev/null 2>&1
  else brightnessctl --class=backlight --quiet set "${1}%" >/dev/null 2>&1; fi
}
monitors_json() {
  if [[ -n $fake ]]; then sed -n 2p "$fake"; else timeout 3 hyprctl monitors -j 2>/dev/null; fi
}
# prints: name width height x y scale transform refresh rates(comma separated); fails on anything odd, so
# nothing unchecked reaches the eval below
mon_info() {
  monitors_json | /usr/bin/python3 -I -c '
import sys, json, re
ms = json.load(sys.stdin)
pick = [m for m in ms if re.match(r"(DSI|eDP)-", m.get("name", ""))]
if not pick and len(ms) == 1: pick = ms
if not pick: pick = [m for m in ms if m.get("focused")]
m = pick[0]
w, h, x, y = (int(m[k]) for k in ("width", "height", "x", "y"))
name = m["name"]
scale = float(m["scale"])
transform = int(m.get("transform", 0))
if not re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", name) or not 0 <= transform <= 7: raise SystemExit(1)
# hyprctl may report the size turned by the transform while availableModes keep the panel own orientation, so a
# mode matches in either orientation; the exact token (without "Hz") is what Hyprland is sent back later
tokens = {}
for want in ("%dx%d" % (w, h), "%dx%d" % (h, w)):  # the size as reported first, the swapped one only for rates missing there
    for mode in m.get("availableModes", []):
        size, _, hz = mode.partition("@")
        if size == want:
            hz = hz.removesuffix("Hz")
            try:
                tokens.setdefault(int(round(float(hz))), size + "@" + hz)
            except ValueError:
                pass  # a mode this parser does not know is left out
tokens = {r: t for r, t in tokens.items() if re.fullmatch(r"[0-9]{1,5}x[0-9]{1,5}@[0-9]{1,4}(\.[0-9]{1,6})?", t)}
cur = int(round(float(m["refreshRate"])))
dpms = 0 if m.get("dpmsStatus", True) is False else 1
print(name, w, h, x, y, "%g" % scale, transform, cur, dpms, ",".join(str(r) for r in sorted(tokens)) or "-",
      ",".join("%d=%s" % (r, tokens[r]) for r in sorted(tokens)) or "-")' 2>/dev/null
}
# sets the monitor variables from mon_info ("-" stands for an empty list there)
readmon() {
  read -r name w h x y scale transform refresh dpms rates tokens < <(mon_info) || return 1
  [[ $rates != - ]] || rates=""
  [[ $tokens != - ]] || tokens=""
}
read_all() {
  bright=$(get_brightness) || fail "cannot read the backlight"
  if ! readmon; then
    name=""; refresh=-1; rates=""; tokens=""
  fi
}
rate_file=$HOME/.config/omamobile/refresh-rate  # earlier test builds kept the choice here; seed moves it into monitors.lua
default_file=/usr/share/omamobile/refresh-rate-default
monitors_lua=$HOME/.config/hypr/monitors.lua
seeded=$HOME/.local/state/omamobile/refresh-rate-seeded
# apply_mode WHEN: WHEN is a listed rate or "preferred"; sets this monitor's mode and keeps its other fields
apply_mode() {
  local mode=preferred res
  if [[ $1 != preferred ]]; then
    mode=$(token "$1") || return 1
    # nudged: the same mode with its rate 0.001 Hz up, see apply_rate
    [[ ${2:-} != nudged ]] || mode=${mode%@*}@$(awk -v h="${mode#*@}" 'BEGIN { printf "%.3f", h + 0.001 }')
  fi
  res=$(timeout 3 hyprctl eval "hl.monitor({ output = \"$name\", mode = \"$mode\", position = \"${x}x${y}\", scale = $scale, transform = $transform })" 2>&1) \
    || return 1
  [[ ${res,,} != *error* ]]
}
# the exact mode token the panel lists for rate $1 (its own orientation and decimals), never a rebuilt one
token() {
  local t
  for t in ${tokens//,/ }; do [[ ${t%%=*} == "$1" ]] && { echo "${t#*=}"; return 0; }; done
  return 1
}
# a rate file holds exactly one bare number (1 to 3 digits, no leading zero) and at most one trailing newline, nothing
# else
read_rate() {
  local r
  [[ -r $1 ]] || return 0
  r=$(cat -- "$1" 2>/dev/null; printf x) || return 0
  r=${r%x}; r=${r%$'\n'}
  [[ $r =~ ^[1-9][0-9]{0,2}$ ]] && echo "$r" || true
}
# the device default, only when the panel lists it at its current size
default_rate() { local d; d=$(read_rate "$default_file"); [[ -n $d && ,$rates, == *",$d,"* ]] && echo "$d" || true; }
# monitors.lua, Omarchy's own monitor config, holds the rate as the mode of the panel's monitor rule: the first line
# that reads hl.monitor({ ... output = "<panel>" ... }) on one line, the output key at the table's top level and the
# name as a whole string in double or single quotes (the form Omarchy's clamshell script reads too). "mlua read"
# prints that rule's top-level mode ("" without one); "mlua write MODE" sets it, changing only the mode's value and
# keeping the rest of the line, or adds one line for the panel at the end (scale = omarchy_monitor_scale when the file
# defines that, so the scale stays in one place; else the live scale). The catch-all rule (output = "") is never given
# a mode: it also covers a docked monitor. Comments ("--" and --[[ ]] / --[==[ ]==] blocks, across lines) are ignored,
# strings ("..." and '...', with backslash escapes) are never read as keys or comments, and keys in nested tables do
# not count; only the first hl.monitor table on a line is read or edited. A mode not written as a string is left alone
# (write fails). With no panel rule, an hl.monitor call whose top-level output is the panel written some other way (a
# multi-line call or a later call on a line) makes a write fail rather than add a second rule; a call whose ( or { is on a
# later line than hl.monitor makes any write fail, Default included; and "preferred" writes nothing (that is what
# Hyprland does anyway), unless a catch-all call (one line or several) sets another mode: write fails. Not understood
# (a rule written so is not found or may be misread): hl.monitor {..} without parentheses, Lua long strings ([[ ]]),
# values built by concatenation or held in variables, numeric escapes (\ddd, \x, \u) in strings, and hl.monitor
# reached under another name (an alias), and whitespace runs over 256 chars or control characters before a value. A link (a dotfile setup) or a missing file is never written: write fails
# then. The write goes to a file next to it, renamed over it.
mlua() {
  /usr/bin/python3 -I -c '
import os, re, sys, tempfile
verb, path, name, mode, scale = sys.argv[1:6]
try:
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")
except (OSError, UnicodeDecodeError):
    sys.exit(0 if verb == "read" else 1)
def scan(lines):
    # per line: the code with comments and string contents blanked (same length as the line) and its strings as
    # (open quote, close quote, value); a --[[ ]] or --[==[ ]==] block comment is followed across lines
    res, close = [], None
    for l in lines:
        out, strs, i, n = [], [], 0, len(l)
        while i < n:
            if close is not None:
                j = l.find(close, i)
                if j < 0:
                    out.append(" " * (n - i)); i = n; break
                out.append(" " * (j + len(close) - i)); i = j + len(close); close = None; continue
            ch = l[i]
            if l.startswith("--", i):
                m = re.match(r"--\[(=*)\[", l[i:])
                if m:
                    close = "]" + m.group(1) + "]"; out.append(" " * m.end()); i += m.end(); continue
                out.append(" " * (n - i)); break
            if ch in "\"\x27":
                j, val = i + 1, []
                while j < n and l[j] != ch:
                    if l[j] == "\\" and j + 1 < n:
                        val.append(l[j + 1]); j += 2
                    else:
                        val.append(l[j]); j += 1
                out.append(ch + " " * (j - i - 1) + (ch if j < n else ""))
                strs.append((i, j, "".join(val) if j < n else None)); i = j + 1; continue
            out.append(ch); i += 1
        res.append(("".join(out), strs))
    return res
info = scan(lines)
def top(i, k):
    # the positions just after each top-level "k =" of the table on line i (outside strings and nested tables)
    b, d, out = info[i][0], 0, []
    for m in re.finditer(r"[{}]|(?<![\w.])" + k + r"\s*=(?!=)\s*", b):
        t = m.group(0)
        if t == "{": d += 1
        elif t == "}":
            d -= 1
            if d == 0: break
        elif d == 1: out.append(m.end())
    return out
def strat(i, p):
    return next((s for s in info[i][1] if s[0] == p and s[2] is not None), None)
monline = lambda i: re.match(r"\s*hl\.monitor\(\{", info[i][0])
def output(i):
    return next((s for p in top(i, "output") for s in [strat(i, p)] if s), None) if monline(i) else None
def findkey(i):
    return next((s for p in top(i, "mode") for s in [strat(i, p)] if s), None)
unquoted = lambda i: any(not strat(i, p) for p in top(i, "mode"))
at = next((i for i in range(len(lines)) if output(i) and output(i)[2] == name), None)
if verb == "read":
    m = findkey(at) if at is not None else None
    print(m[2] if m else "")
    sys.exit(0)
if os.path.islink(path) or not re.fullmatch(r"preferred|[0-9]{1,5}x[0-9]{1,5}@[0-9]{1,4}(\.[0-9]{1,6})?", mode):
    sys.exit(1)
if at is not None and unquoted(at):
    sys.exit(1)
# every hl.monitor call, followed across lines to its closing parenthesis, with the string values of its table
# top-level output and mode keys (and whether a top-level mode is not a string): a call whose output is the panel and
# that is not the rule found is a rule this does not understand, and so is a mode of the rule found that is not on its
# first line; only the last 256 characters before a value are looked at for its key
calls, i, c0 = [], 0, 0
while i < len(lines):
    m = re.compile(r"(?<![\w.])hl\.monitor\s*\(").search(info[i][0], c0)
    if not m:
        i, c0 = i + 1, 0; continue
    j, col, par, br, acc, outs, modes, unq = i, m.end() - 1, 0, 0, "", [], [], False
    while j < len(lines):
        b, starts = info[j][0], {s[0]: s[2] for s in info[j][1]}
        p = col
        while p < len(b):
            ch = b[p]
            if br == 1 and not ch.isspace() and ch != "=":
                key = re.search(r"(?<![\w.])(output|mode)\s*=(?!=)\s*$", acc)
                if key and p in starts:
                    (outs if key.group(1) == "output" else modes).append(starts[p])
                elif key and key.group(1) == "mode":
                    unq = True
            acc = (acc + ch)[-256:]
            par += (ch == "(") - (ch == ")")
            br += (ch == "{") - (ch == "}")
            if par == 0: break
            p += 1
        if par <= 0: break
        acc = (acc + "\n")[-256:]; j, col = j + 1, 0
    calls.append((i, outs, modes, unq))
    i, c0 = (j, p + 1) if par <= 0 else (j + 1, 0)
me = next((k for k, c in enumerate(calls) if c[0] == at), None)
if any(name in c[1] for k, c in enumerate(calls) if k != me):
    sys.exit(1)
if me is not None and (calls[me][3] or len(calls[me][2]) != len(top(at, "mode"))):
    sys.exit(1)
# a line whose code ends with hl.monitor and whose next code starts with ( or { is a call split across lines that the
# walker above cannot follow (an alias such as local m = hl.monitor is not a call)
for k, (b, _) in enumerate(info):
    if re.search(r"(?<![\w.])hl\.monitor\s*$", b):
        rest = "".join(x[0] for x in info[k + 1:]).lstrip()
        if rest[:1] in ("(", "{"):
            sys.exit(1)
if at is None and mode == "preferred":
    if any("" in o and (u or any(x != "preferred" for x in md)) for _, o, md, u in calls):
        sys.exit(1)
    sys.exit(0)
m = findkey(at) if at is not None else None
if m:
    lines[at] = lines[at][:m[0] + 1] + mode + lines[at][m[1]:]
elif at is not None:
    o = output(at)
    lines[at] = lines[at][:o[1] + 1] + ", mode = \"" + mode + "\"" + lines[at][o[1] + 1:]
else:
    has = any(re.match(r"^\s*local\s+omarchy_monitor_scale\s*=", info[k][0]) for k in range(len(lines)))
    while lines and lines[-1] == "":
        lines.pop()
    lines += ["", "-- Omamobile: the panel refresh rate, set in Settings > Display (the mode)",
              "hl.monitor({ output = \"%s\", mode = \"%s\", position = \"auto\", scale = %s })"
              % (name, mode, "omarchy_monitor_scale" if has else scale), ""]
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".monitors.lua.")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    os.chmod(tmp, os.stat(path).st_mode & 0o7777)
    os.replace(tmp, path)
except OSError:
    os.unlink(tmp)
    sys.exit(1)
' "$1" "$monitors_lua" "$name" "${2:-}" "$scale"
}
# the rate monitors.lua keeps for the panel, when it is one the panel lists at its current size (else nothing)
config_rate() {
  local m r
  [[ -n $name ]] || return 0
  m=$(mlua read) || return 0
  [[ $m =~ ^[0-9]+x[0-9]+@([0-9]+(\.[0-9]+)?)$ ]] || return 0
  r=$(awk -v h="${BASH_REMATCH[1]}" 'BEGIN { printf "%d", h + 0.5 }')
  [[ ,$rates, == *",$r,"* ]] && echo "$r" || true
}
# keep rate $1 (or "preferred") in monitors.lua
save_rate() {
  local mode=preferred
  if [[ $1 != preferred ]]; then mode=$(token "$1") || return 1; fi
  mlua write "$mode"
}
# the answer: "saved" is the rate monitors.lua keeps for the panel (0 for none, for one the panel does not list, and
# for the device default itself, so the page marks Default), "default" the device default when listed (0 for none)
out_saved() {
  local s d; s=$(config_rate); d=$(default_rate)
  [[ -n $s && $s != "$d" ]] || s=0
  printf '{"brightness":%s,"refresh":%s,"rates":[%s],"saved":%s,"default":%s}\n' "$bright" "$refresh" "$rates" "$s" "${d:-0}"
}
# one refresh change at a time: a tap in Settings and the session start's seed
lock() {
  local f=${XDG_RUNTIME_DIR:-$HOME/.cache}/omamobile-display.lock
  mkdir -p -- "${f%/*}" && exec 9>"$f" && flock -w 15 9 || fail "another refresh change is running"
}
# after an eval: 0 once the panel reports rate $1 (checked for up to 2 s), 2 if the screen turned off meanwhile
# (Hyprland then ignores the rule), else 1
took() {
  local i
  for i in 1 2 3 4; do
    sleep 0.5
    if readmon; then
      [[ $refresh != "$1" ]] || return 0
      [[ $dpms == 1 ]] || return 2
    fi
  done
  return 1
}
# apply_rate RATE: sets the listed RATE and checks that it took (took's codes; 3 when the eval failed). Hyprland
# skips a rule equal to the one it holds as active (MonitorRuleManager::ensureMonitorStatus compares the rules, not
# the mode the panel runs), so when the panel stays at another rate with the screen on, the rule goes once more with
# the rate 0.001 Hz up: a different rule, which Hyprland does apply, and it still picks the listed mode closest to it.
# One retry only, never a loop.
apply_rate() {
  local rc=0
  apply_mode "$1" || return 3
  took "$1" || rc=$?
  [[ $rc == 1 ]] || return $rc
  readmon || return 1
  [[ $dpms == 1 ]] || return 2
  apply_mode "$1" nudged || return 3
  took "$1"
}
# took's failure as a message, with the state as now read, so the page stays in sync
fail_took() {
  case $1 in 3) fail "the screen did not accept the change" ;; 2) fail_state "the screen turned off before the rate took" ;; *) fail_state "the screen did not take the rate" ;; esac
}
# an error that still carries brightness, refresh, rates, saved and default
fail_state() {
  local s d; s=$(config_rate); d=$(default_rate)
  [[ -n $s && $s != "$d" ]] || s=0
  printf '{"error":"%s","brightness":%s,"refresh":%s,"rates":[%s],"saved":%s,"default":%s}\n' "$1" "$bright" "$refresh" "$rates" "$s" "${d:-0}"
  exit 2
}

case $verb in
get)
  read_all; out_saved ;;
set)
  read_all
  case $key in
    brightness)
      case $value in 10|25|50|75|100) ;; *) fail "bad value" ;; esac
      if [[ -z $fake ]]; then set_brightness "$value" || fail "could not set the brightness"; fi
      bright=$value ;;
    refresh)
      # set live (the transform kept in the eval) and then kept in monitors.lua; that write makes Hyprland reload
      # its config by itself (the rate held through it on an 8 Pro; a turned screen through it: untested, see the top),
      # and the next boot applies it too. monitors.lua changes only after the
      # panel reports the new rate, so the page and the file never disagree; the monitor is read again right before
      # the eval, so a turn by auto-rotate since read_all is not undone (one landing between that read and the eval
      # still is)
      if [[ $value == preferred ]]; then
        [[ -n $name ]] || fail "cannot read the monitor"
        if [[ -z $fake ]]; then
          lock
          readmon || fail "cannot read the monitor"
        fi
        def=$(default_rate)
        if [[ -z $fake ]]; then
          # with a device default the rate is confirmed; without one Hyprland picks its preferred mode, which this
          # script cannot name, so the answer only reports the rate read after a pause, confirming nothing
          if [[ -n $def ]]; then apply_rate "$def" || fail_took $?
          else
            apply_mode preferred || fail "the screen did not accept the change"
            sleep 1; readmon || fail "cannot read the monitor"
          fi
        else
          [[ -z $def ]] || refresh=$def
        fi
        save_rate "${def:-preferred}" || fail_state "could not save the choice in monitors.lua"
        out_saved; exit 0
      fi
      [[ $value =~ ^[1-9][0-9]{0,2}$ ]] || fail "bad value"
      [[ -n $name ]] || fail "cannot read the monitor"
      [[ ,$rates, == *",$value,"* ]] || fail "this display does not list that rate"
      if [[ -z $fake ]]; then
        lock
        readmon || fail "cannot read the monitor"
        apply_rate "$value" || fail_took $?
      else
        refresh=$value
      fi
      save_rate "$value" || fail_state "could not save the choice in monitors.lua" ;;
    *) fail "unknown key" ;;
  esac
  out_saved ;;
seed)
  # once per user, at the first session start with this version (omamobile-shell's phone.lua runs it at
  # hyprland.start): a choice kept by earlier test builds in ~/.config/omamobile/refresh-rate moves into monitors.lua
  # and that file goes; with none, the device default (husky: 60) is written there. Only a rate the panel lists,
  # and only when monitors.lua has no mode of its own for the panel yet (a user's own line wins); then it is set
  # live too, as the config was loaded before this wrote it. It is done (the mark written) only once monitors.lua
  # holds the rate or nothing needed writing, so a session start with no monitor yet tries again next time.
  bright=$(get_brightness) || bright=-1
  [[ ! -e $seeded ]] || { echo '{"seeded":"before"}'; exit 0; }
  [[ -n $fake ]] || lock
  # at a session start the monitor may not be readable yet: up to 10 tries, 0.5 s apart
  for try in 1 2 3 4 5 6 7 8 9 10; do
    readmon && break
    name=""; refresh=-1; rates=""; tokens=""
    [[ -z $fake && $try != 10 ]] || break
    sleep 0.5
  done
  [[ -n $name ]] || fail "cannot read the monitor"
  want=$(read_rate "$rate_file")
  [[ -n $want && ,$rates, == *",$want,"* ]] || want=$(default_rate)
  have=$(mlua read)
  if [[ -n $want && ( -z $have || $have == preferred ) ]]; then
    save_rate "$want" || fail "could not write monitors.lua"
    if [[ -z $fake ]]; then
      if [[ $refresh != "$want" && $dpms == 1 ]]; then apply_rate "$want" || true; fi
    else refresh=$want; fi
  fi
  rm -f -- "$rate_file"
  mkdir -p -- "${seeded%/*}" && : > "$seeded" || fail "could not write the mark"
  out_saved ;;
*)
  fail "usage: get|set|seed" ;;
esac
