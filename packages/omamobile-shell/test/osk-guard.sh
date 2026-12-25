#!/bin/bash
# SPDX-License-Identifier: MIT
# omamobile-osk-guard against fake gsettings and pgrep: it turns the keyboard
# back on only when no screensaver runs, waits out one that does, and leaves
# an enabled keyboard alone. A USB or Bluetooth keyboard (a made-up sysfs and
# udev database) turns it off; the phone's own buttons and touchscreen don't.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
fail() { printf 'not ok - %s\n' "$1" >&2; exit 1; }
pass() { printf 'ok - %s\n' "$1"; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
F=$t/fakes; mkdir -p "$F"
fake() { printf '#!/bin/bash\n%s\n' "$2" >"$F/$1"; chmod +x "$F/$1"; }
fake gsettings 'case $1 in
  get) cat "$T/osk" ;;
  set) echo "$4" >"$T/osk"; echo set >>"$T/log" ;;
  monitor) echo false >"$T/osk"; printf "screen-keyboard-enabled: false\n" ;;
esac'
# A screensaver "runs" for as many pgrep calls as $T/screensaver says
fake pgrep 'n=$(cat "$T/screensaver" 2>/dev/null || echo 0); ((n > 0)) || exit 1; echo $((n - 1)) >"$T/screensaver"'
fake sleep ':'
# Not instant, so gsettings' monitor ends first (no wait -n race)
fake udevadm '/usr/bin/sleep 0.2'
S=$t/sys; U=$t/udev; mkdir -p "$S/class/input" "$U"
# Letter keys (ENTER, A..Z) in the lowest long; media keys only in a higher one
letters="1000000000000000 0 0 0 0 1007fffffffffffe"
media="1000000000000000 0 0 0 0 0"
# input device N, major:minor 13:N, at sysfs path $2, a keyboard if $3 is 1,
# key capabilities $4 (letters by default)
input() {
  mkdir -p "$S/devices/$2/input$1" "$S/class/input/event$1"
  mkdir -p "$S/devices/$2/input$1/capabilities"
  echo "${4:-$letters}" >"$S/devices/$2/input$1/capabilities/key"
  echo "13:$1" >"$S/class/input/event$1/dev"
  ln -sfn "$S/devices/$2/input$1" "$S/class/input/event$1/device"
  printf 'E:ID_INPUT=1\nE:ID_INPUT_KEYBOARD=%s\n' "$3" >"$U/c13:$1"
}
# USB device at sysfs path $1 (vendor $4, 413c by default) with a hidraw node
# hidraw$2 (major:minor 240:$2) on interface :1.0, udev properties $3
usbdev() {
  local h=$S/devices/$1/${1##*/}:1.0/0003:0000:0000.01$2/hidraw/hidraw$2
  mkdir -p "$h"; echo "${4:-413c}" >"$S/devices/$1/idVendor"; echo "189:$2" >"$S/devices/$1/dev"
  echo "240:$2" >"$h/dev"
  printf 'E:ID_BUS=usb\n' >"$U/c189:$2"
  printf '%b' "$3" >"$U/c240:$2"
}
unplug() { rm -rf "$S/class/input/event$1" "$U/c13:$1"; }
guard() { env T="$t" HOME="$t/home" XDG_CONFIG_HOME= OMAMOBILE_OSK_UDEVADM="${UDEVADM:-udevadm}" OMAMOBILE_OSK_SYS="$S" OMAMOBILE_OSK_UDEV="$U" OMAMOBILE_OSK_GUARD_GRACE=0 PATH="$F:/usr/bin:/bin" bash bin/omamobile-osk-guard "$@" >/dev/null; }
state() { : >"$t/log"; echo "$1" >"$t/osk"; echo "$2" >"$t/screensaver"; }

state false 0; guard --once
[[ $(cat "$t/osk") == true ]] || fail "off with no screensaver: turned back on"
state true 0; guard --once
[[ ! -s $t/log ]] || fail "on: left alone"
state false 3; guard --once
[[ $(cat "$t/osk") == true && $(cat "$t/screensaver") == 0 ]] || fail "a running screensaver is waited out"
pass "the keyboard comes back on only once no screensaver runs"

# The phone's own gpio-keys (a keyboard to udev) and touchscreen
input 0 platform/gpio-keys 1
input 1 platform/10970000.spi/spi_master/spi0/spi0.0 0
state true 0; guard --once
[[ $(cat "$t/osk") == true && ! -s $t/log ]] || fail "built-in buttons and touch leave the keyboard on"
# A USB keyboard (a Dell receiver) and a Bluetooth one
input 2 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-1/1-1:1.0/0003:413C:2501.0001 1
state true 0; guard --once
[[ $(cat "$t/osk") == false ]] || fail "a USB keyboard turns auto-show off"
state false 0; guard --once
[[ $(cat "$t/osk") == false && ! -s $t/log ]] || fail "a USB keyboard keeps it off"
unplug 2
input 3 virtual/misc/uhid/0005:046D:B342.0002 1
state true 0; guard --once
[[ $(cat "$t/osk") == false ]] || fail "a Bluetooth keyboard turns auto-show off"
unplug 3
input 4 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-1/1-1:1.2/0003:413C:2501.0003 0
state true 0; guard --once
[[ $(cat "$t/osk") == true ]] || fail "a USB mouse is not a keyboard"
unplug 4
# A YubiKey: a USB keyboard with letter keys, but a FIDO / security token
usbdev platform/11210000.usb/xhci-hcd.0.auto/usb1/1-2 1 'E:ID_FIDO_TOKEN=1\nE:ID_SECURITY_TOKEN=1\n'
input 5 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-2/1-2:1.0/0003:1050:0407.0004 1
state true 0; guard --once
[[ $(cat "$t/osk") == true && ! -s $t/log ]] || fail "a security key is not a keyboard"
unplug 5
# A receiver's mouse / consumer-control interface: ID_INPUT_KEYBOARD, no letters
usbdev platform/11210000.usb/xhci-hcd.0.auto/usb1/1-3 2 ''
input 6 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-3/1-3:1.1/0003:046D:C52B.0005 1 "$media"
state true 0; guard --once
[[ $(cat "$t/osk") == true && ! -s $t/log ]] || fail "a receiver without letter keys is not a keyboard"
unplug 6
# An OTP-only YubiKey: no fido tag, but Yubico's vendor id
usbdev platform/11210000.usb/xhci-hcd.0.auto/usb1/1-4 3 '' 1050
input 7 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-4/1-4:1.0/0003:1050:0010.0006 1
state true 0; guard --once
[[ $(cat "$t/osk") == true && ! -s $t/log ]] || fail "an OTP-only YubiKey is not a keyboard"
unplug 7
# A keyboard on a USB device with an untagged hidraw node still counts
usbdev platform/11210000.usb/xhci-hcd.0.auto/usb1/1-5 4 ''
input 8 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-5/1-5:1.0/0003:413C:2501.0007 1
state true 0; guard --once
[[ $(cat "$t/osk") == false ]] || fail "an untagged USB device's keyboard counts"
unplug 8
pass "an attached USB or Bluetooth keyboard turns auto-show off; the phone's own keys and touch don't"

# Watching: the fake monitor turns the keyboard off and reports it; the
# guard turns it back on, and exits non-zero when the monitor ends, so
# systemd restarts it
state true 0
guard && fail "the guard exits non-zero when its monitor ends"
[[ $(cat "$t/osk") == true && $(grep -c set "$t/log") == 1 ]] || fail "a change the monitor reports is checked"
pass "the watch loop restores the keyboard and exits for a restart when the monitor ends"

# Watching with a keyboard attached: the monitor's "false" is left alone, and
# after it is unplugged a check turns the keyboard back on
input 2 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-1/1-1:1.0/0003:413C:2501.0001 1
state true 0
guard && fail "the guard exits non-zero when its monitors end"
[[ $(cat "$t/osk") == false ]] || fail "a keyboard attached at the start turns auto-show off"
unplug 2
state false 0; guard --once
[[ $(cat "$t/osk") == true ]] || fail "unplugged: the keyboard comes back"
pass "the on-screen keyboard comes back once the hardware keyboard is gone"

# Opt-out: ~/.config/omamobile/osk-keep-with-keyboard keeps the keyboard on,
# and an earlier hiding is undone
input 2 platform/11210000.usb/xhci-hcd.0.auto/usb1/1-1/1-1:1.0/0003:413C:2501.0001 1
mkdir -p "$t/home/.config/omamobile"; touch "$t/home/.config/omamobile/osk-keep-with-keyboard"
state true 0; guard --once
[[ $(cat "$t/osk") == true && ! -s $t/log ]] || fail "opt-out: a keyboard leaves the on-screen keyboard on"
rm "$t/home/.config/omamobile/osk-keep-with-keyboard"
unplug 2
pass "the opt-out file keeps the on-screen keyboard next to a hardware keyboard"

# No udevadm: the setting is still watched, and the guard exits only when
# gsettings' monitor ends
state true 0
UDEVADM=$t/no-such-udevadm guard && fail "without udevadm the guard exits non-zero when gsettings' monitor ends"
[[ $(cat "$t/osk") == true && $(grep -c set "$t/log") == 1 ]] || fail "without udevadm a change is still checked"
pass "a missing udevadm leaves the gsettings watch running"
