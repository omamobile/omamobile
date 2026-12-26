#!/bin/bash
# SPDX-License-Identifier: MIT
# Keyboard haptics level for the Settings app's Keyboard haptics page. Prints one line of JSON.
#   haptics.sh get              {"available":true,"level":"low"}, or {"available":false}
#   haptics.sh set level LEVEL  {"level":"LEVEL"}
# The level is the pattern feedbackd plays for key and button presses. In brackets the motor
# level of 255 that reaches the driver: feedbackd sets the motor's gain to 75 %.
#   low: one 0.015 tick (about 2) for 15 ms;
#   medium: 0.07 (about 13) for 15 ms, then 0 for 40 ms;
#   high: 0.1 (about 19) for 15 ms, then the same 40 ms gap.
# The gap levels were tried by feel on a Pixel 8 Pro (2026-11-19); the notes are in
# https://github.com/omamobile/omamobile/issues/538.
# Nothing above 0.125 and no pattern longer than 60 ms in total is ever written.
# Available only with feedbackd installed and a device theme from the phone's device package: the file in
# /usr/share/feedbackd/themes named after the device tree's compatible, with a VibraPattern for button-pressed and
# key-pressed in its "quiet" profile (feedbackd plays "quiet" entries in its "full" profile too).
# set writes a theme of its own, omamobile-keys, with those two entries only, and selects it in GSettings; its
# parent "default" brings in the device theme and then feedbackd's own. A theme the user chose, in GSettings or as a
# default.json in the same directory, is left alone: get and set refuse. feedbackd's profile, and so whether calls, messages and alarms ring, is never touched.
# feedbackd reads its themes again on SIGHUP and is not restarted.
# The test runs a copy of this script with `fake` set to a scratch root (for /usr/share and /sys) and its own
# gsettings, pgrep and fbcli first in PATH. Nothing in the environment sets it.
set -euo pipefail
verb=${1:-}; key=${2:-}; value=${3:-}
fail() { printf '{"error":"%s"}\n' "$1"; exit 2; }
fake=''
name=omamobile-keys
own=${XDG_CONFIG_HOME:-$HOME/.config}/feedbackd/themes/$name.json

# The device theme feedbackd itself picks: the first compatible that has a file.
device_theme() {
  local c names dt=$fake/sys/firmware/devicetree/base/compatible
  [[ -r $dt ]] || return 1
  mapfile -d '' -t names < "$dt"
  for c in "${names[@]}"; do
    c=$fake/usr/share/feedbackd/themes/$c.json
    [[ ! -e $c ]] || { printf '%s\n' "$c"; return; }
  done
  return 1
}

# Prints the level in a theme file ("custom": another pattern); fails without a pattern for both key events.
level_in() {
  /usr/bin/python3 -I - "$1" 2>/dev/null <<'PY'
import json, sys
found = {}
for p in json.load(open(sys.argv[1]))["profiles"]:
    if p["name"] == "quiet":
        for f in p["feedbacks"]:
            if f["type"] == "VibraPattern":
                found[f["event-name"]] = (tuple(f["magnitudes"]), tuple(f["durations"]))
button, key = found["button-pressed"], found["key-pressed"]
names = {((0.015,), (15,)): "low", ((0.07, 0), (15, 40)): "medium", ((0.1, 0), (15, 40)): "high"}
print(names.get(key, "custom") if button == key else "custom")
PY
}

# Writes the theme, whole or not at all.
write_theme() {
  /usr/bin/python3 -I - "$own" "$name" "$1" "$2" 2>/dev/null <<'PY'
import json, os, sys, tempfile
path, name = sys.argv[1:3]
mag = [float(x) for x in sys.argv[3].split(",")]
ms = [int(x) for x in sys.argv[4].split(",")]
# defence in depth: the table of levels never goes above this
assert len(mag) == len(ms) and all(0 <= m <= 0.125 for m in mag) and all(d > 0 for d in ms) and sum(ms) <= 60
theme = {"name": name, "parent-name": "default", "profiles": [{"name": "quiet", "feedbacks": [
    {"event-name": e, "type": "VibraPattern", "magnitudes": mag, "durations": ms}
    for e in ("button-pressed", "key-pressed")]}]}
os.makedirs(os.path.dirname(path), exist_ok=True)
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
try:
    with os.fdopen(fd, "w") as out:
        json.dump(theme, out, indent=2)
        out.flush()
        os.fsync(out.fileno())
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
except BaseException:
    os.unlink(tmp)
    raise
PY
}

selected() { gsettings get org.sigxcpu.feedbackd theme 2>/dev/null; }

case $verb in
get) ;;
set)
  [[ $key == level ]] || fail "unknown key"
  case $value in
    low) mag=0.015 ms=15 ;;
    medium) mag=0.07,0 ms=15,40 ;;
    high) mag=0.1,0 ms=15,40 ;;
    *) fail "bad value" ;;
  esac ;;
*) fail "usage: get|set" ;;
esac

# no answer from gsettings: feedbackd (its schema) is not installed
if ! theme=$(selected) || ! device=$(device_theme) || ! level=$(level_in "$device"); then
  [[ $verb == get ]] || fail "this phone has no keyboard haptics theme"
  printf '{"available":false}\n'
  exit 0
fi
# A default.json of the user's own takes the place of the device theme (and of feedbackd's default) in feedbackd.
[[ ! -e ${own%/*}/default.json ]] || fail "you have a feedbackd theme of your own (default.json); it is left alone"
case $theme in
  "'default'") ;;
  # Our file missing or broken: "custom", so the page stays and a level can be set again.
  "'$name'") level=$(level_in "$own") || level=custom ;;
  *) fail "another feedbackd theme is selected; gsettings reset org.sigxcpu.feedbackd theme goes back to the default" ;;
esac

if [[ $verb == get ]]; then
  # "available" is what Settings reads to show the Keyboard haptics row at all (as the Battery row does)
  printf '{"available":true,"level":"%s"}\n' "$level"
  exit 0
fi
write_theme "$mag" "$ms" || fail "could not write the haptics theme"
if [[ $theme != "'$name'" ]]; then
  gsettings set org.sigxcpu.feedbackd theme "$name" >/dev/null 2>&1 && [[ $(selected) == "'$name'" ]] || fail "could not select the haptics theme"
fi
for p in $(pgrep -u "$(id -u)" -x feedbackd || true); do kill -HUP "$p" 2>/dev/null || true; done
sleep 1
# fbcli ends the feedback when its input closes, and the shell gives it none: keep it open for one pulse.
sleep 0.02 | fbcli -E button-pressed -w 1 >/dev/null 2>&1 || true
printf '{"level":"%s"}\n' "$value"
