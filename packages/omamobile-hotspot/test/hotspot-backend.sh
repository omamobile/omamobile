#!/bin/bash
# SPDX-License-Identifier: MIT
# lib/hotspot-backend against stub nmcli and systemctl: nothing on this machine is touched.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/run" "$tmp/st"; export ST=$tmp/st
U=aaaaaaaa-0000-0000-0000-000000000001
fail() { echo "FAIL: $*" >&2; exit 1; }
stub() { printf '#!/bin/bash\necho "%s $*" >> "$ST/log"\n%s\n' "$1" "$2" > "$tmp/bin/$1"; chmod +x "$tmp/bin/$1"; }
stub nmcli '[[ $1 == -e && $2 == no ]] || { echo "nmcli without -e no" >&2; exit 1; }; shift 2; case "$*" in
  "-t -f UUID,NAME connection show") [[ -e $ST/profile ]] && echo "'$U':Hotspot"; true ;;
  "-g 802-11-wireless.mode connection show uuid '$U'") echo ap ;;
  "-s -g 802-11-wireless.ssid connection show uuid '$U'") echo "Phone hotspot" ;;
  "-s -g 802-11-wireless-security.psk connection show uuid '$U'") echo "pass\"word1" ;;
  "connection add "*) touch "$ST/profile" ;;
  "connection modify uuid '$U' "*) ;;
  *) echo "unexpected nmcli $*" >&2; exit 1 ;;
esac'
stub systemctl 'case "$1" in show) cat "$ST/unit" 2>/dev/null || echo inactive ;; esac; [[ ! -e $ST/sysfail ]]'
stub hostname 'echo husky'
# systemctl whose start fails with $ST/starterr on stderr; everything else works
startfail() { printf '%s\n' "$1" > "$ST/starterr"; stub systemctl 'case "$1" in show) cat "$ST/unit" 2>/dev/null || echo inactive ;; start) cat "$ST/starterr" >&2; exit 1 ;; esac; true'; }
touch "$tmp/devconf"
be() { PATH="$tmp/bin:/usr/bin" OMAMOBILE_HOTSPOT_RUN="$tmp/run" OMAMOBILE_HOTSPOT_DEVCONF="$tmp/devconf" bash "$src/lib/hotspot-backend" "$@"; }
field() { python3 -c 'import json,sys; v=json.load(sys.stdin)[sys.argv[1]]; print(v if not isinstance(v,bool) else str(v).lower())' "$1"; }

# no profile yet: off, empty name, no VPN boxes, the uplink note
s=$(be state)
[[ $(field hotspot <<< "$s") == off && $(field ssid <<< "$s") == "" ]] || fail "state without a profile"
[[ $(field share_available <<< "$s") == false && $(field all_traffic_available <<< "$s") == false ]] || fail "VPN boxes must stay hidden"
[[ $(field uplink_note <<< "$s") == *802.11w* ]] || fail "the uplink note names the PMF limit"
# on without a profile: one is made with pmf 3 on ap0, 2.4 GHz, then the unit starts
: > "$ST/log"; be on
grep -c "^nmcli -e no connection add type wifi con-name Hotspot ifname ap0 ssid Hotspot-husky .*802-11-wireless.band bg .*802-11-wireless-security.pmf 3 802-11-wireless-security.proto rsn 802-11-wireless-security.pairwise ccmp 802-11-wireless-security.group ccmp" "$ST/log" >/dev/null || fail "on makes an RSN/CCMP profile with pmf 3 on ap0 (without proto wpa_supplicant can't build its WPA IE)"
grep -c "^nmcli -e no connection add .* 802-11-wireless.ap-isolation yes" "$ST/log" >/dev/null || fail "a new profile asks for AP isolation"
grep -c "^systemctl start omamobile-hotspot.service" "$ST/log" >/dev/null || fail "on starts the unit"
[[ $(be active) == off ]] || fail "active while off"
echo activating > "$ST/unit"; [[ $(be active) == on && $(be state | field hotspot) == on ]] || fail "activating counts as on"
# running: on, name and password read back (JSON-quoted), clients counted from the helper's list
echo active > "$ST/unit"; printf 'aa\t10.42.0.2\tA\nbb\t\t\n' > "$tmp/run/clients"
s=$(be state)
[[ $(field hotspot <<< "$s") == on && $(field clients <<< "$s") == 2 ]] || fail "state while on"
[[ $(field psk <<< "$s") == 'pass"word1' && $(field ssid <<< "$s") == "Phone hotspot" ]] || fail "name and password read back"
# set while on: modify, then stop and start (polkit allows only those two)
: > "$ST/log"
[[ $(be set "New name" "newpassword") == "ok: hotspot restarted with the new name and password" ]] || fail "set while on"
grep -c "^nmcli -e no connection modify uuid $U 802-11-wireless.ssid New name 802-11-wireless-security.psk newpassword" "$ST/log" >/dev/null || fail "set modifies the profile"
[[ $(grep "^systemctl \(stop\|start\)" "$ST/log" | tr '\n' '|') == "systemctl stop omamobile-hotspot.service|systemctl start omamobile-hotspot.service|" ]] || fail "set restarts the unit: stop, then start"
# a stop that fails: set says so, exits 1 and doesn't start
touch "$ST/sysfail"; : > "$ST/log"
out=$(be set "New name" "newpassword") && fail "set exits 0 when the stop fails"
[[ $out == error:* ]] && (( $(grep -c "^systemctl start" "$ST/log" || true) == 0 )) || fail "a failed stop must not start"
[[ $(be on) == error:* ]] || fail "on says error when systemctl fails"
echo "failed: the hostapd backend is not installed" > "$tmp/run/last-stop"
touch -d 'now + 1 minute' "$tmp/run/last-stop"  # as if written during this start (no second-boundary flake)
[[ $(be on) == "error: the hotspot did not start (failed: the hostapd backend is not installed)" ]] || fail "on shows hotspot-ap's reason"
echo ended > "$tmp/run/last-stop"
[[ $(be on) == "error: the hotspot did not start" ]] || fail "on must not show a stale reason"
echo "failed: old" > "$tmp/run/last-stop"; touch -d '2000-01-01' "$tmp/run/last-stop"
[[ $(be on) == "error: the hotspot did not start" ]] || fail "on must not show a failed: reason from an older run"
rm -f "$tmp/run/last-stop"
rm -f "$ST/sysfail"
# a PIN prompt that is cancelled or fails: on and set say the PIN wasn't entered, other failures don't
cp "$tmp/bin/systemctl" "$tmp/systemctl.ok"
nopin="error: the hotspot was not started: the PIN was not entered"
startfail "Failed to start omamobile-hotspot.service: Access denied"
[[ $(be on) == "$nopin" ]] || fail "on after a cancelled PIN"
startfail "Failed to start omamobile-hotspot.service: Interactive authentication required."
[[ $(be on) == "$nopin" ]] || fail "on without an answer from polkit"
echo active > "$ST/unit"
[[ $(be set "New name" "newpassword") == "error: saved, but the hotspot is off now: the PIN was not entered" ]] || fail "set after a cancelled PIN"
startfail "Job for omamobile-hotspot.service failed because the control process exited with error code."
[[ $(be on) == "error: the hotspot did not start" ]] || fail "a unit that fails isn't a missing PIN"
[[ $(be set "New name" "newpassword") == "error: the hotspot did not restart" ]] || fail "set: a unit that fails isn't a missing PIN"
startfail "Job for omamobile-hotspot.service failed because a timeout was exceeded."
[[ $(be on) == "error: the hotspot did not start" ]] || fail "a slow start isn't a missing PIN"
# nobody answered the prompt: what systemctl 262 prints when its own 25 s or systemd's run out first
for why in "Connection timed out" "Method call timed out"; do
  startfail "Failed to start omamobile-hotspot.service: $why"
  [[ $(be on; echo "rc=$?") == "$nopin"$'\n'rc=1 ]] || fail "on with a prompt nobody answered ($why)"
done
# a phone in another language: systemctl answers in German unless it runs with LC_ALL=C
stub systemctl 'case "$1" in show) cat "$ST/unit" ;; start)
  if [[ ${LC_ALL:-} == C ]]; then echo "Failed to start $2: Connection timed out"; else echo "Fehler beim Starten von $2: Die Wartezeit für die Verbindung ist abgelaufen"; fi >&2; exit 1 ;; esac; true'
[[ $(LC_ALL=de_DE.UTF-8 LANGUAGE=de be on) == "$nopin" ]] || fail "on with an unanswered prompt on a phone in another language"
[[ $(LC_ALL=de_DE.UTF-8 LANGUAGE=de be set "New name" "newpassword") == "error: saved, but the hotspot is off now: the PIN was not entered" ]] || fail "set with an unanswered prompt on a phone in another language"
cp "$tmp/systemctl.ok" "$tmp/bin/systemctl"
# set while off: saved only
echo inactive > "$ST/unit"; : > "$ST/log"
[[ $(be set "New name" "newpassword") == "ok: saved; applies when the hotspot is turned on" ]] || fail "set while off"
(( $(grep -c "^systemctl \(start\|stop\)" "$ST/log" || true) == 0 )) || fail "set while off must not touch the unit"
# off stops the unit; the VPN verbs say no
: > "$ST/log"; be off; grep -c "^systemctl stop --no-block omamobile-hotspot.service" "$ST/log" >/dev/null || fail "off stops the unit"
[[ $(be share on) == error:* && $(be alltraffic on) == error:* ]] || fail "VPN verbs refused"
[[ $(be bogus 2>&1; echo $?) == *2 ]] || fail "usage"
# a phone that didn't opt in: on says so and starts nothing
rm -f "$tmp/devconf"; : > "$ST/log"
[[ $(be on) == "error: this phone has no hotspot settings" ]] || fail "on without the device's hotspot.conf"
(( $(grep -c "^systemctl" "$ST/log" || true) == 0 )) || fail "on without the device's hotspot.conf must not start the unit"
echo "hotspot-backend: ok"
