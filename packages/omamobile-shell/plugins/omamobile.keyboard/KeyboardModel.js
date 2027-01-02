// SPDX-License-Identifier: MIT
// The keyboard plugin's pure rules, shared by Keyboard.qml and
// test/keyboard-model.js (through the module.exports at the end).
//
// squeekboard shows itself when a text field takes focus (the input method
// activates) and hides when it leaves. A keyboard shown by hand (the pill's
// double tap, showKeyboard from a script: sm.puri.OSK0 SetVisible true) is
// different: squeekboard keeps a forced-visible override that only an input
// method change clears. Shown over an app with no text field, going home
// changes no input method, so the keyboard stayed up over the home screen
// (and a second double tap could re-show it on the way: "random"). So the
// plugin remembers that it showed the keyboard, and puts such a keyboard
// away when the home screen comes up. A keyboard squeekboard showed on its
// own is squeekboard's to hide when the field goes away. That doesn't always
// happen on the way home (seen on a Pixel 6a, going home from a terminal),
// so one that was up when the home screen came and hasn't gone LEFT_OVER_MS
// later is put away too. Only one that was up already: a keyboard that shows
// at home belongs to a field there, such as the drawer's search.

// Whether the keyboard is still one shown by hand after a visibility report
// from omamobile-osk-watch: hiding ends it, showing keeps what we knew.
function shownByHandAfter(shownByHand, visible) {
  return visible ? !!shownByHand : false
}

// The home screen is in front: the focused workspace holds no window (the
// launcher's dock shows then, its !appOnScreen).
function homeOnScreen(workspace) {
  if (!workspace || !workspace.toplevels) return false
  var list = workspace.toplevels.values !== undefined ? workspace.toplevels.values : workspace.toplevels
  return !!list && list.length === 0
}

// Hide now: a keyboard we showed, still up, over the home screen. Checked
// when any of the three changes, so the order (home first, or the show
// arriving after it) doesn't matter.
function shouldHide(shownByHand, visible, home) {
  return !!(shownByHand && visible && home)
}

// Asked when the home screen comes up, and again LEFT_OVER_MS later if the
// keyboard didn't change in between.
var LEFT_OVER_MS = 400

function mayBeLeftOver(visible, home) {
  return !!(visible && home)
}

// The workspace to give that keyboard back on: the app's, left for another,
// empty one. 0 when the app closed instead (home is its own workspace, now
// empty, or its workspace has no windows left): whatever opens there next is
// another app.
function leftOpenOn(lastAppWorkspace, homeWorkspace, windows) {
  return lastAppWorkspace > 0 && lastAppWorkspace !== homeWorkspace && windows.length > 0 ? lastAppWorkspace : 0
}

// A window's address, with or without 0x.
function windowAddress(address) {
  return String(address || "").trim().replace(/^0x/, "").toLowerCase()
}

// The addresses of a workspace's windows, and whether one is among them (the
// one a closewindow event names). When one of them closes, the keyboard is
// forgotten. The address alone wouldn't tell a later window from the app's:
// Hyprland's are pointers and come up again.
function windowsOn(workspaces, id) {
  var list = (workspaces && workspaces.values) || []
  for (var i = 0; i < list.length; i++) {
    if (!list[i] || list[i].id !== id || !list[i].toplevels) continue
    return (list[i].toplevels.values || []).map(function(w) { return windowAddress(w && w.address) })
  }
  return []
}
function holdsWindow(windows, address) {
  return windows.indexOf(windowAddress(address)) >= 0
}

// Back on that workspace first, with no other app in between (a change of
// app moves the focus, and squeekboard follows it again).
function shouldRestore(leftOpen, workspace, visible) {
  return leftOpen > 0 && workspace === leftOpen && !visible
}

// The pill's double tap: show the keyboard when it is down, hide it when
// it is up. Its visibility reaches the plugin a moment after a show or a
// hide (omamobile-osk-watch, on the session bus), so a second double tap
// soon after the first answered the old state and showed it again: within
// TOGGLE_SETTLE_MS of the last request, the opposite of that request wins.
var TOGGLE_SETTLE_MS = 1500

function toggleTarget(visible, lastRequest, msSinceRequest) {
  if (lastRequest === true || lastRequest === false) {
    if (Number(msSinceRequest) >= 0 && Number(msSinceRequest) < TOGGLE_SETTLE_MS) return !lastRequest
  }
  return !visible
}

// The language sheet (the keyboard's globe key). omamobile-keyboard-languages
// list prints {current, configured, sources: [{kind, name, label}],
// available: [{name, label}]}; anything else is no listing (null), and the
// sheet then shows nothing to pick rather than stale rows.
function parseListing(text) {
  var data
  try { data = JSON.parse(String(text || "")) } catch (e) { return null }
  if (!data || typeof data !== "object" || !Array.isArray(data.sources)) return null
  var clean = function(list) {
    return (Array.isArray(list) ? list : []).filter(function(r) {
      return r && typeof r.name === "string" && r.name !== ""
    }).map(function(r) {
      return { name: r.name, label: typeof r.label === "string" && r.label !== "" ? r.label : r.name }
    })
  }
  return {
    current: typeof data.current === "string" ? data.current : "",
    configured: Number(data.configured) || 0,
    sources: clean(data.sources),
    available: clean(data.available)
  }
}

// The sheet's first page: one row per language, the current one marked, a
// remove target on the others while more than one is configured, and "Add
// a language" when the keyboard has a layout that isn't on the list. A
// single language still gets its row (the globe always opens the sheet, so
// people find it).
function languageRows(listing) {
  if (!listing) return []
  var rows = listing.sources.map(function(s) {
    var current = s.name === listing.current
    return { kind: "language", name: s.name, label: s.label, current: current,
             removable: !current && listing.configured > 1 }
  })
  if (listing.available.length > 0) rows.push({ kind: "add", name: "", label: "Add a language", current: false, removable: false })
  return rows
}

// The add page: the keyboard's other layouts; a tap adds one and switches.
function addRows(listing) {
  if (!listing) return []
  return listing.available.map(function(a) {
    return { kind: "language", name: a.name, label: a.label, current: false, removable: false }
  })
}

if (typeof module !== "undefined") {
  module.exports = { shownByHandAfter: shownByHandAfter, homeOnScreen: homeOnScreen, shouldHide: shouldHide,
                     LEFT_OVER_MS: LEFT_OVER_MS, mayBeLeftOver: mayBeLeftOver,
                     leftOpenOn: leftOpenOn, shouldRestore: shouldRestore,
                     windowsOn: windowsOn, holdsWindow: holdsWindow,
                     TOGGLE_SETTLE_MS: TOGGLE_SETTLE_MS, toggleTarget: toggleTarget,
                     parseListing: parseListing, languageRows: languageRows, addRows: addRows }
}
