// SPDX-License-Identifier: MIT
import QtQuick

// Omarchy's Button: a click, nothing drawn.
Item {
  property string iconText: ""
  property int iconSize: 0
  property color foreground: "#c0caf5"
  signal clicked()
  MouseArea { anchors.fill: parent; onClicked: parent.clicked() }
}
