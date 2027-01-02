// SPDX-License-Identifier: MIT
// The update sheet's pure parts: omamobile-update's events and results in,
// what the sheet shows out. No QML here, so test/update-model.js runs it
// under Node through the module.exports below.

var CHECK_ARGV = ["omamobile-update", "check", "--json"]
var START_ARGV = ["omamobile-update", "start"]
var STATUS_ARGV = ["omamobile-update", "status", "--json"]
var ACK_ARGV = ["omamobile-update", "ack"]
var NOTIFY_ARGV = ["omamobile-update", "notify-check"]
var REBOOT_ARGV = ["omamobile-reboot"]
var MAX_DETAIL_LINES = 400

function parseJson(text) {
  try {
    var value = JSON.parse(String(text || ""))
    return value && typeof value === "object" ? value : null
  } catch (e) {
    return null
  }
}

// One "kind<TAB>text" line of the events file.
function parseEvent(line) {
  var s = String(line || "")
  var tab = s.indexOf("\t")
  if (tab <= 0) return null
  var kind = s.slice(0, tab)
  var text = s.slice(tab + 1)
  if (kind === "result") return { kind: kind, text: "", result: parseJson(text) }
  return { kind: kind, text: text }
}

// Details keep the last MAX_DETAIL_LINES lines: a new array (QML sees a
// change only on reassignment).
function appendDetail(lines, text) {
  var next = (lines || []).slice()
  next.push(String(text))
  if (next.length > MAX_DETAIL_LINES) next = next.slice(next.length - MAX_DETAIL_LINES)
  return next
}

// tr(key, English) looks a string up in the sheet's catalog (i18n/), and
// trn(key, n) a plural one, %1 filled with n. The node tests pass neither
// and get the English, which is written beside each key.
function english(key, text) { return text }
function englishN(key, n, one, other) { return (n === 1 ? one : other).replace("%1", function() { return n }) }

// %1, %2... filled at once, so a value holding "%2" stays as it is.
function fill(text, values) {
  return String(text).replace(/%(\d)/g, function(m, i) {
    return values[i - 1] !== undefined ? String(values[i - 1]) : m
  })
}

// What the overview says about an update, from `omamobile-update check --json`.
function overview(info, tr, trn) {
  var t = tr || english, tn = trn || englishN
  if (!info) return { title: t("checking", "Checking for updates"), body: "", canUpdate: false, blockers: [] }
  var title, body
  var line = String(info.omarchy_update || "")
  var parts = line.split(/\s+/)
  if (line && parts.length >= 4) {
    title = fill(t("overview.release", "Omarchy %1"), [parts[parts.length - 1]])
    body = fill(t("overview.releaseBody", "From %1, with %2 in all."),
                [parts[1], tn("overview.packages", info.update_count || 0, "%1 package", "%1 packages")])
  } else if ((info.update_count || 0) > 0) {
    title = tn("overview.packageUpdates", info.update_count, "%1 package update", "%1 package updates")
    body = fill(t("overview.packagesBody", "Omarchy %1 stays; the system packages update."), [info.omarchy || ""])
  } else if (info.checked === false) {
    // omamobile-omarchy 0.1.68 and later: no list came back
    title = t("overview.notChecked", "Couldn't check for updates")
    body = info.omarchy ? fill(t("overview.installed", "Omarchy %1 is installed."), [info.omarchy]) : ""
  } else if (info.unfinished) {
    // omamobile-omarchy 0.1.70 and later: a run stopped, no packages are left
    title = t("overview.unfinished", "The last update didn't finish")
    body = t("overview.unfinishedBody", "No packages are left to update, but the steps after them may not have run. Update again to run them.")
  } else {
    title = t("overview.upToDate", "Up to date")
    body = fill(t("overview.upToDateBody", "Omarchy %1 and its packages are current."), [info.omarchy || ""])
  }
  // The phone's kernel package (omamobile-omarchy 0.1.28 and later): its
  // hook writes it to slot B, or a development phone leaves slot B alone
  var k = info.kernel
  if (k && k.version) {
    body += " " + (k.boot_update === "write"
      ? fill(t("overview.kernelWrite", "Includes the kernel (%1): it is written to the phone, and a restart boots it."), [k.version])
      : fill(t("overview.kernelKeep", "Includes the kernel package (%1); this phone keeps the kernel it has."), [k.version]))
  }
  var blockers = (info.blockers || []).slice()
  return {
    title: title,
    body: body,
    canUpdate: !!info.ok && ((info.update_count || 0) > 0 || !!info.unfinished),
    blockers: blockers,
    upToDate: (info.update_count || 0) === 0 && blockers.length === 0 && !info.unfinished
  }
}

// The battery line: "64%", "18%, charging", "No battery".
function batteryText(info, tr) {
  var t = tr || english
  var b = info && info.battery
  if (!b || !b.present) return t("battery.none", "No battery")
  return fill(b.charging ? t("battery.charging", "%1%, charging") : t("battery.percent", "%1%"), [b.percent])
}

// The phone patches' line, from the patch status in check or a result.
function patchesText(p, tr, trn) {
  var t = tr || english, tn = trn || englishN
  if (!p || !p.result || p.result === "never") return t("patches.never", "Phone patches: not applied yet")
  if (p.result === "failed")
    return fill(p.failed
      ? t("patches.failedNamed", "Phone patches could not be applied (%1): the lock screen's PIN pad may be missing. Omarchy's own files are in place. Log: %2")
      : t("patches.failed", "Phone patches could not be applied: the lock screen's PIN pad may be missing. Omarchy's own files are in place. Log: %1"),
      p.failed ? [p.failed, p.log || ""] : [p.log || ""])
  if (p.result === "ok") {
    var n = (p.applied || []).length
    var up = (p.upstream || []).length
    var applied = tn("patches.applied", n, "%1 patch", "%1 patches")
    return up
      ? fill(t("patches.okUpstream", "Phone patches in place: %1, %2"),
             [applied, tn("patches.upstream", up, "%1 now part of Omarchy", "%1 now part of Omarchy")])
      : fill(t("patches.ok", "Phone patches in place: %1"), [applied])
  }
  return fill(t("patches.other", "Phone patches: %1"), [p.result])
}

// The result page, from last.json. omamobile-update's own message, reasons
// and warnings come in English.
function resultView(r, tr, trn) {
  var t = tr || english
  if (!r) return { title: "", body: "", tone: "normal", restart: false, log: "" }
  var tone = "good", title, body = String(r.message || "")
  switch (r.result) {
  case "ok":
    title = r.needs_reboot ? t("result.restart", "Updated: restart to finish") : t("result.ok", "Updated")
    body = r.needs_reboot ? (r.reasons || []).join(". ") + "." : t("result.current", "Everything is current.")
    if (r.omarchy_before && r.omarchy_after && r.omarchy_before !== r.omarchy_after)
      body = fill(t("result.omarchy", "Omarchy %1 to %2. %3"), [r.omarchy_before, r.omarchy_after, body])
    break
  case "patches-failed":
    title = t("result.patchesFailed", "Updated, but the phone patches failed")
    tone = "warn"
    break
  case "auth-failed":
    title = t("result.authFailed", "Wrong PIN or password")
    tone = "bad"
    body = t("result.nothingChanged", "Nothing was changed.")
    break
  case "refused":
    title = t("result.refused", "Not updated")
    tone = "warn"
    break
  default:
    title = t("result.stopped", "The update stopped")
    tone = "bad"
  }
  var held = (r.held || []).map(function(h) { return h[0] + (h[2] ? " (" + h[2] + ")" : "") })
  return {
    title: title,
    body: body,
    tone: tone,
    restart: !!r.needs_reboot && (r.result === "ok" || r.result === "patches-failed"),
    log: String(r.log || ""),
    patches: r.patches ? patchesText(r.patches, tr, trn) : "",
    held: held,
    warnings: (r.warnings || []).slice()
  }
}

// What `start` printed (and its exit code) means for the sheet.
function startOutcome(exitCode) {
  switch (exitCode) {
  case 0: return "started"
  case 3: return "auth-failed"
  case 4: return "running"
  case 5: return "refused"
  default: return "error"
  }
}

if (typeof module !== "undefined") {
  module.exports = {
    english: english, englishN: englishN, fill: fill,
    CHECK_ARGV: CHECK_ARGV, START_ARGV: START_ARGV, STATUS_ARGV: STATUS_ARGV, ACK_ARGV: ACK_ARGV,
    NOTIFY_ARGV: NOTIFY_ARGV, REBOOT_ARGV: REBOOT_ARGV, MAX_DETAIL_LINES: MAX_DETAIL_LINES,
    parseJson: parseJson, parseEvent: parseEvent, appendDetail: appendDetail, overview: overview,
    batteryText: batteryText, patchesText: patchesText, resultView: resultView, startOutcome: startOutcome
  }
}
