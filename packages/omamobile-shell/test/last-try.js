// SPDX-License-Identifier: MIT
// Node tests for plugins/omamobile.update/LastTry.js, on test/last-try.cases,
// which test/reboot-command.sh gives bin/omamobile-reboot too. Run by test/all.
"use strict"
const assert = require("assert")
const fs = require("fs")
const path = require("path")
const L = require(path.join(__dirname, "../plugins/omamobile.update/LastTry.js"))

// The cases' escapes, as printf %b reads them.
const bytes = (s) => Buffer.from(s.replace(/\\(n|r|x[0-9a-f]{2})/g, (m, c) =>
  c === "n" ? "\n" : c === "r" ? "\r" : String.fromCharCode(parseInt(c.slice(1), 16))), "latin1").toString("utf8")

const cases = fs.readFileSync(path.join(__dirname, "last-try.cases"), "utf8").trimEnd().split("\n")
for (const line of cases) {
  const want = line.split(" ", 1)[0]
  const q = L.question(bytes(line.slice(want.length + 1)))
  if (want === "restart") {
    assert.strictEqual(q, null, line)
    continue
  }
  assert.ok(q, line)
  assert.strictEqual(q.body, "In fastboot, run on a computer: fastboot --set-active=b. Slot b is on its last try, and Android can wipe your data.")
  assert.strictEqual(q.keys, want === "keys"
    ? "Get to fastboot with the phone's keys, not the buttons below: Hold Power + Volume Up for 15-30 s, then Power + Volume Down."
    : "Get to fastboot with the phone's own keys, not the buttons below.", line)
}
assert.strictEqual(L.question(undefined), null)
assert.strictEqual(L.question(null), null)
assert.ok(L.question("slot=a tries=0 successful=no last-try=yes").body.includes("--set-active=a. Slot a "))
assert.deepStrictEqual(L.ANYWAY_ARGV, ["omamobile-reboot", "--anyway"])
assert.strictEqual(L.FILE, "/run/omamobile-slot-tries")
console.log("ok - last-try question: " + cases.length + " files, and none")
