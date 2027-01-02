// SPDX-License-Identifier: MIT
// The Mobile network page's pure parts: omamobile-mobile-network's status
// in, the rows the page shows out. No QML here, so test/mobile-network-model.js
// runs it under Node through the module.exports below.

var STATUS_ARGV = ["omamobile-mobile-network", "status"]
var REBOOT_ARGV = ["omamobile-reboot"]
var APN = /^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*$/

// tr(key, English) looks a string up in the page's catalog (i18n/); the
// node tests pass none and get the English.
function english(key, text) { return text }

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
function modemSwitch(m, tr) {
  if (!m || m.available !== true) return { shown: false }
  var t = tr || english
  var on = m.enabled === true
  var note
  if (!m.provisioned) note = t("modem.notSetUp", "Not set up on this phone yet")
  else if (on && m.running) note = t("state.on", "On")
  else if (on && m.started) note = t("modem.onAfterRestart", "On after a restart")
  else if (on) note = t("state.starting", "Starting")
  else if (m.sleep_blocked) note = t("modem.offSleepBlocked", "Off after a restart. Until then the phone can't sleep.")
  else if (m.running || m.started) note = t("modem.offAfterRestart", "Off after a restart.")
  else note = t("modem.off", "Off. The phone can sleep; no calls, texts or mobile data.")
  return { shown: true, on: on, note: note, restart: m.restart_needed === true }
}

// What the override field accepts: "" or "auto" (from the SIM), or a plain
// carrier APN (the helper checks again as root).
function apnValue(text) {
  var s = String(text || "").trim()
  if (s === "" || s.toLowerCase() === "auto") return "auto"
  return APN.test(s) && s.length <= 99 ? s : null
}

function registrationText(state, t) {
  switch (state) {
  case "home": return t("registration.home", "Connected")
  case "roaming": return t("registration.roaming", "Roaming")
  case "searching": return t("registration.searching", "Searching for a network")
  case "not-registered": return t("registration.notRegistered", "Not registered")
  case "denied": return t("registration.denied", "Registration refused by the network")
  case "unknown": return t("state.starting", "Starting")
  }
  return undefined
}

// "" when the SIM is ready; undefined for a state this page doesn't know.
function simText(state, t) {
  switch (state) {
  case "ready": return ""
  case "absent": return t("sim.absent", "No SIM card")
  case "pin": return t("sim.pin", "The SIM asks for its PIN")
  case "puk": return t("sim.puk", "The SIM is PUK-blocked")
  case "network-locked": return t("sim.networkLocked", "The SIM is locked to another network")
  case "error": return t("sim.error", "SIM card error")
  case "detected": case "unknown": return t("sim.reading", "Reading the SIM")
  }
  return undefined
}

function sourceText(source, t) {
  switch (source) {
  case "manual": return t("apn.source.manual", "Typed in settings")
  case "override": case "carrier-database": return t("apn.source.sim", "Chosen from your SIM")
  case "none": return t("apn.source.none", "None found for this SIM")
  }
  return ""
}

// The page as one object: whether it has a modem at all, a headline, and
// the rows. s: omamobile-mobile-network status (or null while it loads).
function view(s, tr) {
  var t = tr || english
  if (!s) return { state: "loading", title: t("title", "Mobile network"), body: t("loading", "Reading the modem...") }
  if (s.unreadable)
    return { state: "error", title: t("title", "Mobile network"), body: t("unreadable", "Could not read the modem's status.") }
  if (!s.installed)
    return { state: "none", title: t("none.title", "No modem"), body: t("none.body", "This phone's modem software isn't installed.") }
  var modem = modemSwitch(s.modem, t)
  // Switched on, and the modem or its phone service still coming up: say
  // so, rather than the off text, until the service reports (about two
  // minutes from the switch, as at boot).
  var m = s.modem || {}
  if (!s.running && modem.shown && modem.on && m.provisioned && (m.running || !m.started))
    return { state: "off", title: t("starting.title", "Starting the modem"),
             body: t("starting.body", "Registering with the network. This takes a minute or two."),
             modem: modem }
  if (!s.running)
    return { state: "off", title: t("off.title", "Mobile network is off"),
             body: modem.shown && !modem.on
               ? t("off.switchedOff", "The modem is turned off.")
               : t("off.notRunning", "The modem service isn't running. It starts with the phone once the modem is set up."),
             modem: modem }
  var sim = s.sim || {}
  var simProblem = simText(sim.state, t)
  if (simProblem === undefined) simProblem = t("sim.reading", "Reading the SIM")
  var registered = s.registration === "home" || s.registration === "roaming"
  var title = registered ? (s.carrier || t("title", "Mobile network"))
    : (simProblem || registrationText(s.registration, t) || t("state.starting", "Starting"))
  var status = registered ? (registrationText(s.registration, t) + (s.tech ? " · " + s.tech : "")) : ""
  if (s.stage && s.stage !== "running" && !registered) status = t("settingUp", "Setting up the modem")
  var apn = s.apn || {}
  var data = s.data || {}
  var dataText
  if (data.available === false) dataText = t("data.unavailable", "Unavailable: no APN for this SIM. Type your carrier's APN below.")
  else if (!data.enabled) dataText = t("state.off", "Off")
  else dataText = data.up ? t("state.on", "On") : t("state.starting", "Starting")
  return {
    state: "ready",
    title: title,
    body: status,
    signal: signalText(s.signal, registered, t),
    signalBars: registered && s.signal >= 0 ? Math.min(4, Math.floor(s.signal / 25) + (s.signal > 0 ? 1 : 0)) : -1,
    dataOn: !!data.enabled,
    dataAvailable: data.available !== false,
    dataText: dataText,
    roamingAllowed: !s.roaming || s.roaming.allowed !== false,
    roamingText: s.roaming && s.roaming.now
      ? (s.roaming.allowed === false ? t("roaming.paused", "Roaming now: mobile data paused") : t("roaming.now", "Roaming now"))
      : t("roaming.allow", "Use mobile data when roaming"),
    apnInUse: apn.in_use || "",
    apnSource: sourceText(apn.source, t),
    apnConfigured: apn.configured && apn.configured !== "auto" ? apn.configured : "",
    attachText: attachText(apn, t),
    attachConfigured: apn.attach_configured && apn.attach_configured !== "auto" ? apn.attach_configured : "",
    pinText: pinText(sim, t),
    modem: modem
  }
}

// The attach APN (the one the modem registers with), for the Advanced part.
// "none" (sitd's attach_apn = none): no attach APN is sent, and the modem
// attaches with its carrier profile, as on Verizon's network.
function attachText(apn, tr) {
  var t = tr || english
  if (apn.attach_source === "same" || (!apn.attach_source && apn.attach_in_use && apn.attach_in_use === apn.in_use))
    return t("attach.same", "Same as the internet APN")
  if (!apn.attach_in_use) return apn.source === "none" ? t("attach.modemOwn", "The modem's own") : t("apn.notChosen", "Not chosen yet")
  var name = sourceText(apn.attach_source, t)
  var source = name ? "  ·  " + name : ""
  if (String(apn.attach_in_use).toLowerCase() === "none") return t("attach.notSent", "Not sent: the carrier profile's own") + source
  return apn.attach_in_use + source
}

function signalText(signal, registered, tr) {
  var t = tr || english
  if (!registered) return t("signal.none", "No signal")
  if (typeof signal !== "number" || signal < 0) return t("signal.notReported", "Not reported yet")
  return t("signal.percent", "%1%").replace("%1", function() { return signal })
}

function pinText(sim, tr) {
  var t = tr || english
  if (sim.state === "pin" || sim.pin_lock === "on")
    return t("pin.on", "On. This phone can't enter a SIM PIN yet: turn the lock off in another phone.")
  if (sim.pin_lock === "off") return t("state.off", "Off")
  return t("pin.unknown", "Unknown")
}

// After an APN change: it applies at the next start of the modem service,
// which needs a restart of the phone.
function apnSavedText(value, attach, tr) {
  var t = tr || english
  if (attach)
    return value === "auto"
      ? t("apn.savedAttachAuto", "Saved: the attach APN comes from your SIM after a restart.")
      : t("apn.savedAttach", "Saved: %1 is the attach APN after a restart.").replace("%1", function() { return value })
  return value === "auto"
    ? t("apn.savedAuto", "Saved: the APN comes from your SIM after a restart.")
    : t("apn.saved", "Saved: %1 is the APN after a restart.").replace("%1", function() { return value })
}

if (typeof module !== "undefined") {
  module.exports = { english: english, STATUS_ARGV: STATUS_ARGV, REBOOT_ARGV: REBOOT_ARGV, parseJson: parseJson, statusFrom: statusFrom,
                     dataArgv: dataArgv, roamingArgv: roamingArgv, apnArgv: apnArgv, attachArgv: attachArgv, apnValue: apnValue,
                     modemArgv: modemArgv, modemSwitch: modemSwitch,
                     attachText: attachText,
                     view: view, signalText: signalText, pinText: pinText, apnSavedText: apnSavedText }
}
