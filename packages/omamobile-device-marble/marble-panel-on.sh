#!/bin/sh
# SPDX-License-Identifier: MIT
# marble: Visionox 36_0d_0b DSI panel lights reliably after one fb0 blank/unblank
# cycle and explicit backlight level before the Wayland compositor starts.
fb=/sys/class/graphics/fb0/blank
for i in $(seq 30); do
  [ -w "$fb" ] && break
  sleep 0.5
done
if [ -w "$fb" ]; then
  echo 1 > "$fb" 2>/dev/null || true
  sleep 1
  echo 0 > "$fb" 2>/dev/null || true
  sleep 0.5
fi
for bl in /sys/class/backlight/*/brightness; do
  [ -w "$bl" ] && echo 2600 > "$bl" 2>/dev/null || true
done
exit 0
