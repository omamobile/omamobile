// SPDX-License-Identifier: MIT
import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// A header glyph on the Mobile network and eSIM pages (back, close), at
// the touch size.
Item {
  id: glyphItem
  property string glyph: ""
  property color foreground: Commons.Color.popups.text
  readonly property int touchSize: Math.max(44, Style.space(48))
  signal tapped()
  width: glyphItem.touchSize
  height: glyphItem.touchSize

  Rectangle {
    anchors.fill: parent
    radius: Style.cornerRadius
    color: glyphTouch.pressed ? Style.pressedFillFor(glyphItem.foreground, Commons.Color.accent) : "transparent"
  }

  Text {
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: glyphItem.glyph
    color: glyphItem.foreground
    font.family: Style.font.family
    font.pixelSize: Style.font.iconLarge
  }

  MouseArea {
    id: glyphTouch
    anchors.fill: parent
    onClicked: glyphItem.tapped()
  }
}
