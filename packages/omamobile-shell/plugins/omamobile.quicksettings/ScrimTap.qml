// SPDX-License-Identifier: MIT
import QtQuick

// The dimmed area around a panel or sheet: a tap closes it. A MouseArea's
// clicked() also comes after a finger that moved far and lifted inside it,
// so a swipe that started beside a sheet threw away a typed Wi-Fi password.
// Here only a finger that stayed in place is a tap.
MouseArea {
  id: area

  signal tapped()

  property real slop: 12  // px
  property real startX: 0
  property real startY: 0
  property bool moved: false

  onPressed: function(mouse) { startX = mouse.x; startY = mouse.y; moved = false }
  onPositionChanged: function(mouse) {
    if (Math.abs(mouse.x - startX) > slop || Math.abs(mouse.y - startY) > slop) moved = true
  }
  onClicked: if (!moved) area.tapped()
}
