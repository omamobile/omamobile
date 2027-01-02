#!/bin/bash
# SPDX-License-Identifier: MIT
# Date & time for the Settings app's Date & time page. Prints one line of JSON.
#   datetime.sh get
#     {"available":true,"ntp":true,"canNtp":true,"synced":true,"timezone":"Europe/Athens","time":"2026-11-21 14:03","offset":"+0200"}
#     {"available":false} when timedatectl cannot be read (no systemd-timedated).
#   datetime.sh list OFFSET          the time zones of `timedatectl list-timezones`, 30 at a time from OFFSET
#   datetime.sh find OFFSET WORD...  the same, only zones that contain WORD (up to 4 words of at most 16 characters,
#                                    joined: a longer query arrives in pieces; see below)
#     {"zones":[{"i":12,"name":"Europe/Athens","c":"1234567890"}],"total":598,"more":true}   "i" is the zone's index in the full list
#   datetime.sh ntp on|off           set-ntp, then read back
#   datetime.sh timezone INDEX CRC   set-timezone to the zone at INDEX in the full list, then read back
# Why an index and not the name: the runner (actionrunner.cpp) passes only [a-z0-9]{1,16} words, so "Europe/Athens"
# cannot travel as an argument. The index selects an entry of the list read here, CRC is the `cksum` checksum (decimal,
# at most 10 digits) of that entry's name, which every listed zone carries as "c": a list that changed between the
# page's read and the tap has another entry there, so it is refused, and the name is checked against a strict
# pattern too. Nothing but a zone from timedatectl's own list is ever passed on.
# WORD is matched case-insensitively against the zone with everything but letters and digits removed, so
# "newyork" finds America/New_York. The words are already plain ASCII: the page turns "Sao"/"Zürich" into "sao"/"zurich"
# (the runner passes no non-ASCII argument), and zone names are ASCII.
# set-ntp and set-timezone ask polkit (org.freedesktop.timedate1.*): the active local user gets the shell's
# administrator prompt (auth_admin_keep in systemd's policy); this script adds no rule. Every timedatectl call runs
# under `timeout`: 10 s for reads, 90 s for the two set calls (the owner types a password), plus 2 or 5 s to be killed if it
# ignores TERM. Two reads and a change are 119 s at the very most; the runner allows 140 s. timedatectl by itself gives
# up on a set-timezone after 25 s with the prompt still open, hence SYSTEMD_BUS_TIMEOUT.
# Output only ever contains letters, digits and the punctuation of zone names and dates.
set -euo pipefail
set +x
export LC_ALL=C
unset TZ   # the page shows the system zone, not one the caller happens to export
verb=${1:-}
fail() { printf '{"error":"%s"}\n' "$1"; exit 2; }

tdc() { timeout --kill-after=2 "${TDC_TIMEOUT:-10}" timedatectl --no-pager "$@"; }
# a set call may wait for the password prompt; exit 124 is the timeout
tdc_set() { local rc=0; SYSTEMD_BUS_TIMEOUT=100 timeout --kill-after=5 "${TDC_SET_TIMEOUT:-90}" timedatectl --no-pager "$@" >/dev/null 2>&1 || rc=$?; ((rc != 124 && rc != 137)) || fail "timed out waiting for the password"; return $rc; }
zone_re='^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+){0,2}$'
zones=()
load_zones() {
  local z
  while IFS= read -r z; do [[ $z =~ $zone_re ]] && zones+=("$z"); done < <(tdc list-timezones 2>/dev/null || true)
  ((${#zones[@]} > 0)) || fail "cannot read the time zone list"
}

state_ntp='' state_can='' state_sync='' state_tz=''
read_state() {
  local out line
  out=$(tdc show -p Timezone -p NTP -p CanNTP -p NTPSynchronized 2>/dev/null) || return 1
  while IFS= read -r line; do
    case $line in
      Timezone=*) state_tz=${line#*=} ;;
      NTP=*) state_ntp=${line#*=} ;;
      CanNTP=*) state_can=${line#*=} ;;
      NTPSynchronized=*) state_sync=${line#*=} ;;
    esac
  done <<< "$out"
  [[ $state_tz =~ $zone_re ]] || state_tz=''
  [[ -n $state_tz ]] || return 1
}
yn() { [[ $1 == yes ]] && printf true || printf false; }
print_state() {   # what the last read_state found
  local now off
  printf -v now '%(%Y-%m-%d %H:%M)T' -1
  printf -v off '%(%z)T' -1
  printf '{"available":true,"ntp":%s,"canNtp":%s,"synced":%s,"timezone":"%s","time":"%s","offset":"%s"}\n' \
    "$(yn "$state_ntp")" "$(yn "$state_can")" "$(yn "$state_sync")" "$state_tz" "$now" "$off"
}
get() { if read_state; then print_state; else printf '{"available":false}\n'; fi; }
normed=''
norm() { normed=${1,,}; normed=${normed//[^a-z0-9]/}; }   # sets $normed (no subshell per zone)
crc() { local out; out=$(printf '%s' "$1" | cksum); printf '%s' "${out%% *}"; }
page() {  # page OFFSET [WORD]
  local off=$1 word=${2:-} i n=0 total=0 out='' more=false name
  [[ $off =~ ^[0-9]{1,5}$ ]] || fail "bad offset"
  off=$((10#$off))
  load_zones
  for i in "${!zones[@]}"; do
    name=${zones[i]}
    if [[ -n $word ]]; then norm "$name"; [[ $normed == *"$word"* ]] || continue; fi
    total=$((total + 1))
    ((total > off)) || continue
    if ((n >= 30)); then more=true; continue; fi
    out+=${out:+,}$(printf '{"i":%d,"name":"%s","c":"%s"}' "$i" "$name" "$(crc "$name")")
    n=$((n + 1))
  done
  printf '{"zones":[%s],"total":%d,"more":%s}\n' "$out" "$total" "$more"
}

case $verb in
get) [[ $# -eq 1 ]] || fail "usage: get"; get ;;
list) [[ $# -eq 2 ]] || fail "usage: list OFFSET"; page "$2" ;;
find)
  [[ $# -ge 3 && $# -le 6 && $2 =~ ^[0-9]{1,5}$ ]] || fail "usage: find OFFSET WORD..."
  w=''
  for part in "${@:3}"; do [[ $part =~ ^[a-z0-9]{1,16}$ ]] || fail "usage: find OFFSET WORD..."; w+=$part; done
  page "$2" "$w" ;;
ntp)
  [[ $# -eq 2 ]] || fail "usage: ntp on|off"
  case $2 in on) want=true wantyn=yes ;; off) want=false wantyn=no ;; *) fail "usage: ntp on|off" ;; esac
  read_state || fail "cannot read the time settings"
  [[ $state_can == yes ]] || fail "this phone has no time synchronization service"
  tdc_set set-ntp "$want" || fail "could not change automatic time"
  read_state || fail "cannot read the time settings"
  [[ $state_ntp == "$wantyn" ]] || fail "automatic time did not change"
  print_state ;;
timezone)
  [[ $# -eq 3 && $2 =~ ^[0-9]{1,5}$ && $3 =~ ^[0-9]{1,10}$ ]] || fail "usage: timezone INDEX CRC"
  idx=$((10#$2)); sum=$((10#$3))
  load_zones
  ((idx < ${#zones[@]})) || fail "the time zone list changed, open it again"
  zone=${zones[idx]}
  (($(crc "$zone") == sum)) || fail "the time zone list changed, open it again"
  tdc_set set-timezone -- "$zone" || fail "could not change the time zone"
  read_state || fail "cannot read the time settings"
  [[ $state_tz == "$zone" ]] || fail "the time zone did not change"
  print_state ;;
*) fail "usage: get|list|find|ntp|timezone" ;;
esac
