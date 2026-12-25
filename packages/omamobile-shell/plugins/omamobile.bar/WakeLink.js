// SPDX-License-Identifier: MIT
.pragma library

// Shared resume notification for plugins in the shell's QML engine.
// Quickshell's SystemClock waits on a CLOCK_MONOTONIC QTimer that pauses
// during s2idle/deep suspend; toggling `waking` off and back on after
// logind's PrepareForSleep(false) forces SystemClock to re-read the wall
// clock immediately on wake without polling during sleep.

var watchers = []
var count = 0

function notify() {
  count += 1
  for (var i = 0; i < watchers.length; i++) {
    try { watchers[i].fn(count) } catch (e) { }
  }
}

function watch(owner, fn) {
  if (!owner || typeof fn !== "function") return false
  unwatch(owner)
  watchers.push({ owner: owner, fn: fn })
  return true
}

function unwatch(owner) {
  var keep = []
  for (var i = 0; i < watchers.length; i++)
    if (watchers[i].owner !== owner) keep.push(watchers[i])
  watchers = keep
}

function clear() {
  watchers = []
  count = 0
}
