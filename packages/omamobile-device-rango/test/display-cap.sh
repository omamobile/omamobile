#!/bin/bash
# SPDX-License-Identifier: MIT
# The thermal guard's display cap on two fake panels, and its way back.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail() { printf 'not ok - %s (inner %s, cover %s)\n' "$1" "$(<"$inner/brightness")" "$(<"$cover/brightness")" >&2; exit 1; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
bl=$t/backlight cover=$t/backlight/3d8000.dsi.0 inner=$t/backlight/3f8000.dsi.0
mkdir -p "$t"/{thermal/thermal_zone0,thermal/thermal_zone1,psy/max77779-battery,cpufreq,devfreq,proc} "$cover" "$inner"
echo battery-thermal >"$t/thermal/thermal_zone0/type"; echo 26000 >"$t/thermal/thermal_zone0/temp"
echo big-thermal >"$t/thermal/thermal_zone1/type"; echo 50 >"$t/psy/max77779-battery/capacity"
echo 3372 >"$cover/max_brightness"; echo 2872 >"$inner/max_brightness"

now=1000
# Every call is a new process, so each step also restarts the guard.
guard() { # die temperature
  for b in "$cover" "$inner"; do [[ ! -e $b/brightness ]] || cp "$b/brightness" "$b/brightness.was"; done
  echo "$1" >"$t/thermal/thermal_zone1/temp"; now=$((now + 5))
  SYS_THERMAL_DIR=$t/thermal SYS_POWER_SUPPLY_DIR=$t/psy SYS_CPUFREQ_DIR=$t/cpufreq SYS_DEVFREQ_DIR=$t/devfreq \
  SYS_BACKLIGHT_DIR=$bl PROC_DIR=$t/proc STATE_FILE=$t/state PERSIST_FILE=$t/persist DISPLAY_LEVEL_FILE=$t/level LOG_FILE=$t/log \
  SHUTDOWN_RECORD_FILE=$t/record NOW_EPOCH_OVERRIDE=$now KILL_CMD=true POWEROFF_CMD=true SYNC_CMD=true \
    sh -c "${BREAK:-. bin/omamobile-thermal-charger-guard}" sh --once
}
reboot() { # systemd-backlight brings each level back, never below 5 %
  rm -f "$t/persist"
  for b in "$cover" "$inner"; do (($(<"$b/brightness") * 20 >= $(<"$b/max_brightness"))) || echo $(($(<"$b/max_brightness") / 20)) >"$b/brightness"; done
}
fold() { # to: cover|inner, which gets the other one's level
  local from=$inner to=$cover max
  [[ $1 == cover ]] || { from=$cover; to=$inner; }
  max=$(<"$from/max_brightness")
  echo $((($(<"$from/brightness") * $(<"$to/max_brightness") + max / 2) / max)) >"$to/brightness"
  if [[ $1 == cover ]]; then echo 4 >"$inner/bl_power"; echo 0 >"$cover/bl_power"; else echo 4 >"$cover/bl_power"; echo 0 >"$inner/bl_power"; fi
}
start() { rm -f "$t/persist" "$t/level" "$t/log"; echo 4 >"$cover/bl_power"; echo 0 >"$inner/bl_power"; echo "$1" >"$inner/brightness"; echo "$2" >"$cover/brightness"; }
is() { [[ $(<"$inner/brightness") == "$2" && $(<"$cover/brightness") == "$3" ]] || fail "$1"; }
COOL=35000 WARM=76000 WARMISH=73500 HOT=83000 EMERGENCY=93000

start 1000 1174; guard $COOL; guard $WARM; guard $COOL; is "a level below the cap is left alone" 1000 1174
start 2585 3035; guard $WARM; is "warm caps both at 60 %" 1723 2023
guard $WARMISH; is "just below the threshold the cap stays" 1723 2023
guard $COOL; is "cool: the user's level on both" 2585 3035
guard $COOL; is "and it stays" 2585 3035
start 2585 3035; guard $HOT; is "hot caps at 40 %" 1148 1348
guard $WARM; is "hot to warm eases to 60 %" 1723 2023
guard $COOL; is "then all the way" 2585 3035
start 2585 3035; guard $EMERGENCY; is "an emergency is dark" 0 0
echo 1149 >"$inner/brightness"; guard $EMERGENCY; is "and stays dark after the power key" 0 0
guard $COOL; is "back from an emergency" 2585 3035
start 2585 3035; guard $WARM; echo 800 >"$inner/brightness"; guard $WARM; guard $COOL
[[ $(<"$inner/brightness") == 800 ]] || fail "a lower level set under the cap wins"
start 2000 2348; guard $WARM; echo 2872 >"$inner/brightness"; guard $WARM; is "no way over the cap" 1723 2023
guard $COOL; is "nor over the level from before it" 2000 2348
start 2585 3035; guard $WARM; echo 0 >"$inner/brightness"; guard $WARM; echo 1723 >"$inner/brightness"; guard $WARM; guard $COOL
is "the power key's moment at 0 is not the user's level" 2585 3035
start 2585 500; guard $WARM; fold cover; is "a fold carries the capped level" 1723 2023
guard $WARM; guard $COOL; is "and the level from before returns on the other panel" 2585 3035
start 2585 3035; guard $WARM; echo 800 >"$inner/brightness"; fold cover; guard $WARM; guard $COOL; is "a level set under the cap folds along" 800 939
start 800 3035; guard $WARM; is "a sleeping panel is capped too" 800 2023
guard $COOL; is "its stale level does not reach the lit one" 800 2023
start 2585 3035; guard $WARM; echo 4 >"$inner/bl_power"; guard $WARM; guard $COOL; is "with the screen off the last lit panel counts" 2585 3035
start 2000 2348; guard $WARM; echo 2872 >"$inner/brightness"; guard $COOL; is "raised just before it cools" 2000 2348
start 2585 3035; guard $WARM; echo 1500 >"$inner/brightness"; guard $HOT; is "a lower level is capped as well" 1148 1348
guard $COOL; is "and is the one that returns" 1500 1761
start 800 3035; guard $COOL; echo 4 >"$inner/bl_power"; guard $WARM; guard $COOL; is "dark before the cap: the last lit panel counts" 800 2023
start 800 939; guard $WARM; echo 2872 >"$inner/brightness"; guard $WARM; guard $COOL; is "no raise returns more than the cap or the level before it" 1723 2023
start 2585 3035; guard $HOT; echo 900 >"$inner/brightness"; guard $WARM; echo 2872 >"$inner/brightness"; guard $COOL; is "lowered, then raised: not past the level before the cap" 2585 3035
start 2585 3035; guard $HOT; reboot; guard $COOL; is "the level survives a reboot" 2585 3035
[[ ! -e $t/level ]] || fail "nothing is kept once the level is back"
start 2585 3035; guard $EMERGENCY; reboot; is "(systemd-backlight's 5 %)" 143 168; guard $WARM; is "after a hot shutdown" 1723 2023; guard $COOL; is "and once cool" 2585 3035
# Killed between the write and the end of the cycle: the level is kept already.
sed 's/^  apply_display_cap$/&; kill -9 $$/' bin/omamobile-thermal-charger-guard >"$t/killed"
for temp in $WARM $EMERGENCY; do
  start 2585 3035; guard $COOL; BREAK=". $t/killed" guard $temp 2>/dev/null || true
  guard $temp; guard $COOL; is "a guard killed right after the cap, at $temp" 2585 3035
done
killed() { # die temperature
  local rc=0; BREAK=". $t/killed" guard "$1" 2>/dev/null || rc=$?
  ((rc == 137)) || fail "the guard was to be killed, not to end with $rc"
}
# Killed just before the write that brings a level back: it is still held.
sed 's/^  # One level for every panel.*/  kill -9 $$/' bin/omamobile-thermal-charger-guard >"$t/killed"
for temp in $WARM $EMERGENCY; do
  start 2585 3035; guard $temp; killed $COOL
  guard $COOL; is "a guard killed right before the way back, from $temp" 2585 3035
done
start 2585 3035; guard $HOT; killed $WARM; guard $WARM; guard $COOL; is "and before a looser cap" 2585 3035
start 2585 3035; guard $HOT; reboot; echo "130.50 9.00" >"$t/proc/uptime"; killed $COOL
guard $COOL; is "and in the first cycle of a boot, when only the file knows the level" 2585 3035; rm "$t/proc/uptime"
# Killed once the file is there and before a cap: it is not kept for the next boot.
sed 's/^ *save_display_level$/&; kill -9 $$/' bin/omamobile-thermal-charger-guard >"$t/killed"
start 2585 3035; guard $COOL; killed $EMERGENCY; [[ -e $t/level ]] || fail "the file is there"
guard $COOL; [[ ! -e $t/level ]] || fail "a file left by a killed guard goes once nothing is held"
echo 800 >"$inner/brightness"; echo 939 >"$cover/brightness"; reboot; guard $COOL; is "and the next boot keeps the user's level" 800 939
# systemd-backlight may come before the first cycle or after it.
up() { echo "$1.50 9.00" >"$t/proc/uptime"; }
for temp in $COOL $WARM $EMERGENCY; do
  start 2585 3035; guard $HOT; rm "$t/persist"; up 9
  echo 1436 >"$inner/brightness"; echo 1686 >"$cover/brightness"; guard $temp # the driver's default
  echo 1148 >"$inner/brightness"; echo 1348 >"$cover/brightness"; guard $temp; guard $COOL
  [[ -e $t/level ]] || fail "the level is kept until the boot has settled"
  up 130; guard $COOL; is "restored after the first cycle, at $temp" 2585 3035
  [[ ! -e $t/level ]] || fail "then nothing is kept"
done
start 2585 3035; guard $HOT; rm "$t/persist"; up 9; guard $EMERGENCY; is "an emergency early in a boot is dark" 0 0
up 130; guard $COOL; is "and comes back, also without a restore" 2585 3035
start 2585 3035; guard $HOT; rm "$t/persist"; up 9; guard $COOL; echo 600 >"$inner/brightness"; guard $COOL; up 130; guard $COOL
[[ $(<"$inner/brightness") == 600 ]] || fail "a lower level set early in a boot wins"
start 2585 3035; guard $EMERGENCY; reboot; up 9; guard $COOL; echo 57 >"$inner/brightness"; up 60; guard $COOL; up 130; guard $COOL
[[ $(<"$inner/brightness") == 57 ]] || fail "after an emergency too, also below systemd-backlight's 5 %"
start 2585 3035; guard $EMERGENCY; reboot; echo 57 >"$inner/brightness"; up 130; guard $COOL
[[ $(<"$inner/brightness") == 57 ]] || fail "and when the guard starts late"
start 2585 3035; guard $EMERGENCY; reboot; up 9; guard $COOL; echo 57 >"$inner/brightness"; up 130; guard $EMERGENCY; guard $COOL
[[ $(<"$inner/brightness") == 57 ]] || fail "and into the next emergency"
for between in "" $COOL $WARM; do # a cap within the boot's first two minutes
  start 2585 3035; guard $EMERGENCY; reboot; up 9; guard $COOL; echo 57 >"$inner/brightness"; up 60; [[ -z $between ]] || guard $between
  up 90; guard $EMERGENCY; is "dark in the second emergency" 0 0; up 100; guard $COOL
  [[ $(<"$inner/brightness") == 57 ]] || fail "a second emergency at 90 s, after '$between', keeps the lower level"
  up 130; guard $COOL; [[ $(<"$inner/brightness") == 57 ]] || fail "and it stays"
done
start 2585 3035; guard $HOT; reboot; up 9; guard $COOL; echo 600 >"$inner/brightness"; up 90; guard $EMERGENCY; up 130; guard $COOL
[[ $(<"$inner/brightness") == 600 ]] || fail "also from 40 % to 21 %"
start 2585 3035; guard $WARM; reboot; up 9; guard $HOT; up 130; guard $COOL; is "a tighter cap early in a boot is not the user's" 2585 3035
start 2585 3035; guard $WARM; rm "$t/persist"; up 9; guard $EMERGENCY; echo 1723 >"$inner/brightness"; guard $HOT; up 130; guard $COOL
is "nor after an emergency before the restore" 2585 3035
start 2585 3035; guard $EMERGENCY; reboot; up 9; guard $COOL; up 130; guard $COOL; is "untouched, the level comes back" 2585 3035
start 2585 3035; guard $EMERGENCY; rm "$t/persist"; up 9; echo 1436 >"$inner/brightness"; guard $COOL; echo 0 >"$inner/brightness"; guard $COOL
up 130; guard $COOL; is "also where 0 is restored" 2585 3035
start 2585 3035; guard $HOT; rm "$t/persist"; up 9; guard $EMERGENCY; echo 1148 >"$inner/brightness"; guard $COOL; echo 600 >"$inner/brightness"; up 130; guard $COOL
[[ $(<"$inner/brightness") == 600 ]] || fail "an emergency before the restore doesn't hide a lower level"
rm "$t/proc/uptime"
start 1000 1174; guard $WARM; [[ ! -e $t/level ]] || fail "a level under the cap needs no file"
echo "ok - the thermal cap: hysteresis, restart, both panels, folds, and the user's own changes"

# The kernel stores a level, then fails to send it. The shell's own printf
# reports that; here it writes and fails while $t/broken is there.
! sh -c 'printf "1\n" 2>/dev/null >/dev/full' || fail "sh reports a failed write"
BREAK='printf() { command printf "$@" || return; case $(readlink /proc/$$/fd/1) in */brightness) echo "$2" >>"$WRITES"; [ ! -e "$REFUSED" ] || { p=$(readlink /proc/$$/fd/1); cat "$p.was" >"$p"; return 1; }; [ ! -e "$BROKEN" ];; esac; }; . bin/omamobile-thermal-charger-guard'
export WRITES=$t/writes BROKEN=$t/broken REFUSED=$t/refused
broken() { : >"$t/writes"; touch "$t/broken"; }
writes() { [[ $(wc -l <"$t/writes") == "$2" ]] || fail "$1: $(wc -l <"$t/writes") writes, not $2"; }
mv "$cover" "$t/cover.off"; cover=$t/cover.off
start 2585 3035; broken; guard $WARM; guard $WARM; writes "a cap the panel did not take is written again" 2
rm "$t/broken"; guard $WARM; guard $WARM; writes "until it does" 3
grep -q 'took level 1723 after 2 failed writes' "$t/log" || fail "the log tells of the failed writes"
start 2585 3035; broken; for _ in {1..12}; do guard $WARM; done; writes "at most five times" 6; is "never loosened" 1723 3035
[[ $(grep -c 'giving up' "$t/log") == 1 ]] || fail "giving up is logged once"
guard $HOT; writes "a tighter cap is written all the same" 7; is "and is the level" 1148 3035
guard $COOL; rm "$t/broken"; guard $WARM; is "a failed way back never beats a new cap" 1723 3035
guard $COOL; is "and the level still returns" 2585 3035
# Refused before it is stored: the old level stands.
start 2585 3035; : >"$t/writes"; touch "$t/refused"; for _ in {1..12}; do guard $WARM; done; writes "a refused cap is tried as often" 6; is "the old level stands" 2585 3035
echo 2872 >"$inner/brightness"; guard $WARM; writes "a new level over the cap is capped again" 7
rm "$t/refused"; guard $HOT; is "and the next cap holds" 1148 3035; guard $COOL; is "with the level from before" 2585 3035
start 2585 3035; guard $WARM; : >"$t/writes"; touch "$t/refused"; for _ in {1..3}; do guard $COOL; done; is "a refused way back" 1723 3035
rm "$t/refused"; guard $COOL; is "is not taken for the user's choice" 2585 3035
start 2585 3035; guard $WARM; touch "$t/refused"; for _ in {1..9}; do guard $COOL; done; rm "$t/refused"; guard $WARM; guard $COOL; is "nor after giving up" 2585 3035
BREAK=; mv "$t/cover.off" "$bl/3d8000.dsi.0"; cover=$bl/3d8000.dsi.0
echo "ok - the thermal cap: a failed write is logged and repeated, at most five times"

rm -r "$cover"; start_one() { rm -f "$t/persist" "$t/level"; echo 0 >"$inner/bl_power"; echo "$1" >"$inner/brightness"; }
start_one 2585; guard $WARM; [[ $(<"$inner/brightness") == 1723 ]] || { echo "not ok - one panel is capped" >&2; exit 1; }
guard $COOL; [[ $(<"$inner/brightness") == 2585 ]] || { echo "not ok - and gets its level back" >&2; exit 1; }
rm -r "$inner"
SYS_BACKLIGHT_DIR=$bl SYS_THERMAL_DIR=$t/thermal SYS_POWER_SUPPLY_DIR=$t/psy SYS_CPUFREQ_DIR=$t/cpufreq SYS_DEVFREQ_DIR=$t/devfreq \
  PROC_DIR=$t/proc STATE_FILE=$t/state PERSIST_FILE=$t/persist DISPLAY_LEVEL_FILE=$t/level LOG_FILE=$t/log SHUTDOWN_RECORD_FILE=$t/record \
  NOW_EPOCH_OVERRIDE=$((now + 5)) KILL_CMD=true POWEROFF_CMD=true SYNC_CMD=true sh bin/omamobile-thermal-charger-guard --once
echo "ok - the thermal cap: one panel, and none"
