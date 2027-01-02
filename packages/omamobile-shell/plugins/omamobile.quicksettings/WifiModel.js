// SPDX-License-Identifier: MIT
// Pure helpers for the Wi-Fi picker (WifiPanel.qml). Nothing here touches a
// QObject's methods: rows are plain snapshots, so the QML side can rebuild
// its list without holding live WifiNetwork wrappers (NetworkManager churn
// can destroy those under a delegate; Omarchy's network panel found the same).
// Node runs these in test/wifi-model.js through the module.exports below.

var ICONS = ["󰤯", "󰤟", "󰤢", "󰤥", "󰤨"]

// The Wi-Fi device by type: a connected one wins, then a managed primary
// interface (skipping auxiliary virtual radios such as aware_nmi0 or p2p-*).
function isAuxiliaryDevice(device) {
  var name = String((device && device.name) || "")
  return /^(?:aware_|p2p-)/.test(name)
}

function findDevice(devices, wifiType) {
  var list = devices || []
  var managedPrimary = null
  var managedFallback = null
  var fallback = null
  for (var i = 0; i < list.length; i++) {
    var device = list[i]
    if (!device || device.type !== wifiType) continue
    if (device.connected) return device
    var managed = device.nmManaged !== false
    if (managed && !isAuxiliaryDevice(device)) {
      if (!managedPrimary) managedPrimary = device
    } else if (managed) {
      if (!managedFallback) managedFallback = device
    } else if (!fallback) {
      fallback = device
    }
  }
  return managedPrimary || managedFallback || fallback
}

// WifiNetwork.signalStrength is 0..1; rows carry a whole percentage.
function signalPercent(strength) {
  var value = Number(strength)
  if (!isFinite(value) || value <= 0) return 0
  return Math.max(0, Math.min(100, Math.round(value * 100)))
}

// 0..4 bars, the same buckets as the status bar and Omarchy's panel.
function signalBucket(percent) {
  var value = Number(percent) || 0
  return Math.max(0, Math.min(4, Math.ceil(value / 20) - 1))
}

function wifiIcon(percent) {
  return ICONS[signalBucket(percent)]
}

// Open and OWE (Enhanced Open) need no password. Unknown security counts as
// secured, the conservative side.
function requiresCredentials(security, openSecurity, oweSecurity) {
  return security !== openSecurity && security !== oweSecurity
}

// One list row from a WifiNetwork-shaped object; primitives only.
function wifiRow(network, openSecurity, oweSecurity) {
  if (!network || !network.name) return null
  return {
    ssid: String(network.name),
    signal: signalPercent(network.signalStrength),
    secured: requiresCredentials(network.security, openSecurity, oweSecurity),
    connected: !!network.connected,
    known: !!network.known,
    changing: !!network.stateChanging
  }
}

// Strongest first; equal signal falls back to the name so rows don't
// shuffle between scans.
function sortBySignal(rows) {
  var list = Array.isArray(rows) ? rows.slice() : []
  list.sort(function(a, b) {
    if (b.signal !== a.signal) return b.signal - a.signal
    return a.ssid.toLowerCase() < b.ssid.toLowerCase() ? -1 : a.ssid.toLowerCase() > b.ssid.toLowerCase() ? 1 : 0
  })
  return list
}

// Networks -> { connected: row|null, available: [rows] }. Hidden SSIDs are
// dropped; one SSID seen twice keeps the connected (else strongest) copy.
function buildRows(networks, openSecurity, oweSecurity) {
  var bySsid = {}
  var list = networks || []
  for (var i = 0; i < list.length; i++) {
    var row = wifiRow(list[i], openSecurity, oweSecurity)
    if (!row) continue
    var seen = bySsid[row.ssid]
    if (!seen || row.connected || (!seen.connected && row.signal > seen.signal)) bySsid[row.ssid] = row
  }
  var connected = null
  var available = []
  for (var ssid in bySsid) {
    if (bySsid[ssid].connected && !connected) connected = bySsid[ssid]
    else available.push(bySsid[ssid])
  }
  return { connected: connected, available: sortBySignal(available) }
}

// Split one `nmcli -t` line on unescaped colons; nmcli escapes ':' and '\'.
function splitTerse(line) {
  var fields = []
  var current = ""
  var text = String(line || "")
  for (var i = 0; i < text.length; i++) {
    var ch = text[i]
    if (ch === "\\" && i + 1 < text.length) { current += text[++i]; continue }
    if (ch === ":") { fields.push(current); current = ""; continue }
    current += ch
  }
  fields.push(current)
  return fields
}

// `nmcli -t -f NAME,UUID,TYPE connection show` -> saved Wi-Fi profiles.
function parseSavedConnections(text) {
  var saved = []
  var lines = String(text || "").split("\n")
  for (var i = 0; i < lines.length; i++) {
    if (!lines[i]) continue
    var fields = splitTerse(lines[i])
    if (fields.length < 3 || fields[2] !== "802-11-wireless" || !fields[0]) continue
    saved.push({ name: fields[0], uuid: fields[1] })
  }
  return saved
}

// Saved profiles with no network in range, by name. NetworkManager names a
// profile after its SSID unless someone renamed it, so the name is the match.
function savedOutOfRange(saved, rows) {
  var visible = {}
  var list = rows || []
  for (var i = 0; i < list.length; i++) if (list[i]) visible[list[i].ssid] = true
  var result = []
  var seen = {}
  var profiles = saved || []
  for (var j = 0; j < profiles.length; j++) {
    var name = profiles[j].name
    if (visible[name] || seen[name]) continue
    seen[name] = true
    result.push(profiles[j])
  }
  result.sort(function(a, b) { return a.name.toLowerCase() < b.name.toLowerCase() ? -1 : 1 })
  return result
}

// What a tap on a row does: "details" (connected: the action sheet),
// "connect" (open or saved) or "password" (secured and unsaved).
function tapAction(row) {
  if (!row) return ""
  if (row.connected) return "details"
  if (!row.secured || row.known) return "connect"
  return "password"
}

// Long-press actions for a row, in sheet order.
function longPressActions(row) {
  var actions = []
  if (!row) return actions
  if (row.connected) actions.push("disconnect")
  if (row.known || row.connected) actions.push("forget")
  return actions
}

// tr: the QML's catalog lookup (key, English), as TilesModel.label's.
function english(key, text) { return text }

function rowStatus(row, busyKind, failure, tr) {
  var t = tr || english
  if (!row) return ""
  if (failure) return failure
  if (busyKind === "connect") return t("wifi.connecting", "Connecting…")
  if (busyKind === "disconnect") return t("wifi.disconnecting", "Disconnecting…")
  if (busyKind === "forget") return t("wifi.forgetting", "Forgetting…")
  if (row.connected) return t("wifi.connected", "Connected")
  if (row.known) return t("wifi.saved", "Saved")
  return row.secured ? t("wifi.secured", "Secured") : t("wifi.open", "Open")
}

// ConnectionFailReason -> message. `reasons` maps the enum's names to its
// values so this stays plain JS.
function failureMessage(reason, needsCredentials, reasons, tr) {
  var t = tr || english
  var r = reasons || {}
  if (needsCredentials && (reason === r.NoSecrets || reason === r.WifiAuthTimeout)) return t("wifi.wrongPassword", "Wrong password")
  if (reason === r.WifiNetworkLost) return t("wifi.outOfRange", "Network out of range")
  if (reason === r.WifiClientDisconnected) return t("wifi.disconnected", "Disconnected")
  if (reason === r.WifiClientFailed) return t("wifi.connectionFailed", "Connection failed")
  return t("wifi.couldNotConnect", "Couldn't connect")
}

// A wrong password reopens the password sheet so it can be typed again.
function shouldReprompt(reason, needsCredentials, reasons) {
  var r = reasons || {}
  return !!needsCredentials && (reason === r.NoSecrets || reason === r.WifiAuthTimeout)
}

// The nmcli fallback for a Quickshell without WifiNetwork.connectWithPsk.
// The password is never an argument: `--ask` makes nmcli read it from stdin.
function nmcliConnectArgv(ssid, ifname) {
  var argv = ["nmcli", "--ask", "device", "wifi", "connect", String(ssid)]
  if (ifname) argv.push("ifname", String(ifname))
  return argv
}

function nmcliFailureMessage(stderr, tr) {
  var t = tr || english
  var text = String(stderr || "")
  if (/secrets were required|802-1x|psk|password|authentication/i.test(text)) return t("wifi.wrongPassword", "Wrong password")
  if (/no network with ssid/i.test(text)) return t("wifi.outOfRange", "Network out of range")
  return t("wifi.couldNotConnect", "Couldn't connect")
}

// The picker's one flat list: section headers, network rows and saved
// profiles out of range. Every entry has every field, so delegates never
// read undefined.
function entry(kind, fields) {
  var e = { kind: kind, text: "", ssid: "", signal: 0, secured: false, connected: false, known: false, changing: false, uuid: "" }
  for (var key in fields) e[key] = fields[key]
  return e
}

function listEntries(rows, saved, wifiOn, tr) {
  var t = tr || english
  var entries = []
  if (!wifiOn) return entries
  var value = rows || { connected: null, available: [] }
  if (value.connected) {
    entries.push(entry("header", { text: t("wifi.connected", "Connected") }))
    entries.push(entry("network", value.connected))
  }
  entries.push(entry("header", { text: t("wifi.available", "Available networks") }))
  var available = value.available || []
  for (var i = 0; i < available.length; i++) entries.push(entry("network", available[i]))
  if (available.length === 0) entries.push(entry("empty", { text: t("wifi.searching", "Searching for networks…") }))
  var profiles = saved || []
  if (profiles.length > 0) {
    entries.push(entry("header", { text: t("wifi.savedOutOfRange", "Saved, not in range") }))
    for (var j = 0; j < profiles.length; j++)
      entries.push(entry("saved", { ssid: profiles[j].name, uuid: profiles[j].uuid, known: true }))
  }
  return entries
}

// Rows reassign the list model only when something visible changed, so a
// row being pressed isn't rebuilt under the finger.
function sameRows(a, b) {
  return JSON.stringify(a || null) === JSON.stringify(b || null)
}

// Stable identity for a list entry across scans so scroll anchoring survives
// signal updates, additions, removals, and reordering.
function entryKey(row) {
  if (!row) return ""
  if (row.kind === "network" || row.kind === "saved") return row.kind + ":" + row.ssid
  return String(row.kind || "") + ":" + String(row.text || "")
}

function entryHeight(row, heights) {
  var h = heights || {}
  if (row && row.kind === "header") return h.header || 36
  if (row && row.kind === "empty") return h.empty || 48
  return h.row || 64
}

// Locate the first visible entry and sub-row offset for a scroll position
// relative to originY. Used when ListView has not laid out an item at
// contentY yet and for pure-JS tests.
function findScrollAnchor(entries, scrollOffset, heights) {
  var list = entries || []
  var offset = Number(scrollOffset) || 0
  if (list.length === 0 || offset <= 0) return { index: -1, subOffset: 0 }
  var y = 0
  for (var i = 0; i < list.length; i++) {
    var h = entryHeight(list[i], heights)
    if (y + h > offset) return { index: i, subOffset: Math.max(0, offset - y) }
    y += h
  }
  var last = list.length - 1
  var lastH = entryHeight(list[last], heights)
  return { index: last, subOffset: Math.max(0, Math.min(lastH, offset - (y - lastH))) }
}

// Map an anchor from the previous model into the rebuilt model. Keeps the
// anchored row at the same sub-row offset if it survived, or falls back to
// the nearest surviving neighbor so removals don't jump back to the top.
function resolveScrollAnchor(prevEntries, nextEntries, anchorIndex, subOffset) {
  var prev = prevEntries || []
  var next = nextEntries || []
  if (anchorIndex < 0 || anchorIndex >= prev.length || next.length === 0) {
    return { index: -1, subOffset: 0 }
  }
  var nextIndexByKey = {}
  for (var i = 0; i < next.length; i++) {
    var key = entryKey(next[i])
    if (key && nextIndexByKey[key] === undefined) nextIndexByKey[key] = i
  }
  var anchorKey = entryKey(prev[anchorIndex])
  if (anchorKey && nextIndexByKey[anchorKey] !== undefined) {
    return { index: nextIndexByKey[anchorKey], subOffset: Math.max(0, Number(subOffset) || 0) }
  }
  for (var j = anchorIndex + 1; j < prev.length; j++) {
    var fwdKey = entryKey(prev[j])
    if (fwdKey && nextIndexByKey[fwdKey] !== undefined) {
      return { index: nextIndexByKey[fwdKey], subOffset: 0 }
    }
  }
  for (var k = anchorIndex - 1; k >= 0; k--) {
    var backKey = entryKey(prev[k])
    if (backKey && nextIndexByKey[backKey] !== undefined) {
      return { index: nextIndexByKey[backKey], subOffset: 0 }
    }
  }
  return { index: -1, subOffset: 0 }
}

function preservedScrollOffset(prevEntries, nextEntries, scrollOffset, viewportHeight, heights) {
  var offset = Number(scrollOffset) || 0
  if (offset <= 0) return 0
  var next = nextEntries || []
  if (next.length === 0) return 0
  var found = findScrollAnchor(prevEntries, offset, heights)
  var anchor = resolveScrollAnchor(prevEntries, next, found.index, found.subOffset)
  if (anchor.index < 0) return 0
  var y = 0
  for (var i = 0; i < anchor.index; i++) y += entryHeight(next[i], heights)
  var total = y
  for (var j = anchor.index; j < next.length; j++) total += entryHeight(next[j], heights)
  var maxOffset = viewportHeight > 0 ? Math.max(0, total - viewportHeight) : total
  return Math.max(0, Math.min(maxOffset, y + anchor.subOffset))
}

if (typeof module !== "undefined") {
  module.exports = {
    findDevice: findDevice,
    signalPercent: signalPercent,
    signalBucket: signalBucket,
    wifiIcon: wifiIcon,
    requiresCredentials: requiresCredentials,
    wifiRow: wifiRow,
    sortBySignal: sortBySignal,
    buildRows: buildRows,
    splitTerse: splitTerse,
    parseSavedConnections: parseSavedConnections,
    savedOutOfRange: savedOutOfRange,
    tapAction: tapAction,
    longPressActions: longPressActions,
    rowStatus: rowStatus,
    failureMessage: failureMessage,
    shouldReprompt: shouldReprompt,
    nmcliConnectArgv: nmcliConnectArgv,
    nmcliFailureMessage: nmcliFailureMessage,
    listEntries: listEntries,
    sameRows: sameRows,
    entryKey: entryKey,
    entryHeight: entryHeight,
    findScrollAnchor: findScrollAnchor,
    resolveScrollAnchor: resolveScrollAnchor,
    preservedScrollOffset: preservedScrollOffset
  }
}
