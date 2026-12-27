// SPDX-License-Identifier: MIT
.pragma library

// Quick settings, in reach of the status bar's pull and the home screen's
// swipe down, so the sheet moves with a finger that is on another surface.
// It works as omamobile.launcher's DrawerLink.js does (which says why):
// QuickSettings.qml publishes its root here, and the others reach it through
// ShadeLinkClient.qml, beside this file. The sheet's calls are
// gesturePrepare(), gestureBegin(), gestureMove(px down) and gestureEnd().
//
// Nothing depends on it: without it both still open the sheet through the
// host.

var shade = null
var watchers = []

function notify() {
  for (var i = 0; i < watchers.length; i++) {
    try { watchers[i].fn(shade) } catch (e) { }
  }
}

function publish(item) {
  shade = item
  notify()
}

function withdraw(item) {
  if (shade !== item) return
  shade = null
  notify()
}

// fn(shade) now, and again whenever the sheet comes or goes, until owner
// unwatches.
function watch(owner, fn) {
  watchers.push({ owner: owner, fn: fn })
  try { fn(shade) } catch (e) { }
}

function unwatch(owner) {
  var keep = []
  for (var i = 0; i < watchers.length; i++)
    if (watchers[i].owner !== owner) keep.push(watchers[i])
  watchers = keep
}
