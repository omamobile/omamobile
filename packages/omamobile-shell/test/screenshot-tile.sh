#!/bin/bash
# SPDX-License-Identifier: MIT
# Quick Settings' deferred screenshot helper must skip the capture when the
# display turns off during the 450 ms sheet-dismiss delay, and fail open when
# display probes fail.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin" "$t/sys/class/backlight/panel"
log=$t/calls

cat >"$t/bin/omarchy-hw-display" <<'STUB'
#!/bin/bash
echo panel
STUB
cat >"$t/bin/hyprctl" <<STUB
#!/bin/bash
cat "$t/monitors.json"
STUB
cat >"$t/bin/omarchy-capture-screenshot" <<STUB
#!/bin/bash
echo "\$*" >>"$log"
STUB
chmod +x "$t"/bin/*

export PATH="$t/bin:$PATH" OMAMOBILE_KEYS_SYSFS="$t/sys"
fail() { printf 'not ok - %s\n' "$1" >&2; cat "$log" >&2 2>/dev/null; exit 1; }

grep -c 'root.scriptPath("screenshot.sh")' "$here/plugins/omamobile.quicksettings/QuickSettings.qml" >/dev/null \
  || fail "QuickSettings.qml triggers screenshot through screenshot.sh"

: >"$log"; echo 0 >"$t/sys/class/backlight/panel/bl_power"
echo '[{"dpmsStatus": true}]' >"$t/monitors.json"
sh "$here/plugins/omamobile.quicksettings/screenshot.sh"
[[ $(cat "$log") == "fullscreen" ]] || fail "takes fullscreen shot when panel and DPMS are on"

: >"$log"; echo 4 >"$t/sys/class/backlight/panel/bl_power"
echo '[{"dpmsStatus": true}]' >"$t/monitors.json"
sh "$here/plugins/omamobile.quicksettings/screenshot.sh"
[[ ! -s $log ]] || fail "skips shot when bl_power is off"

: >"$log"; echo 0 >"$t/sys/class/backlight/panel/bl_power"
echo '[{"dpmsStatus": false}]' >"$t/monitors.json"
sh "$here/plugins/omamobile.quicksettings/screenshot.sh"
[[ ! -s $log ]] || fail "skips shot when DPMS is off even if bl_power is 0"

# Fail open if display/hyprctl probes are missing or unreadable.
rm -f "$t/sys/class/backlight/panel/bl_power"
cat >"$t/bin/hyprctl" <<'STUB'
#!/bin/bash
exit 1
STUB
chmod +x "$t/bin/hyprctl"
: >"$log"
sh "$here/plugins/omamobile.quicksettings/screenshot.sh"
[[ $(cat "$log") == "fullscreen" ]] || fail "fails open when probes are unavailable"

echo "ok - Quick Settings screenshot checks panel power and DPMS before capturing"
