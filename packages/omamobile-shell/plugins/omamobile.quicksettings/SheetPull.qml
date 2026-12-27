// SPDX-License-Identifier: MIT
import QtQuick

// A part of quick settings that a finger moves the sheet by: up with the
// finger, away when let go far or fast enough (SheetSlide.qml). A tap is
// `tapped`, a pull down past `downPx` is `pulledDown`.
MouseArea {
  id: pull

  property var slide: null
  property real downPx: 40
  property real pressY: 0
  property bool moved: false
  property bool wentDown: false

  signal tapped()
  signal pulledDown()

  // The finger on the screen: this item moves with the sheet, so its own
  // coordinates move under a still finger.
  function screenY(mouse) { return mapToItem(null, mouse.x, mouse.y).y }

  onPressed: function(mouse) {
    pressY = screenY(mouse)
    moved = false
    wentDown = false
    slide.begin()
  }
  onPositionChanged: function(mouse) {
    var px = screenY(mouse) - pressY
    if (Math.abs(px) > 10) moved = true
    if (px > downPx && !wentDown) { wentDown = true; pulledDown() }
    slide.move(Math.min(0, px))
  }
  onReleased: slide.end()
  onCanceled: slide.cancel()
  onClicked: if (!moved) tapped()
}
