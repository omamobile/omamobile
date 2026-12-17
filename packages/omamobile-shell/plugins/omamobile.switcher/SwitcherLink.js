// SPDX-License-Identifier: MIT
.pragma library

// Recent apps (omamobile.switcher), in reach of Launcher.qml without
// spawning `omarchy-shell` / `qs ipc` on every swipe-up gesture.

var switcher = null
var watchers = []

function notify() {
  for (var i = 0; i < watchers.length; i++) {
    try { watchers[i].fn(switcher) } catch (e) { }
  }
}

function publish(item) {
  switcher = item
  notify()
}

function withdraw(item) {
  if (switcher !== item) return
  switcher = null
  notify()
}

// fn(switcher) now, and again whenever the service comes or goes, until owner
// unwatches.
function watch(owner, fn) {
  watchers.push({ owner: owner, fn: fn })
  try { fn(switcher) } catch (e) { }
}

function unwatch(owner) {
  var keep = []
  for (var i = 0; i < watchers.length; i++)
    if (watchers[i].owner !== owner) keep.push(watchers[i])
  watchers = keep
}
