// SPDX-License-Identifier: MIT
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import "mobilenetwork" as M

// Offscreen review shots of the Mobile network page and its eSIM page
// (test/mobilenetwork-render): the real MobileNetwork.qml at the phone's
// 480x1040 logical px and on its side at 1040x480. Each shot writes the
// stand-in backend's facts, opens the page with the shot's payload, lets
// status and the eSIM reads arrive through the page's own processes, then
// sets the shot's sheet on the eSIM page, saves a PNG and prints the
// geometry of the card, the named parts and every button, and the page's
// snapshot, for the checks. Then it quits.
ShellRoot {
  id: harness

  FileView { id: jobFile; path: Quickshell.env("MN_JOB"); blockLoading: true }
  readonly property var job: JSON.parse(jobFile.text())
  property int index: -1
  readonly property var shot: harness.index >= 0 && harness.index < harness.job.shots.length ? harness.job.shots[harness.index] : null

  FloatingWindow {
    id: win
    implicitWidth: 1040
    implicitHeight: 1040
    color: "black"

    Item {
      id: screen
      width: harness.shot ? harness.shot.w : 480
      height: harness.shot ? harness.shot.h : 1040

      Rectangle { width: parent.width; height: 44; color: Commons.Color.bar.background
        Text { x: 16; anchors.verticalCenter: parent.verticalCenter; text: "13:27"; color: Commons.Color.bar.text; font.family: Style.font.family; font.pixelSize: 15 } }

      M.MobileNetwork {
        id: mn
        y: 44
        width: screen.width
        height: screen.height - 44
      }
    }
  }

  function find(item, name) {
    if (!item) return null
    if (item.objectName === name) return item
    for (var i = 0; i < item.children.length; i++) {
      var f = harness.find(item.children[i], name)
      if (f) return f
    }
    return null
  }

  function rectOf(item) {
    var p = item.mapToItem(screen, 0, 0)
    return { x: Math.round(p.x), y: Math.round(p.y), w: Math.round(item.width), h: Math.round(item.height) }
  }

  // Named parts and buttons (a label and `primary`: SheetAction) shown.
  function describe(item, out) {
    if (!item || !item.visible || item.opacity === 0) return out
    if (item.objectName) out.parts[item.objectName] = harness.rectOf(item)
    if (item.label !== undefined && item.primary !== undefined)
      out.buttons.push(Object.assign({ label: String(item.label), enabled: item.enabled === true }, harness.rectOf(item)))
    for (var i = 0; i < item.children.length; i++) harness.describe(item.children[i], out)
    return out
  }

  Process {
    id: writeFacts
    onExited: {
      mn.close()
      mn.open(harness.shot.payload)
      reads.restart()
    }
  }

  function next() {
    harness.index++
    if (harness.index >= harness.job.shots.length) { Qt.quit(); return }
    writeFacts.command = ["python3", "-c", "import sys; open(sys.argv[1], 'w').write(sys.argv[2])",
                          Quickshell.env("MN_FACTS"), JSON.stringify(harness.shot.facts)]
    writeFacts.running = true
  }

  // Status, then probe, info and list, each a process of its own.
  Timer { id: reads; interval: 4000; onTriggered: harness.setSheet() }

  function setSheet() {
    var s = harness.shot
    var page = harness.find(mn, "esimPage")
    if (s.sheet && page) {
      var list = page.view.list || []
      page.step = s.step || 0
      page.host = "smdp.example.com"
      page.cancellable = (s.step || 0) < 7
      page.previewData = s.sheet === "preview" ? { provider: "Travel Co", name: "Travel Data", "class": "operational" } : null
      page.resultOk = s.ok === true
      page.resultProvider = s.ok === true ? "Travel Co" : ""
      page.resultError = s.error || null
      page.sheetProfile = s.profile !== undefined ? list[s.profile] : null
      page.sheet = s.sheet
      if (s.code) harness.find(page, "esimCode").text = s.code
    }
    settle.restart()
  }

  Timer { id: settle; interval: 1000; onTriggered: harness.capture() }

  function capture() {
    var s = harness.shot
    var out = harness.describe(mn, { parts: {}, buttons: [] })
    var code = harness.find(mn, "esimCode")
    console.log("geometry " + s.name + " " + screen.width + "x" + screen.height + " " + JSON.stringify({
      parts: out.parts, buttons: out.buttons, snapshot: JSON.parse(mn.snapshot()),
      codeMasked: !!code && code.echoMode === TextInput.Password }))
    screen.grabToImage(function(result) {
      var png = harness.job.out + "/mobilenetwork-" + s.name + "-" + Quickshell.env("MN_THEME") + ".png"
      result.saveToFile(png)
      console.log("shot " + png)
      Qt.callLater(harness.next)
    })
  }

  Timer { interval: 800; running: true; onTriggered: harness.next() }
}
