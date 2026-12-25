// SPDX-License-Identifier: MIT
// Node tests for plugins/omamobile.bar/StatusModel.js: the mobile network
// and the call chip. Run by test/all.
"use strict"
const assert = require("assert")
const path = require("path")
const M = require(path.join(__dirname, "../plugins/omamobile.bar/StatusModel.js"))
const cp = (c) => String.fromCodePoint(c)

assert.strictEqual(M.cellGlyph(null), "", "no watcher, no icon")
assert.strictEqual(M.cellGlyph(M.parseCell('{"modem":false,"state":"none"}')), "", "no modem, no icon")
const c = (o) => Object.assign({ modem: true, state: "registered", strength: -1, tech: "LTE", roaming: false }, o)
assert.strictEqual(M.cellGlyph(c({ state: "no-sim" })), cp(0xF0783))
assert.strictEqual(M.cellText(c({ state: "no-sim" })), "No SIM")
assert.strictEqual(M.cellText(c({ state: "locked" })), "SIM locked")
assert.strictEqual(M.cellGlyph(c({ state: "off" })), cp(0xF001D), "radio off is the airplane")
assert.strictEqual(M.cellGlyph(c({ state: "searching" })), cp(0xF08BF))
assert.strictEqual(M.cellText(c({ state: "searching" })), "")
assert.strictEqual(M.cellGlyph(c({})), cp(0xF08BF), "registered with no reading: empty bars, not off")
assert.strictEqual(M.cellGlyph(c({ strength: 90 })), cp(0xF08BE))
assert.strictEqual(M.cellText(c({})), "LTE")
assert.strictEqual(M.cellText(c({ roaming: true })), "LTE R")
assert.strictEqual(M.cellText(c({ tech: "", roaming: true })), "R")
assert.strictEqual(M.parseCell("nope"), null)
assert.strictEqual(M.cellGlyph(c({ state: "connected", strength: 90, data: false })), cp(0xF0783), "mobile data off: crossed out, as the tile")
assert.strictEqual(M.cellGlyph(c({ state: "connected", strength: 90, data: true })), cp(0xF08BE))
assert.strictEqual(M.cellGlyph(M.parseCell('{"modem":true,"state":"connected","strength":90,"tech":"LTE"}')), cp(0xF08BE), "a watcher without data: the bars")
assert.strictEqual(M.parseCell('{"modem":true,"state":"connected","data":false}').data, false)
assert.strictEqual(M.cellText(c({ state: "connected", data: false })), "LTE", "the network type stays beside it")
console.log("ok - status model: the mobile network's icon and words")

const now = 1760000000000
const line = (calls) => JSON.stringify({ agent: true, calls: calls })
assert.strictEqual(M.callChip(line([]), now), "")
assert.strictEqual(M.callChip(line([{ id: "a", state: "ringing-in" }]), now), "", "a ringing call has the card, not the chip")
assert.strictEqual(M.callChip(line([{ id: "a", state: "active", answeredMs: now - 83000 }]), now), "1:23")
assert.strictEqual(M.callChip(line([{ id: "a", state: "dialing" }]), now), "Calling")
assert.strictEqual(M.callChip(line([{ id: "a", state: "held" }]), now), "On hold")
assert.strictEqual(M.callChip(JSON.stringify({ agent: false, calls: [{ id: "a", state: "active", answeredMs: 1 }] }), now), "")
assert.strictEqual(M.callChip("bad", now), null, "a bad line keeps the chip as it was")
assert.strictEqual(M.elapsed(3725000), "1:02:05")
console.log("ok - status model: the call chip")

assert.strictEqual(M.stampOf("1760000000123-4.json"), 1760000000123)
assert.strictEqual(M.stampOf("notes.json"), 0)
assert.strictEqual(M.parseStamp(" 1760000000000\n"), 1760000000000)
assert.strictEqual(M.parseStamp("junk"), 0)
assert.strictEqual(M.parseStamp(undefined), 0)
const files = ["1000-1.json", "2000-2.json", "3000-3.json", "3000-3.json.tmp"]
assert.strictEqual(M.unreadCount(files, 0), 3, "nothing seen yet: every history file")
assert.strictEqual(M.unreadCount(files, "2000"), 1, "only what arrived after the newest one the shade showed")
assert.strictEqual(M.unreadCount(files, 3000), 0)
assert.strictEqual(M.unreadCount([], 0), 0)
// A swipe in the shade forgets one history file: the count follows the
// directory, one fewer if that one was unread, the same if it was seen.
assert.strictEqual(M.unreadCount(files.filter((f) => f !== "3000-3.json"), "2000"), 0, "the unread one forgotten")
assert.strictEqual(M.unreadCount(files.filter((f) => f !== "1000-1.json"), "2000"), 1, "a seen one forgotten")
console.log("ok - status model: unread notifications")

// Omarchy 4.5: history.json, a JSON array of rows with `ts` in seconds (as
// 4.5.0-3's Store.closedEntry writes them); the shade's mark is the newest
// ts it showed, in milliseconds.
const hist45 = JSON.stringify([{ key: "n3", ts: 3, closed_ts: 9, closed_reason: "dismissed" },
                               { key: "n2", ts: 2.0004, closed_ts: 8, closed_reason: "expired" },
                               { key: "n1", ts: 1, closed_ts: 7, closed_reason: "dismissed" }]) + "\n"
assert.strictEqual(M.unreadStored(hist45, 0), 3, "nothing seen yet: every history row")
assert.strictEqual(M.unreadStored(hist45, "2000"), 1, "only what arrived after the newest one the shade showed")
assert.strictEqual(M.unreadStored(hist45, 3000), 0)
assert.strictEqual(M.unreadStored(JSON.stringify([{ ts: 1.9996 }]), 2000), 0, "rounded as the shade rounds")
assert.strictEqual(M.unreadStored("", 0), 0, "the empty file the service creates")
assert.strictEqual(M.unreadStored("[]\n", 0), 0)
assert.strictEqual(M.unreadStored("{\"ts\": 5}", 0), 0, "not an array")
assert.strictEqual(M.unreadStored(JSON.stringify({ length: 1, 0: { ts: 5 } }), 0), 0, "not an array, even one that looks like it")
assert.strictEqual(M.unreadStored("[{\"ts\": 5", 0), 0, "torn")
assert.strictEqual(M.unreadStored(JSON.stringify([null, 4, { ts: "x" }, { ts: -1 }, {}, { ts: 5 }]), 0), 1)
assert.strictEqual(M.unreadStored(undefined, 0), 0)
console.log("ok - status model: unread notifications on Omarchy 4.5")
// shell.json bar.batteryStyle and bar.statusIcons.
assert.strictEqual(M.batteryStyle(undefined), "icon-percent", "no config: icon and number, as before")
assert.strictEqual(M.batteryStyle({}), "icon-percent")
assert.strictEqual(M.batteryStyle({ showBatteryPercent: false }), "icon", "the older switch still counts")
assert.strictEqual(M.batteryStyle({ showBatteryPercent: true }), "icon-percent")
for (const s of ["icon", "percent", "icon-percent", "horizontal", "horizontal-percent"])
  assert.strictEqual(M.batteryStyle({ batteryStyle: s, showBatteryPercent: false }), s, "the style wins over the older switch")
assert.strictEqual(M.batteryStyle({ batteryStyle: "round" }), "icon-percent", "an unknown style is the default")
assert.strictEqual(M.batteryStyle({ batteryStyle: 3, showBatteryPercent: false }), "icon")
assert.strictEqual(M.iconShown(undefined, "bluetooth"), true)
assert.strictEqual(M.iconShown({ statusIcons: { bluetooth: false } }, "bluetooth"), false)
assert.strictEqual(M.iconShown({ statusIcons: { bluetooth: false } }, "wifi"), true)
assert.strictEqual(M.iconShown({ statusIcons: { wifi: "no" } }, "wifi"), true, "only false hides")
assert.strictEqual(M.iconShown({ statusIcons: null }, "cell"), true)
// Every charging glyph differs from the plain one at the same level (it
// carries the bolt), so the icon styles show it without a side bolt.
for (let p = 0; p <= 100; p += 5)
  assert.notStrictEqual(M.batteryIcon(p, true, false), M.batteryIcon(p, false, false), "charging glyph at " + p)
assert.strictEqual(M.boltGlyph(), cp(0xF140B))
assert.strictEqual(M.batteryLow(10, false), true)
assert.strictEqual(M.batteryLow(10, true), false, "charging is never the low colour")
assert.strictEqual(M.batteryLow(11, false), false)
assert.strictEqual(M.batteryLow(-1, false), false, "no reading is not low")
assert.deepStrictEqual(M.parseCutout('{"left": 56}'), { left: 56 })
assert.deepStrictEqual(M.parseCutout('{"left": 40, "right": 30}'), { left: 40, right: 30 })
assert.deepStrictEqual(M.parseCutout('{"left": "56", "right": -4}'), {}, "only positive numbers")
assert.deepStrictEqual(M.parseCutout("not json"), {})
assert.deepStrictEqual(M.parseCutout(""), {}, "no device file")
console.log("ok - status model: battery styles, icon switches, the bolt, cutout insets")

const WIFI = 1, WIRED = 2
const awareUnmanaged = { type: WIFI, connected: false, nmManaged: false, name: "aware_nmi0" }
const p2pManaged = { type: WIFI, connected: false, nmManaged: true, name: "p2p-dev-wlan0" }
const wlan0 = { type: WIFI, connected: false, nmManaged: true, name: "wlan0" }
const wiredConn = { type: WIRED, connected: true, name: "eth0" }
assert.strictEqual(M.findDevice([wiredConn, awareUnmanaged, p2pManaged, wlan0], WIFI), wlan0)
assert.strictEqual(M.findDevice([awareUnmanaged], WIFI), awareUnmanaged)
console.log("ok - status model: managed primary Wi-Fi selection")

// Wi-Fi signal bucket hysteresis (+-5% deadband around 20/40/60/80)
for (const [strength, level] of [[0, 0], [1, 0], [20, 0], [21, 1], [40, 1], [41, 2], [60, 2], [61, 3], [80, 3], [81, 4], [100, 4]]) {
  assert.strictEqual(M.wifiLevel(strength), level, "wifiLevel at " + strength)
  assert.strictEqual(M.wifiLevelWithHysteresis(strength), level, "omitted prevLevel at " + strength)
  assert.strictEqual(M.wifiLevelWithHysteresis(strength, -1), level, "-1 prevLevel at " + strength)
  assert.strictEqual(M.wifiLevelWithHysteresis(strength, null), level, "null prevLevel at " + strength)
}
assert.strictEqual(M.wifiLevel(NaN), 0, "NaN maps to 0")
assert.strictEqual(M.wifiLevel(-10), 0, "negative maps to 0")
assert.strictEqual(M.wifiLevel(120), 4, ">100 clamps to 4")
for (const [prev, boundary] of [[0, 20], [1, 40], [2, 60], [3, 80]]) {
  assert.strictEqual(M.wifiLevelWithHysteresis(boundary + 5, prev), prev, "upward hold at " + (boundary + 5))
  assert.strictEqual(M.wifiLevelWithHysteresis(boundary + 6, prev), prev + 1, "upward cross at " + (boundary + 6))
}
for (const [prev, boundary] of [[1, 20], [2, 40], [3, 60], [4, 80]]) {
  assert.strictEqual(M.wifiLevelWithHysteresis(boundary - 5, prev), prev, "downward hold at " + (boundary - 5))
  assert.strictEqual(M.wifiLevelWithHysteresis(boundary - 6, prev), prev - 1, "downward cross at " + (boundary - 6))
}
assert.strictEqual(M.wifiLevelWithHysteresis(86, 0), 4, "multi-bucket jump upward")
assert.strictEqual(M.wifiLevelWithHysteresis(14, 4), 0, "multi-bucket jump downward")
let barLevel = M.wifiLevelWithHysteresis(40, -1)
assert.strictEqual(barLevel, 1)
for (const sample of [41, 39, 44, 45, 40, 38, 42]) {
  barLevel = M.wifiLevelWithHysteresis(sample, barLevel)
  assert.strictEqual(barLevel, 1, "bar jitter stays at 1 for " + sample)
}
barLevel = M.wifiLevelWithHysteresis(46, barLevel)
assert.strictEqual(barLevel, 2)
assert.strictEqual(M.wifiIcon(41), "󰤢", "wifiIcon without prevLevel stays backwards compatible")
assert.strictEqual(M.wifiIcon(41, 1), "󰤟", "wifiIcon with prevLevel honors hysteresis")
assert.strictEqual(M.networkIcon("wifi", 41), "󰤢", "networkIcon 2-arg call stays backwards compatible")
assert.strictEqual(M.networkIcon("wifi", 41, "full", 1), "󰤟", "networkIcon honors hysteresis when full")
console.log("ok - status model: Wi-Fi signal hysteresis")

// /proc/net/wireless fallback parser and unavailability latch
const procSample = [
  "Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE",
  " face | tus | link level noise |  nwid  crypt   frag  retry   misc | beacon | 22",
  " wlan0: 0000   46.  -64.  -256        0      0      0      0      0        0",
  " wlan1: 0000    0.  -70.  -256        0      0      0      0      0        0",
  " wlan2: 0000    0. -105.  -256        0      0      0      0      0        0",
  " wlan3: 0000    0.  -30.  -256        0      0      0      0      0        0"
].join("\n")
assert.strictEqual(M.parseProcNetWireless(procSample, "wlan0"), 66)
assert.strictEqual(M.parseProcNetWireless(procSample, "wlan1"), 50)
assert.strictEqual(M.parseProcNetWireless(procSample, "wlan2"), 0, "dBm below -100 clamps to 0")
assert.strictEqual(M.parseProcNetWireless(procSample, "wlan3"), 100, "dBm above -40 clamps to 100")
assert.strictEqual(M.parseProcNetWireless(procSample, ""), 66)
assert.strictEqual(M.parseProcNetWireless(procSample, "eth0"), -1)
assert.strictEqual(M.parseProcNetWireless("", "wlan0"), -1)
assert.strictEqual(M.shouldPollProcWireless("wifi", 0, false), true, "polls when Wi-Fi NM signal is 0 and proc available")
assert.strictEqual(M.shouldPollProcWireless("wifi", 0, true), false, "latched unavailable stops polling (0 wakeups)")
assert.strictEqual(M.shouldPollProcWireless("wifi", 50, false), false, "no poll needed when NM signal > 0")
assert.strictEqual(M.shouldPollProcWireless("disconnected", 0, false), false, "no poll when disconnected")
assert.strictEqual(M.effectiveWifiSignal(75, 66), 75)
assert.strictEqual(M.effectiveWifiSignal(0, 66), 66)
assert.strictEqual(M.effectiveWifiSignal(0, -1), 0)
assert.strictEqual(M.effectiveWifiSignal(-1, -1), -1)
console.log("ok - status model: /proc/net/wireless fallback and unavailability gate")

// Captive portal & limited connectivity transitions and icon selection
const CONN = { Unknown: 0, None: 1, Portal: 2, Limited: 3, Full: 4 }
assert.strictEqual(M.parseConnectivity("portal\n"), "portal")
assert.strictEqual(M.parseConnectivity("limited"), "limited")
assert.strictEqual(M.parseConnectivity("full"), "full")
assert.strictEqual(M.parseConnectivity("none"), "none")
assert.strictEqual(M.parseConnectivity("bogus"), "unknown")
assert.strictEqual(M.parseConnectivity(CONN.Portal, CONN), "portal")
assert.strictEqual(M.parseConnectivity(CONN.Limited, CONN), "limited")
assert.strictEqual(M.parseConnectivity(CONN.Full, CONN), "full")
assert.strictEqual(M.parseConnectivity(CONN.None, CONN), "none")
assert.strictEqual(M.parseConnectivity(CONN.Unknown, CONN), "unknown")
assert.strictEqual(M.connectivityState("wifi", CONN.Portal, CONN, true, false), "unknown", "unsettled portal waits out settle timer")
assert.strictEqual(M.connectivityState("wifi", CONN.Limited, CONN, true, false), "unknown", "unsettled limited waits out settle timer")
assert.strictEqual(M.connectivityState("wifi", CONN.Portal, CONN, true, true), "portal", "settled portal surfaces")
assert.strictEqual(M.connectivityState("wifi", CONN.Limited, CONN, true, true), "limited", "settled limited surfaces")
assert.strictEqual(M.connectivityState("wifi", CONN.Portal, CONN, false, true), "unknown", "checks disabled suppresses portal")
assert.strictEqual(M.connectivityState("disconnected", CONN.Portal, CONN, true, true), "none", "disconnected clears connectivity")
assert.strictEqual(M.connectivityState("off", CONN.Portal, CONN, true, true), "none", "off clears connectivity")
assert.strictEqual(M.connectivityState("wifi", CONN.Full, CONN, true, false), "full", "full does not wait for settle timer")
assert.strictEqual(M.networkIcon("wifi", 85, "portal", 4), cp(0xF0929), "settled portal shows Wi-Fi alert glyph")
assert.strictEqual(M.networkIcon("wifi", 85, "limited", 4), cp(0xF0929), "settled limited shows Wi-Fi alert glyph")
assert.strictEqual(M.networkIcon("wifi", 85, "unknown", 4), "󰤨", "unsettled connectivity keeps signal bars")
assert.strictEqual(M.networkIcon("ethernet", -1, "portal"), cp(0xF0202), "restricted ethernet shows ethernet alert glyph")
assert.strictEqual(M.networkIcon("ethernet", -1, "limited"), cp(0xF0202), "limited ethernet shows ethernet alert glyph")
assert.strictEqual(M.networkIcon("ethernet", -1, "full"), "󰈀")
assert.strictEqual(M.networkIcon("off", -1, "portal"), "󰤭")
assert.strictEqual(M.networkIcon("disconnected", -1, "portal"), "󰤮")
console.log("ok - status model: captive portal & limited connectivity")
