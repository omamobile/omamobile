#!/bin/bash
# SPDX-License-Identifier: MIT
# bin/omamobile-reboot, what the shell's Restart buttons run: Omarchy's own
# restart under the name the installed Omarchy has (4.5's "omarchy-system
# reboot", 4.0's omarchy-system-reboot), and systemd's when neither exists.
# PATH holds only stand-ins that record what was called, so nothing here can
# restart the machine the test runs on.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
log=$t/calls
bash=$(command -v bash)
fail() { echo "not ok - omamobile-reboot: $1" >&2; exit 1; }
stub() {  # stub DIR NAME
  mkdir -p "$1"
  printf '#!%s\nprintf "%%s" "%s" >>"%s"; (( $# )) && printf " [%%s]" "$@" >>"%s"; echo >>"%s"\n' "$bash" "$2" "$log" "$log" "$log" > "$1/$2"
  chmod +x "$1/$2"
}
run() {  # run DIR [args]: only DIR on PATH
  local dir=$1; shift
  : > "$log"
  env -i PATH="$dir" OMAMOBILE_SLOT_TRIES="$t/tries" ${RUNTIME-XDG_RUNTIME_DIR="$t/run"} "$bash" "$here/bin/omamobile-reboot" "$@"
}

stub "$t/both" omarchy-system; stub "$t/both" omarchy-system-reboot; stub "$t/both" systemctl
run "$t/both"
[[ $(cat "$log") == "omarchy-system [reboot]" ]] || fail "with Omarchy 4.5's command it runs 'omarchy-system reboot' ($(cat "$log"))"

stub "$t/old" omarchy-system-reboot; stub "$t/old" systemctl
run "$t/old"
[[ $(cat "$log") == "omarchy-system-reboot" ]] || fail "with only Omarchy 4.0's command it runs that ($(cat "$log"))"

stub "$t/none" systemctl
run "$t/none"
[[ $(cat "$log") == "systemctl [reboot] [--no-wall]" ]] || fail "with neither it asks systemd ($(cat "$log"))"

rc=0; run "$t/both" --now 2>/dev/null || rc=$?
[[ $rc == 2 && ! -s $log ]] || fail "an unknown option runs nothing (exit $rc)"
ln -s "$(command -v sed)" "$t/both/sed"
run "$t/both" --help | grep -c 'restart the phone the way Omarchy does' >/dev/null || fail "--help prints the header"
[[ ! -s $log ]] || fail "--help runs nothing"

# --poweroff, under the same three names
run "$t/both" --poweroff
[[ $(cat "$log") == "omarchy-system [shutdown]" ]] || fail "--poweroff runs 'omarchy-system shutdown' ($(cat "$log"))"
stub "$t/old" omarchy-system-shutdown
run "$t/old" --poweroff
[[ $(cat "$log") == "omarchy-system-shutdown" ]] || fail "--poweroff with Omarchy 4.0's command ($(cat "$log"))"
run "$t/none" --poweroff
[[ $(cat "$log") == "systemctl [poweroff] [--no-wall]" ]] || fail "--poweroff asks systemd ($(cat "$log"))"

# The slot's last try (#252): a question, and nothing restarts
mkdir -p "$t/run"; asked=$t/run/omamobile-reboot-asked
sender() {  # sender DIR: a notification command that knows --action and --transient, as 4.5's does
  stub "$1" omarchy-notification-send; echo '# --action --transient' >>"$1/omarchy-notification-send"
}
sender "$t/both"
echo "slot=b tries=1 successful=no last-try=yes" >"$t/tries"
rc=0; run "$t/both" 2>/dev/null || rc=$?
[[ $rc == 3 && $(wc -l <"$log") == 1 && $(cat "$log") == "omarchy-notification-send [-u] [critical] [--transient] "*"fastboot --set-active=b."* ]] || fail "on the last try it only asks (exit $rc, $(cat "$log"))"
[[ $(cat "$log") == *" [--action] [Not now] [true] [--action] [Restart anyway] [omamobile-reboot] [--anyway]" ]] || fail "a tap on the card does nothing, the second button restarts ($(cat "$log"))"
[[ $(cat "$log") == *"Get to fastboot with the phone's own keys, not the buttons below. To go on"* ]] || fail "without a sentence from the device package the text is neutral ($(cat "$log"))"
# The same lines as test/last-try.js: which ask, and which second lines show
while IFS= read -r line; do
  printf '%b' "${line#* }" >"$t/tries"; rm -f "$asked"; rc=0
  run "$t/both" 2>/dev/null || rc=$?
  case ${line%% *} in
    keys) [[ $rc == 3 && $(cat "$log") == *"not the buttons below: Hold Power + Volume Up for 15-30 s, then Power + Volume Down. To go on"* ]] ;;
    neutral) [[ $rc == 3 && $(cat "$log") == *"the phone's own keys, not the buttons below. To go on"* ]] ;;
    restart) [[ $rc == 0 && $(cat "$log") == "omarchy-system [reboot]" ]] ;;
    *) false ;;
  esac || fail "'$line' (exit $rc, $(cat "$log"))"
done <"$here/test/last-try.cases"
echo "slot=b tries=1 successful=no last-try=yes" >"$t/tries"; echo "$EPOCHSECONDS" >"$asked"
# A double tap does nothing, a second tap a moment later restarts, and after a
# minute it asks again
rc=0; run "$t/both" 2>/dev/null || rc=$?
[[ $rc == 3 && ! -s $log ]] || fail "a double tap does nothing (exit $rc, $(cat "$log"))"
echo $((EPOCHSECONDS - 10)) >"$asked"; run "$t/both"
[[ $(cat "$log") == "omarchy-system [reboot]" ]] || fail "a second tap restarts ($(cat "$log"))"
for old in $((EPOCHSECONDS - 90)) $((EPOCHSECONDS + 500)) junk ""; do
  echo "$old" >"$asked"; rc=0; run "$t/both" 2>/dev/null || rc=$?
  [[ $rc == 3 && $(cat "$log") == omarchy-notification-send* ]] || fail "with '$old' as the last question it asks (exit $rc, $(cat "$log"))"
done
# Omarchy 4.0's sender knows neither option: the text alone, and a second tap
stub "$t/old" omarchy-notification-send; rm "$asked"
rc=0; run "$t/old" 2>/dev/null || rc=$?
[[ $rc == 3 && $(cat "$log") == *"try again within a minute.]" && $(cat "$log") != *--transient* ]] || fail "an older sender gets no unknown option (exit $rc, $(cat "$log"))"
echo $((EPOCHSECONDS - 10)) >"$asked"; run "$t/old"
[[ $(cat "$log") == "omarchy-system-reboot" ]] || fail "a second tap restarts on Omarchy 4.0 ($(cat "$log"))"
rm "$asked"
rc=0; run "$t/both" --poweroff 2>/dev/null || rc=$?
[[ $rc == 3 && $(cat "$log") == *" [--action] [Power off anyway] [omamobile-reboot] [--anyway] [--poweroff]" ]] || fail "--poweroff asks too ($(cat "$log"))"
run "$t/both" --anyway
[[ $(cat "$log") == "omarchy-system [reboot]" ]] || fail "--anyway doesn't ask ($(cat "$log"))"
run "$t/both" --anyway --poweroff
[[ $(cat "$log") == "omarchy-system [shutdown]" ]] || fail "--anyway --poweroff doesn't ask ($(cat "$log"))"
# It never keeps the phone from restarting: nowhere to note the question, no
# notification, or no answer
# about the slot, and it goes on
RUNTIME= run "$t/both"
[[ $(cat "$log") == "omarchy-system [reboot]" ]] || fail "without a runtime directory it restarts ($(cat "$log"))"
rm -f "$asked"; run "$t/none" 2>/dev/null
[[ $(cat "$log") == "systemctl [reboot] [--no-wall]" ]] || fail "with no notification command it restarts ($(cat "$log"))"
printf '#!%s\nexit 1\n' "$bash" >"$t/both/omarchy-notification-send"; rm -f "$asked"
run "$t/both"
[[ $(cat "$log") == "omarchy-system [reboot]" ]] || fail "when the notification can't be sent it restarts ($(cat "$log"))"
sender "$t/both"; rm -f "$asked"
for line in "slot=b tries=2 successful=no last-try=no" "slot=b tries=1 successful=yes last-try=no" "unknown: devinfo layout 3.19" ""; do
  printf '%s' "${line:+$line$'\n'}" >"$t/tries"
  run "$t/both"
  [[ $(cat "$log") == "omarchy-system [reboot]" ]] || fail "'$line' doesn't ask ($(cat "$log"))"
done
echo "ok - omamobile-reboot: asks before the slot's last try, and restarts on a second tap, or whenever it can't tell or can't ask"
echo "ok - omamobile-reboot: Omarchy 4.5's command, then 4.0's, then systemd; an unknown option and --help run nothing"
