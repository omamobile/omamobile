// SPDX-License-Identifier: MIT
// Taps on Restart now and the question it leads to (test/last-try-touch runs
// this).
import QtQuick
import QtTest
import Quickshell
import "update"
import "mobilenetwork"

Item {
  id: top
  width: 10
  height: 10
  property string shotDir: ""
  readonly property string file: "/run/omamobile-slot-tries"
  readonly property string lastTry: "slot=b tries=1 successful=no last-try=yes\n"
  readonly property string keys: "fastboot-keys=Hold Power + Volume Up for 15-30 s, then Power + Volume Down.\n"

  Update { id: update }
  MobileNetwork { id: mobile }

  TestCase {
    id: test
    name: "LastTryTouch"
    when: windowShown

    // The first shown item under `item` for which ok(item) is true.
    function find(item, ok) {
      if (!item || !item.visible) return null
      if (ok(item)) return item
      for (var i = 0; i < item.children.length; i++) {
        var hit = find(item.children[i], ok)
        if (hit) return hit
      }
      return null
    }
    function windowOf(page) {
      for (var i = 0; i < page.data.length; i++)
        if (page.data[i].contentItem !== undefined && page.data[i].color !== undefined) return page.data[i]
      return null
    }
    function button(page, label) {
      return find(windowOf(page).contentItem, function(x) { return x.label === label && x.primary !== undefined })
    }
    function shown(page, name) {
      var item = find(windowOf(page).contentItem, function(x) { return x.objectName === name })
      return item ? item.text : ""
    }
    function tap(page, label) {
      wait(50)   // rows and columns place their items on the next frame
      var b = button(page, label)
      verify(b, label + " is shown")
      var at = b.mapToItem(null, b.width / 2, b.height / 2)
      var win = windowOf(page)
      verify(at.x > 0 && at.x < win.width && at.y > 0 && at.y < win.height, label + " is on screen")
      var touch = touchEvent(b)
      touch.press(1, b).commit()
      touch.release(1, b).commit()
    }
    function ran(name) {
      return Quickshell.executed.filter(function(a) { return a[0] === name }).map(function(a) { return a.join(" ") }).join("; ")
    }
    function shot(page, name) {
      if (top.shotDir) grabImage(windowOf(page).contentItem).save(top.shotDir + "/" + name + ".png")
    }

    // Each page as it is when it offers a restart; the Mobile network page
    // has two such buttons.
    function show(kind) {
      update.close()
      mobile.close()
      Quickshell.executed = []
      if (kind === "update") {
        update.open("{}")
        update.lastResult = { result: "ok", needs_reboot: true, reasons: ["The kernel's modules changed"], log: "/x/update.log" }
        update.detailLines = ["one", "two"]
        update.page = "result"
      } else {
        mobile.open("{}")
        var on = kind === "modem"
        mobile.status = { installed: true, running: true, stage: "running", carrier: "Example", registration: "home", tech: "LTE",
          signal: -1, sim: { state: "ready", pin_lock: "off" }, data: { enabled: true, up: true, available: true },
          roaming: { now: false, allowed: true }, apn: { in_use: "internet.example", source: "carrier-database", configured: "auto" },
          modem: { available: true, enabled: false, provisioned: true, running: on, started: on, sleep_blocked: on, restart_needed: on } }
        mobile.apnSaved = !on
      }
      var page = kind === "update" ? update : mobile
      tryCompare(page, "reveal", 1)
      Quickshell.executed = []
      return page
    }
    function pages_data() { return [{ tag: "update" }, { tag: "modem" }, { tag: "apn" }] }
    function acked(kind) { return kind === "update" ? "omamobile-update ack" : "" }

    function test_no_question_data() {
      var rows = []
      var texts = { "no file": undefined, "empty": "", "tries left": "slot=b tries=2 successful=no last-try=no\n" + top.keys,
                    "unknown": "unknown: devinfo layout 3.19\n", "junk": "last-try=yes\n" }
      pages_data().forEach(function(p) { for (var t in texts) rows.push({ tag: p.tag + ", " + t, kind: p.tag, text: texts[t] }) })
      return rows
    }
    function test_no_question(data) {
      var files = {}
      if (data.text !== undefined) files[top.file] = data.text
      Quickshell.files = files
      var page = show(data.kind)
      tap(page, "Restart now")
      compare(ran("omamobile-reboot"), "omamobile-reboot")
      compare(ran("omamobile-update"), acked(data.kind))
      verify(!button(page, "Restart anyway"))
    }

    function test_asks_data() { return pages_data() }
    function test_asks(data) {
      Quickshell.files = { "/run/omamobile-slot-tries": top.lastTry + top.keys }
      var page = show(data.tag)
      tap(page, "Restart now")
      compare(Quickshell.executed.length, 0, "Restart now only asks")
      verify(!button(page, "Restart now"), "the question takes the page's place")
      verify(shown(page, "lastTryBody").indexOf("Slot b is on its last try") > 0)
      verify(shown(page, "lastTryKeys").indexOf("Hold Power + Volume Up for 15-30 s, then Power + Volume Down.") > 0)
      compare(findChild(page, "lastTryBody").textFormat, Text.PlainText)
      compare(findChild(page, "lastTryKeys").textFormat, Text.PlainText)
      wait(50)
      shot(page, "last-try-" + data.tag)
      tap(page, "Restart anyway")
      compare(Quickshell.executed.length, 0, "a double tap does nothing")
      tap(page, "Not now")
      compare(Quickshell.executed.length, 0, "Not now runs nothing")
      verify(!button(page, "Restart anyway"))
      tap(page, "Restart now")
      tryVerify(function() { return button(page, "Restart anyway").enabled }, 3000)
      tap(page, "Restart anyway")
      compare(ran("omamobile-reboot"), "omamobile-reboot --anyway")
      compare(ran("omamobile-update"), acked(data.tag))
    }

    function test_neutral_keys_data() { return pages_data() }
    function test_neutral_keys(data) {
      Quickshell.files = { "/run/omamobile-slot-tries": top.lastTry + "fastboot-keys=<b>Hold</b> Power.\n" }
      var page = show(data.tag)
      tap(page, "Restart now")
      compare(shown(page, "lastTryKeys"), "Get to fastboot with the phone's own keys, not the buttons below.")
    }

    // Closed and opened again, a page doesn't still ask; Back leads from the
    // question to the Mobile network page.
    function test_closed_data() { return pages_data() }
    function test_closed(data) {
      Quickshell.files = { "/run/omamobile-slot-tries": top.lastTry }
      var page = show(data.tag)
      tap(page, "Restart now")
      verify(page.restartQuestion)
      page.close()
      verify(!page.restartQuestion)
      compare(ran("omamobile-reboot"), "")
      if (data.tag === "update") return
      page = show(data.tag)
      tap(page, "Restart now")
      page.goBack()
      verify(!page.restartQuestion)
      verify(page.opened)
    }
  }
}
