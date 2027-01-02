#!/bin/bash
# SPDX-License-Identifier: MIT
# backends/datetime.sh against a stub timedatectl on PATH: no timedated, no polkit, no real clock setting is touched.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/empty"
st=$tmp/state; calls=$tmp/calls
cat > "$tmp/bin/timedatectl" <<'EOT'
#!/bin/bash
echo "$*" >> "$CALLS"
[[ $* != *set-* ]] || echo "wait ${SYSTEMD_BUS_TIMEOUT:-25}" >> "$CALLS"
[[ $1 == --no-pager ]] || exit 1
shift
read -r tz ntp can sync mode < "$STATE"
[[ $mode == down ]] && exit 1
case "$*" in
  "show -p Timezone -p NTP -p CanNTP -p NTPSynchronized")
    printf 'Timezone=%s\nCanNTP=%s\nNTP=%s\nNTPSynchronized=%s\n' "$tz" "$can" "$ntp" "$sync" ;;
  "list-timezones") [[ -n ${ZONES:-} ]] && { cat "$ZONES"; exit 0; }; printf 'Africa/Abidjan\nAmerica/New_York\nEurope/Athens\nEurope/Berlin\nUTC\nbad zone\n' ;;
  "set-ntp true")  [[ $mode == deny ]] && exit 1; [[ $mode == slow ]] && sleep 10; echo "$tz yes $can $sync $mode" > "$STATE" ;;
  "set-ntp false") [[ $mode == deny ]] && exit 1; [[ $mode == slow ]] && sleep 10; [[ $mode == stuck ]] || echo "$tz no $can $sync $mode" > "$STATE" ;;
  "set-timezone -- "*) [[ $mode == deny ]] && exit 1; [[ $mode == slow ]] && sleep 10; [[ $mode == stuck ]] || echo "${3} $ntp $can $sync $mode" > "$STATE" ;;
  *) echo "unexpected: $*" >&2; exit 1 ;;
esac
EOT
chmod +x "$tmp/bin/timedatectl"
export STATE=$st CALLS=$calls
run() { PATH="$tmp/bin:/usr/bin" bash "$src/backends/datetime.sh" "$@" || true; }
eq() { [[ $1 == "$2" ]] || { echo "FAIL: got $1, want $2" >&2; exit 1; }; }
set_state() { echo "$*" > "$st"; }
strip_time() { sed 's/,"time":"[^"]*","offset":"[^"]*"}/}/'; }

set_state Europe/Athens yes yes yes ok
out=$(run get)
eq "$(printf '%s' "$out" | strip_time)" '{"available":true,"ntp":true,"canNtp":true,"synced":true,"timezone":"Europe/Athens"}'
[[ $out =~ \"time\":\"[0-9]{4}-[0-9]{2}-[0-9]{2}\ [0-9]{2}:[0-9]{2}\",\"offset\":\"[+-][0-9]{4}\" ]] || { echo "FAIL: time field: $out" >&2; exit 1; }
set_state UTC no yes no ok
eq "$(run get | strip_time)" '{"available":true,"ntp":false,"canNtp":true,"synced":false,"timezone":"UTC"}'
# no timedated
set_state UTC no yes no down
eq "$(run get)" '{"available":false}'
eq "$(PATH=$tmp/empty /usr/bin/bash "$src/backends/datetime.sh" get)" '{"available":false}'

# the zone list: a line that is not a zone name is dropped; indexes are positions in the full list
set_state UTC no yes no ok
eq "$(run list 0)" '{"zones":[{"i":0,"name":"Africa/Abidjan","c":"169676170"},{"i":1,"name":"America/New_York","c":"965682498"},{"i":2,"name":"Europe/Athens","c":"1779218201"},{"i":3,"name":"Europe/Berlin","c":"1796567913"},{"i":4,"name":"UTC","c":"726522449"}],"total":5,"more":false}'
eq "$(run list 3)" '{"zones":[{"i":3,"name":"Europe/Berlin","c":"1796567913"},{"i":4,"name":"UTC","c":"726522449"}],"total":5,"more":false}'
eq "$(run find 0 newyork)" '{"zones":[{"i":1,"name":"America/New_York","c":"965682498"}],"total":1,"more":false}'
eq "$(run find 1 europe)" '{"zones":[{"i":3,"name":"Europe/Berlin","c":"1796567913"}],"total":2,"more":false}'
eq "$(run find 0 nothing)" '{"zones":[],"total":0,"more":false}'
# paging: 30 per page (the stub prints the file named by ZONES instead of its short list when that is set)
seq 1 70 | sed 's|^|Z/Zone|' > "$tmp/zones"
page1=$(ZONES=$tmp/zones run list 0)
eq "$(printf '%s' "$page1" | grep -o '"i"' | wc -l)" 30
[[ $page1 == *'"total":70,"more":true}' ]] || { echo "FAIL: page 1 tail: $page1" >&2; exit 1; }
page3=$(ZONES=$tmp/zones run list 60)
eq "$(printf '%s' "$page3" | grep -o '"i"' | wc -l)" 10
[[ $page3 == *'"total":70,"more":false}' ]] || { echo "FAIL: page 3 tail: $page3" >&2; exit 1; }
eq "$(ZONES=$tmp/zones run find 0 zone7)" '{"zones":[{"i":6,"name":"Z/Zone7","c":"3120600064"},{"i":69,"name":"Z/Zone70","c":"48375060"}],"total":2,"more":false}'

# queries arrive without diacritics (the page folds them); long ones in pieces that are joined
printf 'America/Sao_Paulo\nEurope/Zurich\nAmerica/Indiana/Indianapolis\n' > "$tmp/zones2"
[[ $(ZONES=$tmp/zones2 run find 0 sao) == *'"name":"America/Sao_Paulo"'*'"total":1,'* ]] || { echo "FAIL: sao" >&2; exit 1; }
[[ $(ZONES=$tmp/zones2 run find 0 zurich) == *'"name":"Europe/Zurich"'*'"total":1,'* ]] || { echo "FAIL: zurich" >&2; exit 1; }
[[ $(ZONES=$tmp/zones2 run find 0 americaindiana indianapolis) == *'"name":"America/Indiana/Indianapolis"'*'"total":1,'* ]] || { echo "FAIL: long" >&2; exit 1; }
eq "$(ZONES=$tmp/zones2 run find 0 a a a a a)" '{"error":"usage: find OFFSET WORD..."}'
eq "$(ZONES=$tmp/zones2 run find 0 aaaaaaaaaaaaaaaaa)" '{"error":"usage: find OFFSET WORD..."}'

# set ntp
set_state Europe/Athens no yes no ok
: > "$calls"
eq "$(run ntp on | strip_time)" '{"available":true,"ntp":true,"canNtp":true,"synced":false,"timezone":"Europe/Athens"}'
eq "$(grep -c -- '--no-pager show ' "$calls")" 2   # one before the change, one after
eq "$(run ntp off | strip_time)" '{"available":true,"ntp":false,"canNtp":true,"synced":false,"timezone":"Europe/Athens"}'
# refused by polkit / read-back mismatch / no service
set_state Europe/Athens no yes no deny
eq "$(run ntp on)" '{"error":"could not change automatic time"}'
set_state Europe/Athens yes yes yes stuck
eq "$(run ntp off)" '{"error":"automatic time did not change"}'
set_state Europe/Athens no no no ok
eq "$(run ntp on)" '{"error":"this phone has no time synchronization service"}'
eq "$(run ntp maybe)" '{"error":"usage: ntp on|off"}'

# set the time zone by index and checksum
ath=$(printf '%s' Europe/Athens | cksum | cut -d' ' -f1); ber=$(printf '%s' Europe/Berlin | cksum | cut -d' ' -f1)
(( ${#ath} <= 10 )) || { echo "FAIL: crc size" >&2; exit 1; }
set_state UTC yes yes yes ok
: > "$calls"
eq "$(run timezone 2 "$ath" | strip_time)" '{"available":true,"ntp":true,"canNtp":true,"synced":true,"timezone":"Europe/Athens"}'
grep -qx -- '--no-pager set-timezone -- Europe/Athens' "$calls" || { echo "FAIL: set-timezone call" >&2; exit 1; }
# the answer is the state that was checked after the change, not another read
eq "$(grep -c -- '--no-pager show ' "$calls")" 1
# timedatectl waits for the password at least as long as the script does (by itself it gives up after 25 s)
grep -qx 'wait 100' "$calls" || { echo "FAIL: timedatectl gives up before the prompt" >&2; exit 1; }
: > "$calls"
# a stale list: the entry at the index is another zone (Athens and Berlin have the same length, the checksum differs)
eq "$(run timezone 3 "$ath")" '{"error":"the time zone list changed, open it again"}'
eq "$(run timezone 2 "$ber")" '{"error":"the time zone list changed, open it again"}'
eq "$(run timezone 9 "$ath")" '{"error":"the time zone list changed, open it again"}'
eq "$(run timezone 5 123)" '{"error":"the time zone list changed, open it again"}'   # index 5 is past the list: "bad zone" is dropped
eq "$(run timezone 2x "$ath")" '{"error":"usage: timezone INDEX CRC"}'
eq "$(run timezone 2)" '{"error":"usage: timezone INDEX CRC"}'
eq "$(run timezone 2 12345678901)" '{"error":"usage: timezone INDEX CRC"}'
eq "$(run timezone Europe/Athens "$ath")" '{"error":"usage: timezone INDEX CRC"}'
! grep -q set- "$calls" || { echo "FAIL: a refused call reached set-*" >&2; exit 1; }
# polkit refusal, a change that does not stick, an unanswered prompt (the stub sleeps past the limit)
set_state UTC yes yes yes deny
eq "$(run timezone 2 "$ath")" '{"error":"could not change the time zone"}'
set_state UTC yes yes yes stuck
eq "$(run timezone 2 "$ath")" '{"error":"the time zone did not change"}'
set_state UTC yes yes yes slow
start=$SECONDS
eq "$(TDC_SET_TIMEOUT=1 run timezone 2 "$ath")" '{"error":"timed out waiting for the password"}'
eq "$(TDC_SET_TIMEOUT=1 run ntp off)" '{"error":"timed out waiting for the password"}'
(( SECONDS - start < 8 )) || { echo "FAIL: the timeout did not cut the call off" >&2; exit 1; }
# TZ in the caller's environment does not change the zone shown (it is read from timedated) or its time
set_state Europe/Athens yes yes yes ok
[[ $(TZ=Asia/Tokyo run get) == *'"timezone":"Europe/Athens"'*"\"offset\":\"$(env -u TZ date +%z)\""* ]] || { echo "FAIL: TZ" >&2; exit 1; }
# bad arguments
eq "$(run)" '{"error":"usage: get|list|find|ntp|timezone"}'
eq "$(run get extra)" '{"error":"usage: get"}'
eq "$(run find 0 'a;b')" '{"error":"usage: find OFFSET WORD..."}'
eq "$(run find 0 Berlin)" '{"error":"usage: find OFFSET WORD..."}'
eq "$(run list x)" '{"error":"bad offset"}'
eq "$(run reboot)" '{"error":"usage: get|list|find|ntp|timezone"}'
echo ok
