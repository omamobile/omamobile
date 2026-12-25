// SPDX-License-Identifier: MIT
.pragma library

// What Back asks before it sends Escape. Escape goes to whatever has the
// keyboard focus, and some of the shell's surfaces never take it, on purpose:
// the permission sheet, fingerprint enrollment, the keyboard's language
// sheet, voice settings, and the home screen's edit mode and most of its
// sheets. Escape went through those to the app underneath, which, now that
// an app at its top level goes home on Back, went home under the sheet. And
// the on-screen keyboard is no window of any app: Back should put it away
// first, as on Android, for every app at once.
//
// So a surface that is open registers a handler here and takes itself off
// when it closes, and Back.qml asks before it sends anything. The order:
//
//   1. the on-screen keyboard (tier "keyboard"): hidden, nothing else sent;
//      before it, what sits on the keyboard (tier "on-keyboard": its
//      language sheet);
//   2. the topmost registered surface: the Overlay layer's first (tier
//      "overlay"), then the rest (tier "surface"); in each the one
//      registered last, since what opened last is on top;
//   3. Escape, to the focused window (Back.qml, when back() here says "").
//
// One Back does one thing. A handler that returns false didn't use it (its
// surface closed without saying so), and the next one is asked; one that
// throws is skipped the same way. A surface that closed is off the list, so
// it can never swallow a later Back.
//
// The pages that do take the keyboard (quick settings and its pages, recent
// apps, the drawer, the update sheet, Mobile network) register too: they
// take it on demand only, so whatever takes it from an open page took Back
// with it. They say so (takesKeyboard), because something that isn't ours
// can open over them and want the Escape: a polkit prompt, Omarchy's menu,
// a bar card. While one is up (layerEvent) such a page isn't asked.
//
// The same list answers the swipe up from the bottom edge (home(), asked by
// omamobile.launcher): a page's `home` closes it whatever level it is on.
//
// The plugins run in the shell's one QML engine, and a `.pragma library`
// script has one instance per engine for every file that imports it by the
// same URL: Back.qml imports it here, and the other plugins load
// BackLinkClient.qml from this folder, as the home screen reaches the drawer
// through omamobile.launcher's DrawerLink.js. Nothing depends on it: a
// plugin that can't load the client keeps what it did before.

var TIERS = { "on-keyboard": 4, keyboard: 3, overlay: 2, surface: 1 }

// The height of the page strip, which the launcher puts over an open page
// where its home strip isn't (logical px): the padding under a page's
// content, so it covers no button.
var HOME_BAND = 18

// How much of the bottom edge a page over the whole screen leaves to the
// strip under it now: the page strip's height, or as far up as the pill in
// the taller home strip, whichever strip is up (setBand, by the launcher).
var band = HOME_BAND
function setBand(px) {
  var next = px > 0 ? px : HOME_BAND
  if (next === band) return
  band = next
  notify()
}

// The back gesture's strips at the left and right edge, as wide as they are
// now (logical px, 0 when one is off or hidden; Back.qml). Quick settings and
// recent apps open on the same layer, over them, and took their touches.
var sides = { left: 0, right: 0 }
function setSides(left, right) {
  if (left === sides.left && right === sides.right) return
  sides = { left: left, right: right }
  notify()
}

var entries = []
var counter = 0
var others = {}
var watchers = []

// Surfaces of others that never want Back: the wallpaper, the bar, Omarchy's
// dock, toasts, the volume display and the on-screen keyboard. Our own are
// on the list above, or need no Back.
var FURNITURE = /^(omamobile-.*|omarchy-(background|bar|bar-.*|dock|dock-.*|notifications|osd|splash)|osk)$/

// One Hyprland event (Back.qml passes them on): what is mapped now that
// isn't ours, { namespace: count }. A surface mapped before the shell
// started isn't counted, and its close is ignored.
function layerEvent(event, data) {
  var ns = String(data || "").trim()
  if ((event !== "openlayer" && event !== "closelayer") || ns === "" || FURNITURE.test(ns)) return
  var n = (others[ns] || 0) + (event === "openlayer" ? 1 : -1)
  if (n > 0) others[ns] = n
  else delete others[ns]
  notify()
}

function notify() {
  for (var i = 0; i < watchers.length; i++) {
    try { watchers[i].fn() } catch (e) { }
  }
}

// fn() whenever pages() or a band may have changed, until owner unwatches.
function watch(owner, fn) { watchers.push({ owner: owner, fn: fn }) }
function unwatch(owner) { watchers = watchers.filter(function(w) { return w.owner !== owner }) }

function indexOf(owner) {
  for (var i = 0; i < entries.length; i++) if (entries[i].owner === owner) return i
  return -1
}

// owner: any object, the entry's identity. fn: the handler; true (or
// nothing) when it used the Back. tier: one of TIERS. name: for the log and
// `state`. home: closes the page fully for the home swipe, and returns false
// when it must stay open; or just false for a surface that has to be
// answered, which keeps the swipe from everything under it; nothing for one
// the swipe has no business with. takesKeyboard: see above. Registering
// again keeps the entry's place.
function register(owner, fn, tier, name, home, takesKeyboard) {
  if (owner === null || owner === undefined || typeof fn !== "function") return false
  var at = indexOf(owner)
  var rank = TIERS[tier] || TIERS.surface
  var entry = { owner: owner, fn: fn, rank: rank, name: String(name || ""), home: home,
                takesKeyboard: takesKeyboard === true, seq: at >= 0 ? entries[at].seq : ++counter }
  if (at >= 0) entries[at] = entry
  else entries.push(entry)
  notify()
  return true
}

function unregister(owner) {
  var keep = []
  for (var i = 0; i < entries.length; i++) if (entries[i].owner !== owner) keep.push(entries[i])
  var gone = keep.length !== entries.length
  entries = keep
  if (gone) notify()
  return gone
}

// The entries as Back asks them: by tier, the last registered first in each.
function ordered() {
  return entries.slice().sort(function(a, b) { return b.rank - a.rank || b.seq - a.seq })
}

function names() {
  return ordered().map(function(e) { return e.name || "surface" })
}

// One Back: the name of the entry that used it, or "" when none did and
// Escape is to be sent.
function back() {
  var list = ordered()
  for (var i = 0; i < list.length; i++) {
    // Still registered: an earlier handler may have closed this one too.
    if (indexOf(list[i].owner) < 0) continue
    // Something that isn't ours is over this page: the Escape is for it.
    if (list[i].takesKeyboard && Object.keys(others).length > 0) return ""
    var used = false
    try { used = list[i].fn() !== false } catch (e) { used = false }
    if (used) return list[i].name || "surface"
  }
  return ""
}

function isPage(e) { return typeof e.home === "function" }

// Something has to be answered first: a permission request, a fingerprint
// enrollment, a polkit prompt. The home swipe leaves it, and the page it is
// about, alone.
function unanswered() {
  return !!others["omarchy-polkit"] || entries.some(function(e) { return e.home === false })
}

// How many pages are open, also the ones the home swipe can't close now: a
// long swipe must not open recent apps over a page that waits on a prompt.
function openPages() { return entries.filter(isPage).length }

// How many open pages the home swipe can close now.
function pages() { return unanswered() ? 0 : openPages() }

// One home swipe: "closed" when every open page closed, "held" when one had
// to stay (what is under it then stays too), "" when no page was open.
function home() {
  var list = ordered().filter(isPage)
  if (list.length === 0) return ""
  if (unanswered()) return "held"
  for (var i = 0; i < list.length; i++) {
    if (indexOf(list[i].owner) < 0) continue
    try { if (list[i].home() === false) return "held" } catch (e) { }
  }
  return "closed"
}

// For the tests: start empty. The bands are the strips' and stay.
function clear() { entries = []; counter = 0; others = {}; notify() }
