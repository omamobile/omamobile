// SPDX-License-Identifier: MIT
import QtQuick
import "../omamobile.launcher/LauncherModel.js" as LauncherModel

// The quick-settings sheet under a finger, 1:1: `at` is where the finger
// holds it (0 tucked away, 1 fully down). The sheet's `reveal` follows it
// while `held`, with its animation off while `tracking`; let go, the sheet
// slides on from there. The two are apart because the animation has to be
// back on before `reveal` changes hands.
//
// When it opens or closes and how long it slides are the app drawer's rules
// (LauncherModel's drawerEndsOpen and settleMs), upside down, so the two
// feel alike: past a quarter of the way open, past a tenth closed, and a
// flick wins. The drawer opens upwards, so it gets the speed negated.
QtObject {
  id: slide

  // The sheet: `opened` and `reveal`, and how far it travels (px).
  property var host: null
  property real distance: 1
  // The time (ms) the finger's speed is measured by; the tests set their own.
  property var clock: function() { return Date.now() }

  property bool tracking: false
  property bool held: false
  property real at: 0
  property real from: 0
  // How long the sheet's next slide takes (ms): as it was let go, else this.
  readonly property int usualMs: 220
  property int settleMs: usualMs
  property bool wasOpen: false
  property var samples: []

  // Let go, the sheet ends the other way than it was.
  signal opens()
  signal closes()

  function begin() {
    if (held || !host) return false
    wasOpen = host.opened
    from = host.reveal
    at = from
    samples = LauncherModel.addSample([], clock(), 0)
    tracking = true
    held = true
    return true
  }

  // px below where the finger landed.
  function move(px) {
    if (!held) return
    samples = LauncherModel.addSample(samples, clock(), px)
    at = Math.max(0, Math.min(1, from + px / Math.max(1, distance)))
  }

  function end() {
    if (!held) return
    var speed = LauncherModel.speedOf(samples, clock())
    var open = LauncherModel.drawerEndsOpen(at, -speed, wasOpen)
    settleMs = LauncherModel.settleMs(((open ? 1 : 0) - at) * distance, distance, speed) || usualMs
    tracking = false
    // Not if it was opened or closed otherwise meanwhile.
    if (host.opened === wasOpen && open !== wasOpen) {
      if (open) opens()
      else closes()
    }
    held = false
  }

  // Something else took the touch: back to where it was.
  function cancel() {
    tracking = false
    held = false
  }
}
