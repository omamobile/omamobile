#!/bin/bash
# SPDX-License-Identifier: MIT
# systemd/system-sleep/omamobile-touch-wake against a fake /sys: a
# touchscreen (input0 under an SPI device with power/wakeup) and a power key
# (input1 under a gpio-keys device with power/wakeup, which must never
# change), with loginctl and getent stubbed to name the seat's user.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
hook=$here/systemd/system-sleep/omamobile-touch-wake
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
t=$(realpath "$t")
fail() { printf 'not ok - %s\n' "$1" >&2; sed 's/^/# /' "$t/out" >&2 2>/dev/null; exit 1; }
F=$t/bin; mkdir -p "$F" "$t/home/owner/.config/omamobile"
fake() { printf '#!/bin/bash\nT=%q\n%s\n' "$t" "$2" >"$F/$1"; chmod +x "$F/$1"; }
fake loginctl '[[ -f $T/session ]] || exit 1
case "$*" in
  "show-seat seat0 -p ActiveSession --value") cat "$T/session" ;;
  "show-session 2 -p Name --value") echo owner ;;
  *) exit 1 ;;
esac'
fake getent '[[ "$*" == "passwd owner" ]] && echo "owner:x:1000:1000::$T/home/owner:/bin/bash"'

# The input device, its event node under /sys/class/input, and the bus device above it.
input() { # input NAME PARENT PROPS KEY ABS
  local dev=$t/sys/devices/$2/input/$1
  mkdir -p "$dev/capabilities" "$dev/event-$1" "$t/sys/devices/$2/power" "$t/sys/class/input"
  echo "$3" >"$dev/properties"; echo "$4" >"$dev/capabilities/key"; echo "$5" >"$dev/capabilities/abs"
  ln -s "../../$1" "$dev/event-$1/device"
  ln -s "../../devices/$2/input/$1/event-$1" "$t/sys/class/input/event-$1"
  echo "$6" >"$t/sys/devices/$2/power/wakeup"
}
# INPUT_PROP_DIRECT, BTN_TOUCH (bit 330), ABS_MT_POSITION_X (bit 53), as 64-bit words.
input input0 spi0/spi0.0 2 "400 0 0 0 0 0" 20000000000000 enabled
# A key (KEY_POWER), no direct property: not a touchscreen.
input input1 gpio-keys 0 100000 0 enabled
ts=$t/sys/devices/spi0/spi0.0/power/wakeup
key=$t/sys/devices/gpio-keys/power/wakeup
off=$t/home/owner/.config/omamobile/doubletap-off
noted=$t/run/touch-wake-off
run() { PATH=$F:$PATH OMAMOBILE_TOUCH_WAKE_SYSFS=$t/sys OMAMOBILE_TOUCH_WAKE_RUN=$t/run bash "$hook" "$@" >"$t/out" 2>&1 || fail "the hook exits 0 ($*)"; }

echo 2 >"$t/session"
run pre suspend
[[ $(<"$ts") == enabled && ! -e $noted && ! -s $t/out ]] || fail "without doubletap-off a touch still wakes the phone, and nothing is said"
echo "ok - without the switch nothing changes"

touch "$off"
run pre suspend
[[ $(<"$ts") == disabled ]] || fail "doubletap-off turns the touchscreen's wakeup off"
[[ $(<"$key") == enabled ]] || fail "the power key's wakeup is left alone"
[[ $(<"$noted") == "$ts" ]] || fail "what was turned off is noted"
grep -q "a touch won't wake this sleep (doubletap-off): /devices/spi0/spi0.0/power/wakeup" "$t/out" || fail "the hook says what it turned off"
echo "ok - doubletap-off: the touchscreen stops being a wakeup source, the power key stays one"

run pre suspend
[[ $(<"$ts") == disabled && $(wc -l <"$noted") == 1 && ! -s $t/out ]] || fail "the next sleep changes nothing and notes nothing twice"
run post suspend
[[ $(<"$ts") == disabled ]] || fail "post leaves it as pre set it"
echo "ok - the next sleep and the wake change nothing"

rm "$off"
run pre suspend
[[ $(<"$ts") == enabled && ! -e $noted ]] || fail "with the switch gone, what this turned off is turned on again"
grep -q "a touch wakes the phone again" "$t/out" || fail "the hook says it turned it back on"
echo "ok - the switch removed: the touchscreen wakes the phone again"

echo disabled >"$ts"
run pre suspend
[[ $(<"$ts") == disabled ]] || fail "a touchscreen nothing here turned off is never turned on"
echo "ok - a wakeup the device package left off stays off"

echo enabled >"$ts"; touch "$off"; rm "$t/session"
run pre suspend
[[ $(<"$ts") == enabled && ! -e $noted ]] || fail "with no active session nothing changes"
echo "ok - no active session: nothing changes"
