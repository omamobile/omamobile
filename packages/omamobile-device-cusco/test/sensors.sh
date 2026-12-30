#!/bin/bash
# SPDX-License-Identifier: MIT
# The sensor proxy on a private bus, with a stand-in ssccli.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
lib=../omamobile-sensors/lib
if [[ ! -d $lib ]] || ! python3 -c 'import gi' 2>/dev/null || ! command -v dbus-run-session >/dev/null; then
  echo "skip - the sensor proxy needs omamobile-sensors, python-gobject and dbus"; exit 0
fi
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
fail() { echo "not ok - $*" >&2; exit 1; }
mkdir -p "$tmp/bin" "$tmp/bl/panel"; echo 0 > "$tmp/bl/panel/bl_power"
cat > "$tmp/bin/ssccli" <<'S'
#!/bin/bash
echo "$2" >> "$STATE/started"
trap 'echo "$2" >> "$STATE/stopped"; exit 0' TERM
if [[ $2 == light && ! -e $STATE/ready ]]; then touch "$STATE/ready"; exit 1; fi
while :; do
  case $2 in
    accelerometer) echo "Accelerometer sensor measurement: X=9.7 Y=-0.2 Z=0.3 m/s²" ;;
    light) echo "Light sensor measurement: 14.000000 Lux" ;;
    proximity) echo "Proximity sensor measurement: NEAR" ;;
    compass) echo "Compass sensor measurement: 41.422871 °" ;;
  esac
  sleep .2
done
S
chmod +x "$tmp/bin/ssccli"
cat > "$tmp/client.py" <<'P'
import os, sys, time
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
N, P = 'net.hadess.SensorProxy', '/net/hadess/SensorProxy'
def call(method, path=P, iface=N):
    bus.call_sync(N, path, iface, method, None, None, 0, 5000, None)
def get(prop, path=P, iface=N):
    return bus.call_sync(N, path, 'org.freedesktop.DBus.Properties', 'Get', GLib.Variant('(ss)', (iface, prop)), None, 0, 5000, None).unpack()[0]
def until(what, test, secs=12):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            if test(): return
        except GLib.Error: pass
        time.sleep(.1)
    sys.exit('not ok - ' + what)
def lines(name):
    try: return open(os.environ['STATE'] + '/' + name).read().split()
    except OSError: return []
until('the service answers', lambda: get('HasAccelerometer'))
if lines('started'): sys.exit('not ok - no sensor runs without a claim')
call('ClaimAccelerometer'); call('ClaimLight'); call('ClaimProximity'); call('ClaimCompass', P + '/Compass', N + '.Compass')
until('right edge up', lambda: get('AccelerometerOrientation') == 'right-up')
until('near', lambda: get('ProximityNear'))
until('heading', lambda: abs(get('CompassHeading', P + '/Compass', N + '.Compass') - 41.42) < .1)
until('light, after a first failure', lambda: get('LightLevel') == 14)
open(os.environ['OMAMOBILE_BACKLIGHT'] + '/panel/bl_power', 'w').write('4')
until('the accelerometer stops with the screen', lambda: lines('stopped') == ['accelerometer'])
open(os.environ['OMAMOBILE_BACKLIGHT'] + '/panel/bl_power', 'w').write('0')
until('and starts again', lambda: lines('started').count('accelerometer') == 2)
call('ReleaseLight')
until('a released sensor stops', lambda: 'light' in lines('stopped'))
P
STATE=$tmp OMAMOBILE_BACKLIGHT=$tmp/bl OMAMOBILE_SENSORS_LIB=$PWD/$lib PATH="$tmp/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 \
  dbus-run-session -- bash -c 'bin/omamobile-cusco-sensor-proxy --session & p=$!; python3 "$1"; r=$?; kill $p; wait $p; exit $r' _ "$tmp/client.py" || fail "sensor proxy"
[[ $(sort "$tmp/started" | uniq -c | awk '{ s += $1 } END { print s }') == $(($(wc -l < "$tmp/stopped") + 1)) ]] || fail "nothing is left running"
echo "ok - the sensors run only while claimed, and start again after a failure"
