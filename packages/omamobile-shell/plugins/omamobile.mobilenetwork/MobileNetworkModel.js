// SPDX-License-Identifier: MIT
// The Mobile network page's pure parts: omamobile-mobile-network's status
// in, the rows the page shows out. No QML here, so test/mobile-network-model.js
// runs it under Node through the module.exports below.

var STATUS_ARGV = ["omamobile-mobile-network", "status"]
var REBOOT_ARGV = ["omamobile-reboot"]
var APN = /^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*$/

function parseJson(text) {
  try {
    var value = JSON.parse(String(text || ""))
    return value && typeof value === "object" ? value : null
  } catch (e) {
    return null
  }
}

// What the status command printed, as the status view() takes. An answer
// that can't be read is not "no modem software": only the command says that.
function statusFrom(text) {
  var s = parseJson(text)
  return s && typeof s.installed === "boolean" ? s : { unreadable: true }
}

function dataArgv(on) { return ["omamobile-mobile-network", "data", on ? "on" : "off"] }
function roamingArgv(on) { return ["omamobile-mobile-network", "roaming", on ? "on" : "off"] }
function apnArgv(value) { return ["omamobile-mobile-network", "apn", value] }
function attachArgv(value) { return ["omamobile-mobile-network", "attach-apn", value] }
function modemArgv(on) { return ["omamobile-mobile-network", "modem", on ? "on" : "off"] }

// The Modem switch (omamobile-modem-switch's status in s.modem, or null when
// it isn't installed): whether the stack starts at boot, and what this boot
// does about it. Shown only where something starts the modem at boot
// (available). Off never stops a running modem (its sleep block lasts until
// the reboot anyway), so off with the modem up says "after a restart", and
// "can't sleep" follows the sleep block itself.
function modemSwitch(m) {
  if (!m || m.available !== true) return { shown: false }
  var on = m.enabled === true
  var note
  if (!m.provisioned) note = "Not set up on this phone yet"
  else if (on && m.running) note = "On"
  else if (on && m.started) note = "On after a restart"
  else if (on) note = "Starting"
  else if (m.sleep_blocked) note = "Off after a restart. Until then the phone can't sleep."
  else if (m.running || m.started) note = "Off after a restart."
  else note = "Off. The phone can sleep; no calls, texts or mobile data."
  return { shown: true, on: on, note: note, restart: m.restart_needed === true }
}

// What the override field accepts: "" or "auto" (from the SIM), or a plain
// carrier APN (the helper checks again as root).
function apnValue(text) {
  var s = String(text || "").trim()
  if (s === "" || s.toLowerCase() === "auto") return "auto"
  return APN.test(s) && s.length <= 99 ? s : null
}

var REGISTRATION = {
  "home": "Connected", "roaming": "Roaming", "searching": "Searching for a network",
  "not-registered": "Not registered", "denied": "Registration refused by the network",
  "unknown": "Starting"
}
var SIM = {
  "ready": "", "absent": "No SIM card", "pin": "The SIM asks for its PIN",
  "puk": "The SIM is PUK-blocked", "network-locked": "The SIM is locked to another network",
  "error": "SIM card error", "detected": "Reading the SIM", "unknown": "Reading the SIM"
}
var SOURCES = {
  "manual": "Typed in settings", "override": "Chosen from your SIM",
  "carrier-database": "Chosen from your SIM", "none": "None found for this SIM"
}

// The page as one object: whether it has a modem at all, a headline, and
// the rows. s: omamobile-mobile-network status (or null while it loads).
function view(s) {
  if (!s) return { state: "loading", title: "Mobile network", body: "Reading the modem..." }
  if (s.unreadable)
    return { state: "error", title: "Mobile network", body: "Could not read the modem's status." }
  if (!s.installed)
    return { state: "none", title: "No modem", body: "This phone's modem software isn't installed." }
  var modem = modemSwitch(s.modem)
  // Switched on, and the modem or its phone service still coming up: say
  // so, rather than the off text, until the service reports (about two
  // minutes from the switch, as at boot).
  var m = s.modem || {}
  if (!s.running && modem.shown && modem.on && m.provisioned && (m.running || !m.started))
    return { state: "off", title: "Starting the modem",
             body: "Registering with the network. This takes a minute or two.",
             modem: modem }
  if (!s.running)
    return { state: "off", title: "Mobile network is off",
             body: modem.shown && !modem.on
               ? "The modem is turned off."
               : "The modem service isn't running. It starts with the phone once the modem is set up.",
             modem: modem }
  var sim = s.sim || {}
  var simProblem = SIM[sim.state] !== undefined ? SIM[sim.state] : "Reading the SIM"
  var registered = s.registration === "home" || s.registration === "roaming"
  var title = registered ? (s.carrier || "Mobile network") : (simProblem || REGISTRATION[s.registration] || "Starting")
  var status = registered ? (REGISTRATION[s.registration] + (s.tech ? " · " + s.tech : "")) : ""
  if (s.stage && s.stage !== "running" && !registered) status = "Setting up the modem"
  var apn = s.apn || {}
  var data = s.data || {}
  var dataText
  if (data.available === false) dataText = "Unavailable: no APN for this SIM. Type your carrier's APN below."
  else if (!data.enabled) dataText = "Off"
  else dataText = data.up ? "On" : "Starting"
  return {
    state: "ready",
    title: title,
    body: status,
    signal: signalText(s.signal, registered),
    signalBars: registered && s.signal >= 0 ? Math.min(4, Math.floor(s.signal / 25) + (s.signal > 0 ? 1 : 0)) : -1,
    dataOn: !!data.enabled,
    dataAvailable: data.available !== false,
    dataText: dataText,
    roamingAllowed: !s.roaming || s.roaming.allowed !== false,
    roamingText: s.roaming && s.roaming.now
      ? (s.roaming.allowed === false ? "Roaming now: mobile data paused" : "Roaming now")
      : "Use mobile data when roaming",
    apnInUse: apn.in_use || "",
    apnSource: SOURCES[apn.source] || "",
    apnConfigured: apn.configured && apn.configured !== "auto" ? apn.configured : "",
    attachText: attachText(apn),
    attachConfigured: apn.attach_configured && apn.attach_configured !== "auto" ? apn.attach_configured : "",
    pinText: pinText(sim),
    modem: modem
  }
}

// The attach APN (the one the modem registers with), for the Advanced part.
// "none" (sitd's attach_apn = none): no attach APN is sent, and the modem
// attaches with its carrier profile, as on Verizon's network.
function attachText(apn) {
  if (apn.attach_source === "same" || (!apn.attach_source && apn.attach_in_use && apn.attach_in_use === apn.in_use))
    return "Same as the internet APN"
  if (!apn.attach_in_use) return apn.source === "none" ? "The modem's own" : "Not chosen yet"
  var source = SOURCES[apn.attach_source] ? "  ·  " + SOURCES[apn.attach_source] : ""
  if (String(apn.attach_in_use).toLowerCase() === "none") return "Not sent: the carrier profile's own" + source
  return apn.attach_in_use + source
}

function signalText(signal, registered) {
  if (!registered) return "No signal"
  if (typeof signal !== "number" || signal < 0) return "Not reported yet"
  return signal + "%"
}

function pinText(sim) {
  if (sim.state === "pin" || sim.pin_lock === "on")
    return "On. This phone can't enter a SIM PIN yet: turn the lock off in another phone."
  if (sim.pin_lock === "off") return "Off"
  return "Unknown"
}

// After an APN change: it applies at the next start of the modem service,
// which needs a restart of the phone.
function apnSavedText(value, attach) {
  var what = attach ? "attach APN" : "APN"
  return value === "auto"
    ? "Saved: the " + what + " comes from your SIM after a restart."
    : "Saved: " + value + " is the " + what + " after a restart."
}

// ---------------------------------------------------------------- eSIM
//
// The eSIM page (EsimPage.qml) runs `omamobile-mobile-network esim VERB`,
// which relays omamobile-modem-sit's eSIM helper: JSON lines out, one
// event each ({"event": "step"|"preview"|"result"|"error"|"busy"|"warning",
// ...}), JSON lines in (the activation code, the preview answer, a cancel,
// the delete confirmation, the nickname). Nothing here shows an ICCID or
// the EID: a profile is named by its nickname or provider and the last four
// digits the helper leaves (iccid_tail).

var ESIM_STEPS = 7
var AID = /^[0-9A-Fa-f]{32}$/
var DNS_LABEL = "[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
// SGP.22 4.1: LPA:1$<SM-DP+ address>$<matching ID>[$<SM-DP+ OID>[$<1: a
// confirmation code is needed>]]. The address is a DNS name, the matching
// ID letters, digits and dashes; the flag is 1 (needed) or 0, as the
// helper takes it.
var ACTIVATION = new RegExp("^LPA:1\\$(" + DNS_LABEL + "(?:\\." + DNS_LABEL + ")+)\\$([A-Za-z0-9-]+)" +
                            "(?:\\$([0-9]+(?:\\.[0-9]+)*)?(?:\\$([01]))?)?$")
// The helper's own check: 1 to 64 printable ASCII characters, no spaces.
var CONFIRMATION = /^[\x21-\x7e]{1,64}$/

function esimArgv(verb, aid) {
  var argv = ["omamobile-mobile-network", "esim", verb]
  if (aid !== undefined) argv.push(String(aid))
  return argv
}

function esimLine(obj) { return JSON.stringify(obj) + "\n" }

// One relay line as an event object, or null for anything else.
function parseEvent(line) {
  var e = parseJson(line)
  return e && typeof e.event === "string" ? e : null
}

// The activation code as typed, pasted or scanned: trimmed, its prefix's
// case made LPA:, checked whole before anything runs (at most 255
// characters). {ok, code, host, confirm (a confirmation code is needed),
// masked (the matching ID as dots, for the field's hidden form), error}.
function parseActivationCode(text) {
  var s = String(text === undefined || text === null ? "" : text).replace(/[\r\n\t ]+/g, "")
  if (s === "") return { ok: false, error: "Paste or type the activation code from your carrier." }
  if (/^lpa:/i.test(s)) s = "LPA:" + s.slice(4)
  if (s.length > 255) return { ok: false, error: "That code is too long to be an eSIM activation code." }
  if (s.indexOf("LPA:") !== 0) return { ok: false, error: "An eSIM activation code starts with LPA:1$." }
  var m = ACTIVATION.exec(s)
  if (!m) return { ok: false, error: "That isn't an eSIM activation code (LPA:1$server$code)." }
  return { ok: true, code: s, host: m[1].toLowerCase(), confirm: m[4] === "1",
           masked: "LPA:1$" + m[1] + "$" + new Array(Math.min(m[2].length, 12) + 1).join("•"), error: "" }
}

function confirmationValid(text) {
  return CONFIRMATION.test(String(text || "").trim())
}

// A profile's new name: not empty, at most 64 characters and 64 bytes of
// UTF-8 (the chip's limit, which the helper checks too), and only characters
// the helper counts as printable (Python's str.isprintable: no control,
// format or separator characters but the plain space). null when it can't
// be used, the trimmed name otherwise.
function notPrintable(c) {
  return c < 0x20 || (c >= 0x7f && c <= 0xa0) || c === 0xad || (c >= 0x600 && c <= 0x605) || c === 0x61c ||
         c === 0x6dd || c === 0x70f || c === 0x890 || c === 0x891 || c === 0x8e2 || c === 0x1680 || c === 0x180e ||
         (c >= 0x2000 && c <= 0x200f) || (c >= 0x2028 && c <= 0x202f) || (c >= 0x205f && c <= 0x206f) ||
         c === 0x3000 || c === 0xfeff || (c >= 0xfff9 && c <= 0xfffb) || (c >= 0xd800 && c <= 0xdfff) ||
         (c >= 0xe000 && c <= 0xf8ff) || c === 0x110bd || c === 0x110cd || (c >= 0x13430 && c <= 0x1343f) ||
         (c >= 0x1bca0 && c <= 0x1bca3) || (c >= 0x1d173 && c <= 0x1d17a) || (c >= 0xe0000 && c <= 0xe007f) ||
         c >= 0xf0000
}

function validateNickname(text) {
  var s = String(text === undefined || text === null ? "" : text).trim()
  if (s.length === 0) return null
  var chars = 0, bytes = 0
  for (var i = 0; i < s.length; i++) {
    var c = s.charCodeAt(i)
    if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
      var d = s.charCodeAt(i + 1)
      if (d >= 0xdc00 && d <= 0xdfff) { c = 0x10000 + ((c - 0xd800) << 10) + (d - 0xdc00); i++ }
    }
    if (notPrintable(c)) return null
    chars++
    bytes += c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4
  }
  return chars <= 64 && bytes <= 64 ? s : null
}

function aidValid(aid) {
  return typeof aid === "string" && AID.test(aid) && /[A-Fa-f]/.test(aid)
}

// The helper's probe: {euicc, stack, busy: null|"sitd"|"esim",
// sitd_esim_slot, modem, modem_refused, restart_needed}. modem is "on",
// "off", "refused" (with modem_refused, its line) or "unsupported" (a board
// whose eSIM path isn't checked, or a modem service masked or missing: the
// helper sends that modem nothing). A word it doesn't know is read as
// "unsupported", so the page never offers changes on a guess.
var MODEM_WORDS = { "on": "up", "off": "off", "refused": "refused", "unsupported": "unsupported" }

function probeView(p) {
  if (!p || typeof p !== "object") return null
  var modem = MODEM_WORDS.hasOwnProperty(p.modem) ? MODEM_WORDS[p.modem] : "unsupported"
  if (modem === "off" && p.modem_refused) modem = "refused"
  return {
    euicc: p.euicc === false ? false : p.euicc === true ? true : null,
    busy: p.busy === "sitd" || p.busy === "esim" ? p.busy : "",
    modem: modem,
    refused: String(p.modem_refused || ""),
    restart: p.restart_needed === true,
    // The note that the chip's profiles give no service yet: shown while
    // sitd doesn't report the eUICC slot.
    noService: p.sitd_esim_slot !== true
  }
}

// A busy event from a read (list, info): the last probe with the chip held
// by "sitd" or "esim". The helper says busy only with the modem on, so
// without a probe yet the modem is read as on.
function probeBusy(probe, by) {
  var p = probe || { euicc: null, busy: "", modem: "up", refused: "", restart: false, noService: true }
  return Object.assign({}, p, { busy: by === "sitd" || by === "esim" ? by : p.busy })
}

// The list result's profiles, kept to what the page shows. data is
// {"profiles": [...]} (or the array itself).
function profiles(data) {
  var list = Array.isArray(data) ? data : data && Array.isArray(data.profiles) ? data.profiles : null
  if (!list) return null
  var out = []
  for (var i = 0; i < list.length; i++) {
    var p = list[i]
    if (!p || !aidValid(p.aid)) continue
    var tail = /^[0-9]{1,4}$/.test(String(p.iccid_tail || "")) ? String(p.iccid_tail) : ""
    out.push({
      aid: String(p.aid).toUpperCase(),
      enabled: p.state === "enabled" || p.state === 1 || p.state === "1",
      nickname: String(p.nickname || ""),
      provider: String(p.provider || ""),
      name: String(p.name || ""),
      cls: String(p["class"] || ""),
      tail: tail
    })
  }
  return out
}

function profileTitle(p) {
  if (!p) return ""
  return p.nickname || p.provider || p.name || "eSIM profile"
}

function profileSubtitle(p) {
  if (!p) return ""
  var parts = []
  if (p.nickname && p.provider) parts.push(p.provider)
  else if (!p.nickname && p.provider && p.name && p.name !== p.provider) parts.push(p.name)
  if (p.tail) parts.push("ends in " + p.tail)
  if (p.cls && p.cls !== "operational") parts.push(p.cls === "test" ? "test profile" : p.cls)
  return parts.join(" · ")
}

// The chip's free space, in kB, from the info result's free_memory (bytes,
// the chip's freeNonVolatileMemory), or -1 when the helper had none.
function freeSpace(data) {
  var b = data && typeof data === "object" ? data.free_memory : null
  return typeof b === "number" && isFinite(b) && b >= 0 ? Math.floor(b / 1024) : -1
}

// The page's state. probe: probeView() or null; list: profiles() of the
// last list, or null before one; ui: {listing (a list runs), listError
// (its error event), denied (a read was refused)}.
function esimView(probe, list, ui) {
  var u = ui || {}
  // A restart only helps once sitd uses the eUICC: until then the profile
  // gives no service after one either, so the page asks for none.
  var base = { list: list || [], readOnly: true,
               restart: !!(probe && probe.restart && !probe.noService),
               note: !!(probe && probe.noService) }
  function v(state, title, body, extra) {
    var out = Object.assign({}, base, { state: state, title: title, body: body || "" })
    return Object.assign(out, extra || {})
  }
  if (u.denied) return v("denied", "Not changed (permission refused)", "", { retry: true })
  if (!probe) return u.listError ? v("error", errorText(u.listError), "", { retry: true })
                                 : v("checking", "Looking for the eSIM chip…")
  if (probe.modem === "unsupported")
    return v("unsupported", "Not available on this phone", "", { list: [] })
  if (probe.busy === "esim")
    return v("busy", "Another eSIM operation is running", "Try again when it has finished.", { retry: true })
  if (probe.modem === "refused")
    return v("modem-refused", "The modem didn't start", probe.refused || "", { list: [] })
  if (probe.modem === "off")
    return v("modem-off", "Turn on the modem to manage eSIM", "", { list: [], modemLink: true })
  if (probe.busy === "sitd")
    return v("busy-sitd", "The eSIM is in use by the mobile network",
             "Profiles can't be changed while it runs.")
  if (probe.euicc === false)
    return v("none", "Not available on this phone", "", { list: [], retry: true })
  if (u.listError) return v("error", errorText(u.listError), "", { retry: true })
  if (!list) return v("checking", "Looking for the eSIM chip…")
  if (list.length === 0) return v("empty", "No eSIM profiles yet", "", { readOnly: false, add: true })
  return v("profiles", "", "", { readOnly: false, add: true })
}

// The Mobile network page's SIM line: what the last eSIM read showed.
function esimSummary(probe, list) {
  if (probe && probe.busy === "sitd") return "In use by the mobile network"
  if (probe && probe.modem === "unsupported") return "Not available on this phone"
  if (probe && probe.modem === "refused") return "The modem didn't start"
  if (probe && probe.modem !== "up") return "Modem off"
  if (probe && probe.euicc === false) return "Not available on this phone"
  if (!list) return "Profiles on the eSIM chip"
  for (var i = 0; i < list.length; i++)
    if (list[i].enabled) return (list[i].provider || profileTitle(list[i])) + " active"
  return list.length ? "No profile turned on" : "No profile"
}

// The download's steps (the helper numbers them 1-7); the preview comes
// between 4 and 5, and 7 writes the chip, where a cancel no longer counts.
var STEP_LABELS = ["Contacting the eSIM chip", "Contacting the carrier's server", "Verifying the server",
                   "Verifying the chip", "Preparing the profile", "Downloading the profile", "Installing on the chip"]

function stepLabel(n, host) {
  var i = Math.floor(Number(n)) - 1
  if (!(i >= 0 && i < STEP_LABELS.length)) return "Working"
  if (i === 1 && host) return "Contacting " + host
  return STEP_LABELS[i]
}

function stepList(n, host) {
  var out = []
  for (var i = 1; i <= ESIM_STEPS; i++)
    out.push({ n: i, label: stepLabel(i, host), done: i < n, current: i === n })
  return out
}

var ERRORS = {
  "tls": "Couldn't make a secure connection to the carrier's server.",
  "network": "Couldn't reach the carrier's server. Check the internet connection.",
  "smdp": "The carrier's server refused the code. It may be mistyped or already used.",
  "chip": "The eSIM chip refused the change.",
  "cancelled": "Cancelled. Nothing was changed.",
  "invalid": "The eSIM helper refused the request.",
  "refused": "Not changed (permission refused)",
  "lpac": "The eSIM tool gave an unexpected answer.",
  "unavailable": "The eSIM helper isn't installed."
}

// polkit said no (the relay's {"stage": "auth", "code": "refused"}); the
// helper's own "refused" is a request it won't carry out.
function permissionRefused(e) {
  return !!e && e.code === "refused" && e.stage === "auth"
}

// An error event ({stage, code, detail}) as one sentence; detail stays for
// the Details line.
function errorText(e) {
  var code = e && typeof e === "object" ? e.code : e
  if (code === "refused" && !permissionRefused(e)) return ERRORS.invalid
  return ERRORS[code] || "Something went wrong with the eSIM."
}

// A network error is the one a Wi-Fi connection may fix.
function offerWifi(e) {
  return !!e && (e.code === "network" || e.code === "tls")
}

// A preview event as the card's line: provider · name · class.
function previewText(p) {
  if (!p) return ""
  var parts = []
  if (p.provider) parts.push(String(p.provider))
  if (p.name && p.name !== p.provider) parts.push(String(p.name))
  if (p["class"]) parts.push(String(p["class"]))
  return parts.join(" · ") || "eSIM profile"
}

// ---------------------------------------------------------------- QR codes

// The Add sheet's QR buttons run `omamobile-mobile-network esim qr SOURCE`
// (photo: the newest photo in Pictures/Camera; screenshot: the newest
// screenshot; screen: an area the owner drags over; camera: the main rear
// camera's live view, omamobile-qr-camera). The relay prints one line:
// {"event": "qr", "activation": "LPA:..."} or an error with a code.
var QR_SOURCES = ["photo", "screenshot", "screen", "camera"]

function qrArgv(source) { return ["omamobile-mobile-network", "esim", "qr", String(source)] }

// status.esim.qr as the buttons to show: none without zbarimg, Screen only
// with grim and slurp too, Camera only where the relay found the camera
// scan's libraries and a back camera.
function qrTools(status) {
  var q = status && status.esim && status.esim.qr
  var zbar = !!q && q.available === true
  return { available: zbar, screen: zbar && q.screen === true, camera: zbar && q.camera === true }
}

// How many QR buttons show (Photo and Screenshot always, with the row).
function qrCount(tools) {
  if (!tools || !tools.available) return 0
  return 2 + (tools.screen ? 1 : 0) + (tools.camera ? 1 : 0)
}

var QR_ERRORS = {
  "no-qr": { photo: "No QR code found in the newest photo.", screenshot: "No QR code found in the newest screenshot.",
             screen: "No QR code found in that area.", camera: "The camera saw no eSIM code. Try again in good light." },
  "no-image": { photo: "No photo yet in the Camera folder.", screenshot: "No screenshot yet in the Screenshots folder." },
  "not-esim": "That QR code isn't an eSIM code.",
  "several": { photo: "That image has more than one eSIM code. Use Screen and drag over the one you want.",
               camera: "More than one eSIM code was in view. Point the camera at just one." },
  "unreadable": "The image couldn't be read.",
  "capture": "The screen couldn't be captured.",
  "unavailable": "QR scanning needs zbar (and grim and slurp for the screen, libcamera's GStreamer plugin for the camera).",
  "camera-busy": "The camera is in use by another app.",
  "no-camera": "No main rear camera was found.",
  "camera": "The camera couldn't start."
}

// The relay's answer as {ok, code, confirm, error}: ok only for a code that
// passes parseActivationCode; error "" for a cancelled screen scan. The
// error texts never quote what was decoded.
function qrResult(text, source) {
  var lines = String(text || "").split("\n")
  var e = null
  for (var i = lines.length - 1; i >= 0 && !e; i--) if (lines[i].trim() !== "") e = parseEvent(lines[i])
  if (e && e.event === "qr") {
    var p = parseActivationCode(e.activation)
    if (p.ok) return { ok: true, code: p.code, confirm: p.confirm, error: "" }
    return { ok: false, code: "", confirm: false, error: QR_ERRORS["not-esim"] }
  }
  var code = e && e.event === "error" ? e.code : "unreadable"
  if (code === "cancelled") return { ok: false, code: "", confirm: false, error: "" }
  var m = QR_ERRORS[code] || QR_ERRORS.unreadable
  if (typeof m === "object") m = m[source] || m.photo
  return { ok: false, code: "", confirm: false, error: m }
}

if (typeof module !== "undefined") {
  module.exports = { STATUS_ARGV: STATUS_ARGV, REBOOT_ARGV: REBOOT_ARGV, parseJson: parseJson, statusFrom: statusFrom,
                     dataArgv: dataArgv, roamingArgv: roamingArgv, apnArgv: apnArgv, attachArgv: attachArgv, apnValue: apnValue,
                     modemArgv: modemArgv, modemSwitch: modemSwitch,
                     attachText: attachText,
                     view: view, signalText: signalText, pinText: pinText, apnSavedText: apnSavedText,
                     ESIM_STEPS: ESIM_STEPS, esimArgv: esimArgv, esimLine: esimLine, parseEvent: parseEvent,
                     parseActivationCode: parseActivationCode, confirmationValid: confirmationValid,
                     validateNickname: validateNickname, aidValid: aidValid, probeView: probeView, probeBusy: probeBusy,
                     profiles: profiles, profileTitle: profileTitle, profileSubtitle: profileSubtitle,
                     freeSpace: freeSpace, esimView: esimView, esimSummary: esimSummary,
                     stepLabel: stepLabel, stepList: stepList, errorText: errorText, permissionRefused: permissionRefused, offerWifi: offerWifi,
                     previewText: previewText, QR_SOURCES: QR_SOURCES, qrArgv: qrArgv, qrTools: qrTools, qrCount: qrCount,
                     qrResult: qrResult }
}
