#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/display.sh against a fake brightness and monitor, in a copy of the script with `fake` set: no tool is run.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
fake=$tmp/fake
export HOME=$tmp/home XDG_CONFIG_HOME=$tmp/home/.config
cat > "$fake" <<'EOT'
50
[{"name":"DSI-1","width":1344,"height":2992,"x":0,"y":0,"scale":3.2,"refreshRate":120.000,"availableModes":["1344x2992@120.00Hz","1344x2992@60.00Hz","1008x2244@120.00Hz"]}]
EOT
def=$tmp/rate-default  # the device default file, absent unless a test writes it
sed -e "s|^fake=.*|fake=$fake|" -e "s|^default_file=.*|default_file=$def|" "$src/backends/display.sh" > "$tmp/display.sh"
grep -q "^fake=$fake" "$tmp/display.sh"
grep -q "^default_file=$def" "$tmp/display.sh"
run() { bash "$tmp/display.sh" "$@" || true; }
eq() { [[ $1 == "$2" ]] || { echo "FAIL: got $1, want $2" >&2; exit 1; }; }

ml=$HOME/.config/hypr/monitors.lua
template() { mkdir -p "${ml%/*}"; cat > "$ml" <<'LUA'
-- See https://wiki.hypr.land/Configuring/Basics/Monitors/

local omarchy_gdk_scale = 3
local omarchy_monitor_scale = 3

hl.env("GDK_SCALE", tostring(omarchy_gdk_scale))
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = omarchy_monitor_scale })

-- Configure a specific monitor.
-- hl.monitor({ output = "DSI-1", mode = "2560x1440@144", position = "0x0", scale = 1 })
LUA
}
template
rf=$XDG_CONFIG_HOME/omamobile/refresh-rate
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
eq "$(run set brightness 25)" '{"brightness":25,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
eq "$(run set brightness 5)" '{"error":"bad value"}'
eq "$(run set brightness 101)" '{"error":"bad value"}'
cp "$ml" "$tmp/ml.before"
eq "$(run set refresh 60)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":60,"default":0}'
# one line added for the panel, with Omarchy's scale variable; the rest of the file, the catch-all and the
# commented example included, unchanged
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = omarchy_monitor_scale })'
eq "$(head -n "$(wc -l < "$tmp/ml.before")" "$ml" | cmp - "$tmp/ml.before" && echo same)" same
eq "$(grep -c 'output = ""' "$ml") $(grep -c 'mode = "preferred"' "$ml")" "1 1"
[[ ! -e $rf ]] || { echo "FAIL: the old rate file was written" >&2; exit 1; }
# a second set changes that line's mode only, adds nothing
eq "$(run set refresh 120)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":120,"default":0}'
eq "$(grep -c 'output = "DSI-1"' "$ml") $(tail -n 1 "$ml")" '2 hl.monitor({ output = "DSI-1", mode = "1344x2992@120.00", position = "auto", scale = omarchy_monitor_scale })'
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":120,"default":0}'
# a user's own panel line keeps everything but its mode; one with no mode gets one
template; echo 'hl.monitor({ output = "DSI-1", mode = "preferred", position = "0x0", scale = 3.2, transform = 0 }) -- mine' >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "0x0", scale = 3.2, transform = 0 }) -- mine'
template; echo 'hl.monitor({ output = "DSI-1", position = "0x0", scale = 3.2 })' >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "0x0", scale = 3.2 })'
# a file with no scale variable gets the live scale; a link or a missing file is never written
template; sed -i '/omarchy_monitor_scale/d' "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = 3.2 })'
template; mv "$ml" "$tmp/real.lua"; ln -s "$tmp/real.lua" "$ml"
eq "$(run set refresh 60)" '{"error":"could not save the choice in monitors.lua","brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":0}'
[[ -L $ml ]] && ! grep -v -- '^--' "$tmp/real.lua" | grep -c 'output = "DSI-1"' >/dev/null || { echo "FAIL: a linked monitors.lua was written" >&2; exit 1; }
rm "$ml"
eq "$(run set refresh 60)" '{"error":"could not save the choice in monitors.lua","brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":0}'
template
eq "$(run set refresh 90)" '{"error":"this display does not list that rate"}'
eq "$(run set refresh abc)" '{"error":"bad value"}'
eq "$(run set night on)" '{"error":"unknown key"}'
eq "$(run nonsense)" '{"error":"usage: get|set|seed"}'

# one rate only: the page hides the refresh rate buttons
sed -i '2s/.*/[{"name":"HDMI-A-1","width":1920,"height":1080,"x":0,"y":0,"scale":1,"refreshRate":60.0,"availableModes":["1920x1080@60.00Hz"]}]/' "$fake"
eq "$(run get)" '{"brightness":50,"refresh":60,"rates":[60],"saved":0,"default":0}'
# two monitors: the built-in panel is picked
sed -i '2s/.*/[{"name":"HDMI-A-1","width":1920,"height":1080,"x":0,"y":0,"scale":1,"refreshRate":60.0,"availableModes":["1920x1080@60.00Hz"]},{"name":"DSI-1","width":1344,"height":2992,"x":0,"y":0,"scale":3.2,"transform":1,"refreshRate":120.0,"availableModes":["1344x2992@120.00Hz","1344x2992@60.00Hz"]}]/' "$fake"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
# two external monitors and none focused: no monitor, but the brightness still works
sed -i '2s/.*/[{"name":"A-1","width":1,"height":1,"x":0,"y":0,"scale":1,"refreshRate":60.0},{"name":"B-1","width":1,"height":1,"x":0,"y":0,"scale":1,"refreshRate":60.0}]/' "$fake"
eq "$(run get)" '{"brightness":50,"refresh":-1,"rates":[],"saved":0,"default":0}'
eq "$(run set brightness 75)" '{"brightness":75,"refresh":-1,"rates":[],"saved":0,"default":0}'
eq "$(run set refresh 60)" '{"error":"cannot read the monitor"}'
# a monitor name that is not a plain connector name never reaches hyprctl
sed -i '2s/.*/[{"name":"X\"-1","width":1,"height":1,"x":0,"y":0,"scale":1,"refreshRate":60.0}]/' "$fake"
eq "$(run set refresh 60)" '{"error":"cannot read the monitor"}'
# one odd mode string does not take the others down
sed -i '2s/.*/[{"name":"DSI-1","width":1344,"height":2992,"x":0,"y":0,"scale":3.2,"refreshRate":120.0,"availableModes":["1344x2992@odd","1344x2992@60.00Hz","1344x2992@120.00Hz"]}]/' "$fake"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
# the monitor query failing leaves the brightness working
sed -i '2s/.*/not json/' "$fake"
eq "$(run get)" '{"brightness":50,"refresh":-1,"rates":[],"saved":0,"default":0}'
sed -i '2s/.*/[{"name":"DSI-1","width":1344,"height":2992,"x":0,"y":0,"scale":3.2,"refreshRate":120.0,"availableModes":["1344x2992@120.00Hz","1344x2992@60.00Hz"]}]/' "$fake"
# a mode in monitors.lua the panel does not list reads as no choice
template; echo 'hl.monitor({ output = "DSI-1", mode = "1344x2992@90", position = "auto", scale = 3 })' >> "$ml"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
# a commented-out panel line is not the rule
template; echo '-- hl.monitor({ output = "DSI-1", mode = "1344x2992@60", position = "auto", scale = 3 })' >> "$ml"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
# seed: the old rate file moves into monitors.lua once and goes; the mark stops a second run
template; mkdir -p "${rf%/*}"; echo 60 > "$rf"; rm -rf "$HOME/.local/state"
eq "$(run seed)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":60,"default":0}'
[[ ! -e $rf ]] || { echo "FAIL: seed left the old rate file" >&2; exit 1; }
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = omarchy_monitor_scale })'
template; echo 120 > "$rf"
eq "$(run seed)" '{"seeded":"before"}'
grep -q DSI-1 <(grep -v -- '^--' "$ml") && { echo "FAIL: a second seed wrote" >&2; exit 1; }
# seed with a device default and no old file writes the default; a user's own mode wins; an unlisted old rate
# falls back to the default and the old file still goes
template; rm -f "$rf"; rm -rf "$HOME/.local/state"; echo 60 > "$def"
eq "$(run seed)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":60}'
grep -q 'mode = "1344x2992@60.00"' "$ml" || { echo "FAIL: seed did not write the device default" >&2; exit 1; }
template; echo 'hl.monitor({ output = "DSI-1", mode = "1344x2992@120", position = "auto", scale = 3 })' >> "$ml"; rm -rf "$HOME/.local/state"
eq "$(run seed)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":120,"default":60}'
grep -q '@60' "$ml" && { echo "FAIL: seed overwrote the user's mode" >&2; exit 1; }
template; echo 90 > "$rf"; rm -rf "$HOME/.local/state"
run seed >/dev/null
grep -q 'mode = "1344x2992@60.00"' "$ml" && [[ ! -e $rf ]] || { echo "FAIL: seed with an unlisted old rate" >&2; exit 1; }
# odd old rate files count as none
for bad in '120 ' '0120' '120\r\n' '120\n\n'; do
  template; printf "$bad" > "$rf"; rm -rf "$HOME/.local/state"; run seed >/dev/null
  grep -q 'mode = "1344x2992@60.00"' "$ml" || { echo "FAIL: odd rate file '$bad' was not ignored" >&2; exit 1; }
done
# no device default and no old file (tegu, the 7 Pro): seed writes nothing
template; rm -f "$def" "$rf"; rm -rf "$HOME/.local/state"; cp "$ml" "$tmp/ml.before"
run seed >/dev/null
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: seed wrote with nothing to write" >&2; exit 1; }
# Default: the device default when there is one (saved 0), else preferred
echo 60 > "$def"; template; run set refresh 120 >/dev/null
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":60}'
grep -q 'mode = "1344x2992@60.00"' "$ml" || { echo "FAIL: Default did not write the device default" >&2; exit 1; }
rm -f "$def"
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
eq "$(grep -v -- '^--' "$ml" | grep -c 'output = "DSI-1", mode = "preferred"')" 1
# Default with no panel rule and no device default writes nothing
template; cp "$ml" "$tmp/ml.before"; run set refresh preferred >/dev/null
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default added a preferred line" >&2; exit 1; }
# a trailing comment is not read or edited; a mode that is not a double-quoted string is left alone
template; echo 'hl.monitor({ output = "DSI-1", position = "auto", scale = 3 }) -- mode = "x"' >> "$ml"
run set refresh 60 >/dev/null
grep -qF 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = 3 }) -- mode = "x"' "$ml" || { echo "FAIL: comment" >&2; exit 1; }
template; echo 'hl.monitor({ output = "DSI-1", mode = m, scale = 3 })' >> "$ml"; cp "$ml" "$tmp/ml.before"
run set refresh 60 >/dev/null || true
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: an unquoted mode was edited" >&2; exit 1; }
# a "--" or a key inside a string is not a comment or a key
template; echo 'hl.monitor({ output = "DSI-1", label = "a--b", mode = "preferred", scale = 3 })' >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", label = "a--b", mode = "1344x2992@60.00", scale = 3 })'
eq "$(grep -c 'mode = ' "$ml")" 3
template; echo 'hl.monitor({ output = "DSI-1", note = "mode = auto", scale = 3 })' >> "$ml"
eq "$(run set refresh 60)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":60,"default":0}'
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", note = "mode = auto", scale = 3 })'
template; echo 'hl.monitor({ output = "DSI-1", note = "x, mode = \"y\"", scale = 3 })' >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", note = "x, mode = \"y\"", scale = 3 })'
# a write that must fail and leave monitors.lua as it was: refuses ARG LINE...(appended to the template)
refuses() {
  local arg=$1 out; shift; template; printf '%s\n' "$@" >> "$ml"; cp "$ml" "$tmp/ml.before"
  out=$(run set refresh "$arg") || true
  [[ $out == '{"error":"could not save the choice in monitors.lua",'* ]] || { echo "FAIL: $arg with '$*': $out" >&2; exit 1; }
  cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: $arg with '$*' wrote" >&2; exit 1; }
}
# Default with no panel rule fails, writing nothing, when the catch-all sets another mode (also single-quoted, also
# output = '') or the panel is named some other way
for extra in "s/mode = \"preferred\"/mode = \"1344x2992@60.00\"/" "s/mode = \"preferred\"/mode = m/" \
    "s/mode = \"preferred\"/mode = '1344x2992@60.00'/" "s/output = \"\", mode = \"preferred\"/output = '', mode = 'x'/" \
    '$a hl.monitor({\n  output = "DSI-1",\n  mode = "x" })'; do
  template; sed -i "$extra" "$ml"; cp "$ml" "$tmp/ml.before"
  out=$(run set refresh preferred) || true
  [[ $out == '{"error":"could not save the choice in monitors.lua",'* ]] || { echo "FAIL: Default with '$extra': $out" >&2; exit 1; }
  cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default with '$extra' wrote" >&2; exit 1; }
done
# a rate is not added as a second rule beside one it does not understand
refuses 60 'hl.monitor({' '  output = "DSI-1",' '  mode = "x" })'
refuses 60 "hl.monitor({ output = 'DSI-1', mode = m })"
# a multi-line catch-all that pins another mode makes Default fail; a docked rule mirroring the panel does not
refuses preferred 'hl.monitor({' '  output = "",' '  mode = "1344x2992@60.00" })'
template; printf '%s\n' 'hl.monitor({' '  output = "HDMI-A-1",' '  mirror = "DSI-1" })' >> "$ml"; cp "$ml" "$tmp/ml.before"
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default wrote beside a mirror rule" >&2; exit 1; }
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = omarchy_monitor_scale })'
# a second call on the same line is never read or edited
template; echo 'hl.monitor({ output = "DSI-1", scale = 3 }) hl.monitor({ output = "HDMI-A-1", mode = "1920x1080@60" })' >> "$ml"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", scale = 3 }) hl.monitor({ output = "HDMI-A-1", mode = "1920x1080@60" })'
# a panel rule or a pinned catch-all that is the second call on a line is seen: write and Default fail, adding nothing
refuses 60 'hl.monitor({ output = "HDMI-A-1", mode = "1920x1080@60" }) hl.monitor({ output = "DSI-1", mode = "x" })'
refuses preferred 'hl.monitor({ output = "HDMI-A-1" }) hl.monitor({ output = "", mode = "1344x2992@60.00" })'
# a second rule for the panel on the same line, or a mode of the panel rule on a later line, also fails
refuses 60 'hl.monitor({ output = "DSI-1", scale = 2 }) hl.monitor({ output = "DSI-1", mode = "9x9@9" })'
refuses 60 'hl.monitor({ output = "DSI-1" }) hl.monitor({ output = "DSI-1", mode = m })'
refuses 60 $'hl.monitor({ output = "DSI-1",\n  mode = "1x1@1" })'
refuses 60 'hl.monitor' '  ({ output = "DSI-1", mode = "9x9@9" })'
refuses 60 'hl.monitor -- c' '({ output = "DSI-1" })'
refuses 60 'hl.monitor' '{ output = "DSI-1", mode = "9x9@9" }'
# hl.monitor at a line end that is not a call (an alias) does not block a write, nor Default with no panel rule
template; printf '%s\n' 'local m = hl.monitor' 'hl.monitor({ output = "DSI-1", mode = "preferred", scale = 3 })' >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", scale = 3 })'
template; echo 'local m = hl.monitor' >> "$ml"; cp "$ml" "$tmp/ml.before"
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default with an alias wrote monitors.lua" >&2; exit 1; }
# a real split call still makes Default fail on a phone with no device default
template; printf '%s\n' 'hl.monitor' '({ output = "DSI-1", mode = "9x9@9" })' >> "$ml"; cp "$ml" "$tmp/ml.before"
eq "$(run set refresh preferred)" '{"error":"could not save the choice in monitors.lua","brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default with a split call wrote monitors.lua" >&2; exit 1; }
# a comparison (mode == "a") in the catch-all is not its mode: Default writes nothing and succeeds
template; sed -i 's/mode = "preferred", position/mode = "preferred", vrr = mode == "a", position/' "$ml"; cp "$ml" "$tmp/ml.before"
grep -q 'mode == "a"' "$ml"
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default wrote beside mode ==" >&2; exit 1; }
# single-quoted strings: the name, the mode, and "--" or '"' inside them
template; echo "hl.monitor({ output = 'DSI-1', mode = 'preferred', label = 'a--b', note = 'say \"hi' })" >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" "hl.monitor({ output = 'DSI-1', mode = '1344x2992@60.00', label = 'a--b', note = 'say \"hi' })"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":60,"default":0}'
template; echo "hl.monitor({ output = 'DSI-1', mode = 'preferred' })" >> "$ml"; cp "$ml" "$tmp/ml.before"
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: a preferred single-quoted rule was rewritten" >&2; exit 1; }
# a key inside a single-quoted string, an escaped backslash, and a nested table's mode are not the rule's mode
template; echo "hl.monitor({ output = \"DSI-1\", desc = 'mode = \"old\"', path = \"a\\\\\", extra = { mode = \"z\" }, scale = 3 })" >> "$ml"
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" "hl.monitor({ output = \"DSI-1\", mode = \"1344x2992@60.00\", desc = 'mode = \"old\"', path = \"a\\\\\", extra = { mode = \"z\" }, scale = 3 })"
# a rule inside a block comment is not read or written
template; printf '%s\n' '--[[' 'hl.monitor({ output = "DSI-1", mode = "1344x2992@120.00" })' ']]' \
  '--[==[ hl.monitor({ output = "DSI-1", mode = "1344x2992@120.00" }) ]==]' >> "$ml"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = omarchy_monitor_scale })'
eq "$(grep -c '@120.00' "$ml")" 2
# another monitor whose name starts the same (DSI-10) and a workspace rule naming the panel are not panel rules
template; printf '%s\n' 'hl.monitor({ output = "DSI-10", mode = "1344x2992@120.00" })' \
  'hl.workspace_rule({ workspace = "1", monitor = "DSI-1" })' >> "$ml"
eq "$(run get)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cp "$ml" "$tmp/ml.before"
eq "$(run set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
cmp -s "$ml" "$tmp/ml.before" || { echo "FAIL: Default wrote with DSI-10 / a workspace rule" >&2; exit 1; }
run set refresh 60 >/dev/null
eq "$(tail -n 1 "$ml")" 'hl.monitor({ output = "DSI-1", mode = "1344x2992@60.00", position = "auto", scale = omarchy_monitor_scale })'
eq "$(grep -c 'DSI-10", mode = "1344x2992@120.00"' "$ml")" 1
# the page offers Default (set refresh preferred) and marks the saved choice
grep -q '"set", "refresh", "preferred"' "$src/app/DisplayPage.qml" || { echo "FAIL: no Default button" >&2; exit 1; }
grep -q 'highlighted: page.saved === modelData' "$src/app/DisplayPage.qml" || { echo "FAIL: saved choice not marked" >&2; exit 1; }
grep -q 'r\["default"\]' "$src/app/DisplayPage.qml" && ! grep -q '60 Hz on this phone' "$src/app/DisplayPage.qml" \
  || { echo "FAIL: the page names a device default the backend did not report" >&2; exit 1; }
# the real path (no fake) with stand-in tools: a set writes monitors.lua only after the panel
# reports the new rate; every set answer, brightness included, carries "saved"
mkdir -p "$tmp/bin"
real=$tmp/display-real.sh
sed "s|^default_file=.*|default_file=$def|" "$src/backends/display.sh" > "$real"
grep -q "^default_file=$def" "$real"
cat > "$tmp/bin/hyprctl" <<'EOT'
#!/bin/bash
# the panel's state: $TLOG/rate (120 when absent), $TLOG/dpms (true when absent); $TLOG/fails makes that many
# monitor reads fail first (a session start before the monitor is up); with $TLOG/stuck an eval exits 0 but changes
# nothing, like Hyprland with the screen off; with $TLOG/samerule a plain token changes nothing (Hyprland skipping a rule
# equal to the one it holds) while the nudged one (0.001 Hz up) takes
if [[ $1 == monitors ]]; then
  if [[ -s $TLOG/fails ]]; then n=$(cat "$TLOG/fails"); echo $((n - 1)) > "$TLOG/fails"; ((n > 0)) && { echo 'not json'; exit 0; }; fi
  # a turned monitor: hyprctl reports the size swapped, the modes stay in the panel's orientation
  echo "[{\"name\":\"DSI-1\",\"width\":2992,\"height\":1344,\"x\":0,\"y\":0,\"scale\":3.2,\"transform\":1,\"refreshRate\":$(cat "$TLOG/rate" 2>/dev/null || echo 120).0,\"dpmsStatus\":$(cat "$TLOG/dpms" 2>/dev/null || echo true),\"availableModes\":[\"1344x2992@120.00Hz\",\"1344x2992@60.00Hz\"]}]"
else
  # a strict stub of ours (real Hyprland tries an unlisted mode as a custom one and falls back): it checks the token
  mode=$(sed -n 's/.*mode = "\([^"]*\)".*/\1/p' <<<"$2")
  if [[ $mode =~ ^(preferred|1344x2992@(120|60)\.(00|001))$ ]]; then
    echo "$*" >> "$TLOG/evals"; echo eval >> "$TLOG/order"; echo ok
    [[ $(cat "$TLOG/stuck" 2>/dev/null) != off-after-eval ]] || echo false > "$TLOG/dpms"
    [[ -e $TLOG/samerule && $mode != *.001 ]] && exit 0
    [[ -e $TLOG/stuck ]] || { [[ $mode == *@60.* ]] && echo 60 > "$TLOG/rate" || echo 120 > "$TLOG/rate"; }
  else echo "error: bad mode $mode"; fi
fi
EOT
cat > "$tmp/bin/sleep" <<'EOT'
#!/bin/bash
grep -q '^hl.monitor({ output = "DSI-1"' "$HOME/.config/hypr/monitors.lua" && echo saved >> "$TLOG/sleep" || echo missing >> "$TLOG/sleep"
[[ -z ${REAL_SLEEP:-} ]] || /usr/bin/sleep "$1"
EOT
cat > "$tmp/bin/omarchy-hw-display" <<'EOT'
#!/bin/bash
echo fake
EOT
cat > "$tmp/bin/brightnessctl" <<'EOT'
#!/bin/bash
echo "fake,backlight,1,50%,100"
EOT
chmod +x "$tmp"/bin/*
export TLOG=$tmp/log XDG_RUNTIME_DIR=$tmp/run; mkdir -p "$TLOG"
rreal() { PATH="$tmp/bin:$PATH" bash "$real" "$@" || true; }
reset() { template; rm -f "$TLOG"/* "$rf" "$def"; rm -rf "$HOME/.local/state"; }
reset
eq "$(rreal set brightness 25)" '{"brightness":25,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
rreal set refresh 60 >/dev/null
eq "$(sort -u "$TLOG/sleep")" missing  # nothing saved before the panel reported 60
grep -q 'output = "DSI-1", mode = "1344x2992@60.00"' "$ml" || { echo "FAIL: set did not save" >&2; exit 1; }
grep -q 'transform = 1' "$TLOG/evals" || { echo "FAIL: transform not kept" >&2; exit 1; }
eq "$(rreal set brightness 25)" '{"brightness":25,"refresh":60,"rates":[60,120],"saved":60,"default":0}'
# the script never sends a reload itself (Hyprland reloads on its own when monitors.lua changes): the live eval keeps
# the turn, monitors.lua covers the reload
grep -q reload "$TLOG/evals" && { echo "FAIL: a reload was sent" >&2; exit 1; }
# read-back: an eval that exits 0 but does not take is a failure and nothing is saved; exactly two evals, the second
# nudged
reset; touch "$TLOG/stuck"
eq "$(rreal set refresh 60)" '{"error":"the screen did not take the rate","brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
grep -v -- '^--' "$ml" | grep -c 'output = "DSI-1"' >/dev/null && { echo "FAIL: a rate that did not take was saved" >&2; exit 1; }
eq "$(grep -c eval "$TLOG/evals") $(grep -c '@60.001' "$TLOG/evals")" "2 1"
# Hyprland holding the 60 rule while the panel runs 120: the nudged rule puts 60 back
reset; touch "$TLOG/samerule"
eq "$(rreal set refresh 60)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":60,"default":0}'
eq "$(grep -c eval "$TLOG/evals") $(grep -c '@60.001' "$TLOG/evals")" "2 1"
# the screen turning off between the eval and the read-back is named as such
reset; echo off-after-eval > "$TLOG/stuck"; echo 120 > "$TLOG/rate"
eq "$(rreal set refresh 60)" '{"error":"the screen turned off before the rate took","brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
# a save that fails after the rate took is an error that still reports the new rate
reset; rm "$ml"; mkdir "$ml"
eq "$(rreal set refresh 60)" '{"error":"could not save the choice in monitors.lua","brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":0}'
rmdir "$ml"
# Default with a device default: confirmed live and written; without one: preferred, the rate read afterwards
reset; echo 60 > "$def"
eq "$(rreal set refresh preferred)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":60}'
grep -q 'mode = "1344x2992@60.00"' "$TLOG/evals" && grep -q 'mode = "1344x2992@60.00"' "$ml" || { echo "FAIL: Default" >&2; exit 1; }
reset; echo 60 > "$TLOG/rate"
eq "$(rreal set refresh preferred)" '{"brightness":50,"refresh":120,"rates":[60,120],"saved":0,"default":0}'
# seed: writes the default and sets it live once; with the panel already there, or the screen off, no eval
reset; echo 60 > "$def"
eq "$(rreal seed)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":60}'
eq "$(grep -c eval "$TLOG/evals")" 1
eq "$(rreal seed)" '{"seeded":"before"}'
eq "$(grep -c eval "$TLOG/evals")" 1
reset; echo 60 > "$def"; echo 60 > "$TLOG/rate"; rreal seed >/dev/null
[[ ! -e $TLOG/evals ]] || { echo "FAIL: seed sent an eval for the rate the panel runs" >&2; exit 1; }
reset; echo 60 > "$def"; echo false > "$TLOG/dpms"; rreal seed >/dev/null
[[ ! -e $TLOG/evals ]] && grep -q 'mode = "1344x2992@60.00"' "$ml" || { echo "FAIL: seed with the screen off" >&2; exit 1; }
# seed at a session start: 3 failed monitor reads, then it works; 10 give up and leave no mark, so it runs again
reset; echo 60 > "$def"; echo 3 > "$TLOG/fails"
eq "$(rreal seed)" '{"brightness":50,"refresh":60,"rates":[60,120],"saved":0,"default":60}'
reset; echo 60 > "$def"; echo 10 > "$TLOG/fails"
eq "$(rreal seed)" '{"error":"cannot read the monitor"}'
[[ ! -e $HOME/.local/state/omamobile/refresh-rate-seeded ]] || { echo "FAIL: a failed seed left the mark" >&2; exit 1; }
rm -f "$TLOG/fails"
# the lock: a set waits for one already running (held here for 1 s) and only then sends its eval
reset; mkdir -p "$XDG_RUNTIME_DIR"
( exec 9>"$XDG_RUNTIME_DIR/omamobile-display.lock"; flock 9; touch "$TLOG/held"; /usr/bin/sleep 1; echo released >> "$TLOG/order" ) &
for _ in $(seq 50); do [[ -e $TLOG/held ]] && break; /usr/bin/sleep 0.1; done
rreal set refresh 60 >/dev/null; wait
eq "$(tr '\n' ' ' < "$TLOG/order")" 'released eval '
echo "display backend: ok"
