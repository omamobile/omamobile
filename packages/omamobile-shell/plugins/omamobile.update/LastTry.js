// SPDX-License-Identifier: MIT
// The question before a restart that would use the running slot's last try
// (#252), for the pages with a Restart button. No QML here: test/last-try.js
// runs it under Node. The update sheet and the Mobile network page carry the
// same file, and bin/omamobile-reboot, which asks in a notification for the
// System menu, reads the two lines by the same rules.

var FILE = "/run/omamobile-slot-tries"
var ANYWAY_ARGV = ["omamobile-reboot", "--anyway"]
var STATE = /^slot=([ab]) (.+ )?last-try=yes$/
// One plain sentence from the device package: how its keys get to fastboot.
var KEYS = /^fastboot-keys=([A-Z][A-Za-z0-9 +,-]{1,158}\.)$/

// The file's text in, the question out; null when there is nothing to ask:
// no file, one that can't be read, or anything but a last try.
function question(text) {
  var lines = String(text || "").split("\n")
  var state = STATE.exec(lines[0])
  if (!state) return null
  var keys = KEYS.exec(lines[1] || "")
  return {
    title: "The next boot may start Android",
    body: "In fastboot, run on a computer: fastboot --set-active=" + state[1] + ". Slot " + state[1] +
      " is on its last try, and Android can wipe your data.",
    keys: keys ? "Get to fastboot with the phone's keys, not the buttons below: " + keys[1]
      : "Get to fastboot with the phone's own keys, not the buttons below."
  }
}

if (typeof module !== "undefined") {
  module.exports = { FILE: FILE, ANYWAY_ARGV: ANYWAY_ARGV, question: question }
}
