#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/haptics.sh in a copy with `fake` set to a scratch root (the device theme and the device tree), a scratch
# XDG_CONFIG_HOME, and stand-ins for gsettings, pgrep and fbcli, so the host's feedbackd is never touched.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); daemon=''
trap '[[ -z $daemon ]] || kill "$daemon" 2>/dev/null || true; rm -rf -- "$tmp"' EXIT
export XDG_CONFIG_HOME=$tmp/config T=$tmp
sed "s|^fake=''|fake='$tmp/root'|" "$src/backends/haptics.sh" > "$tmp/haptics.sh"
grep -q "^fake='$tmp/root'" "$tmp/haptics.sh"
themes=$tmp/root/usr/share/feedbackd/themes; dt=$tmp/root/sys/firmware/devicetree/base
own=$tmp/config/feedbackd/themes/omamobile-keys.json
mkdir -p "$themes" "$dt" "$tmp/bin"
printf 'google,husky\0google,zuma-husky\0google,zuma\0' > "$dt/compatible"

# gsettings: one key in a file; no file, no schema. A file "stuck" makes set say yes and change nothing.
cat > "$tmp/bin/gsettings" <<'EOT'
#!/bin/bash
[[ $2 == org.sigxcpu.feedbackd && $3 == theme && -e $T/theme ]] || { echo "No such schema" >&2; exit 1; }
case $1 in
  get) printf "'%s'\n" "$(cat "$T/theme")" ;;
  set) echo "set $4" >> "$T/calls"; [[ -e $T/stuck ]] || printf '%s' "$4" > "$T/theme" ;;
esac
EOT
printf '#!/bin/bash\n[[ $* == "-u $(id -u) -x feedbackd" ]] && cat "$T/pid"\n' > "$tmp/bin/pgrep"
printf '#!/bin/bash\necho "fbcli $*" >> "$T/calls"\n' > "$tmp/bin/fbcli"
printf '#!/bin/bash\n:\n' > "$tmp/bin/sleep"
chmod +x "$tmp/bin/"*
export PATH=$tmp/bin:$PATH
# a stand-in daemon that notes each SIGHUP and goes on
/usr/bin/python3 -I -c 'import signal, sys
signal.signal(signal.SIGHUP, lambda *a: open(sys.argv[1], "a").write("hup\n"))
open(sys.argv[2], "w").close()
while True: signal.pause()' "$tmp/hups" "$tmp/ready" & daemon=$!
echo "$daemon" > "$tmp/pid"
for _ in {1..100}; do [[ ! -e $tmp/ready ]] || break; /usr/bin/sleep 0.1; done
[[ -e $tmp/ready ]]

run() { bash "$tmp/haptics.sh" "$@" || true; }
eq() { [[ $1 == "$2" ]] || { echo "FAIL: got $1, want $2" >&2; exit 1; }; }
device() { # device FILE MAGNITUDE [PROFILE]: a device theme like omamobile-device-husky's
  printf '{"name":"$device","parent-name":"default","profiles":[{"name":"%s","feedbacks":[
   {"event-name":"button-pressed","type":"VibraPattern","magnitudes":[%s],"durations":[15]},
   {"event-name":"key-pressed","type":"VibraPattern","magnitudes":[%s],"durations":[15]},
   {"event-name":"key-released","type":"Dummy","duration":0}]}]}' "${3:-quiet}" "$2" "$2" > "$themes/$1.json"
}
no='{"available":false}'; none='{"error":"this phone has no keyboard haptics theme"}'
unavailable() { eq "$(run get)" "$no"; eq "$(run set level medium)" "$none"; [[ ! -e $own && ! -e $tmp/calls ]]; }

# no feedbackd, no device theme, one without the key patterns in "quiet", one that is not JSON: no row, and set changes nothing
device google,zuma-husky 0.015
unavailable
printf default > "$tmp/theme"
eq "$(run get)" '{"available":true,"level":"low"}'
rm "$themes/google,zuma-husky.json"; unavailable
device google,zuma-shiba 0.015; unavailable
device google,zuma-husky 0.015 full; unavailable
echo "{ not json" > "$themes/google,zuma-husky.json"; unavailable
device google,zuma-husky 0.015
sed -i 's/key-pressed/key-other/' "$themes/google,zuma-husky.json"; unavailable
# feedbackd takes the first compatible that has a file, so a good theme further down does not count
device google,zuma 0.015; unavailable
mv "$dt/compatible" "$tmp/compatible"; unavailable
mv "$tmp/compatible" "$dt/compatible"
device google,zuma-husky 0.02
eq "$(run get)" '{"available":true,"level":"custom"}'
device google,zuma-husky 0.015

# bad arguments change nothing; "off" is not a level: it would be the phone-wide silent profile
eq "$(run set level off)" '{"error":"bad value"}'
eq "$(run set volume low)" '{"error":"unknown key"}'
eq "$(run nonsense)" '{"error":"usage: get|set"}'
[[ ! -e $own && ! -e $tmp/calls ]]

# every level: the whole theme, the selection (once), one SIGHUP and one preview tick each
hups=0
theme() { /usr/bin/python3 -I -c 'import json,sys
d = json.load(open(sys.argv[1])); (p,) = d["profiles"]
assert all(m <= 0.125 for f in p["feedbacks"] for m in f["magnitudes"]) and all(sum(f["durations"]) <= 60 for f in p["feedbacks"])
print(d["name"], d["parent-name"], p["name"], *((f["event-name"], f["type"], f["magnitudes"], f["durations"]) for f in p["feedbacks"]))' "$own"; }
check() { # check LEVEL MAGNITUDES DURATIONS
  eq "$(run set level "$1")" "{\"level\":\"$1\"}"
  eq "$(run get)" "{\"available\":true,\"level\":\"$1\"}"
  eq "$(theme)" "omamobile-keys default quiet ('button-pressed', 'VibraPattern', $2, $3) ('key-pressed', 'VibraPattern', $2, $3)"
  hups=$((hups + 1))
  for _ in {1..50}; do [[ $(wc -l < "$tmp/hups" 2>/dev/null) != "$hups" ]] || break; /usr/bin/sleep 0.1; done
  eq "$(wc -l < "$tmp/hups")" "$hups"
}
check medium '[0.07, 0.0]' '[15, 40]'
eq "$(cat "$tmp/theme")" omamobile-keys
check high '[0.1, 0.0]' '[15, 40]'
check low '[0.015]' '[15]'
check high '[0.1, 0.0]' '[15, 40]'
kill -0 "$daemon"
tick='fbcli -E button-pressed -w 1'
eq "$(cat "$tmp/calls")" "$(printf '%s\n' 'set omamobile-keys' "$tick" "$tick" "$tick" "$tick")"
eq "$(stat -c %a "$own")" 644
eq "$(ls "$(dirname "$own")")" omamobile-keys.json

# back on the default theme the device theme's level counts, whatever our file says
printf default > "$tmp/theme"
eq "$(run get)" '{"available":true,"level":"low"}'
# a selection that does not stick is an error
touch "$tmp/stuck"
eq "$(run set level high)" '{"error":"could not select the haptics theme"}'
rm "$tmp/stuck"
# our theme selected but its file broken or gone: the page stays, and a level puts it right
printf omamobile-keys > "$tmp/theme"
echo "{ not json" > "$own"
eq "$(run get)" '{"available":true,"level":"custom"}'
rm "$own"
eq "$(run get)" '{"available":true,"level":"custom"}'
check medium '[0.07, 0.0]' '[15, 40]'

# a theme the user chose: get and set refuse, nothing changes
before=$(sha256sum "$own" "$tmp/calls"); printf custom > "$tmp/theme"
other='{"error":"another feedbackd theme is selected; gsettings reset org.sigxcpu.feedbackd theme goes back to the default"}'
eq "$(run get)" "$other"
eq "$(run set level high)" "$other"
eq "$(cat "$tmp/theme")" custom
eq "$(sha256sum "$own" "$tmp/calls")" "$before"
# so is a default.json of the user's own, which feedbackd reads instead of the device theme
users=$(dirname "$own")/default.json; echo '{"name":"default","profiles":[]}' > "$users"
for t in default omamobile-keys; do
  printf %s "$t" > "$tmp/theme"
  for v in get "set level high"; do
    # shellcheck disable=SC2086
    [[ $(run $v) == '{"error":"you have a feedbackd theme of your own'* ]] || { echo "FAIL: $v with the user's default.json" >&2; exit 1; }
  done
  eq "$(cat "$tmp/theme")" "$t"
done
eq "$(cat "$users")" '{"name":"default","profiles":[]}'
eq "$(sha256sum "$own" "$tmp/calls")" "$before"
rm "$users"
printf omamobile-keys > "$tmp/theme"

# the theme directory takes no new file: a plain error, the theme as it was, no temporary file left. Root writes
# anywhere, so this check needs a normal user (CI runs as one).
if [[ $(id -u) != 0 ]]; then
  chmod 555 "$(dirname "$own")"
  out=$(bash "$tmp/haptics.sh" set level high 2>"$tmp/err") && rc=0 || rc=$?
  chmod 755 "$(dirname "$own")"
  eq "$out" '{"error":"could not write the haptics theme"}'
  eq "$rc" 2
  [[ ! -s $tmp/err ]] || { echo "FAIL: set wrote to stderr: $(cat "$tmp/err")" >&2; exit 1; }
  eq "$(sha256sum "$own" "$tmp/calls")" "$before"
  eq "$(ls "$(dirname "$own")")" omamobile-keys.json
fi
echo "haptics backend: ok"
