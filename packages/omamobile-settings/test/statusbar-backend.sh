#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/statusbar.sh in a temp HOME with a stub omarchy-shell (never the running shell), and the bar's own reading
# of the same keys (omamobile-shell's StatusModel.js under node, when there is node): what the page writes is what
# the bar shows.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
model=${OMAMOBILE_BAR_MODEL:-$src/../omamobile-shell/plugins/omamobile.bar/StatusModel.js}
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/run" "$tmp/home/.config/omarchy" "$tmp/omarchy/config/omarchy"
export T=$tmp
cat > "$tmp/bin/omarchy-shell" <<'EOT'
#!/bin/sh
echo "$*" >> "$T/calls"
[ -f "$T/down" ] && exit 1
exit 0
EOT
chmod +x "$tmp/bin/omarchy-shell"
cfg=$tmp/home/.config/omarchy/shell.json
printf '{"version":1,"bar":{"position":"top"},"idle":{"lock":60}}\n' > "$tmp/omarchy/config/omarchy/shell.json"
run() { env HOME=$tmp/home XDG_RUNTIME_DIR=$tmp/run OMARCHY_PATH=$tmp/omarchy OMAMOBILE_SHELL_PROFILE=$tmp/profile.json PATH="$tmp/bin:/usr/bin" bash "${B:-$src/backends/statusbar.sh}" "$@" || true; }
eq() { [[ $1 == "$2" ]] || { echo "FAIL: got $1, want $2" >&2; exit 1; }; }
all='{"bluetooth":true,"wifi":true,"cell":true,"dnd":true,"unread":true}'
key() { python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); print(json.dumps(eval(sys.argv[2]),separators=(",",":")))' "$cfg" "$1"; }

# nothing written before a choice; the default is icon + percent, everything shown
eq "$(run get)" "{\"batteryStyle\":\"icon-percent\",\"icons\":$all}"
[[ ! -e $cfg ]] || { echo "FAIL: get wrote shell.json" >&2; exit 1; }
# no user shell.json and no phone profile: the first set starts from Omarchy's defaults, then reloads the shell
: > "$tmp/calls"
eq "$(run battery horizontal)" "{\"batteryStyle\":\"horizontal\",\"icons\":$all}"
eq "$(key 'd["idle"]')" '{"lock":60}'
eq "$(key 'd["bar"]')" '{"position":"top","batteryStyle":"horizontal"}'
grep -qx 'shell reloadConfig' "$tmp/calls"
# icons: only false is written for off, true for on; other keys of shell.json stay
eq "$(run icon bluetooth off)" '{"batteryStyle":"horizontal","icons":{"bluetooth":false,"wifi":true,"cell":true,"dnd":true,"unread":true}}'
eq "$(run icon wifi off)" '{"batteryStyle":"horizontal","icons":{"bluetooth":false,"wifi":false,"cell":true,"dnd":true,"unread":true}}'
eq "$(run icon bluetooth on)" '{"batteryStyle":"horizontal","icons":{"bluetooth":true,"wifi":false,"cell":true,"dnd":true,"unread":true}}'
eq "$(key 'd["bar"]["statusIcons"]')" '{"bluetooth":true,"wifi":false}'
# a value already there writes nothing and does not reload
: > "$tmp/calls"; before=$(stat -c %Y.%i "$cfg")
eq "$(run icon wifi off)" '{"batteryStyle":"horizontal","icons":{"bluetooth":true,"wifi":false,"cell":true,"dnd":true,"unread":true}}'
[[ $(stat -c %Y.%i "$cfg") == "$before" && ! -s $tmp/calls ]] || { echo "FAIL: a no-op set wrote or reloaded" >&2; exit 1; }
# a change made elsewhere meanwhile (Omarchy's own settings) is kept
python3 -I -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["bar"]["clockFormat"]="h:mm AP"; json.dump(d,open(p,"w"))' "$cfg"
run battery percent >/dev/null
eq "$(key 'd["bar"]["clockFormat"]')" '"h:mm AP"'
# the older showBatteryPercent: false is "icon" until a style is picked; a picked style wins
printf '{"version":1,"bar":{"showBatteryPercent":false}}\n' > "$cfg"
eq "$(run get)" "{\"batteryStyle\":\"icon\",\"icons\":$all}"
eq "$(run battery icon-percent)" "{\"batteryStyle\":\"icon-percent\",\"icons\":$all}"
printf '{"version":1,"bar":{"batteryStyle":"round","statusIcons":{"cell":"no"}}}\n' > "$cfg"
eq "$(run get)" "{\"batteryStyle\":\"icon-percent\",\"icons\":$all}"
# a shell that does not reload: saved, with an error, and the next set reloads again even with nothing to write
touch "$tmp/down"; : > "$tmp/calls"
eq "$(run battery horizontal-percent)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all,\"error\":\"saved, but the shell did not reload its settings\"}"
eq "$(run get)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all,\"error\":\"saved, but the shell did not reload its settings\"}"
eq "$(run reload)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all,\"error\":\"the shell did not reload its settings\"}"
rm "$tmp/down"; : > "$tmp/calls"
eq "$(run reload)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all}"
eq "$(run get)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all}"
touch "$tmp/down"; run battery horizontal >/dev/null; run battery horizontal-percent >/dev/null; rm "$tmp/down"; : > "$tmp/calls"
eq "$(run battery horizontal-percent)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all}"
grep -qx 'shell reloadConfig' "$tmp/calls" || { echo "FAIL: a pending reload was not retried" >&2; exit 1; }
# a restart empties the runtime directory: the page no longer says that the shell did not reload
touch "$tmp/down"; run battery horizontal >/dev/null; run battery horizontal-percent >/dev/null; rm "$tmp/down"
[[ -n $(find "$tmp/run" -type f) && -z $(find "$tmp/home" -name '*pending*') ]] || { echo "FAIL: the mark is not in the runtime directory" >&2; exit 1; }
find "$tmp/run" -mindepth 1 -delete
eq "$(run get)" "{\"batteryStyle\":\"horizontal-percent\",\"icons\":$all}"
: > "$tmp/calls"; run battery horizontal-percent >/dev/null
[[ ! -s $tmp/calls ]] || { echo "FAIL: reloaded with nothing pending" >&2; exit 1; }
# a shell.json that does not parse, or is not version 1 (the shell ignores both), is never written
for bad in '{"version":1,' '{"version":2,"bar":{}}' '{"bar":{}}' '[]'; do
  printf '%s' "$bad" > "$cfg"
  eq "$(run battery icon)" '{"error":"shell.json is not readable"}'
  eq "$(cat "$cfg")" "$bad"
  eq "$(run get)" "{\"batteryStyle\":\"icon-percent\",\"icons\":$all,\"error\":\"shell.json is not readable\"}"
done
# a symlinked shell.json stays a link; non-ASCII text elsewhere stays as written
mkdir -p "$tmp/dots"; printf '{"version":1,"bar":{"clockFormat":"HH:mm \u00b7"},"note":"καλημέρα"}\n' > "$tmp/dots/shell.json"
rm -f "$cfg"; ln -s "$tmp/dots/shell.json" "$cfg"
run battery percent >/dev/null
[[ -L $cfg ]] || { echo "FAIL: the symlink was replaced" >&2; exit 1; }
grep -q 'καλημέρα' "$tmp/dots/shell.json" || { echo "FAIL: non-ASCII text rewritten" >&2; exit 1; }
eq "$(key 'd["bar"]["batteryStyle"]')" '"percent"'
rm -f "$cfg"
# no user shell.json: the phone's profile comes before Omarchy's defaults; one that does not parse is passed over
printf '{"version":1,"bar":{"id":"omamobile.bar"},"plugins":[{"id":"omamobile.home"}]}\n' > "$tmp/profile.json"
run battery percent >/dev/null
eq "$(key '[d["bar"]["id"],d["plugins"],"idle" in d]')" '["omamobile.bar",[{"id":"omamobile.home"}],false]'
printf '{"version":1,"bar":{"id":"omamobile.bar","batteryStyle":"icon-percent"}}\n' > "$tmp/profile.json"
: > "$cfg"; run battery icon-percent >/dev/null  # an empty file is filled even when the value is the default
eq "$(key 'd["bar"]["id"]')" '"omamobile.bar"'
rm -f "$cfg"; echo '{' > "$tmp/profile.json"; run battery percent >/dev/null
eq "$(key 'd["idle"]')" '{"lock":60}'
rm -f "$tmp/profile.json"
# somebody else writes between our read and our rename: their change and ours are both kept
sed 's|^        if raw(path) != seen: raise Changed()|        if attempt < int(os.environ.get("RACES", "0")): o = json.loads(raw(path)); o["other"] = attempt; open(path, "w").write(json.dumps(o))\n&|' "$src/backends/statusbar.sh" > "$tmp/race.sh"
grep -q RACES "$tmp/race.sh" || { echo "FAIL: the race test did not find its line" >&2; exit 1; }
printf '{"version":1,"bar":{}}\n' > "$cfg"
RACES=2 B=$tmp/race.sh run battery horizontal >/dev/null
eq "$(key '[d["other"],d["bar"]["batteryStyle"]]')" '[1,"horizontal"]'
eq "$(RACES=9 B=$tmp/race.sh run battery icon)" '{"error":"shell.json keeps changing, try again"}'
eq "$(key 'd["bar"]["batteryStyle"]')" '"horizontal"'
[[ -z $(find "$tmp/home/.config/omarchy" -name '.shell.json.*') ]] || { echo "FAIL: a temp file was left" >&2; exit 1; }
# bad arguments: nothing written
rm -f "$cfg"
for args in "" "set" "battery" "battery round" "battery icon x" "icon" "icon bluetooth" "icon alarm off" "icon bluetooth maybe" "icon bluetooth off x" "set battery icon" "get x" "reload x"; do
  # shellcheck disable=SC2086
  eq "$(run $args)" '{"error":"usage: get | reload | battery STYLE | icon NAME on|off"}'
done
[[ ! -e $cfg ]] || { echo "FAIL: a bad call wrote shell.json" >&2; exit 1; }
# the bar reads what the page wrote
if command -v node >/dev/null && [[ -f $model ]] && grep -q "function batteryStyle" "$model"; then
  run battery horizontal >/dev/null; run icon cell off >/dev/null
  got=$(node -e 'const M=require(process.argv[1]); const c=require(process.argv[2]).bar; console.log(M.batteryStyle(c), M.iconShown(c,"cell"), M.iconShown(c,"bluetooth"))' "$model" "$cfg")
  eq "$got" "horizontal false true"
fi
echo ok
