#!/bin/bash
# SPDX-License-Identifier: MIT
# libexec/omamobile-keyboards-state (the bar's keyboards.json) against a fake /sys/class/input and
# /run/udev/data and a scratch XDG_RUNTIME_DIR: the same rule as lock.sh, rewritten when a keyboard goes,
# written through a temp file and a rename.
set -euo pipefail
src=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d); trap 'rm -rf -- "$tmp"' EXIT
export XDG_RUNTIME_DIR=$tmp/run OMAMOBILE_LOCK_SYSFS=$tmp/sys OMAMOBILE_LOCK_UDEVDATA=$tmp/udev
mkdir -p "$XDG_RUNTIME_DIR" "$tmp/sys/class/input" "$tmp/udev"
state=$src/libexec/omamobile-keyboards-state file=$XDG_RUNTIME_DIR/omamobile/keyboards.json
eq() { [[ $1 == "$2" ]] || { echo "FAIL: got $1, want $2" >&2; exit 1; }; }
full='ffffffffffffffff fffffffffffffffe'
dev() {
  local d=$tmp/sys/devices/$4/input$1
  mkdir -p "$d/id" "$d/capabilities" "$tmp/sys/class/input/event$1"
  echo "$2" > "$d/id/bustype"
  printf '%s\n' "${5-Some Keyboard}" > "$d/name"
  echo "${6-$full}" > "$d/capabilities/key"
  echo "13:$((64 + $1))" > "$tmp/sys/class/input/event$1/dev"
  ln -sfn "$d" "$tmp/sys/class/input/event$1/device"
  { echo "E:ID_INPUT=1"; [[ $3 == 1 ]] && echo "E:ID_INPUT_KEYBOARD=1" || echo "E:ID_INPUT_KEY=1"; } > "$tmp/udev/c13:$((64 + $1))"
}
gone() { rm -rf "$tmp/sys/class/input/event$1" "$tmp/udev/c13:$((64 + $1))"; }

# the phone's own keys, a uinput device saying USB, headphone buttons, a token, a numpad: none count
dev 0 0019 1 platform/gpio-keys gpio-keys
dev 1 0003 1 virtual/input
dev 3 0005 0 virtual/input
dev 4 0003 1 pci/usb1 'Yubico YubiKey OTP+FIDO+CCID'
dev 5 0003 1 pci/usb1 'Num Pad' '0 0 0 3ff8000'
"$state" write
eq "$(cat "$file")" '{"version":1,"keyboards":[]}'
eq "$(stat -c %a "$file")" 644

# a BLE keyboard comes, then a USB one, in event-node order
dev 12 0005 1 virtual/misc/uhid 'KB7120W, Keyboard'
"$state" write
eq "$(cat "$file")" '{"version":1,"keyboards":["KB7120W, Keyboard"]}'
dev 2 0003 1 pci/usb1 'Ελληνικό Keyboard'
"$state" write
eq "$(cat "$file")" '{"version":1,"keyboards":["Ελληνικό Keyboard","KB7120W, Keyboard"]}'

# a keyboard that goes away is taken out on the next write (udev reports removals too)
gone 12
"$state" write
eq "$(cat "$file")" '{"version":1,"keyboards":["Ελληνικό Keyboard"]}'

# unchanged content is not rewritten (same inode), changed content is a new file renamed over the old
ino=$(stat -c %i "$file"); "$state" write; eq "$(stat -c %i "$file")" "$ino"
gone 2; "$state" write
[[ $(stat -c %i "$file") != "$ino" ]] || { echo "FAIL: rewritten in place" >&2; exit 1; }
eq "$(cat "$file")" '{"version":1,"keyboards":[]}'
# no temp files left behind
eq "$(find "$XDG_RUNTIME_DIR/omamobile" -name '.keyboards.json.*' | wc -l)" 0

# a reader polling during many writes only ever sees whole files
dev 12 0005 1 virtual/misc/uhid 'KB7120W, Keyboard'
python3 -I - "$file" "$state" <<'PY'
import json, os, subprocess, sys, threading
path, state = sys.argv[1:]
stop = False; bad = []
def reader():
    while not stop:
        try:
            with open(path) as f: t = f.read()
        except FileNotFoundError: continue
        try: json.loads(t)
        except ValueError: bad.append(t)
th = threading.Thread(target=reader); th.start()
ev = os.path.join(os.environ["OMAMOBILE_LOCK_SYSFS"], "class/input/event12")
for i in range(60):
    away = os.path.join(os.path.dirname(ev), "away12")
    if i % 2: os.rename(ev, away)
    elif os.path.exists(away): os.rename(away, ev)
    subprocess.run([state, "write"], check=True)
stop = True; th.join()
if bad: print("FAIL: torn read", repr(bad[0])); sys.exit(1)
PY

# the unit's stop removes the file; remove twice is fine
"$state" remove; [[ ! -e $file ]] || { echo "FAIL: file left" >&2; exit 1; }
"$state" remove
# a directory that can't be written: an error, and no file
chmod 500 "$XDG_RUNTIME_DIR/omamobile"
if [[ $(id -u) != 0 ]]; then
  if "$state" write 2>/dev/null; then echo "FAIL: write into read-only dir succeeded" >&2; exit 1; fi
fi
chmod 700 "$XDG_RUNTIME_DIR/omamobile"
# usage and missing XDG_RUNTIME_DIR
if "$state" bogus 2>/dev/null; then echo "FAIL: bogus verb" >&2; exit 1; fi
if env -u XDG_RUNTIME_DIR "$state" write 2>/dev/null; then echo "FAIL: no runtime dir" >&2; exit 1; fi

# lock.sh and the state file agree: lock.sh imports the same rule (keyboards.py)
grep -q '^from keyboards import keyboards$' "$src/backends/lock.sh"
grep -q '^from keyboards import keyboards$' "$state"
# only the keyboards unit is wanted by every session; the lock unit stays per user (its toggle)
grep -q 'graphical-session.target.wants/omamobile-keyboards.service' "$src/install"
if grep -q 'NEEDED\|NOT_KEYBOARDS' "$src/backends/lock.sh" "$state"; then echo "FAIL: rule copied" >&2; exit 1; fi

# the watcher: subscribes first and writes once udevadm says it listens, then after each burst of events;
# exits non-zero when udevadm ends. Stand-ins for udevadm and the state writer.
mkdir -p "$tmp/w"; log=$tmp/w/log; : > "$log"
printf '#!/bin/bash\necho monitor >> "%s"\necho "monitor will print the received events for:"\necho "UDEV - the event which udev sends out after rule processing"\necho\nsleep 0.3\necho "UDEV  [1.0] remove   /devices/virtual/misc/uhid/input12/event12 (input)"\necho "UDEV  [1.1] remove   /devices/virtual/misc/uhid/input12 (input)"\nsleep 1.5\n' "$log" > "$tmp/w/udevadm"
printf '#!/bin/bash\necho "$1" >> "%s"\n' "$log" > "$tmp/w/state"
chmod +x "$tmp/w/udevadm" "$tmp/w/state"
if PATH=$tmp/w:$PATH OMAMOBILE_KEYBOARDS_STATE=$tmp/w/state bash "$src/libexec/omamobile-keyboards-watch" 2>/dev/null; then
  echo "FAIL: watcher exited 0 when udevadm ended" >&2; exit 1
fi
eq "$(tr '\n' ' ' < "$log")" 'monitor write write '
echo "ok - keyboards-state"
