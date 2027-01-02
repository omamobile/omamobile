// SPDX-License-Identifier: MIT
// Node tests for plugins/omamobile.mobilenetwork/MobileNetworkModel.js. Run by test/all.
"use strict"
const assert = require("assert")
const path = require("path")
const M = require(path.join(__dirname, "../plugins/omamobile.mobilenetwork/MobileNetworkModel.js"))

const tests = []
const test = (name, fn) => tests.push([name, fn])

const ready = (over) => Object.assign({
  installed: true, running: true, stage: "running", carrier: "Example", registration: "home", tech: "LTE",
  signal: -1, sim: { state: "ready", pin_lock: "off" }, data: { enabled: true, up: true, available: true },
  roaming: { now: false, allowed: true }, apn: { in_use: "internet.example", source: "carrier-database", configured: "auto",
         attach_in_use: "internet.example", attach_source: "same", attach_configured: "auto" }
}, over || {})

test("no modem stack: the page says so and nothing else", () => {
  assert.strictEqual(M.view({ installed: false }).state, "none")
  assert.strictEqual(M.view({ installed: false }).title, "No modem")
  assert.strictEqual(M.view(null).state, "loading")
  assert.strictEqual(M.view({ installed: true, running: false }).state, "off")
})

test("an answer that can't be read is not a missing modem", () => {
  for (const text of ["", "Traceback (most recent call last):", "null", "[]", "{}", undefined]) {
    const v = M.view(M.statusFrom(text))
    assert.strictEqual(v.state, "error", String(text))
    assert.ok(v.body.indexOf("installed") < 0)
  }
  assert.strictEqual(M.view(M.statusFrom('{"installed": false}')).state, "none")
  assert.strictEqual(M.view(M.statusFrom(JSON.stringify(ready()))).state, "ready")
})

test("modem switch: hidden without the helper, states and restarts", () => {
  assert.strictEqual(M.view(ready()).modem.shown, false)
  const sw = (o) => Object.assign({ available: true, enabled: true, running: true, started: true, provisioned: true,
                                    sleep_blocked: true, restart_needed: false }, o)
  // Where nothing starts the modem at boot (the 9a, the 6 Pro): no switch.
  assert.strictEqual(M.modemSwitch(sw({ available: false, enabled: false })).shown, false)
  assert.strictEqual(M.modemSwitch({ enabled: true, running: true }).shown, false)
  const noOff = M.view({ installed: true, running: false, modem: sw({ available: false, enabled: false, running: false, started: false }) })
  assert.strictEqual(noOff.modem.shown, false); assert.notStrictEqual(noOff.body, "The modem is turned off.")
  assert.deepStrictEqual(M.modemSwitch(sw()), { shown: true, on: true, note: "On", restart: false })
  const offUp = M.modemSwitch(sw({ enabled: false, restart_needed: true }))
  assert.strictEqual(offUp.on, false); assert.strictEqual(offUp.restart, true)
  assert.ok(offUp.note.indexOf("after a restart") >= 0 && offUp.note.indexOf("can't sleep") >= 0)
  // A start refused before any driver loaded released the sleep block.
  assert.strictEqual(M.modemSwitch(sw({ enabled: false, running: false, sleep_blocked: false, restart_needed: true })).note,
                     "Off after a restart.")
  assert.ok(M.modemSwitch(sw({ enabled: false, running: false, started: false, sleep_blocked: false })).note.indexOf("can sleep") >= 0)
  assert.strictEqual(M.modemSwitch(sw({ running: false, started: false })).note, "Starting")
  assert.strictEqual(M.modemSwitch(sw({ running: false, restart_needed: true })).note, "On after a restart")
  assert.strictEqual(M.modemSwitch(sw({ provisioned: false })).note, "Not set up on this phone yet")
  const off = M.view({ installed: true, running: false, modem: sw({ enabled: false, running: false, started: false, sleep_blocked: false }) })
  assert.strictEqual(off.state, "off"); assert.strictEqual(off.modem.shown, true); assert.strictEqual(off.body, "The modem is turned off.")
  assert.deepStrictEqual(M.modemArgv(false), ["omamobile-mobile-network", "modem", "off"])
})

test("registered: carrier, LTE, data on, APN from the SIM", () => {
  const v = M.view(ready())
  assert.strictEqual(v.title, "Example")
  assert.strictEqual(v.body, "Connected · LTE")
  assert.strictEqual(v.dataText, "On")
  assert.strictEqual(v.apnSource, "Chosen from your SIM")
  assert.strictEqual(v.apnConfigured, "")
  assert.strictEqual(v.signal, "Not reported yet")
  assert.strictEqual(v.pinText, "Off")
})

test("no APN for the SIM: data unavailable, pointed at the field", () => {
  const v = M.view(ready({ data: { enabled: false, up: false, available: false }, apn: { in_use: "", source: "none", configured: "auto" } }))
  assert.strictEqual(v.dataAvailable, false)
  assert.ok(v.dataText.indexOf("Type your carrier's APN") >= 0)
  assert.strictEqual(v.apnSource, "None found for this SIM")
})

test("SIM states, roaming and signal", () => {
  assert.strictEqual(M.view(ready({ registration: "searching", sim: { state: "absent" } })).title, "No SIM card")
  assert.ok(M.view(ready({ sim: { state: "ready", pin_lock: "on" } })).pinText.indexOf("another phone") >= 0)
  const r = M.view(ready({ registration: "roaming", roaming: { now: true, allowed: false } }))
  assert.strictEqual(r.roamingText, "Roaming now: mobile data paused")
  assert.strictEqual(r.roamingAllowed, false)
  assert.strictEqual(M.view(ready({ signal: 80 })).signal, "80%")
  assert.strictEqual(M.view(ready({ signal: 80 })).signalBars, 4)
  assert.strictEqual(M.view(ready({ registration: "searching" })).signal, "No signal")
})

test("APN field: auto, plain APNs, nothing else", () => {
  assert.strictEqual(M.apnValue(""), "auto")
  assert.strictEqual(M.apnValue(" Auto "), "auto")
  assert.strictEqual(M.apnValue("internet.example"), "internet.example")
  assert.strictEqual(M.apnValue("bad apn"), null)
  assert.strictEqual(M.apnValue("x\n[control]"), null)
  assert.strictEqual(M.apnValue("a".repeat(100)), null)
  assert.deepStrictEqual(M.apnArgv("auto"), ["omamobile-mobile-network", "apn", "auto"])
  assert.deepStrictEqual(M.dataArgv(true), ["omamobile-mobile-network", "data", "on"])
  assert.deepStrictEqual(M.roamingArgv(false), ["omamobile-mobile-network", "roaming", "off"])
  assert.ok(M.apnSavedText("auto").indexOf("restart") >= 0)
  assert.ok(M.apnSavedText("ims", true).indexOf("attach APN") >= 0)
  // attach_apn = none: no attach APN is sent (Verizon's network).
  assert.equal(M.attachText({ in_use: "VZWINTERNET", source: "override", attach_in_use: "none", attach_source: "override" }),
               "Not sent: the carrier profile's own  \u00b7  Chosen from your SIM")
  assert.equal(M.attachText({ in_use: "a.example", attach_in_use: "ims.example", attach_source: "manual" }),
               "ims.example  \u00b7  Typed in settings")
  assert.deepStrictEqual(M.attachArgv("ims"), ["omamobile-mobile-network", "attach-apn", "ims"])
})

test("attach APN: same as internet, or the carrier's", () => {
  assert.strictEqual(M.view(ready()).attachText, "Same as the internet APN")
  const v = M.view(ready({ apn: { in_use: "vzwinternet", source: "override", configured: "auto",
                                  attach_in_use: "vzwims", attach_source: "override", attach_configured: "auto" } }))
  assert.strictEqual(v.attachText, "vzwims  ·  Chosen from your SIM")
  assert.strictEqual(v.attachConfigured, "")
  assert.strictEqual(M.view(ready({ apn: { attach_configured: "ims", attach_in_use: "ims", attach_source: "manual" } })).attachConfigured, "ims")
})

test("modem switched on: the page says it is starting until the phone service reports", () => {
  const base = { installed: true, running: false }
  const sw = (m) => Object.assign({ available: true, enabled: true, provisioned: true, sleep_blocked: true, restart_needed: false }, m)
  // Just switched on: the modem unit runs, the phone service doesn't yet
  let v = M.view(Object.assign({}, base, { modem: sw({ running: true, started: true }) }))
  assert.strictEqual(v.title, "Starting the modem")
  // Switched on, the start not yet begun
  v = M.view(Object.assign({}, base, { modem: sw({ running: false, started: false }) }))
  assert.strictEqual(v.title, "Starting the modem")
  // On, but the modem started and stopped this boot: not starting, the off text
  v = M.view(Object.assign({}, base, { modem: sw({ running: false, started: true }) }))
  assert.strictEqual(v.title, "Mobile network is off")
  // Switched off, and not set up: the off texts as before
  v = M.view(Object.assign({}, base, { modem: sw({ enabled: false, running: false, started: false, sleep_blocked: false }) }))
  assert.strictEqual(v.body, "The modem is turned off.")
  v = M.view(Object.assign({}, base, { modem: sw({ provisioned: false, running: false, started: false }) }))
  assert.strictEqual(v.title, "Mobile network is off")
})

// ---------------------------------------------------------------- eSIM
// Made-up values only: the AIDs are the ISD-P form with placeholder digits,
// the tails four zeros or nines, the hosts example.com.
const AID1 = "A0000005591010FFFFFFFF8900001000"
const AID2 = "A0000005591010FFFFFFFF8900001100"
// The helper's probe, as omamobile-esim-helper sends it.
const probeUp = (o) => Object.assign({ euicc: true, stack: 1, busy: null, sitd_esim_slot: false, modem: "on",
                                       restart_needed: false }, o || {})
const listOf = (...p) => ({ profiles: p })  // the relay's shape of the helper's array
const prof = (o) => Object.assign({ aid: AID1, state: "disabled", nickname: "", provider: "Example Mobile",
                                    name: "Example 5G", class: "operational", iccid_tail: "0000" }, o || {})

test("activation codes: every form SGP.22 allows, and nothing else", () => {
  const ok = (code) => { const p = M.parseActivationCode(code); assert.ok(p.ok, code + ": " + p.error); return p }
  let p = ok("LPA:1$smdp.example.com$ABC-123")
  assert.deepStrictEqual([p.code, p.host, p.confirm], ["LPA:1$smdp.example.com$ABC-123", "smdp.example.com", false])
  p = ok("  lpa:1$SMDP.Example.com$abc\n")
  assert.strictEqual(p.code, "LPA:1$SMDP.Example.com$abc", "trimmed, the prefix upper case, the rest as typed")
  assert.strictEqual(p.host, "smdp.example.com")
  assert.strictEqual(ok("LPA:1$smdp.example.com$ABC$1.3.6.1.4.1.99999").confirm, false, "with the server's OID")
  assert.strictEqual(ok("LPA:1$smdp.example.com$ABC$1.3.6.1.4.1.99999$1").confirm, true, "OID and the confirmation flag")
  assert.strictEqual(ok("LPA:1$smdp.example.com$ABC$$1").confirm, true, "the confirmation flag with no OID")
  assert.strictEqual(ok("LPA:1$smdp.example.com$ABC$$0").confirm, false, "the flag 0, which the helper takes too")
  assert.strictEqual(ok("LPA:1$a-b.c-d.example.com$0-0").host, "a-b.c-d.example.com")
  assert.ok(ok("LPA:1$smdp.example.com$SECRET42").masked.indexOf("SECRET42") < 0, "the masked form hides the matching ID")
  assert.ok(ok("LPA:1$smdp.example.com$SECRET42").masked.indexOf("smdp.example.com") > 0, "and keeps the server")
  for (const bad of ["", "   ", "LPA:2$smdp.example.com$ABC", "LPA:1$localhost$ABC", "LPA:1$smdp.example.com$",
                     "LPA:1$smdp.example.com$AB%C", "LPA:1$-bad.example.com$ABC", "LPA:1$smdp.example.com$AB_C",
                     "LPA:1$smdp.example.com$ABC$x$1", "LPA:1$smdp.example.com$ABC$1.2$2", "https://smdp.example.com",
                     "LPA:1$smdp.example.com:8443$ABC", "LPA:1$smdp.example.com$ABC;rm", "LPA:1$smdp.example.com$ABC$1.2$1$x",
                     "LPA:1$smdp.example.com$" + "A".repeat(240)]) {
    const r = M.parseActivationCode(bad)
    assert.ok(!r.ok && r.error, JSON.stringify(bad) + " is refused with a reason")
  }
  assert.ok(/too long/.test(M.parseActivationCode("LPA:1$smdp.example.com$" + "A".repeat(240)).error))
  assert.strictEqual(M.parseActivationCode("LPA:1$smdp.example.com$AB C").code, "LPA:1$smdp.example.com$ABC", "spaces typed into it are dropped")
  assert.ok(M.confirmationValid("1234") && M.confirmationValid(" ab12 ") && M.confirmationValid("a-b.c#1"))
  assert.ok(M.confirmationValid("x".repeat(64)), "the helper's limit")
  assert.ok(!M.confirmationValid("") && !M.confirmationValid("12 34") && !M.confirmationValid("x".repeat(65)) &&
            !M.confirmationValid("12é4"))
})

test("nicknames: 1 to 64 printable characters, 64 bytes at most (the helper's check)", () => {
  assert.strictEqual(M.validateNickname("  Work line "), "Work line")
  assert.strictEqual(M.validateNickname("Reise ✈"), "Reise ✈")
  assert.strictEqual(M.validateNickname("x".repeat(64)), "x".repeat(64))
  assert.strictEqual(M.validateNickname("é".repeat(32)), "é".repeat(32), "64 bytes")
  assert.strictEqual(M.validateNickname("Trip 🚆"), "Trip 🚆")
  for (const bad of ["", "   ", "x".repeat(65), "é".repeat(33), "é".repeat(40), "a\nb", "a\tb", "a\u0000b", "a\u007fb",
                     "a\u0085b", "a\u00a0b", "a\u200bb", "a\u2028b", "a\ufeffb", "a\ud800b", null, undefined])
    assert.strictEqual(M.validateNickname(bad), null, JSON.stringify(bad))
})

test("the relay's argv carries only a verb and an AID", () => {
  assert.deepStrictEqual(M.esimArgv("list"), ["omamobile-mobile-network", "esim", "list"])
  assert.deepStrictEqual(M.esimArgv("enable", AID1), ["omamobile-mobile-network", "esim", "enable", AID1])
  assert.strictEqual(M.esimLine({ preview: "accept" }), '{"preview":"accept"}\n')
  assert.ok(M.aidValid(AID1))
  assert.ok(!M.aidValid("89000000000000000000000000000000"), "32 digits alone is an EID, never an AID")
  assert.ok(!M.aidValid(AID1.slice(1)) && !M.aidValid(AID1 + "0") && !M.aidValid(null))
  assert.strictEqual(M.parseEvent('{"event":"step","n":1}').n, 1)
  assert.strictEqual(M.parseEvent("garbage"), null)
  assert.strictEqual(M.parseEvent('{"n":1}'), null)
})

test("probe: the helper's four words for the modem", () => {
  assert.strictEqual(M.probeView(null), null)
  assert.strictEqual(M.probeView(probeUp()).modem, "up")
  assert.strictEqual(M.probeView(probeUp({ modem: "off" })).modem, "off")
  assert.strictEqual(M.probeView(probeUp({ modem: "off", modem_refused: "Off after a hang or reset" })).modem, "refused",
                     "the relay's line from the refusal marker")
  const r = M.probeView(probeUp({ modem: "refused", modem_refused: "Off: not provisioned" }))
  assert.deepStrictEqual([r.modem, r.refused], ["refused", "Off: not provisioned"])
  assert.strictEqual(M.probeView(probeUp({ modem: "unsupported" })).modem, "unsupported")
  for (const other of [true, false, "online", "up", undefined, null, "hasOwnProperty"])
    assert.strictEqual(M.probeView(probeUp({ modem: other })).modem, "unsupported", String(other) + ": never read as up")
  assert.strictEqual(M.probeView(probeUp({ busy: "sitd" })).busy, "sitd")
  assert.strictEqual(M.probeView(probeUp({ busy: "other" })).busy, "")
  assert.strictEqual(M.probeView(probeUp({ sitd_esim_slot: true })).noService, false)
  assert.strictEqual(M.probeView(probeUp()).noService, true)
})

test("a busy read keeps the last probe's modem word", () => {
  for (const by of ["sitd", "esim"]) {
    const p = M.probeBusy(M.probeView(probeUp({ restart_needed: true })), by)
    assert.deepStrictEqual([p.modem, p.busy, p.restart, p.euicc], ["up", by, true, true])
    assert.strictEqual(M.esimView(p, []).state, by === "sitd" ? "busy-sitd" : "busy")
    assert.strictEqual(M.esimView(M.probeBusy(null, by), null).state, by === "sitd" ? "busy-sitd" : "busy",
                       "before the first probe: the helper says busy only with the modem on")
  }
  assert.strictEqual(M.probeBusy(M.probeView(probeUp({ modem: "unsupported" })), "sitd").modem, "unsupported")
  assert.strictEqual(M.probeBusy(M.probeView(probeUp()), "other").busy, "")
})

test("profiles: what the page keeps of the list", () => {
  assert.strictEqual(M.profiles(null), null)
  assert.strictEqual(M.profiles({}), null)
  assert.deepStrictEqual(M.profiles({ profiles: [] }), [])
  const l = M.profiles(listOf(prof({ state: "enabled", nickname: "Work line" }), prof({ aid: AID2.toLowerCase(), iccid_tail: "9999" }),
                              prof({ aid: "89000000000000000000000000000000" }), prof({ aid: "nope" }), null))
  assert.strictEqual(l.length, 2, "rows without a valid AID are dropped")
  assert.deepStrictEqual(l[0], { aid: AID1, enabled: true, nickname: "Work line", provider: "Example Mobile",
                                 name: "Example 5G", cls: "operational", tail: "0000" })
  assert.strictEqual(l[1].aid, AID2, "upper case")
  assert.strictEqual(M.profiles([prof()]).length, 1, "the array itself")
  assert.strictEqual(M.profiles(listOf(prof({ iccid_tail: "89000000000000000000" })))[0].tail, "", "a whole ICCID is never a tail")
  assert.strictEqual(M.profileTitle(l[0]), "Work line")
  assert.strictEqual(M.profileSubtitle(l[0]), "Example Mobile · ends in 0000")
  assert.strictEqual(M.profileTitle(l[1]), "Example Mobile")
  assert.strictEqual(M.profileSubtitle(l[1]), "Example 5G · ends in 9999")
  assert.strictEqual(M.profileSubtitle(M.profiles(listOf(prof({ class: "test", iccid_tail: "" })))[0]), "Example 5G · test profile")
  assert.strictEqual(M.profileTitle({ nickname: "", provider: "", name: "" }), "eSIM profile")
})

test("free space from the helper's info (free_memory, bytes)", () => {
  const info = { free_memory: 421888, sgp22_version: "2.2.0", profile_version: "2.1.0", firmware: "1.0.0" }
  assert.strictEqual(M.freeSpace(info), 412)
  assert.strictEqual(M.freeSpace(Object.assign({}, info, { free_memory: 0 })), 0)
  assert.strictEqual(M.freeSpace(Object.assign({}, info, { free_memory: null })), -1, "the chip didn't say")
  assert.strictEqual(M.freeSpace({ EUICCInfo2: { extCardResource: { freeNonVolatileMemory: 421888 } } }), -1, "lpac's own shape never reaches the page")
  assert.strictEqual(M.freeSpace({}), -1)
  assert.strictEqual(M.freeSpace(null), -1)
  assert.strictEqual(M.freeSpace({ free_memory: "x" }), -1)
  assert.strictEqual(M.freeSpace({ free_memory: -1 }), -1)
})

test("esimView: every state the page shows", () => {
  const P = (o) => M.probeView(probeUp(o))
  const L = M.profiles(listOf(prof({ state: "enabled" }), prof({ aid: AID2, iccid_tail: "9999" })))
  const state = (probe, list, ui) => M.esimView(probe, list, ui).state
  assert.strictEqual(state(null, null), "checking")
  assert.strictEqual(state(P(), null), "checking", "probed, the list still to come")
  assert.strictEqual(state(P({ euicc: false }), null), "none")
  assert.strictEqual(M.esimView(P({ euicc: false }), null).retry, true)
  assert.strictEqual(state(P(), []), "empty")
  assert.strictEqual(M.esimView(P(), []).add, true)
  const v = M.esimView(P(), L)
  assert.deepStrictEqual([v.state, v.readOnly, v.add, v.list.length], ["profiles", false, true, 2])
  assert.strictEqual(state(P({ busy: "esim" }), L), "busy")
  const sitd = M.esimView(P({ busy: "sitd" }), L)
  assert.deepStrictEqual([sitd.state, sitd.readOnly, sitd.list.length, !!sitd.add], ["busy-sitd", true, 2, false],
                         "the last list stays, greyed, and nothing changes")
  assert.ok(!("stop" in sitd), "no button stops the mobile network")
  const off = M.esimView(P({ modem: "off" }), L)
  assert.deepStrictEqual([off.state, off.modemLink, off.list.length], ["modem-off", true, 0])
  const refused = M.esimView(P({ modem: "off", modem_refused: "Off after a hang or reset" }), null)
  assert.deepStrictEqual([refused.state, refused.body], ["modem-refused", "Off after a hang or reset"])
  const refused2 = M.esimView(P({ modem: "refused", modem_refused: "Off: not provisioned" }), null)
  assert.deepStrictEqual([refused2.state, refused2.body, !!refused2.retry], ["modem-refused", "Off: not provisioned", false])
  for (const list of [null, L]) {
    const un = M.esimView(P({ modem: "unsupported" }), list)
    assert.deepStrictEqual([un.state, un.title, !!un.retry, !!un.add, un.readOnly, un.list.length],
                           ["unsupported", "Not available on this phone", false, false, true, 0])
  }
  assert.strictEqual(state(P({ modem: "unsupported", busy: "sitd" }), L), "unsupported")
  const on = M.esimView(P({ modem: "on" }), L)
  assert.strictEqual(on.state, "profiles")
  assert.strictEqual(state(P(), L, { denied: true }), "denied")
  assert.strictEqual(M.esimView(P(), L, { denied: true }).title, "Not changed (permission refused)")
  assert.strictEqual(state(P(), null, { listError: { code: "chip" } }), "error")
  assert.strictEqual(state(null, null, { listError: { code: "unavailable" } }), "error", "no helper at all")
  assert.strictEqual(M.esimView(P({ restart_needed: true, sitd_esim_slot: true }), L).restart, true, "the restart banner")
  assert.strictEqual(M.esimView(P({ restart_needed: true }), L).restart, false,
    "no restart banner while sitd has no eSIM slot: a restart gives no service either")
  assert.strictEqual(M.esimView(P(), L).restart, false)
  assert.strictEqual(M.esimView(P(), L).note, true, "the no-service note while sitd has no eSIM slot")
  assert.strictEqual(M.esimView(P({ sitd_esim_slot: true }), L).note, false)
})

test("the SIM line's summary on Mobile network", () => {
  const P = (o) => M.probeView(probeUp(o))
  assert.strictEqual(M.esimSummary(null, null), "Profiles on the eSIM chip")
  assert.strictEqual(M.esimSummary(P({ busy: "sitd" }), null), "In use by the mobile network")
  assert.strictEqual(M.esimSummary(P({ modem: "off" }), null), "Modem off")
  assert.strictEqual(M.esimSummary(P({ modem: "refused" }), null), "The modem didn't start")
  assert.strictEqual(M.esimSummary(P({ modem: "unsupported" }), null), "Not available on this phone")
  assert.strictEqual(M.esimSummary(P({ modem: "on" }), null), "Profiles on the eSIM chip")
  assert.strictEqual(M.esimSummary(P({ euicc: false }), M.profiles(listOf(prof({ state: "enabled" })))),
                     "Not available on this phone", "no chip: an older list doesn't count")
  assert.strictEqual(M.esimSummary(P(), []), "No profile")
  assert.strictEqual(M.esimSummary(P(), M.profiles(listOf(prof()))), "No profile turned on")
  assert.strictEqual(M.esimSummary(P(), M.profiles(listOf(prof(), prof({ aid: AID2, state: "enabled", provider: "Travel Co" })))),
                     "Travel Co active")
})

test("download steps, errors and the preview", () => {
  assert.strictEqual(M.ESIM_STEPS, 7)
  assert.strictEqual(M.stepLabel(1), "Contacting the eSIM chip")
  assert.strictEqual(M.stepLabel(2, "smdp.example.com"), "Contacting smdp.example.com")
  assert.strictEqual(M.stepLabel(2), "Contacting the carrier's server")
  assert.strictEqual(M.stepLabel(7), "Installing on the chip")
  assert.strictEqual(M.stepLabel(0), "Working")
  assert.strictEqual(M.stepLabel(8), "Working")
  const s = M.stepList(3, "smdp.example.com")
  assert.strictEqual(s.length, 7)
  assert.deepStrictEqual(s.slice(0, 4).map((x) => [x.done, x.current]), [[true, false], [true, false], [false, true], [false, false]])
  for (const code of ["tls", "network", "smdp", "chip", "cancelled", "invalid", "lpac", "unavailable"])
    assert.ok(M.errorText({ code }) && M.errorText({ code }) !== M.errorText({ code: "??" }), code)
  assert.strictEqual(M.errorText({ code: "tls" }), "Couldn't make a secure connection to the carrier's server.")
  assert.strictEqual(M.errorText({ stage: "auth", code: "refused" }), "Not changed (permission refused)")
  assert.strictEqual(M.errorText({ stage: "delete", code: "refused" }), M.errorText({ code: "invalid" }),
                     "the helper's own refusal isn't polkit's")
  assert.ok(M.permissionRefused({ stage: "auth", code: "refused" }))
  assert.ok(!M.permissionRefused({ code: "refused" }))
  assert.strictEqual(M.errorText(null), "Something went wrong with the eSIM.")
  assert.ok(M.offerWifi({ code: "network" }) && M.offerWifi({ code: "tls" }))
  assert.ok(!M.offerWifi({ code: "smdp" }) && !M.offerWifi(null))
  assert.strictEqual(M.previewText({ provider: "Example Mobile", name: "Example 5G", class: "operational" }),
                     "Example Mobile · Example 5G · operational")
  assert.strictEqual(M.previewText({}), "eSIM profile")
})

test("QR codes: argv, buttons from status, results and their messages", () => {
  assert.deepStrictEqual(M.qrArgv("photo"), ["omamobile-mobile-network", "esim", "qr", "photo"])
  assert.deepStrictEqual(M.qrArgv("camera"), ["omamobile-mobile-network", "esim", "qr", "camera"])
  assert.deepStrictEqual(M.QR_SOURCES, ["photo", "screenshot", "screen", "camera"])
  // No zbarimg (or an older relay with no "qr"): no QR button at all.
  const none = { available: false, screen: false, camera: false }
  assert.deepStrictEqual(M.qrTools(null), none)
  assert.deepStrictEqual(M.qrTools({ esim: { available: true } }), none)
  assert.deepStrictEqual(M.qrTools({ esim: { qr: { available: false, screen: true, camera: true } } }), none)
  assert.deepStrictEqual(M.qrTools({ esim: { qr: { available: true, screen: false } } }), { available: true, screen: false, camera: false })
  assert.deepStrictEqual(M.qrTools({ esim: { qr: { available: true, screen: true } } }), { available: true, screen: true, camera: false })
  // Camera only where the relay found the camera scan (an older relay says nothing: hidden).
  assert.deepStrictEqual(M.qrTools({ esim: { qr: { available: true, screen: false, camera: true } } }), { available: true, screen: false, camera: true })
  assert.deepStrictEqual(M.qrTools({ esim: { qr: { available: true, screen: true, camera: "yes" } } }), { available: true, screen: true, camera: false })
  assert.deepStrictEqual([none, { available: true, screen: false, camera: false }, { available: true, screen: true, camera: false },
                          { available: true, screen: true, camera: true }, { available: true, screen: false, camera: true }].map(M.qrCount),
                         [0, 2, 3, 4, 3])
  const qr = (activation) => JSON.stringify({ event: "qr", source: "photo", activation: activation }) + "\n"
  const err = (code) => JSON.stringify({ event: "error", stage: "qr", source: "photo", code: code }) + "\n"
  let r = M.qrResult(qr("LPA:1$smdp.example.com$TEST-1234"), "photo")
  assert.deepStrictEqual(r, { ok: true, code: "LPA:1$smdp.example.com$TEST-1234", confirm: false, error: "" })
  r = M.qrResult(qr("lpa:1$smdp.example.com$TEST-1234$$1"), "photo")
  assert.ok(r.ok && r.confirm && r.code === "LPA:1$smdp.example.com$TEST-1234$$1")
  // Only a code parseActivationCode takes fills the field, and no message
  // quotes what was decoded.
  for (const bad of ["LPA:1$not a host$TEST-1234", "LPA:2$smdp.example.com$TEST-1234", "LPA:1$smdp.example.com$", ""]) {
    r = M.qrResult(qr(bad), "photo")
    assert.deepStrictEqual(r, { ok: false, code: "", confirm: false, error: "That QR code isn't an eSIM code." })
  }
  assert.strictEqual(M.qrResult(err("not-esim"), "screenshot").error, "That QR code isn't an eSIM code.")
  assert.strictEqual(M.qrResult(err("no-qr"), "photo").error, "No QR code found in the newest photo.")
  assert.strictEqual(M.qrResult(err("no-qr"), "screenshot").error, "No QR code found in the newest screenshot.")
  assert.strictEqual(M.qrResult(err("no-qr"), "screen").error, "No QR code found in that area.")
  assert.strictEqual(M.qrResult(err("no-image"), "photo").error, "No photo yet in the Camera folder.")
  assert.strictEqual(M.qrResult(err("no-image"), "screenshot").error, "No screenshot yet in the Screenshots folder.")
  // Two eSIM codes in one image: the owner chooses one, never zbar's order.
  r = M.qrResult(err("several"), "screenshot")
  assert.deepStrictEqual(r, { ok: false, code: "", confirm: false,
                              error: "That image has more than one eSIM code. Use Screen and drag over the one you want." })
  assert.strictEqual(M.qrResult(err("unreadable"), "photo").error, "The image couldn't be read.")
  assert.strictEqual(M.qrResult(err("capture"), "screen").error, "The screen couldn't be captured.")
  assert.ok(/zbar/.test(M.qrResult(err("unavailable"), "photo").error))
  // The camera: its own words for each way it ends without a code.
  const cerr = (code) => JSON.stringify({ event: "error", stage: "qr", source: "camera", code: code }) + "\n"
  r = M.qrResult(JSON.stringify({ event: "qr", source: "camera", activation: "LPA:1$smdp.example.com$TEST-1234" }), "camera")
  assert.deepStrictEqual(r, { ok: true, code: "LPA:1$smdp.example.com$TEST-1234", confirm: false, error: "" })
  assert.strictEqual(M.qrResult(cerr("camera-busy"), "camera").error, "The camera is in use by another app.")
  assert.strictEqual(M.qrResult(cerr("no-camera"), "camera").error, "No main rear camera was found.")
  assert.strictEqual(M.qrResult(cerr("camera"), "camera").error, "The camera couldn't start.")
  assert.strictEqual(M.qrResult(cerr("no-qr"), "camera").error, "The camera saw no eSIM code. Try again in good light.")
  assert.strictEqual(M.qrResult(cerr("several"), "camera").error, "More than one eSIM code was in view. Point the camera at just one.")
  assert.strictEqual(M.qrResult(cerr("not-esim"), "camera").error, "That QR code isn't an eSIM code.")
  assert.ok(/camera/.test(M.qrResult(cerr("unavailable"), "camera").error))
  // Cancel, Escape or the back gesture in the viewfinder says nothing.
  assert.deepStrictEqual(M.qrResult(cerr("cancelled"), "camera"), { ok: false, code: "", confirm: false, error: "" })
  // A cancelled area says nothing; no answer or garbage is unreadable.
  assert.deepStrictEqual(M.qrResult(err("cancelled"), "screen"), { ok: false, code: "", confirm: false, error: "" })
  assert.strictEqual(M.qrResult("", "photo").error, "The image couldn't be read.")
  assert.strictEqual(M.qrResult("garbage\n", "photo").error, "The image couldn't be read.")
})

let failed = 0
for (const [name, fn] of tests) {
  try { fn(); console.log("ok - " + name) } catch (e) { failed++; console.log("not ok - " + name + "\n  " + e.message) }
}
process.exit(failed ? 1 : 0)
